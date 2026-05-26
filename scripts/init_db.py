#!/usr/bin/env python3
"""
init_db.py — One-time initialization of anrok.duckdb

Creates all tables, loads all reference data, and runs initial SDTS ingestion.
Safe to re-run: uses CREATE TABLE IF NOT EXISTS throughout. Existing data is
not deleted; duplicate SDTS rows (by unique_id) are skipped on re-run.

Usage:
    python scripts/init_db.py
"""

import hashlib
import os
import glob
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DB_PATH = ROOT / "anrok.duckdb"


def file_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Create all tables. Safe to call on an existing DB."""

    # Metadata: tracks which SDTS files have been loaded
    con.execute("""
        CREATE TABLE IF NOT EXISTS loaded_files (
            filename        TEXT PRIMARY KEY,
            md5             TEXT NOT NULL,
            row_count       INTEGER NOT NULL,
            date_min        DATE,
            date_max        DATE,
            loaded_at       TIMESTAMPTZ NOT NULL
        )
    """)

    # Primary fact table
    con.execute("""
        CREATE TABLE IF NOT EXISTS seller_daily_transaction_summary (
            unique_id                               TEXT PRIMARY KEY,
            seller_id                               TEXT NOT NULL,
            currency_code                           TEXT NOT NULL,
            accounting_date                         DATE NOT NULL,
            positive_txn_count                      INTEGER,
            positive_txn_value                      BIGINT,
            positive_tax_value                      DOUBLE,
            negative_txn_count                      INTEGER,
            negative_txn_value                      BIGINT,
            negative_tax_value                      DOUBLE,
            negation_count                          INTEGER,
            negation_value                          BIGINT,
            positive_txn_tax_date_mismatch_count    INTEGER,
            negative_txn_tax_date_mismatch_count    INTEGER,
            positive_txn_tax_date_mismatch_value    BIGINT,
            negative_txn_tax_date_mismatch_value    BIGINT,
            discrepancy_count                       INTEGER,
            discrepancy_value                       DOUBLE,
            discrepancy_absolute_value              DOUBLE,
            overcollected_positive_count            INTEGER,
            overcollected_positive_value            DOUBLE,
            undercollected_positive_count           INTEGER,
            undercollected_positive_value           DOUBLE,
            overcollected_negative_count            INTEGER,
            overcollected_negative_value            DOUBLE,
            undercollected_negative_count           INTEGER,
            undercollected_negative_value           DOUBLE,
            txn_with_vat_id_count                   INTEGER,
            txn_with_vat_id_value                   BIGINT,
            txn_with_declared_exemption_count       INTEGER,
            txn_with_declared_exemption_value       BIGINT,
            void_txn_count                          INTEGER,
            multi_version_txn_count                 INTEGER,
            should_collect_false_count              INTEGER,
            ship_from_present_count                 INTEGER,
            tax_inclusive_txn_count                 INTEGER,
            distinct_product_count                  INTEGER,
            distinct_customer_count                 INTEGER,
            total_txn_count                         INTEGER,
            source_file                             TEXT NOT NULL
        )
    """)

    # Exchange rates: one or more snapshots, keyed by (snapshot_date, currency_code)
    con.execute("""
        CREATE TABLE IF NOT EXISTS exchange_rates (
            snapshot_date       DATE NOT NULL,
            currency_code       TEXT NOT NULL,
            conversion_amount   DOUBLE NOT NULL,
            PRIMARY KEY (snapshot_date, currency_code)
        )
    """)

    # ISO 4217 minor unit divisors
    con.execute("""
        CREATE TABLE IF NOT EXISTS currency_minor_units (
            currency_code   TEXT PRIMARY KEY,
            minor_unit      INTEGER NOT NULL
        )
    """)

    # Seller → integration mapping (rich export from Anrok)
    con.execute("""
        CREATE TABLE IF NOT EXISTS seller_integrations (
            seller_id                               TEXT NOT NULL,
            integration_id                          TEXT,
            integration_type                        TEXT,
            external_account_id                     TEXT,
            config                                  TEXT,
            is_disconnected                         BOOLEAN,
            created_time                            TIMESTAMPTZ,
            last_poll_time                          TEXT,
            connection_status                       TEXT,
            connection_status_modified_time         TEXT,
            PRIMARY KEY (seller_id, integration_type)
        )
    """)

    # Seller reference table
    con.execute("""
        CREATE TABLE IF NOT EXISTS sellers (
            seller_id               TEXT PRIMARY KEY,
            salesforce_account_id   TEXT,
            name                    TEXT,
            account_type            TEXT,
            functional_currency     TEXT,
            country_code            TEXT,
            created_time            TIMESTAMPTZ,
            place_of_establishment  TEXT,
            is_live                 BOOLEAN,
            is_test_account         BOOLEAN,
            is_churned              BOOLEAN,
            billing_plan_template   TEXT,
            billing_plan_bps        DOUBLE
        )
    """)

    # Economic nexus calculations (latest snapshot supersedes all prior)
    con.execute("""
        CREATE TABLE IF NOT EXISTS economic_nexus_calcs (
            unique_id               TEXT PRIMARY KEY,
            seller_id               TEXT NOT NULL,
            juris_id                TEXT NOT NULL,
            modified_time           TIMESTAMPTZ,
            currency_code           TEXT,
            overall_date_reached    DATE,
            overall_progress        DOUBLE,
            sales_date_reached      DATE,
            sales_progress          DOUBLE,
            transactions_count_progress DOUBLE,
            has_registration        BOOLEAN,
            registration_submitted_time TEXT,
            registration_status     TEXT
        )
    """)


def load_exchange_rates(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(DATA.glob("*_exchange_rates.csv"))
    if not files:
        print("  WARNING: no exchange rate files found in data/")
        return
    for f in files:
        con.execute(f"""
            INSERT OR IGNORE INTO exchange_rates
            SELECT
                CAST("date" AS DATE)            AS snapshot_date,
                currency_code,
                CAST(conversion_amount AS DOUBLE)
            FROM read_csv('{f}', header=true, auto_detect=true)
        """)
        print(f"  exchange_rates  <- {f.name}")


def load_currency_minor_units(con: duckdb.DuckDBPyConnection) -> None:
    f = DATA / "currency_minor_units.csv"
    if not f.exists():
        print("  WARNING: currency_minor_units.csv not found")
        return
    con.execute(f"""
        INSERT OR IGNORE INTO currency_minor_units
        SELECT
            "AlphabeticCode" AS currency_code,
            CAST("MinorUnit" AS INTEGER)
        FROM read_csv('{f}', header=true, auto_detect=true)
        WHERE "AlphabeticCode" IS NOT NULL
          AND "AlphabeticCode" != ''
    """)
    print(f"  currency_minor_units <- {f.name}")


def load_seller_integrations(con: duckdb.DuckDBPyConnection) -> None:
    f = DATA / "seller_integrations.csv"
    if not f.exists():
        print("  WARNING: seller_integrations.csv not found")
        return
    # Use OR REPLACE so a re-run picks up changes in this file
    con.execute(f"""
        INSERT OR REPLACE INTO seller_integrations
        SELECT
            seller_id,
            id                          AS integration_id,
            type                        AS integration_type,
            external_account_id,
            config,
            CAST(is_disconnected AS BOOLEAN),
            TRY_CAST(created_time AS TIMESTAMPTZ),
            last_poll_time,
            connection_status,
            connection_status_modified_time
        FROM read_csv('{f}', header=true, auto_detect=true)
        WHERE seller_id IS NOT NULL
          AND type IS NOT NULL
    """)
    print(f"  seller_integrations <- {f.name}")


def load_sellers(con: duckdb.DuckDBPyConnection) -> None:
    f = DATA / "sellers.csv"
    if not f.exists():
        print("  WARNING: sellers.csv not found")
        return
    con.execute(f"""
        INSERT OR REPLACE INTO sellers
        SELECT
            "ID"                            AS seller_id,
            "Salesforce Account ID"         AS salesforce_account_id,
            "Name"                          AS name,
            "Account Type"                  AS account_type,
            "Functional Currency Code"      AS functional_currency,
            "Country Code"                  AS country_code,
            TRY_CAST("Created Time" AS TIMESTAMPTZ) AS created_time,
            "Place Of Establishment ID"     AS place_of_establishment,
            CAST("Is Live" AS BOOLEAN)      AS is_live,
            CAST("Is Test Account" AS BOOLEAN) AS is_test_account,
            CAST("Is Churned" AS BOOLEAN)   AS is_churned,
            "Billing Plan Template"         AS billing_plan_template,
            TRY_CAST("Billing Plan Bps" AS DOUBLE) AS billing_plan_bps
        FROM read_csv('{f}', header=true, auto_detect=true)
        WHERE "ID" IS NOT NULL
    """)
    print(f"  sellers <- {f.name}")


def load_economic_nexus_calcs(con: duckdb.DuckDBPyConnection) -> None:
    """Load the most recent economic nexus snapshot (supersedes all prior versions)."""
    files = sorted(DATA.glob("*_economic_nexus_calcs.csv"))
    if not files:
        print("  WARNING: no economic_nexus_calcs files found in data/")
        return
    latest = files[-1]
    # Full replace: truncate and reload so the latest snapshot is always authoritative
    con.execute("DELETE FROM economic_nexus_calcs")
    con.execute(f"""
        INSERT INTO economic_nexus_calcs
        SELECT
            "Unique ID"                         AS unique_id,
            "Seller ID"                         AS seller_id,
            "Juris ID"                          AS juris_id,
            TRY_CAST("Modified Time" AS TIMESTAMPTZ) AS modified_time,
            "Currency Code"                     AS currency_code,
            TRY_CAST("Overall Date Reached" AS DATE)  AS overall_date_reached,
            TRY_CAST("Overall Progress" AS DOUBLE)     AS overall_progress,
            TRY_CAST("Sales Date Reached" AS DATE)     AS sales_date_reached,
            TRY_CAST("Sales Progress" AS DOUBLE)       AS sales_progress,
            TRY_CAST("Transactions Count Progress" AS DOUBLE) AS transactions_count_progress,
            CAST("Has Registration" AS BOOLEAN) AS has_registration,
            "Registration Submitted Time"       AS registration_submitted_time,
            "Registration Status"               AS registration_status
        FROM read_csv('{latest}', header=true, auto_detect=true)
        WHERE "Unique ID" IS NOT NULL
    """)
    print(f"  economic_nexus_calcs <- {latest.name} (latest snapshot, full replace)")


def load_sdts_file(con: duckdb.DuckDBPyConnection, f: Path) -> dict:
    """
    Load one SDTS CSV into seller_daily_transaction_summary.
    Skips rows whose unique_id already exists (dedup across overlapping files).
    Returns a summary dict.
    """
    filename = f.name
    md5 = file_md5(f)

    already_loaded = con.execute(
        "SELECT md5 FROM loaded_files WHERE filename = ?", [filename]
    ).fetchone()

    if already_loaded:
        if already_loaded[0] == md5:
            print(f"  SKIP (unchanged)  {filename}")
            return {"skipped": True}
        else:
            print(f"  RELOAD (changed)  {filename}")
            # Remove rows that came from this file, then re-insert
            con.execute(
                "DELETE FROM seller_daily_transaction_summary WHERE source_file = ?",
                [filename],
            )
            con.execute("DELETE FROM loaded_files WHERE filename = ?", [filename])

    result = con.execute(f"""
        INSERT OR IGNORE INTO seller_daily_transaction_summary
        SELECT
            "Unique ID"                                 AS unique_id,
            "Seller ID"                                 AS seller_id,
            "Currency Code"                             AS currency_code,
            CAST("Accounting Date" AS DATE)             AS accounting_date,
            "Positive Txn Count"                        AS positive_txn_count,
            "Positive Txn Value"                        AS positive_txn_value,
            "Positive Tax Value"                        AS positive_tax_value,
            "Negative Txn Count"                        AS negative_txn_count,
            "Negative Txn Value"                        AS negative_txn_value,
            "Negative Tax Value"                        AS negative_tax_value,
            "Negation Count"                            AS negation_count,
            "Negation Value"                            AS negation_value,
            "Positive Txn Tax Date Mismatch Count"      AS positive_txn_tax_date_mismatch_count,
            "Negative Txn Tax Date Mismatch Count"      AS negative_txn_tax_date_mismatch_count,
            "Positive Txn Tax Date Mismatch Value"      AS positive_txn_tax_date_mismatch_value,
            "Negative Txn Tax Date Mismatch Value"      AS negative_txn_tax_date_mismatch_value,
            "Discrepancy Count"                         AS discrepancy_count,
            "Discrepancy Value"                         AS discrepancy_value,
            "Discrepancy Absolute Value"                AS discrepancy_absolute_value,
            "Overcollected Positive Count"              AS overcollected_positive_count,
            "Overcollected Positive Value"              AS overcollected_positive_value,
            "Undercollected Positive Count"             AS undercollected_positive_count,
            "Undercollected Positive Value"             AS undercollected_positive_value,
            "Overcollected Negative Count"              AS overcollected_negative_count,
            "Overcollected Negative Value"              AS overcollected_negative_value,
            "Undercollected Negative Count"             AS undercollected_negative_count,
            "Undercollected Negative Value"             AS undercollected_negative_value,
            "Txn With Vat ID Count"                     AS txn_with_vat_id_count,
            "Txn With Vat ID Value"                     AS txn_with_vat_id_value,
            "Txn With Declared Exemption Count"         AS txn_with_declared_exemption_count,
            "Txn With Declared Exemption Value"         AS txn_with_declared_exemption_value,
            "Void Txn Count"                            AS void_txn_count,
            "Multi Version Txn Count"                   AS multi_version_txn_count,
            "Should Collect False Count"                AS should_collect_false_count,
            "Ship From Present Count"                   AS ship_from_present_count,
            "Tax Inclusive Txn Count"                   AS tax_inclusive_txn_count,
            "Distinct Product Count"                    AS distinct_product_count,
            "Distinct Customer Count"                   AS distinct_customer_count,
            "Total Txn Count"                           AS total_txn_count,
            '{filename}'                                AS source_file
        FROM read_csv('{f}', header=true, auto_detect=true)
    """)

    inserted = result.fetchone()[0] if result else 0

    date_range = con.execute("""
        SELECT MIN(accounting_date), MAX(accounting_date)
        FROM seller_daily_transaction_summary
        WHERE source_file = ?
    """, [filename]).fetchone()

    con.execute("""
        INSERT INTO loaded_files (filename, md5, row_count, date_min, date_max, loaded_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [filename, md5, inserted, date_range[0], date_range[1],
          datetime.now(timezone.utc)])

    return {"inserted": inserted, "date_min": date_range[0], "date_max": date_range[1]}


