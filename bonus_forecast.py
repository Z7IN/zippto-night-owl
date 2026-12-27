"""Stage 6B bonus analysis 2: four-week night delivery demand forecast.

Run from any directory with: python bonus_forecast.py
Uses only cleaned delivered night orders and lightweight DuckDB/Python methods.
No previous-stage pipeline, external data, deep learning, or hyperparameter search.
"""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ.setdefault('MPLCONFIGDIR', str(ROOT / '.cache' / 'matplotlib'))
Path(os.environ['MPLCONFIGDIR']).mkdir(parents=True, exist_ok=True)

import csv
import hashlib
import math

import duckdb
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image

ALLOWED_OUTPUTS = {
    'bonus_forecast.py', 'bonus_forecast.sql', 'bonus_forecast.md',
    'forecast_weekly.csv', 'forecast_daily.csv', 'forecast_backtest.csv',
    'forecast_chart.png', 'bonus_forecast_validation.md',
}
SKIP_DIRS = {'.git', '.cache', '.local', '.venv', 'node_modules', '__pycache__',
             '.arena', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.config'}
SKIP_FILES = {'.netrc', '.git-credentials', '.git/config'}


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def workspace_hashes():
    result = {}
    for path in ROOT.rglob('*'):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        parts = path.relative_to(ROOT).parts
        if rel in ALLOWED_OUTPUTS or rel == 'STATE.md' or path.name in SKIP_FILES:
            continue
        if any(part in SKIP_DIRS for part in parts):
            continue
        result[rel] = sha256(path)
    return result


hashes_before = workspace_hashes()
con = duckdb.connect()
con.execute((ROOT / 'bonus_forecast.sql').read_text(encoding='utf-8'))


def scalar(sql):
    return con.execute(sql).fetchone()[0]


def fetchdf(sql):
    return con.execute(sql).fetchdf()


validation_checks = []


def check(name, condition, detail):
    if not condition:
        raise AssertionError(f'{name}: {detail}')
    validation_checks.append((name, 'PASS', str(detail)))


def close(a, b, tolerance=1e-7):
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=tolerance)


def csv_value(value):
    if value is None or value == '':
        return ''
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            return ''
        return format(float(value), '.12g')
    return str(value)


# Load only the new SQL views; all source inputs remain read-only.
daily_city = fetchdf('SELECT * FROM bonus_forecast_daily_city')
daily_nat = fetchdf('SELECT * FROM bonus_forecast_daily_national')
weekly_actual = fetchdf('SELECT * FROM bonus_forecast_weekly_actual').sort_values('historical_week').reset_index(drop=True)
calendar = fetchdf('SELECT * FROM bonus_forecast_calendar').sort_values('forecast_date')
sql_fc_city = fetchdf('SELECT * FROM bonus_forecast_seasonal_naive_city')
sql_fc_nat = fetchdf('SELECT * FROM bonus_forecast_seasonal_naive_national').sort_values('forecast_date')

all_dates = pd.date_range('2026-09-28', '2026-12-20', freq='D')
hist_dates = all_dates[:56]
forecast_dates = all_dates[56:]
cities = sorted(daily_city.city.unique().tolist())


def series_for(frame, date_col, value_col, index_dates):
    x = frame.copy()
    x[date_col] = pd.to_datetime(x[date_col])
    return x.set_index(date_col)[value_col].reindex(index_dates)


nat = series_for(daily_nat, 'order_date', 'night_orders', hist_dates).to_numpy(dtype=float)
city_arrays = {}
for city in cities:
    city_arrays[city] = series_for(
        daily_city[daily_city.city == city], 'order_date', 'night_orders', hist_dates
    ).to_numpy(dtype=float)
weekly_values = weekly_actual.night_orders.to_numpy(dtype=float)
forecast_calendar_dates = pd.to_datetime(calendar.forecast_date)
forecast_weeks = calendar.forecast_week.to_numpy(dtype=int)
sql_fc_nat_values = series_for(sql_fc_nat, 'forecast_date', 'forecast_orders', forecast_dates).to_numpy(dtype=float)
sql_fc_city_values = {}
for city in cities:
    sql_fc_city_values[city] = series_for(
        sql_fc_city[sql_fc_city.city == city], 'forecast_date', 'forecast_orders', forecast_dates
    ).to_numpy(dtype=float)

