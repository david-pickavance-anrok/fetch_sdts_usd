-- Undercollection rates per seller for the trailing 3 months, live accounts only.
-- "Live" = is_live AND NOT is_churned AND NOT is_test_account.
-- Value rate: total undercollected tax / total computed positive tax (USD-normalized).
-- Count rate: count of undercollecting transactions / count of all positive transactions.
-- Ordered by value rate descending (worst first).

WITH seller_totals AS (
  SELECT
    t.seller_id,
    SUM(t.undercollected_positive_value_usd) AS total_undercollected_usd,
    SUM(t.positive_tax_value_usd)            AS total_positive_tax_usd,
    SUM(t.undercollected_positive_count)     AS total_undercollected_txn_count,
    SUM(t.positive_txn_count)                AS total_positive_txn_count
  FROM txn_usd_normalized t
  LEFT JOIN sellers s ON s.seller_id = t.seller_id
  WHERE t.accounting_date >= CURRENT_DATE - INTERVAL '3 months'
    AND s.is_live         = true
    AND s.is_churned      = false
    AND s.is_test_account = false
  GROUP BY t.seller_id
)
SELECT
  st.seller_id,
  s.name                                                                                      AS seller_name,
  ROUND(st.total_undercollected_usd, 2)                                                       AS total_undercollected_usd,
  ROUND(st.total_positive_tax_usd, 2)                                                         AS total_positive_tax_usd,
  ROUND(st.total_undercollected_usd / NULLIF(st.total_positive_tax_usd, 0), 4)                AS undercollection_value_rate,
  st.total_undercollected_txn_count,
  st.total_positive_txn_count,
  ROUND(st.total_undercollected_txn_count / NULLIF(st.total_positive_txn_count::DOUBLE, 0), 4) AS undercollection_count_rate
FROM seller_totals st
LEFT JOIN sellers s ON s.seller_id = st.seller_id
ORDER BY undercollection_value_rate DESC NULLS LAST;