def load_all_sdts(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(DATA.glob("sdts_*.csv"))
    if not files:
        print("  WARNING: no sdts_*.csv files found in data/")
        return
    for f in files:
        result = load_sdts_file(con, f)
        if not result.get("skipped"):
            print(
                f"  sdts <- {f.name}  "
                f"({result['inserted']:,} rows inserted, "
                f"{result['date_min']} to {result['date_max']})"
            )


def create_views(con: duckdb.DuckDBPyConnection) -> None:
    """
    Create the txn_usd_normalized view.
    Uses the nearest exchange rate snapshot to the transaction's accounting_date
    (closest snapshot_date <= accounting_date, or the earliest snapshot if none precede it).
    """
    views_dir = ROOT / "queries" / "views"
    view_sql = views_dir / "txn_usd_normalized.sql"

    sql = """
-- txn_usd_normalized
-- USD-normalized view of seller_daily_transaction_summary.
-- Exchange rate: nearest snapshot to accounting_date (closest prior, or earliest available).
-- Minor units -> major units via currency_minor_units, then -> USD via exchange_rates.
CREATE OR REPLACE VIEW txn_usd_normalized AS
WITH
  -- For each (accounting_date, currency_code) find the closest exchange rate snapshot.
  -- Prefer the most recent snapshot on or before the transaction date;
  -- fall back to the earliest snapshot if none precede it.
  best_rate AS (
    SELECT
      s.unique_id,
      COALESCE(
        -- Most recent snapshot on or before accounting_date
        (
          SELECT r.conversion_amount
          FROM exchange_rates r
          WHERE r.currency_code = s.currency_code
            AND r.snapshot_date <= s.accounting_date
          ORDER BY r.snapshot_date DESC
          LIMIT 1
        ),
        -- Fallback: earliest snapshot after accounting_date
        (
          SELECT r.conversion_amount
          FROM exchange_rates r
          WHERE r.currency_code = s.currency_code
          ORDER BY r.snapshot_date ASC
          LIMIT 1
        )
      ) AS conversion_amount,
      COALESCE(m.minor_unit, 2) AS minor_unit  -- default to 2 (cents) if unknown
    FROM seller_daily_transaction_summary s
    LEFT JOIN currency_minor_units m
      ON m.currency_code = s.currency_code
  )
SELECT
  s.*,
  r.conversion_amount                                                     AS exchange_rate_used,
  r.minor_unit,

  -- Sales (positive transactions)
  (s.positive_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS positive_txn_value_usd,
  (s.positive_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS positive_tax_value_usd,
  (s.undercollected_positive_value / POWER(10, r.minor_unit)) / r.conversion_amount AS undercollected_positive_value_usd,
  (s.overcollected_positive_value  / POWER(10, r.minor_unit)) / r.conversion_amount AS overcollected_positive_value_usd,

  -- Refunds (negative transactions)
  (s.negative_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS negative_txn_value_usd,
  (s.negative_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS negative_tax_value_usd,
  (s.undercollected_negative_value / POWER(10, r.minor_unit)) / r.conversion_amount AS undercollected_negative_value_usd,
  (s.overcollected_negative_value  / POWER(10, r.minor_unit)) / r.conversion_amount AS overcollected_negative_value_usd,

  -- Discrepancy (all transactions)
  (s.discrepancy_value          / POWER(10, r.minor_unit)) / r.conversion_amount AS discrepancy_value_usd,
  (s.discrepancy_absolute_value / POWER(10, r.minor_unit)) / r.conversion_amount AS discrepancy_absolute_value_usd

FROM seller_daily_transaction_summary s
JOIN best_rate r ON r.unique_id = s.unique_id
"""

    con.execute(sql)

    # Also persist the SQL to the views directory for reference
    view_sql.write_text(sql.strip() + "\n")
    print(f"  view txn_usd_normalized created (SQL saved to {view_sql.relative_to(ROOT)})")


def print_summary(con: duckdb.DuckDBPyConnection) -> None:
    print("\n--- DB summary ---")
    tables = [
        "seller_daily_transaction_summary",
        "exchange_rates",
        "currency_minor_units",
        "seller_integrations",
        "sellers",
        "economic_nexus_calcs",
        "loaded_files",
    ]
    for t in tables:
        count = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t}: {count:,} rows")

    sdts_range = con.execute("""
        SELECT MIN(accounting_date), MAX(accounting_date)
        FROM seller_daily_transaction_summary
    """).fetchone()
    print(f"\n  SDTS date range: {sdts_range[0]} to {sdts_range[1]}")

    rate_snapshots = con.execute(
        "SELECT snapshot_date FROM exchange_rates GROUP BY snapshot_date ORDER BY snapshot_date"
    ).fetchall()
    print(f"  Exchange rate snapshots: {[r[0] for r in rate_snapshots]}")

    uncovered = con.execute("""
        SELECT COUNT(DISTINCT s.currency_code) AS missing_currencies
        FROM seller_daily_transaction_summary s
        LEFT JOIN exchange_rates r ON r.currency_code = s.currency_code
        WHERE r.currency_code IS NULL
    """).fetchone()[0]
    if uncovered > 0:
        print(f"\n  WARNING: {uncovered} currency code(s) in SDTS have no exchange rate.")
        con.execute("""
            SELECT DISTINCT s.currency_code, COUNT(*) AS rows
            FROM seller_daily_transaction_summary s
            LEFT JOIN exchange_rates r ON r.currency_code = s.currency_code
            WHERE r.currency_code IS NULL
            GROUP BY s.currency_code
            ORDER BY rows DESC
        """).df().apply(lambda row: print(f"    {row['currency_code']}: {row['rows']} rows"), axis=1)


def main() -> None:
    print(f"Initializing {DB_PATH.relative_to(ROOT)}")
    con = duckdb.connect(str(DB_PATH))

    print("\nCreating schema...")
    create_schema(con)

    print("\nLoading reference tables...")
    load_exchange_rates(con)
    load_currency_minor_units(con)
    load_seller_integrations(con)
    load_sellers(con)
    load_economic_nexus_calcs(con)

    print("\nLoading SDTS fact table...")
    load_all_sdts(con)

    print("\nCreating views...")
    create_views(con)

    print_summary(con)
    con.close()
    print(f"\nDone. Database at {DB_PATH}")


if __name__ == "__main__":
    main()
