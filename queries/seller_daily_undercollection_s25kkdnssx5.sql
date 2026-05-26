-- Daily undercollection detail for seller s25kkdnssx5, 2026-01-01 onwards.
-- Summed across all currencies; monetary values in USD (major units).
SELECT
    accounting_date                                             AS date,
    SUM(positive_txn_count)                                    AS positive_txn_count,
    SUM(undercollected_positive_count)                         AS undercollected_positive_txn_count,
    ROUND(SUM(undercollected_positive_value_usd), 2)           AS undercollected_positive_value_usd
FROM txn_usd_normalized
WHERE seller_id = 's25kkdnssx5'
  AND accounting_date >= '2026-01-01'
GROUP BY accounting_date
ORDER BY accounting_date
