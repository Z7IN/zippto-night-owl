-- Stage 2: M2 unit economics and M3 business questions, corrected audit version.
-- Run from the workspace root with DuckDB. Stage 1 parquet files are read-only.
-- Primary margin follows cost_sheet.json literally. Refund-adjusted margin is a
-- separately labelled sensitivity; refunds remain unchanged for Q2 and Q9.

CREATE OR REPLACE VIEW stage2_costs AS
SELECT gross_margin_on_goods,
       packaging_cost_per_order,
       night_store_cost_per_store_per_night_inr
FROM read_json_auto('dataset/cost_sheet.json');

CREATE OR REPLACE VIEW cleaned_orders AS
SELECT * FROM read_parquet('cleaned_orders.parquet');

CREATE OR REPLACE VIEW stage2_order_base AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city,
    o.created_at_ist, o.gmv, o.discount, o.delivery_fee,
    o.refund_gmv, o.promised_minutes, o.delivered_minutes,
    o.is_night, o.since_launch,
    hour(o.created_at_ist) AS placement_hour,
    lpad(hour(o.created_at_ist)::VARCHAR, 2, '0') || ':00-' ||
        lpad((hour(o.created_at_ist) + 1)::VARCHAR, 2, '0') || ':00' AS hour_band,
    CASE WHEN o.is_night THEN 'night' ELSE 'day' END AS night_day,
    CASE WHEN o.is_night THEN date(o.created_at_ist) END AS night_date,
    o.gmv + o.refund_gmv AS net_gmv,
    c.gross_margin_on_goods * (o.gmv - o.discount) AS goods_margin,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    r.rider_cost_per_order AS rider_cost,
    c.packaging_cost_per_order AS packaging_cost
FROM cleaned_orders o
CROSS JOIN stage2_costs c
JOIN read_csv_auto('dataset/cost_rider_by_hour.csv', header = true) r
    ON r.hour = hour(o.created_at_ist)
WHERE o.since_launch;

CREATE OR REPLACE VIEW stage2_orders AS
SELECT *, net_revenue + refund_gmv AS net_revenue_after_refund
FROM stage2_order_base;

CREATE OR REPLACE VIEW stage2_enabled_stores AS
SELECT store_id, city
FROM read_csv_auto('dataset/stores.csv', header = true)
WHERE night_enabled;

CREATE OR REPLACE VIEW stage2_calendar_bounds AS
SELECT DATE '2026-09-28' AS calendar_start_date,
       (SELECT max(date(created_at_ist)) FROM cleaned_orders WHERE since_launch) AS calendar_end_date;

CREATE OR REPLACE VIEW stage2_calendar AS
SELECT cast(d AS DATE) AS night_date
FROM stage2_calendar_bounds b,
     generate_series(b.calendar_start_date, b.calendar_end_date, INTERVAL '1 day') t(d);

-- BEGIN STORE_NIGHTS_VIEW
CREATE OR REPLACE VIEW store_nights AS
WITH order_counts AS (
    SELECT store_id, night_date, count(*) AS order_count
    FROM stage2_orders WHERE is_night GROUP BY store_id, night_date
), calendar AS (
    SELECT s.store_id, s.city, c.night_date
    FROM stage2_enabled_stores s CROSS JOIN stage2_calendar c
), assembled AS (
    SELECT c.store_id, c.city, c.night_date, coalesce(o.order_count, 0) AS order_count
    FROM calendar c
    LEFT JOIN order_counts o ON o.store_id=c.store_id AND o.night_date=c.night_date
)
SELECT a.store_id, a.city, a.night_date,
       a.night_date::TIMESTAMP AS night_start_ist,
       a.night_date::TIMESTAMP + INTERVAL '4 hours' AS night_end_ist,
       a.order_count, a.order_count>0 AS occupied,
       c.night_store_cost_per_store_per_night_inr AS store_night_cost,
       CASE WHEN a.order_count>0 THEN c.night_store_cost_per_store_per_night_inr ELSE 0.0 END AS allocated_store_night_cost,
       CASE WHEN a.order_count=0 THEN c.night_store_cost_per_store_per_night_inr ELSE 0.0 END AS idle_store_night_cost,
       CASE WHEN a.order_count>0 THEN c.night_store_cost_per_store_per_night_inr/a.order_count ELSE 0.0 END AS allocated_cost_per_order
