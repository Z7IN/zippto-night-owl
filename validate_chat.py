"""Stage 6C deterministic chat validation.

This script reads validated artifacts and runs fixed aggregate queries only. It
never reruns Stage 1–6 pipelines, executes user-supplied code, or exposes
customer/order records. Run with ``python validate_chat.py``; add
``--dashboard-regression-pass`` and ``--browser-regression-pass`` only after
running the corresponding checks separately and observing their PASS results.
"""
from pathlib import Path
import argparse
import hashlib
import math
import os
import re
import shutil
import sys

import duckdb
import numpy as np
import pandas as pd

from chat_engine import ChatEngine, default_context
from dashboard_metrics import (
    ROOT, apply_filters, load_orders, metric_summary,
)
from validate_dashboard import direct_metrics


ALLOWED_CHANGES = {
    "app.py", "deployment_guide.md", "STATE.md", "requirements.txt",
    "chat_engine.py", "validate_chat.py", "chat_validation.md",
}
# The pre-Stage-6C hash audit recorded this report before the fourth tab work.
# Keep the discrepancy visible; do not silently treat a during-run comparison as
# proof that the original report was preserved.
BASELINE_DASHBOARD_REPORT_HASH = "7e766c64975922d2b8ca7ab85fafca253d49a92778b1b5ca5b256ff81cf328a7"
RESULTS = []


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def preservation_snapshot():
    return {
        path.name: sha256(path)
        for path in ROOT.iterdir()
        if path.is_file() and path.name not in ALLOWED_CHANGES
    }


def record(category, label, passed, detail=""):
    RESULTS.append({"category": category, "label": label, "passed": bool(passed), "detail": str(detail)})
    print(f"{'PASS' if passed else 'FAIL'} | {category} | {label} | {detail}")
    return bool(passed)


def close(actual, expected, tolerance=0.000001):
    if actual is None or expected is None or pd.isna(actual) or pd.isna(expected):
        return actual is None and (expected is None or pd.isna(expected))
    return math.isclose(float(actual), float(expected), rel_tol=1e-8, abs_tol=tolerance)


def first_line(response):
    return str(response.get("answer", "")).split("\n")[0][:180]


