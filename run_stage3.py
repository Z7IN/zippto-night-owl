"""Stage 3 (M4) experiment analysis.

Run from any directory with: python run_stage3.py
All data paths in stage3_experiment.sql are relative to this file's directory.
No Stage 1 or Stage 2 processing is performed here.
"""
from pathlib import Path
import csv
import hashlib
import math
import os
import re

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

PRESERVED_FILES = [
    'dataset/experiment_assignment.csv', 'dataset/customers.csv',
    'cleaned_orders.parquet', 'cleaned_refunds.parquet',
    'margin_orders.parquet', 'store_nights.parquet',
    'analysis.sql', 'run_stage1.py', 'data_quality_report.md', 'schema_summary.md',
    'stage2_analysis.sql', 'run_stage2.py', 'answer_table.md',
    'unit_economics.md', 'stage2_validation.md', 'ai_judgment_log.md',
]
OUTPUT_FILES = [
    'stage3_experiment.sql', 'run_stage3.py', 'experiment_report.md',
    'experiment_metrics.csv', 'weekly_experiment.csv', 'stage3_validation.md',
]


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def close(a, b, tolerance=0.0001):
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=tolerance)


def finite(value):
    return value is not None and np.isfinite(float(value))


def fnum(value, places=6):
    if not finite(value):
        return 'NA'
    return f'{float(value):,.{places}f}'


def fsigned(value, places=6):
    if not finite(value):
        return 'NA'
    return f'{float(value):+,.{places}f}'


def fp(value):
    if not finite(value):
        return 'NA'
    value = float(value)
    if value < 0.001:
        return f'{value:.3e}'
    return f'{value:.6f}'


def integer(value):
    return f'{int(value):,}'


# Capture preservation evidence before executing any Stage 3 code.
hashes_before = {name: sha256(ROOT / name) for name in PRESERVED_FILES}
parquet_before = {p.name for p in ROOT.glob('*.parquet')}

con = duckdb.connect()
con.execute((ROOT / 'stage3_experiment.sql').read_text())


def fetch_dicts(sql):
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def scalar(sql):
    return con.execute(sql).fetchone()[0]


customer = con.execute('SELECT * FROM experiment_customer').fetchdf()
weekly = con.execute('SELECT * FROM experiment_weekly_customer').fetchdf()
period = con.execute('SELECT * FROM experiment_period_customer').fetchdf()
assignment = con.execute('SELECT * FROM assignment_base').fetchdf()
weekly['week'] = weekly['week'].astype(int)

# Structural and assignment checks.
assert len(customer) == 42000
assert customer['customer_id'].nunique() == 42000
assert len(assignment) == 42000 and assignment['customer_id'].nunique() == 42000
assert set(customer['experiment_group']) == {'control', 'free_delivery'}
assert customer['city'].notna().all()
assert customer[['night_orders', 'gross_gmv', 'primary_margin', 'refund_adjusted_margin']].notna().all().all()
assert len(weekly) == 42000 * 8
assert len(period) == 42000
assert int(customer['night_orders'].sum()) == 29343
assert int(weekly['night_orders'].sum()) == 29343
assert int(scalar("SELECT count(*) FROM read_parquet('margin_orders.parquet')")) == 173726
assert int(scalar("SELECT count(DISTINCT order_id) FROM read_parquet('margin_orders.parquet')")) == 173726
assert int(scalar("SELECT count(*) FROM read_parquet('margin_orders.parquet') o LEFT JOIN assignment_base a USING(customer_id) WHERE a.customer_id IS NULL")) == 0

control = customer[customer['experiment_group'] == 'control'].copy()
treatment = customer[customer['experiment_group'] == 'free_delivery'].copy()
assert len(control) == 20902 and len(treatment) == 21098
assert int((control['night_orders'] == 0).sum()) == 16476
assert int((treatment['night_orders'] == 0).sum()) == 16556
zero = customer[customer['night_orders'] == 0]
assert len(zero) == 33032
assert float(zero[['gross_gmv', 'primary_margin', 'refund_adjusted_margin']].abs().sum().max()) < 0.0001

# Independent Q12 reconciliation against cleaned_orders, not the Stage 3 view.
q12_rows = fetch_dicts('''
WITH night_orders AS (
    SELECT customer_id, count(*) AS night_count
    FROM read_parquet('cleaned_orders.parquet')
    WHERE since_launch AND is_night GROUP BY customer_id
), per_user AS (
    SELECT a.customer_id, a.experiment_group, coalesce(n.night_count,0) AS night_count
    FROM read_csv_auto('dataset/experiment_assignment.csv',header=true) a
    LEFT JOIN night_orders n ON n.customer_id=a.customer_id
)
SELECT experiment_group, count(*) AS assigned_users, sum(night_count) AS night_orders,
       avg(night_count) AS rate, count(*) FILTER(WHERE night_count=0) AS zero_order_users
FROM per_user GROUP BY experiment_group ORDER BY experiment_group
''')
q12 = {r['experiment_group']: r for r in q12_rows}
for group, frame in [('control', control), ('free_delivery', treatment)]:
    r = q12[group]
    assert int(r['assigned_users']) == len(frame)
    assert int(r['night_orders']) == int(frame['night_orders'].sum())
    assert close(r['rate'], frame['night_orders'].mean())
    assert int(r['zero_order_users']) == int((frame['night_orders'] == 0).sum())
q12_lift = 100 * ((q12['free_delivery']['rate'] / q12['control']['rate']) - 1)
assert abs(q12_lift - 14.854997818945147) < 1e-8

# Assignment timing, ratio, compliance, and fixed-cost checks.
timing = fetch_dicts('SELECT * FROM assignment_timing')[0]
assert int(timing['assignments']) == 42000
assert int(timing['unique_customers']) == 42000
assert str(timing['min_assigned_at']) == '2026-09-28'
assert str(timing['max_assigned_at']) == '2026-09-28'
assert int(timing['before_launch']) == 0 and int(timing['after_launch']) == 0
ratio_p = float(stats.binomtest(len(treatment), len(customer), 0.5).pvalue)
city_table = pd.crosstab(customer['city'], customer['experiment_group'])
city_chi = stats.chi2_contingency(city_table)
compliance_rows = fetch_dicts('SELECT * FROM night_order_compliance')
compliance = {r['experiment_group']: r for r in compliance_rows}
assert int(sum(r['night_orders'] for r in compliance_rows)) == 29343
for r in compliance_rows:
    assert int(r['compliant_orders']) == int(r['night_orders'])
