-- Independent recalculation of the dashboard's grouped tables.
--
-- It reads the files that were supplied, not a table from Python, and reaches each number a
-- different way:
--
--   step                Python                              here
--   orders              the clean table of M1               cleaned by tables.sql
--   money               floating point                      exact decimals
--   shared store cost   each order's part, added up         the hour's part of a store's night
--   repeat customers    each customer's orders, counted     each order's week and the weeks of
--                       again for every range of weeks      the customer's two orders before it
--
-- Shared with Python on purpose: the supplied files, the approved cleaning rules, definitions
-- and costs. Which repeat rates are hidden is decided in Python and checked in disclosure.py.
--
-- Run tables.sql first: it loads and cleans the inputs.

CREATE OR REPLACE TEMP TABLE sales AS
SELECT
    o.order_id,
    o.customer_id,
    e.experiment_group,
    u.store_id,
    o.city,
    o.order_time_ist::DATE AS order_date,
    date_diff('day', DATE '2026-08-03', o.order_time_ist::DATE) // 7 + 1 AS week,
    CASE WHEN h.hour < 4 THEN 'night' ELSE 'day' END AS period,
    CASE
        WHEN h.hour < 4 THEN '0' || h.hour
        WHEN h.hour < 6 THEN '04-05'
        WHEN h.hour < 12 THEN '06-11'
        WHEN h.hour < 17 THEN '12-16'
        WHEN h.hour < 22 THEN '17-21'
        ELSE '22-23'
    END AS hour_band,
    o.gmv,
    c.goods_rate * (o.gmv - o.discount) + o.delivery_fee - h.rider_cost - c.packaging AS earned,
    (o.delivered_minutes <= o.promised_minutes)::INTEGER AS on_time
FROM clean_orders AS o
JOIN unique_orders AS u ON u.order_id = o.order_id
JOIN experiment_users AS e ON e.customer_id = o.customer_id
JOIN rider_costs AS h ON h.hour = extract(hour FROM o.order_time_ist)
CROSS JOIN costs AS c;

CREATE OR REPLACE TEMP TABLE sql_day_hours AS
SELECT
    city, hour_band, week, experiment_group,
    count(*) AS orders, sum(gmv)::DOUBLE AS gmv, sum(earned)::DOUBLE AS direct_contribution,
    sum(on_time) AS on_time_orders
FROM sales
WHERE period = 'day'
GROUP BY ALL;

-- What one hour of one store's night is charged: the night cost times its part of the orders.
CREATE OR REPLACE TEMP TABLE hour_costs AS
SELECT
    s.city, s.hour_band, s.week,
    sum(c.night_store::DOUBLE * s.orders / s.whole_night) AS store_cost
FROM (
    SELECT
        city, store_id, order_date, week, hour_band,
        count(*) AS orders,
        sum(count(*)) OVER (PARTITION BY store_id, order_date) AS whole_night
    FROM sales
    WHERE period = 'night'
    GROUP BY city, store_id, order_date, week, hour_band
) AS s
CROSS JOIN costs AS c
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_night_hours AS
SELECT t.*, h.store_cost
FROM (
    SELECT
        city, hour_band, week,
        count(*) AS orders, sum(gmv)::DOUBLE AS gmv,
        sum(earned)::DOUBLE AS direct_contribution, sum(on_time) AS on_time_orders
    FROM sales
    WHERE period = 'night'
    GROUP BY ALL
) AS t
JOIN hour_costs AS h USING (city, hour_band, week);

CREATE OR REPLACE TEMP TABLE sql_night_groups AS
SELECT
    city, week, experiment_group,
    count(*) AS orders, sum(gmv)::DOUBLE AS gmv, sum(earned)::DOUBLE AS direct_contribution,
    sum(on_time) AS on_time_orders
FROM sales
WHERE period = 'night'
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_night_blocks AS
SELECT
    city, hour_band,
    CASE WHEN week <= 12 THEN 9 ELSE 13 END AS first_week,
    CASE WHEN week <= 12 THEN 12 ELSE 16 END AS last_week,
    experiment_group,
    count(*) AS orders, sum(gmv)::DOUBLE AS gmv, sum(earned)::DOUBLE AS direct_contribution,
    sum(on_time) AS on_time_orders
FROM sales
WHERE period = 'night'
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_stores AS
SELECT
    city, store_id, period, week, experiment_group,
    count(*) AS orders, sum(gmv)::DOUBLE AS gmv, sum(earned)::DOUBLE AS direct_contribution,
    sum(on_time) AS on_time_orders
FROM sales
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_store_costs AS
SELECT
    s.city, s.store_id,
    date_diff('day', DATE '2026-08-03', n.night::DATE) // 7 + 1 AS week,
    (count(*) * any_value(c.night_store))::DOUBLE AS store_cost
FROM stores AS s
CROSS JOIN costs AS c
CROSS JOIN service_dates AS d
CROSS JOIN LATERAL unnest(
    generate_series(d.first_night::TIMESTAMP, d.last_night::TIMESTAMP, INTERVAL 1 DAY)
) AS n (night)
WHERE s.night_enabled = 'True'
GROUP BY ALL;

-- --- Repeat customers ------------------------------------------------------------------------

-- Every choice of hours and city that an order belongs to: all hours, night or day, and its own
-- band, each for its own city and for all cities.
CREATE OR REPLACE TEMP TABLE by_choice AS
SELECT unnest(['all hours', period, hour_band]) AS hours, p.place, s.*
FROM sales AS s
CROSS JOIN LATERAL (VALUES (s.city), ('all cities')) AS p (place);

-- A range of weeks counts a customer at their first order in it, and a repeat customer at
-- their second. An order is the first if the order before it falls before the range.
CREATE OR REPLACE TEMP TABLE order_steps AS
SELECT hours, place, experiment_group, week, one_before, two_before, count(*) AS orders
FROM (
    SELECT
        hours, place, experiment_group, week,
        coalesce(lag(week, 1) OVER in_time, 0) AS one_before,
        coalesce(lag(week, 2) OVER in_time, 0) AS two_before
    FROM by_choice
    WINDOW in_time AS (PARTITION BY hours, place, customer_id ORDER BY week, order_id)
)
GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE sql_repeat_counts AS
SELECT
    s.hours,
    s.place AS city,
    coalesce(s.experiment_group, 'everyone') AS experiment_group,
    r.first_week,
    r.last_week,
    sum(s.orders) FILTER (WHERE s.one_before < r.first_week) AS customers,
    coalesce(sum(s.orders) FILTER (
        WHERE s.one_before >= r.first_week AND s.two_before < r.first_week
    ), 0) AS repeat_customers
FROM order_steps AS s
JOIN (
    SELECT a.range AS first_week, b.range AS last_week
    FROM range(1, 17) AS a, range(1, 17) AS b
    WHERE a.range <= b.range
) AS r ON s.week BETWEEN r.first_week AND r.last_week
GROUP BY s.hours, s.place, r.first_week, r.last_week, ROLLUP (s.experiment_group);