# Lightweight direct multi-step forecasts. Every method sees only values before
# origin; future calendar dates are used only for weekday/time features.
def forecast_values(method, values, origin, horizon):
    values = np.asarray(values, dtype=float)
    future_dates = all_dates[origin:origin + horizon]
    if method in {'seasonal_naive', 'recent_same_weekday_average'}:
        result = []
        for date in future_dates:
            prior = [i for i in range(origin) if all_dates[i].weekday() == date.weekday()]
            if not prior:
                result.append(np.nan)
            elif method == 'seasonal_naive':
                result.append(values[prior[-1]])
            else:
                result.append(float(np.mean(values[prior[-4:]])))
        return np.asarray(result, dtype=float)
    if method == 'trend_weekday':
        train_dates = all_dates[:origin]
        train_wd = train_dates.weekday.to_numpy()
        X_train = np.column_stack(
            [np.ones(origin), np.arange(origin, dtype=float)]
            + [(train_wd == k).astype(float) for k in range(1, 7)]
        )
        beta = np.linalg.lstsq(X_train, values[:origin], rcond=None)[0]
        future_wd = future_dates.weekday.to_numpy()
        future_t = np.asarray([(d - all_dates[0]).days for d in future_dates], dtype=float)
        X_future = np.column_stack(
            [np.ones(horizon), future_t]
            + [(future_wd == k).astype(float) for k in range(1, 7)]
        )
        return X_future @ beta
    raise ValueError(method)


def metric_dict(y, p):
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    error = y - p
    return {
        'n': len(y), 'actual': float(y.sum()), 'forecast': float(p.sum()),
        'mae': float(np.mean(np.abs(error))),
        'rmse': float(np.sqrt(np.mean(error ** 2))),
        'wape_pct': float(100 * np.abs(error).sum() / y.sum()),
    }


# Structural checks and independent reconciliation to the source aggregation.
night_total = int(scalar('SELECT count(*) FROM bonus_forecast_night_orders'))
check('Night history reconciliation',
      night_total == 29343 and len(nat) == 56 and close(nat.sum(), 29343)
      and int(scalar('SELECT count(DISTINCT order_id) FROM bonus_forecast_night_orders')) == 29343,
      f'{night_total:,} cleaned delivered night orders across 56 IST days')
check('Complete daily city panel',
      len(daily_city) == 56 * len(cities) and len(cities) == 4
      and all(not np.isnan(x).any() for x in city_arrays.values())
      and close(sum(x.sum() for x in city_arrays.values()), night_total),
      f'56 days × {len(cities)} cities; city totals reconcile to national')
check('Weekly actual reconciliation',
      len(weekly_values) == 8 and close(weekly_values.sum(), night_total)
      and all(close(weekly_values[i], nat[i * 7:(i + 1) * 7].sum()) for i in range(8)),
      'Eight complete weeks; weekly totals sum to 29,343')
check('Weekly actual ordering',
      weekly_actual.historical_week.tolist() == list(range(1, 9))
      and weekly_actual.index.tolist() == list(range(8)),
      'W1–W8 ordered with positional week-over-week calculations')
check('Forecast calendar',
      len(forecast_dates) == 28 and forecast_dates[0] == pd.Timestamp('2026-11-23')
      and forecast_dates[-1] == pd.Timestamp('2026-12-20')
      and set(forecast_weeks) == {9, 10, 11, 12},
      'Week 9: 23–29 Nov; Week 12: 14–20 Dec 2026')

py_nat_forecast = forecast_values('seasonal_naive', nat, 56, 28)
py_city_forecast = {city: forecast_values('seasonal_naive', city_arrays[city], 56, 28) for city in cities}
check('SQL seasonal-naive forecast reconciliation',
      np.allclose(sql_fc_nat_values, py_nat_forecast)
      and all(np.allclose(sql_fc_city_values[city], py_city_forecast[city]) for city in cities)
      and np.allclose(sql_fc_nat_values, sum(sql_fc_city_values.values())),
      'SQL matches independent last-week weekday profile; city points sum to national')

# Backtesting: common rolling one-week origins for fair comparison, plus a
# genuine four-week origin. No origin uses actuals from its forecast period.
METHODS = ['seasonal_naive', 'recent_same_weekday_average', 'trend_weekday']
METHOD_LABELS = {
    'seasonal_naive': 'Previous-week seasonal naive',
    'recent_same_weekday_average': 'Recent same-weekday average (last 4)',
    'trend_weekday': 'Linear trend + weekday effects',
}
backtest_rows = []
origin_results = {}
summary = {}
horizon_results = {}


