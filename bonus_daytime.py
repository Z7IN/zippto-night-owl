"""Stage 6A bonus analysis 1: daytime ordering among night users.

Run from any directory with: python bonus_daytime.py
Only the requested Stage 6A outputs are written. Existing Stage 1-5 files and
source data are read-only; STATE.md is updated separately by the caller.
"""
from pathlib import Path
import csv
import hashlib
import math
import os
from datetime import timedelta

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
ALLOWED_OUTPUTS = {
    'bonus_daytime.sql', 'bonus_daytime.py', 'bonus_daytime.md',
    'bonus_daytime_metrics.csv', 'bonus_daytime_validation.md',
}
SKIP_DIRS = {'.git', '.cache', '.local', '.venv', 'node_modules', '__pycache__',
             '.arena', '.pytest_cache', '.mypy_cache', '.ruff_cache'}
SKIP_FILES = {'.netrc', '.git-credentials', '.git-credentials', '.git/config'}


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
con.execute((ROOT / 'bonus_daytime.sql').read_text(encoding='utf-8'))


def scalar(sql):
    return con.execute(sql).fetchone()[0]


def fetchdf(sql):
    return con.execute(sql).fetchdf()


customer = fetchdf('SELECT * FROM bonus_customer_metrics')
weekly = fetchdf('SELECT * FROM bonus_weekly_frequency')
post_summary = fetchdf('SELECT * FROM bonus_post_summary')
pre_summary = fetchdf('SELECT * FROM bonus_pre_summary')
assignment = fetchdf('SELECT * FROM bonus_assignment')

validation_checks = []


def check(name, condition, detail):
    if not condition:
        raise AssertionError(f'{name}: {detail}')
    validation_checks.append((name, 'PASS', str(detail)))


def close(a, b, tolerance=1e-7):
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=tolerance)


# Structural and preservation checks use independent source queries where possible.
n_clean = int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet')"))
n_clean_ids = int(scalar("SELECT count(DISTINCT order_id) FROM read_parquet('cleaned_orders.parquet')"))
n_customers = int(scalar("SELECT count(*) FROM read_csv_auto('dataset/customers.csv', header=true)"))
n_assignments = int(scalar('SELECT count(*) FROM bonus_assignment'))
n_assigned_ids = int(scalar('SELECT count(DISTINCT customer_id) FROM bonus_assignment'))
check('Cleaned input grain', n_clean == 316981 and n_clean_ids == n_clean,
      f'{n_clean:,} rows / {n_clean_ids:,} distinct order IDs')
check('Eligible customer and assignment grain',
      len(customer) == n_customers == 42000 and n_assignments == n_assigned_ids == 42000
      and customer.customer_id.nunique() == n_customers,
      f'{n_customers:,} customers; {n_assignments:,} unique assignments')
check('Customer/assignment references',
      int(scalar('SELECT count(*) FROM bonus_assignment a LEFT JOIN read_csv_auto(\'dataset/customers.csv\', header=true) c USING(customer_id) WHERE c.customer_id IS NULL')) == 0
      and int(scalar('SELECT count(*) FROM bonus_eligible_customers WHERE assigned_at IS NULL')) == 0,
      'All assignments match customers; every eligible customer has one assignment')
check('Cleaned flags and required fields',
      int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE customer_id IS NULL OR created_at_ist IS NULL OR gmv IS NULL")) == 0
      and int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE is_night <> (created_at_ist >= date_trunc('day', created_at_ist) AND created_at_ist < date_trunc('day', created_at_ist) + interval '4 hours')")) == 0
      and int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE since_launch <> (created_at_ist >= timestamp '2026-09-28')")) == 0,
      'No null keys/GMV; night and launch flags agree with IST timestamps')
check('Sixteen-week order coverage',
      int(scalar('SELECT count(*) FROM bonus_orders')) == n_clean
      and int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') o LEFT JOIN bonus_weeks w ON o.created_at_ist >= w.week_start AND o.created_at_ist < w.week_end WHERE w.week_key IS NULL")) == 0,
      'All 316,981 cleaned orders fall in the aligned 16-week calendar')
