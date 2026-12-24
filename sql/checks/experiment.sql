-- Independent recalculation of the experiment: the user table and every group figure
-- that does not need a distribution, a regression or resampling.
--
-- It follows the approved definitions but reaches each number a different way from the
-- Python code, so that one mistake is unlikely to appear in both:
--
--   step                Python                              here
--   money               floating point                      exact decimals until the user table
--   night, week         columns made by model.py            worked out again from the order time
--   cancelled orders    the M1 ledger                       the raw file
--   group figures       one user column at a time           one long table of user, measure, value
--   night store cost    the M2 total                        stores x nights x cost
--
-- Not covered: interval ends, p-values, chi-square and joint tests, Holm, regressions and the
-- bootstrap. Run tables.sql first: it loads the inputs. This file reads customers.csv itself.

-- --- One row for each user ------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE timed_orders AS
SELECT
    o.customer_id,
    o.gmv,
    o.delivery_fee,
    o.refund_amount,
    o.order_time_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    extract(hour FROM o.order_time_ist) < 4 AS at_night,
    date_diff('day', DATE '2026-08-03', o.order_time_ist::DATE) // 7 + 1 AS week,
    c.goods_rate * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost - c.packaging
        AS contribution,
    c.goods_rate * o.refund_amount AS refunded_goods_margin
FROM clean_orders AS o
CROSS JOIN costs AS c
LEFT JOIN rider_costs AS r ON r.hour = extract(hour FROM o.order_time_ist);

-- Each source is added up to one row for each customer before anything is joined, so an
-- order can never be counted once for every refund or cancelled order beside it.
CREATE OR REPLACE TEMP TABLE sql_users AS
WITH people AS (
    SELECT customer_id, city, signup_date::DATE AS signup_date
    FROM read_csv(
        getvariable('raw_dir') || '/customers.csv', header = true, all_varchar = true
    )
),
by_customer AS (
    SELECT
        customer_id,
        count(*) FILTER (WHERE NOT since_launch) AS pre_orders,
        sum(gmv) FILTER (WHERE NOT since_launch) AS pre_gmv,
        count(*) FILTER (WHERE since_launch AND at_night) AS night_orders,
        sum(gmv) FILTER (WHERE since_launch AND at_night) AS night_gmv,
        sum(contribution) FILTER (WHERE since_launch AND at_night) AS night_contribution,
        sum(refund_amount) FILTER (WHERE since_launch AND at_night) AS night_refunds,
        sum(refunded_goods_margin) FILTER (WHERE since_launch AND at_night)
            AS night_refunded_margin,
        count(*) FILTER (WHERE since_launch AND NOT at_night) AS day_orders,
        sum(contribution) FILTER (WHERE since_launch AND NOT at_night) AS day_contribution,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 9) AS week_9,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 10) AS week_10,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 11) AS week_11,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 12) AS week_12,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 13) AS week_13,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 14) AS week_14,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 15) AS week_15,
        count(*) FILTER (WHERE since_launch AND at_night AND week = 16) AS week_16
    FROM timed_orders
    GROUP BY customer_id
),
cancelled AS (
    SELECT customer_id, count(DISTINCT order_id) AS orders
    FROM (
        SELECT
            customer_id,
            order_id,
            CASE
                WHEN created_at LIKE '%Z'
                    THEN created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata'
                ELSE created_at::TIMESTAMP
            END AS order_time_ist
        FROM raw_orders
        WHERE status = 'CANCELLED'
            AND order_id NOT LIKE 'T%'  -- test orders
    )
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND order_time_ist < TIMESTAMP '2026-11-23 00:00:00'
        AND extract(hour FROM order_time_ist) < 4
    GROUP BY customer_id
)
-- Starting from the assigned users and joining left keeps those who never ordered.
SELECT
    u.customer_id,
    u.experiment_group,
    p.city,
    date_diff('day', p.signup_date, DATE '2026-09-28') AS tenure_days,
    coalesce(o.pre_orders, 0) AS pre_orders,
    (coalesce(o.pre_orders, 0) > 0)::BIGINT AS any_pre_order,
    coalesce(o.pre_gmv, 0)::DOUBLE AS pre_gmv,
    coalesce(o.night_orders, 0) AS night_orders,
    (coalesce(o.night_orders, 0) > 0)::BIGINT AS any_night_order,
    coalesce(o.night_gmv, 0)::DOUBLE AS night_gmv,
    coalesce(o.night_contribution, 0)::DOUBLE AS night_contribution,
    coalesce(o.night_refunds, 0)::DOUBLE AS night_refunds,
    coalesce(o.night_contribution - o.night_refunded_margin, 0)::DOUBLE
        AS night_contribution_after_22pct_refunds,
    coalesce(o.night_contribution - o.night_refunds, 0)::DOUBLE
        AS night_contribution_after_100pct_refunds,
    coalesce(o.day_orders, 0) AS day_orders,
    coalesce(o.day_contribution, 0)::DOUBLE AS day_contribution,
    (coalesce(o.night_contribution, 0) + coalesce(o.day_contribution, 0))::DOUBLE
        AS all_contribution,
    coalesce(c.orders, 0) AS cancelled_night_orders,
    coalesce(o.night_orders, 0) + coalesce(c.orders, 0) AS night_orders_placed,
    coalesce(o.week_9, 0) AS night_orders_week_9,
    coalesce(o.week_10, 0) AS night_orders_week_10,
    coalesce(o.week_11, 0) AS night_orders_week_11,
    coalesce(o.week_12, 0) AS night_orders_week_12,
    coalesce(o.week_13, 0) AS night_orders_week_13,
    coalesce(o.week_14, 0) AS night_orders_week_14,
    coalesce(o.week_15, 0) AS night_orders_week_15,
    coalesce(o.week_16, 0) AS night_orders_week_16
