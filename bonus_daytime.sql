-- Stage 6A bonus analysis 1: daytime ordering among night users.
-- Run from the project root in an in-memory DuckDB connection.
-- Inputs are read-only. No Stage 1-4 pipeline is executed here.
-- Night = [00:00, 04:00) IST; daytime = everything else (04:00 is day).
-- Launch = 2026-09-28 00:00 IST. The data contain eight pre- and eight
-- post-launch weeks: pre [2026-08-03, 2026-09-28), post [2026-09-28, 2026-11-23).

CREATE OR REPLACE VIEW bonus_weeks AS
SELECT * FROM (VALUES
    ('pre_1',  'pre',  1, DATE '2026-08-03', DATE '2026-08-10'),
    ('pre_2',  'pre',  2, DATE '2026-08-10', DATE '2026-08-17'),
    ('pre_3',  'pre',  3, DATE '2026-08-17', DATE '2026-08-24'),
    ('pre_4',  'pre',  4, DATE '2026-08-24', DATE '2026-08-31'),
    ('pre_5',  'pre',  5, DATE '2026-08-31', DATE '2026-09-07'),
    ('pre_6',  'pre',  6, DATE '2026-09-07', DATE '2026-09-14'),
    ('pre_7',  'pre',  7, DATE '2026-09-14', DATE '2026-09-21'),
    ('pre_8',  'pre',  8, DATE '2026-09-21', DATE '2026-09-28'),
    ('post_1', 'post', 1, DATE '2026-09-28', DATE '2026-10-05'),
    ('post_2', 'post', 2, DATE '2026-10-05', DATE '2026-10-12'),
    ('post_3', 'post', 3, DATE '2026-10-12', DATE '2026-10-19'),
    ('post_4', 'post', 4, DATE '2026-10-19', DATE '2026-10-26'),
    ('post_5', 'post', 5, DATE '2026-10-26', DATE '2026-11-02'),
    ('post_6', 'post', 6, DATE '2026-11-02', DATE '2026-11-09'),
    ('post_7', 'post', 7, DATE '2026-11-09', DATE '2026-11-16'),
    ('post_8', 'post', 8, DATE '2026-11-16', DATE '2026-11-23')
) AS t(week_key, period, week_in_period, week_start, week_end);

-- customers.csv supplies the full eligible population. The assignment file is
-- retained as a one-to-one eligibility check; it is not used as a treatment.
CREATE OR REPLACE VIEW bonus_assignment AS
SELECT customer_id, experiment_group, assigned_at
FROM read_csv_auto('dataset/experiment_assignment.csv', header = true);

CREATE OR REPLACE VIEW bonus_eligible_customers AS
SELECT c.customer_id, c.city, c.signup_date, a.experiment_group, a.assigned_at
FROM read_csv_auto('dataset/customers.csv', header = true) c
LEFT JOIN bonus_assignment a ON a.customer_id = c.customer_id;

-- Night-user status is based on any cleaned delivered night order since launch.
CREATE OR REPLACE VIEW bonus_night_users AS
SELECT DISTINCT customer_id
FROM read_parquet('cleaned_orders.parquet')
WHERE since_launch AND is_night;

-- A left join from the complete customer population intentionally retains
-- non-night users with zero post-launch orders.
CREATE OR REPLACE VIEW bonus_customer_population AS
SELECT e.*, (n.customer_id IS NOT NULL) AS is_night_user
FROM bonus_eligible_customers e
LEFT JOIN bonus_night_users n ON n.customer_id = e.customer_id;

-- Restrict only the aligned 16-week comparison to the explicit week calendar.
CREATE OR REPLACE VIEW bonus_orders AS
SELECT o.*, w.week_key, w.period, w.week_in_period
FROM read_parquet('cleaned_orders.parquet') o
JOIN bonus_weeks w
  ON o.created_at_ist >= w.week_start
 AND o.created_at_ist < w.week_end;

