-- Daily transaction health breakdown for a single seller.
-- Covers the trailing 3 months relative to the most recent date in the dataset.
-- Monetary values (value columns) are USD-normalized major units. Counts are raw.

WITH daily AS (
  SELECT
    accounting_date,
    -- Counts
    SUM(positive_txn_count)              AS positive_txn_count,
    SUM(negative_txn_count)              AS negative_txn_count,
    SUM(overcollected_positive_count)    AS overcollected_positive_count,
    SUM(undercollected_positive_count)   AS undercollected_positive_count,
    SUM(overcollected_negative_count)    AS overcollected_negative_count,
    SUM(undercollected_negative_count)   AS undercollected_negative_count,
    -- Values (USD-normalized)
    SUM(positive_txn_value_usd)          AS positive_txn_value,
    SUM(positive_tax_value_usd)          AS positive_tax_value,
    SUM(negative_txn_value_usd)          AS negative_txn_value,
    SUM(negative_tax_value_usd)          AS negative_tax_value,
    SUM(overcollected_positive_value_usd) AS overcollected_positive_value,
    SUM(undercollected_positive_value_usd) AS undercollected_positive_value,
    SUM(overcollected_negative_value_usd) AS overcollected_negative_value,
    SUM(undercollected_negative_value_usd) AS undercollected_negative_value
  FROM txn_usd_normalized
  WHERE seller_id = 's25kkdnssx5'
    AND accounting_date >= (
      SELECT MAX(accounting_date) - INTERVAL 3 MONTHS
      FROM seller_daily_transaction_summary
      WHERE seller_id = 's25kkdnssx5'
    )
  GROUP BY accounting_date
)
SELECT
  accounting_date,
  positive_txn_count,
  ROUND(positive_txn_value, 2)            AS positive_txn_value,
  ROUND(positive_tax_value, 2)            AS positive_tax_value,
  negative_txn_count,
  ROUND(negative_txn_value, 2)            AS negative_txn_value,
  ROUND(negative_tax_value, 2)            AS negative_tax_value,
  overcollected_positive_count,
  ROUND(overcollected_positive_value, 2)  AS overcollected_positive_value,
  undercollected_positive_count,
  ROUND(undercollected_positive_value, 2) AS undercollected_positive_value,
  overcollected_negative_count,
  ROUND(overcollected_negative_value, 2)  AS overcollected_negative_value,
  undercollected_negative_count,
  ROUND(undercollected_negative_value, 2) AS undercollected_negative_value
FROM daily
ORDER BY accounting_date;
