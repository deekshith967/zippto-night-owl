-- Question 8: of customers with a night order since launch, the share with two or more.
-- Only night orders count, both for being a customer and for repeating.
WITH customers AS (
    SELECT customer_id, count(*) AS night_orders
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND extract(hour FROM order_time_ist) < 4
    GROUP BY customer_id
)
SELECT
    count(*) AS night_customers,
    count(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
    100 * count(*) FILTER (WHERE night_orders >= 2) / nullif(count(*), 0) AS repeat_rate_pct
FROM customers;