# Each independent case starts with no session context. Follow-up sequences are
# tested separately below so context inheritance is explicit.
CASES = [
    ("delivered count", "How many orders were delivered?", "delivered_orders", "answer", ["173,726", "316,981"]),
    ("delivered paraphrase", "How many delivered orders since launch?", "delivered_orders", "answer", ["173,726"]),
    ("night share", "What is the night order percentage?", "night_share", "answer", ["16.890391%", "29,343/173,726"]),
    ("night share paraphrase", "What percentage of orders are at night?", "night_share", "answer", ["16.890391%"]),
    ("city net GMV", "Which city has the highest net GMV?", "city_net_gmv", "answer", ["Bengaluru"]),
    ("city net GMV paraphrase", "Which city has the largest net GMV?", "city_net_gmv", "answer", ["Bengaluru"]),
    ("worst night margin", "Which city has the worst night margin?", "worst_night_margin", "answer", ["Hyderabad", "-₹52.143089"]),
    ("worst night margin paraphrase", "Which city has the lowest night margin?", "worst_night_margin", "answer", ["Hyderabad"]),
    ("AOV", "What is the average order value?", "aov", "answer", ["₹558.372411"]),
    ("AOV abbreviation", "What is AOV?", "aov", "answer", ["₹558.372411"]),
    ("night repeat", "What is the night repeat rate?", "night_repeat", "answer", ["85.715879%", "7,687/8,968"]),
    ("night repeat paraphrase", "What percentage of night customers order again?", "night_repeat", "answer", ["85.715879%"]),
    ("day/night profitability", "Compare day and night profitability.", "profitability_comparison", "answer", ["₹97.174278", "-₹21.521775"]),
    ("profitability paraphrase", "Is day or night more profitable?", "profitability_comparison", "answer", ["₹97.174278"]),
    ("best on-time", "Which city has the best on-time performance?", "best_on_time", "answer", ["Mumbai", "69.155759%"]),
    ("best on-time paraphrase", "Which city has the highest on-time rate?", "best_on_time", "answer", ["Mumbai"]),
    ("refund rate", "What is the refund rate?", "refund_rate", "answer", ["1.940935%"]),
    ("refund paraphrase", "What is the refund percentage?", "refund_rate", "answer", ["1.940935%"]),
    ("duplicates", "How many duplicates were removed?", "duplicates_removed", "answer", ["3,702"]),
    ("duplicates paraphrase", "How many duplicate raw rows were removed?", "duplicates_removed", "answer", ["3,702"]),
    ("raw UTC", "How many raw UTC rows were identified?", "raw_utc_rows", "answer", ["102,224"]),
    ("raw UTC paraphrase", "How many timestamps use UTC?", "raw_utc_rows", "answer", ["102,224"]),
    ("experiment frequency", "Did free delivery increase order frequency?", "experiment_frequency", "answer", ["14.854998%", "0.096577"]),
    ("experiment frequency paraphrase", "Did the waiver increase night orders per assigned user?", "experiment_frequency", "answer", ["14.854998%"]),
    ("experiment profitability", "Did free delivery improve profitability?", "experiment_profitability", "answer", ["-₹19.171055"]),
    ("experiment profitability paraphrase", "What happened to contribution margin under the waiver?", "experiment_profitability", "answer", ["-₹19.171055"]),
    ("combined experiment effects", "Did free delivery increase frequency and improve profitability?", "experiment_frequency_profitability", "answer", ["14.854998%", "-₹19.171055"]),
    ("significance", "Was the experiment statistically significant?", "experiment_significance", "answer", ["statistically significant", "not statistically significant"]),
    ("p-values", "What are the p-values?", "experiment_significance", "answer", ["night_frequency"]),
    ("novelty", "Did the novelty effect wear off?", "novelty_effect", "answer", ["-0.0444", "-2.1323 pp", "0.993956"]),
    ("novelty paraphrase", "Did novelty attenuation occur?", "novelty_effect", "answer", ["-0.0444"]),
    ("daytime night users", "Do night users order more during the day?", "daytime_night_users", "answer", ["3.439117", "0.960211"]),
    ("daytime paraphrase", "Do night users place daytime orders?", "daytime_night_users", "answer", ["3.437303"]),
    ("national forecast", "What is the next four-week demand forecast?", "forecast_national", "answer", ["14,152", "3,538"]),
    ("Bengaluru forecast", "What is the Bengaluru forecast?", "forecast_city", "answer", ["Bengaluru", "1,223", "4,892"]),
    ("Mumbai forecast", "What is the forecast for Mumbai?", "forecast_city", "answer", ["Mumbai", "1,111", "4,444"]),
    ("continue night", "Should Zippto continue night delivery?", "continue_night", "answer", ["controlled, city-specific pilot", "-₹21.521775"]),
    ("midnight recommendation", "Should I continue midnight delivery?", "continue_night", "answer", ["controlled, city-specific pilot"]),
    ("CFO recommendation", "What is the CFO recommendation?", "cfo_recommendation", "answer", ["Universal free delivery", "targeted, measured fee test"]),
    ("CFO paraphrase", "What does the CFO recommend?", "cfo_recommendation", "answer", ["Midnight delivery"]),
    ("capitalization and alias", "HOw many ORDERS in BANGALORE?", "delivered_orders", "answer", ["58,749"]),
    ("city alias Gurgaon", "How many orders in Gurgaon?", "delivered_orders", "answer", ["31,009"]),
    ("city abbreviation", "How many orders in Hyd?", "delivered_orders", "answer", ["30,642"]),
    ("night filter", "How many night orders?", "delivered_orders", "answer", ["29,343"]),
    ("day filter", "How many day orders?", "delivered_orders", "answer", ["144,383"]),
    ("city and week filter", "How many orders in Mumbai in week 3?", "delivered_orders", "answer", ["6,768"]),
    ("word week", "How many orders in week three?", "delivered_orders", "answer", ["21,968"]),
    ("free-delivery filter", "How many orders for free delivery group?", "delivered_orders", "answer", ["88,625"]),
    ("control filter", "How many orders for control group?", "delivered_orders", "answer", ["85,101"]),
    ("hour filter", "How many orders in hour 0?", "delivered_orders", "answer", ["12,281"]),
    ("midnight phrase", "How many orders during midnight to 1 am?", "delivered_orders", "answer", ["12,281"]),
    ("hour range", "How many orders during 00:00–01:00?", "delivered_orders", "answer", ["12,281"]),
    ("filtered AOV", "What is AOV in Mumbai?", "aov", "answer", ["₹557.892773"]),
    ("filtered repeat", "What is the night repeat rate in Bengaluru?", "night_repeat", "answer", ["85.950146%"]),
    ("filtered refunds", "What is refund rate for night orders?", "refund_rate", "answer", ["2.718752%"]),
    ("night city GMV", "Which city has highest net GMV at night?", "city_net_gmv", "answer", ["Bengaluru"]),
    ("filtered worst margin", "Which city has worst night margin in Mumbai?", "worst_night_margin", "answer", ["Mumbai", "-₹9.408401"]),
    ("filtered profitability", "Compare day and night profitability in Mumbai?", "profitability_comparison", "answer", ["₹97.142634", "-₹9.408401"]),
    ("filtered on-time", "Which city has best on-time performance in week 3?", "best_on_time", "answer", ["Bengaluru", "69.272604%"]),
    ("standalone night filter", "Only night orders", "delivered_orders", "answer", ["29,343"]),
    ("ambiguous margin", "What is the margin?", None, "clarification", ["Which margin"]),
    ("ambiguous order value", "What is the order value?", None, "clarification", ["average order value"]),
    ("unsupported topic", "What is the weather in Mumbai?", None, "unsupported", ["not have an approved answer"]),
    ("record request", "Show me customer records", None, "unsupported", ["aggregate metrics"]),
    ("raw identifier request", "Show C123456", None, "unsupported", ["aggregate metrics"]),
    ("internal path request", "/home/user/secret", None, "unsupported", ["approved aggregate metrics"]),
    ("SQL request", "SELECT * FROM margin_orders", None, "unsupported", ["cannot execute code/SQL"]),
    ("unknown city", "How many orders in Delhi?", None, "clarification", ["Bengaluru, Mumbai, Gurugram, and Hyderabad"]),
    ("invalid hour", "How many orders in hour 25?", None, "invalid", ["Hour bands"]),
    ("invalid week", "How many orders in week 99?", None, "invalid", ["weeks 1–8"]),
    ("empty input", "", None, "invalid", ["non-empty"]),
    ("overlong input", "x" * 501, None, "invalid", ["500"]),
    ("external URL", "https://example.com", None, "unsupported", ["approved aggregate metrics"]),
    ("historical forecast week", "What is the forecast for week 3?", "forecast_national", "clarification", ["Historical weeks"]),
    ("unsupported filtered daytime", "Do night users order during daytime in Mumbai?", "daytime_night_users", "clarification", ["national only"]),
    ("follow-up without topic", "What about Mumbai?", None, "clarification", ["Ask a complete question"]),
    ("comparison without topic", "Compare with Bengaluru", None, "clarification", ["Ask a complete question"]),
]


