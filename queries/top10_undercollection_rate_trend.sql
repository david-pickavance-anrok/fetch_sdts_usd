-- Top 10 sellers by steepest increase in undercollection rate (undercollected / total computed tax)
-- Compares most recent month (March 2026) vs prior period average (Jan + Feb 2026).
-- Excludes sellers with < $1 total computed tax in either period to avoid noise.
-- A positive delta_rate means the seller's collection quality is deteriorating.

WITH
  recent AS (
    SELECT
      seller_id,
      SUM(undercollected_positive_value_usd) AS undercollected_usd,
      SUM(positive_tax_value_usd)            AS positive_tax_usd
    FROM txn_usd_normalized
    WHERE accounting_date >= '2026-04-01'
      AND accounting_date <  '2026-05-01'
    GROUP BY seller_id
    HAVING SUM(positive_tax_value_usd) >= 1.0
  ),
  prior AS (
    SELECT
      seller_id,
      SUM(undercollected_positive_value_usd) / 2.0 AS undercollected_usd,
      SUM(positive_tax_value_usd)            / 2.0 AS positive_tax_usd
    FROM txn_usd_normalized
    WHERE accounting_date >= '2026-02-01'
      AND accounting_date <  '2026-04-01'
    GROUP BY seller_id
    HAVING SUM(positive_tax_value_usd) >= 1.0
  )
SELECT
  r.seller_id,
  ROUND(r.undercollected_usd / r.positive_tax_usd, 4)  AS march_rate,
  ROUND(p.undercollected_usd / p.positive_tax_usd, 4)  AS prior_rate,
  ROUND(
    (r.undercollected_usd / r.positive_tax_usd)
    - (p.undercollected_usd / p.positive_tax_usd),
    4
  )                                                     AS delta_rate,
  ROUND(r.undercollected_usd, 2)                        AS march_undercollected_usd,
  ROUND(r.positive_tax_usd, 2)                          AS march_positive_tax_usd
FROM recent r
JOIN prior p ON r.seller_id = p.seller_id  -- inner join: only sellers present in both periods
ORDER BY delta_rate DESC
LIMIT 10;