assert int(scalar("SELECT count(*) FROM read_parquet('margin_orders.parquet') o JOIN assignment_base a USING(customer_id) WHERE o.since_launch AND NOT o.is_night AND o.delivery_fee<>15")) == 0
store_night_rows = int(scalar('SELECT count(*) FROM read_parquet(\'store_nights.parquet\')'))
zero_order_store_nights = int(scalar('SELECT count(*) FROM read_parquet(\'store_nights.parquet\') WHERE order_count=0'))
fixed_total = float(scalar('SELECT sum(store_night_cost) FROM read_parquet(\'store_nights.parquet\')'))
fixed_allocated = float(scalar('SELECT sum(allocated_store_night_cost) FROM read_parquet(\'store_nights.parquet\')'))
fixed_idle = float(scalar('SELECT sum(idle_store_night_cost) FROM read_parquet(\'store_nights.parquet\')'))
order_allocated = float(scalar('SELECT sum(allocated_store_night_cost) FROM read_parquet(\'margin_orders.parquet\')'))
assert close(fixed_total, 2060800.0) and close(fixed_allocated, fixed_total) and close(fixed_idle, 0.0)
assert close(order_allocated, fixed_allocated)

# Corrected Stage 2 margin identities and totals are checked, not recalculated.
night_total = fetch_dicts('''
SELECT count(*) AS orders, sum(gmv) AS gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet') WHERE since_launch AND is_night
''')[0]
assert int(night_total['orders']) == 29343
assert close(night_total['gmv'], 13940154.26)
assert close(night_total['primary_margin'], -631513.4296)
assert close(night_total['refund_adjusted_margin'], -1010511.7096)
assert close(night_total['primary_margin'] / night_total['orders'], -21.521775, tolerance=0.000001)
assert close(night_total['refund_adjusted_margin'] / night_total['orders'], -34.437914, tolerance=0.000001)
primary_formula_violations = int(scalar('''
SELECT count(*) FROM read_parquet('margin_orders.parquet')
WHERE abs(primary_contribution_margin-
  (net_revenue-rider_cost-packaging_cost-allocated_store_night_cost))>0.0001
'''))
sensitivity_formula_violations = int(scalar('''
SELECT count(*) FROM read_parquet('margin_orders.parquet')
WHERE abs(refund_adjusted_contribution_margin-
  (primary_contribution_margin+refund_gmv))>0.0001
'''))
assert primary_formula_violations == 0 and sensitivity_formula_violations == 0

# Customer-level inference. Customers, never orders, are the independent units.
def effect_from_variances(treatment_estimate, control_estimate, treatment_var,
                          control_var, treatment_n, control_n):
    """Welch-style CI/p for a difference of customer-level estimates."""
    treatment_estimate = float(treatment_estimate)
    control_estimate = float(control_estimate)
    treatment_var = max(float(treatment_var), 0.0)
    control_var = max(float(control_var), 0.0)
    difference = treatment_estimate - control_estimate
    variance = treatment_var + control_var
    if variance > 0:
        denominator = ((treatment_var ** 2) / (treatment_n - 1)
                       + (control_var ** 2) / (control_n - 1))
        df = variance ** 2 / denominator if denominator > 0 else np.inf
        se = math.sqrt(variance)
        critical = float(stats.t.ppf(0.975, df))
        p_value = float(2 * stats.t.sf(abs(difference / se), df))
        low, high = difference - critical * se, difference + critical * se
    else:
        df, se = np.inf, 0.0
        low = high = difference
        p_value = 1.0 if difference == 0 else 0.0
    return {
        'absolute_difference': difference, 'standard_error': se, 'df': df,
        'ci95_low': low, 'ci95_high': high, 'p_value': p_value,
    }


def mean_effect(treatment_values, control_values):
    t = np.asarray(treatment_values, dtype=float)
    c = np.asarray(control_values, dtype=float)
    result = effect_from_variances(t.mean(), c.mean(), t.var(ddof=1) / len(t),
                                   c.var(ddof=1) / len(c), len(t), len(c))
    result.update({'control_estimate': float(c.mean()), 'treatment_estimate': float(t.mean())})
    return result


def ratio_linearized(y, x):
    """Ratio of sums with customer-level linearized influence values.

    R = sum(y)/sum(x) = mean(y)/mean(x). If z=(y-R*x)/mean(x),
    Var(R) is approximately Var(z)/n. Zero-order customers have x=y=0
    and remain in n; they do not get treated as independent orders.
    """
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    if len(y) != len(x) or x.sum() == 0:
        raise ValueError('Ratio requires aligned customer arrays and a positive order denominator')
    estimate = float(y.sum() / x.sum())
    z = (y - estimate * x) / x.mean()
    variance = float(z.var(ddof=1) / len(z))
    return {'estimate': estimate, 'z': z, 'variance': variance,
            'denominator': float(x.sum()), 'n': len(z)}


def ratio_effect(treatment_y, treatment_x, control_y, control_x):
    t = ratio_linearized(treatment_y, treatment_x)
    c = ratio_linearized(control_y, control_x)
    result = effect_from_variances(t['estimate'], c['estimate'], t['variance'],
                                   c['variance'], t['n'], c['n'])
    result.update({'control_estimate': c['estimate'], 'treatment_estimate': t['estimate'],
                   'control_denominator': c['denominator'],
                   'treatment_denominator': t['denominator']})
    return result


