SELECT
    symbol,
    trade_date,
    COUNT(*) AS quantidade
FROM {{ ref('market_daily_dbt') }}
GROUP BY
    symbol,
    trade_date
HAVING COUNT(*) > 1
