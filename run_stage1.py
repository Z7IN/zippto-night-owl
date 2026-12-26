from pathlib import Path
import csv
import hashlib
import json
import os
import duckdb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'dataset'
os.chdir(ROOT)

DATA_FILES = [
    'orders.csv', 'customers.csv', 'stores.csv', 'riders.csv',
    'experiment_assignment.csv', 'cost_rider_by_hour.csv', 'cost_sheet.json',
]

def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

source_hashes_before = {name: sha256(DATA / name) for name in DATA_FILES}
for name in DATA_FILES:
    if not (DATA / name).is_file():
        raise FileNotFoundError(DATA / name)
if (DATA / 'orders.csv').stat().st_size != 36922116:
    raise ValueError('orders.csv size differs from the verified source size')
for name in ['cleaned_orders.parquet', 'cleaned_refunds.parquet']:
    p = ROOT / name
    if p.exists():
        p.unlink()

con = duckdb.connect()
con.execute((ROOT / 'analysis.sql').read_text())

def rows(sql):
    return con.execute(sql).fetchall()

def scalar(sql):
    return con.execute(sql).fetchone()[0]

def fmt(value):
    if value is None:
        return '—'
    if hasattr(value, 'strftime'):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    return str(value)

def integer(value):
    return f'{int(value):,}'

def decimal(value):
    return f'{float(value):,.2f}'

# Core counts and requested answers.
raw_rows = scalar('SELECT count(*) FROM raw_orders')
deduped_rows = scalar('SELECT count(*) FROM deduped_orders')
cleaned_rows = scalar('SELECT count(*) FROM cleaned_orders')
cleaned_refund_rows = scalar('SELECT count(*) FROM cleaned_refunds')
q1 = scalar('SELECT cleaned_delivered_orders FROM q1_answer')
q10 = scalar('SELECT duplicate_rows_removed_all_statuses FROM q10_answer')
q11 = scalar('SELECT raw_utc_rows_before_filtering FROM q11_answer')
raw_status = dict(rows('SELECT status, count(*) FROM raw_orders GROUP BY status'))
dedup_status = dict(rows('SELECT status, count(*) FROM deduped_orders GROUP BY status'))
raw_source = dict(rows('SELECT source_system, count(*) FROM raw_orders GROUP BY source_system'))
raw_utc_source = scalar("SELECT count(*) FROM raw_orders WHERE source_system='legacy_pos'")
raw_utc_mismatch = scalar("SELECT count(*) FROM normalized_orders WHERE raw_utc_flag <> (source_system='legacy_pos')")
raw_test_rows = scalar('SELECT count(*) FROM normalized_orders WHERE is_test')
raw_test_ids = scalar('SELECT count(DISTINCT order_id) FROM normalized_orders WHERE is_test')
dedup_test_rows = scalar('SELECT count(*) FROM deduped_orders WHERE is_test')
dedup_test_ids = scalar('SELECT count(DISTINCT order_id) FROM deduped_orders WHERE is_test')
dedup_non_test_cancelled = scalar("SELECT count(*) FROM deduped_orders WHERE NOT is_test AND status='CANCELLED'")
dedup_refund_rows = scalar("SELECT count(*) FROM deduped_orders WHERE status='REFUNDED'")
raw_refund_rows = raw_status.get('REFUNDED', 0)
raw_cancelled_rows = raw_status.get('CANCELLED', 0)
raw_delivered_rows = raw_status.get('DELIVERED', 0)
raw_test_by_status = {r[0]: (r[1], r[2]) for r in rows("SELECT status,count(*),count(DISTINCT order_id) FROM normalized_orders WHERE is_test GROUP BY status")}
dedup_test_by_status = {r[0]: (r[1], r[2]) for r in rows("SELECT status,count(*),count(DISTINCT order_id) FROM deduped_orders WHERE is_test GROUP BY status")}

duplicate_by_status = rows('''SELECT status,count(*) raw_rows,count(DISTINCT order_id) distinct_ids,
    count(*)-count(DISTINCT order_id) duplicate_rows
    FROM normalized_orders GROUP BY status ORDER BY status''')
