-- Question 6: contribution margin per order since launch, night and day.
--
-- Every night store pays its cost on every night, including nights with no orders.
-- The data has no day store cost, so the day figure is before store costs.
-- The official margin does not deduct refunds. The last two columns show it if
-- the goods margin on refunded goods is lost, or their full value.
WITH recent AS (
    SELECT
        CASE WHEN extract(hour FROM o.order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period,
        c.goods_rate * (o.gmv - o.discount) + o.delivery_fee
            - r.rider_cost - c.packaging AS contribution,
        o.refund_amount,
        c.goods_rate * o.refund_amount AS refunded_goods_margin
    FROM clean_orders AS o
    CROSS JOIN costs AS c
    LEFT JOIN rider_costs AS r ON r.hour = extract(hour FROM o.order_time_ist)
    WHERE o.order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
),
calendar AS (
    SELECT unnest(generate_series(first_night, last_night, INTERVAL 1 DAY)) AS night
    FROM service_dates
),
store_nights AS (
    SELECT sum(c.night_store) AS total_cost
    FROM stores AS s
    CROSS JOIN calendar
    CROSS JOIN costs AS c
    WHERE s.night_enabled = 'True'
),
totals AS (
    SELECT
        period,
        count(*) AS orders,
        sum(contribution)::DOUBLE AS contribution,
        sum(refund_amount)::DOUBLE AS refunds,
        sum(refunded_goods_margin)::DOUBLE AS refunded_goods_margin,
        CASE WHEN period = 'night' THEN (SELECT total_cost::DOUBLE FROM store_nights) END
            AS store_cost
    FROM recent
    GROUP BY period
)
SELECT
    period,
    CASE WHEN period = 'night' THEN 'after night store cost' ELSE 'before store costs' END
        AS basis,
    orders,
    contribution AS contribution_before_store_cost,
    store_cost AS night_store_cost,
    (contribution - coalesce(store_cost, 0)) / orders AS margin_per_order,
    (contribution - coalesce(store_cost, 0) - refunded_goods_margin) / orders
        AS after_22pct_refunds_per_order,
    (contribution - coalesce(store_cost, 0) - refunds) / orders
        AS after_100pct_refunds_per_order
FROM totals
ORDER BY period DESC;  -- night, then day