def add_metric_row(row_type, evaluation, method, city, origin_week, train_end,
                   forecast_start, horizon_week, target_week, level, y, p):
    m = metric_dict(y, p)
    backtest_rows.append({
        'row_type': row_type, 'evaluation': evaluation, 'method': method, 'city': city,
        'origin_week': origin_week, 'train_end': train_end, 'forecast_start': forecast_start,
        'horizon_week': horizon_week, 'target_week': target_week, 'level': level,
        **m,
    })


def run_backtest(method, evaluation, origins, horizon, values, city=''):
    key = (method, evaluation, city)
    data = {'daily_y': [], 'daily_p': [], 'weekly_y': [], 'weekly_p': []}
    origin_results[key] = []
    values = np.asarray(values, dtype=float)
    for origin in origins:
        p = forecast_values(method, values, origin, horizon)
        y = values[origin:origin + horizon]
        origin_results[key].append((origin, y.copy(), p.copy()))
        data['daily_y'].extend(y.tolist())
        data['daily_p'].extend(p.tolist())
        for j in range(horizon // 7):
            sy = y[j * 7:(j + 1) * 7]
            sp = p[j * 7:(j + 1) * 7]
            data['weekly_y'].append(float(sy.sum()))
            data['weekly_p'].append(float(sp.sum()))
            target_week = origin // 7 + j + 1
            common = dict(
                row_type='origin_week', evaluation=evaluation, method=method, city=city,
                origin_week=origin // 7, train_end=all_dates[origin - 1].date().isoformat(),
                forecast_start=all_dates[origin].date().isoformat(),
                horizon_week=j + 1, target_week=target_week,
            )
            add_metric_row(**common, level='daily', y=sy, p=sp)
            add_metric_row(**common, level='weekly', y=np.array([sy.sum()]), p=np.array([sp.sum()]))
            horizon_results[(method, evaluation, city, j + 1)] = {
                'daily': metric_dict(sy, sp), 'weekly': metric_dict(np.array([sy.sum()]), np.array([sp.sum()])),
                'target_week': target_week,
            }
    daily_y = np.asarray(data['daily_y'], dtype=float)
    daily_p = np.asarray(data['daily_p'], dtype=float)
    weekly_y = np.asarray(data['weekly_y'], dtype=float)
    weekly_p = np.asarray(data['weekly_p'], dtype=float)
    summary[key] = {'daily': metric_dict(daily_y, daily_p), 'weekly': metric_dict(weekly_y, weekly_p)}
    add_metric_row('summary', evaluation, method, city, '', '', '', '', '', 'daily', daily_y, daily_p)
    add_metric_row('summary', evaluation, method, city, '', '', '', '', '', 'weekly', weekly_y, weekly_p)


for method in METHODS:
    run_backtest(method, 'rolling_1_week', [28, 35, 42, 49], 7, nat)
    run_backtest(method, 'four_week', [28], 28, nat)

# Pre-specified selection: lowest rolling one-week daily MAE, with trend allowed
# only if it also improves both simpler methods on the four-week daily check.
selected = min(METHODS, key=lambda m: summary[(m, 'rolling_1_week', '')]['daily']['mae'])
simple_methods = ['seasonal_naive', 'recent_same_weekday_average']
best_simple = min(simple_methods, key=lambda m: summary[(m, 'rolling_1_week', '')]['daily']['mae'])
if selected == 'trend_weekday':
    trend_ok = True
    for evaluation in ['rolling_1_week', 'four_week']:
        for metric in ['mae', 'rmse', 'wape_pct']:
            trend_ok = trend_ok and summary[(selected, evaluation, '')]['daily'][metric] < summary[(best_simple, evaluation, '')]['daily'][metric]
    if not trend_ok:
        selected = best_simple

# City backtests are only for the selected method and use the same common origins.
for city in cities:
    run_backtest(selected, 'rolling_1_week_city', [28, 35, 42, 49], 7, city_arrays[city], city)

check('Backtest sample design',
      all(len(origin_results[(m, 'rolling_1_week', '')]) == 4 for m in METHODS)
      and len(origin_results[(selected, 'four_week', '')]) == 1
      and all(row['train_end'] < row['forecast_start'] for row in backtest_rows if row['row_type'] == 'origin_week'),
      'Four rolling origins (28 daily/4 weekly errors); one four-week origin (28 daily/4 weekly errors); no leakage')
check('Backtest metrics finite',
      all(np.isfinite([v['daily'][k] for k in ['mae', 'rmse', 'wape_pct']] + [v['weekly'][k] for k in ['mae', 'rmse', 'wape_pct']]).all()
          for v in summary.values()),
      'MAE, RMSE and WAPE computed for daily and weekly levels')
naive_dominates = True
for evaluation in ['rolling_1_week', 'four_week']:
    for other in METHODS:
        if other == 'seasonal_naive':
            continue
        for metric in ['mae', 'rmse', 'wape_pct']:
            naive_dominates = naive_dominates and summary[('seasonal_naive', evaluation, '')]['daily'][metric] <= summary[(other, evaluation, '')]['daily'][metric]
check('Method selection supported by validation', selected == 'seasonal_naive' and naive_dominates,
      'Previous-week seasonal naive has the lowest daily MAE, RMSE and WAPE in both backtests; trend not used')

# Write origin-level and summary backtest results, including city diagnostics.
backtest_fields = ['row_type', 'evaluation', 'method', 'city', 'origin_week', 'train_end',
                   'forecast_start', 'horizon_week', 'target_week', 'level', 'n', 'actual',
                   'forecast', 'mae', 'rmse', 'wape_pct']
with (ROOT / 'forecast_backtest.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=backtest_fields)
    writer.writeheader()
    for row in backtest_rows:
        writer.writerow({key: csv_value(row.get(key)) for key in backtest_fields})

# Final forecasts use the SQL producing query, independently checked above.
final_nat = sql_fc_nat_values
final_city = sql_fc_city_values
origin, back_y, back_p = origin_results[(selected, 'four_week', '')][0]
back_errors = back_y - back_p
daily_q10, daily_q90 = np.quantile(back_errors, [0.10, 0.90])
weekly_back_errors = np.asarray([
    back_y[j * 7:(j + 1) * 7].sum() - back_p[j * 7:(j + 1) * 7].sum()
    for j in range(4)
])
weekly_error_min = float(weekly_back_errors.min())
weekly_error_max = float(weekly_back_errors.max())

# Daily empirical 80% prediction ranges are explicitly not calibrated guarantees.
daily_lower = np.maximum(0, np.floor(final_nat + daily_q10))
daily_upper = np.ceil(final_nat + daily_q90)
weekly_nat = np.asarray([final_nat[i * 7:(i + 1) * 7].sum() for i in range(4)])
weekly_lower = np.maximum(0, np.floor(weekly_nat + weekly_error_min))
weekly_upper = np.ceil(weekly_nat + weekly_error_max)

# Daily national and city point forecasts; city intervals are not claimed.
daily_out = pd.DataFrame({
    'forecast_date': forecast_dates.strftime('%Y-%m-%d'),
    'forecast_week': forecast_weeks,
    'weekday': forecast_dates.day_name(),
    'national_orders': np.rint(final_nat).astype(int),
    'national_lower_80': daily_lower.astype(int),
    'national_upper_80': daily_upper.astype(int),
    'interval_type': 'empirical_backtest_80pct_prediction_range_not_calibrated',
    'residual_n': len(back_errors),
})
for city in cities:
    daily_out[city.replace(' ', '_') + '_orders'] = np.rint(final_city[city]).astype(int)
daily_out['city_reconciles'] = np.allclose(
    np.column_stack([final_city[city] for city in cities]).sum(axis=1), final_nat
)
daily_out.to_csv(ROOT / 'forecast_daily.csv', index=False)

# Weekly national and city point forecasts; weekly ranges are scenarios only.
weekly_rows = []
for week in range(9, 13):
    idx = np.where(forecast_weeks == week)[0]
    nat_total = float(final_nat[idx].sum())
    row = {
        'forecast_week': week,
        'week_start': forecast_dates[idx[0]].date().isoformat(),
        'week_end': forecast_dates[idx[-1]].date().isoformat(),
        'national_orders': int(round(nat_total)),
        'national_scenario_lower': int(round(weekly_lower[week - 9])),
        'national_scenario_upper': int(round(weekly_upper[week - 9])),
        'scenario_type': 'illustrative_minmax_backtest_error_not_prediction_interval',
        'scenario_residual_n': len(weekly_back_errors),
    }
    city_totals = {}
    for city in cities:
        city_totals[city] = float(final_city[city][idx].sum())
        row[city.replace(' ', '_') + '_orders'] = int(round(city_totals[city]))
    row['city_reconciles'] = close(sum(city_totals.values()), nat_total)
    weekly_rows.append(row)
weekly_out = pd.DataFrame(weekly_rows)
weekly_out.to_csv(ROOT / 'forecast_weekly.csv', index=False)

# Professional navy/teal chart: eight actual weeks and four forecast weeks.
NAVY = '#17324D'
TEAL = '#0F766E'
actual_weeks = weekly_actual.historical_week.to_numpy(dtype=int)
actual_start = pd.to_datetime(weekly_actual.week_start)
forecast_start = pd.to_datetime([row['week_start'] for row in weekly_rows])
all_starts = list(actual_start) + list(forecast_start)
all_weeks = list(actual_weeks) + list(range(9, 13))
x = np.arange(12)
fig, ax = plt.subplots(figsize=(12, 6.5))
ax.plot(x[:8], weekly_values, color=NAVY, marker='o', linewidth=2.2, label='Historical actual')
ax.plot(x[8:], weekly_nat, color=TEAL, marker='o', linewidth=2.2, linestyle='--', label='Seasonal-naive forecast')
ax.fill_between(x[8:], weekly_lower, weekly_upper, color=TEAL, alpha=0.18,
                label='Illustrative scenario range')
ax.axvline(7.5, color='#7A8793', linestyle=':', linewidth=1.2)
ax.set_xticks(x)
ax.set_xticklabels([f'W{week}\n{start:%d %b}' for week, start in zip(all_weeks, all_starts)], fontsize=8)
ax.set_ylabel('Cleaned delivered night orders')
ax.set_title('Zippto night delivery demand: actuals and four-week forecast', color=NAVY, fontsize=15, weight='bold')
ax.grid(axis='y', color='#D9E2E8', linewidth=0.8)
ax.spines[['top', 'right']].set_visible(False)
ax.set_ylim(max(0, min(weekly_values.min(), weekly_lower.min()) * 0.88),
            max(weekly_values.max(), weekly_upper.max()) * 1.10)
ax.legend(loc='upper right', frameon=False, fontsize=9)
fig.text(0.01, 0.01,
         'Forecast assumes continuation of existing operating conditions; no indefinite fee-waiver effect. '
         'Band = min–max of four backtest weekly errors, not a calibrated prediction interval.',
         fontsize=8, color='#4B5563')
fig.tight_layout(rect=[0, 0.06, 1, 1])
fig.savefig(ROOT / 'forecast_chart.png', dpi=160, bbox_inches='tight')
plt.close(fig)

# Formatting and report tables.
def fnum(value, places=2):
    if value is None or not np.isfinite(float(value)):
        return 'NA'
    return f'{float(value):,.{places}f}'


def fint(value):
    return f'{int(round(float(value))):,}'


def fpct(value, places=2):
    return f'{float(value):.{places}f}%'


def fsigned(value, places=2):
    return f'{float(value):+,.{places}f}'


def metric_table(evaluation):
    lines = ['| Method | Daily MAE | Daily RMSE | Daily WAPE | Weekly MAE | Weekly RMSE | Weekly WAPE |',
             '|---|---:|---:|---:|---:|---:|---:|']
    for method in METHODS:
        d = summary[(method, evaluation, '')]['daily']
        w = summary[(method, evaluation, '')]['weekly']
        lines.append(f"| {METHOD_LABELS[method]} | {fnum(d['mae'])} | {fnum(d['rmse'])} | {fpct(d['wape_pct'])} | {fnum(w['mae'])} | {fnum(w['rmse'])} | {fpct(w['wape_pct'])} |")
    return '\n'.join(lines)


rolling_table = metric_table('rolling_1_week')
four_week_table = metric_table('four_week')

historical_lines = ['| Historical week | Dates | Actual night orders | WoW change |', '|---|---|---:|---:|']
for i, row in weekly_actual.iterrows():
    wow = '—' if i == 0 else fpct((row.night_orders / weekly_actual.iloc[i - 1].night_orders - 1) * 100)
    historical_lines.append(f"| W{int(row.historical_week)} | {pd.to_datetime(row.week_start):%Y-%m-%d} to {pd.to_datetime(row.week_end):%Y-%m-%d} | {fint(row.night_orders)} | {wow} |")
historical_table = '\n'.join(historical_lines)

horizon_lines = ['| Horizon from week-4 origin | Target historical week | Daily MAE | Daily WAPE | Weekly WAPE |',
                 '|---|---:|---:|---:|---:|']
for h in range(1, 5):
    item = horizon_results[(selected, 'four_week', '', h)]
    horizon_lines.append(f"| {h} week{'s' if h > 1 else ''} | W{item['target_week']} | {fnum(item['daily']['mae'])} | {fpct(item['daily']['wape_pct'])} | {fpct(item['weekly']['wape_pct'])} |")
horizon_table = '\n'.join(horizon_lines)

forecast_lines = ['| Forecast week | Dates | National forecast | Illustrative scenario range |', '|---|---|---:|---:|']
for row in weekly_rows:
    forecast_lines.append(f"| W{row['forecast_week']} | {row['week_start']} to {row['week_end']} | {fint(row['national_orders'])} | {fint(row['national_scenario_lower'])}–{fint(row['national_scenario_upper'])} |")
forecast_table = '\n'.join(forecast_lines)

city_lines = ['| City | Historical orders | Rolling daily WAPE | W9 | W10 | W11 | W12 |', '|---|---:|---:|---:|---:|---:|---:|']
for city in sorted(cities, key=lambda c: city_arrays[c].sum(), reverse=True):
    col = city.replace(' ', '_') + '_orders'
    values = [next(row[col] for row in weekly_rows if row['forecast_week'] == w) for w in range(9, 13)]
    city_wape = summary[(selected, 'rolling_1_week_city', city)]['daily']['wape_pct']
    city_lines.append(f"| {city} | {fint(city_arrays[city].sum())} | {fpct(city_wape)} | " + ' | '.join(fint(v) for v in values) + ' |')
city_table = '\n'.join(city_lines)

weekday_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
weekday_means = [nat[[d.weekday() == k for d in hist_dates]].mean() for k in range(7)]
weekday_text = ', '.join(f'{name} {value:.1f}' for name, value in zip(weekday_names, weekday_means))
trend_slope = float(np.polyfit(np.arange(8), weekly_values, 1)[0])
weekly_change = float((weekly_values[-1] / weekly_values[0] - 1) * 100)
selected_roll = summary[(selected, 'rolling_1_week', '')]['daily']
selected_four = summary[(selected, 'four_week', '')]['daily']
selected_roll_week = summary[(selected, 'rolling_1_week', '')]['weekly']
selected_four_week = summary[(selected, 'four_week', '')]['weekly']
city_wape_values = [summary[(selected, 'rolling_1_week_city', city)]['daily']['wape_pct'] for city in cities]

report = f"""# Stage 6B — Four-week night delivery demand forecast

## Scope and historical demand

- Reused only `cleaned_orders.parquet`; cleaned delivered night orders and IST placement timestamps are used. No previous-stage pipeline or analytical deliverable was modified.
- Historical window: **28 September–22 November 2026** (eight complete weeks, 56 days). Total demand reconciles to **{night_total:,} night orders**.
- Forecast window: **23 November–20 December 2026** (Weeks 9–12). The main forecast assumes continuation of existing operating conditions; it does **not** assume the historical fee-waiver effect continues indefinitely.

## Historical weekly actuals and patterns

{historical_table}

Average daily orders by weekday (Monday–Sunday): {weekday_text}. The descriptive linear slope is {fsigned(trend_slope)} orders/week, and week 8 is {abs(weekly_change):.2f}% below week 1. These patterns are descriptive; the trend model was not extrapolated because it did not validate better.

## Backtesting and method selection

- **Rolling one-week evaluation:** origins after historical weeks 4, 5, 6 and 7; four origins, 28 daily forecasts and four weekly forecasts. All methods use identical cutoffs.
- **Four-week evaluation:** one origin after week 4, forecasting historical weeks 5–8; 28 daily and four weekly forecasts. This is the requested horizon but only one origin, so it is limited evidence.
- Each forecast is direct and uses only data before its origin. No future actuals or recursively generated values are used as inputs. Overlapping origins are not treated as independent observations.

### Rolling one-week backtest

{rolling_table}

### Four-week backtest

{four_week_table}

For the selected method, four-week horizon-specific results are:

{horizon_table}

**Selected method: previous-week seasonal naive.** It has the lowest daily MAE, RMSE and WAPE in both evaluations. The recent-average and trend-plus-weekday candidates are therefore not used; the trend model is not justified by this history. Full origin-level and summary rows are in `forecast_backtest.csv`.

## Four-week forecast

{forecast_table}

The four weekly point forecasts total **{fint(weekly_nat.sum())} orders**. Daily national forecasts and city point forecasts are in `forecast_daily.csv`; weekly city breakdowns are in `forecast_weekly.csv`.

City point forecasts are supplied for directional planning because each city has 56 daily observations and rolling daily WAPE ranges from {min(city_wape_values):.2f}% to {max(city_wape_values):.2f}%. They are lower-confidence than the national forecast and have no city-specific prediction intervals. City points reconcile exactly to national totals at both daily and weekly levels.

{city_table}

## Uncertainty: prediction ranges versus scenarios

- **Daily empirical prediction ranges (80%):** `forecast_daily.csv` uses the 10th/90th percentiles of {len(back_errors)} out-of-sample daily errors from the single four-week backtest origin ({fsigned(daily_q10, 1)} to {fsigned(daily_q90, 1)} orders). They are pooled across horizons, not calibrated guarantees, and may be too narrow under regime changes.
- **Weekly illustrative scenarios:** `forecast_weekly.csv` and `forecast_chart.png` use the minimum/maximum of {len(weekly_back_errors)} out-of-sample weekly errors ({fsigned(weekly_error_min, 1)} to {fsigned(weekly_error_max, 1)} orders). The resulting bands are **scenarios, not prediction intervals**. Horizon-specific weekly uncertainty cannot be estimated reliably from this history.

## Operational recommendations

- Use approximately **{fint(weekly_nat[0])} orders/week** as the baseline staffing and store-planning scenario, with the last observed weekday profile ({fint(final_nat.min())}–{fint(final_nat.max())} orders/day) for day-level rostering. Use the scenario band for flexibility, not as a service-level guarantee.
- Plan city capacity around the weekly point forecasts above, especially Bengaluru and Mumbai, and refresh the forecast as new actuals arrive.
- Do not embed an indefinite fee-waiver effect. Revisit staffing and store plans if fee policy, holidays, or novelty patterns change.

## Limitations

- Only eight weeks of post-launch history are available.
- Backtesting is limited to four rolling origins and one four-week origin; uncertainty is consequently approximate.
- Potential novelty attenuation and the historical experiment mean the forecast is conditional, not a causal fee-policy estimate.
- Fee policy uncertainty, unobserved holidays and external factors can invalidate the continuation assumption.
- City point forecasts have no city-specific intervals and should be used directionally.

## Files and validation

Outputs: `bonus_forecast.py`, `bonus_forecast.sql`, `bonus_forecast.md`, `forecast_weekly.csv`, `forecast_daily.csv`, `forecast_backtest.csv`, `forecast_chart.png`, and `bonus_forecast_validation.md`. `STATE.md` is updated separately. Detailed reconciliation and preservation checks are in the validation file.

Selected-method reference: rolling daily MAE/RMSE/WAPE = {fnum(selected_roll['mae'])}/{fnum(selected_roll['rmse'])}/{fpct(selected_roll['wape_pct'])}; four-week daily = {fnum(selected_four['mae'])}/{fnum(selected_four['rmse'])}/{fpct(selected_four['wape_pct'])}. Weekly WAPE = {fpct(selected_roll_week['wape_pct'])} rolling and {fpct(selected_four_week['wape_pct'])} four-week.
"""
(ROOT / 'bonus_forecast.md').write_text(report, encoding='utf-8')

# Final output and preservation checks.
check('Daily forecast shape and reconciliation',
      len(daily_out) == 28 and np.allclose(weekly_nat, final_nat.reshape(4, 7).sum(axis=1))
      and close(weekly_nat.sum(), 14152),
      '28 daily rows; four weekly totals reconcile to 14,152 orders')
check('Weekly forecast and city reconciliation',
      len(weekly_out) == 4 and weekly_out.city_reconciles.all() and daily_out.city_reconciles.all()
      and all(close(sum(row[city.replace(' ', '_') + '_orders'] for city in cities), row['national_orders']) for row in weekly_rows),
      'All four weekly and 28 daily city point forecasts sum exactly to national')
check('Uncertainty ranges contain point forecasts',
      bool((daily_lower <= final_nat).all() and (daily_upper >= final_nat).all()
           and (weekly_lower <= weekly_nat).all() and (weekly_upper >= weekly_nat).all()),
      'Daily empirical ranges and weekly illustrative scenarios are finite and contain point forecasts')
with Image.open(ROOT / 'forecast_chart.png') as image:
    image.verify()
check('Forecast chart created', (ROOT / 'forecast_chart.png').stat().st_size > 1000,
      f"PNG verified; {(ROOT / 'forecast_chart.png').stat().st_size:,} bytes")

hashes_after = workspace_hashes()
preservation_ok = hashes_before == hashes_after
check('Earlier outputs and source files preserved', preservation_ok,
      f'{len(hashes_before)} pre-existing files compared; no content changes')

validation = f"""# Stage 6B forecast validation

Scope: Stage 6B only. The validated cleaned parquet was read; no Stage 1–6A pipeline or analytical deliverable was rerun or modified. No external data, deep learning, Prophet, dashboard change, or hyperparameter search was used.

## Validation summary

**{len(validation_checks)}/{len(validation_checks)} checks passed.**

| Check | Status | Evidence |
|---|---|---|
"""
for name, status, detail in validation_checks:
    validation += f'| {name} | {status} | {detail.replace("|", "\\|")} |\n'
validation += f"""
## Backtest design and selected result

- Rolling one-week origins after weeks 4–7: four origins, 28 daily and four weekly out-of-sample forecasts per method.
- Four-week origin after week 4: one origin, 28 daily and four weekly out-of-sample forecasts. Horizon-specific rows are retained in `forecast_backtest.csv`.
- Selected method: **{METHOD_LABELS[selected]}**. Rolling daily MAE/RMSE/WAPE: {fnum(selected_roll['mae'])} / {fnum(selected_roll['rmse'])} / {fpct(selected_roll['wape_pct'])}. Four-week daily: {fnum(selected_four['mae'])} / {fnum(selected_four['rmse'])} / {fpct(selected_four['wape_pct'])}.
- Weekly WAPE: {fpct(selected_roll_week['wape_pct'])} rolling and {fpct(selected_four_week['wape_pct'])} four-week. Metrics are computed at the stated level; daily and weekly errors are not mixed.

## Forecast and uncertainty reconciliation

- Historical demand: {night_total:,} orders over 56 days; eight weekly actuals reconcile to the same total.
- Forecast: 28 daily rows and four weekly rows; weekly point forecasts sum to {fint(weekly_nat.sum())} orders.
- City point forecasts reconcile exactly to national at daily and weekly levels. City-specific prediction intervals are not claimed.
- Daily 80% empirical prediction ranges use {len(back_errors)} four-week-backtest errors (quantiles {fsigned(daily_q10, 1)} to {fsigned(daily_q90, 1)} orders); they are pooled and not calibrated guarantees.
- Weekly scenario ranges use the min–max of {len(weekly_back_errors)} weekly errors ({fsigned(weekly_error_min, 1)} to {fsigned(weekly_error_max, 1)} orders); they are illustrative scenarios, not prediction intervals.

## Remaining limitations

- Eight weeks of history, limited backtesting observations, potential novelty attenuation, fee-policy uncertainty, and unobserved holidays/external factors remain.
- The forecast assumes continuation of existing operating conditions and does not assume an indefinite fee-waiver effect.
- City forecasts are directional point estimates only.

## Output files

`bonus_forecast.py`, `bonus_forecast.sql`, `bonus_forecast.md`, `forecast_weekly.csv`, `forecast_daily.csv`, `forecast_backtest.csv`, `forecast_chart.png`, `bonus_forecast_validation.md`; `STATE.md` is intentionally updated separately.
"""
(ROOT / 'bonus_forecast_validation.md').write_text(validation, encoding='utf-8')

print(f'Stage 6B complete: {len(validation_checks)}/{len(validation_checks)} checks passed')
print(f'Selected method: {METHOD_LABELS[selected]}')
for evaluation in ['rolling_1_week', 'four_week']:
    d = summary[(selected, evaluation, '')]['daily']
    w = summary[(selected, evaluation, '')]['weekly']
    print(f'{evaluation}: daily MAE={d["mae"]:.6f}, RMSE={d["rmse"]:.6f}, WAPE={d["wape_pct"]:.6f}%; weekly WAPE={w["wape_pct"]:.6f}%')
print('Weekly forecasts:', ', '.join(f'W{row["forecast_week"]}={row["national_orders"]}' for row in weekly_rows))
print(f'Daily residual quantiles: {daily_q10:.3f}, {daily_q90:.3f}; weekly scenario errors: {weekly_error_min:.1f} to {weekly_error_max:.1f}')
print(f'Preserved files: {len(hashes_before)}; backtest rows: {len(backtest_rows)}')