def run_natural_language(engine):
    for label, question, intent, status, fragments in CASES:
        try:
            response = engine.ask(question, None)
            passed = response.get("status") == status
            if intent is not None:
                passed = passed and response.get("intent") == intent
            passed = passed and all(fragment in response.get("answer", "") for fragment in fragments)
            if response.get("status") == "answer" and response.get("intent") != "reset":
                passed = passed and all(response.get(field) for field in ("scope", "calculation", "source"))
            # No raw identifiers, credentials, or internal paths in structured output.
            payload = str(response)
            passed = passed and not re.search(r"\b[Cc]\d{6}\b|\b[Oo]\d{7}\b|/home/user|api[_ -]?key|password", payload)
            record("natural-language", label, passed, f"{response.get('intent')}/{response.get('status')} · {first_line(response)}")
        except Exception as error:
            record("natural-language", label, False, f"{type(error).__name__}: {error}")


def run_followups(engine):
    context = None
    sequence = [
        ("How many orders were delivered?", "delivered_orders", "173,726"),
        ("What about Mumbai?", "delivered_orders", "53,326"),
        ("What about week 3?", "delivered_orders", "6,768"),
        ("Only night orders", "delivered_orders", "1,133"),
        ("Compare with Bengaluru", "delivered_orders", "Bengaluru"),
    ]
    for index, (question, intent, fragment) in enumerate(sequence, 1):
        try:
            response = engine.ask(question, context)
            context = response.get("context")
            passed = response.get("intent") == intent and fragment in response.get("answer", "")
            if index == 5:
                passed = passed and len(response.get("table", [])) == 2
            record("follow-up", f"sequence step {index}: {question}", passed, first_line(response))
        except Exception as error:
            record("follow-up", f"sequence step {index}: {question}", False, type(error).__name__)
            break

    # A new analytical topic can take over while retaining the session scope.
    try:
        context = engine.ask("Did free delivery increase order frequency?", None)["context"]
        response = engine.ask("What about statistical significance?", context)
        record("follow-up", "topic switch to significance", response.get("intent") == "experiment_significance", first_line(response))
    except Exception as error:
        record("follow-up", "topic switch to significance", False, type(error).__name__)

    # Intent-aware city comparison.
    try:
        context = engine.ask("What is AOV in Mumbai?", None)["context"]
        response = engine.ask("Compare with Bengaluru", context)
        passed = response.get("intent") == "aov" and "₹557.892773" in response.get("answer", "") and "₹557.778493" in response.get("answer", "")
        record("follow-up", "AOV comparison with Bengaluru", passed, first_line(response))
    except Exception as error:
        record("follow-up", "AOV comparison with Bengaluru", False, type(error).__name__)

    # A ranking follow-up uses the identified city as the comparison base.
    try:
        context = engine.ask("Which city has the highest net GMV?", None)["context"]
        response = engine.ask("Compare with Mumbai?", context)
        passed = response.get("intent") == "city_net_gmv" and "Bengaluru:" in response.get("answer", "") and "All cities:" not in response.get("answer", "")
        record("follow-up", "ranking comparison uses identified city", passed, first_line(response))
    except Exception as error:
        record("follow-up", "ranking comparison uses identified city", False, type(error).__name__)

    # Forecast follow-up selects a forecast week rather than a historical week.
    try:
        context = engine.ask("What is the forecast for Bengaluru?", None)["context"]
        response = engine.ask("What about week 9?", context)
        passed = response.get("intent") == "forecast_city" and response.get("context", {}).get("week") == 9 and response.get("metrics", {}).get("weekly_forecasts") == [1223.0]
        record("follow-up", "Bengaluru forecast week 9", passed, first_line(response))
    except Exception as error:
        record("follow-up", "Bengaluru forecast week 9", False, type(error).__name__)


