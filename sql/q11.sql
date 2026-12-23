-- Question 11: raw rows with a UTC timestamp, before any cleaning.
-- UTC times end in Z, such as 2026-10-05T19:30:00Z. IST times have no ending.
SELECT count(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
