-- Top 10 sellers by ratio of undercollected tax to total computed tax on sales (USD-normalized)
-- Sellers with a high rate are failing to collect a large fraction of the tax Anrok computes.
-- Excludes sellers with near-zero positive tax (< $1 total) to avoid noise from inactive accounts.

WITH seller_totals AS (
  SELECT
    seller_id,
    SUM(undercollected_positive_value_usd) AS total_undercollected_usd,
    SUM(positive_tax_value_usd)            AS total_positive_tax_usd,
    SUM(positive_txn_count)                AS total_sale_txn_count
  FROM txn_usd_normalized
  WHERE accounting_date >= '2026-04-01'
      AND accounting_date <  '2026-05-01'
  GROUP BY seller_id
  HAVING SUM(positive_tax_value_usd) >= 1.0
)
SELECT
  seller_id,
  ROUND(total_undercollected_usd / total_positive_tax_usd, 4) AS undercollection_rate,
  ROUND(total_undercollected_usd, 2)                          AS total_undercollected_usd,
  ROUND(total_positive_tax_usd, 2)                            AS total_positive_tax_usd,
  total_sale_txn_count
FROM seller_totals
ORDER BY undercollection_rate DESC
LIMIT 10;
