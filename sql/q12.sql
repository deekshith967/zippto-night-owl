-- Question 12: night orders per assigned user since launch, and the lift of free
-- delivery over the control group, which paid the ₹25 night delivery fee.
WITH night_orders AS (
    SELECT customer_id, count(*) AS orders
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND extract(hour FROM order_time_ist) < 4
    GROUP BY customer_id
),
by_group AS (
    -- Starting from the users and joining left keeps those who never ordered. The
    -- file has one row for each user, which the answers command checks.
    SELECT
        u.experiment_group,
        count(*) AS users,
        coalesce(sum(o.orders), 0)::BIGINT AS orders
    FROM experiment_users AS u
    LEFT JOIN night_orders AS o ON o.customer_id = u.customer_id
    GROUP BY u.experiment_group
)
SELECT
    f.users AS free_users,
    f.orders AS free_night_orders,
    f.orders / f.users AS free_orders_per_user,
    c.users AS control_users,
    c.orders AS control_night_orders,
    c.orders / c.users AS control_orders_per_user,
    100 * (f.orders / f.users / nullif(c.orders / c.users, 0) - 1) AS lift_pct
FROM by_group AS f
CROSS JOIN by_group AS c
WHERE f.experiment_group = 'free_delivery'
    AND c.experiment_group = 'control';
