-- Independent recalculation of the fee decision: cities at one fee, the city mix, the fee
-- check, the margin of an order, and the experiment over time.
--
-- It reads the files that were supplied, not a table or a total from Python or from
-- experiment.sql, and reaches each number a different way:
--
--   step                Python                                 here
--   orders              the clean table of M1                  cleaned by tables.sql
--   money               floating point                         exact decimals up to each user's sum
--                                                              in a week or in the whole period
--   averages, spread    one value for each user, zeros too     sums and sums of squares of those
--                                                              who ordered; the rest count as zero
--   city                the user's home city                   the city of the order
--   city-mix term       all users minus users at group's mix   the other group's users minus what
--                                                              this group's mix gives for them
--   first order         any order up to each week              the week of the first order
--   order margin        clustered regression                   squared sums of each user's errors
--   ends of a range     t distribution of scipy                series for the t quantile
--
-- Shared with Python on purpose: the supplied files, the approved cleaning rules, definitions
-- and costs, the statistical method and its 95% level. An error in those would show in both.
-- Not covered here: only Python stops for an order outside the user's home city or at another
-- fee (this file counts the second kind), for a customer listed twice in customers.csv, or for
-- a night store in a city without users. The fixed sentences are Python's too.
--
-- Run tables.sql first: it loads and cleans the inputs.

-- --- Inputs ---------------------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE night_sales AS
WITH costed AS (
    SELECT
        o.customer_id,
        o.city,
        o.delivery_fee,
        o.refund_amount,
        c.goods_rate,
        date_diff('day', DATE '2026-09-28', o.order_time_ist::DATE) // 7 + 9 AS week,
        c.goods_rate * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost - c.packaging
            AS earned
    FROM clean_orders AS o
    CROSS JOIN costs AS c
    JOIN rider_costs AS r ON r.hour = extract(hour FROM o.order_time_ist)
    WHERE o.order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND extract(hour FROM o.order_time_ist) < 4
)
SELECT
    s.customer_id,
    e.experiment_group,
    s.city,
    s.delivery_fee,
    s.week,
    s.earned,
    s.earned - s.goods_rate * s.refund_amount AS earned_after_22,
    s.earned - s.refund_amount AS earned_after_all
FROM costed AS s
JOIN experiment_users AS e ON e.customer_id = s.customer_id;

-- How many users each group has in each city. Users without orders are only counted here.
CREATE OR REPLACE TEMP TABLE city_sizes AS
SELECT
    p.city,
    count(*) AS everyone,
    count(*) FILTER (WHERE e.experiment_group = 'control') AS control,
    count(*) FILTER (WHERE e.experiment_group = 'free_delivery') AS free_delivery
FROM experiment_users AS e
JOIN read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/customers.csv',
    header = true, all_varchar = true
) AS p ON p.customer_id = e.customer_id
GROUP BY p.city;

CREATE OR REPLACE TEMP TABLE city_store_cost AS
SELECT
    z.city,
    (coalesce(any_value(s.stores), 0) * any_value(c.night_store)
        * any_value(date_diff('day', d.first_night, d.last_night) + 1))::DOUBLE AS store_cost
FROM city_sizes AS z
CROSS JOIN costs AS c
CROSS JOIN service_dates AS d
LEFT JOIN (
    SELECT city, count(*) AS stores FROM stores WHERE night_enabled = 'True' GROUP BY city
) AS s ON s.city = z.city
GROUP BY z.city;

-- --- Averages from sums ------------------------------------------------------------------

-- The error of an average over n users, from their sum and their sum of squares.
CREATE OR REPLACE TEMP MACRO error_of_average(total, squares, n) AS
    sqrt(greatest(squares - total * total / n, 0) / (n - 1) / n);

-- How many errors away the end of a range is: the t quantile, worked out from the normal one
-- (z) by the Cornish-Fisher series (Abramowitz and Stegun, 26.7.5). Below 200 degrees of
-- freedom it is empty, because the series is less exact there.
CREATE OR REPLACE TEMP MACRO t_quantile(z, freedom) AS
    CASE WHEN freedom >= 200 THEN
        z
        + (z ** 3 + z) / (4 * freedom)
        + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * freedom ** 2)
        + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * freedom ** 3)
        + (79 * z ** 9 + 776 * z ** 7 + 1482 * z ** 5 - 1920 * z ** 3 - 945 * z)
            / (92160 * freedom ** 4)
    END;

