
SELECT
    symbol,
    trade_date,
    COUNT(*) AS quantidade
FROM {{ source('raw_market_data', 'stocks') }}
GROUP BY
    symbol,
    trade_date
HAVING COUNT(*) > 1
