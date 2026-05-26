#!/usr/bin/env python3
"""
sdts_to_usd.py — Converts SDTS rows to USD-normalized, seller/day-aggregated CSV.

Fetches monthly USD exchange rate snapshots from the fawazahmed0 currency API
(free, no API key, 340+ currencies including all fiat codes). Monthly snapshots
match the granularity of the project's existing exchange-rate CSVs; DuckDB
forward-fills within each month.

All currency arithmetic is performed by DuckDB — no floating-point math in Python.

Conversion pipeline (per CLAUDE.md):
    major_unit_value = minor_unit_value / POWER(10, minor_unit)
    usd_value        = major_unit_value / conversion_amount

Usage:
    python scripts/sdts_to_usd.py \\
        --input  data/temp_sdts_fetch.csv \\
        --date-from 2025-01-01 \\
        --date-to   2025-03-31 \\
        --output results/sdts_usd_2025-01-01_to_2025-03-31.csv
"""

import argparse
import glob as glob_module
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).parent.parent
MINOR_UNITS_CSV = ROOT / "data" / "currency_minor_units.csv"

_RATE_API_PRIMARY  = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/usd.json"
_RATE_API_FALLBACK = "https://{date}.currency-api.pages.dev/v1/currencies/usd.json"


# ---------------------------------------------------------------------------
# Exchange rate fetching
# ---------------------------------------------------------------------------

