-- Independent recalculation of the unit economics tables.
--
-- It follows the approved definitions but reaches each answer a different way
-- from the Python code, so that one mistake is unlikely to appear in both:
--
--   step                Python                              here
--   money               floating point                      exact decimals
--   nights              a pandas date range                 a generated calendar
--   cost of a group     each order's share, then summed     store-nights counted, times the cost
--   cost of an hour     each order's share, then summed     hour orders / store-night orders
--   cancelled orders    the M1 ledger                       the raw file
--
-- Before running, set these variables: orders_parquet, orders_csv, stores_csv,
-- rider_csv, cost_json, first_night, last_night.

-- --- Input ---------------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE costs AS
SELECT
    gross_margin_on_goods AS goods_rate,
    packaging_cost_per_order AS packaging,
    night_store_cost_per_store_per_night_inr AS night_store
FROM read_json(
    getvariable('cost_json'),
    columns = {
        gross_margin_on_goods: 'DECIMAL(6, 4)',
        packaging_cost_per_order: 'DECIMAL(10, 4)',
        night_store_cost_per_store_per_night_inr: 'DECIMAL(10, 4)'
    }
);

CREATE OR REPLACE TEMP TABLE rider_costs AS
SELECT hour::INTEGER AS hour, rider_cost_per_order::DECIMAL(10, 4) AS rider_cost
FROM read_csv(getvariable('rider_csv'), header = true, all_varchar = true);

CREATE OR REPLACE TEMP TABLE night_stores AS
SELECT store_id, city
FROM read_csv(getvariable('stores_csv'), header = true, all_varchar = true)
WHERE night_enabled = 'True';

CREATE OR REPLACE TEMP TABLE bands AS
SELECT * FROM (VALUES
    ('00', 0, 0), ('01', 1, 1), ('02', 2, 2), ('03', 3, 3), ('04-05', 4, 5),
    ('06-11', 6, 11), ('12-16', 12, 16), ('17-21', 17, 21), ('22-23', 22, 23)
) AS b (hour_band, first_hour, last_hour);

-- --- Orders --------------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE order_facts AS
WITH typed AS (
    SELECT
        order_id,
        store_id,
        city,
        order_time_ist::DATE AS order_date,
        extract(hour FROM order_time_ist)::INTEGER AS hour,
        order_time_ist >= getvariable('first_night')::TIMESTAMP AS since_launch,
        gmv::DECIMAL(12, 2) AS gmv,
        discount::DECIMAL(12, 2) AS discount,
        delivery_fee::DECIMAL(12, 2) AS delivery_fee,
        refund_amount::DECIMAL(12, 2) AS refund_amount,
        delivered_minutes,
        promised_minutes
    FROM read_parquet(getvariable('orders_parquet'))
)
SELECT
    t.*,
    CASE WHEN t.hour < 4 THEN 'night' ELSE 'day' END AS period,
    b.hour_band,
    date_diff('day', DATE '2026-08-03', t.order_date) // 7 + 1 AS week,
    r.rider_cost,
    c.packaging,
    c.goods_rate * (t.gmv - t.discount) AS goods_margin,
    c.goods_rate * (t.gmv - t.discount) + t.delivery_fee - r.rider_cost - c.packaging AS direct
FROM typed AS t
CROSS JOIN costs AS c
LEFT JOIN bands AS b ON t.hour BETWEEN b.first_hour AND b.last_hour
LEFT JOIN rider_costs AS r ON r.hour = t.hour;

CREATE OR REPLACE TEMP TABLE recent AS
SELECT * FROM order_facts WHERE since_launch;

-- --- Store-nights: every night store on every night, with or without orders -----

CREATE OR REPLACE TEMP TABLE sql_store_nights AS
WITH calendar AS (
    SELECT unnest(generate_series(
        getvariable('first_night')::DATE, getvariable('last_night')::DATE, INTERVAL 1 DAY
    ))::DATE AS night
),
night_totals AS (
    SELECT store_id, order_date, count(*) AS orders, sum(direct) AS direct
    FROM recent
    WHERE period = 'night'
    GROUP BY ALL
)
SELECT
    s.store_id,
    s.city,
    d.night,
    date_diff('day', DATE '2026-08-03', d.night) // 7 + 1 AS week,
    coalesce(t.orders, 0) AS orders,
    coalesce(t.direct, 0) AS direct,
    c.night_store
FROM night_stores AS s
CROSS JOIN calendar AS d
CROSS JOIN costs AS c
LEFT JOIN night_totals AS t ON t.store_id = s.store_id AND t.order_date = d.night;

