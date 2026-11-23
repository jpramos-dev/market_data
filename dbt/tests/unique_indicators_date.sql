
SELECT
    indicator,
    date,
    COUNT(*) AS quantidade
FROM {{ source('raw_market_data', 'indicators') }}
GROUP BY
    indicator,
    date
HAVING COUNT(*) > 1