FROM experiment_users AS u
LEFT JOIN people AS p ON p.customer_id = u.customer_id
LEFT JOIN by_customer AS o ON o.customer_id = u.customer_id
LEFT JOIN cancelled AS c ON c.customer_id = u.customer_id
ORDER BY u.customer_id;

-- --- Group figures --------------------------------------------------------------------

-- Every number of every user, one below the other.
CREATE OR REPLACE TEMP TABLE user_values AS
UNPIVOT (
    SELECT
        experiment_group,
        COLUMNS(* EXCLUDE (customer_id, experiment_group, city))::DOUBLE,
        1::DOUBLE AS users,
        (night_orders_week_9 + night_orders_week_10 + night_orders_week_11
            + night_orders_week_12)::DOUBLE AS early_orders,
        (night_orders_week_13 + night_orders_week_14 + night_orders_week_15
            + night_orders_week_16)::DOUBLE AS late_orders,
        (night_orders_week_9 + night_orders_week_10 + night_orders_week_11
            + night_orders_week_12 - night_orders_week_13 - night_orders_week_14
            - night_orders_week_15 - night_orders_week_16)::DOUBLE AS early_minus_late
    FROM sql_users
)
ON COLUMNS(* EXCLUDE experiment_group)
INTO NAME measure VALUE amount;

-- Each measure in both groups: the total, the average for each user, and how sure it is.
CREATE OR REPLACE TEMP TABLE compared AS
WITH by_group AS (
    SELECT
        measure,
        experiment_group,
        count(*) AS n,
        sum(amount) AS total,
        avg(amount) AS average,
        var_samp(amount) AS variance,
        var_samp(amount) / count(*) AS error_part
    FROM user_values
    GROUP BY measure, experiment_group
)
SELECT
    f.measure,
    f.total AS free_total,
    c.total AS control_total,
    f.average AS free_average,
    c.average AS control_average,
    f.average - c.average AS difference,
    (f.variance + c.variance) / 2 AS average_variance,
    sqrt(f.error_part + c.error_part) AS standard_error,
    -- Welch's degrees of freedom. Empty if nobody differs from anybody.
    (f.error_part + c.error_part) ** 2
        / nullif(f.error_part ** 2 / (f.n - 1) + c.error_part ** 2 / (c.n - 1), 0)
        AS degrees_of_freedom,
    CASE WHEN c.average > 0 THEN 100 * (f.average / c.average - 1) END AS lift_pct
