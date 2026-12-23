-- Question 5: orders delivered within the promised minutes since launch, night and day.
-- An order delivered exactly at the promised minute is on time.
WITH recent AS (
    SELECT
        delivered_minutes <= promised_minutes AS on_time,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT
    period,
    count(*) AS orders,
    count(*) FILTER (WHERE on_time) AS on_time_orders,
    100 * count(*) FILTER (WHERE on_time) / count(*) AS on_time_pct
FROM recent
GROUP BY period
ORDER BY period DESC;  -- night, then day