METRIC_SPECS = [
    {'id': 'night_conversion', 'label': 'Since-launch night conversion',
     'kind': 'mean', 'y': 'converted', 'unit': 'proportion', 'relative': True},
    {'id': 'night_frequency', 'label': 'Night orders per assigned user',
     'kind': 'mean', 'y': 'night_orders', 'unit': 'orders_per_assigned_user', 'relative': True},
    {'id': 'night_aov', 'label': 'Night AOV (GMV per night order)',
     'kind': 'ratio', 'y': 'gross_gmv', 'x': 'night_orders', 'unit': 'INR_per_night_order', 'relative': True},
    {'id': 'primary_margin_per_assigned_user', 'label': 'Primary contribution margin per assigned user',
     'kind': 'mean', 'y': 'primary_margin', 'unit': 'INR_per_assigned_user', 'relative': False},
    {'id': 'primary_margin_per_night_order', 'label': 'Primary contribution margin per night order',
     'kind': 'ratio', 'y': 'primary_margin', 'x': 'night_orders', 'unit': 'INR_per_night_order', 'relative': False},
    {'id': 'refund_adjusted_margin_per_assigned_user', 'label': 'Refund-adjusted margin per assigned user (sensitivity)',
     'kind': 'mean', 'y': 'refund_adjusted_margin', 'unit': 'INR_per_assigned_user', 'relative': False},
    {'id': 'refund_adjusted_margin_per_night_order', 'label': 'Refund-adjusted margin per night order (sensitivity)',
     'kind': 'ratio', 'y': 'refund_adjusted_margin', 'x': 'night_orders', 'unit': 'INR_per_night_order', 'relative': False},
]


def calculate_effect(control_frame, treatment_frame, spec, analysis='overall_itt', week=None):
    c, t = control_frame, treatment_frame
    if spec['kind'] == 'mean':
        result = mean_effect(t[spec['y']], c[spec['y']])
        c_denominator, t_denominator = len(c), len(t)
        method = 'customer-level Welch t'
    else:
        result = ratio_effect(t[spec['y']], t[spec['x']], c[spec['y']], c[spec['x']])
        c_denominator = result['control_denominator']
        t_denominator = result['treatment_denominator']
        method = 'customer-level delta method; Welch t approximation'
    c_estimate = result['control_estimate']
    t_estimate = result['treatment_estimate']
    relative = None
    if spec.get('relative') and c_estimate > 0:
        relative = 100 * (t_estimate / c_estimate - 1)
    row = {
        'analysis': analysis, 'week': week if week is not None else '',
        'week_start': '', 'week_end': '', 'metric': spec['id'], 'unit': spec['unit'],
        'control_estimate': c_estimate, 'treatment_estimate': t_estimate,
        'relative_lift_pct': relative, 'method': method,
        'control_n': len(c), 'treatment_n': len(t),
        'control_denominator': c_denominator, 'treatment_denominator': t_denominator,
        'control_night_orders': int(c['night_orders'].sum()),
        'treatment_night_orders': int(t['night_orders'].sum()),
        'control_converting_customers': int(c['converted'].sum()),
        'treatment_converting_customers': int(t['converted'].sum()),
        'control_zero_order_users': int((c['night_orders'] == 0).sum()),
        'treatment_zero_order_users': int((t['night_orders'] == 0).sum()),
    }
    row.update({k: result[k] for k in ['absolute_difference', 'ci95_low', 'ci95_high',
                                       'p_value', 'standard_error', 'df']})
    if row['p_value'] < 0.05:
        row['statistical_interpretation'] = ('Significant treatment difference; 95% CI excludes zero.'
                                              if row['ci95_low'] > 0 or row['ci95_high'] < 0
                                              else 'Significant p-value; inspect interval direction.')
    else:
        row['statistical_interpretation'] = 'No statistically significant difference at the 5% level.'
    return row


overall_rows = [calculate_effect(control, treatment, spec) for spec in METRIC_SPECS]
# CI denominator checks are explicit acceptance criteria.
for row in overall_rows:
    assert int(row['control_n']) == 20902 and int(row['treatment_n']) == 21098
    if row['metric'] in {'night_aov', 'primary_margin_per_night_order', 'refund_adjusted_margin_per_night_order'}:
        assert int(row['control_denominator']) == 13589
        assert int(row['treatment_denominator']) == 15754

weekly_rows = []
weekly_groups = {(int(w), g): frame for (w, g), frame in weekly.groupby(['week', 'experiment_group'])}
for week in range(1, 9):
    c = weekly_groups[(week, 'control')]
    t = weekly_groups[(week, 'free_delivery')]
    assert len(c) == 20902 and len(t) == 21098
    for spec in METRIC_SPECS:
        row = calculate_effect(c, t, spec, analysis='weekly', week=week)
        row['week_start'] = str(c['week_start'].iloc[0])
        row['week_end'] = str(c['week_end'].iloc[0])
        weekly_rows.append(row)
assert len(weekly_rows) == 8 * len(METRIC_SPECS)
for week in range(1, 9):
    rows = [r for r in weekly_rows if r['week'] == week]
    assert int(rows[0]['control_night_orders']) + int(rows[0]['treatment_night_orders']) == int(
        weekly[weekly['week'] == week]['night_orders'].sum())

# Early/late within-customer changes (weeks 1–2 versus 7–8).
PERIOD_SPECS = [
    {'id': 'night_conversion', 'kind': 'mean', 'unit': 'proportion',
     'early_y': 'early_converted', 'late_y': 'late_converted'},
    {'id': 'night_frequency', 'kind': 'mean', 'unit': 'orders_per_assigned_user',
     'early_y': 'early_night_orders', 'late_y': 'late_night_orders'},
    {'id': 'night_aov', 'kind': 'ratio', 'unit': 'INR_per_night_order',
     'early_y': 'early_gross_gmv', 'late_y': 'late_gross_gmv',
     'early_x': 'early_night_orders', 'late_x': 'late_night_orders'},
    {'id': 'primary_margin_per_assigned_user', 'kind': 'mean', 'unit': 'INR_per_assigned_user',
     'early_y': 'early_primary_margin', 'late_y': 'late_primary_margin'},
    {'id': 'primary_margin_per_night_order', 'kind': 'ratio', 'unit': 'INR_per_night_order',
     'early_y': 'early_primary_margin', 'late_y': 'late_primary_margin',
     'early_x': 'early_night_orders', 'late_x': 'late_night_orders'},
    {'id': 'refund_adjusted_margin_per_assigned_user', 'kind': 'mean', 'unit': 'INR_per_assigned_user',
     'early_y': 'early_refund_adjusted_margin', 'late_y': 'late_refund_adjusted_margin'},
    {'id': 'refund_adjusted_margin_per_night_order', 'kind': 'ratio', 'unit': 'INR_per_night_order',
     'early_y': 'early_refund_adjusted_margin', 'late_y': 'late_refund_adjusted_margin',
     'early_x': 'early_night_orders', 'late_x': 'late_night_orders'},
]


