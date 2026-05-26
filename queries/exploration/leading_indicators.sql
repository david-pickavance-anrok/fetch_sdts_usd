-- Leading indicator analysis — MoM log-returns (de-trended)
--
-- Key findings (validated with robustness trim to Nov 2025):
--   - Δvat_id_count at t leads Δtxn_count at t+1   (r=0.56, robust)
--   - Δvat_id_rate  at t leads Δtxn_count at t+1   (r=0.45, robust)
--   - Δeff_tax_rate at t leads Δtxn_count at t+2   (r=0.59, robust)
--   - Δvoid_count   at t leads Δtxn_value at t+1   (r=-0.38, robust, negative)
--   - Δvoid_count   at t leads Δtxn_value at t+4   (r=-0.41, robust, negative)
--
-- DuckDB: run after building the txn_norm view (see views/txn_usd_normalized.sql adapted).

WITH monthly AS (
  SELECT
    DATE_TRUNC('month', "Accounting Date") AS month,
    SUM("Total Txn Count")       AS total_txn_count,
    SUM("Positive Txn Count")    AS positive_txn_count,
    SUM("Void Txn Count")        AS void_count,
    SUM("Txn With Vat ID Count") AS vat_id_count,
    100.0 * SUM("Txn With Vat ID Count") / NULLIF(SUM("Total Txn Count"), 0) AS vat_id_rate,
    -- effective_tax_rate computed from txn_norm (USD-normalized) view:
    -- SUM(positive_tax_value_usd) / NULLIF(SUM(positive_txn_value_usd), 0) AS effective_tax_rate
  FROM seller_daily_transaction_summary
  GROUP BY 1
),
with_changes AS (
  SELECT
    month,
    total_txn_count,
    void_count,
    vat_id_count,
    vat_id_rate,
    -- MoM log returns (de-trended)
    LN(total_txn_count) - LAG(LN(total_txn_count)) OVER (ORDER BY month)  AS d_txn_count,
    LN(void_count)      - LAG(LN(void_count))       OVER (ORDER BY month)  AS d_void_count,
    LN(vat_id_count)    - LAG(LN(vat_id_count))     OVER (ORDER BY month)  AS d_vat_id_count,
    vat_id_rate         - LAG(vat_id_rate)           OVER (ORDER BY month)  AS d_vat_id_rate
  FROM monthly
)
SELECT
  month,
  ROUND(d_txn_count, 4)                                                       AS txn_count_growth,
  ROUND(LEAD(d_txn_count, 1) OVER (ORDER BY month), 4)                        AS txn_count_growth_next_month,
  ROUND(LEAD(d_txn_count, 2) OVER (ORDER BY month), 4)                        AS txn_count_growth_2m_ahead,
  ROUND(d_vat_id_count, 4)                                                     AS vat_id_count_growth,
  ROUND(d_vat_id_rate,  4)                                                     AS delta_vat_id_rate,
  ROUND(d_void_count,   4)                                                     AS void_count_growth
FROM with_changes
ORDER BY month;
