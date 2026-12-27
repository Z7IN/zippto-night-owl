# Stage 4 dashboard validation

Validated with the pure dashboard metric layer, independent DuckDB queries, Streamlit `AppTest`, and a test-only Playwright Chromium inspection. No Stage 1–3 processing or statistical analysis was rerun.

## Reference metric reconciliation

| Metric | Expected | Dashboard observed | Status |
|---|---:|---:|---|
| Since-launch delivered orders | 173,726 | 173,726 | PASS |
| Night orders | 29,343 | 29,343 | PASS |
| Night share (%) | 16.890391 | 16.890391 | PASS |
| Night AOV (INR) | 475.075972 | 475.075972 | PASS |
| Day AOV (INR) | 575.300771 | 575.300771 | PASS |
| Night primary margin/order (INR) | -21.521775 | -21.521775 | PASS |
| Day primary margin/order (INR) | 97.174278 | 97.174278 | PASS |
| Night repeat rate (%) | 85.715879 | 85.715879 | PASS |
| Night on-time (%) | 80.312170 | 80.312170 | PASS |
| Day on-time (%) | 66.584016 | 66.584016 | PASS |

Ratios use underlying sums/counts. The night repeat calculation is 7,687 / 8,968 customers = 85.715879%; zero-denominator ratios return `None` and render as `—`.

## Filter and drill-down reconciliation

| Scenario | Dashboard orders | Independent DuckDB orders | Status |
|---|---:|---:|---|
| City | 58,749 | 58,749 | PASS |
| Hour band | 12,281 | 12,281 | PASS |
| Week | 21,954 | 21,954 | PASS |
| Experiment group | 88,625 | 88,625 | PASS |
| Day/Night — Night | 29,343 | 29,343 | PASS |
| Day/Night — Day | 144,383 | 144,383 | PASS |
| Combined filters | 343 | 343 | PASS |
| City → store drill-down | 9,470 | 9,470 | PASS |
| Empty selection / zero denominators | 0 | 0 | PASS |

Each non-empty scenario also matched GMV, AOV, primary margin, margin/order, repeat rate, on-time rate, customer counts, and allocated store cost within floating-point tolerance.

## Streamlit application tests

| Test | Status | Observed |
|---|---|---|
| Initial Streamlit render | PASS | No exceptions; 173,726 orders; 8 charts |
| Identifier exposure | PASS | No raw customer or order IDs in rendered outputs |
| City filter UI | PASS | Bengaluru → 58,749 orders |
| Combined city + night UI | PASS | Bengaluru + Night → 10,070 orders |
| Combined filters UI | PASS | Bengaluru + 00:00 hour + W1 + free delivery + Night → 343 orders |
| Reset filters UI | PASS | All dropdown defaults restored; 173,726 orders |
| Hour-band filter UI | PASS | 00:00-01:00 → 12,281 orders |
| Week filter UI | PASS | 1 → 21,954 orders |
| Experiment-group filter UI | PASS | free_delivery → 88,625 orders |
| City → store drill-down UI | PASS | Mumbai → SMUM00; store KPIs rendered |
| Conflicting / empty selection UI | PASS | Clear warning; zero orders; ratio cards show — |
| Reset after empty state | PASS | Default view restored |

## Presentation redesign and browser inspection

- Created `.streamlit/config.toml` with the requested light theme: primary `#0F766E`, background `#F8FAFC`, secondary background `#FFFFFF`, text `#172B4D`, and `font = "sans serif"`.
- Replaced the preselected chip lists with five compact All-default dropdowns and a header Reset filters button. The app uses `template="plotly_white"`, `theme=None`, white Plotly backgrounds, dark labels/legends, subtle gridlines, and readable hover labels.
- Inspected Chromium screenshots at 1200×750 for the default overview, filtered negative-margin view, unit-economics charts, and the separate experiment panel. Both rows of three equal-height KPI cards are visible without page-level horizontal overflow; exact KPI values remain available in the detail expander.
- Browser interactions passed for Bengaluru (58,749 orders), Bengaluru + Night (10,070 orders), reset, and Bengaluru + 04:00–05:00 empty-state recovery. The filtered negative margin and the separate negative experiment-margin card render in red.
- Playwright/Chromium is test-only tooling, not a dashboard runtime dependency.

## Preservation and runtime checks

- 9 validated Stage 1–3 artifacts have unchanged SHA-256 hashes after dashboard tests.
- Parquet filename set unchanged: ['cleaned_orders.parquet', 'cleaned_refunds.parquet', 'margin_orders.parquet', 'store_nights.parquet'].
- The cached loader returns 173,726 rows and 11 compact columns; raw `customer_id` and `order_id` fields are not returned or rendered. A pseudonymous MD5 key is used only for distinct-customer counts.
- The app reads `margin_orders.parquet`, `dataset/experiment_assignment.csv`, and validated Stage 3 aggregate CSVs. It does not write parquet files or external data.
- Streamlit server health was checked separately: HTTP 200 (`ok`) for `/_stcore/health` and HTTP 200 for `/`.

## Unresolved issues / limits

- Filtered margins sum the existing corrected order-level primary margin and its allocated store-night cost; the dashboard does not reallocate fixed costs after filtering. Validated idle store cost is INR 0.
- The refund convention remains underspecified; this dashboard intentionally displays primary contribution margin only.