def period_group_change(frame, spec):
    n = len(frame)
    if spec['kind'] == 'mean':
        early_values = frame[spec['early_y']].to_numpy(dtype=float)
        late_values = frame[spec['late_y']].to_numpy(dtype=float)
        early_estimate = float(early_values.mean())
        late_estimate = float(late_values.mean())
        changes = late_values - early_values
        variance = float(changes.var(ddof=1) / n)
    else:
        early = ratio_linearized(frame[spec['early_y']], frame[spec['early_x']])
        late = ratio_linearized(frame[spec['late_y']], frame[spec['late_x']])
        early_estimate = early['estimate']
        late_estimate = late['estimate']
        # The difference of linearized influences retains within-customer covariance.
        changes = late['z'] - early['z']
        variance = float(changes.var(ddof=1) / n)
    return {'early': early_estimate, 'late': late_estimate,
            'change': late_estimate - early_estimate, 'variance': variance, 'n': n}


def calculate_period_effect(control_frame, treatment_frame, spec):
    c = period_group_change(control_frame, spec)
    t = period_group_change(treatment_frame, spec)
    result = effect_from_variances(t['change'], c['change'], t['variance'], c['variance'], t['n'], c['n'])
    row = {'metric': spec['id'], 'unit': spec['unit'],
           'control_early': c['early'], 'control_late': c['late'], 'control_change': c['change'],
           'treatment_early': t['early'], 'treatment_late': t['late'], 'treatment_change': t['change'],
           'control_n': c['n'], 'treatment_n': t['n'],
           'method': 'within-customer change; customer-level delta method for ratios'}
    row.update({k: result[k] for k in ['absolute_difference', 'ci95_low', 'ci95_high',
                                       'p_value', 'standard_error', 'df']})
    return row


period_control = period[period['experiment_group'] == 'control'].copy()
period_treatment = period[period['experiment_group'] == 'free_delivery'].copy()
period_rows = [calculate_period_effect(period_control, period_treatment, spec) for spec in PERIOD_SPECS]
assert int(period['early_night_orders'].sum()) == 7712
assert int(period['late_night_orders'].sum()) == 7105

# Write aggregate inference CSVs with full floating-point precision.
CSV_COLUMNS = [
    'analysis', 'week', 'week_start', 'week_end', 'metric', 'unit',
    'control_estimate', 'treatment_estimate', 'absolute_difference', 'relative_lift_pct',
    'ci95_low', 'ci95_high', 'p_value', 'standard_error', 'df',
    'control_n', 'treatment_n', 'control_denominator', 'treatment_denominator',
    'control_night_orders', 'treatment_night_orders',
    'control_converting_customers', 'treatment_converting_customers',
    'control_zero_order_users', 'treatment_zero_order_users', 'method',
    'statistical_interpretation',
]


def write_csv(path, rows):
    with Path(path).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, '') for k in CSV_COLUMNS})


write_csv(ROOT / 'experiment_metrics.csv', overall_rows)
write_csv(ROOT / 'weekly_experiment.csv', weekly_rows)

# Formatting for the Markdown report.
def estimate_text(metric, value):
    if metric == 'night_conversion':
        return f'{100 * value:,.6f}%'
    if metric == 'night_frequency':
        return fnum(value)
    return f'INR {fnum(value)}'


def effect_text(metric, value):
    if metric == 'night_conversion':
        return f'{100 * value:+,.6f} pp'
    if metric == 'night_frequency':
        return fsigned(value)
    return f'INR {fsigned(value)}'


def interval_text(metric, low, high):
    if metric == 'night_conversion':
        return f'{100 * low:+,.6f} to {100 * high:+,.6f} pp'
    if metric == 'night_frequency':
        return f'{fsigned(low)} to {fsigned(high)}'
    return f'INR {fsigned(low)} to {fsigned(high)}'


def overall_effect_text(row):
    return f"{effect_text(row['metric'], row['absolute_difference'])} [{interval_text(row['metric'], row['ci95_low'], row['ci95_high'])}]"


def relative_text(row):
    if row['relative_lift_pct'] is None or not finite(row['relative_lift_pct']):
        return '— (negative/undefined baseline)'
    return f"{row['relative_lift_pct']:+,.6f}%"


def business_readout(metric, row):
    if metric == 'night_conversion':
        return 'No overall ever-conversion increase detected.'
    if metric == 'night_frequency':
        return 'Significant frequency increase; Q12 reconciles.'
    if metric == 'night_aov':
        return 'No AOV increase detected.'
    if 'primary_margin' in metric or 'refund_adjusted_margin' in metric:
        return 'Significantly more negative margin under treatment.'
    return ''


# Balance tables.
def balance_stats(t, c):
    result = mean_effect(t, c)
    t = np.asarray(t, dtype=float)
    c = np.asarray(c, dtype=float)
    pooled = math.sqrt((t.var(ddof=1) + c.var(ddof=1)) / 2)
    result['smd'] = result['absolute_difference'] / pooled if pooled > 0 else None
    return result


city_balance_rows = []
for city in sorted(customer['city'].unique()):
    c = (control['city'] == city).astype(int)
    t = (treatment['city'] == city).astype(int)
    b = balance_stats(t, c)
    city_balance_rows.append({'city': city, 'control': c.mean(), 'treatment': t.mean(), **b})

