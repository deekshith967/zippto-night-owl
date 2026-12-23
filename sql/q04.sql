-- Question 4: average order value (GMV before discounts) since launch, night and day.
WITH recent AS (
    SELECT
        gmv,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT
    period,
    count(*) AS orders,
    sum(gmv)::DOUBLE AS gmv,
    sum(gmv)::DOUBLE / count(*) AS average_order_value
FROM recent
GROUP BY period
ORDER BY period DESC;  -- night, then day
