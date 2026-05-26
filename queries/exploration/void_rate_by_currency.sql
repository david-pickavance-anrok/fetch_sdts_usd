-- Void rate by currency over time.
-- Useful for spotting integration-specific cancellation spikes (e.g. SAR, INR, BRL, SGD).
SELECT
  "Currency Code",
  DATE_TRUNC('month', "Accounting Date") AS month,
  SUM("Total Txn Count") AS total,
  SUM("Void Txn Count") AS voids,
  ROUND(100.0 * SUM("Void Txn Count") / NULLIF(SUM("Total Txn Count"), 0), 1) AS void_pct,
  COUNT(DISTINCT "Seller ID") AS sellers
FROM seller_daily_transaction_summary
GROUP BY 1, 2
ORDER BY 1, 2;
