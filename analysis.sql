-- Zippto Stage 1: data quality only. Run from the repository root.
-- Raw files are read-only. created_at_ist is a naive IST timestamp.
-- Night interval is [00:00, 04:00) IST; launch is 2026-09-28 00:00 IST.

CREATE OR REPLACE VIEW raw_orders AS
SELECT *
FROM read_csv_auto('dataset/orders.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW normalized_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE
        WHEN lower(trim(city)) IN ('blr', 'bangalore', 'bengaluru') THEN 'Bengaluru'
        WHEN lower(trim(city)) IN ('bombay', 'mumbai') THEN 'Mumbai'
        WHEN lower(trim(city)) IN ('gurgaon', 'gurugram') THEN 'Gurugram'
        WHEN lower(trim(city)) IN ('hyd', 'hyderabad') THEN 'Hyderabad'
        ELSE trim(city)
    END AS city,
    created_at AS created_at_raw,
    source_system,
    status,
    TRY_CAST(gmv AS DOUBLE) AS gmv,
    TRY_CAST(discount AS DOUBLE) AS discount,
    TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    promo_code,
    TRY_CAST(promised_minutes AS INTEGER) AS promised_minutes,
    TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    TRY_CAST(is_test AS BOOLEAN) AS is_test,
    created_at LIKE '%Z' AS raw_utc_flag,
    CASE
        WHEN source_system = 'legacy_pos' AND created_at LIKE '%Z' THEN
            TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
            + INTERVAL '5 hours 30 minutes'
        WHEN source_system = 'app' AND created_at NOT LIKE '%Z' THEN
            TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
        ELSE NULL
    END AS created_at_ist
FROM raw_orders;

-- One canonical row per order/status. App is preferred for lineage; normalized
-- payload equality is validated separately before this deduplication is accepted.
CREATE OR REPLACE VIEW deduped_orders AS
SELECT *
FROM normalized_orders
QUALIFY row_number() OVER (
    PARTITION BY order_id, status
    ORDER BY
        CASE source_system WHEN 'app' THEN 0 WHEN 'legacy_pos' THEN 1 ELSE 2 END,
        created_at_raw, city_raw, source_system
) = 1;

-- Refund adjustments remain separate transactions. The base order_id is the
-- original order_id with the terminal -R removed; refund timestamps are event times.
CREATE OR REPLACE VIEW cleaned_refunds AS
SELECT
    order_id AS refund_order_id,
    regexp_replace(order_id, '-R$', '') AS order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist AS refund_created_at_ist,
    source_system,
    status,
    gmv AS refund_gmv,
    discount AS refund_discount,
    delivery_fee AS refund_delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM deduped_orders
WHERE status = 'REFUNDED' AND NOT is_test;

-- Aggregate only after deduplication so multiple legitimate adjustments cannot
-- multiply the original order row.
CREATE OR REPLACE VIEW refund_by_order AS
SELECT
    order_id,
    sum(refund_gmv) AS refund_gmv,
    sum(refund_discount) AS refund_discount,
    sum(refund_delivery_fee) AS refund_delivery_fee,
    count(*) AS refund_row_count
FROM cleaned_refunds
GROUP BY order_id;

CREATE OR REPLACE VIEW cleaned_orders AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city,
    d.created_at_ist,
    d.source_system,
    d.status,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    d.is_test,
    (d.created_at_ist >= date_trunc('day', d.created_at_ist)
        AND d.created_at_ist < date_trunc('day', d.created_at_ist) + INTERVAL '4 hours') AS is_night,
    (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    coalesce(r.refund_gmv, 0.0) AS refund_gmv,
    coalesce(r.refund_discount, 0.0) AS refund_discount,
    coalesce(r.refund_delivery_fee, 0.0) AS refund_delivery_fee,
    coalesce(r.refund_row_count, 0) AS refund_row_count
FROM deduped_orders d
LEFT JOIN refund_by_order r USING (order_id)
WHERE d.status = 'DELIVERED' AND NOT d.is_test;

-- Requested verification answers. Q10 uses the all-raw-status duplicate-row rule;
-- non-refund and delivered-only alternatives are reported in data_quality_report.md.
CREATE OR REPLACE VIEW q1_answer AS
SELECT count(*) AS cleaned_delivered_orders FROM cleaned_orders;

CREATE OR REPLACE VIEW q10_answer AS
SELECT
    (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM deduped_orders)
        AS duplicate_rows_removed_all_statuses;

CREATE OR REPLACE VIEW q11_answer AS
SELECT count(*) AS raw_utc_rows_before_filtering
FROM raw_orders
WHERE created_at LIKE '%Z';

COPY (SELECT * FROM cleaned_orders) TO 'cleaned_orders.parquet' (FORMAT PARQUET);
COPY (SELECT * FROM cleaned_refunds) TO 'cleaned_refunds.parquet' (FORMAT PARQUET);