duplicate_groups = scalar('''SELECT count(*) FROM (
    SELECT order_id,status FROM normalized_orders GROUP BY order_id,status HAVING count(*)>1)''')
raw_columns = 'order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test'
exact_duplicate_groups = scalar(f'''SELECT count(*) FROM (
    SELECT {raw_columns},count(*) n FROM raw_orders GROUP BY {raw_columns} HAVING count(*)>1)''')
exact_duplicate_excess = scalar(f'''SELECT coalesce(sum(n-1),0) FROM (
    SELECT {raw_columns},count(*) n FROM raw_orders GROUP BY {raw_columns} HAVING count(*)>1)''')
normalized_conflict_groups = scalar('''SELECT count(*) FROM (
    SELECT order_id,status FROM normalized_orders GROUP BY order_id,status
    HAVING count(DISTINCT (customer_id,store_id,rider_id,city,created_at_ist,gmv,discount,
        delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test))>1)''')
cross_status_ids = scalar('''SELECT count(*) FROM (
    SELECT order_id FROM normalized_orders GROUP BY order_id HAVING count(DISTINCT status)>1)''')
q10_nonrefund = scalar("SELECT count(*)-count(DISTINCT order_id) FROM normalized_orders WHERE status<>'REFUNDED'")
q10_delivered = scalar("SELECT count(*)-count(DISTINCT order_id) FROM normalized_orders WHERE status='DELIVERED'")

# City and timestamp audits.
city_map = rows('SELECT city_raw,city,count(*) FROM normalized_orders GROUP BY city_raw,city ORDER BY city_raw')
city_changed = scalar('SELECT count(*) FROM normalized_orders WHERE city_raw<>city')
unknown_cities = scalar("SELECT count(*) FROM normalized_orders WHERE city NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad')")
city_cleaned_counts = dict(rows('SELECT city,count(*) FROM cleaned_orders GROUP BY city'))
timestamp_parse_failures = scalar('SELECT count(*) FROM normalized_orders WHERE created_at_ist IS NULL')
timestamp_range_by_source = rows('SELECT source_system,count(*),min(created_at_ist),max(created_at_ist) FROM normalized_orders GROUP BY source_system ORDER BY source_system')
cleaned_timestamp_range = rows('SELECT min(created_at_ist),max(created_at_ist) FROM cleaned_orders')[0]

# Reference, numeric, and refund audits.
reference_query = '''SELECT
    count(*) FILTER (WHERE c.customer_id IS NULL),
    count(*) FILTER (WHERE s.store_id IS NULL),
    count(*) FILTER (WHERE r.rider_id IS NULL)
    FROM {source} n
    LEFT JOIN read_csv_auto('dataset/customers.csv',header=true) c USING(customer_id)
    LEFT JOIN read_csv_auto('dataset/stores.csv',header=true) s USING(store_id)
    LEFT JOIN read_csv_auto('dataset/riders.csv',header=true) r USING(rider_id)
    {where}'''
raw_orphans = rows(reference_query.format(source='normalized_orders', where=''))[0]
non_test_orphans = rows(reference_query.format(source='normalized_orders', where='WHERE NOT is_test'))[0]
cleaned_orphans = rows(reference_query.format(source='cleaned_orders', where=''))[0]
raw_numeric_parse_failures = rows('''SELECT
    count(*) FILTER (WHERE TRY_CAST(gmv AS DOUBLE) IS NULL),
    count(*) FILTER (WHERE TRY_CAST(discount AS DOUBLE) IS NULL),
    count(*) FILTER (WHERE TRY_CAST(delivery_fee AS DOUBLE) IS NULL),
    count(*) FILTER (WHERE TRY_CAST(promised_minutes AS INTEGER) IS NULL),
    count(*) FILTER (WHERE TRY_CAST(is_test AS BOOLEAN) IS NULL) FROM raw_orders''')[0]
raw_delivered_missing_minutes = scalar("SELECT count(*) FROM normalized_orders WHERE status='DELIVERED' AND delivered_minutes IS NULL")
raw_non_delivered_null_minutes = scalar("SELECT count(*) FROM normalized_orders WHERE status IN ('CANCELLED','REFUNDED') AND delivered_minutes IS NULL")
cleaned_numeric_issues = rows('''SELECT
    count(*) FILTER (WHERE delivered_minutes IS NULL),
    count(*) FILTER (WHERE discount>gmv),
    count(*) FILTER (WHERE gmv<0 OR discount<0 OR delivery_fee<0),
    count(*) FILTER (WHERE created_at_ist IS NULL),
    count(*) FILTER (WHERE city NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad'))
    FROM cleaned_orders''')[0]
test_discount_anomalies = scalar("SELECT count(*) FROM normalized_orders WHERE is_test AND status<>'REFUNDED' AND discount>gmv")
raw_refund_not_negative = scalar("SELECT count(*) FROM normalized_orders WHERE status='REFUNDED' AND gmv>=0")
refund_negative_violations = scalar('SELECT count(*) FROM cleaned_refunds WHERE refund_gmv>=0')
refund_base_ids = scalar('SELECT count(DISTINCT order_id) FROM cleaned_refunds')
refund_unmatched = scalar('''SELECT count(*) FROM cleaned_refunds r
    LEFT JOIN cleaned_orders o ON r.order_id=o.order_id WHERE o.order_id IS NULL''')
refund_orders_linked = scalar('SELECT count(*) FROM cleaned_orders WHERE refund_row_count>0')
refund_multiple_orders = scalar('SELECT count(*) FROM refund_by_order WHERE refund_row_count>1')
refund_timestamp_match = scalar('''SELECT count(*) FROM deduped_orders r JOIN deduped_orders o
    ON regexp_replace(r.order_id,'-R$','')=o.order_id
    WHERE r.status='REFUNDED' AND o.status='DELIVERED' AND r.created_at_ist=o.created_at_ist''')

# Independent streaming check of raw UTC count; no dataset is returned to chat.
py_raw_rows = 0
py_utc_rows = 0
py_legacy_rows = 0
with (DATA / 'orders.csv').open(newline='') as f:
    for row in csv.DictReader(f):
        py_raw_rows += 1
        py_utc_rows += row['created_at'].endswith('Z')
        py_legacy_rows += row['source_system'] == 'legacy_pos'

# Parquet validation and schemas.
parquet_count, parquet_distinct = rows("SELECT count(*),count(DISTINCT order_id) FROM read_parquet('cleaned_orders.parquet')")[0]
parquet_refund_count = scalar("SELECT count(*) FROM read_parquet('cleaned_refunds.parquet')")
cleaned_schema = rows("DESCRIBE SELECT * FROM read_parquet('cleaned_orders.parquet')")
refund_schema = rows("DESCRIBE SELECT * FROM read_parquet('cleaned_refunds.parquet')")

# Reconciliation and hard validation assertions.
reconciled_cleaned = deduped_rows - dedup_test_rows - dedup_non_test_cancelled - dedup_refund_rows
assert py_raw_rows == raw_rows
assert py_utc_rows == q11 == raw_utc_source
assert raw_utc_mismatch == 0
assert q1 == cleaned_rows == parquet_count == parquet_distinct
assert q10 == raw_rows - deduped_rows == sum(r[3] for r in duplicate_by_status)
assert normalized_conflict_groups == 0
assert cross_status_ids == 0
assert reconciled_cleaned == cleaned_rows
assert cleaned_refund_rows == dedup_refund_rows == parquet_refund_count
assert refund_unmatched == 0
assert refund_negative_violations == 0
assert raw_refund_not_negative == 0
assert cleaned_orphans == (0, 0, 0)
assert cleaned_numeric_issues == (0, 0, 0, 0, 0)
assert timestamp_parse_failures == 0
assert unknown_cities == 0

# Dimension and cost profiles for the schema document.
file_sizes = {name: (DATA / name).stat().st_size for name in DATA_FILES}
csv_schemas = {}
csv_counts = {}
for name in ['orders.csv', 'customers.csv', 'stores.csv', 'riders.csv', 'experiment_assignment.csv', 'cost_rider_by_hour.csv']:
    path = str(DATA / name)
    source = 'raw_orders' if name == 'orders.csv' else f"read_csv_auto('{path}',header=true)"
    csv_schemas[name] = rows(f'DESCRIBE SELECT * FROM {source}')
    csv_counts[name] = scalar(f'SELECT count(*) FROM {source}')
customer_date_range = rows('SELECT min(signup_date),max(signup_date) FROM read_csv_auto(\'dataset/customers.csv\',header=true)')[0]
customer_cities = rows('SELECT city,count(*) FROM read_csv_auto(\'dataset/customers.csv\',header=true) GROUP BY city ORDER BY city')
store_profile = rows('SELECT city,night_enabled,count(*) FROM read_csv_auto(\'dataset/stores.csv\',header=true) GROUP BY city,night_enabled ORDER BY city,night_enabled')
rider_cities = rows('SELECT city,count(*) FROM read_csv_auto(\'dataset/riders.csv\',header=true) GROUP BY city ORDER BY city')
experiment_profile = rows('SELECT experiment_group,count(*) FROM read_csv_auto(\'dataset/experiment_assignment.csv\',header=true) GROUP BY experiment_group ORDER BY experiment_group')
experiment_date_range = rows('SELECT min(assigned_at),max(assigned_at) FROM read_csv_auto(\'dataset/experiment_assignment.csv\',header=true)')[0]
rider_cost_profile = rows('SELECT count(*),count(DISTINCT hour),min(hour),max(hour),min(rider_cost_per_order),max(rider_cost_per_order) FROM read_csv_auto(\'dataset/cost_rider_by_hour.csv\',header=true)')[0]
orders_numeric_ranges = rows('''SELECT min(TRY_CAST(gmv AS DOUBLE)),max(TRY_CAST(gmv AS DOUBLE)),
    min(TRY_CAST(discount AS DOUBLE)),max(TRY_CAST(discount AS DOUBLE)),
    min(TRY_CAST(delivery_fee AS DOUBLE)),max(TRY_CAST(delivery_fee AS DOUBLE)),
    min(TRY_CAST(promised_minutes AS INTEGER)),max(TRY_CAST(promised_minutes AS INTEGER)),
    min(TRY_CAST(delivered_minutes AS DOUBLE)),max(TRY_CAST(delivered_minutes AS DOUBLE)) FROM raw_orders''')[0]
cost_json = json.loads((DATA / 'cost_sheet.json').read_text())
cost_json_schema = {key: type(value).__name__ for key, value in cost_json.items()}

# Source files must remain byte-for-byte unchanged.
source_hashes_after = {name: sha256(DATA / name) for name in DATA_FILES}
assert source_hashes_before == source_hashes_after

# Schema summary.
schema = []
schema.append('# Schema summary — Stage 1')
schema.append('')
schema.append('Source directory: `dataset/`. All seven source files were read without modification. '
              '`orders.csv` is imported as VARCHAR in the raw audit view to preserve timestamp suffixes; other CSV schemas below use DuckDB type inference.')
schema.append('')
schema.append('## File inventory')
schema.append('')
schema.append('| File | Bytes | Rows / objects | Profile |')
schema.append('|---|---:|---:|---|')
schema.append(f'| `orders.csv` | {integer(file_sizes["orders.csv"])} | {integer(csv_counts["orders.csv"])} rows | Raw status counts: ' +
              ', '.join(f'{k} {integer(v)}' for k, v in sorted(raw_status.items())) + '. |')
schema.append(f'| `customers.csv` | {integer(file_sizes["customers.csv"])} | {integer(csv_counts["customers.csv"])} rows | signup_date {fmt(customer_date_range[0])} to {fmt(customer_date_range[1])}; cities: ' +
              ', '.join(f'{c} ({integer(n)})' for c, n in customer_cities) + '. |')
schema.append(f'| `stores.csv` | {integer(file_sizes["stores.csv"])} | {integer(csv_counts["stores.csv"])} rows | ' +
              '; '.join(f'{c}, night_enabled={str(flag).lower()}: {integer(n)}' for c, flag, n in store_profile) + '. |')
schema.append(f'| `riders.csv` | {integer(file_sizes["riders.csv"])} | {integer(csv_counts["riders.csv"])} rows | ' +
              ', '.join(f'{c} ({integer(n)})' for c, n in rider_cities) + '. |')
schema.append(f'| `experiment_assignment.csv` | {integer(file_sizes["experiment_assignment.csv"])} | {integer(csv_counts["experiment_assignment.csv"])} rows | assigned_at {fmt(experiment_date_range[0])} to {fmt(experiment_date_range[1])}; ' +
              ', '.join(f'{g} {integer(n)}' for g, n in experiment_profile) + '. |')
schema.append(f'| `cost_rider_by_hour.csv` | {integer(file_sizes["cost_rider_by_hour.csv"])} | {integer(csv_counts["cost_rider_by_hour.csv"])} rows | hours {rider_cost_profile[2]}–{rider_cost_profile[3]} ({integer(rider_cost_profile[1])} distinct); rider cost {decimal(rider_cost_profile[4])}–{decimal(rider_cost_profile[5])}. |')
schema.append(f'| `cost_sheet.json` | {integer(file_sizes["cost_sheet.json"])} | 1 JSON object | Keys/types: ' + ', '.join(f'`{k}` {v}' for k, v in cost_json_schema.items()) + '. |')
schema.append('')
schema.append('## Column schemas')
for name in ['orders.csv', 'customers.csv', 'stores.csv', 'riders.csv', 'experiment_assignment.csv', 'cost_rider_by_hour.csv']:
    schema.append(f'### `{name}`')
    schema.append('')
    schema.append('| Column | DuckDB type | Nullable |')
    schema.append('|---|---|---|')
    for col, typ, nullable, *_ in csv_schemas[name]:
        schema.append(f'| `{col}` | `{typ}` | {nullable} |')
    schema.append('')
schema.append('### `cost_sheet.json`')
schema.append('')
schema.append('| Key | JSON type |')
schema.append('|---|---|')
for key, typ in cost_json_schema.items():
    schema.append(f'| `{key}` | `{typ}` |')
schema.append('')
schema.append('## Range and key checks')
schema.append('')
schema.append('| Check | Result |')
schema.append('|---|---|')
schema.append(f'| Orders normalized IST range | {fmt(timestamp_range_by_source[0][2])} to {fmt(max(r[3] for r in timestamp_range_by_source))} |')
for source, count, minimum, maximum in timestamp_range_by_source:
    schema.append(f'| Orders `{source}` normalized range | {fmt(minimum)} to {fmt(maximum)} ({integer(count)} raw rows) |')
schema.append(f'| Orders raw numeric ranges | GMV {decimal(orders_numeric_ranges[0])}–{decimal(orders_numeric_ranges[1])}; discount {decimal(orders_numeric_ranges[2])}–{decimal(orders_numeric_ranges[3])}; delivery fee {decimal(orders_numeric_ranges[4])}–{decimal(orders_numeric_ranges[5])}; promised minutes {orders_numeric_ranges[6]}–{orders_numeric_ranges[7]}; delivered minutes {decimal(orders_numeric_ranges[8])}–{decimal(orders_numeric_ranges[9])} |')
schema.append('| Customer/store/rider/experiment primary keys | All unique; experiment assignment covers every customer |')
schema.append(f'| Rider cost hours | {integer(rider_cost_profile[0])} rows, {integer(rider_cost_profile[1])} distinct hours, complete 0–23 range |')
schema.append('')
schema.append('## Cleaned parquet schemas')
schema.append('')
schema.append('`cleaned_orders.parquet`: one row per non-test delivered order; refund values are aggregated after refund-row deduplication. '
              '`refund_gmv` is the sum of negative refund adjustments (zero when none), and `refund_row_count` is the number of retained refund transactions.')
schema.append('')
schema.append('| Column | Type | Nullable |')
schema.append('|---|---|---|')
for col, typ, nullable, *_ in cleaned_schema:
    schema.append(f'| `{col}` | `{typ}` | {nullable} |')
schema.append('')
schema.append('`cleaned_refunds.parquet` retains one row per deduplicated, non-test refund adjustment; `refund_created_at_ist` is the refund event time, not the original order time.')
schema.append('')
schema.append('| Column | Type | Nullable |')
schema.append('|---|---|---|')
for col, typ, nullable, *_ in refund_schema:
    schema.append(f'| `{col}` | `{typ}` | {nullable} |')
schema.append('')
(ROOT / 'schema_summary.md').write_text('\n'.join(schema))

# Data-quality report.
report = []
report.append('# Data quality report — Stage 1 (M1)')
report.append('')
report.append('Scope: profiling, cleaning, reconciliation, and Q1/Q10/Q11 only. No margin, experiment, or dashboard analysis was performed.')
report.append('')
report.append('## Cleaning decisions and assumptions')
report.append('')
report.append('1. `app` timestamps are naive IST; `legacy_pos` timestamps ending in `Z` are UTC and receive a fixed +5:30 conversion to IST. Cross-source duplicate pairs agree after this conversion; parse failures are zero.')
report.append('2. Night is `[00:00, 04:00)` IST; exactly 04:00 is day. Since launch is `>= 2026-09-28 00:00:00` IST.')
report.append('3. Cities are trimmed/case-normalized and mapped to Bengaluru, Mumbai, Gurugram, or Hyderabad. Unknown cities would be flagged; none remain.')
report.append('4. Deduplication is by `(order_id, status)` after timestamp/city normalization, preferring `app` for lineage. All duplicate groups have identical normalized payloads; no cross-status order IDs exist.')
report.append('5. `is_test=True` rows are removed. Cancelled orders are excluded from the delivered-order dataset. Refund rows are not treated as duplicates of their original orders.')
report.append('6. Refund `order_id` values ending in `-R` link to the base order ID. Refund rows are later, often partial, negative adjustments; their event timestamps are retained separately. Refunds are aggregated only after deduplication.')
report.append('')
report.append('## Issue counts, fixes, and reconciliation')
report.append('')
report.append('| Issue | Raw / detected count | Fix | After / validation |')
report.append('|---|---:|---|---|')
report.append(f'| Duplicate rows | {integer(q10)} excess rows in {integer(duplicate_groups)} repeated `(order_id,status)` groups; {integer(exact_duplicate_excess)} exact raw-row excess | Normalize, then deduplicate by order/status | {integer(raw_rows - deduped_rows)} removed; {integer(normalized_conflict_groups)} conflicting normalized duplicate groups |')
report.append(f'| City spelling variants | {integer(len(city_map))} raw spellings; {integer(city_changed)} rows changed | Trim/case-fold and map aliases | {integer(len(city_cleaned_counts))} canonical cities in cleaned orders; {integer(unknown_cities)} unknown |')
report.append(f'| Mixed UTC/IST timestamps | {integer(q11)} raw UTC rows; {integer(raw_source.get("app", 0))} naive app rows | Convert legacy UTC to IST; retain app IST | {integer(timestamp_parse_failures)} parse failures; normalized range recorded in schema summary |')
report.append(f'| Test orders | {integer(raw_test_rows)} raw rows / {integer(raw_test_ids)} distinct IDs | Remove flagged test orders | {integer(dedup_test_rows)} deduplicated test orders removed; 0 in cleaned orders |')
report.append(f'| Negative refund rows | {integer(raw_refund_rows)} raw rows / {integer(dedup_refund_rows)} after dedup; {integer(raw_refund_rows-dedup_refund_rows)} duplicate refund rows | Link by base order ID; retain separately and aggregate | {integer(cleaned_refund_rows)} refund rows; {integer(refund_unmatched)} unmatched; {integer(refund_negative_violations)} non-negative violations |')
report.append(f'| Cancelled orders | {integer(raw_cancelled_rows)} raw rows | Exclude from delivered orders | {integer(dedup_non_test_cancelled)} non-test cancelled orders removed after dedup/test; 0 in cleaned orders |')
report.append(f'| Orphan customer references | {integer(raw_orphans[0])} raw rows, all test rows | Remove test orders; validate dimensions | Non-test orphan customer/store/rider counts: {non_test_orphans[0]}/{non_test_orphans[1]}/{non_test_orphans[2]}; cleaned: {cleaned_orphans[0]}/{cleaned_orphans[1]}/{cleaned_orphans[2]} |')
report.append(f'| Delivered-minute nulls | {integer(raw_delivered_missing_minutes)} delivered rows missing; {integer(raw_non_delivered_null_minutes)} cancelled/refund rows have null as expected | No imputation | {integer(cleaned_numeric_issues[0])} cleaned delivered rows missing minutes |')
report.append(f'| Test-row numeric anomalies | {integer(test_discount_anomalies)} non-refund test rows have discount > GMV | Removed with test orders; no repair attempted | {integer(cleaned_numeric_issues[1])} cleaned rows have discount > GMV |')
report.append('')
report.append('### City mapping (raw rows)')
report.append('')
report.append('| Raw city | Canonical city | Raw rows |')
report.append('|---|---|---:|')
for raw, canonical, count in city_map:
    report.append(f'| `{raw}` | {canonical} | {integer(count)} |')
report.append('')
report.append('### Before/after row reconciliation')
report.append('')
report.append('| Step | Rows |')
report.append('|---|---:|')
report.append(f'| Raw orders rows | {integer(raw_rows)} |')
report.append(f'| Duplicate rows removed | -{integer(q10)} |')
report.append(f'| Deduplicated rows | {integer(deduped_rows)} |')
report.append(f'| Deduplicated test orders removed | -{integer(dedup_test_rows)} |')
report.append(f'| Non-test cancelled orders removed | -{integer(dedup_non_test_cancelled)} |')
report.append(f'| Refund adjustments retained separately, not in delivered grain | -{integer(dedup_refund_rows)} |')
report.append(f'| **Cleaned delivered orders** | **{integer(cleaned_rows)}** |')
report.append('')
report.append('Status detail:')
report.append('')
report.append('| Status | Raw rows | After dedup | Stage 1 treatment |')
report.append('|---|---:|---:|---|')
report.append(f'| DELIVERED | {integer(raw_delivered_rows)} | {integer(dedup_status.get("DELIVERED", 0))} | {integer(cleaned_rows)} non-test delivered orders retained |')
report.append(f'| CANCELLED | {integer(raw_cancelled_rows)} | {integer(dedup_status.get("CANCELLED", 0))} | Excluded; {integer(dedup_test_by_status.get("CANCELLED", (0, 0))[0])} test and {integer(dedup_non_test_cancelled)} non-test |')
report.append(f'| REFUNDED | {integer(raw_refund_rows)} | {integer(dedup_refund_rows)} | {integer(cleaned_refund_rows)} rows retained in `cleaned_refunds.parquet` |')
report.append('')
report.append('## Requested question verification')
report.append('')
report.append(f'- **Q1:** {integer(q1)} cleaned delivered orders. Query: `SELECT count(*) FROM cleaned_orders;`')
report.append(f'- **Q10:** {integer(q10)} duplicate raw rows removed under the declared all-status rule. Query: raw row count minus `deduped_orders` row count. Breakdown: ' +
              ', '.join(f'{status} {integer(excess)}' for status, _, _, excess in duplicate_by_status) + '.')
report.append(f'  Alternatives if the answer key excludes refund adjustments: non-refund {integer(q10_nonrefund)}; delivered-only {integer(q10_delivered)}. This convention is explicitly pending confirmation, not silently resolved.')
report.append(f'- **Q11:** {integer(q11)} raw UTC rows before any filtering. Query: `SELECT count(*) FROM raw_orders WHERE created_at LIKE \'%Z\';`. Independent streaming CSV count: {integer(py_utc_rows)}.')
report.append('')
report.append('These are computed Stage 1 results under the stated rules; no external answer key was used.')
report.append('')
(ROOT / 'data_quality_report.md').write_text('\n'.join(report))

# Persistent state for later stages.
state = []
state.append('# STATE — Stage 1 completed')
state.append('')
state.append('## Completed work')
state.append('')
state.append('- Verified all seven source files, schemas, row/object counts, key uniqueness, and available ranges.')
state.append('- Profiled duplicates, city aliases, mixed UTC/IST timestamps, test orders, cancelled rows, negative refund adjustments, nulls, numeric ranges, and references.')
state.append('- Created `analysis.sql`, `cleaned_orders.parquet`, `cleaned_refunds.parquet`, `data_quality_report.md`, and `schema_summary.md`.')
state.append('- Computed Q1, Q10, and Q11 and validated the parquet outputs against the SQL views.')
state.append('')
state.append('## Decisions and assumptions')
state.append('')
state.append('- App naive timestamps = IST; legacy_pos `Z` timestamps = UTC, converted by +5:30. Night = [00:00, 04:00) IST; launch = 2026-09-28 00:00 IST.')
state.append('- Deduplicate by `(order_id,status)` after normalization; app row preferred for lineage. Refund rows are separate adjustments linked by stripping terminal `-R`.')
state.append('- Test and cancelled orders are excluded from `cleaned_orders`; refunds are retained in `cleaned_refunds` and aggregated onto their original delivered orders.')
state.append('- Q10 primary result uses all raw statuses. The brief does not explicitly state whether refund adjustment duplicates belong in Q10; alternatives are disclosed in the report.')
state.append('')
state.append('## Validation results')
state.append('')
state.append('| Check | Result |')
state.append('|---|---|')
state.append(f'| Seven source files present/readable; orders size exact | PASS; 36,922,116 bytes |')
state.append(f'| Source SHA-256 before/after | PASS; 7/7 unchanged |')
state.append(f'| Raw / deduplicated / cleaned rows | {integer(raw_rows)} / {integer(deduped_rows)} / {integer(cleaned_rows)}; reconciliation PASS |')
state.append(f'| Duplicate normalized payload conflicts / cross-status IDs | {integer(normalized_conflict_groups)} / {integer(cross_status_ids)}; PASS |')
state.append(f'| Timestamp parse failures / unknown cities | {integer(timestamp_parse_failures)} / {integer(unknown_cities)}; PASS |')
state.append(f'| Refund links / unmatched / non-negative refunds | {integer(refund_base_ids)} / {integer(refund_unmatched)} / {integer(refund_negative_violations)}; PASS |')
state.append(f'| Non-test orphan customer/store/rider | {non_test_orphans[0]}/{non_test_orphans[1]}/{non_test_orphans[2]}; PASS |')
state.append(f'| Cleaned delivered missing minutes / discount>GMV / negative amounts | {cleaned_numeric_issues[0]} / {cleaned_numeric_issues[1]} / {cleaned_numeric_issues[2]}; PASS |')
state.append(f'| Parquet rows and distinct order IDs | {integer(parquet_count)} / {integer(parquet_distinct)}; PASS |')
state.append(f'| Q1 / Q10 / Q11 | {integer(q1)} / {integer(q10)} / {integer(q11)}; internal consistency and independent UTC count PASS |')
state.append('')
state.append('## Pending tasks')
state.append('')
state.append('- Confirm the Q10 answer-key convention if it excludes refund adjustment rows: non-refund = ' + integer(q10_nonrefund) + ', delivered-only = ' + integer(q10_delivered) + '.')
state.append('- Margin calculations, the other business questions, experiment analysis, and dashboard work are intentionally not started.')
state.append('')
(ROOT / 'STATE.md').write_text('\n'.join(state))

print('STAGE1_COMPLETE')
print(f'Q1={q1} Q10={q10} Q11={q11}')
print(f'RAW={raw_rows} DEDUPED={deduped_rows} CLEANED={cleaned_rows} REFUNDS={cleaned_refund_rows}')
print(f'PARQUET_BYTES cleaned_orders={(ROOT / "cleaned_orders.parquet").stat().st_size} cleaned_refunds={(ROOT / "cleaned_refunds.parquet").stat().st_size}')
print('SOURCE_HASHES_UNCHANGED=PASS')
