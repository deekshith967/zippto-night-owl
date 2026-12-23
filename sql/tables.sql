-- Names the input files for q01.sql to q12.sql, and gives money exact decimals.
--
-- There is no answer logic here: no filter, no time conversion, and no night or
-- launch flag. Each query makes those decisions itself.
--
-- To run a query by hand: put the supplied files in data/raw, run
-- `python -m nightowl.pipeline clean`, start DuckDB in the project folder, run this
-- file and then the query. The variables are only needed for other folders or nights.

-- Every row and every value as supplied, as text.
CREATE OR REPLACE TEMP TABLE raw_orders AS
SELECT *
FROM read_csv(
    coalesce(getvariable('raw_dir'), 'data/raw') || '/orders.csv',
    header = true, all_varchar = true, delim = ',', quote = '"', nullstr = '\N'
);

-- Delivered orders after cleaning. Each refund is a positive amount on its order.
CREATE OR REPLACE TEMP TABLE clean_orders AS
SELECT
    order_id,
    customer_id,
    city,
    order_time_ist,
    gmv::DECIMAL(12, 2) AS gmv,
    discount::DECIMAL(12, 2) AS discount,
    delivery_fee::DECIMAL(12, 2) AS delivery_fee,
    promised_minutes,
    delivered_minutes,
    refund_amount::DECIMAL(12, 2) AS refund_amount,
    refund_time_ist
FROM read_parquet(
    coalesce(getvariable('data_dir'), 'data') || '/processed/orders_clean.parquet'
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
