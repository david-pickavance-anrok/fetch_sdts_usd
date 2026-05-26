-- Top 10 sellers by steepest increase in undercollected positive value (USD)
-- Compares most recent month (March 2026) vs prior period (Jan + Feb 2026, annualised to monthly avg).
-- A positive delta means undercollection is getting worse.

WITH
  recent AS (
    SELECT
      seller_id,
      SUM(undercollected_positive_value_usd) AS undercollected_usd
    FROM txn_usd_normalized
    WHERE accounting_date >= '2026-04-01'
      AND accounting_date <  '2026-05-01'
    GROUP BY seller_id
  ),
  prior AS (
    SELECT
      seller_id,
      -- Two months of data normalised to a single-month equivalent
      SUM(undercollected_positive_value_usd) / 2.0 AS undercollected_usd
    FROM txn_usd_normalized
    WHERE accounting_date >= '2026-02-01'
      AND accounting_date <  '2026-04-01'
    GROUP BY seller_id
  )
SELECT
  COALESCE(r.seller_id, p.seller_id)         AS seller_id,
  ROUND(COALESCE(r.undercollected_usd, 0), 2) AS march_undercollected_usd,
  ROUND(COALESCE(p.undercollected_usd, 0), 2) AS prior_monthly_avg_usd,
  ROUND(
    COALESCE(r.undercollected_usd, 0) - COALESCE(p.undercollected_usd, 0),
    2
  )                                            AS delta_usd
FROM recent r
FULL OUTER JOIN prior p ON r.seller_id = p.seller_id
ORDER BY delta_usd DESC
LIMIT 10;