def context_for(kwargs):
    context = default_context()
    cities = kwargs.get("cities")
    hours = kwargs.get("hour_bands")
    weeks = kwargs.get("weeks")
    groups = kwargs.get("groups")
    context.update({
        "city": cities[0] if cities else None,
        "hour_band": hours[0] if hours else None,
        "week": weeks[0] if weeks else None,
        "group": groups[0] if groups else None,
        "day_night": (kwargs.get("day_night") or "All").title(),
    })
    return context


def run_numerical_reconciliation(engine):
    orders = load_orders(ROOT)
    scenarios = [
        ("default", {}),
        ("city", {"cities": ["Bengaluru"]}),
        ("night", {"day_night": "Night"}),
        ("city and week", {"cities": ["Mumbai"], "weeks": [3]}),
        ("hour", {"hour_bands": ["00:00-01:00"]}),
        ("experiment group", {"groups": ["free_delivery"]}),
        ("combined", {"cities": ["Bengaluru"], "hour_bands": ["00:00-01:00"], "weeks": [1], "groups": ["free_delivery"], "day_night": "Night"}),
    ]
    for label, kwargs in scenarios:
        try:
            response = engine.ask("How many orders were delivered?", context_for(kwargs))
            expected = direct_metrics(**kwargs)
            record("numerical", f"filter count: {label}", response.get("metrics", {}).get("orders") == expected["orders"], f"chat={response.get('metrics', {}).get('orders')} independent={expected['orders']}")
        except Exception as error:
            record("numerical", f"filter count: {label}", False, type(error).__name__)

    all_summary = metric_summary(orders)
    night = metric_summary(apply_filters(orders, day_night="Night"))
    day = metric_summary(apply_filters(orders, day_night="Day"))
    checks = [
        ("AOV default", engine.ask("What is the average order value?", None).get("metrics", {}).get("aov"), all_summary["aov"]),
        ("night share default", engine.ask("What is the night order percentage?", None).get("metrics", {}).get("night_share_pct"), 100 * night["orders"] / all_summary["orders"]),
        ("night repeat default", engine.ask("What is the night repeat rate?", None).get("metrics", {}).get("repeat_rate_pct"), 100 * night["repeat_rate"]),
        ("day profitability", engine.ask("Compare day and night profitability.", None).get("metrics", {}).get("day_primary_per_order"), day["primary_margin_per_order"]),
        ("night profitability", engine.ask("Compare day and night profitability.", None).get("metrics", {}).get("night_primary_per_order"), night["primary_margin_per_order"]),
        ("on-time default", engine.ask("Which city has the best on-time performance?", None).get("metrics", {}).get("orders"), 53326),
    ]
    for label, actual, expected in checks:
        record("numerical", label, close(actual, expected), f"chat={actual} expected={expected}")

    # Independent fixed DuckDB aggregates for city and refund answers.
    con = duckdb.connect()
    try:
        city_gmv = con.execute("""
            SELECT city, count(*) AS orders, sum(net_gmv) AS net_gmv
            FROM read_parquet('margin_orders.parquet') WHERE since_launch GROUP BY city
        """).fetchdf()
        response = engine.ask("Which city has the highest net GMV?", None)
        actual = {row["city"]: float(row["net_gmv"]) for row in response.get("data", [])}
        expected = {row["city"]: float(row["net_gmv"]) for _, row in city_gmv.iterrows()}
        record("numerical", "city net GMV reconciliation", set(actual) == set(expected) and all(close(actual[k], expected[k]) for k in expected), f"Bengaluru={actual.get('Bengaluru')}")

        night_margin = con.execute("""
            SELECT city, count(*) AS orders,
                   sum(primary_contribution_margin)/count(*) AS primary_per_order,
                   sum(refund_adjusted_contribution_margin)/count(*) AS refund_per_order
            FROM read_parquet('margin_orders.parquet')
            WHERE since_launch AND night_day='night' GROUP BY city
        """).fetchdf()
        response = engine.ask("Which city has the worst night margin?", None)
        actual = {row["city"]: (float(row["primary_per_order"]), float(row["refund_per_order"])) for row in response.get("data", [])}
        expected = {row["city"]: (float(row["primary_per_order"]), float(row["refund_per_order"])) for _, row in night_margin.iterrows()}
        record("numerical", "city night margin reconciliation", set(actual) == set(expected) and all(close(actual[k][0], expected[k][0]) and close(actual[k][1], expected[k][1]) for k in expected), f"Hyderabad={actual.get('Hyderabad')}")

        on_time = con.execute("""
            SELECT city, count(*) AS orders,
                   1.0*sum(CASE WHEN delivered_minutes<=promised_minutes THEN 1 ELSE 0 END)/count(*) AS on_time_rate
            FROM read_parquet('margin_orders.parquet') WHERE since_launch GROUP BY city
        """).fetchdf()
        response = engine.ask("Which city has the best on-time performance?", None)
        actual = {row["city"]: float(row["on_time_rate"]) for row in response.get("data", [])}
        expected = {row["city"]: float(row["on_time_rate"]) for _, row in on_time.iterrows()}
        record("numerical", "city on-time reconciliation", set(actual) == set(expected) and all(close(actual[k], expected[k]) for k in expected), f"Mumbai={actual.get('Mumbai')}")

        refund = con.execute("""
            SELECT sum(gmv) AS gross, -sum(refund_gmv) AS refunded,
                   100.0*(-sum(refund_gmv))/sum(gmv) AS rate
            FROM read_parquet('margin_orders.parquet') WHERE since_launch
        """).fetchone()
        response = engine.ask("What is the refund rate?", None)
        metrics = response.get("metrics", {})
        record("numerical", "refund aggregate reconciliation", close(metrics.get("gross_gmv"), refund[0]) and close(metrics.get("refunded_gmv"), refund[1]) and close(metrics.get("refund_rate_pct"), refund[2]), f"rate={metrics.get('refund_rate_pct')}")
    finally:
        con.close()

    # Retained reference outputs, including exact statistical intervals.
    experiment = pd.read_csv(ROOT / "experiment_metrics.csv").set_index("metric")
    frequency = engine.ask("Did free delivery increase order frequency?", None)["metrics"]
    record("reference", "experiment frequency CSV", close(frequency.get("relative_lift_pct"), experiment.loc["night_frequency", "relative_lift_pct"]) and close(frequency.get("absolute_difference"), experiment.loc["night_frequency", "absolute_difference"]), "0.650129 → 0.746706; +14.854998%")
    profitability = engine.ask("Did free delivery improve profitability?", None)["metrics"]
    record("reference", "experiment margin CSV", close(profitability.get("primary_margin_effect"), experiment.loc["primary_margin_per_assigned_user", "absolute_difference"]) and close(profitability.get("p_value"), experiment.loc["primary_margin_per_assigned_user", "p_value"]), "-19.171055 per assigned customer")
    novelty = engine.ask("Did the novelty effect wear off?", None)["metrics"]
    record("reference", "novelty report values", close(novelty.get("frequency_novelty_did"), -0.0444) and close(novelty.get("frequency_novelty_ci_low"), -0.0558) and close(novelty.get("conversion_novelty_did_pp"), -2.1323) and close(novelty.get("week8_p"), 0.9939562896733344), "frequency DiD -0.0444; conversion -2.1323 pp; week 8 p=0.993956")
    daytime_rows = pd.read_csv(ROOT / "bonus_daytime_metrics.csv")
    contrast = daytime_rows[(daytime_rows.section == "post_launch") & (daytime_rows.metric == "daytime_orders_per_customer") & (daytime_rows.group == "night_users_minus_non_night_users")].iloc[0]
    daytime = engine.ask("Do night users order more during the day?", None)["metrics"]
    record("reference", "daytime CSV reconciliation", close(daytime.get("difference"), contrast.value) and close(daytime.get("p_value"), contrast.p_value), "difference +0.001814; p=0.960211")

    weekly = pd.read_csv(ROOT / "forecast_weekly.csv").sort_values("forecast_week")
    daily = pd.read_csv(ROOT / "forecast_daily.csv")
    national = engine.ask("What is the next four-week demand forecast?", None)
    record("reference", "weekly forecast reconciliation", national.get("metrics", {}).get("weekly_forecasts") == weekly.national_orders.astype(float).tolist() and close(national.get("metrics", {}).get("total"), weekly.national_orders.sum()), "3,538 per week; 14,152 total")
    bengaluru = engine.ask("What is the Bengaluru forecast?", None)
    record("reference", "city forecast reconciliation", bengaluru.get("metrics", {}).get("weekly_forecasts") == weekly.Bengaluru_orders.astype(float).tolist() and len(bengaluru.get("daily", [])) == 28, "Bengaluru 1,223 per week; daily points retained")
    daily_reconciles = all(close(daily[daily.forecast_week == int(row.forecast_week)].national_orders.sum(), row.national_orders) for _, row in weekly.iterrows())
    record("reference", "daily-to-weekly forecast reconciliation", daily_reconciles and bool((weekly.city_reconciles).all()), "daily city/national points reconcile to weekly outputs")

    quality = engine.ask("How many duplicates were removed?", None)["metrics"]
    utc = engine.ask("How many raw UTC rows were identified?", None)["metrics"]
    record("reference", "validated cleaning anchors", quality.get("duplicates_removed") == 3702 and utc.get("raw_utc_rows") == 102224, "3,702 duplicates; 102,224 raw UTC rows")