-- Is an error a real spread? If nobody differs from anybody, the subtraction of squares above
-- can still leave a rounding error of about 0.00000001 of the average.
CREATE OR REPLACE TEMP MACRO is_spread(error, average) AS
    error > 1e-7 * greatest(1, abs(average));

-- Half the width of a range around an average. Empty without a spread.
CREATE OR REPLACE TEMP MACRO half_width(z, freedom, error, average) AS
    CASE WHEN is_spread(error, average) THEN t_quantile(z, freedom) * error END;

CREATE OR REPLACE TEMP MACRO z_95() AS 1.959963984540054::DOUBLE;
-- Eight statements together: the normal quantile at 1 - 0.05 / 8 / 2.
CREATE OR REPLACE TEMP MACRO z_eight() AS 2.7343687865331767::DOUBLE;

-- --- Cities ------------------------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE city_sums AS
WITH views AS (
    SELECT 'official' AS view, * EXCLUDE earned, earned AS amount FROM night_sales
    UNION ALL
    SELECT 'after 22% of refunds', * EXCLUDE earned, earned_after_22 FROM night_sales
    UNION ALL
    SELECT 'after all refunds', * EXCLUDE earned, earned_after_all FROM night_sales
),
by_user AS (
    SELECT view, city, experiment_group, customer_id, count(*) AS orders, sum(amount) AS total
    FROM views
    GROUP BY view, city, experiment_group, customer_id
)
SELECT
    view,
    city,
    experiment_group,
    sum(orders) AS orders,
    sum(total)::DOUBLE AS total,
    sum(total::DOUBLE * total::DOUBLE) AS squares
FROM by_user
GROUP BY view, city, experiment_group;

CREATE OR REPLACE TEMP TABLE sql_city_results AS
WITH scenarios AS (
    SELECT * FROM (VALUES
        ('today''s mix', 'observed', NULL),
        ('everyone pays ₹25', 'projection', 'control'),
        ('everyone free', 'projection', 'free_delivery')
    ) AS s (scenario, basis, experiment_group)
),
view_names AS (
    SELECT unnest(['official', 'after 22% of refunds', 'after all refunds']) AS view
),
lines AS (
    SELECT
        v.view,
        s.scenario,
        z.city,
        s.basis,
        any_value(z.everyone) AS city_users,
        any_value(CASE s.experiment_group
            WHEN 'control' THEN z.control
            WHEN 'free_delivery' THEN z.free_delivery
            ELSE z.everyone
        END) AS n,
        any_value(c.store_cost) AS store_cost,
        coalesce(sum(a.orders), 0)::BIGINT AS night_orders,
        coalesce(sum(a.total), 0) AS total,
        coalesce(sum(a.squares), 0) AS squares
    FROM view_names AS v
    CROSS JOIN scenarios AS s
    CROSS JOIN city_sizes AS z
    JOIN city_store_cost AS c ON c.city = z.city
    LEFT JOIN city_sums AS a
        ON a.view = v.view
        AND a.city = z.city
        AND (a.experiment_group = s.experiment_group OR s.experiment_group IS NULL)
    GROUP BY v.view, s.scenario, z.city, s.basis
),
averages AS (
    SELECT
        *,
        total / n AS average,
        CASE WHEN basis = 'projection' THEN error_of_average(total, squares, n) END AS error
    FROM lines
),
ranges AS (
    SELECT
        *,
        total * city_users / n AS contribution,
        total * city_users / n - store_cost AS result,
        city_users * half_width(z_95(), n - 1, error, average) AS half,
        city_users * half_width(z_eight(), n - 1, error, average) AS widened_half
    FROM averages
)
SELECT
    view,
    scenario,
    city,
    basis,
    city_users,
    n AS group_users,
    night_orders,
    average AS contribution_per_user,
    contribution,
    store_cost AS night_store_cost,
    result,
    result - half AS low,
    result + half AS high,
    result - widened_half AS widened_low,
    result + widened_half AS widened_high,
    CASE
        WHEN basis = 'observed' THEN 'observed'
        WHEN result - widened_half > 0 THEN 'earns money'
        WHEN result + widened_half < 0 THEN 'loses money'
        ELSE 'cannot tell'
    END AS conclusion
