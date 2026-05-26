-- Top 10 sellers by total undercollected positive value (USD), all time
-- Ranks sellers who have the largest absolute dollar exposure from undercollection on sales.

WITH seller_totals AS (
  SELECT
    seller_id,
    SUM(undercollected_positive_value_usd) AS total_undercollected_usd,
    SUM(positive_txn_value_usd)            AS total_sales_usd,
    SUM(positive_txn_count)                AS total_sale_txn_count,
    SUM(undercollected_positive_count)     AS total_undercollected_txn_count
  FROM txn_usd_normalized
  WHERE accounting_date >= '2026-04-01'
      AND accounting_date <  '2026-05-01'
  GROUP BY seller_id
)
SELECT
  seller_id,
  ROUND(total_undercollected_usd, 2)       AS total_undercollected_usd,
  ROUND(total_sales_usd, 2)                AS total_sales_usd,
  total_sale_txn_count,
  total_undercollected_txn_count
FROM seller_totals
ORDER BY total_undercollected_usd DESC
LIMIT 10;