FROM assembled a CROSS JOIN stage2_costs c;
-- END STORE_NIGHTS_VIEW

-- Primary and sensitivity order margins. No refund is deducted in primary margin.
CREATE OR REPLACE VIEW margin_orders AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city,
    o.created_at_ist, o.placement_hour, o.hour_band, o.night_day, o.night_date,
    o.gmv, o.discount, o.delivery_fee, o.refund_gmv, o.net_gmv,
    o.goods_margin, o.net_revenue, o.net_revenue_after_refund,
    o.rider_cost, o.packaging_cost, o.promised_minutes, o.delivered_minutes,
    o.is_night, o.since_launch,
    CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END AS allocated_store_night_cost,
    o.net_revenue - o.rider_cost - o.packaging_cost -
        CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS primary_contribution_margin,
    o.net_revenue_after_refund - o.rider_cost - o.packaging_cost -
        CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS refund_adjusted_contribution_margin
FROM stage2_orders o
LEFT JOIN store_nights sn
    ON o.is_night AND sn.store_id=o.store_id AND sn.night_date=o.night_date;

-- One component row per order plus one idle-cost row per city.
CREATE OR REPLACE VIEW margin_components AS
SELECT city, night_day, 1 AS order_count,
       gmv AS gross_gmv, discount AS discounts, goods_margin,
       delivery_fee AS delivery_fees, net_revenue, refund_gmv,
       net_revenue_after_refund, rider_cost, packaging_cost,
       allocated_store_night_cost, 0.0 AS idle_store_night_cost,
       primary_contribution_margin, refund_adjusted_contribution_margin
FROM margin_orders
UNION ALL
SELECT city, 'night', 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
       0.0, 0.0, 0.0, sum(idle_store_night_cost), 0.0, 0.0
FROM store_nights GROUP BY city;

