#!/usr/bin/env python3
"""
Run a SQL query against the Anrok local DB.

Usage:
    python3 run_query.py queries/top10_undercollection_amount.sql
    python3 run_query.py queries/top10_undercollection_rate.sql
"""

import sys
import pathlib
import duckdb

DATA = pathlib.Path("data")
QUERIES = pathlib.Path("queries")

def build_connection():
    con = duckdb.connect()
    con.execute(f"CREATE OR REPLACE TABLE exchange_rates AS SELECT * FROM read_csv_auto('{DATA}/04_01_26_exchange_rates.csv')")
    con.execute(f"CREATE OR REPLACE TABLE currency_minor_units AS SELECT * FROM read_csv_auto('{DATA}/currency_minor_units.csv')")
    con.execute(f"CREATE OR REPLACE TABLE seller_daily_transaction_summary AS SELECT * FROM read_csv_auto('{DATA}/sdts_*.csv')")
    con.execute((QUERIES / "views/txn_usd_normalized.sql").read_text())
    return con

def run(query_path: str):
    con = build_connection()
    sql = pathlib.Path(query_path).read_text()
    rows = con.execute(sql).fetchall()
    headers = [d[0] for d in con.description]

    col_widths = [max(len(h), max((len(str(r[i])) for r in rows), default=0)) for i, h in enumerate(headers)]

    header_line = "  ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    separator   = "  ".join("-" * col_widths[i] for i in range(len(headers)))
    print(header_line)
    print(separator)
    for row in rows:
        print("  ".join(str(v).ljust(col_widths[i]) for i, v in enumerate(row)))

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 run_query.py <path/to/query.sql>")
        sys.exit(1)
    run(sys.argv[1])
