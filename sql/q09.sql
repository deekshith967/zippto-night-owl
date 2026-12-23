-- Question 9: refunded GMV as a share of GMV since launch, night and day.
--
-- A refund belongs to the period of its order. The last column is the
-- alternative: the same refunds, placed at the time the refund was recorded.
WITH recent AS (
    SELECT
        gmv,
        refund_amount,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period,
        CASE WHEN extract(hour FROM refund_time_ist) < 4 THEN 'night' ELSE 'day' END
            AS refund_period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
),
by_order_time AS (
    SELECT period, sum(gmv)::DOUBLE AS gmv, sum(refund_amount)::DOUBLE AS refunds
    FROM recent
    GROUP BY period
),
by_refund_time AS (
    SELECT refund_period AS period, sum(refund_amount)::DOUBLE AS refunds
    FROM recent
    GROUP BY refund_period
)
SELECT
    o.period,
    o.gmv,
    o.refunds,
    100 * o.refunds / o.gmv AS refund_rate_pct,
    100 * coalesce(r.refunds, 0) / o.gmv AS rate_by_refund_time_pct
FROM by_order_time AS o
LEFT JOIN by_refund_time AS r ON r.period = o.period
ORDER BY o.period DESC;  -- night, then day
