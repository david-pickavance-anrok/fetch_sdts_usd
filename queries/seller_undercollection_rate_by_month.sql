-- Undercollection rate on positive (sales) transactions by month for a single seller.
-- Ratio: undercollected_positive / positive_tax  (both USD-normalised)
-- Run after the view is built:
--   duckdb < queries/views/txn_usd_normalized.sql
--   duckdb < queries/seller_undercollection_rate_by_month.sql

WITH monthly AS (
  SELECT
    DATE_TRUNC('month', accounting_date)              AS month,
    SUM(undercollected_positive_value_usd)            AS undercollected_positive_usd,
    SUM(positive_tax_value_usd)                       AS positive_tax_usd,
    SUM(positive_txn_count)                           AS positive_txn_count
  FROM txn_usd_normalized
  WHERE seller_id = 's25kkdnssx5'
  GROUP BY 1
)
SELECT
  month,
  ROUND(undercollected_positive_usd, 2)              AS undercollected_positive_usd,
  ROUND(positive_tax_usd, 2)                         AS positive_tax_usd,
  ROUND(
    CASE WHEN positive_tax_usd > 0
         THEN undercollected_positive_usd / positive_tax_usd
         ELSE NULL
    END,
    4
  )                                                  AS undercollection_rate,
  positive_txn_count
FROM monthly
ORDER BY month;
