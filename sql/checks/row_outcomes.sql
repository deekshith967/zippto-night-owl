-- Independent recount of the cleaning result, straight from the raw CSV files.
--
-- It follows the approved rules but reaches each answer a different way from
-- nightowl/clean.py, so that one mistake is unlikely to appear in both:
--
--   rule            Python                          here
--   time zone       adds 5 h 30 min                 time zone database
--   city            spelling map                    city of the store
--   test order      is_test flag                    order ID starts with T
--   refund          status                          order ID ends with -R
--   copy to keep    sort, then take the first row   lowest row number per source
--   money           rounded floating point          exact decimals
--
-- Before running, set the variables orders_csv and stores_csv.

CREATE OR REPLACE TEMP TABLE raw_orders AS
SELECT row_number() OVER () AS raw_row, *
FROM read_csv(
    getvariable('orders_csv'),
    header = true, all_varchar = true, parallel = false,
    delim = ',', quote = '"', nullstr = '\N'
);

CREATE OR REPLACE TEMP TABLE facts AS
SELECT
    r.raw_row,
    r.order_id,
    regexp_replace(r.order_id, '-R$', '') AS base_order_id,
    r.order_id LIKE '%-R' AS is_refund,
    r.order_id LIKE 'T%' AS is_test_order,
    r.status,
    r.customer_id,
    r.store_id,
    r.rider_id,
    s.city,
    CASE
        WHEN r.created_at LIKE '%Z'
            THEN r.created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata'
        ELSE r.created_at::TIMESTAMP
    END AS order_time_ist,
    r.created_at LIKE '%Z' AS was_utc,
    r.source_system,
    r.is_test,
    r.city AS city_raw,
    r.gmv::DECIMAL(12, 2) AS gmv,
    r.discount::DECIMAL(12, 2) AS discount,
    r.delivery_fee::DECIMAL(12, 2) AS delivery_fee,
    r.promo_code,
    r.promised_minutes::INTEGER AS promised_minutes,
    nullif(r.delivered_minutes, '')::DOUBLE::INTEGER AS delivered_minutes
FROM raw_orders AS r
LEFT JOIN read_csv(getvariable('stores_csv'), header = true, all_varchar = true) AS s
    USING (store_id);

CREATE OR REPLACE TEMP TABLE copies AS
SELECT
    order_id,
    coalesce(
        min(raw_row) FILTER (WHERE source_system = 'app'),
        min(raw_row)
    ) AS kept_raw_row
FROM facts
GROUP BY order_id;

-- A refund belongs to the window of its original order, not to its own time.
CREATE OR REPLACE TEMP TABLE row_outcomes AS
WITH original AS (
    SELECT f.order_id, f.order_time_ist
    FROM facts AS f
    JOIN copies AS c ON c.kept_raw_row = f.raw_row
    WHERE NOT f.is_refund
),
placed AS (
    SELECT
        f.*,
        c.kept_raw_row,
        o.order_time_ist >= TIMESTAMP '2026-08-03 00:00:00'
            AND o.order_time_ist < TIMESTAMP '2026-11-23 00:00:00' AS in_window
    FROM facts AS f
    JOIN copies AS c USING (order_id)
    LEFT JOIN original AS o ON o.order_id = f.base_order_id
)
SELECT
    raw_row,
    order_id,
    kept_raw_row,
    CASE
        WHEN raw_row <> kept_raw_row THEN 'duplicate'
        WHEN is_test_order THEN 'test'
        WHEN status = 'CANCELLED' THEN 'cancelled'
        WHEN in_window IS NULL THEN 'refund_without_order'
        WHEN NOT in_window THEN 'outside_window'
        WHEN is_refund THEN 'refund_attached'
        ELSE 'kept'
    END AS outcome
FROM placed;

CREATE OR REPLACE TEMP TABLE expected_orders AS
SELECT
    f.* EXCLUDE (base_order_id, is_refund, is_test_order, is_test, status, city_raw),
    coalesce(-r.gmv, 0)::DECIMAL(12, 2) AS refund_amount,
    r.order_id AS refund_order_id,
    r.order_time_ist AS refund_time_ist
FROM facts AS f
JOIN row_outcomes AS o ON o.raw_row = f.raw_row AND o.outcome = 'kept'
LEFT JOIN (
    SELECT facts.*
    FROM facts
    JOIN row_outcomes ON row_outcomes.raw_row = facts.raw_row
    WHERE row_outcomes.outcome = 'refund_attached'
) AS r ON r.base_order_id = f.order_id;

-- The two stop rules, tested again here. Both tables must be empty.

-- R6: copies of one order that disagree on any business field.
CREATE OR REPLACE TEMP TABLE conflicting_copies AS
SELECT order_id
FROM facts
GROUP BY order_id
HAVING count(DISTINCT (
    customer_id, store_id, rider_id, city, order_time_ist, status, gmv, discount,
    delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test
)) > 1;

-- R8: refunds without exactly one matching delivered order. Test refunds are
-- left out, because R7 removes them together with their test orders.
CREATE OR REPLACE TEMP TABLE bad_refunds AS
WITH unique_rows AS (
    SELECT f.* FROM facts AS f JOIN copies AS c ON c.kept_raw_row = f.raw_row
)
SELECT r.order_id
FROM unique_rows AS r
LEFT JOIN unique_rows AS o
    ON o.order_id = r.base_order_id
    AND o.status = 'DELIVERED'
    AND o.customer_id = r.customer_id
    AND o.store_id = r.store_id
    AND o.rider_id = r.rider_id
    AND o.gmv >= -r.gmv
WHERE r.is_refund AND NOT r.is_test_order
GROUP BY r.order_id
HAVING count(o.order_id) <> 1;

-- Different orders by one customer at most five minutes apart. Reported only.
CREATE OR REPLACE TEMP TABLE close_pairs AS
WITH unique_orders AS (
    SELECT f.*, o.outcome
    FROM facts AS f
    JOIN row_outcomes AS o ON o.raw_row = f.raw_row AND o.outcome <> 'duplicate'
    WHERE NOT f.is_refund AND NOT f.is_test_order
)
SELECT
    a.order_id AS first_order_id,
    b.order_id AS second_order_id,
    'cancelled' IN (a.outcome, b.outcome) AS has_cancelled_order
FROM unique_orders AS a
JOIN unique_orders AS b
    ON a.customer_id = b.customer_id
    AND a.order_id < b.order_id
    AND abs(date_diff('second', a.order_time_ist, b.order_time_ist)) <= 300;