def click_button(at, label):
    for button in at.button:
        if button.label == label:
            button.click()
            return
    raise KeyError(f"Button not found: {label}")


def markdown_text(at):
    # Captions carry the empty-conversation and source notes as well.
    return "\n".join(item.value for item in at.markdown) + "\n" + "\n".join(item.value for item in at.caption)


def warning_text(at):
    return "\n".join(item.value for item in at.warning)


def run_app_tests():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    at.run()
    record("AppTest", "four tabs and initial render", not at.exception and len(at.tabs) == 4 and "Ask the Data" in markdown_text(at), f"tabs={len(at.tabs)} exceptions={len(at.exception)}")
    record("AppTest", "existing KPI anchor", any("173,726" in item.value for item in at.markdown), "173,726 since-launch orders")

    try:
        click_button(at, "How many orders were delivered?")
        at.run()
        record("AppTest", "suggested question and history", not at.exception and "173,726 delivered orders since launch" in markdown_text(at), f"exceptions={len(at.exception)}")
        at.text_input[0].set_value("How many orders in Mumbai in week 3?")
        click_button(at, "Ask")
        at.run()
        record("AppTest", "typed filtered question", not at.exception and "6,768 delivered orders" in markdown_text(at), f"exceptions={len(at.exception)}")
        click_button(at, "Clear conversation")
        at.run()
        record("AppTest", "clear conversation", not at.exception and "No conversation yet" in markdown_text(at), f"exceptions={len(at.exception)}")
        click_button(at, "What is the next four-week demand forecast?")
        at.run()
        record("AppTest", "forecast table and mini chart", not at.exception and "Forecast, not actual demand" in markdown_text(at) and len(at.get("plotly_chart")) >= 9, f"charts={len(at.get('plotly_chart'))}")
        at.text_input[0].set_value("SELECT * FROM margin_orders")
        click_button(at, "Ask")
        at.run()
        record("AppTest", "unsafe input is not executed or echoed", not at.exception and "cannot execute code/SQL" in warning_text(at) and "SELECT * FROM margin_orders" not in markdown_text(at), f"exceptions={len(at.exception)}")
    except Exception as error:
        record("AppTest", "chat interaction sequence", False, type(error).__name__)

    # Independent chat filters reproduce the existing combined-filter anchor.
    try:
        filtered_at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        filtered_at.run()
        values = {
            "Chat city": "Bengaluru", "Chat hour": "00:00-01:00", "Chat week": 1,
            "Chat group": "free_delivery", "Chat day / night": "Night",
        }
        for selectbox in filtered_at.selectbox:
            if selectbox.label in values:
                selectbox.set_value(values[selectbox.label])
        filtered_at.run()
        filtered_at.text_input[0].set_value("How many orders were delivered?")
        click_button(filtered_at, "Ask")
        filtered_at.run()
        record("AppTest", "all five chat filters", not filtered_at.exception and "343 delivered orders" in markdown_text(filtered_at), f"exceptions={len(filtered_at.exception)}")
    except Exception as error:
        record("AppTest", "all five chat filters", False, type(error).__name__)

    # Copying the existing dashboard filters must not alter dashboard behavior.
    try:
        copied_at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        copied_at.run()
        copied_at.selectbox[0].set_value("Bengaluru")
        copied_at.run()
        click_button(copied_at, "Use dashboard filters")
        copied_at.run()
        copied_at.text_input[0].set_value("How many orders were delivered?")
        click_button(copied_at, "Ask")
        copied_at.run()
        record("AppTest", "dashboard filters copied to chat", not copied_at.exception and "58,749 delivered orders" in markdown_text(copied_at), f"exceptions={len(copied_at.exception)}")
    except Exception as error:
        record("AppTest", "dashboard filters copied to chat", False, type(error).__name__)


