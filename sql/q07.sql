-- Question 7: contribution margin per night order by city since launch, lowest first.
-- Costs are the same as in question 6. The first row is the answer. Ranks use six
-- decimals, so a rounding error cannot separate two equal cities.
WITH night_orders AS (
    SELECT
        o.city,
        count(*) AS orders,
        sum(
            c.goods_rate * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost - c.packaging
        ) AS contribution
    FROM clean_orders AS o
    CROSS JOIN costs AS c
    LEFT JOIN rider_costs AS r ON r.hour = extract(hour FROM o.order_time_ist)
    WHERE o.order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND extract(hour FROM o.order_time_ist) < 4
    GROUP BY o.city
),
calendar AS (
    SELECT unnest(generate_series(first_night, last_night, INTERVAL 1 DAY)) AS night
    FROM service_dates
),
store_costs AS (
    SELECT s.city, sum(c.night_store) AS store_cost
    FROM stores AS s
    CROSS JOIN calendar
    CROSS JOIN costs AS c
    WHERE s.night_enabled = 'True'
    GROUP BY s.city
),
margins AS (
    -- A left join keeps a city whose stores were open but sold nothing.
    SELECT
        s.city,
        coalesce(o.orders, 0) AS orders,
        (coalesce(o.contribution, 0) - s.store_cost)::DOUBLE AS margin
    FROM store_costs AS s
    LEFT JOIN night_orders AS o ON o.city = s.city
)
SELECT
    rank() OVER (ORDER BY round(margin / nullif(orders, 0), 6) NULLS LAST) AS margin_rank,
    city,
    orders,
    margin,
    margin / nullif(orders, 0) AS margin_per_order
FROM margins
ORDER BY margin_rank, city;