FROM ranges;

-- --- The city mix --------------------------------------------------------------------------

-- N(city) = this group's users + the other group's users, and N = m + h in the network. So
--     N(city) - N x m(city) / m   =   h(city) - h x m(city) / m
-- The right side only asks how the other group is spread over the cities.
CREATE OR REPLACE TEMP TABLE sql_city_mix AS
WITH sides AS (
    SELECT 'everyone pays ₹25' AS scenario, 'control' AS experiment_group, city, everyone,
        control AS mine, free_delivery AS others
    FROM city_sizes
    UNION ALL
    SELECT 'everyone free', 'free_delivery', city, everyone, free_delivery, control
    FROM city_sizes
),
compared AS (
    SELECT
        *,
        others - (sum(others) OVER (PARTITION BY scenario)) * mine
            / (sum(mine) OVER (PARTITION BY scenario)) AS users_more
    FROM sides
)
SELECT
    c.scenario,
    c.city,
    c.everyone AS city_users,
    c.everyone - c.users_more AS users_at_group_mix,
    c.users_more,
    coalesce(a.total, 0) / c.mine AS contribution_per_user,
    c.users_more * coalesce(a.total, 0) / c.mine AS city_mix_term
FROM compared AS c
LEFT JOIN city_sums AS a
    ON a.view = 'official'
    AND a.city = c.city
    AND a.experiment_group = c.experiment_group;

-- The network projection starts from the orders of the whole group, without any city.
CREATE OR REPLACE TEMP TABLE sql_network AS
WITH whole AS (
    SELECT
        CASE e.experiment_group WHEN 'control' THEN 'everyone pays ₹25' ELSE 'everyone free' END
            AS scenario,
        coalesce(any_value(o.total), 0) / count(*) * (SELECT count(*) FROM experiment_users)
            - (SELECT sum(store_cost) FROM city_store_cost) AS network_projection
    FROM experiment_users AS e
    LEFT JOIN (
        SELECT experiment_group, sum(earned)::DOUBLE AS total
        FROM night_sales
        GROUP BY experiment_group
    ) AS o ON o.experiment_group = e.experiment_group
    GROUP BY e.experiment_group
),
cities AS (
    SELECT scenario, sum(result) AS sum_of_cities
    FROM sql_city_results
    WHERE view = 'official'
    GROUP BY scenario
),
mix AS (
    SELECT scenario, sum(city_mix_term) AS city_mix_term
    FROM sql_city_mix
    GROUP BY scenario
)
SELECT
    w.scenario,
    c.sum_of_cities,
    w.network_projection,
    c.sum_of_cities - w.network_projection AS difference,
    m.city_mix_term,
    c.sum_of_cities - w.network_projection - m.city_mix_term AS unexplained
FROM whole AS w
JOIN cities AS c ON c.scenario = w.scenario
JOIN mix AS m ON m.scenario = w.scenario;

-- --- The fee, and what one order earns ---------------------------------------------------------

CREATE OR REPLACE TEMP TABLE sql_fees AS
SELECT
    f.experiment_group,
    f.assigned_fee::DOUBLE AS assigned_fee,
    count(s.customer_id) AS night_orders,
    count(s.customer_id) FILTER (WHERE s.delivery_fee = f.assigned_fee) AS at_assigned_fee
FROM (VALUES ('free_delivery', 0), ('control', 25)) AS f (experiment_group, assigned_fee)
LEFT JOIN night_sales AS s ON s.experiment_group = f.experiment_group
GROUP BY f.experiment_group, f.assigned_fee;

