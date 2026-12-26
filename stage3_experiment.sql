-- Stage 3: M4 experiment analysis only. Run from the workspace root with DuckDB.
-- Reuses corrected Stage 2 parquet artifacts; does not clean or recalculate them.

CREATE OR REPLACE VIEW assignment_base AS
SELECT a.customer_id, a.experiment_group, a.assigned_at, c.city
FROM read_csv_auto('dataset/experiment_assignment.csv', header=true) a
LEFT JOIN read_csv_auto('dataset/customers.csv', header=true) c
  ON c.customer_id=a.customer_id;

CREATE OR REPLACE VIEW night_customer_metrics AS
SELECT customer_id,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
GROUP BY customer_id;

CREATE OR REPLACE VIEW prelaunch_customer_metrics AS
SELECT customer_id,
       count(*) AS prelaunch_orders,
       sum(gmv) AS prelaunch_gmv,
       count(*) FILTER(WHERE is_night) AS prelaunch_night_orders
FROM read_parquet('cleaned_orders.parquet')
WHERE NOT since_launch
GROUP BY customer_id;

-- One row per assigned customer; missing order aggregates are zero, not dropped.
CREATE OR REPLACE VIEW experiment_customer AS
SELECT a.customer_id, a.experiment_group, a.assigned_at, a.city,
       coalesce(n.night_orders,0) AS night_orders,
       coalesce(n.gross_gmv,0.0) AS gross_gmv,
       coalesce(n.primary_margin,0.0) AS primary_margin,
       coalesce(n.refund_adjusted_margin,0.0) AS refund_adjusted_margin,
       CASE WHEN coalesce(n.night_orders,0)>0 THEN 1 ELSE 0 END AS converted,
       coalesce(p.prelaunch_orders,0) AS prelaunch_orders,
       coalesce(p.prelaunch_gmv,0.0) AS prelaunch_gmv,
       coalesce(p.prelaunch_night_orders,0) AS prelaunch_night_orders,
       CASE WHEN coalesce(p.prelaunch_orders,0)>0 THEN 1 ELSE 0 END AS prelaunch_converted
FROM assignment_base a
LEFT JOIN night_customer_metrics n ON n.customer_id=a.customer_id
LEFT JOIN prelaunch_customer_metrics p ON p.customer_id=a.customer_id;

-- Eight complete post-launch weeks: [week_start, week_end).
CREATE OR REPLACE VIEW experiment_weeks AS
SELECT 1 AS week, DATE '2026-09-28' AS week_start, DATE '2026-10-05' AS week_end
UNION ALL SELECT 2, DATE '2026-10-05', DATE '2026-10-12'
UNION ALL SELECT 3, DATE '2026-10-12', DATE '2026-10-19'
UNION ALL SELECT 4, DATE '2026-10-19', DATE '2026-10-26'
UNION ALL SELECT 5, DATE '2026-10-26', DATE '2026-11-02'
UNION ALL SELECT 6, DATE '2026-11-02', DATE '2026-11-09'
UNION ALL SELECT 7, DATE '2026-11-09', DATE '2026-11-16'
UNION ALL SELECT 8, DATE '2026-11-16', DATE '2026-11-23';

CREATE OR REPLACE VIEW weekly_orders AS
SELECT customer_id,
       floor(date_diff('day', DATE '2026-09-28', date(created_at_ist))/7)+1 AS week,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
  AND created_at_ist>=TIMESTAMP '2026-09-28 00:00:00'
  AND created_at_ist<TIMESTAMP '2026-11-23 00:00:00'
GROUP BY customer_id, week;

-- Complete assigned-customer × week panel; zero-order customers remain present.
CREATE OR REPLACE VIEW experiment_weekly_customer AS
SELECT a.customer_id, a.experiment_group, w.week, w.week_start, w.week_end,
       coalesce(o.night_orders,0) AS night_orders,
       coalesce(o.gross_gmv,0.0) AS gross_gmv,
       coalesce(o.primary_margin,0.0) AS primary_margin,
       coalesce(o.refund_adjusted_margin,0.0) AS refund_adjusted_margin,
       CASE WHEN coalesce(o.night_orders,0)>0 THEN 1 ELSE 0 END AS converted
