-- Monthly behavioral rates across all sellers
-- Tracks void rate, multi-version rate, should-collect-false, VAT ID usage,
-- exemption rate, tax-inclusive rate, and discrepancy rate over time.
SELECT
  DATE_TRUNC('month', "Accounting Date") AS month,
  SUM("Total Txn Count") AS total_txns,
  ROUND(100.0 * SUM("Void Txn Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS void_rate_pct,
  ROUND(100.0 * SUM("Multi Version Txn Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS multi_ver_rate_pct,
  ROUND(100.0 * SUM("Should Collect False Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS should_collect_false_pct,
  ROUND(100.0 * SUM("Txn With Vat ID Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS vat_id_rate_pct,
  ROUND(100.0 * SUM("Txn With Declared Exemption Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS exemption_rate_pct,
  ROUND(100.0 * SUM("Tax Inclusive Txn Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS tax_inclusive_pct,
  ROUND(100.0 * SUM("Discrepancy Count") / NULLIF(SUM("Total Txn Count"), 0), 2) AS discrepancy_rate_pct
FROM seller_daily_transaction_summary
GROUP BY 1
ORDER BY 1;
