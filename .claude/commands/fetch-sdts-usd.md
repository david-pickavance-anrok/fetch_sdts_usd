# fetch-sdts-usd

Pulls `seller_daily_transaction_summary` rows from Omni for a given date range
using paginated 1,000-row fetches, then converts all monetary values to USD and
aggregates to one row per seller/day, writing the result to `results/`.

An optional seller ID filter can be supplied to restrict results to a single
seller, which also significantly reduces the number of pages fetched.

**Important:** Do not perform any currency arithmetic yourself. All calculations
are delegated to `scripts/sdts_to_usd.py`, which runs them inside DuckDB.

---

## HELP_TEXT constant

This block is the canonical help text for this skill. Print it verbatim whenever
the user requests help (see Step 0).

```
fetch-sdts-usd — Pull seller_daily_transaction_summary from Omni and export
                 a USD-normalised, one-row-per-seller/day CSV to results/.

Usage:
  /fetch-sdts-usd <date-from> <date-to> [seller-id]

Arguments:
  date-from   (date, required)  Start of date range, inclusive. Accepts
                                ISO dates (2025-01-01) or natural language
                                (Q1 2025, last month, January 2025).
  date-to     (date, required)  End of date range, inclusive. May be omitted
                                when date-from already implies a full period
                                (e.g. "Q1 2025", "last month").
  seller-id   (string, optional, default: all sellers)
                                Restrict output to a single seller. Speeds up
                                the run significantly. Can appear anywhere in
                                the arguments or phrased naturally.

Examples:
  /fetch-sdts-usd 2025-01-01 2025-03-31
  /fetch-sdts-usd Q1 2025 for seller s25kkdnssx5
  /fetch-sdts-usd last month

Output:
  results/sdts_usd_<date-from>_to_<date-to>[_seller_<seller-id>].csv

Prerequisites:
  - Python 3.9+  (check: python3 --version)
  - DuckDB       (install: pip3 install duckdb)
  - Omni MCP connected in Claude
  - Run from the root of the anrok-local-db repo
```

---

## Step 0 — Check for help

If `$ARGUMENTS` is exactly `help` (case-insensitive, ignoring surrounding
whitespace), print the HELP_TEXT block above verbatim and stop. Do not proceed
to any further steps.

---

## Step 0.5 — Handle invalid or ambiguous input

Apply these rules during argument parsing (Step 1). Always stop and ask rather
than guessing — a wrong date range means fetching the wrong data entirely.

**No arguments at all**
Print the HELP_TEXT block verbatim, then stop. Do not ask a clarifying question;
just let the help text speak for itself.

**Unrecognisable tokens**
If `$ARGUMENTS` contains something you cannot map to a date, date range, or
seller ID (e.g. a random word or apparent typo), call out the specific token
and ask what was meant:
> I didn't understand `{TOKEN}`. Did you mean a date, a seller ID, or something
> else? Run `/fetch-sdts-usd help` to see the full usage.

**Date range cannot be resolved**
If you can identify that a date range was intended but cannot resolve it to
concrete YYYY-MM-DD values (e.g. "last fortnight", "fiscal Q2"), ask the user
to provide explicit dates rather than guessing:
> I couldn't resolve `{INPUT}` to a date range. Please provide explicit dates,
> e.g. `2025-04-01 2025-06-30`.

**DATE_FROM is after DATE_TO**
Do not silently swap them. Ask:
> The start date ({DATE_FROM}) is after the end date ({DATE_TO}). Did you mean
> to swap them?

**Multiple possible seller IDs**
If the arguments contain more than one string that looks like a seller ID, list
them and ask which to use. Do not pick one arbitrarily.

**General principle**
Ask one focused question per problem. Do not list every possible error at once.
If the input has only one issue, fix it in one exchange and continue.

---

## Step 2 — Clean up any stale page files

Run this before starting the fetch loop so old files don't contaminate the results:

```bash
mkdir -p data results
rm -f data/temp_sdts_page_*.csv
```

---

## Step 3 — Paginated fetch from Omni

First call `pickModel` to select the Omni model (if you haven't already in this
session).