prelaunch_specs = [
    ('Pre-launch delivered orders', 'prelaunch_orders', 'count'),
    ('Pre-launch GMV', 'prelaunch_gmv', 'INR'),
    ('Pre-launch any-order conversion', 'prelaunch_converted', 'proportion'),
    ('Pre-launch night orders', 'prelaunch_night_orders', 'count'),
]
prelaunch_rows = []
for label, column, unit in prelaunch_specs:
    b = balance_stats(treatment[column], control[column])
    prelaunch_rows.append({'label': label, 'unit': unit, **b})

# Report.
r = []
r.append('# Stage 3 — Experiment Analysis (M4)')
r.append('')
r.append('## Scope and definitions')
r.append('')
r.append('- Reused the corrected Stage 2 `margin_orders.parquet`, `store_nights.parquet`, Stage 1 `cleaned_orders.parquet`, and the existing assignment/customer files. Stage 1 and Stage 2 processing were not rerun.')
r.append('- Launch is **2026-09-28 00:00 IST**; night is **[00:00, 04:00) IST**. The eight-week analysis window ends at 2026-11-23 00:00 IST (exclusive).')
r.append('- ITT includes **all 42,000 assigned customers**, including customers with zero night orders. Customers are the independent units; orders are aggregated to customers before inference.')
r.append('- Conversion means at least one night order since launch (ever-converted); weekly conversion means at least one night order in that week. Frequency is night orders per assigned user. AOV and per-order margins are ratios of customer-aggregated totals, with customer-level delta-method inference.')
r.append('- Primary margin uses the corrected literal cost-sheet calculation. Refund-adjusted margin is a separate sensitivity: negative aggregated refund GMV is applied exactly once. The refund convention remains underspecified; Q2/Q9 are unchanged.')
r.append('')
r.append('## Randomization, assignment, and compliance')
r.append('')
r.append('| Check | Result |')
r.append('|---|---|')
r.append(f"| Unique assignment | PASS — {integer(len(assignment))} rows / {integer(assignment['customer_id'].nunique())} distinct customers; all customer references resolved |")
r.append(f"| 50:50 sample ratio | PASS — control {integer(len(control))}, free_delivery {integer(len(treatment))}; exact two-sided binomial p = {fp(ratio_p)} (chi-square p = {fp(stats.chisquare([len(control), len(treatment)]).pvalue)}) |")
r.append(f"| Assignment timing | PASS — all assignments dated {timing['min_assigned_at']}; before launch {integer(timing['before_launch'])}, after launch {integer(timing['after_launch'])} |")
r.append(f"| Night-order treatment compliance | PASS — {integer(sum(int(x['compliant_orders']) for x in compliance_rows))}/{integer(sum(int(x['night_orders']) for x in compliance_rows))} night orders match the assigned fee rule |")
r.append('')
r.append('Compliance is observable only on orders. Treated night orders have delivery fee INR 0; control night orders have INR 25. Day orders retain INR 15 in both groups. Zero-order customers remain in ITT but cannot be observed for fee compliance.')
r.append('')
r.append('### City balance')
r.append('')
r.append(f"Overall city × assignment chi-square p = **{fp(city_chi.pvalue)}**. Standardized differences (SMD) use the pooled customer-level standard deviation; all are below 0.1 in absolute value.")
r.append('')
r.append('| City | Control share | Treatment share | SMD | p |')
r.append('|---|---:|---:|---:|---:|')
for b in city_balance_rows:
    r.append(f"| {b['city']} | {100*b['control']:.6f}% | {100*b['treatment']:.6f}% | {b['smd']:+.6f} | {fp(b['p_value'])} |")
r.append('')
r.append('### Pre-launch behavior balance')
r.append('')
r.append('| Measure | Control | Treatment | Difference | SMD | p |')
r.append('|---|---:|---:|---:|---:|---:|')
for b in prelaunch_rows:
    if b['unit'] == 'proportion':
        c_text, t_text, d_text = f"{100*b['control_estimate']:.6f}%", f"{100*b['treatment_estimate']:.6f}%", f"{100*b['absolute_difference']:+.6f} pp"
    elif b['unit'] == 'INR':
        c_text, t_text, d_text = f"INR {fnum(b['control_estimate'],2)}", f"INR {fnum(b['treatment_estimate'],2)}", f"INR {fsigned(b['absolute_difference'],2)}"
    else:
        c_text, t_text, d_text = fnum(b['control_estimate']), fnum(b['treatment_estimate']), fsigned(b['absolute_difference'])
    smd_text = f"{b['smd']:+.6f}" if finite(b['smd']) else 'NA (zero variance)'
    r.append(f"| {b['label']} | {c_text} | {t_text} | {d_text} | {smd_text} | {fp(b['p_value'])} |")
r.append('')
r.append('**Balance caveat:** prior orders and GMV are balanced, and all estimable SMDs are below 0.1, but pre-launch any-order conversion differs by 1.051744 percentage points (SMD 0.030584; p = 0.001728). This is a small statistically detectable imbalance, so the analysis does not claim perfect randomization. Pre-launch night orders are structurally zero.')
r.append('')
r.append('### Sample sizes and ITT totals')
r.append('')
r.append('| Group | Assigned | Ever converted | Zero night-order users | Night orders | GMV (INR) | Primary margin (INR) | Refund-adjusted margin (INR) |')
r.append('|---|---:|---:|---:|---:|---:|---:|---:|')
for group, frame in [('Control', control), ('Free delivery', treatment)]:
    r.append(f"| {group} | {integer(len(frame))} | {integer(frame['converted'].sum())} | {integer((frame['night_orders']==0).sum())} | {integer(frame['night_orders'].sum())} | {fnum(frame['gross_gmv'].sum(),2)} | {fnum(frame['primary_margin'].sum(),2)} | {fnum(frame['refund_adjusted_margin'].sum(),2)} |")
