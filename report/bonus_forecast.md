# Stage 6B — Four-week night delivery demand forecast

## Scope and historical demand

- Reused only `cleaned_orders.parquet`; cleaned delivered night orders and IST placement timestamps are used. No previous-stage pipeline or analytical deliverable was modified.
- Historical window: **28 September–22 November 2026** (eight complete weeks, 56 days). Total demand reconciles to **29,343 night orders**.
- Forecast window: **23 November–20 December 2026** (Weeks 9–12). The main forecast assumes continuation of existing operating conditions; it does **not** assume the historical fee-waiver effect continues indefinitely.

## Historical weekly actuals and patterns

| Historical week | Dates | Actual night orders | WoW change |
|---|---|---:|---:|
| W1 | 2026-09-28 to 2026-10-04 | 3,946 | — |
| W2 | 2026-10-05 to 2026-10-11 | 3,766 | -4.56% |
| W3 | 2026-10-12 to 2026-10-18 | 3,791 | 0.66% |
| W4 | 2026-10-19 to 2026-10-25 | 3,560 | -6.09% |
| W5 | 2026-10-26 to 2026-11-01 | 3,538 | -0.62% |
| W6 | 2026-11-02 to 2026-11-08 | 3,637 | 2.80% |
| W7 | 2026-11-09 to 2026-11-15 | 3,567 | -1.92% |
| W8 | 2026-11-16 to 2026-11-22 | 3,538 | -0.81% |

Average daily orders by weekday (Monday–Sunday): Monday 516.8, Tuesday 530.0, Wednesday 538.5, Thursday 509.5, Friday 526.2, Saturday 520.8, Sunday 526.1. The descriptive linear slope is -51.61 orders/week, and week 8 is 10.34% below week 1. These patterns are descriptive; the trend model was not extrapolated because it did not validate better.

## Backtesting and method selection

- **Rolling one-week evaluation:** origins after historical weeks 4, 5, 6 and 7; four origins, 28 daily forecasts and four weekly forecasts. All methods use identical cutoffs.
- **Four-week evaluation:** one origin after week 4, forecasting historical weeks 5–8; 28 daily and four weekly forecasts. This is the requested horizon but only one origin, so it is limited evidence.
- Each forecast is direct and uses only data before its origin. No future actuals or recursively generated values are used as inputs. Overlapping origins are not treated as independent observations.

### Rolling one-week backtest

| Method | Daily MAE | Daily RMSE | Daily WAPE | Weekly MAE | Weekly RMSE | Weekly WAPE |
|---|---:|---:|---:|---:|---:|---:|
| Previous-week seasonal naive | 18.64 | 24.96 | 3.66% | 55.00 | 63.30 | 1.54% |
| Recent same-weekday average (last 4) | 19.27 | 25.18 | 3.78% | 89.12 | 120.57 | 2.50% |
| Linear trend + weekday effects | 22.84 | 26.93 | 4.48% | 118.14 | 134.10 | 3.31% |

### Four-week backtest

| Method | Daily MAE | Daily RMSE | Daily WAPE | Weekly MAE | Weekly RMSE | Weekly WAPE |
|---|---:|---:|---:|---:|---:|---:|
| Previous-week seasonal naive | 20.86 | 25.86 | 4.09% | 32.00 | 41.67 | 0.90% |
| Recent same-weekday average (last 4) | 28.00 | 34.32 | 5.49% | 195.75 | 199.89 | 5.48% |
| Linear trend + weekday effects | 39.00 | 45.12 | 7.65% | 257.45 | 286.32 | 7.21% |

For the selected method, four-week horizon-specific results are:

| Horizon from week-4 origin | Target historical week | Daily MAE | Daily WAPE | Weekly WAPE |
|---|---:|---:|---:|---:|
| 1 week | W5 | 14.29 | 2.83% | 0.62% |
| 2 weeks | W6 | 23.57 | 4.54% | 2.12% |
| 3 weeks | W7 | 23.57 | 4.63% | 0.20% |
| 4 weeks | W8 | 22.00 | 4.35% | 0.62% |

**Selected method: previous-week seasonal naive.** It has the lowest daily MAE, RMSE and WAPE in both evaluations. The recent-average and trend-plus-weekday candidates are therefore not used; the trend model is not justified by this history. Full origin-level and summary rows are in `forecast_backtest.csv`.

## Four-week forecast

| Forecast week | Dates | National forecast | Illustrative scenario range |
|---|---|---:|---:|
| W9 | 2026-11-23 to 2026-11-29 | 3,538 | 3,516–3,615 |
| W10 | 2026-11-30 to 2026-12-06 | 3,538 | 3,516–3,615 |
| W11 | 2026-12-07 to 2026-12-13 | 3,538 | 3,516–3,615 |
| W12 | 2026-12-14 to 2026-12-20 | 3,538 | 3,516–3,615 |

The four weekly point forecasts total **14,152 orders**. Daily national forecasts and city point forecasts are in `forecast_daily.csv`; weekly city breakdowns are in `forecast_weekly.csv`.

City point forecasts are supplied for directional planning because each city has 56 daily observations and rolling daily WAPE ranges from 8.58% to 10.40%. They are lower-confidence than the national forecast and have no city-specific prediction intervals. City points reconcile exactly to national totals at both daily and weekly levels.

| City | Historical orders | Rolling daily WAPE | W9 | W10 | W11 | W12 |
|---|---:|---:|---:|---:|---:|---:|
| Bengaluru | 10,070 | 8.59% | 1,223 | 1,223 | 1,223 | 1,223 |
| Mumbai | 8,973 | 8.58% | 1,111 | 1,111 | 1,111 | 1,111 |
| Gurugram | 5,239 | 9.12% | 619 | 619 | 619 | 619 |
| Hyderabad | 5,061 | 10.40% | 585 | 585 | 585 | 585 |

## Uncertainty: prediction ranges versus scenarios

- **Daily empirical prediction ranges (80%):** `forecast_daily.csv` uses the 10th/90th percentiles of 28 out-of-sample daily errors from the single four-week backtest origin (-26.9 to +31.6 orders). They are pooled across horizons, not calibrated guarantees, and may be too narrow under regime changes.
- **Weekly illustrative scenarios:** `forecast_weekly.csv` and `forecast_chart.png` use the minimum/maximum of 4 out-of-sample weekly errors (-22.0 to +77.0 orders). The resulting bands are **scenarios, not prediction intervals**. Horizon-specific weekly uncertainty cannot be estimated reliably from this history.

## Operational recommendations

- Use approximately **3,538 orders/week** as the baseline staffing and store-planning scenario, with the last observed weekday profile (447–551 orders/day) for day-level rostering. Use the scenario band for flexibility, not as a service-level guarantee.
- Plan city capacity around the weekly point forecasts above, especially Bengaluru and Mumbai, and refresh the forecast as new actuals arrive.
- Do not embed an indefinite fee-waiver effect. Revisit staffing and store plans if fee policy, holidays, or novelty patterns change.

## Limitations

- Only eight weeks of post-launch history are available.
- Backtesting is limited to four rolling origins and one four-week origin; uncertainty is consequently approximate.
- Potential novelty attenuation and the historical experiment mean the forecast is conditional, not a causal fee-policy estimate.
- Fee policy uncertainty, unobserved holidays and external factors can invalidate the continuation assumption.
- City point forecasts have no city-specific intervals and should be used directionally.

