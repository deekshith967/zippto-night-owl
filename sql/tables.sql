-- Reads the supplied files and cleans the orders, for q01.sql to q12.sql.
--
-- Run this file first, then any query. It needs only the supplied files, in data/raw.
-- sql/README.md gives the steps. The answers themselves are worked out in the queries.
--
-- The cleaning follows the approved rules R3 to R10 without using the Python code. The
-- answers command checks that both end with the same orders. If the files break a rule,
-- this file stops with the name of the rule, and does not make the clean orders.
--
-- The variables (raw_dir, first_night, last_night) are only needed for other folders or
-- nights.

-- Settings that would change dates, comparisons, ranks or divisions, if this session has
-- others.
SET Calendar = 'gregorian';
RESET default_collation;
RESET default_order;
RESET integer_division;

-- An earlier run in this session must not leave its rows behind if this one stops. temp.main
-- keeps this away from tables of the same name in a database of your own.
DROP TABLE IF EXISTS temp.main.raw_orders;
DROP TABLE IF EXISTS temp.main.costs;
DROP TABLE IF EXISTS temp.main.rider_costs;
DROP TABLE IF EXISTS temp.main.stores;
DROP TABLE IF EXISTS temp.main.experiment_users;
DROP TABLE IF EXISTS temp.main.service_dates;
DROP TABLE IF EXISTS temp.main.city_names;
DROP TABLE IF EXISTS temp.main.unique_orders;
DROP TABLE IF EXISTS temp.main.rule_breaks;
DROP TABLE IF EXISTS temp.main.rules_kept;
DROP TABLE IF EXISTS temp.main.clean_orders;

-- 1. The supplied files ----------------------------------------------------------------

-- Every row and every value as supplied, as text.
CREATE OR REPLACE TEMP TABLE raw_orders AS
SELECT *
FROM read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/orders.csv',
    header = true, all_varchar = true, delim = ',', quote = '"', nullstr = '\N',
    skip = 0, comment = ''  -- otherwise DuckDB may leave out lines that look odd
);

CREATE OR REPLACE TEMP TABLE costs AS
SELECT
    gross_margin_on_goods AS goods_rate,
    packaging_cost_per_order AS packaging,
    night_store_cost_per_store_per_night_inr AS night_store
FROM read_json(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/cost_sheet.json',
    columns = {
        gross_margin_on_goods: 'DECIMAL(6, 4)',
        packaging_cost_per_order: 'DECIMAL(10, 4)',
        night_store_cost_per_store_per_night_inr: 'DECIMAL(10, 4)'
    }
);

CREATE OR REPLACE TEMP TABLE rider_costs AS
SELECT hour::INTEGER AS hour, rider_cost_per_order::DECIMAL(10, 4) AS rider_cost
FROM read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/cost_rider_by_hour.csv',
    header = true, all_varchar = true
);

CREATE OR REPLACE TEMP TABLE stores AS
SELECT store_id, city, night_enabled
FROM read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/stores.csv',
    header = true, all_varchar = true
);

CREATE OR REPLACE TEMP TABLE experiment_users AS
SELECT customer_id, experiment_group
FROM read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/experiment_assignment.csv',
    header = true, all_varchar = true
);

-- The first and last night of the night service in the data.
CREATE OR REPLACE TEMP TABLE service_dates AS
SELECT
    coalesce(getvariable('first_night'), '2026-09-28')::DATE AS first_night,
    coalesce(getvariable('last_night'), '2026-11-22')::DATE AS last_night;

-- 2. Cleaning --------------------------------------------------------------------------

-- R4: every spelling in the data, in lower case and without spaces around it.
CREATE OR REPLACE TEMP TABLE city_names AS
SELECT *
FROM (VALUES
    ('bengaluru', 'Bengaluru'), ('bangalore', 'Bengaluru'), ('blr', 'Bengaluru'),
    ('mumbai', 'Mumbai'), ('bombay', 'Mumbai'),
    ('gurugram', 'Gurugram'), ('gurgaon', 'Gurugram'),
    ('hyderabad', 'Hyderabad'), ('hyd', 'Hyderabad')
) AS names (spelling, city);