check('Customer panel completeness',
      len(customer) == 42000 and customer.customer_id.nunique() == 42000
      and customer.city.notna().all()
      and customer[['pre_day_orders', 'pre_day_gmv', 'post_day_orders', 'post_day_gmv', 'post_all_orders']].notna().all().all(),
      'One row per eligible customer; zero metrics retained')

night_mask = customer.is_night_user.astype(bool).to_numpy()
night = customer.loc[night_mask].copy()
non_night = customer.loc[~night_mask].copy()
night_count = len(night)
non_night_count = len(non_night)
zero_post = customer.loc[customer.post_all_orders == 0]
zero_post_non = zero_post.loc[~zero_post.is_night_user.astype(bool)]
direct_night_customers = int(scalar("SELECT count(DISTINCT customer_id) FROM read_parquet('cleaned_orders.parquet') WHERE since_launch AND is_night"))
check('Night/non-night population definition',
      night_count == direct_night_customers and night_count + non_night_count == 42000
      and len(zero_post) == 4420 and len(zero_post_non) == len(zero_post),
      f'Night={night_count:,}; non-night={non_night_count:,}; zero-post-launch={len(zero_post):,} (all non-night)')

# Reconcile customer aggregates directly to cleaned orders, not to another view.
post_day_orders_direct = int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE since_launch AND NOT is_night"))
post_day_gmv_direct = float(scalar("SELECT sum(gmv) FROM read_parquet('cleaned_orders.parquet') WHERE since_launch AND NOT is_night"))
pre_day_orders_direct = int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE NOT since_launch AND NOT is_night"))
pre_day_gmv_direct = float(scalar("SELECT sum(gmv) FROM read_parquet('cleaned_orders.parquet') WHERE NOT since_launch AND NOT is_night"))
check('Post-launch daytime totals reconcile',
      int(customer.post_day_orders.sum()) == post_day_orders_direct
      and close(customer.post_day_gmv.sum(), post_day_gmv_direct, 1e-5),
      f'{post_day_orders_direct:,} orders; INR {post_day_gmv_direct:,.2f} GMV')
check('Pre-launch daytime totals reconcile',
      int(customer.pre_day_orders.sum()) == pre_day_orders_direct
      and close(customer.pre_day_gmv.sum(), pre_day_gmv_direct, 1e-5),
      f'{pre_day_orders_direct:,} orders; INR {pre_day_gmv_direct:,.2f} GMV')
check('Night-order definition reconciles',
      int(customer.post_night_orders.sum()) == int(scalar("SELECT count(*) FROM read_parquet('cleaned_orders.parquet') WHERE since_launch AND is_night")),
      f"{int(customer.post_night_orders.sum()):,} cleaned delivered night orders")

# Weekly panel: 2 groups x 16 weeks, with constant full-population denominators.
check('Weekly panel shape and denominators',
      len(weekly) == 32 and weekly.groupby(['week_key', 'is_night_user']).size().eq(1).all()
      and all(int(r.customers) == (night_count if bool(r.is_night_user) else non_night_count) for r in weekly.itertuples()),
      '32 rows; every week retains the full group denominator')
weekly_ok = True
for is_night, frame in [(True, night), (False, non_night)]:
    for period in ['pre', 'post']:
        actual = int(weekly.loc[(weekly.is_night_user.astype(bool) == is_night) & (weekly.period == period), 'daytime_orders'].sum())
        expected = int(frame[f'{period}_day_orders'].sum())
        weekly_ok = weekly_ok and actual == expected
check('Weekly orders reconcile to customer periods', weekly_ok,
      'Pre/post daytime order totals match for both groups')
check('Weekly rates use customer denominators',
      all(close(r.daytime_orders_per_customer, r.daytime_orders / r.customers) for r in weekly.itertuples()),
      'All 32 weekly rates equal daytime orders / eligible customers')

