
SELECT
    s.symbol,
    s.trade_date,
    s.open,
    s.high,
    s.low,
    s.close,
    s.adjusted_close,
    s.volume,

    ROUND(
        (
            s.adjusted_close /
            NULLIF(LAG(s.adjusted_close) OVER w, 0::numeric) - 1
        ) * 100,
        4
    ) AS daily_return_pct,

    sel.value AS selic_daily_pct,

    ROUND(
        (
            POWER(1::numeric + sel.value / 100, 252) - 1
        ) * 100,
        2
    ) AS selic_annual_pct,

    usd.value AS dolar,
    ip.value AS ipca_month_pct,
    ip.date AS ipca_ref_date,

    CASE
        WHEN COUNT(*) OVER w7 = 7
        THEN ROUND(AVG(s.close) OVER w7, 2)
        ELSE NULL::numeric
    END AS ma_7,

    CASE
        WHEN COUNT(*) OVER w20 = 20
        THEN ROUND(AVG(s.close) OVER w20, 2)
        ELSE NULL::numeric
    END AS ma_20

FROM {{ source('raw_market_data', 'stocks') }} s

LEFT JOIN LATERAL (
    SELECT i.value
    FROM {{ source('raw_market_data', 'indicators') }} i
    WHERE i.indicator = 'selic'
      AND i.date <= s.trade_date
      AND i.date > (s.trade_date - 7)
    ORDER BY i.date DESC
    LIMIT 1
) sel ON TRUE

LEFT JOIN LATERAL (
    SELECT i.value
    FROM {{ source('raw_market_data', 'indicators') }} i
    WHERE i.indicator = 'dolar'
      AND i.date <= s.trade_date
      AND i.date > (s.trade_date - 7)
    ORDER BY i.date DESC
    LIMIT 1
) usd ON TRUE

LEFT JOIN LATERAL (
    SELECT i.value, i.date
    FROM {{ source('raw_market_data', 'indicators') }} i
    WHERE i.indicator = 'ipca'
      AND i.date <= s.trade_date
      AND i.date > (s.trade_date - 62)
    ORDER BY i.date DESC
    LIMIT 1
) ip ON TRUE

WINDOW
    w AS (
        PARTITION BY s.symbol
        ORDER BY s.trade_date
    ),

    w7 AS (
        PARTITION BY s.symbol
        ORDER BY s.trade_date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ),

    w20 AS (
        PARTITION BY s.symbol
        ORDER BY s.trade_date
        ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
    )
