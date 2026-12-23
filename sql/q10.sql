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
