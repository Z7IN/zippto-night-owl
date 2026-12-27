"""Zippto Night Owl — interactive executive dashboard.

Run with: streamlit run app.py
Validated analytical helpers are unchanged.
"""
from pathlib import Path
import html
import os
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard_metrics import (
    HOUR_BANDS,
    ROOT,
    apply_filters,
    filter_domains,
    format_inr,
    format_integer,
    format_percent,
    grouped_metrics,
    load_orders,
    metric_summary,
    week_label,
)

os.chdir(ROOT)

NAVY = "#172B4D"
TEAL = "#0F766E"
BLUE = "#2F6B9A"
ORANGE = "#B45309"
GREEN = "#147D64"
RED = "#B42318"
TEXT = "#172B4D"
MUTED = "#526174"
GRID = "#E2E8F0"
WHITE = "#FFFFFF"
PLOT_CONFIG = {"displayModeBar": False, "responsive": True}
DEFAULT_FILTER_VALUES = {}


def reset_filters():
    for key, value in DEFAULT_FILTER_VALUES.items():
        st.session_state[key] = value
    for key in ("drill_city_select", "drill_store_select"):
        st.session_state.pop(key, None)


@st.cache_data(show_spinner=False)
def cached_orders():
    from cloud_inputs import ensure_inputs
    ensure_inputs()
    return load_orders(ROOT)


@st.cache_data(show_spinner=False)
def cached_experiment_reference():
    # Validated Stage 3 aggregate outputs; no statistical analysis is rerun.
    metrics = pd.read_csv(ROOT / "experiment_metrics.csv")
    weekly = pd.read_csv(ROOT / "weekly_experiment.csv")
    return metrics, weekly


