-- Figures of the Unit economics, Cities and fee, Experiment and Data quality pages, counted again
-- from the supplied files. Of the Experiment page, only the groups and the parts of the money are
-- here: its other figures were recalculated for M4. Only tests/test_page_figures_real.py runs it.
--
-- It uses no table, query or Python code of the project. Where it can, it takes another way:
--   copies of an order    the first row in the file, not DISTINCT over all values
--   city of an order      the city of its store, not its spelling
--   UTC                   the Z at the end, plus 330 minutes, not a time zone database
--   test orders, refunds  the form of the order ID, not the flag or the status
--   store cost of an hour nights of a store times ₹2,300, split by orders of that store and night
--
-- Set the variable raw_dir first. The result has one row for each figure.

CREATE TEMP TABLE lines AS
SELECT *, row_number() OVER () AS line
FROM read_csv(getvariable('raw_dir') || '/orders.csv', header = true, all_varchar = true,
    parallel = false);

CREATE TEMP TABLE firsts AS
SELECT * FROM lines
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY line) = 1;

CREATE TEMP TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -gmv::DECIMAL(12, 2) AS refund
FROM firsts WHERE order_id LIKE '%-R';

-- Every row with its time in India.
CREATE TEMP TABLE moments AS
SELECT
    *,
    replace(replace(created_at, 'T', ' '), 'Z', '')::TIMESTAMP
        + to_minutes(CASE WHEN created_at LIKE '%Z' THEN 330 ELSE 0 END) AS placed
FROM lines;

-- The two copies of an order side by side. The store has the city, so its spelling is left out.
CREATE TEMP TABLE pairs AS
SELECT
    one.city <> two.city AS city,
    one.created_at <> two.created_at AS moment,
    one.source_system <> two.source_system AS source,
    row(one.placed, one.store_id, one.customer_id, one.rider_id, one.status, one.gmv, one.discount,
        one.delivery_fee, one.promo_code, one.promised_minutes, one.delivered_minutes, one.is_test)
    IS DISTINCT FROM
    row(two.placed, two.store_id, two.customer_id, two.rider_id, two.status, two.gmv, two.discount,
        two.delivery_fee, two.promo_code, two.promised_minutes, two.delivered_minutes, two.is_test)
        AS disagree
FROM moments AS one JOIN moments AS two ON one.order_id = two.order_id AND one.line < two.line;

CREATE TEMP TABLE placed_orders AS
SELECT * FROM moments
WHERE regexp_full_match(order_id, 'O[0-9]+')
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY line) = 1;

CREATE TEMP TABLE rider AS
SELECT hour::INTEGER AS hour, rider_cost_per_order::DECIMAL(10, 2) AS rider
FROM read_csv(getvariable('raw_dir') || '/cost_rider_by_hour.csv', header = true,
    all_varchar = true);

CREATE TEMP TABLE stores AS
SELECT store_id, city, night_enabled = 'True' AS at_night
FROM read_csv(getvariable('raw_dir') || '/stores.csv', header = true, all_varchar = true);

CREATE TEMP TABLE delivered AS
WITH timed AS (
    SELECT
        f.*,
        replace(replace(f.created_at, 'T', ' '), 'Z', '')::TIMESTAMP
            + to_minutes(CASE WHEN f.created_at LIKE '%Z' THEN 330 ELSE 0 END) AS placed
    FROM firsts AS f
    WHERE regexp_full_match(f.order_id, 'O[0-9]+') AND f.status <> 'CANCELLED'
)
SELECT
    t.order_id, t.customer_id, t.store_id, s.city, t.placed,
    extract(hour FROM t.placed)::INTEGER AS hour,
    t.placed >= TIMESTAMP '2026-09-28' AS since_launch,
    t.gmv::DECIMAL(12, 2) AS gmv,
    t.discount::DECIMAL(12, 2) AS discount,
    t.delivery_fee::DECIMAL(12, 2) AS fee,
    r.rider,
    coalesce(b.refund, 0) AS refund,
    0.22 * (t.gmv::DECIMAL(12, 2) - t.discount::DECIMAL(12, 2)) + t.delivery_fee::DECIMAL(12, 2)
        - r.rider - 7 AS direct
FROM timed AS t
JOIN stores AS s USING (store_id)
JOIN rider AS r ON r.hour = extract(hour FROM t.placed)
LEFT JOIN refunds AS b USING (order_id);

CREATE TEMP TABLE nights AS
SELECT *, 2300.0 / count(*) OVER (PARTITION BY store_id, placed::DATE) AS store_share
FROM delivered WHERE since_launch AND hour < 4;