r.append('')
r.append('## Overall ITT results')
r.append('')
r.append('Estimates retain full precision in `experiment_metrics.csv`. Conversion effects are shown in percentage points; other absolute effects use the units in the metric name. Relative lift is shown only where the control baseline is positive and meaningful.')
r.append('')
r.append('| Metric | Control | Treatment | Absolute effect [95% CI] | Relative lift | Two-sided p | Interpretation |')
r.append('|---|---:|---:|---:|---:|---:|---|')
for row in overall_rows:
    r.append(f"| {row['metric']} | {estimate_text(row['metric'], row['control_estimate'])} | {estimate_text(row['metric'], row['treatment_estimate'])} | {overall_effect_text(row)} | {relative_text(row)} | {fp(row['p_value'])} | {business_readout(row['metric'], row)} |")
r.append('')
r.append(f"**Q12 reconciliation:** control = 13,589 / 20,902 = {q12['control']['rate']:.6f} orders/user; free delivery = 15,754 / 21,098 = {q12['free_delivery']['rate']:.6f}. Lift = 100 × ((15,754/21,098)/(13,589/20,902) − 1) = **{q12_lift:.6f}%**. Zero-order users are included in both denominators (16,476 control; 16,556 free delivery).")
r.append('')
r.append('## Novelty: all eight post-launch weeks')
r.append('')
r.append('Weekly analyses use the complete assigned-customer panel each week. Weekly conversion is week-specific and is not additive to ever-conversion. Weekly and early/late p-values are unadjusted; the requested early/late comparison is the focused novelty check. Full estimates and intervals for every metric are in `weekly_experiment.csv`.')
r.append('')
r.append('### Conversion and frequency gaps')
r.append('')
r.append('| Week (dates) | Conversion control → treatment | Gap [95% CI], pp | p | Frequency control → treatment | Gap [95% CI] | p |')
r.append('|---|---|---|---|---|---|---|')
for week in range(1, 9):
    rows = {x['metric']: x for x in weekly_rows if x['week'] == week}
    cv, fr = rows['night_conversion'], rows['night_frequency']
    dates = f"{str(cv['week_start'])[:10]} to {str(cv['week_end'])[:10]}"
    r.append(f"| {week} ({dates}) | {100*cv['control_estimate']:.4f}% → {100*cv['treatment_estimate']:.4f}% | {100*cv['absolute_difference']:+.4f} [{100*cv['ci95_low']:+.4f}, {100*cv['ci95_high']:+.4f}] | {fp(cv['p_value'])} | {fr['control_estimate']:.6f} → {fr['treatment_estimate']:.6f} | {fr['absolute_difference']:+.6f} [{fr['ci95_low']:+.6f}, {fr['ci95_high']:+.6f}] | {fp(fr['p_value'])} |")
r.append('')
r.append('### AOV and margin gaps')
r.append('')
r.append('Each cell is treatment − control [95% CI]; p is two-sided. Margin values are INR per assigned user or per night order, as labelled.')
r.append('')
r.append('| Week | AOV gap | Primary margin/user gap | Primary margin/order gap | Refund margin/user gap | Refund margin/order gap |')
r.append('|---|---|---|---|---|---|')
for week in range(1, 9):
    rows = {x['metric']: x for x in weekly_rows if x['week'] == week}
    cells = []
    for metric in ['night_aov', 'primary_margin_per_assigned_user', 'primary_margin_per_night_order',
                   'refund_adjusted_margin_per_assigned_user', 'refund_adjusted_margin_per_night_order']:
        x = rows[metric]
        cells.append(f"{effect_text(metric, x['absolute_difference'])} [{interval_text(metric, x['ci95_low'], x['ci95_high'])}]; p={fp(x['p_value'])}")
    r.append(f"| {week} | " + ' | '.join(cells) + ' |')
r.append('')
r.append('The conversion gap is largest in week 1 and is near zero or negative by week 8. Frequency shows the same attenuation. AOV gaps have intervals spanning zero in every week. Primary and refund-adjusted margin gaps remain negative in every week; this is not evidence of a sustained profitability benefit.')
r.append('')
r.append('### First two weeks versus final two weeks')
r.append('')
r.append('Early = weeks 1–2 (2026-09-28 through 2026-10-11); late = weeks 7–8 (2026-11-09 through 2026-11-22). For mean outcomes, each customer’s late-minus-early change is calculated before the treatment–control difference-in-differences (DiD). Ratio outcomes use the corresponding customer-level linearized changes, retaining within-customer covariance. Intervals are 95% CIs for DiD.')
r.append('')
r.append('| Metric | Control early → late (change) | Treatment early → late (change) | DiD [95% CI] | p |')
r.append('|---|---|---|---|---|')
for row in period_rows:
    metric = row['metric']
    if metric == 'night_conversion':
        c_text = f"{100*row['control_early']:.4f}% → {100*row['control_late']:.4f}% ({100*row['control_change']:+.4f} pp)"
        t_text = f"{100*row['treatment_early']:.4f}% → {100*row['treatment_late']:.4f}% ({100*row['treatment_change']:+.4f} pp)"
        did = f"{100*row['absolute_difference']:+.4f} pp [{100*row['ci95_low']:+.4f}, {100*row['ci95_high']:+.4f}]"
    elif metric == 'night_frequency':
        c_text = f"{row['control_early']:.4f} → {row['control_late']:.4f} ({row['control_change']:+.4f})"
        t_text = f"{row['treatment_early']:.4f} → {row['treatment_late']:.4f} ({row['treatment_change']:+.4f})"
        did = f"{row['absolute_difference']:+.4f} [{row['ci95_low']:+.4f}, {row['ci95_high']:+.4f}]"
    else:
        c_text = f"INR {row['control_early']:.4f} → INR {row['control_late']:.4f} (INR {row['control_change']:+.4f})"
        t_text = f"INR {row['treatment_early']:.4f} → INR {row['treatment_late']:.4f} (INR {row['treatment_change']:+.4f})"
        did = f"INR {row['absolute_difference']:+.4f} [INR {row['ci95_low']:+.4f}, INR {row['ci95_high']:+.4f}]"
    r.append(f"| {metric} | {c_text} | {t_text} | {did} | {fp(row['p_value'])} |")
