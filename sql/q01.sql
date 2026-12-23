-- Question 1: delivered orders after cleaning, all 16 weeks.
-- Counted from the raw file, so it does not rely on the Python cleaning.
WITH delivered AS (
    SELECT
        order_id,
        CASE
            WHEN created_at LIKE '%Z'
                THEN created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata'
            ELSE created_at::TIMESTAMP
        END AS order_time_ist
    FROM raw_orders
    WHERE status = 'DELIVERED'
        AND order_id NOT LIKE 'T%'  -- test orders
)
SELECT count(DISTINCT order_id) AS delivered_orders
FROM delivered
WHERE order_time_ist >= TIMESTAMP '2026-08-03 00:00:00'
    AND order_time_ist < TIMESTAMP '2026-11-23 00:00:00';
