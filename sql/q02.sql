-- Question 2: net GMV (GMV minus refunds) by city since launch, highest first.
WITH by_city AS (
    SELECT
        city,
        sum(gmv) AS gmv,
        sum(refund_amount) AS refunds,
        sum(gmv) - sum(refund_amount) AS net_gmv
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY city
)
SELECT
    rank() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    gmv::DOUBLE AS gmv,
    refunds::DOUBLE AS refunds,
    net_gmv::DOUBLE AS net_gmv
FROM by_city
ORDER BY city_rank, city;
