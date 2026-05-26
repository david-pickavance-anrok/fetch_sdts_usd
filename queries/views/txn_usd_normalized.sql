-- txn_usd_normalized
-- USD-normalized view of seller_daily_transaction_summary.
-- Exchange rate: nearest snapshot to accounting_date (closest prior, or earliest available).
-- Minor units -> major units via currency_minor_units, then -> USD via exchange_rates.
CREATE OR REPLACE VIEW txn_usd_normalized AS
WITH
  -- For each (accounting_date, currency_code) find the closest exchange rate snapshot.
  -- Prefer the most recent snapshot on or before the transaction date;
  -- fall back to the earliest snapshot if none precede it.
  best_rate AS (
    SELECT
      s.unique_id,
      COALESCE(
        -- Most recent snapshot on or before accounting_date
        (
          SELECT r.conversion_amount
          FROM exchange_rates r
          WHERE r.currency_code = s.currency_code
            AND r.snapshot_date <= s.accounting_date
          ORDER BY r.snapshot_date DESC
          LIMIT 1
        ),
        -- Fallback: earliest snapshot after accounting_date
        (
          SELECT r.conversion_amount
          FROM exchange_rates r
          WHERE r.currency_code = s.currency_code
          ORDER BY r.snapshot_date ASC
          LIMIT 1
        )
      ) AS conversion_amount,
      COALESCE(m.minor_unit, 2) AS minor_unit  -- default to 2 (cents) if unknown
    FROM seller_daily_transaction_summary s
    LEFT JOIN currency_minor_units m
      ON m.currency_code = s.currency_code
  )
SELECT
  s.*,
  r.conversion_amount                                                     AS exchange_rate_used,
  r.minor_unit,

  -- Sales (positive transactions)
  (s.positive_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS positive_txn_value_usd,
  (s.positive_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS positive_tax_value_usd,
  (s.undercollected_positive_value / POWER(10, r.minor_unit)) / r.conversion_amount AS undercollected_positive_value_usd,
  (s.overcollected_positive_value  / POWER(10, r.minor_unit)) / r.conversion_amount AS overcollected_positive_value_usd,

  -- Refunds (negative transactions)
  (s.negative_txn_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS negative_txn_value_usd,
  (s.negative_tax_value    / POWER(10, r.minor_unit)) / r.conversion_amount  AS negative_tax_value_usd,
  (s.undercollected_negative_value / POWER(10, r.minor_unit)) / r.conversion_amount AS undercollected_negative_value_usd,
  (s.overcollected_negative_value  / POWER(10, r.minor_unit)) / r.conversion_amount AS overcollected_negative_value_usd,

  -- Discrepancy (all transactions)
  (s.discrepancy_value          / POWER(10, r.minor_unit)) / r.conversion_amount AS discrepancy_value_usd,
  (s.discrepancy_absolute_value / POWER(10, r.minor_unit)) / r.conversion_amount AS discrepancy_absolute_value_usd

FROM seller_daily_transaction_summary s
JOIN best_rate r ON r.unique_id = s.unique_id