-- --- Grouped tables --------------------------------------------------------------

-- One line for each table to rebuild: which orders it covers and how it is grouped.
CREATE OR REPLACE TEMP TABLE groupings AS
SELECT * FROM (VALUES
    -- table                    night  cost   period city   band   week   store
    ('period',                  false, false, true,  false, false, false, false),
    ('all_orders_by_city',      false, false, false, true,  false, false, false),
    ('all_orders_by_city_band', false, true,  false, true,  true,  false, false),
    ('night_total',             true,  true,  false, false, false, false, false),
    ('night_by_city',           true,  true,  false, true,  false, false, false),
    ('night_by_hour',           true,  true,  false, false, true,  false, false),
    ('night_by_city_hour',      true,  true,  false, true,  true,  false, false),
    ('night_by_week',           true,  true,  false, false, false, true,  false),
    ('night_by_city_week',      true,  true,  false, true,  false, true,  false),
    ('night_by_store',          true,  true,  false, true,  false, false, true)
) AS g (table_name, night_only, has_cost, by_period, by_city, by_band, by_week, by_store);

CREATE OR REPLACE TEMP TABLE order_totals AS
SELECT
    g.table_name,
    CASE WHEN g.by_period THEN o.period END AS period,
    CASE WHEN g.by_city THEN o.city END AS city,
    CASE WHEN g.by_band THEN o.hour_band END AS hour_band,
    CASE WHEN g.by_week THEN o.week END AS week,
    CASE WHEN g.by_store THEN o.store_id END AS store_id,
    count(*) AS orders,
    sum(o.gmv) AS gmv,
    sum(o.discount) AS discount,
    sum(o.goods_margin) AS goods_margin,
    sum(o.delivery_fee) AS delivery_fee,
    sum(o.rider_cost) AS rider_cost,
    sum(o.packaging) AS packaging_cost,
    sum(o.direct) AS direct_contribution,
    sum(o.refund_amount) AS refund_amount,
    sum(o.delivered_minutes) AS delivery_minutes_total,
    count(*) FILTER (WHERE o.delivered_minutes <= o.promised_minutes) AS on_time_orders,
    count(*) FILTER (WHERE o.delivered_minutes <= 10) AS within_10_orders,
    count(*) FILTER (WHERE o.delivered_minutes <= 15) AS within_15_orders
FROM recent AS o
JOIN groupings AS g ON o.period = 'night' OR NOT g.night_only
GROUP BY ALL;

-- The store cost, in two forms: whole store-nights, and split over the hours.
CREATE OR REPLACE TEMP TABLE cost_lines AS
SELECT false AS split_by_hour, city, store_id, week, NULL AS hour_band, true AS is_night,
    night_store::DOUBLE AS cost
FROM sql_store_nights
UNION ALL
SELECT true, city, store_id, week, 'idle', true,
    CASE WHEN orders = 0 THEN night_store::DOUBLE ELSE 0 END
FROM sql_store_nights
UNION ALL
SELECT true, n.city, n.store_id, n.week, o.hour_band, true,
    n.night_store::DOUBLE * count(*) / n.orders
FROM sql_store_nights AS n
JOIN recent AS o ON o.store_id = n.store_id AND o.order_date = n.night AND o.period = 'night'
GROUP BY n.city, n.store_id, n.week, n.night, n.night_store, n.orders, o.hour_band
UNION ALL
-- Every band in every city, at no cost, so that an hour without orders still shows.
SELECT true, s.city, s.store_id, NULL, b.hour_band, b.last_hour < 4, 0
FROM night_stores AS s
CROSS JOIN bands AS b;

CREATE OR REPLACE TEMP TABLE cost_totals AS
SELECT
    g.table_name,
    NULL::VARCHAR AS period,
    CASE WHEN g.by_city THEN c.city END AS city,
    CASE WHEN g.by_band THEN c.hour_band END AS hour_band,
    CASE WHEN g.by_week THEN c.week END AS week,
    CASE WHEN g.by_store THEN c.store_id END AS store_id,
    sum(c.cost) AS store_cost