def page_styles():
    # Only component-level styles are used; Streamlit owns the global theme.
    st.markdown(
        """
        <style>
        .exec-header { padding: 2px 0 10px 0; border-bottom: 1px solid #E2E8F0; margin-bottom: 10px; }
        .exec-title { color: #172B4D; font-size: 1.55rem; font-weight: 700; line-height: 1.2; }
        .exec-subtitle { color: #526174; font-size: 0.82rem; line-height: 1.35; margin-top: 4px; }
        .kpi-card { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
                    padding: 10px 12px; min-height: 94px; box-shadow: none; }
        .kpi-label { color: #526174; font-size: 0.68rem; font-weight: 700;
                     letter-spacing: 0.035em; text-transform: uppercase; }
        .kpi-value { color: #172B4D; font-size: 1.35rem; font-weight: 700; margin-top: 5px;
                     line-height: 1.15; white-space: nowrap; }
        .kpi-value.positive { color: #147D64; }
        .kpi-value.negative { color: #B42318; }
        .kpi-note { color: #526174; font-size: 0.68rem; margin-top: 4px; line-height: 1.25; }
        .scope-note { color: #526174; font-size: 0.78rem; margin: 4px 0 10px 0; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_inr_compact(value):
    """Compact Indian currency for card totals; exact values remain available."""
    if value is None or not np.isfinite(float(value)):
        return "—"
    value = float(value)
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    if absolute >= 10_000_000:
        return f"{sign}₹{absolute / 10_000_000:.2f} Cr"
    if absolute >= 100_000:
        return f"{sign}₹{absolute / 100_000:.2f} L"
    return format_inr(value)


def format_margin(value, compact=False):
    """Margin formatter with an explicit sign for positive/negative values."""
    if value is None or not np.isfinite(float(value)):
        return "—"
    formatted = format_inr_compact(value) if compact else format_inr(value)
    if float(value) > 0:
        return "+" + formatted
    return formatted


def kpi_card(label, value, note="", tone="", tooltip=""):
    tooltip_attr = f' title="{html.escape(str(tooltip), quote=True)}"' if tooltip else ""
    return (
        f'<div class="kpi-card"{tooltip_attr}><div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value {tone}">{html.escape(str(value))}</div>'
        f'<div class="kpi-note">{html.escape(str(note))}</div></div>'
    )


def render_kpi_cards(frame):
    m = metric_summary(frame)
    has_orders = m["orders"] > 0
    margin_value = m["primary_margin_per_order"]
    margin_tone = ""
    if margin_value is not None:
        margin_tone = "positive" if margin_value > 0 else "negative" if margin_value < 0 else ""
    cards = [
        ("Delivered orders", format_integer(m["orders"]), "Cleaned delivered orders", "", format_integer(m["orders"])),
        ("Gross GMV", format_inr_compact(m["gross_gmv"]) if has_orders else "—", "Sum of order GMV", "", format_inr(m["gross_gmv"])),
        ("AOV", format_inr(m["aov"]) if has_orders else "—", "Gross GMV ÷ orders", "", format_inr(m["aov"])),
        ("Primary margin / order", format_margin(margin_value) if has_orders else "—",
         f"Total {format_margin(m['primary_margin'], compact=True)}" if has_orders else "Primary margin ÷ orders",
         margin_tone, format_margin(margin_value)),
        ("Repeat rate", format_percent(m["repeat_rate"] * 100) if m["repeat_rate"] is not None else "—",
         f"{m['repeat_customers']:,} / {m['customers_with_orders']:,} customers", "",
         format_percent(m["repeat_rate"] * 100, 6) if m["repeat_rate"] is not None else "—"),
        ("On-time", format_percent(m["on_time_rate"] * 100) if m["on_time_rate"] is not None else "—",
         f"{m['on_time_orders']:,} / {m['orders']:,} orders", "",
         format_percent(m["on_time_rate"] * 100, 6) if m["on_time_rate"] is not None else "—"),
    ]
    for start in (0, 3):
        columns = st.columns(3)
        for column, card in zip(columns, cards[start:start + 3]):
            column.markdown(kpi_card(*card), unsafe_allow_html=True)
    return m


def render_kpi_detail(m):
    if m["orders"] == 0:
        return
    rows = [
        {"Metric": "Delivered orders", "Exact value": format_integer(m["orders"]), "Calculation": "Filtered delivered order rows"},
        {"Metric": "Gross GMV", "Exact value": format_inr(m["gross_gmv"]), "Calculation": "Sum of filtered order GMV"},
        {"Metric": "AOV", "Exact value": format_inr(m["aov"]), "Calculation": "Gross GMV ÷ delivered orders"},
        {"Metric": "Primary margin / order", "Exact value": format_margin(m["primary_margin_per_order"]),
         "Calculation": f"Total {format_margin(m['primary_margin'])} ÷ {m['orders']:,} orders"},
        {"Metric": "Repeat rate", "Exact value": format_percent(m["repeat_rate"] * 100, 6),
         "Calculation": f"{m['repeat_customers']:,} repeat customers ÷ {m['customers_with_orders']:,} customers with orders"},
        {"Metric": "On-time", "Exact value": format_percent(m["on_time_rate"] * 100, 6),
         "Calculation": f"{m['on_time_orders']:,} on-time orders ÷ {m['orders']:,} orders"},
    ]
    with st.expander("Exact KPI values and calculation detail"):
        st.dataframe(pd.DataFrame(rows), hide_index=True)


def chart_layout(fig, title, height=300):
    axis_font = {"color": TEXT, "size": 11}
    fig.update_layout(
        template="plotly_white",
        title={"text": title, "x": 0.02, "xanchor": "left", "font": {"size": 15, "color": NAVY}},
        font={"family": "Arial, Helvetica, sans-serif", "color": TEXT, "size": 11},
        paper_bgcolor=WHITE,
        plot_bgcolor=WHITE,
        height=height,
        margin={"l": 48, "r": 22, "t": 58, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1.12, "font": {"color": TEXT, "size": 10}},
        hoverlabel={"bgcolor": WHITE, "font": {"color": TEXT, "size": 11}},
    )
    fig.update_xaxes(showgrid=False, zeroline=False, tickfont=axis_font, title_font=axis_font)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#CBD5E1", tickfont=axis_font, title_font=axis_font)
    return fig


def show_chart(fig):
    # Explicitly disable Streamlit's chart theme; Plotly's white template owns styling.
    st.plotly_chart(fig, config=PLOT_CONFIG, theme=None)


def add_hover_labels(data):
    data = data.copy()
    data["gmv_label"] = data["gross_gmv"].map(format_inr)
    data["margin_label"] = data["primary_margin"].map(format_margin)
    data["margin_order_label"] = data["primary_margin_per_order"].map(format_margin)
    return data


def render_weekly_charts(frame):
    data = grouped_metrics(frame, "week").sort_values("week")
    if data.empty:
        st.info("No weekly trends are available for this selection.")
        return
    data = add_hover_labels(data)
    order_col, margin_col = st.columns(2)
    with order_col:
        fig = go.Figure(go.Bar(
            x=data["week"], y=data["orders"], marker_color=BLUE,
            customdata=data[["gmv_label", "margin_label"]].values,
            hovertemplate="Week %{x}<br>Orders %{y:,}<br>Gross GMV %{customdata[0]}<br>Total margin %{customdata[1]}<extra></extra>",
        ))
        fig.update_xaxes(title_text="Launch week", tickmode="array", tickvals=data["week"],
                         ticktext=[f"W{int(week)}" for week in data["week"]])
        fig.update_yaxes(title_text="Delivered orders")
        show_chart(chart_layout(fig, "Weekly delivered orders"))
    with margin_col:
        colors = [GREEN if value >= 0 else RED for value in data["primary_margin_per_order"]]
        fig = go.Figure(go.Scatter(
            x=data["week"], y=data["primary_margin_per_order"], mode="lines+markers",
            line={"color": TEAL, "width": 3}, marker={"color": colors, "size": 8},
            customdata=data[["margin_order_label", "margin_label"]].values,
            hovertemplate="Week %{x}<br>Margin/order %{customdata[0]}<br>Total margin %{customdata[1]}<extra></extra>",
        ))
        fig.update_xaxes(title_text="Launch week", tickmode="array", tickvals=data["week"],
                         ticktext=[f"W{int(week)}" for week in data["week"]])
        fig.update_yaxes(title_text="INR / order", zeroline=True)
        show_chart(chart_layout(fig, "Weekly primary margin / order"))


def render_day_night_chart(frame):
    data = grouped_metrics(frame, "night_day")
    if data.empty:
        st.info("No day/night margin comparison is available for this selection.")
        return
    data = add_hover_labels(data)
    data["label"] = data["night_day"].str.title()
    colors = [GREEN if value >= 0 else RED for value in data["primary_margin_per_order"]]
    fig = go.Figure(go.Bar(
        x=data["label"], y=data["primary_margin_per_order"], marker_color=colors,
        customdata=data[["orders", "gmv_label", "margin_label", "margin_order_label"]].values,
        hovertemplate="%{x}<br>Margin/order %{customdata[3]}<br>Orders %{customdata[0]:,}<br>Gross GMV %{customdata[1]}<br>Total margin %{customdata[2]}<extra></extra>",
    ))
    fig.update_yaxes(title_text="INR / order", zeroline=True)
    show_chart(chart_layout(fig, "Day vs night · primary margin / order"))


def render_city_chart(frame):
    data = grouped_metrics(frame, "city").sort_values("primary_margin_per_order")
    if data.empty:
        st.info("No city profitability is available for this selection.")
        return
    data = add_hover_labels(data)
    colors = [GREEN if value >= 0 else RED for value in data["primary_margin_per_order"]]
    fig = go.Figure(go.Bar(
        x=data["primary_margin_per_order"], y=data["city"], orientation="h", marker_color=colors,
        customdata=data[["orders", "gmv_label", "margin_label", "margin_order_label"]].values,
        hovertemplate="%{y}<br>Margin/order %{customdata[3]}<br>Orders %{customdata[0]:,}<br>Gross GMV %{customdata[1]}<br>Total margin %{customdata[2]}<extra></extra>",
    ))
    fig.update_xaxes(title_text="INR per order", zeroline=True, zerolinecolor="#94A3B8")
    fig.update_yaxes(title_text="")
    show_chart(chart_layout(fig, "City profitability · primary margin / order"))


def render_hourly_chart(frame, title="Hourly performance · primary margin / order"):
    data = grouped_metrics(frame, ["hour_band", "night_day"]).sort_values("hour_band")
    if data.empty:
        st.info("No hourly exploration is available for this selection. Try another hour band or day/night selection.")
        return
    data = add_hover_labels(data)
    colors = [GREEN if value >= 0 else RED for value in data["primary_margin_per_order"]]
    fig = go.Figure(go.Bar(
        x=data["hour_band"], y=data["primary_margin_per_order"], marker_color=colors,
        customdata=data[["night_day", "orders", "margin_order_label", "margin_label"]].values,
        hovertemplate="%{x} · %{customdata[0]}<br>Margin/order %{customdata[2]}<br>Orders %{customdata[1]:,}<br>Total margin %{customdata[3]}<extra></extra>",
    ))
    fig.update_xaxes(title_text="Hour band (IST)", tickangle=-45)
    fig.update_yaxes(title_text="INR / order", zeroline=True)
    show_chart(chart_layout(fig, title, height=320))


def city_totals_table(frame):
    data = grouped_metrics(frame, "city").sort_values("city")
    if data.empty:
        st.info("No city totals to display.")
        return
    display = pd.DataFrame({
        "City": data["city"],
        "Orders": data["orders"].map(format_integer),
        "Gross GMV": data["gross_gmv"].map(format_inr_compact),
        "AOV": data["aov"].map(format_inr),
        "Primary margin": data["primary_margin"].map(format_margin),
        "Margin / order": data["primary_margin_per_order"].map(format_margin),
        "On-time": (data["on_time_rate"] * 100).map(format_percent),
    })
    st.dataframe(display, hide_index=True)


def safe_selectbox(label, options, key):
    if key in st.session_state and st.session_state[key] not in options:
        st.session_state[key] = options[0]
    return st.selectbox(label, options, key=key)


def render_store_drilldown(frame):
    st.markdown("### City → store drill-down")
    st.caption("Choose a city and then a store. This additional drill-down does not change the global filters.")
    if frame.empty:
        st.info("No city or store is available because the current selection is empty.")
        return
    city_options = sorted(frame["city"].unique().tolist())
    drill_city = safe_selectbox("Drill-down city", city_options, "drill_city_select")
    city_frame = frame[frame["city"] == drill_city]
    store_options = sorted(city_frame["store_id"].unique().tolist())
    if not store_options:
        st.info("No stores match this city and filter combination.")
        return
    drill_store = safe_selectbox("Store", store_options, "drill_store_select")
    store_frame = city_frame[city_frame["store_id"] == drill_store]
    st.markdown(f'<div class="exec-title" style="font-size:1rem;margin-top:8px">{html.escape(drill_city)} · {html.escape(drill_store)}</div>', unsafe_allow_html=True)
    m = metric_summary(store_frame)
    detail = pd.DataFrame([{
        "Orders": format_integer(m["orders"]),
        "Gross GMV": format_inr_compact(m["gross_gmv"]),
        "AOV": format_inr(m["aov"]),
        "Margin / order": format_margin(m["primary_margin_per_order"]),
        "Repeat rate": format_percent(m["repeat_rate"] * 100) if m["repeat_rate"] is not None else "—",
        "On-time": format_percent(m["on_time_rate"] * 100) if m["on_time_rate"] is not None else "—",
    }])
    st.dataframe(detail, hide_index=True)
    st.caption(
        f"Exact store totals: GMV {format_inr(m['gross_gmv'])}; primary margin {format_margin(m['primary_margin'])}; "
        f"repeat {m['repeat_customers']:,}/{m['customers_with_orders']:,} customers; "
        f"on-time {m['on_time_orders']:,}/{m['orders']:,} orders."
    )
    render_hourly_chart(store_frame, title=f"{drill_store} · hourly margin / order")


def experiment_value(row, field):
    value = row[field]
    if pd.isna(value):
        return "—"
    unit = row["unit"]
    if unit == "proportion":
        if field in ("control_estimate", "treatment_estimate"):
            return f"{float(value) * 100:.6f}%"
        return f"{float(value) * 100:+.6f} pp"
    if unit == "orders_per_assigned_user":
        return f"{float(value):.6f}"
    if "margin" in row["metric"]:
        return format_margin(value)
    return format_inr(value)


def experiment_interval(row):
    return f"{experiment_value(row, 'ci95_low')} to {experiment_value(row, 'ci95_high')}"


def render_experiment_reference():
    st.markdown("## Experiment insights")
    st.markdown(
        '<div style="background:#ECFDF5;border-left:4px solid #0F766E;padding:10px 12px;border-radius:6px">'
        '<strong>Full-experiment ITT reference.</strong> These validated results are fixed and are '
        '<strong>not</strong> changed by dashboard filters. Filtered charts are descriptive comparisons, not new causal estimates.</div>',
        unsafe_allow_html=True,
    )
    try:
        metrics, weekly = cached_experiment_reference()
    except (FileNotFoundError, pd.errors.EmptyDataError) as error:
        st.warning(f"Stage 3 reference CSVs are unavailable: {error}")
        return
    if metrics.empty:
        st.info("No validated experiment reference rows are available.")
        return
    indexed = metrics.set_index("metric")
    frequency = indexed.loc["night_frequency"]
    conversion = indexed.loc["night_conversion"]
    primary = indexed.loc["primary_margin_per_assigned_user"]
    assigned = int(frequency["control_n"] + frequency["treatment_n"])
    primary_effect = float(primary["absolute_difference"])
    reference_cards = [
        ("Assigned customers", format_integer(assigned), "Full ITT population", ""),
        ("Frequency lift", f"{frequency['relative_lift_pct']:+.6f}%", "Night orders / assigned user", ""),
        ("Primary margin effect", format_margin(primary_effect), "Per assigned user · ITT",
         "positive" if primary_effect > 0 else "negative" if primary_effect < 0 else ""),
    ]
    columns = st.columns(3)
    for column, card in zip(columns, reference_cards):
        column.markdown(kpi_card(*card), unsafe_allow_html=True)

    st.markdown("#### Overall ITT estimates")
    rows = []
    for _, row in metrics.iterrows():
        relative = row["relative_lift_pct"]
        rows.append({
            "Metric": row["metric"],
            "Control": experiment_value(row, "control_estimate"),
            "Treatment": experiment_value(row, "treatment_estimate"),
            "Absolute effect [95% CI]": f"{experiment_value(row, 'absolute_difference')} [{experiment_interval(row)}]",
            "Relative lift": "—" if pd.isna(relative) else f"{relative:+.6f}%",
            "p": "—" if pd.isna(row["p_value"]) else f"{row['p_value']:.3e}",
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption(f"Conversion reference: {conversion['absolute_difference'] * 100:+.6f} pp; p={conversion['p_value']:.3e}. No new inference is run in this app.")

    weekly_reference = weekly[weekly["metric"] == "night_frequency"].sort_values("week")
    if not weekly_reference.empty:
        st.markdown("#### Treatment versus control")
        comparison_col, weekly_col = st.columns(2)
        with comparison_col:
            comparison = pd.DataFrame({
                "Group": ["Control", "Free delivery"],
                "Rate": [frequency["control_estimate"], frequency["treatment_estimate"]],
            })
            fig = go.Figure(go.Bar(
                x=comparison["Group"], y=comparison["Rate"], marker_color=[BLUE, ORANGE],
                customdata=[[frequency["absolute_difference"], frequency["relative_lift_pct"]]] * 2,
                hovertemplate="%{x}<br>%{y:.6f} orders / assigned user<br>Effect %{customdata[0]:.6f}<br>Lift %{customdata[1]:.6f}%<extra></extra>",
            ))
            fig.update_yaxes(title_text="Night orders / assigned user")
            show_chart(chart_layout(fig, "Full experiment · frequency by group", height=300))
        with weekly_col:
            fig = go.Figure()
            for field, label, color in [
                ("control_estimate", "Control", BLUE),
                ("treatment_estimate", "Free delivery", ORANGE),
            ]:
                fig.add_trace(go.Scatter(
                    x=weekly_reference["week"], y=weekly_reference[field], mode="lines+markers",
                    name=label, line={"color": color, "width": 3}, marker={"size": 7, "color": color},
                    hovertemplate="Week %{x}<br>%{y:.6f} orders / assigned user<extra></extra>",
                ))
            fig.update_xaxes(title_text="Launch week", tickmode="array", tickvals=weekly_reference["week"],
                             ticktext=[f"W{int(week)}" for week in weekly_reference["week"]])
            fig.update_yaxes(title_text="Night orders / assigned user")
            show_chart(chart_layout(fig, "Full experiment · weekly frequency", height=300))
    st.caption("Source: validated `experiment_metrics.csv` and `weekly_experiment.csv`; statistics were not rerun.")


def render_filters(domains):
    with st.container(border=True):
        st.markdown("**Filters**")
        columns = st.columns(5)
        city = columns[0].selectbox(
            "City", ["All"] + domains["cities"], key="city_filter",
            format_func=lambda value: "All cities" if value == "All" else value,
        )
        hour = columns[1].selectbox(
            "Hour band", ["All"] + domains["hour_bands"], key="hour_filter",
            format_func=lambda value: "All hours" if value == "All" else value.replace("-", "–"),
        )
        week = columns[2].selectbox(
            "Week", ["All"] + domains["weeks"], key="week_filter",
            format_func=lambda value: "All weeks" if value == "All" else week_label(value),
        )
        group = columns[3].selectbox(
            "Experiment group", ["All"] + domains["groups"], key="group_filter",
            format_func=lambda value: "All groups" if value == "All" else ("Free delivery" if value == "free_delivery" else value.title()),
        )
        day_night = columns[4].selectbox("Day / Night", ["All", "Day", "Night"], key="day_night_filter")
    return city, hour, week, group, day_night



# ---------------------------------------------------------------------------
# Stage 6C: guided deterministic "Ask the Data" conversation
# ---------------------------------------------------------------------------
CHAT_FILTER_WIDGETS = {
    "city": "chat_city_filter",
    "hour_band": "chat_hour_filter",
    "week": "chat_week_filter",
    "group": "chat_group_filter",
    "day_night": "chat_day_night_filter",
}
CHAT_WIDGET_DEFAULTS = {key: "All" for key in CHAT_FILTER_WIDGETS.values()}


@st.cache_resource(show_spinner=False)
def cached_chat_engine():
    # The engine reuses the same compact validated loader as the dashboard.
    from chat_engine import ChatEngine
    return ChatEngine(ROOT, orders=cached_orders())


def _new_chat_context():
    from chat_engine import default_context
    return default_context()


def _sync_chat_widgets(context):
    """Update chat widget state from a callback, before widgets are recreated."""
    for field, key in CHAT_FILTER_WIDGETS.items():
        value = context.get(field)
        st.session_state[key] = "All" if value is None else value


def _init_chat_state():
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "chat_context" not in st.session_state:
        st.session_state.chat_context = _new_chat_context()
    if "chat_question" not in st.session_state:
        st.session_state.chat_question = ""
    if "chat_error" not in st.session_state:
        st.session_state.chat_error = ""
    context = st.session_state.chat_context
    for field, key in CHAT_FILTER_WIDGETS.items():
        if key not in st.session_state:
            value = context.get(field)
            st.session_state[key] = "All" if value is None else value


def _chat_filter_changed():
    context = dict(st.session_state.get("chat_context") or _new_chat_context())
    for field, key in CHAT_FILTER_WIDGETS.items():
        value = st.session_state.get(key, "All")
        context[field] = ("All" if field == "day_night" else None) if value == "All" else value
    context["comparison_city"] = None
    st.session_state.chat_context = context


def _copy_dashboard_filters():
    context = dict(st.session_state.get("chat_context") or _new_chat_context())
    mapping = {
        "city": "city_filter", "hour_band": "hour_filter", "week": "week_filter",
        "group": "group_filter", "day_night": "day_night_filter",
    }
    for field, key in mapping.items():
        value = st.session_state.get(key, "All")
        context[field] = ("All" if field == "day_night" else None) if value == "All" else value
    context["comparison_city"] = None
    st.session_state.chat_context = context
    _sync_chat_widgets(context)


def _clear_chat():
    st.session_state.chat_history = []
    st.session_state.chat_context = _new_chat_context()
    st.session_state.chat_question = ""
    st.session_state.chat_error = ""
    _sync_chat_widgets(st.session_state.chat_context)


def _safe_chat_question(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        return "Unsupported request"
    lower = text.lower()
    if re.search(r"(?:/home/|/tmp/|https?://|\bselect\b|\bdrop\b|\bdelete\b|\beval\b|\bexec\b|customer_id|order_id|password|api[_ -]?key|token|\bc\d{6}\b|\bo\d{7}\b|\bprint\s*\(|__import__|subprocess|requests\.)", lower) or re.search(r"(?:^|\s)/[A-Za-z0-9_.-]+", lower):
        return "Unsupported request"
    return text.strip()


def _ask_chat(question):
    if not isinstance(question, str) or not question.strip():
        st.session_state.chat_error = "Enter a question before asking."
        return
    try:
        engine = cached_chat_engine()
        response = engine.ask(question.strip(), st.session_state.get("chat_context"))
        if not isinstance(response, dict) or "answer" not in response:
            raise ValueError("Invalid response")
    except Exception:
        # Do not expose paths, SQL, credentials, or implementation errors.
        st.session_state.chat_error = "I could not calculate that request. Please try a supported aggregate question."
        return
    st.session_state.chat_error = ""
    st.session_state.chat_context = response.get("context") or _new_chat_context()
    _sync_chat_widgets(st.session_state.chat_context)
    history = list(st.session_state.get("chat_history") or [])
    history.append({"role": "user", "content": _safe_chat_question(question)})
    history.append({"role": "assistant", "response": response})
    st.session_state.chat_history = history[-40:]
    st.session_state.chat_question = ""


def _submit_chat():
    _ask_chat(st.session_state.get("chat_question", ""))


def _suggest_chat(question):
    _ask_chat(question)


def _render_chat_chart(chart):
    if not chart:
        return
    labels = chart.get("labels") or []
    values = chart.get("values") or []
    if not labels or not values:
        return
    if chart.get("type") == "line":
        fig = go.Figure(go.Scatter(
            x=labels, y=values, mode="lines+markers", line={"color": TEAL, "width": 3},
            marker={"color": TEAL, "size": 6},
            hovertemplate="%{x}<br>Forecast orders %{y:,.0f}<extra></extra>",
        ))
    else:
        fig = go.Figure(go.Bar(
            x=labels, y=values, marker_color=TEAL,
            hovertemplate="%{x}<br>Value %{y:,.2f}<extra></extra>",
        ))
    fig.update_yaxes(title_text="Forecast orders" if chart.get("type") == "line" else "Value")
    show_chart(chart_layout(fig, chart.get("title", "Aggregate result"), height=270))


def _render_chat_response(response):
    status = response.get("status", "answer")
    if status in {"clarification", "invalid", "unsupported"}:
        st.warning(response.get("answer", "Please rephrase the request."))
        return
    st.markdown(response.get("answer", ""))
    table = response.get("table") or []
    if table:
        st.dataframe(pd.DataFrame(table), hide_index=True)
    _render_chat_chart(response.get("chart"))
    daily = response.get("daily") or []
    if daily:
        with st.expander("Daily forecast aggregates"):
            st.dataframe(pd.DataFrame(daily), hide_index=True)
            st.caption("Forecast values are not actual demand. Daily ranges, when shown, are national empirical ranges rather than calibrated city intervals.")


def render_chat_tab(domains):
    _init_chat_state()
    from chat_engine import SUGGESTED_QUESTIONS
    st.markdown(
        """
        <style>
        .chat-welcome { background:#ECFDF5; border-left:4px solid #0F766E; padding:12px 14px;
                        border-radius:8px; color:#172B4D; margin-bottom:10px; }
        .chat-welcome strong { color:#172B4D; }
        .chat-note { color:#526174; font-size:0.78rem; line-height:1.35; }
        .chat-scope { color:#172B4D; font-size:0.78rem; margin:5px 0 8px 0; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="chat-welcome"><strong>Ask the Data</strong><br>'
        'A guided deterministic analytics assistant using approved aggregate functions only. '
        'It is not an external LLM and cannot execute your SQL or Python.</div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="chat-note">Filtered results are descriptive. Full-experiment ITT findings stay separate; forecasts are not actual demand; night/day comparisons are observational.</div>', unsafe_allow_html=True)

    clear_col, apply_col = st.columns(2)
    with clear_col:
        st.button("Clear conversation", key="chat_clear", on_click=_clear_chat)
    with apply_col:
        st.button("Use dashboard filters", key="chat_apply_dashboard", on_click=_copy_dashboard_filters)

    with st.container(border=True):
        st.markdown("**Chat scope filters** · independent of the dashboard filters above")
        columns = st.columns(5)
        city = columns[0].selectbox(
            "Chat city", ["All"] + domains["cities"], key="chat_city_filter",
            on_change=_chat_filter_changed,
            format_func=lambda value: "All cities" if value == "All" else value,
        )
        hour = columns[1].selectbox(
            "Chat hour", ["All"] + domains["hour_bands"], key="chat_hour_filter",
            on_change=_chat_filter_changed,
            format_func=lambda value: "All hours" if value == "All" else value.replace("-", "–"),
        )
        week_options = ["All"] + domains["weeks"] + [9, 10, 11, 12]
        week = columns[2].selectbox(
            "Chat week", week_options, key="chat_week_filter", on_change=_chat_filter_changed,
            format_func=lambda value: "All weeks" if value == "All" else (f"Forecast W{value}" if value in {9, 10, 11, 12} else f"Week {value}"),
        )
        group = columns[3].selectbox(
            "Chat group", ["All"] + domains["groups"], key="chat_group_filter",
            on_change=_chat_filter_changed,
            format_func=lambda value: "All groups" if value == "All" else ("Free delivery" if value == "free_delivery" else str(value).title()),
        )
        day_night = columns[4].selectbox(
            "Chat day / night", ["All", "Day", "Night"], key="chat_day_night_filter",
            on_change=_chat_filter_changed,
        )
        context = st.session_state.chat_context
        scope_text = (
            f"Current chat scope: {context.get('city') or 'All cities'} · "
            f"{context.get('day_night') or 'All'} · "
            f"week {context.get('week') if context.get('week') is not None else 'All'} · "
            f"{context.get('group') or 'All groups'} · {context.get('hour_band') or 'All hours'}"
        )
        st.markdown(f'<div class="chat-scope">{html.escape(scope_text)}</div>', unsafe_allow_html=True)

    question_col, ask_col = st.columns([5, 1], vertical_alignment="bottom")
    with question_col:
        st.text_input(
            "Your question", key="chat_question",
            placeholder="e.g. How many orders in Mumbai in week 3?",
        )
    with ask_col:
        st.button("Ask", key="chat_ask", type="primary", width="stretch", on_click=_submit_chat)
    if st.session_state.chat_error:
        st.error(st.session_state.chat_error)

    st.markdown("**Suggested questions**")
    suggestion_columns = st.columns(2)
    for index, question in enumerate(SUGGESTED_QUESTIONS):
        with suggestion_columns[index % 2]:
            st.button(question, key=f"chat_suggestion_{index}", on_click=_suggest_chat, args=(question,))

    st.markdown("### Conversation")
    history = st.session_state.get("chat_history") or []
    if not history:
        st.caption("No conversation yet. Choose a suggestion or type a question above.")
    for item in history:
        if item.get("role") == "user":
            with st.chat_message("user"):
                st.markdown(html.escape(item.get("content", "")))
        else:
            with st.chat_message("assistant"):
                _render_chat_response(item.get("response") or {})
    st.caption("Source references and calculation notes are included with each answer. Only aggregate results are shown; customer and order records are never returned.")


def main():
    st.set_page_config(
        page_title="Zippto | Night Delivery Analytics",
        page_icon="🌙",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    page_styles()
    orders = cached_orders()
    domains = filter_domains(orders)
    DEFAULT_FILTER_VALUES.clear()
    DEFAULT_FILTER_VALUES.update({
        "city_filter": "All", "hour_filter": "All", "week_filter": "All",
        "group_filter": "All", "day_night_filter": "All",
    })

    header_col, reset_col = st.columns([4, 1])
    with header_col:
        st.markdown(
            '<div class="exec-header"><div class="exec-title">Zippto | Night Delivery Analytics</div>'
            '<div class="exec-subtitle">Reporting period: 28 Sep–22 Nov 2026 · since launch · IST hour bands</div></div>',
            unsafe_allow_html=True,
        )
    with reset_col:
        st.button("Reset filters", on_click=reset_filters)
    city, hour, week, group, day_night = render_filters(domains)
    scope_group = "All" if group == "All" else ("Free delivery" if group == "free_delivery" else str(group).title())
    scope = (
        f"Scope: {city} · {hour.replace('-', '–')} · "
        f"{'All weeks' if week == 'All' else 'Week ' + str(week)} · {scope_group} · Day/Night: {day_night}"
    )
    st.markdown(f'<div class="scope-note">{html.escape(scope)} · All = no restriction; conflicting selections show an empty state.</div>', unsafe_allow_html=True)

    filtered = apply_filters(
        orders,
        cities=None if city == "All" else [city],
        hour_bands=None if hour == "All" else [hour],
        weeks=None if week == "All" else [week],
        groups=None if group == "All" else [group],
        day_night=day_night,
    )
    if filtered.empty:
        st.warning("No delivered orders match the selected filters. Reset filters or choose a different combination.")
    else:
        st.caption(f"Current selection: {len(filtered):,} delivered orders. Ratios use filtered totals; percentages are never averaged.")

    overview_tab, economics_tab, experiment_tab, chat_tab = st.tabs([
        "Executive overview", "Unit economics", "Experiment insights", "Ask the Data",
    ])
    with overview_tab:
        st.subheader("Executive overview")
        summary = render_kpi_cards(filtered)
        render_kpi_detail(summary)
        st.caption("Repeat rate = customers with ≥2 orders ÷ customers with ≥1 order in the filtered selection. On-time and AOV use order totals.")
        render_weekly_charts(filtered)

    with economics_tab:
        st.subheader("Unit economics")
        day_col, city_col = st.columns(2)
        with day_col:
            render_day_night_chart(filtered)
        with city_col:
            render_city_chart(filtered)
        with st.expander("View city totals"):
            city_totals_table(filtered)
        st.markdown("### Hourly exploration")
        st.caption("Day/Night and hour-band filters determine the hours shown. Zero-denominator groups are not plotted as ratios.")
        render_hourly_chart(filtered)
        render_store_drilldown(filtered)

    with experiment_tab:
        render_experiment_reference()

    with chat_tab:
        render_chat_tab(domains)


if __name__ == "__main__":
    main()