CREATE OR REPLACE VIEW bonus_order_aggregates AS
SELECT
    customer_id,
    count(*) FILTER (WHERE period = 'pre' AND NOT is_night) AS pre_day_orders,
    coalesce(sum(gmv) FILTER (WHERE period = 'pre' AND NOT is_night), 0.0) AS pre_day_gmv,
    count(*) FILTER (WHERE period = 'post' AND NOT is_night) AS post_day_orders,
    coalesce(sum(gmv) FILTER (WHERE period = 'post' AND NOT is_night), 0.0) AS post_day_gmv,
    count(*) FILTER (WHERE period = 'pre') AS pre_all_orders,
    count(*) FILTER (WHERE period = 'post') AS post_all_orders,
    count(*) FILTER (WHERE period = 'post' AND is_night) AS post_night_orders
FROM bonus_orders
GROUP BY customer_id;

-- One row per eligible customer; zero-order customers remain with zero metrics.
CREATE OR REPLACE VIEW bonus_customer_metrics AS
SELECT
    p.customer_id, p.city, p.signup_date, p.experiment_group, p.assigned_at,
    p.is_night_user,
    coalesce(a.pre_day_orders, 0) AS pre_day_orders,
    coalesce(a.pre_day_gmv, 0.0) AS pre_day_gmv,
    coalesce(a.post_day_orders, 0) AS post_day_orders,
    coalesce(a.post_day_gmv, 0.0) AS post_day_gmv,
    coalesce(a.pre_all_orders, 0) AS pre_all_orders,
    coalesce(a.post_all_orders, 0) AS post_all_orders,
    coalesce(a.post_night_orders, 0) AS post_night_orders
FROM bonus_customer_population p
LEFT JOIN bonus_order_aggregates a ON a.customer_id = p.customer_id;

CREATE OR REPLACE VIEW bonus_post_summary AS
SELECT
    is_night_user,
    count(*) AS customers,
    sum(post_day_orders) AS daytime_orders,
    sum(post_day_gmv) AS daytime_gmv,
    count(*) FILTER (WHERE post_day_orders > 0) AS active_day_customers,
    count(*) FILTER (WHERE post_day_orders >= 2) AS repeat_day_customers,
    count(*) FILTER (WHERE post_all_orders = 0) AS zero_post_launch_customers
FROM bonus_customer_metrics
GROUP BY is_night_user;

CREATE OR REPLACE VIEW bonus_pre_summary AS
SELECT
    is_night_user,
    count(*) AS customers,
    sum(pre_day_orders) AS daytime_orders,
    sum(pre_day_gmv) AS daytime_gmv,
    count(*) FILTER (WHERE pre_day_orders > 0) AS active_day_customers,
    count(*) FILTER (WHERE pre_day_orders >= 2) AS repeat_day_customers
FROM bonus_customer_metrics
GROUP BY is_night_user;

-- Complete customer x week panel, aggregated before output. Every eligible
-- customer contributes zero to weeks without a daytime order.
CREATE OR REPLACE VIEW bonus_weekly_frequency AS
WITH weekly_orders AS (
    SELECT customer_id, week_key, count(*) AS daytime_orders
    FROM bonus_orders
    WHERE NOT is_night
    GROUP BY customer_id, week_key
), panel AS (
    SELECT w.week_key, w.period, w.week_in_period, w.week_start, w.week_end,
           p.is_night_user, p.customer_id,
           coalesce(o.daytime_orders, 0) AS daytime_orders
    FROM bonus_weeks w
    CROSS JOIN bonus_customer_metrics p
    LEFT JOIN weekly_orders o
      ON o.customer_id = p.customer_id AND o.week_key = w.week_key
)
SELECT week_key, period, week_in_period, week_start, week_end, is_night_user,
       count(*) AS customers,
       sum(daytime_orders) AS daytime_orders,
       avg(daytime_orders) AS daytime_orders_per_customer
FROM panel
GROUP BY week_key, period, week_in_period, week_start, week_end, is_night_user
ORDER BY week_start, is_night_user;