FROM cost_lines AS c
JOIN groupings AS g
    ON g.has_cost AND g.by_band = c.split_by_hour AND (c.is_night OR NOT g.night_only)
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_groups AS
WITH joined AS (
    SELECT
        coalesce(o.table_name, c.table_name) AS table_name,
        coalesce(o.period, c.period) AS period,
        coalesce(o.city, c.city) AS city,
        coalesce(o.hour_band, c.hour_band) AS hour_band,
        coalesce(o.week, c.week) AS week,
        coalesce(o.store_id, c.store_id) AS store_id,
        coalesce(o.orders, 0) AS orders,
        coalesce(o.gmv, 0) AS gmv,
        coalesce(o.discount, 0) AS discount,
        coalesce(o.goods_margin, 0) AS goods_margin,
        coalesce(o.delivery_fee, 0) AS delivery_fee,
        coalesce(o.rider_cost, 0) AS rider_cost,
        coalesce(o.packaging_cost, 0) AS packaging_cost,
        coalesce(o.direct_contribution, 0) AS direct_contribution,
        coalesce(o.refund_amount, 0) AS refund_amount,
        coalesce(o.delivery_minutes_total, 0) AS delivery_minutes_total,
        coalesce(o.on_time_orders, 0) AS on_time_orders,
        coalesce(o.within_10_orders, 0) AS within_10_orders,
        coalesce(o.within_15_orders, 0) AS within_15_orders,
        coalesce(c.store_cost, 0) AS store_cost
    FROM order_totals AS o
    FULL JOIN cost_totals AS c
        ON c.table_name = o.table_name
        AND c.period IS NOT DISTINCT FROM o.period
        AND c.city IS NOT DISTINCT FROM o.city
        AND c.hour_band IS NOT DISTINCT FROM o.hour_band
        AND c.week IS NOT DISTINCT FROM o.week
        AND c.store_id IS NOT DISTINCT FROM o.store_id
)
SELECT
    j.*,
    gmv - refund_amount AS net_gmv,
    gmv::DOUBLE / nullif(orders, 0) AS gmv_per_order,
    discount::DOUBLE / nullif(orders, 0) AS discount_per_order,
    goods_margin::DOUBLE / nullif(orders, 0) AS goods_margin_per_order,
    delivery_fee::DOUBLE / nullif(orders, 0) AS delivery_fee_per_order,
    rider_cost::DOUBLE / nullif(orders, 0) AS rider_cost_per_order,
    packaging_cost::DOUBLE / nullif(orders, 0) AS packaging_cost_per_order,
    direct_contribution::DOUBLE / nullif(orders, 0) AS direct_contribution_per_order,
    100 * refund_amount::DOUBLE / nullif(gmv, 0)::DOUBLE AS refund_rate_pct,
    100.0::DOUBLE * on_time_orders / nullif(orders, 0) AS on_time_pct,
    100.0::DOUBLE * within_10_orders / nullif(orders, 0) AS within_10_pct,
    100.0::DOUBLE * within_15_orders / nullif(orders, 0) AS within_15_pct,
    delivery_minutes_total::DOUBLE / nullif(orders, 0) AS average_minutes,
    direct_contribution::DOUBLE - store_cost AS margin,
    store_cost / nullif(orders, 0) AS store_cost_per_order,
    (direct_contribution::DOUBLE - store_cost) / nullif(orders, 0) AS margin_per_order,
    direct_contribution::DOUBLE - store_cost - k.goods_rate::DOUBLE * refund_amount::DOUBLE
        AS margin_after_22pct_refunds,
    direct_contribution::DOUBLE - store_cost - refund_amount::DOUBLE
        AS margin_after_100pct_refunds,
    (direct_contribution::DOUBLE - store_cost - k.goods_rate::DOUBLE * refund_amount::DOUBLE)
        / nullif(orders, 0) AS margin_after_22pct_refunds_per_order,
    (direct_contribution::DOUBLE - store_cost - refund_amount::DOUBLE)
        / nullif(orders, 0) AS margin_after_100pct_refunds_per_order
FROM joined AS j
CROSS JOIN costs AS k;

-- --- Tables with their own shape ---------------------------------------------------

CREATE OR REPLACE TEMP TABLE sql_hour_views AS
WITH equal_split AS (
    SELECT sum(night_store)::DOUBLE / 4 AS hour_cost FROM sql_store_nights
)
SELECT
    h.hour_band,
    h.orders,
    h.direct_contribution,
    h.direct_contribution_per_order,
    h.store_cost AS official_store_cost,
    h.margin AS official_margin,
    h.margin_per_order AS official_margin_per_order,
    CASE WHEN h.hour_band = 'idle' THEN 0 ELSE e.hour_cost END AS equal_hours_store_cost,
    h.direct_contribution::DOUBLE - CASE WHEN h.hour_band = 'idle' THEN 0 ELSE e.hour_cost END
        AS equal_hours_margin,
    (h.direct_contribution::DOUBLE - e.hour_cost) / nullif(h.orders, 0)
        AS equal_hours_margin_per_order
