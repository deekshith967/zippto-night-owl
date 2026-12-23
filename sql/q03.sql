-- Question 3: night orders as a share of all orders since launch.
WITH counts AS (
    SELECT
        count(*) FILTER (WHERE extract(hour FROM order_time_ist) < 4) AS night_orders,
        count(*) AS all_orders
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT night_orders, all_orders, 100 * night_orders / all_orders AS night_share_pct
FROM counts;