Then loop using `getData`, fetching 1,000 rows per page. Use offset-based
pagination: page 1 starts at offset 0, page 2 at offset 1000, and so on.

For each page, call `getData` with a prompt like:

> "Query seller_daily_transaction_summary. Return all columns for rows where
> accounting_date is between {DATE_FROM} and {DATE_TO}[, and seller_id =
> '{SELLER_ID}' (omit this condition if no seller ID was provided)], ordered by
> seller_id, accounting_date, currency_code. Return exactly 1000 rows starting
> at offset {CURRENT_OFFSET} (i.e. LIMIT 1000 OFFSET {CURRENT_OFFSET})."

After each `getData` call:

1. Write the returned rows **with a header row in every page file** to
   `data/temp_sdts_page_{PAGE_NUMBER:04d}.csv`
   e.g. `data/temp_sdts_page_0001.csv`, `data/temp_sdts_page_0002.csv`, …
   (DuckDB's `union_by_name` reads the header from each file independently,
   so every file must have one.)
2. Count the rows written using:
   ```bash
   # Subtract 1 for the header on page 1; no subtraction needed on later pages
   wc -l data/temp_sdts_page_{PAGE_NUMBER:04d}.csv
   ```
3. If the page contained exactly 1,000 rows, increment offset by 1,000 and
   fetch the next page.
4. If the page contained fewer than 1,000 rows (including 0), this is the last
   page — stop the loop.

**Column names to request** (use this list in the getData prompt so Omni returns
every field):

```
Unique ID, Seller ID, Currency Code, Accounting Date, Positive Txn Count,
Positive Txn Value, Positive Tax Value, Negative Txn Count, Negative Txn Value,
Negative Tax Value, Negation Count, Negation Value,
Positive Txn Tax Date Mismatch Count, Negative Txn Tax Date Mismatch Count,
Positive Txn Tax Date Mismatch Value, Negative Txn Tax Date Mismatch Value,
Discrepancy Count, Discrepancy Value, Discrepancy Absolute Value,
Overcollected Positive Count, Overcollected Positive Value,
Undercollected Positive Count, Undercollected Positive Value,
Overcollected Negative Count, Overcollected Negative Value,
Undercollected Negative Count, Undercollected Negative Value,
Txn With Vat ID Count, Txn With Vat ID Value,
Txn With Declared Exemption Count, Txn With Declared Exemption Value,
Void Txn Count, Multi Version Txn Count, Should Collect False Count,
Ship From Present Count, Tax Inclusive Txn Count, Distinct Product Count,
Distinct Customer Count, Total Txn Count
```

The script also accepts snake_case column names (e.g. `seller_id`) — it
normalises them automatically.

---

## Step 4 — Run the conversion script

After the loop finishes, run:

If a seller ID was provided:
```bash
python3 scripts/sdts_to_usd.py \
    --input     'data/temp_sdts_page_*.csv' \
    --date-from DATE_FROM \
    --date-to   DATE_TO \
    --seller-id SELLER_ID \
    --output    results/sdts_usd_DATE_FROM_to_DATE_TO_seller_SELLER_ID.csv
```

If no seller ID was provided:
```bash
python3 scripts/sdts_to_usd.py \
    --input     'data/temp_sdts_page_*.csv' \
    --date-from DATE_FROM \
    --date-to   DATE_TO \
    --output    results/sdts_usd_DATE_FROM_to_DATE_TO.csv
```

The script will:
1. Expand the glob and read all page files as a single unioned table
2. Apply the seller ID filter if provided (safety net in addition to the Omni filter)
3. Fetch monthly USD exchange rate snapshots from `@fawazahmed0/currency-api`
   (free, no API key, 340+ currencies)
4. Read `data/currency_minor_units.csv` for minor-unit divisors
5. Convert every monetary column from minor units to USD using DuckDB
6. Aggregate to one row per (seller_id, accounting_date), summing across currencies
7. Write the output CSV

---

## Step 5 — Report results

Tell the user:
- Total pages fetched and total raw rows collected
- Seller ID filter applied (if any)
- Path to the output CSV and its row count (seller/day combinations)
- Date range confirmed
- Any warnings from the script (missing rates, unexpected column names, etc.)