FROM sql_groups AS h
CROSS JOIN equal_split AS e
WHERE h.table_name = 'night_by_hour';

CREATE OR REPLACE TEMP TABLE sql_break_even AS
SELECT
    CASE WHEN grouping(city) = 1 THEN 'All' ELSE city END AS city,
    sum(orders) AS orders,
    count(*) AS store_nights,
    min(orders) AS fewest_orders,
    median(orders) AS median_orders,
    max(orders) AS most_orders,
    count(*) FILTER (WHERE direct >= night_store) AS store_nights_covering_cost,
    sum(direct)::DOUBLE / nullif(sum(orders), 0) AS direct_contribution_per_order,
    sum(orders)::DOUBLE / count(*) AS orders_per_store_night,
    CASE WHEN sum(direct) > 0
        THEN any_value(night_store)::DOUBLE * sum(orders) / sum(direct)::DOUBLE
    END AS break_even_orders
FROM sql_store_nights
GROUP BY GROUPING SETS ((), (city));

CREATE OR REPLACE TEMP TABLE sql_store_scenario AS
WITH nightly AS (
    SELECT city, night, sum(orders) AS orders, sum(direct) AS direct
    FROM sql_store_nights
    GROUP BY ALL
),
seen AS (
    SELECT quantile_cont(orders, 0.95) AS usually_at_most, max(orders) AS busiest
    FROM sql_store_nights
),
today AS (
    SELECT city, count(*) AS stores FROM night_stores GROUP BY city
)
SELECT
    n.city,
    s.stores,
    s.stores = any_value(t.stores) AS is_today,
    sum(n.orders) AS orders,
    sum(n.direct)::DOUBLE - s.stores * count(*) * any_value(c.night_store)::DOUBLE AS margin,
    avg(n.orders) / s.stores AS orders_per_store_night,
    avg(n.orders) / s.stores > any_value(seen.usually_at_most) AS rarely_seen,
    count(*) FILTER (WHERE n.orders > seen.busiest * s.stores) AS nights_above_busiest,
    (sum(n.direct)::DOUBLE - s.stores * count(*) * any_value(c.night_store)::DOUBLE)
        / nullif(sum(n.orders), 0) AS margin_per_order
FROM nightly AS n
JOIN today AS t ON t.city = n.city
CROSS JOIN (SELECT unnest([4, 3, 2]) AS stores) AS s
CROSS JOIN seen
CROSS JOIN costs AS c
GROUP BY n.city, s.stores;

-- Cancelled orders, straight from the raw file: one row for each order, no test orders.
CREATE OR REPLACE TEMP TABLE sql_cancelled AS
WITH placed AS (
    SELECT DISTINCT
        order_id,
        store_id,
        CASE
            WHEN created_at LIKE '%Z' THEN created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata'
            ELSE created_at::TIMESTAMP
        END AS order_time_ist
    FROM read_csv(
        getvariable('orders_csv'),
        header = true, all_varchar = true, delim = ',', quote = '"', nullstr = '\N'
    )
    WHERE status = 'CANCELLED' AND order_id NOT LIKE 'T%'
)
SELECT
    p.*,
    s.city,  -- from the store, because the city on the order has several spellings
    b.hour_band,
    CASE WHEN extract(hour FROM p.order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period,
    date_diff('day', DATE '2026-08-03', p.order_time_ist::DATE) // 7 + 1 AS week,
    p.order_time_ist >= getvariable('first_night')::TIMESTAMP AS since_launch
FROM placed AS p
LEFT JOIN read_csv(getvariable('stores_csv'), header = true, all_varchar = true) AS s
    ON s.store_id = p.store_id
LEFT JOIN bands AS b
    ON extract(hour FROM p.order_time_ist) BETWEEN b.first_hour AND b.last_hour;

CREATE OR REPLACE TEMP TABLE sql_cancellations AS
WITH counted AS (
    SELECT period, count(*) AS cancelled_orders
    FROM sql_cancelled
    WHERE since_launch
    GROUP BY ALL
)
SELECT
    d.period,
    d.orders AS delivered_orders,
    coalesce(c.cancelled_orders, 0) AS cancelled_orders,
    100.0::DOUBLE * coalesce(c.cancelled_orders, 0)
        / (d.orders + coalesce(c.cancelled_orders, 0)) AS cancelled_pct
FROM sql_groups AS d
LEFT JOIN counted AS c ON c.period = d.period
WHERE d.table_name = 'period';