CREATE OR REPLACE VIEW margin_aggregate AS
WITH aggregated AS (
    SELECT city, night_day, sum(order_count) AS order_count,
           sum(gross_gmv) AS gross_gmv, sum(discounts) AS discounts,
           sum(goods_margin) AS goods_margin, sum(delivery_fees) AS delivery_fees,
           sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
           sum(net_revenue_after_refund) AS net_revenue_after_refund,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_store_night_cost,
           sum(idle_store_night_cost) AS idle_store_night_cost,
           sum(primary_contribution_margin) AS primary_order_margin,
           sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
    FROM margin_components GROUP BY city, night_day
), calculated AS (
    SELECT *, allocated_store_night_cost+idle_store_night_cost AS store_costs,
           primary_order_margin-idle_store_night_cost AS primary_total_contribution,
           refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
           (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS primary_margin_per_order,
           (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_margin_per_order
    FROM aggregated
)
SELECT *, primary_margin_per_order-refund_adjusted_margin_per_order AS difference_per_order
FROM calculated;

CREATE OR REPLACE VIEW national_margin AS
WITH aggregated AS (
    SELECT night_day, sum(order_count) AS order_count,
           sum(gross_gmv) AS gross_gmv, sum(discounts) AS discounts,
           sum(goods_margin) AS goods_margin, sum(delivery_fees) AS delivery_fees,
           sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
           sum(net_revenue_after_refund) AS net_revenue_after_refund,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_store_night_cost,
           sum(idle_store_night_cost) AS idle_store_night_cost,
           sum(primary_contribution_margin) AS primary_order_margin,
           sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
    FROM margin_components GROUP BY night_day
), calculated AS (
    SELECT *, allocated_store_night_cost+idle_store_night_cost AS store_costs,
           primary_order_margin-idle_store_night_cost AS primary_total_contribution,
           refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
           (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS primary_margin_per_order,
           (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_margin_per_order
    FROM aggregated
)
SELECT 'ALL' AS city, *, primary_margin_per_order-refund_adjusted_margin_per_order AS difference_per_order
FROM calculated;

-- Complete city × one-hour IST band grid, including zero-order combinations.
CREATE OR REPLACE VIEW stage2_cities AS
SELECT DISTINCT city FROM read_csv_auto('dataset/stores.csv', header=true);

CREATE OR REPLACE VIEW stage2_hours AS
SELECT hour FROM generate_series(0, 23) t(hour);

CREATE OR REPLACE VIEW city_hour_grid AS
SELECT c.city, h.hour AS placement_hour,
       lpad(h.hour::VARCHAR,2,'0')||':00-'||lpad((h.hour+1)::VARCHAR,2,'0')||':00' AS hour_band,
       CASE WHEN h.hour<4 THEN 'night' ELSE 'day' END AS night_day
FROM stage2_cities c CROSS JOIN stage2_hours h;

CREATE OR REPLACE VIEW margin_hour_order_aggregates AS
SELECT city, placement_hour, hour_band, night_day, count(*) AS order_count,
       sum(gmv) AS gross_gmv, sum(discount) AS discounts,
       sum(goods_margin) AS goods_margin, sum(delivery_fee) AS delivery_fees,
       sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
       sum(net_revenue_after_refund) AS net_revenue_after_refund,
       sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
       sum(allocated_store_night_cost) AS allocated_store_night_cost,
       sum(primary_contribution_margin) AS primary_order_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
FROM margin_orders
GROUP BY city, placement_hour, hour_band, night_day;

CREATE OR REPLACE VIEW margin_hour_components AS
WITH grid_rows AS (
    SELECT g.city, g.placement_hour, g.hour_band, g.night_day, 'orders' AS row_type,
           coalesce(a.order_count,0) AS order_count,
           coalesce(a.gross_gmv,0.0) AS gross_gmv, coalesce(a.discounts,0.0) AS discounts,
           coalesce(a.goods_margin,0.0) AS goods_margin, coalesce(a.delivery_fees,0.0) AS delivery_fees,
           coalesce(a.net_revenue,0.0) AS net_revenue, coalesce(a.refund_gmv,0.0) AS refund_gmv,
           coalesce(a.net_revenue_after_refund,0.0) AS net_revenue_after_refund,
           coalesce(a.rider_cost,0.0) AS rider_cost, coalesce(a.packaging_cost,0.0) AS packaging_cost,
           coalesce(a.allocated_store_night_cost,0.0) AS allocated_store_night_cost,
           0.0 AS idle_store_night_cost,
           coalesce(a.primary_order_margin,0.0) AS primary_order_margin,
           coalesce(a.refund_adjusted_order_margin,0.0) AS refund_adjusted_order_margin
    FROM city_hour_grid g
    LEFT JOIN margin_hour_order_aggregates a
      ON a.city=g.city AND a.placement_hour=g.placement_hour
), idle_rows AS (
    SELECT city, NULL AS placement_hour, 'IDLE_STORE_NIGHT' AS hour_band,
           'night' AS night_day, 'idle_store_nights' AS row_type,
           0 AS order_count, 0.0 AS gross_gmv, 0.0 AS discounts, 0.0 AS goods_margin,
           0.0 AS delivery_fees, 0.0 AS net_revenue, 0.0 AS refund_gmv,
           0.0 AS net_revenue_after_refund, 0.0 AS rider_cost, 0.0 AS packaging_cost,
           0.0 AS allocated_store_night_cost, sum(idle_store_night_cost) AS idle_store_night_cost,
           0.0 AS primary_order_margin, 0.0 AS refund_adjusted_order_margin
    FROM store_nights GROUP BY city
)
SELECT * FROM grid_rows UNION ALL SELECT * FROM idle_rows;

CREATE OR REPLACE VIEW margin_city_hour_bridge AS
SELECT city, placement_hour, hour_band, night_day, row_type, order_count,
       gross_gmv, discounts, goods_margin, delivery_fees, net_revenue,
       refund_gmv, net_revenue_after_refund, rider_cost, packaging_cost,
       allocated_store_night_cost, idle_store_night_cost,
       allocated_store_night_cost+idle_store_night_cost AS store_costs,
       primary_order_margin-idle_store_night_cost AS total_contribution,
       refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
       (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS contribution_per_order,
       (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_contribution_per_order
FROM margin_hour_components
ORDER BY city, placement_hour NULLS LAST, hour_band, night_day, row_type;

-- Unaffected business answers use the same validated base population.
CREATE OR REPLACE VIEW q2_answer AS
WITH x AS (SELECT city, sum(net_gmv) AS net_gmv FROM margin_orders GROUP BY city)
SELECT row_number() OVER (ORDER BY net_gmv DESC) AS rank, city, net_gmv
FROM x ORDER BY net_gmv DESC;

CREATE OR REPLACE VIEW q3_answer AS
SELECT 100.0*count(*) FILTER(WHERE is_night)/count(*) AS night_order_share_pct,
       count(*) AS total_orders, count(*) FILTER(WHERE is_night) AS night_orders
FROM stage2_orders;

CREATE OR REPLACE VIEW q4_answer AS
SELECT night_day, count(*) AS order_count, avg(gmv) AS aov_gmv
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q5_answer AS
SELECT night_day,
       100.0*sum(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0.0 END)/count(*) AS on_time_pct,
       count(*) AS order_count
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q6_answer AS
SELECT night_day, order_count, primary_total_contribution, primary_margin_per_order,
       refund_adjusted_total_contribution, refund_adjusted_margin_per_order, difference_per_order
FROM national_margin ORDER BY night_day;

CREATE OR REPLACE VIEW q7_city_rankings AS
SELECT city, order_count, primary_total_contribution, primary_margin_per_order,
       refund_adjusted_total_contribution, refund_adjusted_margin_per_order,
       row_number() OVER (ORDER BY primary_margin_per_order ASC) AS primary_rank,
       row_number() OVER (ORDER BY refund_adjusted_margin_per_order ASC) AS refund_adjusted_rank
FROM margin_aggregate WHERE night_day='night';

CREATE OR REPLACE VIEW q7_answer AS
SELECT 'primary' AS convention, city, order_count, primary_total_contribution AS total_contribution,
       primary_margin_per_order AS margin_per_order, primary_rank AS rank
FROM q7_city_rankings WHERE primary_rank=1
UNION ALL
SELECT 'refund_adjusted', city, order_count, refund_adjusted_total_contribution,
       refund_adjusted_margin_per_order, refund_adjusted_rank
FROM q7_city_rankings WHERE refund_adjusted_rank=1;

CREATE OR REPLACE VIEW q8_answer AS
WITH night_customers AS (
    SELECT customer_id, count(*) AS night_order_count
    FROM stage2_orders WHERE is_night GROUP BY customer_id
)
SELECT 100.0*count(*) FILTER(WHERE night_order_count>=2)/count(*) AS night_repeat_rate_pct,
       count(*) AS customers_with_night_order,
       count(*) FILTER(WHERE night_order_count>=2) AS repeat_customers
FROM night_customers;

CREATE OR REPLACE VIEW q9_answer AS
SELECT night_day, sum(gmv) AS gross_gmv, -sum(refund_gmv) AS refunded_gmv,
       100.0*(-sum(refund_gmv))/sum(gmv) AS refund_rate_pct, count(*) AS order_count
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q12_per_user AS
SELECT a.customer_id, a.experiment_group, coalesce(n.night_orders,0) AS night_orders
FROM read_csv_auto('dataset/experiment_assignment.csv', header=true) a
LEFT JOIN (
    SELECT customer_id, count(*) AS night_orders FROM stage2_orders
    WHERE is_night GROUP BY customer_id
) n ON n.customer_id=a.customer_id;

CREATE OR REPLACE VIEW q12_group_metrics AS
SELECT experiment_group, count(*) AS assigned_users, sum(night_orders) AS night_orders,
       avg(night_orders) AS night_orders_per_assigned_user,
       count(*) FILTER(WHERE night_orders=0) AS zero_order_users
FROM q12_per_user GROUP BY experiment_group;

CREATE OR REPLACE VIEW q12_answer AS
WITH p AS (
    SELECT max(CASE WHEN experiment_group='free_delivery' THEN night_orders_per_assigned_user END) AS free_delivery_rate,
           max(CASE WHEN experiment_group='control' THEN night_orders_per_assigned_user END) AS control_rate,
           max(CASE WHEN experiment_group='free_delivery' THEN assigned_users END) AS free_delivery_users,
           max(CASE WHEN experiment_group='control' THEN assigned_users END) AS control_users,
           max(CASE WHEN experiment_group='free_delivery' THEN night_orders END) AS free_delivery_orders,
           max(CASE WHEN experiment_group='control' THEN night_orders END) AS control_orders
    FROM q12_group_metrics
)
SELECT free_delivery_users, free_delivery_orders, free_delivery_rate,
       control_users, control_orders, control_rate,
       100.0*(free_delivery_rate/control_rate-1.0) AS pct_lift
FROM p;

COPY (SELECT * FROM margin_orders) TO 'margin_orders.parquet' (FORMAT PARQUET);
COPY (SELECT * FROM store_nights) TO 'store_nights.parquet' (FORMAT PARQUET);
