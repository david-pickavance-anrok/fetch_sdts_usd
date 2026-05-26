-- Per-integration-type health summary (multi-version, void, discrepancy, VAT ID rates).
-- Uses most recent integration type per seller to avoid double-counting.
WITH seller_integ AS (
  SELECT seller_id, "type",
    ROW_NUMBER() OVER (PARTITION BY seller_id ORDER BY created_time DESC) AS rn
  FROM seller_integrations
)
SELECT
  i."type" AS integration_type,
  ROUND(100.0 * SUM(s."Multi Version Txn Count") / NULLIF(SUM(s."Total Txn Count"), 0), 2) AS multi_ver_pct,
  ROUND(100.0 * SUM(s."Void Txn Count") / NULLIF(SUM(s."Total Txn Count"), 0), 2) AS void_pct,
  ROUND(100.0 * SUM(s."Discrepancy Count") / NULLIF(SUM(s."Total Txn Count"), 0), 2) AS discrepancy_pct,
  ROUND(100.0 * SUM(s."Txn With Vat ID Count") / NULLIF(SUM(s."Total Txn Count"), 0), 2) AS vat_id_pct,
  SUM(s."Total Txn Count") AS total_txns
FROM seller_daily_transaction_summary s
JOIN seller_integ i ON i.seller_id = s."Seller ID" AND i.rn = 1
GROUP BY 1
ORDER BY 6 DESC;