-- R3 to R5: times in IST, one name for each city, and numbers instead of text. A value
-- that cannot be read becomes empty here, and step 3 stops because of it.
-- R6: DISTINCT leaves one row for each order. Copies differ only in how the time and
-- the city were written, and that difference is gone by now.
CREATE OR REPLACE TEMP TABLE unique_orders AS
SELECT DISTINCT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    n.city,
    CASE
        WHEN o.created_at LIKE '%Z'  -- UTC
            THEN try_cast(o.created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata'
        ELSE try_cast(o.created_at AS TIMESTAMP)
    END AS order_time_ist,
    o.status,
    try_cast(o.gmv AS DECIMAL(12, 2)) AS gmv,
    try_cast(o.discount AS DECIMAL(12, 2)) AS discount,
    try_cast(o.delivery_fee AS DECIMAL(12, 2)) AS delivery_fee,
    o.promo_code,
    try_cast(o.promised_minutes AS INTEGER) AS promised_minutes,
    try_cast(o.delivered_minutes AS INTEGER) AS delivered_minutes,
    o.is_test
FROM raw_orders AS o
LEFT JOIN city_names AS n ON n.spelling = lower(trim(o.city));

-- 3. Stop if the files break a rule ----------------------------------------------------

-- How many rows break each rule. IS NOT TRUE also counts rows with an empty value.
CREATE OR REPLACE TEMP TABLE rule_breaks AS
SELECT
    'R2 orders.csv has other columns, or no rows' AS rule,
    ((SELECT count(*) = 0 FROM raw_orders) OR (
        SELECT string_agg(column_name, ' ' ORDER BY column_index) IS DISTINCT FROM
            'order_id customer_id store_id rider_id city created_at source_system status gmv '
            || 'discount delivery_fee promo_code promised_minutes delivered_minutes is_test'
        FROM duckdb_columns()
        WHERE database_name = 'temp' AND table_name = 'raw_orders'
    ))::INTEGER AS broken
UNION ALL
SELECT
    'R3 time format, or time zone against source',
    count(*) FILTER (WHERE (
        CASE source_system
            WHEN 'legacy_pos' THEN regexp_full_match(
                created_at, '[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-9]{2}:[0-9]{2}Z')
            ELSE regexp_full_match(
                created_at, '[0-9]{4}-[0-9]{2}-[0-9]{2} ([01][0-9]|2[0-3]):[0-9]{2}:[0-9]{2}')
        END
        AND try_cast(created_at AS TIMESTAMP) IS NOT NULL
    ) IS NOT TRUE)
FROM raw_orders
UNION ALL
SELECT 'R4 city unknown, or not the city of the store', count(*)
FROM unique_orders AS o
LEFT JOIN stores AS s ON s.store_id = o.store_id
WHERE (o.city = s.city) IS NOT TRUE
UNION ALL
SELECT
    'R5 unexpected value',
    count(*) FILTER (WHERE (
        regexp_full_match(order_id, '[OT][0-9]{7}(-R)?')
        AND regexp_full_match(customer_id, 'C[0-9]{6}|C_TEST_QA')
        AND regexp_full_match(rider_id, 'R[A-Z]{3}[0-9]{3}')
        AND source_system IN ('app', 'legacy_pos')
        AND is_test IN ('True', 'False')
        AND status IN ('DELIVERED', 'CANCELLED', 'REFUNDED')
        AND (status = 'REFUNDED') = (order_id LIKE '%-R')
        AND regexp_full_match(
            gmv, CASE status WHEN 'REFUNDED' THEN '-' ELSE '' END || '[0-9]{1,7}(\.[0-9]{1,2})?')
        AND try_cast(gmv AS DECIMAL(12, 2)) <> 0
        AND regexp_full_match(discount, '[0-9]{1,7}(\.[0-9]{1,2})?')
        AND regexp_full_match(delivery_fee, '[0-9]{1,7}(\.[0-9]{1,2})?')
        AND regexp_full_match(promised_minutes, '[0-9]{1,3}')
        AND (regexp_full_match(delivered_minutes, '[0-9]{1,3}(\.0)?')
            OR (delivered_minutes = '' AND status <> 'DELIVERED'))
    ) IS NOT TRUE)
FROM raw_orders
UNION ALL
SELECT 'R6 copies of one order disagree', count(*) - count(DISTINCT order_id)
FROM unique_orders
UNION ALL
SELECT 'R7 markers of a test order disagree', count(*)
FROM unique_orders
WHERE (order_id LIKE 'T%') <> (is_test = 'True')
    OR (customer_id = 'C_TEST_QA') <> (is_test = 'True')
UNION ALL
SELECT 'R8 refund without a matching delivered order', count(*)
FROM unique_orders AS r
LEFT JOIN unique_orders AS o
    ON r.order_id = o.order_id || '-R'
    AND o.status = 'DELIVERED'
    AND o.customer_id = r.customer_id
    AND o.store_id = r.store_id
    AND o.rider_id = r.rider_id
    AND o.gmv >= -r.gmv
WHERE r.status = 'REFUNDED' AND r.is_test = 'False' AND o.order_id IS NULL
UNION ALL
SELECT
    'costs: one cost sheet, and one rider cost for each hour from 0 to 23',
    (SELECT count(*) <> 1
        OR count(*) FILTER (WHERE goods_rate >= 0 AND packaging >= 0 AND night_store >= 0) <> 1
        FROM costs)::INTEGER
    + (SELECT count(*) <> 24 OR count(DISTINCT hour) FILTER (
            WHERE hour BETWEEN 0 AND 23 AND rider_cost >= 0) <> 24
        FROM rider_costs)::INTEGER
UNION ALL
SELECT
    'stores: each store once, with night_enabled True or False',
    count(*) - count(DISTINCT store_id)
        + count(*) FILTER (WHERE (night_enabled IN ('True', 'False')) IS NOT TRUE)
FROM stores
UNION ALL
SELECT
    'groups: each customer once, in one of the two groups',
    (SELECT count(*) - count(DISTINCT customer_id)
        + count(*) FILTER (WHERE (experiment_group IN ('free_delivery', 'control')) IS NOT TRUE)
        FROM experiment_users)
    + (SELECT count(*) FROM unique_orders WHERE is_test = 'False'
        AND customer_id NOT IN (SELECT customer_id FROM experiment_users));

CREATE OR REPLACE TEMP TABLE rules_kept AS
SELECT
    CASE
        WHEN count(*) > 0
            THEN error('the files break a cleaning rule: ' || string_agg(rule, '; ' ORDER BY rule))
        ELSE true
    END AS all_kept
FROM rule_breaks
WHERE broken > 0;

-- 4. The clean orders ------------------------------------------------------------------

-- R7, R9, R10: delivered orders of the 16 weeks, without test and cancelled orders.
-- R8: each refund is a positive amount on its order. It never becomes an order row, and it
-- counts at the time of its order. Without rules_kept, this table cannot be made.
CREATE OR REPLACE TEMP TABLE clean_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.city,
    o.order_time_ist,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promised_minutes,
    o.delivered_minutes,
    coalesce(-r.gmv, 0)::DECIMAL(12, 2) AS refund_amount,
    r.order_time_ist AS refund_time_ist
FROM unique_orders AS o
CROSS JOIN temp.main.rules_kept
LEFT JOIN unique_orders AS r ON r.order_id = o.order_id || '-R'
WHERE o.status = 'DELIVERED'
    AND o.is_test = 'False'
    AND o.order_time_ist >= TIMESTAMP '2026-08-03 00:00:00'
    AND o.order_time_ist < TIMESTAMP '2026-11-23 00:00:00';