-- Every assigned user, also those without a night order.
CREATE TEMP TABLE users AS
SELECT
    c.customer_id, c.city, a.experiment_group AS fee_group,
    coalesce(sum(n.direct), 0)::DOUBLE AS direct,
    coalesce(sum(n.refund), 0)::DOUBLE AS refund,
    count(n.order_id) AS orders
FROM read_csv(getvariable('raw_dir') || '/customers.csv', header = true, all_varchar = true) AS c
JOIN read_csv(getvariable('raw_dir') || '/experiment_assignment.csv', header = true,
    all_varchar = true) AS a USING (customer_id)
LEFT JOIN nights AS n USING (customer_id)
GROUP BY ALL;

CREATE TEMP TABLE views AS
SELECT * FROM (VALUES ('before', 0.0), ('some', 0.22), ('all', 1.0)) AS v (view_name, lost);

CREATE TEMP TABLE stops AS
SELECT city, store_id, placed::DATE AS night, count(*) AS orders, sum(direct) AS direct
FROM nights GROUP BY ALL;

-- One row for each figure ------------------------------------------------------------------

CREATE TEMP TABLE figures AS
WITH periods AS (
    SELECT CASE WHEN hour < 4 THEN 'night' ELSE 'day' END AS period, * FROM delivered
    WHERE since_launch
),
steps AS (
    SELECT
        period, count(*)::DOUBLE AS orders, sum(gmv)::DOUBLE AS gmv,
        sum(discount)::DOUBLE AS discount, sum(gmv - discount)::DOUBLE AS net,
        sum(0.22 * (gmv - discount))::DOUBLE AS margin, sum(fee)::DOUBLE AS fee,
        sum(rider)::DOUBLE AS rider, 7.0 * count(*)::DOUBLE AS packaging,
        sum(direct)::DOUBLE AS direct
    FROM periods GROUP BY period
)
SELECT 'step' AS figure, period AS a, name AS b, value
FROM (UNPIVOT steps ON orders, gmv, discount, net, margin, fee, rider, packaging, direct)
UNION ALL
SELECT 'hour before', city, lpad(hour::VARCHAR, 2, '0'), avg(direct)::DOUBLE
FROM nights GROUP BY city, hour
UNION ALL
SELECT 'hour after', city, lpad(hour::VARCHAR, 2, '0'), avg(direct - store_share)::DOUBLE
FROM nights GROUP BY city, hour
UNION ALL
SELECT 'city', city, 'orders', count(*) FROM nights GROUP BY city
UNION ALL
SELECT 'city', city, 'before', avg(direct)::DOUBLE FROM nights GROUP BY city
UNION ALL
SELECT 'left', n.city, v.view_name,
    sum(n.direct - v.lost * n.refund)::DOUBLE
    - 2300.0 * 56 * (SELECT count(*) FROM stores AS s WHERE s.at_night AND s.city = n.city)