FROM by_group AS f
JOIN by_group AS c ON c.measure = f.measure
WHERE f.experiment_group = 'free_delivery'
    AND c.experiment_group = 'control';

CREATE OR REPLACE TEMP TABLE sql_groups AS
SELECT
    u.experiment_group,
    count(*) AS users,
    sum(u.night_orders)::BIGINT AS night_orders,
    sum(u.any_night_order)::BIGINT AS night_customers,
    sum(u.night_contribution) AS night_contribution,
    sum(u.all_contribution) AS all_contribution,
    any_value(f.lowest) AS lowest_night_fee,
    any_value(f.highest) AS highest_night_fee
FROM sql_users AS u
LEFT JOIN (
    SELECT
        e.experiment_group,
        min(o.delivery_fee)::DOUBLE AS lowest,
        max(o.delivery_fee)::DOUBLE AS highest
    FROM timed_orders AS o
    JOIN experiment_users AS e ON e.customer_id = o.customer_id
    WHERE o.since_launch AND o.at_night
    GROUP BY e.experiment_group
) AS f ON f.experiment_group = u.experiment_group
GROUP BY u.experiment_group
ORDER BY u.experiment_group DESC;  -- free delivery, then control

CREATE OR REPLACE TEMP TABLE sql_balance AS
WITH shares AS (
    SELECT
        c.city,
        avg((u.city = c.city)::INT) FILTER (WHERE u.experiment_group = 'free_delivery') AS free,
        avg((u.city = c.city)::INT) FILTER (WHERE u.experiment_group = 'control') AS control,
        var_samp((u.city = c.city)::INT) FILTER (WHERE u.experiment_group = 'free_delivery')
            AS free_variance,
        var_samp((u.city = c.city)::INT) FILTER (WHERE u.experiment_group = 'control')
            AS control_variance
    FROM sql_users AS u
    CROSS JOIN (SELECT DISTINCT city FROM sql_users) AS c
    GROUP BY c.city
),
lines AS (
    SELECT 1 AS place, 'users' AS variable, free_total AS free, control_total AS control,
        NULL::DOUBLE AS difference, NULL::DOUBLE AS standardised_difference,
        NULL::DOUBLE AS standard_error
    FROM compared
    WHERE measure = 'users'
    UNION ALL
    SELECT 2, 'city', NULL, NULL, NULL, NULL, NULL
    UNION ALL
    SELECT 3, 'city: ' || city, free, control, free - control,
        (free - control) / nullif(sqrt((free_variance + control_variance) / 2), 0), NULL
    FROM shares
    UNION ALL
    SELECT
        list_position(['tenure_days', 'any_pre_order', 'pre_orders', 'pre_gmv'], measure) + 3,
        measure, free_average, control_average, difference,
        difference / nullif(sqrt(average_variance), 0), standard_error
    FROM compared
    WHERE measure IN ('tenure_days', 'any_pre_order', 'pre_orders', 'pre_gmv')
)
SELECT * EXCLUDE place
FROM lines
ORDER BY place, variable;

CREATE OR REPLACE TEMP TABLE sql_effects AS
WITH metrics AS (
    SELECT * FROM (VALUES
        (1, 'night_orders_per_user', 'night_orders', 'users'),
        (2, 'night_order_incidence', 'any_night_order', 'users'),
        (3, 'night_contribution_per_user', 'night_contribution', 'users'),
        (4, 'night_gmv_per_order', 'night_gmv', 'night_orders'),
        (5, 'night_orders_per_night_customer', 'night_orders', 'any_night_order'),
        (6, 'all_contribution_per_user', 'all_contribution', 'users'),
        (7, 'night_contribution_after_22pct_refunds_per_user',
            'night_contribution_after_22pct_refunds', 'users'),
        (8, 'night_contribution_after_100pct_refunds_per_user',
            'night_contribution_after_100pct_refunds', 'users'),
        (9, 'night_orders_placed_per_user', 'night_orders_placed', 'users')
    ) AS m (place, metric, numerator, denominator)
),
ratios AS (
    SELECT
        m.*,
        n.free_total AS free_numerator,
        d.free_total AS free_denominator,
        n.free_total / nullif(d.free_total, 0) AS free_value,
        n.control_total AS control_numerator,
        d.control_total AS control_denominator,
        n.control_total / nullif(d.control_total, 0) AS control_value,
        n.standard_error,
        n.degrees_of_freedom
    FROM metrics AS m
    JOIN compared AS n ON n.measure = m.numerator
    JOIN compared AS d ON d.measure = m.denominator
)
SELECT
    metric,
    free_numerator,
    free_denominator,
    free_value,
    control_numerator,
    control_denominator,
    control_value,
    free_value - control_value AS difference,
    -- Only an average over users has this error. AOV needs the regression.
    CASE WHEN denominator = 'users' THEN standard_error END AS standard_error,
    CASE WHEN denominator = 'users' THEN degrees_of_freedom END AS degrees_of_freedom,
    CASE WHEN control_value > 0 THEN 100 * (free_value / control_value - 1) END AS lift_pct