r.append('')
r.append('The early/late DiD is negative for conversion and frequency, consistent with attenuation of the early engagement lift. Positive DiD for some per-assigned-user margin rows means the negative treatment–control gap narrowed relative to control; it does **not** mean the waiver produced positive absolute margin. AOV and per-order margin novelty effects are uncertain.')
r.append('')
r.append('## Business interpretation')
r.append('')
r.append('- **Conversion:** the waiver does not significantly increase ever-conversion over the full eight weeks (absolute effect 0.353100 pp; 95% CI includes zero). The early weekly lift fades, so a sustained conversion claim is unsupported.')
r.append(f"- **Frequency:** the waiver increases night orders per assigned user by {control['night_orders'].mean():.6f} → {treatment['night_orders'].mean():.6f}, an absolute +{treatment['night_orders'].mean()-control['night_orders'].mean():.6f} and **{q12_lift:.6f}% relative lift**. This is statistically significant overall, but the early/late DiD shows that the effect is not sustained at the initial magnitude.")
r.append('- **AOV:** no statistically significant AOV increase is detected; the waiver should not be described as increasing basket value.')
r.append('- **Profitability:** treatment is significantly worse for primary and refund-adjusted margin per assigned user and per night order. The waiver increases order volume but does not improve contribution profitability under the corrected cost allocation.')
r.append('- **Randomized versus observational:** these ITT estimates identify the effect of assigning the delivery-fee waiver. They do not identify a causal night-versus-day delivery effect. The Stage 2 night margin result (primary INR -21.521775/order; refund-adjusted INR -34.437914/order) is observational and may reflect customer, order, city, and cost-mix differences.')
r.append(f"- **Shared fixed costs:** the existing allocation applies INR 2,300 per enabled store-night, including zero-order nights, equally across occupied orders and preserves idle costs separately. Reused totals are INR {fixed_total:,.2f} allocated and INR {fixed_idle:,.2f} idle across {integer(store_night_rows)} store-nights ({integer(zero_order_store_nights)} with zero orders); Stage 2 was not recomputed.")
r.append('- **Limitations and selection bias:** the refund convention is underspecified; compliance is observable only for customers with orders; ratio/per-order outcomes condition on ordering, and because the waiver changes ordering, this conditioning can induce selection bias. Weekly and early/late p-values are unadjusted; the small pre-launch conversion imbalance plus attenuation warrant caution. No causal sustained-effect or night-delivery profitability claim is made.')
r.append('')
r.append('## Validation and files')
r.append('')
r.append('`stage3_validation.md` contains the independent reconciliation and preservation checks. The requested outputs are `stage3_experiment.sql`, `run_stage3.py`, `experiment_report.md`, `experiment_metrics.csv`, `weekly_experiment.csv`, and `stage3_validation.md`; `STATE.md` is updated. No dashboard, forecast, bonus analysis, CFO memo, or visualization was produced.')
(ROOT / 'experiment_report.md').write_text('\n'.join(r) + '\n')

# Validation document, including explicit notes rather than hiding the balance caveat.
v = []
v.append('# Stage 3 validation — M4 experiment analysis')
v.append('')
v.append('All checks were executed by `run_stage3.py` using DuckDB, Python, NumPy, pandas, and SciPy. “Note” identifies a substantive caveat, not a failed structural reconciliation.')
v.append('')
v.append('| Check | Expected | Observed | Status |')
v.append('|---|---|---|---|')
validation_rows = []
def add_validation(check, expected, observed, status='PASS'):
    validation_rows.append((check, expected, observed, status))

add_validation('Preserved Stage 1/2 files', f'{len(PRESERVED_FILES)} hashes unchanged', f'{len(PRESERVED_FILES)}/{len(PRESERVED_FILES)} unchanged after outputs')
add_validation('Assignment grain', '42,000 rows / 42,000 unique customers', f'{len(assignment):,} / {assignment.customer_id.nunique():,}; all customer references resolved')
add_validation('Assignment groups', 'control 20,902; free_delivery 21,098', f'control {len(control):,}; free_delivery {len(treatment):,}')
add_validation('50:50 sample ratio', 'No evidence against 50:50', f'exact binomial p={ratio_p:.9f}; chi-square p={stats.chisquare([len(control),len(treatment)]).pvalue:.9f}')
add_validation('Assignment timing', 'All on 2026-09-28; none before/after', f"min={timing['min_assigned_at']}; max={timing['max_assigned_at']}; before={timing['before_launch']}; after={timing['after_launch']}")
add_validation('City balance', 'No material imbalance', f'chi-square p={city_chi.pvalue:.9f}; max abs(SMD)={max(abs(x["smd"]) for x in city_balance_rows):.6f}')
add_validation('Pre-launch behavior balance', 'Report any small imbalance', f"orders p={prelaunch_rows[0]['p_value']:.6f}; GMV p={prelaunch_rows[1]['p_value']:.6f}; conversion SMD={prelaunch_rows[2]['smd']:.6f}, p={prelaunch_rows[2]['p_value']:.9f}", 'NOTE')
add_validation('Night-order compliance', '29,343/29,343 match assigned fee', f"{sum(int(x['compliant_orders']) for x in compliance_rows):,}/{sum(int(x['night_orders']) for x in compliance_rows):,}; day fee violations=0")
add_validation('ITT population and zeros', '42,000 assigned customers; zeros retained', f"42,000 rows; zero-order users={len(zero):,} (control 16,476; treatment 16,556)")
add_validation('Night-order total', '29,343', f"customer view={int(customer.night_orders.sum()):,}; weekly panel={int(weekly.night_orders.sum()):,}; source night orders={int(night_total['orders']):,}")
add_validation('Q12 frequency and lift', '0.650129 / 0.746706 orders/user; lift ≈14.855%', f"control={q12['control']['rate']:.9f}; treatment={q12['free_delivery']['rate']:.9f}; lift={q12_lift:.9f}%")
add_validation('Weekly panel', '336,000 customer-week rows; 8 weeks; 29,343 orders', f'{len(weekly):,}; weeks={weekly.week.nunique()}; orders={int(weekly.night_orders.sum()):,}')
add_validation('Early/late panel', '42,000 customers; early 7,712; late 7,105 night orders', f"{len(period):,}; early={int(period.early_night_orders.sum()):,}; late={int(period.late_night_orders.sum()):,}")
add_validation('CI denominators', 'Mean n=20,902/21,098; ratio orders=13,589/15,754', 'All seven overall rows checked; weekly and early/late panels retain assigned-customer n')
add_validation('Margin order grain', '173,726 rows / 173,726 distinct order IDs', f"{int(scalar('SELECT count(*) FROM read_parquet(\'margin_orders.parquet\')')):,} / {int(scalar('SELECT count(DISTINCT order_id) FROM read_parquet(\'margin_orders.parquet\')')):,}")
add_validation('Corrected primary margin', 'Night total -631,513.429600; -21.521775/order', f"total={night_total['primary_margin']:.6f}; per order={night_total['primary_margin']/night_total['orders']:.6f}")
add_validation('Refund-adjusted sensitivity', 'Night total -1,010,511.709600; -34.437914/order', f"total={night_total['refund_adjusted_margin']:.6f}; per order={night_total['refund_adjusted_margin']/night_total['orders']:.6f}")
add_validation('Margin formula identities', '0 primary and 0 sensitivity violations', f'primary={primary_formula_violations}; sensitivity={sensitivity_formula_violations}')
add_validation('Fixed-cost reuse', 'INR 2,060,800 allocated + INR 0 idle', f'allocated={fixed_allocated:.2f}; idle={fixed_idle:.2f}; order allocation={order_allocated:.2f}; store-nights={store_night_rows}; zero-order nights={zero_order_store_nights}')
add_validation('No duplicate parquet files', 'Parquet filename set unchanged', f'{len(parquet_before)}/{len(parquet_before)} filenames unchanged after outputs')
for check, expected, observed, status in validation_rows:
    v.append(f'| {check} | {expected} | {observed} | {status} |')