-- The error of a difference of two averages over orders, when the orders of one user belong
-- together: add up each user's distances from the average, square, and add up over users.
-- With U users and O orders, the usual small-sample correction is U/(U-1) x (O-1)/(O-2).
CREATE OR REPLACE TEMP TABLE sql_order_margin AS
WITH by_user AS (
    SELECT experiment_group, customer_id, count(*) AS orders, sum(earned)::DOUBLE AS earned
    FROM night_sales
    GROUP BY experiment_group, customer_id
),
-- One row for each group, also for one without a night order.
averages AS (
    SELECT
        g.experiment_group,
        coalesce(sum(u.orders), 0)::BIGINT AS orders,
        sum(u.earned) / sum(u.orders) AS average
    FROM (VALUES ('free_delivery'), ('control')) AS g (experiment_group)
    LEFT JOIN by_user AS u ON u.experiment_group = g.experiment_group
    GROUP BY g.experiment_group
),
spread AS (
    SELECT
        a.experiment_group,
        count(u.customer_id) AS users,
        sum((u.earned - u.orders * a.average) ** 2) AS squares
    FROM averages AS a
    LEFT JOIN by_user AS u ON u.experiment_group = a.experiment_group
    GROUP BY a.experiment_group
),
both_groups AS (
    SELECT
        f.orders AS free_orders,
        c.orders AS control_orders,
        f.average AS free_value,
        c.average AS control_value,
        fs.users + cs.users AS users,
        f.orders + c.orders AS orders,
        -- With fewer than two users in a group there is no error to work out.
        CASE WHEN least(fs.users, cs.users) >= 2
            THEN fs.squares / f.orders ** 2 + cs.squares / c.orders ** 2 END AS variance
    FROM averages AS f
    JOIN averages AS c ON c.experiment_group = 'control'
    JOIN spread AS fs ON fs.experiment_group = 'free_delivery'
    JOIN spread AS cs ON cs.experiment_group = 'control'
    WHERE f.experiment_group = 'free_delivery'
),
errors AS (
    SELECT
        *,
        sqrt(variance * users / (users - 1) * (orders - 1) / (orders - 2)) AS standard_error
    FROM both_groups
)
SELECT
    free_orders,
    control_orders,
    free_value,
    control_value,
    free_value - control_value AS difference,
    standard_error,
    CASE WHEN is_spread(standard_error, free_value - control_value)
        THEN (users - 1)::DOUBLE END AS degrees_of_freedom,
    free_value - control_value
        - half_width(z_95(), users - 1, standard_error, free_value - control_value) AS low,
    free_value - control_value
        + half_width(z_95(), users - 1, standard_error, free_value - control_value) AS high
FROM errors;

-- --- Over time -----------------------------------------------------------------------------------

CREATE OR REPLACE TEMP TABLE user_weeks AS
SELECT
    experiment_group,
    customer_id,
    week,
    count(*)::DOUBLE AS orders,
    sum(earned)::DOUBLE AS earned
FROM night_sales
GROUP BY experiment_group, customer_id, week;

CREATE OR REPLACE TEMP TABLE periods AS
SELECT 'week ' || w AS period, w AS first_week, w AS last_week FROM range(9, 17) AS r (w)
UNION ALL
SELECT * FROM (VALUES
    ('weeks 9 to 12', 9, 12), ('weeks 13 to 16', 13, 16), ('weeks 9 to 16', 9, 16)
);

