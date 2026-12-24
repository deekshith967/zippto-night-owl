# The 12 answers, each with its query

Written by `python -m nightowl.pipeline answers`. Do not edit it by hand.

Every query runs on the supplied files alone, after `sql/tables.sql`, which reads and cleans them. `sql/README.md` gives the steps.

## Question 1

How many **delivered orders** are there after cleaning (all 16 weeks)?

**Answer:** 316,981

**Definition:** Delivered orders from 3 August to 22 November 2026 (IST), without duplicate rows, test orders and cancelled orders. A refunded order still counts as delivered.

`sql/q01.sql`:

```sql
-- Question 1: delivered orders after cleaning, all 16 weeks.
-- Counted from the raw file, so it does not rely on the Python cleaning.
WITH delivered AS (
    SELECT
        order_id,
        CASE
            WHEN created_at LIKE '%Z'
                THEN created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata'
            ELSE created_at::TIMESTAMP
        END AS order_time_ist
    FROM raw_orders
    WHERE status = 'DELIVERED'
        AND order_id NOT LIKE 'T%'  -- test orders
)
SELECT count(DISTINCT order_id) AS delivered_orders
FROM delivered
WHERE order_time_ist >= TIMESTAMP '2026-08-03 00:00:00'
    AND order_time_ist < TIMESTAMP '2026-11-23 00:00:00';
```

## Question 2

What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.

**Answer:** 1. Bengaluru ₹3,21,23,771.74; 2. Mumbai ₹2,91,64,027.49; 3. Gurugram ₹1,70,17,372.66; 4. Hyderabad ₹1,68,15,852.52

**Definition:** Orders since 28 September 2026, 00:00 IST. GMV minus the refunds of those orders, by city, highest first. Discounts are not deducted.

`sql/q02.sql`:

```sql
-- Question 2: net GMV (GMV minus refunds) by city since launch, highest first.
WITH by_city AS (
    SELECT
        city,
        sum(gmv) AS gmv,
        sum(refund_amount) AS refunds,
        sum(gmv) - sum(refund_amount) AS net_gmv
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY city
)
SELECT
    rank() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    gmv::DOUBLE AS gmv,
    refunds::DOUBLE AS refunds,
    net_gmv::DOUBLE AS net_gmv
FROM by_city
ORDER BY city_rank, city;
```

## Question 3

What **share of orders** since launch are night orders (%)?

**Answer:** 16.89%

**Definition:** Orders since 28 September 2026, 00:00 IST. Night orders divided by all orders. Night is 00:00:00 to 03:59:59 IST; the rest is day.

`sql/q03.sql`:

```sql
-- Question 3: night orders as a share of all orders since launch.
WITH counts AS (
    SELECT
        count(*) FILTER (WHERE extract(hour FROM order_time_ist) < 4) AS night_orders,
        count(*) AS all_orders
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT night_orders, all_orders, 100 * night_orders / all_orders AS night_share_pct
FROM counts;
```

## Question 4

What is the **average order value** (GMV) of night orders and of day orders since launch?

**Answer:** Night ₹475.08; day ₹575.30

**Definition:** Orders since 28 September 2026, 00:00 IST. Total GMV divided by orders, before discounts and refunds. Night is 00:00:00 to 03:59:59 IST; the rest is day.

`sql/q04.sql`:

```sql
-- Question 4: average order value (GMV before discounts) since launch, night and day.
WITH recent AS (
    SELECT
        gmv,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT
    period,
    count(*) AS orders,
    sum(gmv)::DOUBLE AS gmv,
    sum(gmv)::DOUBLE / count(*) AS average_order_value
FROM recent
GROUP BY period
ORDER BY period DESC;  -- night, then day
```

## Question 5

What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?

**Answer:** Night 80.31%; day 66.58%

**Definition:** Orders since 28 September 2026, 00:00 IST. Orders delivered in no more than the promised minutes, divided by all orders. Night is 00:00:00 to 03:59:59 IST; the rest is day.

**Note:** Night orders are promised in 15 minutes and day orders in 10, so the two figures measure different promises.

`sql/q05.sql`:

```sql
-- Question 5: orders delivered within the promised minutes since launch, night and day.
-- An order delivered exactly at the promised minute is on time.
WITH recent AS (
    SELECT
        delivered_minutes <= promised_minutes AS on_time,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
)
SELECT
    period,
    count(*) AS orders,
    count(*) FILTER (WHERE on_time) AS on_time_orders,
    100 * count(*) FILTER (WHERE on_time) / count(*) AS on_time_pct
FROM recent
GROUP BY period
ORDER BY period DESC;  -- night, then day
```

## Question 6

What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?

**Answer:** Night -₹21.52 (after night store cost); day ₹97.17 (before store costs)

**Definition:** Orders since 28 September 2026, 00:00 IST. 22% of (GMV minus discount), plus the delivery fee, minus rider cost and ₹7 packaging. The night total also deducts ₹2,300 for every night store on every night, with or without orders. Each total is then divided by its orders. Refunds are not deducted. Night is 00:00:00 to 03:59:59 IST; the rest is day.

**Other reading:** If the goods margin (22%) on refunded value is also deducted: night -₹24.36; day ₹94.88. If the full refunded value is deducted: night -₹34.44; day ₹86.76. Day figures are before store costs.

**Note:** The data has no day store cost, so the two figures are not like for like. Before store costs, the contribution per order is night ₹48.71; day ₹97.17.

