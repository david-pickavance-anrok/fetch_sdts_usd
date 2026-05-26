# Anrok Seller Health — Local Database

## Purpose

This project provides a local analytical environment for exploring Anrok seller health data. The primary use case is identifying sellers with anomalous transaction patterns — drops in volume, rising discrepancies, high void rates — using data exported from BigQuery and enriched with supporting reference tables.

This is a health monitoring and exploration tool, not a billing accuracy or compliance audit system. Interpret findings in that light.

---

## Engine

Use **DuckDB** for all queries. It reads CSVs natively without an import step and handles
analytical aggregations well. Do not introduce Postgres, SQLite, or any other engine unless
explicitly instructed.

For the `seller_daily_transaction_summary`, `exchange_rates` and `jurisdiction_summary` tables, there might be more than one csv. When there is, the multiple csv files should be joined to create the DuckDB table.

---

## Project Layout

```
~/anrok-local-db/
  data/
    sdts_[date range].csv   # Primary fact tables. Rows from seller_daily_transaction_summary, exported from BigQuery. each one should contain a different date range but there might be some duplication due to human error.
    [date]_exchange_rates.csv                     # snapshot exchange rates: (date the snapshot was taken, currency code, how many per dollar)
    currency_minor_units.csv                  # ISO 4217 minor unit divisors: (AlphabeticCode, MinorUnit) has one row per country
    seller_integrations.csv                # Seller → billing system mapping: (seller_id, integration_type, connected_at)
    [date]_economic_nexus_calcs.csv               # Optional: seller nexus progress. The most recent version of this file supersedes all others.
  schema/
    seller_daily_transaction_summary.yml   # Full dbt-style column definitions — consult this for column semantics
  queries/                                 # Save all reusable SQL here, never only in memory
  CLAUDE.md                                # This file
```

Always save queries to `queries/` as `.sql` files so they can be reused across sessions.

---

## Critical: Minor Units and Currency Conversion

**All monetary columns in `seller_daily_transaction_summary` are in minor units.**
This means USD amounts are in cents, EUR amounts are in euro-cents, etc.

Different currencies have different minor unit divisors:
- USD, EUR, GBP → divide by 100
- JPY, KRW → divide by 1 (no subunit)
- KWD, BHD, OMR → divide by 1000

The `currency_minor_units` table provides the correct divisor for each currency code. If you find the currency in the table, you would divide the amounts in the seller_daily_transaction_summary table, for that currency, by 10^(the number of minor units). So, USD in that table has a MinorUnit of 2 so you would divide the value in the seller_daily_transaction_summary table by 10^2 = 100 = the minor_unit_divisor

**Never apply an exchange rate directly to a minor unit value.** The exchange rate table
operates in major units. The correct conversion pipeline is always:

```
major_unit_value = minor_unit_value / minor_unit_divisor
usd_value = major_unit_value / conversion_amount
```

In SQL:
```sql
(minor_unit_value / POWER(10, m.MinorUnit)) / r.conversion_amount AS value_usd
```

When displaying monetary values to a human, always show major units.

---

## Currency Normalization

All cross-seller and cross-currency aggregations must normalize to USD before summing.
Use `exchange_rates` joined on `(date, currency_code)`.
i.e. sdts.accounting_date = r.date AND sdts.currency_code = r.currency_code
 Where a rate is missing
for a specific date, use the most recent available prior rate (forward-fill logic).

## To be built
The primary USD-normalized view is `txn_usd_normalized`, defined in
`queries/views/txn_usd_normalized.sql`. Always build from this view for aggregated analysis,
not directly from the raw fact table.

---

## Primary Health Signals

The table has 40+ columns. For health monitoring, we are confident that `undercollected_positive_value` / `positive_txn_value` is valuable - it shows where the seller is not collecting tax when they should be and so are having to pay it out of pocket. Beyond that, we are still exploring which signals are useful.

I will be asking you to help figure out what signals are useful and add them to this document.

---

## Discrepancy Sign Convention

Discrepancy = tax_computed_by_Anrok - tax_collected_by_seller (signed)

- `undercollected_*_value` is **positive**: seller collected less than Anrok computed
- `overcollected_*_value` is **negative**: seller collected more than Anrok computed

For refund transactions (`negative_*`), the direction is inverted in interpretation:
- `undercollected_negative` means the seller refunded *more* tax than Anrok expected (common during migrations from a prior tax engine)
- `overcollected_negative` means the seller refunded less tax than Anrok expected

Use `discrepancy_absolute_value` for sizing total exposure regardless of direction.

---

## What "Normal" Looks Like

We're not really sure what normal looks like at this point. Please update this section with your findings. Means and standard deviations would be useful.

---

## Supporting Tables

### `exchange_rates`
Schema: `(date DATE, currency_code TEXT, conversion_amount DOUBLE)`
- Daily granularity, should align with `accounting_date` range in the fact table

### `currency_minor_units`
Schema: `(AlphabeticCode TEXT, MinorUnit INTEGER)`
- Source: ISO 4217
- Used to convert minor units to major units before applying exchange rates

### `seller_integrations`
Schema: `(seller_id TEXT, integration_type TEXT, connected_at DATE)`
- `integration_type` values: `stripe`, `netsuite`, `woocommerce`, `quickbooks_online`, `recurly`, `chargebee`, `zuora`, `metronome`, `bill_com`
- A seller may have multiple rows if they use more than one integration

### `jurisdiction_summary` (optional)
Schema: `(seller_id TEXT, jurisdiction TEXT, taxable_amount_usd DOUBLE, transaction_count INTEGER, nexus_status TEXT)`
- Stub this table if data is not yet available; do not block other analysis on it

---

## Conventions

- Always use CTEs, not subqueries, for readability
- Column aliases in output should use human-readable names (e.g., `total_sales_usd` not `sum_ptv_usd`)
- When computing rates (e.g., discrepancy rate), use `total_txn_count` as the denominator
- Never mutate source CSV files — treat `data/` as read-only
- If a query produces unexpected results, check minor unit handling and currency join coverage before assuming a logic error