FROM assignment_base a
CROSS JOIN experiment_weeks w
LEFT JOIN weekly_orders o
  ON o.customer_id=a.customer_id AND o.week=w.week;

CREATE OR REPLACE VIEW weekly_group_metrics AS
SELECT week, week_start, week_end, experiment_group,
       count(*) AS assigned_users,
       sum(converted) AS converting_customers,
       sum(night_orders) AS night_orders,
       sum(gross_gmv) AS gross_gmv,
       sum(primary_margin) AS primary_margin,
       sum(refund_adjusted_margin) AS refund_adjusted_margin
FROM experiment_weekly_customer
GROUP BY week, week_start, week_end, experiment_group;

-- Early = weeks 1–2; late = weeks 7–8. All assigned customers have both periods.
CREATE OR REPLACE VIEW period_orders AS
SELECT customer_id,
       CASE WHEN created_at_ist<TIMESTAMP '2026-10-12 00:00:00' THEN 'early' ELSE 'late' END AS period,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
  AND ((created_at_ist>=TIMESTAMP '2026-09-28 00:00:00'
        AND created_at_ist<TIMESTAMP '2026-10-12 00:00:00')
    OR (created_at_ist>=TIMESTAMP '2026-11-09 00:00:00'
        AND created_at_ist<TIMESTAMP '2026-11-23 00:00:00'))
GROUP BY customer_id, period;

CREATE OR REPLACE VIEW experiment_period_customer AS
SELECT a.customer_id, a.experiment_group,
       coalesce(e.night_orders,0) AS early_night_orders,
       coalesce(e.gross_gmv,0.0) AS early_gross_gmv,
       coalesce(e.primary_margin,0.0) AS early_primary_margin,
       coalesce(e.refund_adjusted_margin,0.0) AS early_refund_adjusted_margin,
       coalesce(l.night_orders,0) AS late_night_orders,
       coalesce(l.gross_gmv,0.0) AS late_gross_gmv,
       coalesce(l.primary_margin,0.0) AS late_primary_margin,
       coalesce(l.refund_adjusted_margin,0.0) AS late_refund_adjusted_margin,
       CASE WHEN coalesce(e.night_orders,0)>0 THEN 1 ELSE 0 END AS early_converted,
       CASE WHEN coalesce(l.night_orders,0)>0 THEN 1 ELSE 0 END AS late_converted
FROM assignment_base a
LEFT JOIN period_orders e ON e.customer_id=a.customer_id AND e.period='early'
LEFT JOIN period_orders l ON l.customer_id=a.customer_id AND l.period='late';

CREATE OR REPLACE VIEW assignment_timing AS
SELECT count(*) AS assignments,
       count(DISTINCT customer_id) AS unique_customers,
       min(assigned_at) AS min_assigned_at,
       max(assigned_at) AS max_assigned_at,
       count(*) FILTER(WHERE assigned_at<DATE '2026-09-28') AS before_launch,
       count(*) FILTER(WHERE assigned_at=DATE '2026-09-28') AS on_launch,
       count(*) FILTER(WHERE assigned_at>DATE '2026-09-28') AS after_launch
FROM assignment_base;

-- Observable fee compliance among night orders. Zero-order customers cannot
-- be observed for fee compliance, but remain in the ITT analysis above.
CREATE OR REPLACE VIEW night_order_compliance AS
SELECT a.experiment_group,
       count(*) AS night_orders,
       sum(CASE WHEN (a.experiment_group='free_delivery' AND o.delivery_fee=0)
                  OR (a.experiment_group='control' AND o.delivery_fee=25)
                THEN 1 ELSE 0 END) AS compliant_orders,
       sum(CASE WHEN a.experiment_group='free_delivery' AND o.delivery_fee=0 THEN 1 ELSE 0 END) AS zero_fee_orders,
       sum(CASE WHEN a.experiment_group='control' AND o.delivery_fee=25 THEN 1 ELSE 0 END) AS fee25_orders,
       avg(o.delivery_fee) AS average_delivery_fee
FROM assignment_base a
JOIN read_parquet('margin_orders.parquet') o ON o.customer_id=a.customer_id
WHERE o.since_launch AND o.is_night
GROUP BY a.experiment_group;