FROM nights AS n CROSS JOIN views AS v GROUP BY n.city, v.view_name
UNION ALL
SELECT 'covering nights', city, '', count(*) FILTER (direct >= 2300) FROM stops GROUP BY city
UNION ALL
SELECT 'store nights', city, '', 56 * count(*) FROM stores WHERE at_night GROUP BY city
UNION ALL
SELECT 'users', city, '', count(*) FROM users GROUP BY city
UNION ALL
SELECT 'sample ' || part, city || ' ' || fee_group, view_name, value
FROM (
    SELECT
        u.city, u.fee_group, v.view_name,
        unnest(['size', 'mean', 'spread']) AS part,
        unnest([
            count(*)::DOUBLE,
            avg(u.direct - v.lost * u.refund),
            stddev_samp(u.direct - v.lost * u.refund)
        ]) AS value
    FROM users AS u CROSS JOIN views AS v GROUP BY u.city, u.fee_group, v.view_name
)
UNION ALL
SELECT 'group', fee_group, part, value
FROM (
    SELECT
        fee_group,
        unnest(['users', 'orders', 'direct', 'mean', 'spread']) AS part,
        unnest([
            count(*)::DOUBLE, sum(orders)::DOUBLE, sum(direct), avg(direct), stddev_samp(direct)
        ]) AS value
    FROM users GROUP BY fee_group
)
UNION ALL
SELECT 'data', 'raw rows', '', count(*) FROM lines
UNION ALL
SELECT 'data', 'UTC rows', '', count(*) FROM lines WHERE created_at LIKE '%Z'
UNION ALL
SELECT 'data', 'order IDs', '', count(*) FROM firsts
UNION ALL
SELECT 'data', 'test rows', '', count(*) FROM lines
WHERE NOT regexp_full_match(order_id, 'O[0-9]+(-R)?')
UNION ALL
SELECT 'data', 'test orders', '', count(*) FROM firsts
WHERE NOT regexp_full_match(order_id, 'O[0-9]+(-R)?')
UNION ALL
SELECT 'data', 'refund rows', '', count(*) FROM lines WHERE order_id LIKE '%-R'
UNION ALL
SELECT 'data', 'refunds', '', count(*) FROM refunds
UNION ALL
SELECT 'data', 'cancelled rows', '', count(*) FROM lines WHERE status = 'CANCELLED'
UNION ALL
SELECT 'data', 'clean orders', '', count(*) FROM delivered
UNION ALL
SELECT 'data', 'clean sales', '', sum(gmv)::DOUBLE FROM delivered
UNION ALL
SELECT 'data', 'clean refunds', '', sum(refund)::DOUBLE FROM delivered
UNION ALL
SELECT 'data', 'second copies, sales', '', sum(l.gmv::DECIMAL(12, 2))::DOUBLE
FROM lines AS l ANTI JOIN firsts AS f USING (line)
WHERE regexp_full_match(l.order_id, 'O[0-9]+') AND l.status = 'DELIVERED'
UNION ALL
SELECT 'data', 'second copies, refunds', '', -sum(l.gmv::DECIMAL(12, 2))::DOUBLE
FROM lines AS l ANTI JOIN firsts AS f USING (line) WHERE l.order_id LIKE '%-R'
UNION ALL
-- Of the copy that the project keeps, the one from the app. Another copy gives another count,
-- because the two were written in different time zones.
SELECT 'data', 'early at night if not converted', '', count(*)
FROM (
    SELECT * FROM lines
    QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system = 'app' DESC, line) = 1
)
WHERE regexp_full_match(order_id, 'O[0-9]+') AND status <> 'CANCELLED'
    AND substr(created_at, 1, 10) < '2026-09-28' AND substr(created_at, 12, 2) < '04'
UNION ALL
SELECT 'data', 'early at night', '', count(*) FROM delivered WHERE NOT since_launch AND hour < 4
UNION ALL
SELECT 'data', 'city rows', '', count(*)
FROM lines AS l JOIN stores AS s USING (store_id) WHERE l.city <> s.city
UNION ALL
SELECT 'data', 'cancelled orders', '', count(*) FROM placed_orders WHERE status = 'CANCELLED'
UNION ALL
SELECT 'data', 'outside the weeks', '', count(*) FROM placed_orders
WHERE placed < TIMESTAMP '2026-08-03' OR placed >= TIMESTAMP '2026-11-23'
UNION ALL
SELECT 'data', 'markers of a test that disagree', '', count(*) FROM lines
WHERE regexp_full_match(order_id, 'O[0-9]+(-R)?') = (lower(is_test) = 'true')
UNION ALL
SELECT 'pairs', name, '', value
FROM (
    SELECT
        unnest(['duplicates', 'duplicates_identical', 'duplicates_city',
            'duplicates_time_source', 'duplicates_city_time_source', 'disagree']) AS name,
        unnest([
            count(*),
            count(*) FILTER (NOT city AND NOT moment AND NOT source),
            count(*) FILTER (city AND NOT moment AND NOT source),
            count(*) FILTER (NOT city AND moment AND source),
            count(*) FILTER (city AND moment AND source),
            count(*) FILTER (disagree)
        ]) AS value
    FROM pairs
)
UNION ALL
SELECT 'data', 'close pairs', '', count(*)
FROM placed_orders AS one JOIN placed_orders AS two
    ON one.customer_id = two.customer_id AND one.order_id < two.order_id
    AND abs(date_diff('second', one.placed, two.placed)) <= 300
UNION ALL
SELECT 'days', name, '', value
FROM (
    SELECT
        unnest(['days_covered', 'min_orders_per_day', 'max_orders_per_day']) AS name,
        unnest([count(*), min(orders), max(orders)]) AS value
    FROM (SELECT count(*) AS orders FROM delivered GROUP BY placed::DATE)
)
UNION ALL
SELECT 'data', 'refunds at another time or without an order', '', count(*)
FROM moments AS r LEFT JOIN placed_orders AS o
    ON o.order_id = regexp_replace(r.order_id, '-R$', '') AND o.status = 'DELIVERED'
WHERE r.order_id LIKE '%-R' AND r.placed IS DISTINCT FROM o.placed + INTERVAL 6 HOUR;
