"""Pure data loading and aggregation helpers for the Stage 4 dashboard.

This module deliberately contains no Streamlit UI code and does not run any
Stage 1, Stage 2, or Stage 3 analysis. The dashboard reads the validated
since-launch margin parquet and the existing assignment file.
"""
from pathlib import Path
import math

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
LAUNCH_DATE = "2026-09-28"
HOUR_BANDS = [f"{hour:02d}:00-{hour + 1:02d}:00" for hour in range(24)]
WEEK_LABELS = {
    1: "28 Sep–04 Oct",
    2: "05 Oct–11 Oct",
    3: "12 Oct–18 Oct",
    4: "19 Oct–25 Oct",
    5: "26 Oct–01 Nov",
    6: "02 Nov–08 Nov",
    7: "09 Nov–15 Nov",
    8: "16 Nov–22 Nov",
}


def load_orders(root=ROOT):
    """Load one compact, pseudonymized since-launch order table.

    customer_id is used only inside DuckDB for the assignment join and a
    pseudonymous distinct-count key. It is never returned in this DataFrame.
    The corrected primary margin already includes allocated_store_night_cost;
    that existing allocation is retained, not recomputed.
    """
    root = Path(root)
    query = f"""
    SELECT md5(o.customer_id) AS customer_key,
           o.store_id,
           o.city,
           o.hour_band,
           o.night_day,
           CAST(floor(date_diff('day', DATE '{LAUNCH_DATE}', date(o.created_at_ist))/7)+1 AS INTEGER) AS week,
           coalesce(a.experiment_group, 'Unassigned') AS experiment_group,
           o.gmv,
           o.primary_contribution_margin,
           o.allocated_store_night_cost,
           CASE WHEN o.delivered_minutes<=o.promised_minutes THEN 1 ELSE 0 END AS on_time_flag
    FROM read_parquet('margin_orders.parquet') o
    LEFT JOIN read_csv_auto('dataset/experiment_assignment.csv', header=true) a
      ON a.customer_id=o.customer_id
    WHERE o.since_launch
    """
    # The query uses relative paths after temporarily changing to the project
    # root, so the same module works from any caller working directory.
    previous = Path.cwd()
    con = duckdb.connect()
    try:
        import os
        os.chdir(root)
        frame = con.execute(query).fetchdf()
    finally:
        con.close()
        os.chdir(previous)
    return frame


def filter_domains(orders):
    """Return filter values in stable display order."""
    return {
        "cities": sorted(orders["city"].dropna().unique().tolist()),
        "hour_bands": HOUR_BANDS.copy(),
        "weeks": sorted(orders["week"].dropna().unique().astype(int).tolist()),
        "groups": sorted(orders["experiment_group"].dropna().unique().tolist()),
    }


def apply_filters(orders, cities=None, hour_bands=None, weeks=None,
                  groups=None, day_night="All"):
    """Apply global filters; an empty list means an empty selection.

    None means no restriction for pure-function callers. The app supplies all
    selected values explicitly, including empty lists for empty-state testing.
    """
    mask = pd.Series(True, index=orders.index)
    if cities is not None:
        mask &= orders["city"].isin(cities)
    if hour_bands is not None:
        mask &= orders["hour_band"].isin(hour_bands)
    if weeks is not None:
        mask &= orders["week"].isin(weeks)
    if groups is not None:
        mask &= orders["experiment_group"].isin(groups)
    if day_night != "All":
        mask &= orders["night_day"].eq(str(day_night).lower())
    return orders.loc[mask]


def safe_div(numerator, denominator):
    """Return a float ratio, or None for a zero/invalid denominator."""
    try:
        if denominator is None or not np.isfinite(float(denominator)) or float(denominator) == 0:
            return None
        value = float(numerator) / float(denominator)
        return value if np.isfinite(value) else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def metric_summary(frame):
    """Calculate all KPI ratios from the filtered underlying totals."""
    orders = int(len(frame))
    if orders:
        gross_gmv = float(frame["gmv"].sum())
        primary_margin = float(frame["primary_contribution_margin"].sum())
        on_time_orders = int(frame["on_time_flag"].sum())
        allocated_store_cost = float(frame["allocated_store_night_cost"].sum())
        customer_counts = frame.groupby("customer_key", sort=False).size()
        customers_with_orders = int(len(customer_counts))
        repeat_customers = int((customer_counts >= 2).sum())
    else:
        gross_gmv = 0.0
        primary_margin = 0.0
        on_time_orders = 0
        allocated_store_cost = 0.0
        customers_with_orders = 0
        repeat_customers = 0
    return {
        "orders": orders,
        "gross_gmv": gross_gmv,
        "aov": safe_div(gross_gmv, orders),
        "primary_margin": primary_margin,
        "primary_margin_per_order": safe_div(primary_margin, orders),
        "repeat_rate": safe_div(repeat_customers, customers_with_orders),
        "on_time_rate": safe_div(on_time_orders, orders),
        "on_time_orders": on_time_orders,
        "customers_with_orders": customers_with_orders,
        "repeat_customers": repeat_customers,
        "allocated_store_cost": allocated_store_cost,
    }


def grouped_metrics(frame, keys):
    """Aggregate orders and recalculate ratios within each group."""
    if isinstance(keys, str):
        keys = [keys]
    columns = list(keys) + [
        "orders", "gross_gmv", "primary_margin", "on_time_orders",
        "allocated_store_cost", "aov", "primary_margin_per_order", "on_time_rate",
    ]
    if frame.empty:
        return pd.DataFrame(columns=columns)
    result = (
        frame.groupby(keys, dropna=False, sort=True)
        .agg(
            orders=("gmv", "size"),
            gross_gmv=("gmv", "sum"),
            primary_margin=("primary_contribution_margin", "sum"),
            on_time_orders=("on_time_flag", "sum"),
            allocated_store_cost=("allocated_store_night_cost", "sum"),
        )
        .reset_index()
    )
    # Every group has at least one order; replace(0, np.nan) also makes the
    # zero-denominator behavior explicit if this helper is reused later.
    denominators = result["orders"].replace(0, np.nan)
    result["aov"] = result["gross_gmv"] / denominators
    result["primary_margin_per_order"] = result["primary_margin"] / denominators
    result["on_time_rate"] = result["on_time_orders"] / denominators
    return result[columns]


def indian_number(value, decimals=2):
    """Format a number with Indian lakh/crore digit grouping."""
    if value is None or not np.isfinite(float(value)):
        return "—"
    value = float(value)
    sign = "-" if value < 0 else ""
    raw = f"{abs(value):,.{decimals}f}"
    integer, dot, fraction = raw.partition(".")
    digits = integer.replace(",", "")
    if len(digits) > 3:
        tail = digits[-3:]
        head = digits[:-3]
        pairs = []
        while head:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        digits = ",".join(pairs + [tail])
    return sign + digits + (dot + fraction if dot else "")


def format_inr(value, decimals=2):
    if value is None or not np.isfinite(float(value)):
        return "—"
    formatted = indian_number(value, decimals)
    if formatted.startswith("-"):
        return "-₹" + formatted[1:]
    return "₹" + formatted


def format_percent(value, decimals=2):
    if value is None or not np.isfinite(float(value)):
        return "—"
    return f"{float(value):.{decimals}f}%"


def format_integer(value):
    if value is None or not np.isfinite(float(value)):
        return "—"
    return f"{int(value):,}"


def week_label(week):
    return f"Week {int(week)} · {WEEK_LABELS.get(int(week), '')}"