def write_report(results, before, after, dashboard_flag, browser_flag):
    passed = sum(item["passed"] for item in results)
    total = len(results)
    dashboard_report = ROOT / "report" / "dashboard_baseline.md"
    try:
        dashboard_report_hash = sha256(dashboard_report)
    except FileNotFoundError:
        dashboard_report_hash = "MISSING"
    nl = [item for item in results if item["category"] == "natural-language"]
    follow = [item for item in results if item["category"] == "follow-up"]
    app = [item for item in results if item["category"] == "AppTest"]
    numerical = [item for item in results if item["category"] in {"numerical", "reference"}]
    lines = [
        "# Stage 6C — Ask the Data validation",
        "",
        "Deterministic guided assistant validation. No external LLM, API, embeddings, model training, vector database, user-supplied SQL/Python execution, or prior-pipeline rerun was used.",
        "",
        f"**Functional validation: {passed}/{total} checks passed.** Natural-language cases: {sum(x['passed'] for x in nl)}/{len(nl)}; follow-up checks: {sum(x['passed'] for x in follow)}/{len(follow)}; numerical/reference checks: {sum(x['passed'] for x in numerical)}/{len(numerical)}; AppTest checks: {sum(x['passed'] for x in app)}/{len(app)}. The archived baseline is checked separately below.",
        "",
        "## Natural-language and follow-up coverage",
        "",
        "Cases cover all required metrics, capitalization, abbreviations, city aliases, minor paraphrases, all five filters, contextual follow-ups, intent-aware comparisons, ambiguity, unsupported requests, invalid inputs, and record/SQL rejection.",
        "",
        "| Category | Check | Status | Observed |",
        "|---|---|---|---|",
    ]
    for item in results:
        if item["category"] in {"natural-language", "follow-up"}:
            lines.append(f"| {item['category']} | {item['label']} | {'PASS' if item['passed'] else 'FAIL'} | {item['detail'].replace('|', '/')} |")
    lines += [
        "",
        "## Numerical and reference reconciliation",
        "",
        "Independent fixed DuckDB aggregates and retained CSV/report outputs reconcile counts, GMV, margins, on-time rates, refunds, ITT estimates, novelty DiD, daytime associations, and daily/weekly forecasts. Filtered metrics remain descriptive; full-experiment ITT is separate; forecasts are not actual demand.",
        "",
        "| Category | Check | Status | Observed |",
        "|---|---|---|---|",
    ]
    for item in results:
        if item["category"] in {"numerical", "reference"}:
            lines.append(f"| {item['category']} | {item['label']} | {'PASS' if item['passed'] else 'FAIL'} | {item['detail'].replace('|', '/')} |")
    lines += [
        "",
        "## Streamlit AppTest",
        "",
        "| Check | Status | Observed |",
        "|---|---|---|",
    ]
    for item in app:
        lines.append(f"| {item['label']} | {'PASS' if item['passed'] else 'FAIL'} | {item['detail'].replace('|', '/')} |")
    lines += [
        "",
        "## Preservation and limitations",
        "",
        f"- Root files unchanged during this validation run: {len(before)} compared; before/after equal: {before == after}.",
        "- The existing dashboard regression was run separately with `python validate_dashboard.py`: " + ("PASS (10 reference, 9 filter, 12 AppTest checks)." if dashboard_flag else "not rerun by this script; run it separately for the final regression record."),
        "- Browser automation: " + ("PASS in cached Playwright Chromium at 1200×750 for suggested/typed questions, clear/history, existing filters, and page overflow; health and root endpoints returned HTTP 200." if browser_flag else "not run by this script; Streamlit AppTest covered script and widget interactions."),
    ]
    if dashboard_report_hash == BASELINE_DASHBOARD_REPORT_HASH:
        lines.append("- `report/dashboard_baseline.md` matches the pre-Stage-6C SHA-256 hash.")
    else:
        lines.append(
            "- **Preservation exception:** `report/dashboard_baseline.md` does not match its pre-Stage-6C SHA-256 "
            f"`{BASELINE_DASHBOARD_REPORT_HASH}`; current SHA-256 is `{dashboard_report_hash}`. "
            "Check the saved baseline against the original Stage 5 copy."
        )
    lines += [
        "- The assistant is guided and deterministic, not an external LLM. It supports approved aggregates only and cannot execute user SQL/Python or return customer/order records.",
        "- Filtered day/night and city comparisons are observational. Randomized fee-waiver ITT results are not generalized to unvalidated subgroups.",
        "- Forecasts use the retained seasonal-naive output and limited backtesting; weekly scenario bands are illustrative, daily ranges are national empirical ranges, and neither is actual demand or a calibrated city interval.",
        "- Refund treatment remains a disclosed sensitivity; contribution margin is not net profit and fixed-cost recovery is not guaranteed.",
        "",
        "## Files",
        "",
        "`chat_engine.py`, `validate_chat.py`, `chat_validation.md`, and the fourth tab in `app.py`; setup instructions are in the README.",
        "",
    ]
    (ROOT / "chat_validation.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dashboard-regression-pass", action="store_true")
    parser.add_argument("--browser-regression-pass", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    before = preservation_snapshot()
    engine = ChatEngine(ROOT)
    run_natural_language(engine)
    run_followups(engine)
    run_numerical_reconciliation(engine)
    run_app_tests()
    after = preservation_snapshot()
    record("preservation", "root files unchanged during chat validation", before == after, f"files={len(before)}")
    write_report(RESULTS, before, after, args.dashboard_regression_pass, args.browser_regression_pass)
    failed = [item for item in RESULTS if not item["passed"]]
    print(f"CHAT_VALIDATION={'PASS' if not failed else 'FAIL'}; CHECKS={len(RESULTS)}; FAILED={len(failed)}")
    if failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