# Customer-level statistical helpers. No simulation or machine learning is used.
def mean_stats(values):
    x = np.asarray(values, dtype=float)
    n = len(x)
    if n == 0:
        return {'value': np.nan, 'ci_low': np.nan, 'ci_high': np.nan, 'se': np.nan, 'n': 0}
    value = float(np.mean(x))
    if n > 1:
        se = float(np.std(x, ddof=1) / math.sqrt(n))
        critical = float(stats.t.ppf(0.975, n - 1))
    else:
        se = 0.0
        critical = 0.0
    return {'value': value, 'ci_low': value - critical * se,
            'ci_high': value + critical * se, 'se': se, 'n': n}


def welch(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    nx, ny = len(x), len(y)
    vx = float(np.var(x, ddof=1)) if nx > 1 else 0.0
    vy = float(np.var(y, ddof=1)) if ny > 1 else 0.0
    se2 = vx / nx + vy / ny
    difference = float(np.mean(x) - np.mean(y))
    if se2 > 0:
        df = se2 ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
        se = math.sqrt(se2)
        critical = float(stats.t.ppf(0.975, df))
        p = float(2 * stats.t.sf(abs(difference / se), df))
    else:
        df = nx + ny - 2
        se = 0.0
        critical = 0.0
        p = 1.0 if difference == 0 else 0.0
    return {'value': difference, 'ci_low': difference - critical * se,
            'ci_high': difference + critical * se, 'p': p, 'se': se, 'df': df}


def paired_change(values):
    result = mean_stats(values)
    x = np.asarray(values, dtype=float)
    if result['se'] > 0:
        result['p'] = float(2 * stats.t.sf(abs(result['value'] / result['se']), len(x) - 1))
    else:
        result['p'] = 1.0 if result['value'] == 0 else 0.0
    return result


def ratio_stats(orders, gmv):
    # AOV is a ratio of customer-aggregated totals. The influence function
    # (gmv - AOV * orders) / mean(orders) supplies a customer-level delta SE.
    orders = np.asarray(orders, dtype=float)
    gmv = np.asarray(gmv, dtype=float)
    n = len(orders)
    total_orders = float(orders.sum())
    aov = float(gmv.sum() / total_orders) if total_orders else np.nan
    mean_orders = float(orders.mean()) if n else np.nan
    if n > 1 and mean_orders > 0 and np.isfinite(aov):
        influence_numerator = gmv - aov * orders
        se = float(np.sqrt(np.var(influence_numerator, ddof=1) / (n * mean_orders ** 2)))
    else:
        se = np.nan
    critical = float(stats.norm.ppf(0.975))
    return {'value': aov, 'ci_low': aov - critical * se,
            'ci_high': aov + critical * se, 'se': se, 'n': n,
            'denominator': total_orders}


def ratio_contrast(night_ratio, non_ratio):
    difference = float(night_ratio['value'] - non_ratio['value'])
    se = float(math.sqrt(night_ratio['se'] ** 2 + non_ratio['se'] ** 2))
    critical = float(stats.norm.ppf(0.975))
    p = float(2 * stats.norm.sf(abs(difference / se))) if se > 0 else (1.0 if difference == 0 else 0.0)
    return {'value': difference, 'ci_low': difference - critical * se,
            'ci_high': difference + critical * se, 'p': p, 'se': se}


def scale_est(est, factor):
    result = dict(est)
    for key in ['value', 'ci_low', 'ci_high', 'se']:
        result[key] = float(result[key]) * factor
    return result


def repeat_stats(frame, prefix):
    active = frame.loc[frame[f'{prefix}_day_orders'] > 0]
    raw = (active[f'{prefix}_day_orders'] >= 2).astype(float).to_numpy()
    est = mean_stats(raw)
    est['denominator'] = len(active)
    return est, raw


metric_rows = []


def emit(section, group, metric, period, est, unit, n=None, denominator=None,
         baseline=None, followup=None):
    metric_rows.append({
        'section': section, 'group': group, 'metric': metric, 'period': period,
        'value': est.get('value'), 'ci_low': est.get('ci_low'),
        'ci_high': est.get('ci_high'), 'p_value': est.get('p'),
        'n': n if n is not None else est.get('n'),
        'denominator': denominator if denominator is not None else est.get('denominator'),
        'baseline_value': baseline, 'followup_value': followup, 'unit': unit,
    })


def emit_comparison(section, period, details, key, unit):
    item = details[key]
    emit(section, 'night_users', key, period, item['night'], unit,
         denominator=item['night'].get('denominator'))
    emit(section, 'non_night_users', key, period, item['non'], unit,
         denominator=item['non'].get('denominator'))
    emit(section, 'night_users_minus_non_night_users', key, period,
         item['contrast'], unit)


def make_comparison(section, period, night_frame, non_frame, prefix):
    details = {}
    for key, column, unit in [
        ('daytime_orders_per_customer', f'{prefix}_day_orders', 'orders/customer'),
        ('daytime_gmv_per_customer', f'{prefix}_day_gmv', 'INR/customer'),
    ]:
        ns = mean_stats(night_frame[column])
        ms = mean_stats(non_frame[column])
        contrast = welch(night_frame[column], non_frame[column])
        details[key] = {'night': ns, 'non': ms, 'contrast': contrast,
                        'night_n': len(night_frame), 'non_n': len(non_frame)}
        emit_comparison(section, period, details, key, unit)

    ns = ratio_stats(night_frame[f'{prefix}_day_orders'], night_frame[f'{prefix}_day_gmv'])
    ms = ratio_stats(non_frame[f'{prefix}_day_orders'], non_frame[f'{prefix}_day_gmv'])
    contrast = ratio_contrast(ns, ms)
    details['daytime_aov_gmv'] = {'night': ns, 'non': ms, 'contrast': contrast,
                                  'night_n': len(night_frame), 'non_n': len(non_frame)}
    emit_comparison(section, period, details, 'daytime_aov_gmv', 'INR/order')

    ns_raw, night_raw = repeat_stats(night_frame, prefix)
    ms_raw, non_raw = repeat_stats(non_frame, prefix)
    ns = scale_est(ns_raw, 100)
    ms = scale_est(ms_raw, 100)
    contrast = welch(night_raw * 100, non_raw * 100)
    details['daytime_repeat_rate_pct'] = {
        'night': ns, 'non': ms, 'contrast': contrast,
        'night_n': len(night_raw), 'non_n': len(non_raw),
    }
    emit_comparison(section, period, details, 'daytime_repeat_rate_pct', 'percent')
    return details


# Full-population counts, including customers with no post-launch orders.
for label, frame in [('night_users', night), ('non_night_users', non_night), ('all_eligible', customer)]:
    emit('population', label, 'eligible_customers', 'since_launch', {'value': len(frame)}, 'customers', n=len(frame))
    emit('population', label, 'zero_post_launch_customers', 'post_8_weeks',
         {'value': int((frame.post_all_orders == 0).sum())}, 'customers', n=len(frame))

post = make_comparison('post_launch', 'post_8_weeks', night, non_night, 'post')
pre = make_comparison('pre_launch', 'pre_8_weeks', night, non_night, 'pre')

# Paired customer-level changes in weekly daytime frequency.
change = {}
for label, frame in [('night_users', night), ('non_night_users', non_night)]:
    pre_week = frame.pre_day_orders.to_numpy(dtype=float) / 8
    post_week = frame.post_day_orders.to_numpy(dtype=float) / 8
    delta = post_week - pre_week
    pre_est = mean_stats(pre_week)
    post_est = mean_stats(post_week)
    delta_est = paired_change(delta)
    change[label] = {'pre': pre_est, 'post': post_est, 'change': delta_est,
                     'delta': delta, 'n': len(frame)}
    emit('frequency_change', label, 'daytime_orders_per_customer_week',
         'post_8_weeks_minus_pre_8_weeks', delta_est, 'orders/customer/week',
         n=len(frame), baseline=pre_est['value'], followup=post_est['value'])

night_delta = change['night_users']['delta']
non_delta = change['non_night_users']['delta']
delta_contrast = welch(night_delta, non_delta)
change['night_users_minus_non_night_users'] = {
    'pre': {'value': change['night_users']['pre']['value'] - change['non_night_users']['pre']['value']},
    'post': {'value': change['night_users']['post']['value'] - change['non_night_users']['post']['value']},
    'change': delta_contrast,
}
emit('frequency_change', 'night_users_minus_non_night_users',
     'daytime_orders_per_customer_week', 'post_8_weeks_minus_pre_8_weeks',
     delta_contrast, 'orders/customer/week',
     baseline=change['night_users_minus_non_night_users']['pre']['value'],
     followup=change['night_users_minus_non_night_users']['post']['value'])

# Weekly descriptive rates; these rows are also the source of the report table.
for row in weekly.itertuples():
    label = 'night_users' if bool(row.is_night_user) else 'non_night_users'
    emit('weekly_frequency', label, 'daytime_orders_per_customer_week', row.week_key,
         {'value': float(row.daytime_orders_per_customer)}, 'orders/customer/week',
         n=int(row.customers), denominator=int(row.customers))

# Simple OLS robustness check: baseline daytime frequency and city fixed effects.
# HC3 robust standard errors are calculated directly with numpy; no ML package.
y = customer.post_day_orders.to_numpy(dtype=float) / 8
baseline = customer.pre_day_orders.to_numpy(dtype=float) / 8
city_levels = sorted(customer.city.unique().tolist())
X_columns = [np.ones(len(customer)), night_mask.astype(float), baseline]
X_names = ['intercept', 'night_user', 'baseline_daytime_orders_per_week']
for city in city_levels[1:]:
    X_columns.append((customer.city == city).to_numpy(dtype=float))
    X_names.append('city_' + city)
X = np.column_stack(X_columns)
rank = int(np.linalg.matrix_rank(X))
check('Robustness design matrix', rank == X.shape[1] and len(customer) == 42000,
      f'{X.shape[0]:,} rows; full rank {rank}/{X.shape[1]}; baseline frequency + city fixed effects')


def hc3_ols(X, y):
    n, k = X.shape
    xtx_inv = np.linalg.pinv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    residual = y - X @ beta
    leverage = np.einsum('ij,jk,ik->i', X, xtx_inv, X)
    leverage = np.clip(leverage, 0, 0.999999)
    adjusted = residual / (1 - leverage)
    weighted_x = X * adjusted[:, None]
    covariance = xtx_inv @ (weighted_x.T @ weighted_x) @ xtx_inv
    se = np.sqrt(np.maximum(np.diag(covariance), 0))
    return beta, se, n - k


beta, robust_se, residual_df = hc3_ols(X, y)
night_index = X_names.index('night_user')
coef = float(beta[night_index])
se = float(robust_se[night_index])
critical = float(stats.t.ppf(0.975, residual_df))
adjusted = {'value': coef, 'ci_low': coef - critical * se,
            'ci_high': coef + critical * se,
            'p': float(2 * stats.t.sf(abs(coef / se), residual_df)) if se > 0 else 0.0}
emit('robustness', 'night_users_adjusted', 'daytime_orders_per_customer_week',
     'post_8_weeks', adjusted, 'orders/customer/week', n=len(customer), denominator=len(customer))
check('Robustness estimate finite', np.isfinite([coef, se, adjusted['ci_low'], adjusted['ci_high'], adjusted['p']]).all(),
      f'Adjusted night-user coefficient={coef:.6f}; HC3 SE={se:.6f}')

# Write the tidy metrics CSV.
def csv_value(value):
    if value is None:
        return ''
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            return ''
        return format(float(value), '.12g')
    return str(value)


fields = ['section', 'group', 'metric', 'period', 'value', 'ci_low', 'ci_high',
          'p_value', 'n', 'denominator', 'baseline_value', 'followup_value', 'unit']
with (ROOT / 'bonus_daytime_metrics.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    for row in metric_rows:
        writer.writerow({key: csv_value(row.get(key)) for key in fields})

# Formatting helpers for the concise Markdown report.
def fnum(value, places=4):
    if value is None or not np.isfinite(float(value)):
        return 'NA'
    return f'{float(value):,.{places}f}'


def fsigned(value, places=4):
    if value is None or not np.isfinite(float(value)):
        return 'NA'
    return f'{float(value):+,.{places}f}'


def fp(value):
    if value is None or not np.isfinite(float(value)):
        return 'NA'
    value = float(value)
    return f'{value:.3e}' if value < 0.001 else f'{value:.6f}'


def estimate_text(est, places=4):
    return f"{fnum(est['value'], places)} [{fnum(est['ci_low'], places)}, {fnum(est['ci_high'], places)}]"


def contrast_text(est, places=4):
    return f"{fsigned(est['value'], places)} [{fsigned(est['ci_low'], places)}, {fsigned(est['ci_high'], places)}]"


def comparison_table(details, include_customers=False):
    lines = ['| Measure | Night users | Non-night users | Night − non-night [95% CI] | p |',
             '|---|---:|---:|---:|---:|']
    if include_customers:
        lines.append(f'| Eligible customers | {night_count:,} | {non_night_count:,} | — | — |')
    specs = [
        ('daytime_orders_per_customer', 'Daytime orders/customer', 4),
        ('daytime_gmv_per_customer', 'Daytime GMV/customer (INR)', 2),
        ('daytime_aov_gmv', 'Daytime AOV (INR/order)', 2),
        ('daytime_repeat_rate_pct', 'Daytime repeat rate (%)', 4),
    ]
    for key, label, places in specs:
        item = details[key]
        lines.append(f"| {label} | {estimate_text(item['night'], places)} | {estimate_text(item['non'], places)} | {contrast_text(item['contrast'], places)} | {fp(item['contrast']['p'])} |")
    return '\n'.join(lines)


# Weekly pivot: eight pre weeks and eight post weeks, with full denominators.
weekly_lookup = {}
for row in weekly.itertuples():
    weekly_lookup[(row.week_key, bool(row.is_night_user))] = row
weekly_lines = [
    '| Week in period | Pre-launch dates [start, end) | Pre: night | Pre: non-night | Post-launch dates [start, end) | Post: night | Post: non-night |',
    '|---|---|---:|---:|---|---:|---:|',
]
for week in range(1, 9):
    pre_row = weekly_lookup[(f'pre_{week}', True)]
    pre_non = weekly_lookup[(f'pre_{week}', False)]
    post_row = weekly_lookup[(f'post_{week}', True)]
    post_non = weekly_lookup[(f'post_{week}', False)]
    pre_dates = f'{pre_row.week_start} to {pre_row.week_end}'
    post_dates = f'{post_row.week_start} to {post_row.week_end}'
    weekly_lines.append(
        f'| {week} | {pre_dates} | {fnum(pre_row.daytime_orders_per_customer)} | {fnum(pre_non.daytime_orders_per_customer)} | '
        f'{post_dates} | {fnum(post_row.daytime_orders_per_customer)} | {fnum(post_non.daytime_orders_per_customer)} |'
    )

# Change table values are orders/customer/week; the contrast row is a difference
# in changes (DiD), not an experimental treatment effect.
change_lines = [
    '| Population / contrast | Pre mean | Post mean | Change [95% CI] | p |',
    '|---|---:|---:|---:|---:|',
]
for label, display in [('night_users', 'Night users'), ('non_night_users', 'Non-night users')]:
    item = change[label]
    change_lines.append(f"| {display} | {fnum(item['pre']['value'])} | {fnum(item['post']['value'])} | {contrast_text(item['change'])} | {fp(item['change']['p'])} |")
change_contrast = change['night_users_minus_non_night_users']
change_lines.append(f"| Night − non-night (difference in changes) | {fsigned(change_contrast['pre']['value'])} | {fsigned(change_contrast['post']['value'])} | {contrast_text(change_contrast['change'])} | {fp(change_contrast['change']['p'])} |")

unadjusted_weekly = post['daytime_orders_per_customer']['contrast']
unadjusted_weekly = {key: (value / 8 if key in ['value', 'ci_low', 'ci_high', 'se'] else value)
                     for key, value in unadjusted_weekly.items()}
robust_lines = [
    '| Specification | Night-user association (orders/customer/week) | 95% CI | p |',
    '|---|---:|---:|---:|',
    f"| Unadjusted post-launch difference | {fsigned(unadjusted_weekly['value'])} | [{fsigned(unadjusted_weekly['ci_low'])}, {fsigned(unadjusted_weekly['ci_high'])}] | {fp(unadjusted_weekly['p'])} |",
    f"| Adjusted for baseline daytime frequency and city | {fsigned(adjusted['value'])} | [{fsigned(adjusted['ci_low'])}, {fsigned(adjusted['ci_high'])}] | {fp(adjusted['p'])} |",
]

post_orders = post['daytime_orders_per_customer']
post_gmv = post['daytime_gmv_per_customer']
post_repeat = post['daytime_repeat_rate_pct']
pre_orders = pre['daytime_orders_per_customer']
report = f"""# Stage 6A — Bonus Analysis 1: Do night users order more during the day too?

## Scope and definitions

- Reused `cleaned_orders.parquet`, `dataset/customers.csv`, and `dataset/experiment_assignment.csv`; no Stage 1–4 pipeline was rerun.
- The eligible population is all **{len(customer):,} customers** in `customers.csv`. The assignment file is a one-to-one eligibility check, not a treatment variable.
- **Night users** have at least one cleaned delivered night order since launch (00:00–04:00 IST): **{night_count:,}**. **Non-night users** are the remaining **{non_night_count:,}**, including **{len(zero_post):,} customers with zero post-launch orders**.
- Daytime means **04:00–24:00 IST** (everything outside night). GMV is gross GMV before refund adjustments. Pre and post windows are eight weeks each: **[2026-08-03, 2026-09-28)** and **[2026-09-28, 2026-11-23)**.
- AOV is total daytime GMV / total daytime orders. Repeat rate is the percentage of customers with at least one daytime order who placed at least two. Orders and GMV per customer include zero-order customers.

## Post-launch comparison

{comparison_table(post, include_customers=True)}

Group cells show mean [95% CI]. For orders/GMV, the customer denominators are {night_count:,} and {non_night_count:,}. AOV uses customer-level delta-method intervals. Repeat-rate denominators are {post['daytime_repeat_rate_pct']['night_n']:,} and {post['daytime_repeat_rate_pct']['non_n']:,} active daytime customers. Tests are two-sided and unadjusted for multiplicity.

**Observed association:** night users averaged {fnum(post_orders['night']['value'])} daytime orders/customer versus {fnum(post_orders['non']['value'])} for non-night users; the difference was {contrast_text(post_orders['contrast'])} orders/customer (p={fp(post_orders['contrast']['p'])}). Daytime GMV/customer and AOV are shown above rather than interpreted as causal effects.

## Pre-launch comparison

{comparison_table(pre)}

These are pre-existing differences between future night users and other eligible customers. They help describe selection; they do not show that night delivery caused daytime habits.

## Eight-week frequency change and weekly profile

{chr(10).join(change_lines)}

Change is post minus pre, measured in daytime orders/customer/week. Group intervals use paired customer-level changes; the final row is the night-group change minus the non-night-group change (Welch interval). Weekly rates below include zero-order customers in every denominator.

{chr(10).join(weekly_lines)}

## Robustness check

{chr(10).join(robust_lines)}

The adjusted specification is OLS of post-launch daytime orders/customer/week on night-user status, pre-launch daytime orders/customer/week, and city fixed effects, with HC3 robust standard errors. This checks sensitivity to observed baseline frequency and city only.

## Interpretation and business recommendation

- **Association, not causation.** Night-user status is observed after launch and is self-selected. Customers with stronger daytime habits may be more likely to order at night (reverse causality), and unobserved preferences or availability can confound both.
- Baseline and city adjustment do not remove residual confounding. The experiment assignment file was not used to claim a night-delivery treatment effect.
- **Recommendation:** do not use this analysis alone to justify night delivery as a daytime-growth lever. If daytime frequency is a strategic goal, evaluate a day-focused retention or offer intervention with randomization; assess night delivery separately on its own economics.

## Files

`bonus_daytime.sql`, `bonus_daytime.py`, `bonus_daytime.md`, `bonus_daytime_metrics.csv`, and `bonus_daytime_validation.md` are the Stage 6A outputs. `STATE.md` is updated separately. Full numeric estimates and weekly rows are in the CSV; detailed checks are in the validation file.
"""
(ROOT / 'bonus_daytime.md').write_text(report, encoding='utf-8')

# Check that all emitted interval estimates are finite and contain their point estimate.
interval_ok = True
for row in metric_rows:
    if row['ci_low'] is not None and not np.isnan(row['ci_low']):
        interval_ok = interval_ok and row['ci_low'] <= row['value'] + 1e-8 and row['value'] <= row['ci_high'] + 1e-8
check('Confidence intervals contain point estimates', interval_ok,
      f'{len(metric_rows)} metric rows; customer-level intervals/tests emitted')

# Confirm that every pre-existing workspace file except the intentionally updated
# STATE.md is byte-for-byte unchanged. Allowed Stage 6A outputs are excluded.
hashes_after = workspace_hashes()
preservation_ok = hashes_before == hashes_after
check('Previous outputs and source files preserved', preservation_ok,
      f'{len(hashes_before)} pre-existing files compared; no content changes')

validation = f"""# Stage 6A daytime validation

Scope: Stage 6A bonus analysis only. The validated cleaned parquet and customer/assignment CSVs were read; no Stage 1–4 analytics or pipelines were rerun, and no dashboard or prior report was modified.

## Validation summary

**{len(validation_checks)}/{len(validation_checks)} checks passed.**

| Check | Status | Evidence |
|---|---|---|
"""
for name, status, detail in validation_checks:
    validation += f'| {name} | {status} | {detail.replace("|", "\\|")} |\n'
validation += f"""
## Definitions and denominators

- Eligible population: {len(customer):,} customers; night users: {night_count:,}; non-night users: {non_night_count:,}.
- Zero post-launch orders retained: {len(zero_post):,}, all in the non-night group.
- Post-launch daytime orders/GMV: {post_day_orders_direct:,} / INR {post_day_gmv_direct:,.2f}; pre-launch: {pre_day_orders_direct:,} / INR {pre_day_gmv_direct:,.2f}.
- AOV uses total daytime GMV divided by total daytime orders. Repeat rate uses customers with at least one daytime order; zero-order customers remain in population and per-customer frequency denominators.
- Inference is customer-level: Welch intervals/tests for mean differences, paired intervals for within-group change, delta-method intervals for AOV, and HC3 robust OLS for the robustness check. P-values are two-sided and unadjusted for multiplicity.

## Remaining limitations

- Night-user status is observational and self-selected; reverse causality and unobserved confounding remain possible.
- Baseline-frequency and city adjustment is only a robustness check, not causal identification.
- AOV and repeat rate have active-customer/order denominators and should not be interpreted as effects on all eligible customers.
- No forecasting or chatbot work was started.

## Output files

`bonus_daytime.sql`, `bonus_daytime.py`, `bonus_daytime.md`, `bonus_daytime_metrics.csv`, `bonus_daytime_validation.md`; `STATE.md` is intentionally updated separately.
"""
(ROOT / 'bonus_daytime_validation.md').write_text(validation, encoding='utf-8')

print(f'Stage 6A complete: {len(validation_checks)}/{len(validation_checks)} checks passed')
print(f'Population: night={night_count:,}, non-night={non_night_count:,}, zero-post={len(zero_post):,}')
print(f'Post daytime orders/customer: night={post_orders["night"]["value"]:.6f}, non-night={post_orders["non"]["value"]:.6f}, difference={post_orders["contrast"]["value"]:.6f}, p={post_orders["contrast"]["p"]:.6g}')
print(f'Adjusted robustness coefficient: {coef:.6f} [{adjusted["ci_low"]:.6f}, {adjusted["ci_high"]:.6f}], p={adjusted["p"]:.6g}')
print(f'Metrics rows: {len(metric_rows)}; preserved files: {len(hashes_before)}')