def _fetch_url(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "anrok-local-db/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def fetch_rates_for_date(rate_date: str) -> dict[str, float]:
    """
    Fetch USD-based rates for a single date from the fawazahmed0 currency API.
    Returns {UPPERCASE_CURRENCY_CODE: conversion_amount} where conversion_amount
    is the number of foreign-currency units per 1 USD.
    Tries the CDN URL first, falls back to the pages.dev mirror.
    """
    for url_template in (_RATE_API_PRIMARY, _RATE_API_FALLBACK):
        url = url_template.format(date=rate_date)
        try:
            data = json.loads(_fetch_url(url).decode())
            return {k.upper(): float(v) for k, v in data["usd"].items()
                    if isinstance(v, (int, float))}
        except (urllib.error.URLError, KeyError, json.JSONDecodeError):
            continue
    raise RuntimeError(f"Could not fetch exchange rates for {rate_date} from either API endpoint")


def monthly_sample_dates(date_from: str, date_to: str) -> list[str]:
    """
    Return the 1st of each calendar month that falls within [date_from, date_to].
    One snapshot per month keeps API calls minimal; DuckDB forward-fills the gaps.
    """
    start = date.fromisoformat(date_from)
    end   = date.fromisoformat(date_to)
    samples: list[str] = []
    year, month = start.year, start.month
    while date(year, month, 1) <= end:
        samples.append(f"{year:04d}-{month:02d}-01")
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return samples


def fetch_exchange_rates(date_from: str, date_to: str) -> list[tuple]:
    """
    Fetch one rate snapshot per calendar month in [date_from, date_to].
    Returns list of (date_str, currency_code, conversion_amount) tuples.
    USD itself is included as 1.0.
    """
    sample_dates = monthly_sample_dates(date_from, date_to)
    print(
        f"Fetching exchange rates ({len(sample_dates)} monthly snapshot(s): "
        f"{', '.join(sample_dates)})",
        file=sys.stderr,
    )
    rows: list[tuple] = []
    for rate_date in sample_dates:
        rates = fetch_rates_for_date(rate_date)
        rates["USD"] = 1.0
        for currency_code, amount in rates.items():
            rows.append((rate_date, currency_code, amount))
        print(f"  {rate_date}: {len(rates):,} currencies", file=sys.stderr)
    return rows


# ---------------------------------------------------------------------------
# Column normalization
# ---------------------------------------------------------------------------

def normalize(name: str) -> str:
    """'Seller ID' -> 'seller_id', 'seller_id' -> 'seller_id'."""
    return name.lower().strip().replace(" ", "_").replace("-", "_")


# All SDTS columns we care about: (canonical_snake_name, duckdb_cast_type)
SDTS_COLUMNS = [
    ("seller_id",                           "TEXT"),
    ("currency_code",                        "TEXT"),
    ("accounting_date",                      "DATE"),
    ("positive_txn_count",                   "INTEGER"),
    ("positive_txn_value",                   "BIGINT"),
    ("positive_tax_value",                   "DOUBLE"),
    ("negative_txn_count",                   "INTEGER"),
    ("negative_txn_value",                   "BIGINT"),
    ("negative_tax_value",                   "DOUBLE"),
    ("negation_count",                       "INTEGER"),
    ("negation_value",                       "BIGINT"),
    ("discrepancy_count",                    "INTEGER"),
    ("discrepancy_value",                    "DOUBLE"),
    ("discrepancy_absolute_value",           "DOUBLE"),
    ("overcollected_positive_count",         "INTEGER"),
    ("overcollected_positive_value",         "DOUBLE"),
    ("undercollected_positive_count",        "INTEGER"),
    ("undercollected_positive_value",        "DOUBLE"),
    ("overcollected_negative_count",         "INTEGER"),
    ("overcollected_negative_value",         "DOUBLE"),
    ("undercollected_negative_count",        "INTEGER"),
    ("undercollected_negative_value",        "DOUBLE"),
    ("void_txn_count",                       "INTEGER"),
    ("multi_version_txn_count",              "INTEGER"),
    ("txn_with_vat_id_count",               "INTEGER"),
    ("txn_with_declared_exemption_count",    "INTEGER"),
    ("should_collect_false_count",           "INTEGER"),
    ("ship_from_present_count",             "INTEGER"),
    ("total_txn_count",                      "INTEGER"),
]


def build_normalizing_select(detected_cols: list[str]) -> str:
    """
    Return a SELECT expression that maps detected column names to canonical
    snake_case names. Works for BigQuery title-case exports ("Seller ID") and
    Omni snake_case exports ("seller_id").
    """
    norm_map = {normalize(c): c for c in detected_cols}
    missing: list[str] = []
    parts: list[str] = []

    for canonical, dtype in SDTS_COLUMNS:
        actual = norm_map.get(canonical)
        if actual:
            parts.append(f'CAST("{actual}" AS {dtype}) AS {canonical}')
        else:
            missing.append(canonical)
            zero = "0" if dtype in ("INTEGER", "BIGINT") else "0.0"
            parts.append(f"CAST({zero} AS {dtype}) AS {canonical}")

    if missing:
        print(
            f"  WARNING: {len(missing)} expected column(s) not found in input — "
            f"defaulting to 0: {', '.join(missing)}",
            file=sys.stderr,
        )

    return ",\n    ".join(parts)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", required=True,
        help="Path to SDTS CSV, or a glob pattern matching paginated page files "
             "(e.g. 'data/temp_sdts_page_*.csv'). Each file must have a header row.",
    )
    parser.add_argument("--date-from",  required=True, help="Start of date range, inclusive (YYYY-MM-DD)")
    parser.add_argument("--date-to",    required=True, help="End of date range, inclusive (YYYY-MM-DD)")
    parser.add_argument("--seller-id",  default=None,  help="Optional: restrict output to a single seller ID")
    parser.add_argument("--output",     required=True, help="Output CSV path")
    args = parser.parse_args()

    # Expand globs so DuckDB sees an explicit list (avoids shell-quoting surprises)
    input_files = sorted(glob_module.glob(args.input))
    if not input_files:
        print(f"ERROR: No files matched: {args.input}", file=sys.stderr)
        sys.exit(1)
    output_path = Path(args.output).resolve()

    if not MINOR_UNITS_CSV.exists():
        print(
            f"ERROR: currency_minor_units.csv not found at {MINOR_UNITS_CSV}\n"
            f"       This file ships with the project in data/",
            file=sys.stderr,
        )
        sys.exit(1)

    # 1. Fetch exchange rates (network call — Python only collects the data)
    rate_rows = fetch_exchange_rates(args.date_from, args.date_to)

    # 2. All arithmetic from here on happens inside DuckDB
    output_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")

    # Load exchange rates
    con.execute("""
        CREATE TABLE exchange_rates (
            rate_date         DATE    NOT NULL,
            currency_code     TEXT    NOT NULL,
            conversion_amount DOUBLE  NOT NULL,
            PRIMARY KEY (rate_date, currency_code)
        )
    """)
    con.executemany(
        "INSERT INTO exchange_rates VALUES (CAST(? AS DATE), ?, ?)",
        rate_rows,
    )

    # Load currency minor units from the project's reference CSV
    con.execute(f"""
        CREATE TABLE currency_minor_units AS
        SELECT
            "AlphabeticCode"        AS currency_code,
            CAST("MinorUnit" AS INTEGER) AS minor_unit
        FROM read_csv('{MINOR_UNITS_CSV}', header=true, auto_detect=true)
        WHERE "AlphabeticCode" IS NOT NULL
          AND "AlphabeticCode" != ''
    """)

    # Load SDTS raw data with auto-detected types and column names.
    # Passing a Python list lets DuckDB union multiple page files; union_by_name
    # handles the header row in each page file correctly.
    print(
        f"  Reading {len(input_files)} input file(s): "
        f"{', '.join(Path(f).name for f in input_files)}",
        file=sys.stderr,
    )
    con.execute(f"""
        CREATE TABLE sdts_raw AS
        SELECT * FROM read_csv({input_files!r}, header=true, auto_detect=true, union_by_name=true)
    """)
    raw_count = con.execute("SELECT COUNT(*) FROM sdts_raw").fetchone()[0]
    print(f"  Loaded {raw_count:,} SDTS input rows", file=sys.stderr)

    detected_cols = [row[0] for row in con.execute("DESCRIBE sdts_raw").fetchall()]
    select_expr   = build_normalizing_select(detected_cols)

    # Normalise column names into a clean sdts table
    con.execute(f"""
        CREATE TABLE sdts AS
        SELECT
            {select_expr}
        FROM sdts_raw
    """)

    # Apply optional seller filter after normalisation (seller_id is now a known column name)
    if args.seller_id:
        con.execute("DELETE FROM sdts WHERE seller_id != ?", [args.seller_id])
        filtered_count = con.execute("SELECT COUNT(*) FROM sdts").fetchone()[0]
        print(f"  Seller filter '{args.seller_id}': {filtered_count:,} rows remain", file=sys.stderr)

    # 3. For each (accounting_date, currency_code) pair, find the best available
    #    exchange rate: most recent rate on or before the date, falling back to
    #    the earliest rate if none precede it (mirrors txn_usd_normalized logic).
    #    Window functions used instead of correlated subqueries for DuckDB 1.5+ compat.
    con.execute("""
        CREATE TABLE best_rate AS
        WITH distinct_pairs AS (
            SELECT DISTINCT accounting_date, currency_code FROM sdts
        ),
        -- All exchange rate rows at or before each accounting_date, ranked newest-first
        on_or_before AS (
            SELECT
                dp.accounting_date,
                dp.currency_code,
                r.conversion_amount,
                ROW_NUMBER() OVER (
                    PARTITION BY dp.accounting_date, dp.currency_code
                    ORDER BY r.rate_date DESC
                ) AS rn
            FROM distinct_pairs dp
            JOIN exchange_rates r
              ON  r.currency_code = dp.currency_code
              AND r.rate_date    <= dp.accounting_date
        ),
        best_before AS (
            SELECT accounting_date, currency_code, conversion_amount
            FROM   on_or_before
            WHERE  rn = 1
        ),
        -- Fallback: earliest rate for any currency that has no prior rate row
        earliest_rate AS (
            SELECT
                currency_code,
                conversion_amount,
                ROW_NUMBER() OVER (PARTITION BY currency_code ORDER BY rate_date ASC) AS rn
            FROM exchange_rates
        ),
        fallback AS (
            SELECT currency_code, conversion_amount FROM earliest_rate WHERE rn = 1
        )
        SELECT
            dp.accounting_date,
            dp.currency_code,
            COALESCE(bb.conversion_amount, fb.conversion_amount) AS conversion_amount,
            COALESCE(mu.minor_unit, 2)                           AS minor_unit
        FROM      distinct_pairs dp
        LEFT JOIN best_before bb
               ON bb.accounting_date = dp.accounting_date
              AND bb.currency_code   = dp.currency_code
        LEFT JOIN fallback fb
               ON fb.currency_code = dp.currency_code
        LEFT JOIN currency_minor_units mu
               ON mu.currency_code = dp.currency_code
    """)

    # Warn about any currency codes with no rate coverage
    no_rate = con.execute("""
        SELECT DISTINCT s.currency_code
        FROM   sdts s
        LEFT   JOIN best_rate r
               ON  r.accounting_date = s.accounting_date
               AND r.currency_code   = s.currency_code
        WHERE  r.conversion_amount IS NULL
        ORDER  BY s.currency_code
    """).fetchall()
    if no_rate:
        codes = ", ".join(r[0] for r in no_rate if r[0] is not None)
        print(
            f"  WARNING: no exchange rate found for currency code(s): {codes}. "
            f"These rows will be excluded from the output.",
            file=sys.stderr,
        )

    # 4. Convert all monetary columns to USD and aggregate to one row per
    #    (seller_id, accounting_date), summing counts and USD values across
    #    any multi-currency rows for the same seller on the same day.
    #
    #    Formula: (minor_unit_value / POWER(10, minor_unit)) / conversion_amount
    con.execute("""
        CREATE TABLE result AS
        SELECT
            s.seller_id,
            s.accounting_date,

            -- Transaction counts (summed across currencies)
            SUM(s.total_txn_count)                          AS total_txn_count,
            SUM(s.positive_txn_count)                       AS positive_txn_count,
            SUM(s.negative_txn_count)                       AS negative_txn_count,
            SUM(s.negation_count)                           AS negation_count,
            SUM(s.void_txn_count)                           AS void_txn_count,
            SUM(s.multi_version_txn_count)                  AS multi_version_txn_count,
            SUM(s.discrepancy_count)                        AS discrepancy_count,
            SUM(s.overcollected_positive_count)             AS overcollected_positive_count,
            SUM(s.undercollected_positive_count)            AS undercollected_positive_count,
            SUM(s.overcollected_negative_count)             AS overcollected_negative_count,
            SUM(s.undercollected_negative_count)            AS undercollected_negative_count,
            SUM(s.txn_with_vat_id_count)                    AS txn_with_vat_id_count,
            SUM(s.txn_with_declared_exemption_count)        AS txn_with_declared_exemption_count,
            SUM(s.should_collect_false_count)               AS should_collect_false_count,
            SUM(s.ship_from_present_count)                  AS ship_from_present_count,

            -- Monetary values converted to USD major units
            ROUND(SUM((s.positive_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS positive_txn_value_usd,
            ROUND(SUM((s.positive_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS positive_tax_value_usd,
            ROUND(SUM((s.negative_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS negative_txn_value_usd,
            ROUND(SUM((s.negative_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS negative_tax_value_usd,
            ROUND(SUM((s.negation_value        / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS negation_value_usd,
            ROUND(SUM((s.discrepancy_value          / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS discrepancy_value_usd,
            ROUND(SUM((s.discrepancy_absolute_value / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS discrepancy_absolute_value_usd,
            ROUND(SUM((s.undercollected_positive_value / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS undercollected_positive_value_usd,
            ROUND(SUM((s.overcollected_positive_value  / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS overcollected_positive_value_usd,
            ROUND(SUM((s.undercollected_negative_value / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS undercollected_negative_value_usd,
            ROUND(SUM((s.overcollected_negative_value  / POWER(10, r.minor_unit)) / r.conversion_amount), 2) AS overcollected_negative_value_usd

        FROM       sdts s
        INNER JOIN best_rate r
               ON  r.accounting_date = s.accounting_date
               AND r.currency_code   = s.currency_code
        GROUP  BY  s.seller_id, s.accounting_date
        ORDER  BY  s.seller_id, s.accounting_date
    """)

    result_count = con.execute("SELECT COUNT(*) FROM result").fetchone()[0]
    con.execute(f"COPY result TO '{output_path}' (HEADER, DELIMITER ',')")
    con.close()

    print(
        f"  Done: {result_count:,} seller/day rows written to {output_path}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
