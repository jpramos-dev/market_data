DROP VIEW IF EXISTS vw_market_daily;

CREATE VIEW vw_market_daily AS
SELECT
    s.symbol,
    s.trade_date,
    s.open,
    s.high,
    s.low,
    s.close,
    s.adjusted_close,
    s.volume,

    -- Daily return (%) on the adjusted close, which accounts for dividends and splits
    ROUND((s.adjusted_close / NULLIF(LAG(s.adjusted_close) OVER w, 0) - 1) * 100, 4) AS daily_return_pct,

    -- Selic daily rate (% per day, series 11) and its annualized equivalent (252 business days)
    sel.value                                                 AS selic_daily_pct,
    ROUND((POWER(1 + sel.value / 100, 252) - 1) * 100, 2)     AS selic_annual_pct,

    -- USD/BRL (sell)
    usd.value                                                 AS dolar,

    -- IPCA monthly variation (%) and the reference month it belongs to
    ip.value                                                  AS ipca_month_pct,
    ip.date                                                   AS ipca_ref_date,

    -- Moving averages of the close, in trading days (only shown once the window is full)
    CASE WHEN COUNT(*) OVER w7  = 7  THEN ROUND(AVG(s.close) OVER w7, 2)  END AS ma_7,
    CASE WHEN COUNT(*) OVER w20 = 20 THEN ROUND(AVG(s.close) OVER w20, 2) END AS ma_20
FROM stocks s
-- As-of joins: latest indicator value on or before the trade date.
-- The date bounds avoid pairing a price with stale data (weekends and holidays are tolerated).
LEFT JOIN LATERAL (
    SELECT i.value
    FROM indicators i
    WHERE i.indicator = 'selic'
      AND i.date <= s.trade_date
      AND i.date >  s.trade_date - 7
    ORDER BY i.date DESC
    LIMIT 1
) sel ON TRUE
LEFT JOIN LATERAL (
    SELECT i.value
    FROM indicators i
    WHERE i.indicator = 'dolar'
      AND i.date <= s.trade_date
      AND i.date >  s.trade_date - 7
    ORDER BY i.date DESC
    LIMIT 1
) usd ON TRUE
LEFT JOIN LATERAL (
    SELECT i.value, i.date
    FROM indicators i
    WHERE i.indicator = 'ipca'
      AND i.date <= s.trade_date
      AND i.date >  s.trade_date - 62
    ORDER BY i.date DESC
    LIMIT 1
) ip ON TRUE
WINDOW
    w   AS (PARTITION BY s.symbol ORDER BY s.trade_date),
    w7  AS (PARTITION BY s.symbol ORDER BY s.trade_date ROWS BETWEEN 6  PRECEDING AND CURRENT ROW),
    w20 AS (PARTITION BY s.symbol ORDER BY s.trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW);