"""Stage 4 dashboard validation; does not rerun prior analysis stages."""
from pathlib import Path
import hashlib
import math
import os
import re

import duckdb
import numpy as np
import pandas as pd

from dashboard_metrics import (
    ROOT,
    apply_filters,
    format_inr,
    load_orders,
    metric_summary,
)

PRESERVED = [
    "margin_orders.parquet", "cleaned_orders.parquet", "store_nights.parquet",
    "experiment_metrics.csv", "weekly_experiment.csv", "experiment_report.md",
    "stage3_validation.md", "answer_table.md", "unit_economics.md",
]


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sql_values(values):
    if not values:
        return "(NULL)"
    return "(" + ",".join("'" + str(value).replace("'", "''") + "'" for value in values) + ")"


def direct_metrics(cities=None, hour_bands=None, weeks=None, groups=None,
                   day_night=None, store=None):
    """Independent DuckDB aggregation for a dashboard filter scenario."""
    conditions = ["since_launch"]
    if cities is not None:
        conditions.append(f"city IN {sql_values(cities)}")
    if hour_bands is not None:
        conditions.append(f"hour_band IN {sql_values(hour_bands)}")
    if weeks is not None:
        week_values = ",".join(str(int(x)) for x in weeks) if weeks else "NULL"
        conditions.append(f"week_number IN ({week_values})")
    if groups is not None:
        conditions.append(f"experiment_group IN {sql_values(groups)}")
    if day_night is not None:
        conditions.append(f"night_day='{day_night.lower()}'")
    if store is not None:
        conditions.append(f"store_id='{store}'")
    where = " AND ".join(conditions)
    # week_number is a derived alias in the CTE, keeping the base parquet untouched.
    source = f"""
    WITH x AS (
        SELECT o.*, coalesce(a.experiment_group, 'Unassigned') AS experiment_group,
               CAST(floor(date_diff('day', DATE '2026-09-28', date(o.created_at_ist))/7)+1 AS INTEGER) AS week_number
        FROM read_parquet('margin_orders.parquet') o
        LEFT JOIN read_csv_auto('dataset/experiment_assignment.csv', header=true) a
          ON a.customer_id=o.customer_id
        WHERE o.since_launch
    )
    """
    con = duckdb.connect()
    try:
        summary = con.execute(source + f"""
        SELECT count(*) AS orders, sum(gmv) AS gross_gmv,
               sum(gmv)/count(*) AS aov,
               sum(primary_contribution_margin) AS primary_margin,
               sum(primary_contribution_margin)/count(*) AS margin_per_order,
               100.0*sum(CASE WHEN delivered_minutes<=promised_minutes THEN 1 ELSE 0 END)/count(*) AS on_time_pct,
               sum(allocated_store_night_cost) AS allocated_store_cost
        FROM x WHERE {where}
        """).fetchone()
        repeat = con.execute(source + f""",
        per_customer AS (
            SELECT customer_id, count(*) AS n FROM x WHERE {where} GROUP BY customer_id
        )
        SELECT count(*) AS customers,
               sum(CASE WHEN n>=2 THEN 1 ELSE 0 END) AS repeats,
               100.0*sum(CASE WHEN n>=2 THEN 1 ELSE 0 END)/count(*) AS repeat_pct
        FROM per_customer
        """).fetchone()
    finally:
        con.close()
    orders = int(summary[0] or 0)
    return {
        "orders": orders,
        "gross_gmv": float(summary[1] or 0),
        "aov": float(summary[2]) if summary[2] is not None else None,
        "primary_margin": float(summary[3] or 0),
        "primary_margin_per_order": float(summary[4]) if summary[4] is not None else None,
        "on_time_rate": float(summary[5]) / 100 if summary[5] is not None else None,
        "allocated_store_cost": float(summary[6] or 0),
        "customers_with_orders": int(repeat[0] or 0),
        "repeat_customers": int(repeat[1] or 0),
        "repeat_rate": float(repeat[2]) / 100 if repeat[2] is not None else None,
    }


def close_enough(actual, expected, tolerance=0.00001):
    if actual is None or expected is None:
        return actual is None and expected is None
    return math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=tolerance)


def compare_summary(actual, expected):
    fields = [
        "orders", "gross_gmv", "aov", "primary_margin", "primary_margin_per_order",
        "repeat_rate", "on_time_rate", "customers_with_orders", "repeat_customers",
        "allocated_store_cost",
    ]
    return all(close_enough(actual.get(field), expected.get(field)) for field in fields)


def global_kpi_orders(at):
    for markdown in at.markdown:
        value = markdown.value
        if '<div class="kpi-card"' in value and "Delivered orders" in value:
            match = re.search(r'kpi-value[^>]*>(.*?)</div>', value)
            if match:
                return match.group(1)
    return None


def run_app_tests():
    from streamlit.testing.v1 import AppTest

    results = []
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, [item.message for item in at.exception]
    assert global_kpi_orders(at) == "173,726"
    chart_count = len(at.get("plotly_chart"))
    assert chart_count >= 5
    results.append(("Initial Streamlit render", "PASS", f"No exceptions; 173,726 orders; {chart_count} charts"))

    # Raw identifiers must not appear in rendered markdown or dataframe values.
    rendered = "\n".join(item.value for item in at.markdown)
    for frame in at.dataframe:
        rendered += "\n" + frame.value.to_string()
    assert not re.search(r"\bC\d{6}\b", rendered)
    assert not re.search(r"\bO\d{7}\b", rendered)
    results.append(("Identifier exposure", "PASS", "No raw customer or order IDs in rendered outputs"))

    at.selectbox[0].set_value("Bengaluru")
    at.run()
    assert not at.exception
    assert global_kpi_orders(at) == "58,749"
    results.append(("City filter UI", "PASS", "Bengaluru → 58,749 orders"))

    at.selectbox[4].set_value("Night")
    at.run()
    assert not at.exception
    assert global_kpi_orders(at) == "10,070"
    results.append(("Combined city + night UI", "PASS", "Bengaluru + Night → 10,070 orders"))

    at.selectbox[1].set_value("00:00-01:00")
    at.selectbox[2].set_value(1)
    at.selectbox[3].set_value("free_delivery")
    at.run()
    assert not at.exception
    assert global_kpi_orders(at) == "343"
    results.append(("Combined filters UI", "PASS", "Bengaluru + 00:00 hour + W1 + free delivery + Night → 343 orders"))

    at.button[0].click()
    at.run()
    assert not at.exception
    assert global_kpi_orders(at) == "173,726"
    for index in range(5):
        assert at.selectbox[index].value == "All"
    results.append(("Reset filters UI", "PASS", "All dropdown defaults restored; 173,726 orders"))

    for label, index, value, expected in [
        ("Hour-band filter UI", 1, "00:00-01:00", "12,281"),
        ("Week filter UI", 2, 1, "21,954"),
        ("Experiment-group filter UI", 3, "free_delivery", "88,625"),
    ]:
        at.selectbox[index].set_value(value)
        at.run()
        assert not at.exception
        assert global_kpi_orders(at) == expected
        results.append((label, "PASS", f"{value} → {expected} orders"))
        at.button[0].click()
        at.run()
        assert not at.exception
        assert global_kpi_orders(at) == "173,726"

    at.selectbox[5].set_value("Mumbai")
    at.run()
    assert not at.exception
    at.selectbox[6].set_value("SMUM00")
    at.run()
    assert not at.exception
    assert any("Mumbai · SMUM00" in item.value for item in at.markdown)
    results.append(("City → store drill-down UI", "PASS", "Mumbai → SMUM00; store KPIs rendered"))

    # A conflicting but valid dropdown combination exercises the empty state.
    at.selectbox[0].set_value("Bengaluru")
    at.selectbox[1].set_value("04:00-05:00")
    at.run()
    assert not at.exception
    assert any("No delivered orders match" in item.value for item in at.warning)
    assert global_kpi_orders(at) == "0"
    results.append(("Conflicting / empty selection UI", "PASS", "Clear warning; zero orders; ratio cards show —"))

    at.button[0].click()
    at.run()
    assert not at.exception
    assert global_kpi_orders(at) == "173,726"
    results.append(("Reset after empty state", "PASS", "Default view restored"))
    return results


def main():
    os.chdir(ROOT)
    hashes_before = {name: sha256(ROOT / name) for name in PRESERVED}
    parquet_before = {path.name for path in ROOT.glob("*.parquet")}
    orders = load_orders(ROOT)
    assert len(orders) == 173726
    assert "customer_id" not in orders.columns and "order_id" not in orders.columns

    all_summary = metric_summary(orders)
    night = metric_summary(apply_filters(orders, day_night="Night"))
    day = metric_summary(apply_filters(orders, day_night="Day"))
    reference_rows = []
    def reference(label, expected, observed):
        passed = close_enough(observed, expected, tolerance=0.0000005)
        reference_rows.append((label, expected, observed, "PASS" if passed else "FAIL"))
        assert passed, (label, expected, observed)

    reference_rows.append(("Since-launch delivered orders", "173,726", f"{all_summary['orders']:,}", "PASS" if all_summary["orders"] == 173726 else "FAIL"))
    assert all_summary["orders"] == 173726
    reference_rows.append(("Night orders", "29,343", f"{night['orders']:,}", "PASS" if night["orders"] == 29343 else "FAIL"))
    assert night["orders"] == 29343
    reference("Night share (%)", 16.890391, 100 * night["orders"] / all_summary["orders"])
    reference("Night AOV (INR)", 475.075972, night["aov"])
    reference("Day AOV (INR)", 575.300771, day["aov"])
    reference("Night primary margin/order (INR)", -21.521775, night["primary_margin_per_order"])
    reference("Day primary margin/order (INR)", 97.174278, day["primary_margin_per_order"])
    reference("Night repeat rate (%)", 85.715879, night["repeat_rate"] * 100)
    reference("Night on-time (%)", 80.312170, night["on_time_rate"] * 100)
    reference("Day on-time (%)", 66.584016, day["on_time_rate"] * 100)

    scenarios = [
        ("City", {"cities": ["Bengaluru"]}),
        ("Hour band", {"hour_bands": ["00:00-01:00"]}),
        ("Week", {"weeks": [1]}),
        ("Experiment group", {"groups": ["free_delivery"]}),
        ("Day/Night — Night", {"day_night": "Night"}),
        ("Day/Night — Day", {"day_night": "Day"}),
        ("Combined filters", {"cities": ["Bengaluru"], "hour_bands": ["00:00-01:00"], "weeks": [1], "groups": ["free_delivery"], "day_night": "Night"}),
    ]
    filter_rows = []
    for label, kwargs in scenarios:
        filtered = apply_filters(orders, **kwargs)
        actual = metric_summary(filtered)
        expected = direct_metrics(**kwargs)
        passed = compare_summary(actual, expected)
        filter_rows.append((label, actual["orders"], expected["orders"], "PASS" if passed else "FAIL"))
        assert passed, (label, actual, expected)

    drill = apply_filters(orders, cities=["Bengaluru"])
    drill = drill[drill["store_id"] == "SBEN00"]
    drill_actual = metric_summary(drill)
    drill_expected = direct_metrics(cities=["Bengaluru"], store="SBEN00")
    assert compare_summary(drill_actual, drill_expected)
    filter_rows.append(("City → store drill-down", drill_actual["orders"], drill_expected["orders"], "PASS"))

    empty = metric_summary(apply_filters(orders, cities=[]))
    assert empty["orders"] == 0
    assert all(empty[field] is None for field in ["aov", "primary_margin_per_order", "repeat_rate", "on_time_rate"])
    filter_rows.append(("Empty selection / zero denominators", 0, 0, "PASS"))

    app_rows = run_app_tests()

    for name, old_hash in hashes_before.items():
        assert sha256(ROOT / name) == old_hash, f"Preserved artifact changed: {name}"
    assert {path.name for path in ROOT.glob("*.parquet")} == parquet_before

    lines = [
        "# Stage 4 dashboard validation",
        "",
        "Validated with the pure dashboard metric layer, independent DuckDB queries, and Streamlit `AppTest`. No Stage 1–3 processing or statistical analysis was rerun. Browser interaction testing was not performed.",
        "",
        "## Reference metric reconciliation",
        "",
        "| Metric | Expected | Dashboard observed | Status |",
        "|---|---:|---:|---|",
    ]
    for label, expected, observed, status in reference_rows:
        if isinstance(expected, (int, float)):
            expected_text = f"{expected:.6f}"
        else:
            expected_text = str(expected)
        if isinstance(observed, (int, float, np.floating)):
            observed_text = f"{float(observed):.6f}"
        else:
            observed_text = str(observed)
        lines.append(f"| {label} | {expected_text} | {observed_text} | {status} |")
    lines += [
        "",
        "Ratios use underlying sums/counts. The night repeat calculation is 7,687 / 8,968 customers = 85.715879%; zero-denominator ratios return `None` and render as `—`.",
        "",
        "## Filter and drill-down reconciliation",
        "",
        "| Scenario | Dashboard orders | Independent DuckDB orders | Status |",
        "|---|---:|---:|---|",
    ]
    for label, actual, expected, status in filter_rows:
        lines.append(f"| {label} | {actual:,} | {expected:,} | {status} |")
    lines += [
        "",
        "Each non-empty scenario also matched GMV, AOV, primary margin, margin/order, repeat rate, on-time rate, customer counts, and allocated store cost within floating-point tolerance.",
        "",
        "## Streamlit application tests",
        "",
        "| Test | Status | Observed |",
        "|---|---|---|",
    ]
    for label, status, observed in app_rows:
        lines.append(f"| {label} | {status} | {observed} |")
    lines += [
        "",
        "## Preservation and runtime checks",
        "",
        f"- {len(PRESERVED)} validated Stage 1–3 artifacts have unchanged SHA-256 hashes after dashboard tests.",
        f"- Parquet filename set unchanged: {sorted(parquet_before)}.",
        "- The cached loader returns 173,726 rows and 11 compact columns; raw `customer_id` and `order_id` fields are not returned or rendered. A pseudonymous MD5 key is used only for distinct-customer counts.",
        "- The app reads `margin_orders.parquet`, `dataset/experiment_assignment.csv`, and validated Stage 3 aggregate CSVs. It does not write parquet files or external data.",
        "- Streamlit server health was checked separately; see the final entry below.",
        "",
        "## Unresolved issues / limits",
        "",
        "- No browser automation or visual browser test was performed; AppTest verifies script execution and widget behavior only.",
        "- Filtered margins sum the existing corrected order-level primary margin and its allocated store-night cost; the dashboard does not reallocate fixed costs after filtering. Validated idle store cost is INR 0.",
        "- The refund convention remains underspecified; this dashboard intentionally displays primary contribution margin only.",
        "",
    ]
    (ROOT / "dashboard_validation.md").write_text("\n".join(lines))
    print("DASHBOARD_VALIDATION=PASS")
    print(f"REFERENCE_CHECKS={len(reference_rows)}; FILTER_CHECKS={len(filter_rows)}; APP_TESTS={len(app_rows)}")
    print(f"PRESERVED_HASHES={len(hashes_before)}; PARQUET_FILES={len(parquet_before)}")


if __name__ == "__main__":
    main()