`sql/q06.sql`:

```sql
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
```

## Question 7

Which **city** has the most negative contribution margin per night order?

**Answer:** Hyderabad, -₹52.14 per night order

**Definition:** Orders since 28 September 2026, 00:00 IST. The night margin of question 6 for each city: its total margin divided by its night orders. The answer is the city with the lowest figure.

**Note:** Hyderabad is ₹1.49 per order below Gurugram, the next lowest. The 95% range for Hyderabad minus Gurugram is -₹6.14 to ₹3.16. It includes zero, so Hyderabad has the lowest figure but is not proven to be worse than Gurugram.

`sql/q07.sql`:

```sql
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
```

## Question 8

What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?

**Answer:** 85.72%

**Definition:** Orders since 28 September 2026, 00:00 IST. Customers with two or more night orders, divided by customers with at least one. Day orders do not count. Two orders on one night do. Night is 00:00:00 to 03:59:59 IST; the rest is day.

`sql/q08.sql`:

```sql
-- Question 8: of customers with a night order since launch, the share with two or more.
-- Only night orders count, both for being a customer and for repeating.
WITH customers AS (
    SELECT customer_id, count(*) AS night_orders
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
        AND extract(hour FROM order_time_ist) < 4
    GROUP BY customer_id
)
SELECT
    count(*) AS night_customers,
    count(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
    100 * count(*) FILTER (WHERE night_orders >= 2) / nullif(count(*), 0) AS repeat_rate_pct
FROM customers;
```

## Question 9

What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?

**Answer:** Night 2.72%; day 1.81%

**Definition:** Orders since 28 September 2026, 00:00 IST. Refunded value divided by GMV. A refund belongs to the period in which its order was placed. Night is 00:00:00 to 03:59:59 IST; the rest is day.

**Other reading:** If refunds are counted at the time they were recorded: night 3.63%; day 1.66%.

`sql/q09.sql`:

```sql
-- Question 9: refunded GMV as a share of GMV since launch, night and day.
--
-- A refund belongs to the period of its order. The last column is the
-- alternative: the same refunds, placed at the time the refund was recorded.
WITH recent AS (
    SELECT
        gmv,
        refund_amount,
        CASE WHEN extract(hour FROM order_time_ist) < 4 THEN 'night' ELSE 'day' END AS period,
        CASE WHEN extract(hour FROM refund_time_ist) < 4 THEN 'night' ELSE 'day' END
            AS refund_period
    FROM clean_orders
    WHERE order_time_ist >= TIMESTAMP '2026-09-28 00:00:00'
),
by_order_time AS (
    SELECT period, sum(gmv)::DOUBLE AS gmv, sum(refund_amount)::DOUBLE AS refunds
    FROM recent
    GROUP BY period
),
by_refund_time AS (
    SELECT refund_period AS period, sum(refund_amount)::DOUBLE AS refunds
    FROM recent
    GROUP BY refund_period
)
SELECT
    o.period,
    o.gmv,
    o.refunds,
    100 * o.refunds / o.gmv AS refund_rate_pct,
    100 * coalesce(r.refunds, 0) / o.gmv AS rate_by_refund_time_pct
FROM by_order_time AS o
LEFT JOIN by_refund_time AS r ON r.period = o.period
ORDER BY o.period DESC;  -- night, then day
```

## Question 10

How many **duplicate order rows** did you remove?

**Answer:** 3,702

**Definition:** Raw rows, all 16 weeks, minus different order IDs. One row was kept for each ID. This includes second copies of cancelled, refund and test rows.

**Other reading:** 3,685 if test orders are removed first; 1,133 if only exact copies of a row are counted.

`sql/q10.sql`:

```sql
-- Question 10: duplicate order rows removed. All raw rows, all 16 weeks.
--
-- Cleaning keeps one row for each order ID, so the rest were removed. A refund
-- has an ID of its own (ending in -R), so it is not a duplicate of its order.
-- The last two columns are the alternatives: test orders removed first, and
-- only rows that repeat another row in every column.
SELECT
    count(*) AS raw_rows,
    count(DISTINCT order_id) AS different_order_ids,
    count(*) - count(DISTINCT order_id) AS duplicate_rows,
    count(*) FILTER (WHERE order_id NOT LIKE 'T%')
        - count(DISTINCT order_id) FILTER (WHERE order_id NOT LIKE 'T%')
        AS if_tests_removed_first,
    count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders)) AS exact_copies_only
FROM raw_orders;
```

## Question 11

How many **raw rows** have timestamps stamped in UTC?

**Answer:** 102,224

**Definition:** Rows of the raw file, all 16 weeks and before any cleaning, whose timestamp ends in Z.

`sql/q11.sql`:

```sql
-- Question 11: raw rows with a UTC timestamp, before any cleaning.
-- UTC times end in Z, such as 2026-10-05T19:30:00Z. IST times have no ending.
SELECT count(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

## Question 12

Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?

**Answer:** Free delivery 0.7467; control 0.6501; lift +14.85%

**Definition:** Orders since 28 September 2026, 00:00 IST. Night orders of each group divided by all users assigned to it, including those who never ordered. Lift is free delivery divided by control, minus 1. Night is 00:00:00 to 03:59:59 IST; the rest is day.

**Note:** Both groups could order at night. The control group paid the ₹25 night delivery fee, so this compares free with paid night delivery, not night delivery against none.

`sql/q12.sql`:

```sql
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
```