-- One row for each user who ordered in a period. For the change, the early half counts as minus.
CREATE OR REPLACE TEMP TABLE period_amounts AS
WITH in_period AS (
    SELECT
        p.period,
        u.experiment_group,
        u.customer_id,
        1.0::DOUBLE AS ordered,
        sum(u.orders) AS orders,
        sum(u.earned) AS earned
    FROM periods AS p
    JOIN user_weeks AS u ON u.week BETWEEN p.first_week AND p.last_week
    GROUP BY p.period, u.experiment_group, u.customer_id
),
with_change AS (
    SELECT * FROM in_period
    UNION ALL
    SELECT
        'change: weeks 13 to 16 minus weeks 9 to 12',
        experiment_group,
        customer_id,
        sum(CASE period WHEN 'weeks 13 to 16' THEN ordered ELSE -ordered END),
        sum(CASE period WHEN 'weeks 13 to 16' THEN orders ELSE -orders END),
        sum(CASE period WHEN 'weeks 13 to 16' THEN earned ELSE -earned END)
    FROM in_period
    WHERE period IN ('weeks 9 to 12', 'weeks 13 to 16')
    GROUP BY experiment_group, customer_id
)
SELECT 'ordered at night in the period' AS measure, period, experiment_group, ordered AS amount
FROM with_change
UNION ALL
SELECT 'night orders per user', period, experiment_group, orders FROM with_change
UNION ALL
SELECT 'night contribution per user, before store cost', period, experiment_group, earned
FROM with_change
UNION ALL
-- From the week of the first order on, a user stays counted.
SELECT 'had ordered at night by the end of the period', p.period, f.experiment_group, 1.0
FROM (
    SELECT experiment_group, customer_id, min(week) AS first_week
    FROM user_weeks
    GROUP BY experiment_group, customer_id
) AS f
JOIN periods AS p ON p.first_week = p.last_week AND f.first_week <= p.last_week;

CREATE OR REPLACE TEMP TABLE sql_over_time AS
WITH names AS (
    SELECT m.measure, p.period
    FROM (VALUES
        ('ordered at night in the period'),
        ('night orders per user'),
        ('night contribution per user, before store cost')
    ) AS m (measure)
    CROSS JOIN (
        SELECT period FROM periods
        UNION ALL
        SELECT 'change: weeks 13 to 16 minus weeks 9 to 12'
    ) AS p
    UNION ALL
    SELECT 'had ordered at night by the end of the period', period
    FROM periods
    WHERE first_week = last_week
),
sums AS (
    SELECT measure, period, experiment_group, sum(amount) AS total,
        sum(amount * amount) AS squares
    FROM period_amounts
    GROUP BY measure, period, experiment_group
),
sizes AS (
    SELECT sum(free_delivery)::BIGINT AS free_users, sum(control)::BIGINT AS control_users
    FROM city_sizes
),
averages AS (
    SELECT
        n.measure,
        n.period,
        z.free_users,
        z.control_users,
        coalesce(f.total, 0) AS free_total,
        coalesce(c.total, 0) AS control_total,
        error_of_average(coalesce(f.total, 0), coalesce(f.squares, 0), z.free_users)
            AS free_error,
        error_of_average(coalesce(c.total, 0), coalesce(c.squares, 0), z.control_users)
            AS control_error
    FROM names AS n
    CROSS JOIN sizes AS z
    LEFT JOIN sums AS f
        ON f.measure = n.measure AND f.period = n.period
        AND f.experiment_group = 'free_delivery'
    LEFT JOIN sums AS c
        ON c.measure = n.measure AND c.period = n.period AND c.experiment_group = 'control'
),
compared AS (
    SELECT
        *,
        free_total / free_users AS free_value,
        control_total / control_users AS control_value,
        free_total / free_users - control_total / control_users AS difference,
        sqrt(free_error ** 2 + control_error ** 2) AS standard_error,
        (free_error ** 2 + control_error ** 2) ** 2 / nullif(
            free_error ** 4 / (free_users - 1) + control_error ** 4 / (control_users - 1), 0
        ) AS degrees_of_freedom
    FROM averages
)
SELECT
    measure,
    period,
    free_users,
    free_total,
    free_value,
    free_value - half_width(z_95(), free_users - 1, free_error, free_value) AS free_low,
    free_value + half_width(z_95(), free_users - 1, free_error, free_value) AS free_high,
    control_users,
    control_total,
    control_value,
    control_value - half_width(z_95(), control_users - 1, control_error, control_value)
        AS control_low,
    control_value + half_width(z_95(), control_users - 1, control_error, control_value)
        AS control_high,
    difference,
    standard_error,
    degrees_of_freedom,
    difference - half_width(z_95(), degrees_of_freedom, standard_error, difference) AS low,
    difference + half_width(z_95(), degrees_of_freedom, standard_error, difference) AS high
FROM compared;