FROM ratios
ORDER BY place;

CREATE OR REPLACE TEMP TABLE sql_weekly AS
SELECT
    replace(measure, 'night_orders_week_', '')::BIGINT AS week,
    free_total::BIGINT AS free_orders,
    control_total::BIGINT AS control_orders,
    free_average AS free_per_user,
    control_average AS control_per_user,
    difference,
    standard_error,
    degrees_of_freedom,
    lift_pct
FROM compared
WHERE starts_with(measure, 'night_orders_week_')
ORDER BY week;

CREATE OR REPLACE TEMP TABLE sql_novelty AS
SELECT
    e.free_average AS free_early_per_user,
    e.control_average AS control_early_per_user,
    l.free_average AS free_late_per_user,
    l.control_average AS control_late_per_user,
    d.difference,
    d.standard_error,
    d.degrees_of_freedom,
    e.lift_pct AS early_lift_pct,
    l.lift_pct AS late_lift_pct,
    e.lift_pct - l.lift_pct AS lift_change
FROM compared AS e
CROSS JOIN compared AS l
CROSS JOIN compared AS d
WHERE e.measure = 'early_orders'
    AND l.measure = 'late_orders'
    AND d.measure = 'early_minus_late';

CREATE OR REPLACE TEMP TABLE sql_economics AS
WITH per_order AS (
    SELECT
        o.free_average AS free_orders,
        o.control_average AS control_orders,
        o.lift_pct,
        c.free_total / nullif(o.free_total, 0) AS free_earns,
        c.control_total / nullif(o.control_total, 0) AS control_earns
    FROM compared AS o
    CROSS JOIN compared AS c
    WHERE o.measure = 'night_orders'
        AND c.measure = 'night_contribution'
)
SELECT
    free_earns AS free_contribution_per_order,
    control_earns AS control_contribution_per_order,
    (free_orders - control_orders) * control_earns AS from_extra_orders,
    free_orders * (free_earns - control_earns) AS from_each_order,
    (free_orders - control_orders) * control_earns + free_orders * (free_earns - control_earns)
        AS total_effect,
    CASE WHEN free_earns > 0 AND control_earns > 0
        THEN 100 * (control_earns / free_earns - 1) END AS break_even_lift_pct,
    lift_pct AS observed_lift_pct
FROM per_order;

-- The cost counts every night store on every night, with or without orders.
CREATE OR REPLACE TEMP TABLE sql_projection AS
WITH store_cost AS (
    SELECT (count(*) * any_value(c.night_store)
        * any_value(date_diff('day', d.first_night, d.last_night) + 1))::DOUBLE AS total
    FROM stores AS s
    CROSS JOIN costs AS c
    CROSS JOIN service_dates AS d
    WHERE s.night_enabled = 'True'
),
averages AS (
    SELECT
        experiment_group,
        avg(night_contribution) AS average,
        (SELECT count(*) FROM experiment_users) AS everyone
    FROM sql_users
    GROUP BY experiment_group
)
SELECT
    a.experiment_group,
    a.everyone AS network_users,
    a.average AS night_contribution_per_user,
    a.average * a.everyone AS network_contribution,
    s.total AS night_store_cost,
    a.average * a.everyone - s.total AS network_result
FROM averages AS a
CROSS JOIN store_cost AS s
ORDER BY a.experiment_group DESC;  -- free delivery, then control
