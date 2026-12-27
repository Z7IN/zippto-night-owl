-- Stage 6B bonus analysis 2: four-week night delivery demand forecast.
-- Run from the project root in an in-memory DuckDB connection.
-- Inputs are read-only. No previous-stage pipeline is executed.
-- Cleaned delivered night orders only; IST placement timestamps.
-- Historical: [2026-09-28, 2026-11-23). Forecast: [2026-11-23, 2026-12-21).

CREATE OR REPLACE VIEW bonus_forecast_night_orders AS
SELECT order_id, city, created_at_ist
FROM read_parquet('cleaned_orders.parquet')
WHERE since_launch AND is_night
  AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
  AND created_at_ist < TIMESTAMP '2026-11-23 00:00:00';

CREATE OR REPLACE VIEW bonus_forecast_historical_days AS
SELECT CAST(d AS DATE) AS order_date
FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') t(d);

CREATE OR REPLACE VIEW bonus_forecast_cities AS
SELECT DISTINCT city
FROM bonus_forecast_night_orders;

-- Complete date x city panel; missing days would remain explicit zeros.
CREATE OR REPLACE VIEW bonus_forecast_daily_city AS
SELECT d.order_date, c.city, count(o.order_id) AS night_orders
FROM bonus_forecast_historical_days d
CROSS JOIN bonus_forecast_cities c
LEFT JOIN bonus_forecast_night_orders o
  ON o.city = c.city AND CAST(o.created_at_ist AS DATE) = d.order_date
GROUP BY d.order_date, c.city;

CREATE OR REPLACE VIEW bonus_forecast_daily_national AS
SELECT order_date, sum(night_orders) AS night_orders
FROM bonus_forecast_daily_city
GROUP BY order_date;

CREATE OR REPLACE VIEW bonus_forecast_weekly_actual AS
SELECT
    CAST(floor(date_diff('day', DATE '2026-09-28', order_date) / 7) + 1 AS INTEGER) AS historical_week,
    min(order_date) AS week_start,
    max(order_date) AS week_end,
    sum(night_orders) AS night_orders
FROM bonus_forecast_daily_national
GROUP BY 1;

CREATE OR REPLACE VIEW bonus_forecast_calendar AS
SELECT
    CAST(d AS DATE) AS forecast_date,
    CAST(9 + floor(date_diff('day', DATE '2026-11-23', CAST(d AS DATE)) / 7) AS INTEGER) AS forecast_week
FROM generate_series(DATE '2026-11-23', DATE '2026-12-20', INTERVAL '1 day') t(d);

-- Selected-method producing query: previous-week seasonal naive. For every
-- future date, use the actual value from the same weekday in 16–22 November.
-- The same direct profile is used for all four forecast weeks; no future actual
-- or recursively generated value is used as an input.
CREATE OR REPLACE VIEW bonus_forecast_seasonal_naive_city AS
SELECT f.forecast_date, f.forecast_week, d.city, d.night_orders AS forecast_orders
FROM bonus_forecast_calendar f
JOIN bonus_forecast_historical_days h
  ON h.order_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-22'
 AND date_diff('day', h.order_date, f.forecast_date) % 7 = 0
JOIN bonus_forecast_daily_city d ON d.order_date = h.order_date;

CREATE OR REPLACE VIEW bonus_forecast_seasonal_naive_national AS
SELECT forecast_date, forecast_week, sum(forecast_orders) AS forecast_orders
FROM bonus_forecast_seasonal_naive_city
GROUP BY forecast_date, forecast_week;

CREATE OR REPLACE VIEW bonus_forecast_seasonal_naive_weekly_city AS
SELECT forecast_week, city, sum(forecast_orders) AS forecast_orders
FROM bonus_forecast_seasonal_naive_city
GROUP BY forecast_week, city;

CREATE OR REPLACE VIEW bonus_forecast_seasonal_naive_weekly_national AS
SELECT forecast_week, sum(forecast_orders) AS forecast_orders
FROM bonus_forecast_seasonal_naive_city
GROUP BY forecast_week;