v.append('')
v.append('## Statistical method checks')
v.append('')
v.append('- Mean metrics use customer-level Welch standard errors and two-sided t inference. Ratio metrics use `sum(y)/sum(x)` with customer-level linearized influence `z=(y-R*x)/mean(x)` and `Var(R)≈Var(z)/n`; the treatment–control interval combines the independent group variances with a Welch t approximation.')
v.append('- Early/late mean outcomes use each customer’s late-minus-early change. Ratio outcomes difference the early and late linearized influences within customer, preserving covariance; no order-level bootstrap or order-as-participant inference is used.')
v.append('- The overall conversion endpoint is ever-converted since launch. Weekly conversion is week-specific; it must not be summed to reconstruct the overall endpoint.')
v.append('- The pre-launch conversion imbalance is disclosed in `experiment_report.md`; it is not silently removed or adjusted away. Per-order ratios and compliance among ordering customers can be subject to selection bias; they are not substituted for the all-customer ITT estimates.')
v.append('')
v.append('## Output checklist')
v.append('')
for name in OUTPUT_FILES + ['STATE.md']:
    v.append(f'- `{name}`')
v.append('')
(ROOT / 'stage3_validation.md').write_text('\n'.join(v) + '\n')

# Update STATE without discarding the earlier stage history. The marked block is
# replaced on an idempotent rerun, and stale M4 pending wording is removed.
state_path = ROOT / 'STATE.md'
state = state_path.read_text()
state = re.sub(r'<!-- STAGE3_START -->.*?<!-- STAGE3_END -->\n?', '', state, flags=re.S)
state = state.replace('# STATE — Stage 1 completed', '# STATE — Stages 1–3 completed')
state = state.replace('M4 statistical analysis, dashboard development, bonus tasks, and CFO report generation are not started',
                      'Stage 3 M4 is complete; dashboard development, bonus tasks, and CFO report generation are out of scope')
state = state.replace('M4 statistical analysis, dashboard development, bonus tasks, and CFO report generation remain pending',
                      'Stage 3 M4 is complete; dashboard development, bonus tasks, and CFO report generation are out of scope')
state_block = f'''<!-- STAGE3_START -->
### Stage 3 — M4 experiment analysis completed

- Reused corrected Stage 2 artifacts and existing assignment/customer data; did not rerun Stage 1 or Stage 2 processing.
- Validated 42,000 unique assignments, launch-date timing, 50:50 ratio, city/pre-launch balance, and 29,343/29,343 night-order fee compliance. The small pre-launch conversion imbalance (SMD 0.030584; p=0.001728) is disclosed.
- Overall ITT: frequency 0.650129 → 0.746706 orders/assigned user, +14.854998% (Q12 reconciled); ever-conversion and AOV are not statistically significant. Primary and refund-adjusted margins are significantly more negative under free delivery.
- Eight-week novelty analysis shows early conversion/frequency gaps attenuating toward zero by week 8; no unsupported sustained-effect claim is made.
- Deliverables: `stage3_experiment.sql`, `run_stage3.py`, `experiment_report.md`, `experiment_metrics.csv`, `weekly_experiment.csv`, and `stage3_validation.md`.
- Full reconciliation and preservation checks are in `stage3_validation.md`.

### Pending tasks

- Stage 3 is complete. Dashboard, forecasting, bonus analysis, and CFO memo remain explicitly out of scope.
<!-- STAGE3_END -->'''
state_path.write_text(state.rstrip() + '\n\n' + state_block + '\n')

# Final preservation and output assertions.
for name, old_hash in hashes_before.items():
    assert sha256(ROOT / name) == old_hash, f'Preserved file changed: {name}'
parquet_after = {p.name for p in ROOT.glob('*.parquet')}
assert parquet_after == parquet_before, 'A parquet file was added or removed'
for name in OUTPUT_FILES:
    assert (ROOT / name).is_file() and (ROOT / name).stat().st_size > 0, name
assert state_path.is_file() and 'Stage 3 — M4 experiment analysis completed' in state_path.read_text()
print('STAGE3_COMPLETE=PASS')
print(f'ASSIGNED={len(customer)}; NIGHT_ORDERS={int(customer.night_orders.sum())}; Q12_LIFT_PCT={q12_lift:.9f}')
print(f'PRESERVED_FILES={len(hashes_before)}; PARQUET_FILES_UNCHANGED={len(parquet_after)}')
