"""Deterministic, aggregate-only natural-language analytics for the dashboard.

No external model, API, embeddings, training, or user-supplied code/SQL is used.
The engine reuses the validated dashboard loader and fixed aggregate queries.
"""
from pathlib import Path
import difflib
import math
import os
import re

import duckdb
import numpy as np
import pandas as pd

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
    safe_div,
)


DEFAULT_CONTEXT = {
    "city": None,
    "day_night": "All",
    "week": None,
    "group": None,
    "hour_band": None,
    "intent": None,
    "comparison_city": None,
}

SUGGESTED_QUESTIONS = [
    "How many orders were delivered?",
    "What is the night order percentage?",
    "Which city has the highest net GMV?",
    "Did free delivery increase order frequency?",
    "Do night users order more during the day?",
    "What is the next four-week demand forecast?",
]

SUPPORTED_SUGGESTIONS = SUGGESTED_QUESTIONS + [
    "Compare day and night profitability",
    "What is the CFO recommendation?",
]

CITY_ALIASES = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "banglore": "Bengaluru",
    "benglore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai", "mumbay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hydrabad": "Hyderabad", "hyd": "Hyderabad",
}

INTENT_EXAMPLES = {
    "delivered_orders": "how many orders were delivered",
    "night_share": "what is the night order percentage",
    "city_net_gmv": "which city has the highest net gmv",
    "worst_night_margin": "which city has the worst night margin",
    "aov": "what is the average order value",
    "night_repeat": "what is the night repeat rate",
    "profitability_comparison": "compare day and night profitability",
    "best_on_time": "which city has the best on time performance",
    "refund_rate": "what is the refund rate",
    "duplicates_removed": "how many duplicates were removed",
    "raw_utc_rows": "how many raw utc rows were identified",
    "experiment_frequency": "did free delivery increase order frequency",
    "experiment_profitability": "did free delivery improve profitability",
    "experiment_significance": "was the experiment statistically significant",
    "novelty_effect": "did the novelty effect wear off",
    "daytime_night_users": "do night users order more during the day",
    "forecast_national": "what is the next four week demand forecast",
    "forecast_city": "what is the forecast for bengaluru",
    "continue_night": "should zippto continue night delivery",
    "cfo_recommendation": "what is the cfo recommendation",
}


def default_context():
    return dict(DEFAULT_CONTEXT)


def _is_missing(value):
    try:
        return value is None or bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _fmt_int(value):
    return format_integer(value) if not _is_missing(value) else "—"


def _fmt_inr(value, decimals=2):
    return format_inr(value, decimals) if not _is_missing(value) else "—"


def _fmt_pct(value, decimals=6):
    return format_percent(value, decimals) if not _is_missing(value) else "—"


def _fmt_num(value, decimals=6):
    if _is_missing(value) or not np.isfinite(float(value)):
        return "—"
    return f"{float(value):,.{decimals}f}"


def _fmt_signed_num(value, decimals=6):
    if _is_missing(value) or not np.isfinite(float(value)):
        return "—"
    return f"{float(value):+,.{decimals}f}"


def _fmt_p(value):
    if _is_missing(value) or not np.isfinite(float(value)):
        return "—"
    value = float(value)
    return f"{value:.3e}" if value < 0.001 else f"{value:.6f}"


class ChatEngine:
    """Session-aware intent router over validated aggregate metrics."""

    def __init__(self, root=ROOT, orders=None):
        self.root = Path(root)
        self.orders = load_orders(self.root) if orders is None else orders
        self.domains = filter_domains(self.orders)
        self.experiment_metrics = pd.read_csv(self.root / "experiment_metrics.csv")
        self.weekly_experiment = pd.read_csv(self.root / "weekly_experiment.csv")
        self.daytime_metrics = pd.read_csv(self.root / "bonus_daytime_metrics.csv")
        self.forecast_weekly = pd.read_csv(self.root / "forecast_weekly.csv")
        self.forecast_daily = pd.read_csv(self.root / "forecast_daily.csv")
        self.quality = self._read_quality_reference()
        self.all_delivered = self.quality["all_delivered"]
        self.novelty_reference = self._read_novelty_reference()
        self._validate_sources()

    def _validate_sources(self):
        required = {"city", "night_day", "week", "experiment_group", "hour_band", "customer_key"}
        if not required.issubset(self.orders.columns):
            raise ValueError("Validated dashboard order fields are unavailable")
        if len(self.orders) != 173726:
            raise ValueError("Validated dashboard population changed")
        if self.forecast_weekly.empty or self.daytime_metrics.empty:
            raise ValueError("Validated bonus aggregates are unavailable")

    def _read_quality_reference(self):
        # Read the retained Stage 1 answers; do not rerun raw-data cleaning.
        text = (self.root / "answer_table.md").read_text(encoding="utf-8")
        all_delivered = re.search(r"## Q1.*?\*\*Answer: ([\d,]+)\*\*", text, flags=re.S)
        duplicate = re.search(r"\*\*Answer \(primary, retained\): ([\d,]+) duplicate raw rows removed", text)
        utc = re.search(r"## Q11.*?\*\*Answer: ([\d,]+)\*\*", text, flags=re.S)
        if not all_delivered or not duplicate or not utc:
            raise ValueError("Validated data-quality reference is unavailable")
        return {
            "all_delivered": int(all_delivered.group(1).replace(",", "")),
            "duplicates": int(duplicate.group(1).replace(",", "")),
            "utc": int(utc.group(1).replace(",", "")),
        }

    def _read_novelty_reference(self):
        """Read the retained early/late DiD table; do not rerun inference."""
        text = (self.root / "experiment_report.md").read_text(encoding="utf-8")
        novelty_section = text.split("### First two weeks versus final two weeks", 1)
        if len(novelty_section) != 2:
            raise ValueError("Validated novelty section is unavailable")
        novelty_text = novelty_section[1]
        reference = {}
        for metric in ("night_frequency", "night_conversion"):
            match = re.search(r"^\| " + re.escape(metric) + r" \|(.+)$", novelty_text, flags=re.M)
            if not match:
                raise ValueError("Validated novelty reference is unavailable")
            cells = [cell.strip() for cell in match.group(1).split("|")]
            # After the metric label: control, treatment, DiD [CI], and p.
            if len(cells) < 4:
                raise ValueError("Validated novelty table is malformed")
            did_cell = cells[2]
            numbers = re.findall(r"[-+]?\d+\.\d+", did_cell)
            if len(numbers) < 3:
                raise ValueError("Validated novelty interval is malformed")
            reference[metric] = {
                "did": float(numbers[0]), "ci_low": float(numbers[1]),
                "ci_high": float(numbers[2]), "p_value": float(cells[3]),
                "did_text": did_cell,
            }
        return reference

    def _query(self, query, params=None):
        con = duckdb.connect()
        previous = Path.cwd()
        try:
            os.chdir(self.root)
            cursor = con.execute(query, params or [])
            return cursor.fetchdf()
        finally:
            con.close()
            os.chdir(previous)

    # ------------------------------------------------------------------
    # Context, entities, and intent recognition
    # ------------------------------------------------------------------
    def _normalize(self, text):
        text = text.lower().replace("_", " ").replace("–", "-").replace("—", "-")
        text = re.sub(r"[^a-z0-9:%\-]+", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        vocabulary = set(CITY_ALIASES) | {
            "orders", "order", "delivered", "delivery", "night", "day", "daytime",
            "percentage", "percent", "share", "gmv", "margin", "profitability",
            "aov", "average", "repeat", "refund", "duplicates", "duplicate", "utc",
            "free", "delivery", "control", "treatment", "waiver", "experiment",
            "frequency", "significant", "significance", "novelty", "forecast",
            "demand", "cfo", "recommendation", "continue", "city", "week", "hour",
            "bengaluru", "mumbai", "gurugram", "hyderabad", "orders", "value",
        }
        corrected = []
        for token in text.split():
            if token not in vocabulary and len(token) >= 4:
                match = difflib.get_close_matches(token, vocabulary, n=1, cutoff=0.84)
                if match:
                    token = match[0]
            corrected.append(token)
        return " ".join(corrected)

    def _extract_city(self, text):
        for alias in sorted(CITY_ALIASES, key=len, reverse=True):
            if re.search(r"\b" + re.escape(alias) + r"\b", text):
                return CITY_ALIASES[alias]
        # Conservative fuzzy matching for minor city spelling variations.
        tokens = text.split()
        for size in (2, 1):
            for i in range(len(tokens) - size + 1):
                phrase = " ".join(tokens[i:i + size])
                match = difflib.get_close_matches(phrase, list(CITY_ALIASES), n=1, cutoff=0.86)
                if match:
                    return CITY_ALIASES[match[0]]
        return None

    def _extract_day_night(self, text):
        # Experiment outcomes such as “night orders per assigned user” name an
        # outcome, not a request to filter the descriptive order population.
        if re.search(r"\b(?:experiment|waiver|free delivery|treatment|assigned user|assigned customer)\b", text) and not re.search(r"\bonly\s+(?:night|day)\b|\b(?:in|for|during|at)\s+(?:night|day)\b", text):
            return None
        # A night-user/daytime question is a topic, not a Day filter.
        if re.search(r"\bnight users?\b.*\bday ?time\b|\bday ?time\b.*\bnight users?\b", text):
            return None
        if re.search(r"\b(?:nighttime|night time|night-time)\b", text):
            return "Night"
        if re.search(r"\b(?:daytime|day time|day-time)\b", text):
            return "Day"
        only = re.search(r"\bonly\s+(night|day)\b|\b(night|day)\s+only\b", text)
        if only:
            value = only.group(1) or only.group(2)
            return value.title()
        # Metric names are topics, not filters: night percentage/repeat/margin,
        # day-and-night comparisons, and night-user questions stay unfiltered.
        scrub = re.sub(
            r"\b(night|day)\s+(?:orders?\s+)?(?:percentage|percent|share|rate|repeat|margin|profitability|aov|users?)\b",
            " ", text,
        )
        scrub = re.sub(r"\b(night|day)\s+and\s+(night|day)\b", " ", scrub)
        match = re.search(r"\b(night|day)\s+orders?\b|\b(?:in|for|within|during|at)\s+(night|day)\b", scrub)
        if match:
            return (match.group(1) or match.group(2)).title()
        if scrub.strip() in {"night", "day"}:
            return scrub.strip().title()
        return None

    def _extract_week(self, text):
        match = re.search(r"\b(?:week|w)\s*[- ]?(\d{1,2})\b", text)
        if match:
            return int(match.group(1))
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
        match = re.search(r"\bweek\s+(one|two|three|four|five|six|seven|eight)\b", text)
        return words[match.group(1)] if match else None

    def _extract_group(self, text):
        if re.search(r"\b(?:free delivery|waiver|treatment)\s+(?:group|orders?)\b|\b(?:in|for|within)\s+(?:free delivery|waiver|treatment)\b", text):
            return "free_delivery"
        if re.search(r"\bcontrol\s+(?:group|orders?)\b|\b(?:in|for|within)\s+control\b", text):
            return "control"
        return None

    def _extract_hour(self, text):
        # Midnight phrases must be handled before generic AM/PM extraction.
        if re.search(r"\bmidnight\s*(?:to|-)\s*1\s*(?:am)?\b", text):
            return "00:00-01:00"
        # Explicit HH:MM-HH:MM ranges first.
        match = re.search(r"\b(\d{1,2}):(\d{2})\s*(?:-|to)\s*(\d{1,2}):(\d{2})\b", text)
        if match:
            start, start_min, end, end_min = [int(x) for x in match.groups()]
            if start_min == 0 and end_min == 0 and 0 <= start <= 23 and end == start + 1:
                return f"{start:02d}:00-{end:02d}:00"
        match = re.search(r"\bhour\s*(\d{1,2})\b", text)
        if match and 0 <= int(match.group(1)) <= 23:
            hour = int(match.group(1))
            return f"{hour:02d}:00-{hour + 1:02d}:00"
        match = re.search(r"\b(\d{1,2})(?::00)?\s*(am|pm)\b", text)
        if match:
            hour = int(match.group(1)) % 12 + (12 if match.group(2) == "pm" else 0)
            if 0 <= hour <= 23:
                return f"{hour:02d}:00-{hour + 1:02d}:00"
        return None

    def _recognize(self, text):
        if (
            re.search(r"\b(?:free delivery|waiver|treatment|experiment)\b", text)
            and re.search(r"\bfrequency\b|\border.*increase|\bincrease.*order", text)
            and re.search(r"\bprofit|\bmargin", text)
        ):
            return "experiment_frequency_profitability"
        rules = [
            ("daytime_night_users", r"night users?.*(?:day|daytime)|daytime.*night users?"),
            ("forecast_city", r"forecast.*(?:bengaluru|mumbai|gurugram|hyderabad|city)|(?:bengaluru|mumbai|gurugram|hyderabad|city).*forecast|next.*forecast.*city"),
            ("forecast_national", r"(?:next|four|4).*forecast|forecast.*(?:demand|orders|night)|what.*forecast"),
            ("cfo_recommendation", r"\bcfo\b|chief financial|executive recommendation"),
            ("continue_night", r"(?:should|continue|stop|pause).*(?:night|midnight)|night delivery.*(?:continue|stop|pause)"),
            ("novelty_effect", r"novelty|wear.?off|wore.?off|attenuat"),
            ("experiment_profitability", r"(?:free delivery|waiver|treatment|experiment).*(?:profit|margin)|(?:profit|margin).*(?:free delivery|waiver|treatment|experiment)"),
            ("experiment_frequency", r"(?:free delivery|waiver|treatment|experiment).*(?:frequency|order.*increase|increase.*order)|(?:frequency|increase).*(?:free delivery|waiver|treatment|experiment)"),
            ("experiment_significance", r"significant|significance|p[ -]?values?|statistical"),
            ("duplicates_removed", r"duplicate|dedup"),
            ("raw_utc_rows", r"\butc\b|utc rows|timestamp.*utc"),
            ("refund_rate", r"refund"),
            ("best_on_time", r"on[ -]?time|ontime"),
            ("night_repeat", r"repeat|order again|night customers?.*(?:order|again)"),
            ("worst_night_margin", r"(?:worst|lowest|negative).*(?:night|margin)|night.*(?:worst|margin)"),
            ("profitability_comparison", r"(?:profit|margin).*(?:day|night)|(?:day|night).*(?:profit|margin)|compare.*(?:day|night)"),
            ("city_net_gmv", r"net gmv|gmv.*city|city.*gmv|highest.*gmv"),
            ("night_share", r"night.*(?:percent|percentage|share)|(?:percent|percentage|share).*night"),
            ("aov", r"\baov\b|average order value|avg(?:erage)? order"),
            ("delivered_orders", r"delivered|orders|order count|how many"),
        ]
        for intent, pattern in rules:
            if re.search(pattern, text):
                return intent
        if re.search(r"margin|profit", text):
            return "ambiguous_margin"
        if re.search(r"order value", text):
            return "ambiguous_order_value"
        # Full-question fuzzy fallback for minor spelling variation.
        scores = {
            intent: difflib.SequenceMatcher(None, text, example).ratio()
            for intent, example in INTENT_EXAMPLES.items()
        }
        best = max(scores, key=scores.get)
        return best if scores[best] >= 0.84 else None

    def _is_followup(self, text):
        return bool(re.match(r"^(?:what about|how about|and|only|compare with|compare to|compare against|for|in)\b", text)) or bool(
            re.match(r"^(?:only\s+)?(?:night|day)\s+orders?$", text)
        )

    def _unknown_city_phrase(self, text):
        """Detect a city-like phrase without treating metric nouns as cities."""
        for match in re.finditer(r"\b(?:in|for|about|with|to|against)\s+([a-z][a-z ]{0,35})", text):
            candidate = match.group(1).strip()
            candidate = re.sub(r"^(?:the|a|an)\s+", "", candidate)
            if not candidate or self._extract_city(candidate):
                continue
            # Metric, time, group, and forecast phrases are not city names.
            if re.search(r"\b(?:week|orders?|night|day|free|control|treatment|all|hour|forecast|demand|significance|profitability|margin|refund|repeat|recommendation)\b", candidate):
                continue
            if candidate.split()[0] in {"statistical", "cfo", "next", "four", "four-week"}:
                continue
            return candidate
        return None

    def _update_context(self, text, context):
        updated = dict(context)
        # A comparison phrase changes the comparison target, not the base city.
        comparison = re.search(r"\bcompare(?:d)?\s+(?:with|to|against)\s+(.+)$", text)
        if comparison:
            city = self._extract_city(comparison.group(1))
            if city:
                updated["comparison_city"] = city
            text = text[:comparison.start()]
        city = self._extract_city(text)
        if city:
            updated["city"] = city
        day_night = self._extract_day_night(text)
        if day_night:
            updated["day_night"] = day_night
        week = self._extract_week(text)
        if week is not None:
            updated["week"] = week
        group = self._extract_group(text)
        if group:
            updated["group"] = group
        hour = self._extract_hour(text)
        if hour:
            updated["hour_band"] = hour
        return updated

    def _scope(self, context, period="Since launch · 28 Sep–22 Nov 2026", day_night=None):
        day = day_night or context.get("day_night") or "All"
        parts = [
            f"City: {context.get('city') or 'All cities'}",
            f"Day/Night: {day}",
            f"Week: {context.get('week') if context.get('week') is not None else 'All weeks'}",
            f"Group: {context.get('group') or 'All groups'}",
            f"Hour: {context.get('hour_band') or 'All hours'}",
        ]
        if context.get("comparison_city"):
            parts.append(f"Compare with: {context['comparison_city']}")
        if period:
            parts.append(period)
        return " · ".join(parts)

    def _has_order_filters(self, context):
        return any([
            context.get("city"), context.get("week") is not None,
            context.get("group"), context.get("hour_band"),
            (context.get("day_night") or "All") != "All", context.get("comparison_city"),
        ])

    # ------------------------------------------------------------------
    # Approved aggregate data access
    # ------------------------------------------------------------------
    def _frame(self, context, day_night=None):
        return apply_filters(
            self.orders,
            cities=[context["city"]] if context.get("city") else None,
            hour_bands=[context["hour_band"]] if context.get("hour_band") else None,
            weeks=[context["week"]] if context.get("week") is not None else None,
            groups=[context["group"]] if context.get("group") else None,
            day_night=day_night or context.get("day_night") or "All",
        )

    def _supplemental(self, context, group_by=None, day_night=None):
        """Fixed aggregate SQL with bound, whitelisted filter parameters."""
        if group_by not in (None, "city", "night_day"):
            raise ValueError("Unsupported aggregate grouping")
        conditions = []
        params = []
        if context.get("city"):
            conditions.append("city = ?")
            params.append(context["city"])
        if context.get("hour_band"):
            if context["hour_band"] not in HOUR_BANDS:
                raise ValueError("Invalid hour band")
            conditions.append("hour_band = ?")
            params.append(context["hour_band"])
        if context.get("week") is not None:
            conditions.append("week_number = ?")
            params.append(int(context["week"]))
        if context.get("group"):
            conditions.append("experiment_group = ?")
            params.append(context["group"])
        selected_day = day_night or context.get("day_night") or "All"
        if selected_day != "All":
            conditions.append("night_day = ?")
            params.append(selected_day.lower())
        group_column = f"{group_by}, " if group_by else ""
        group_sql = f" GROUP BY {group_by}" if group_by else ""
        where_sql = " AND ".join(conditions) if conditions else "TRUE"
        query = f"""
        WITH x AS (
            SELECT o.city, o.night_day, o.gmv, o.refund_gmv, o.net_gmv,
                   o.primary_contribution_margin, o.refund_adjusted_contribution_margin,
                   coalesce(a.experiment_group, 'Unassigned') AS experiment_group,
                   CAST(floor(date_diff('day', DATE '2026-09-28', date(o.created_at_ist))/7)+1 AS INTEGER) AS week_number
            FROM read_parquet('margin_orders.parquet') o
            LEFT JOIN read_csv_auto('dataset/experiment_assignment.csv', header=true) a
              ON a.customer_id=o.customer_id
            WHERE o.since_launch
        )
        SELECT {group_column}count(*) AS orders,
               sum(gmv) AS gross_gmv, sum(net_gmv) AS net_gmv,
               sum(refund_gmv) AS refund_gmv,
               sum(primary_contribution_margin) AS primary_margin,
               sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
        FROM x WHERE {where_sql}{group_sql}
        """
        return self._query(query, params)

    # ------------------------------------------------------------------
    # Response helpers
    # ------------------------------------------------------------------
    def _response(self, intent, answer, context, calculation, source, *,
                  scope=None, table=None, chart=None, metrics=None, data=None, daily=None, status="answer"):
        scope_text = scope if scope is not None else self._scope(context)
        full_answer = (
            f"{answer}\n\n**Scope:** {scope_text}\n\n"
            f"**Calculation:** {calculation}\n\n**Source:** {source}"
        )
        return {
            "intent": intent, "answer": full_answer, "scope": scope_text,
            "calculation": calculation, "source": source, "table": table or [],
            "chart": chart, "metrics": metrics or {}, "data": data or [], "daily": daily or [],
            "status": status, "context": dict(context),
        }

    def _simple(self, message, context, *, intent=None, status="clarification", source="Guided deterministic assistant"):
        suggestions = " Try: " + "; ".join(SUPPORTED_SUGGESTIONS[:4]) + "."
        return {
            "intent": intent or context.get("intent"), "answer": message + suggestions,
            "scope": self._scope(context), "calculation": "No aggregate calculation was performed.",
            "source": source, "table": [], "chart": None, "metrics": {}, "data": [], "daily": [],
            "status": status, "context": dict(context),
        }

    def _empty(self, intent, context, calculation, source):
        return self._response(
            intent, "No delivered orders match this scope, so ratio metrics are undefined.",
            context, calculation, source,
            table=[{"Orders": "0", "Ratios": "—"}], metrics={"orders": 0},
        )

    # ------------------------------------------------------------------
    # Core descriptive intents
    # ------------------------------------------------------------------
    def _delivered_orders(self, context):
        frame = self._frame(context)
        summary = metric_summary(frame)
        unfiltered = not self._has_order_filters(context)
        if unfiltered:
            answer = (
                f"**{summary['orders']:,} delivered orders since launch** (28 Sep–22 Nov 2026). "
                f"The validated cleaned all-16-week total is **{self.all_delivered:,}**; these are different populations."
            )
            calculation = "Count of validated cleaned delivered rows; the since-launch count uses the same dashboard population."
        else:
            answer = (
                f"**{summary['orders']:,} delivered orders** in the selected since-launch scope. "
                f"The validated all-16-week national total is **{self.all_delivered:,}**."
            )
            calculation = "Count of cleaned delivered rows after the approved city/day-night/week/group/hour filters."
        table = [
            {"Population": "All 16 weeks · national", "Delivered orders": _fmt_int(self.all_delivered)},
            {"Population": "Since launch · selected scope", "Delivered orders": _fmt_int(summary["orders"])},
        ]
        return self._response(
            "delivered_orders", answer, context, calculation,
            "Validated Stage 1 all-period aggregate and dashboard metric layer",
            table=table, metrics={"all_delivered": self.all_delivered, "orders": summary["orders"]},
            data=[{"population": "all_16_weeks", "orders": self.all_delivered}, {"population": "since_launch_scope", "orders": summary["orders"]}],
        )

    def _night_share(self, context):
        frame = self._frame(context)
        total = len(frame)
        if total == 0:
            return self._empty("night_share", context, "Night share = night orders ÷ all delivered orders; denominator is zero.", "Dashboard metric layer")
        night = int((frame["night_day"] == "night").sum())
        share = 100 * night / total
        answer = f"Night orders are **{_fmt_pct(share)}** of delivered orders in this scope (**{night:,}/{total:,}**)."
        if (context.get("day_night") or "All") != "All":
            answer += " This is mechanical within the selected day/night-only filter; reset that filter for the overall night share."
        table = [{"Population": "Selected scope", "Orders": _fmt_int(total), "Night orders": _fmt_int(night), "Night share": _fmt_pct(share)}]
        return self._response(
            "night_share", answer, context,
            "100 × night orders ÷ all delivered orders in the identical filter scope.",
            "Validated dashboard metric layer", table=table,
            metrics={"orders": total, "night_orders": night, "night_share_pct": share},
            data=[{"orders": total, "night_orders": night, "night_share_pct": share}],
        )

    def _city_net_gmv(self, context):
        rows = self._supplemental(context, group_by="city")
        if rows.empty:
            return self._empty("city_net_gmv", context, "Net GMV = gross GMV plus negative refund adjustments; no rows in scope.", "Validated Stage 2 city aggregate")
        rows = rows.sort_values("net_gmv", ascending=False)
        best = rows.iloc[0]
        answer = f"**{best['city']}** has the highest net GMV in this scope: **{_fmt_inr(best['net_gmv'])}** across **{int(best['orders']):,}** delivered orders."
        table = [{"City": r["city"], "Orders": _fmt_int(r["orders"]), "Net GMV": _fmt_inr(r["net_gmv"])} for _, r in rows.iterrows()]
        data = [{"city": r["city"], "orders": int(r["orders"]), "net_gmv": float(r["net_gmv"])} for _, r in rows.iterrows()]
        return self._response(
            "city_net_gmv", answer, context,
            "Sum net GMV (gross GMV plus negative refund adjustments) by city; rank by total net GMV.",
            "Validated Stage 2 city net-GMV aggregate", table=table, data=data,
            metrics={"city": best["city"], "net_gmv": float(best["net_gmv"]), "orders": int(best["orders"])},
            chart={"type": "bar", "labels": rows["city"].tolist(), "values": rows["net_gmv"].astype(float).tolist(), "title": "Net GMV by city"},
        )

    def _worst_night_margin(self, context):
        night_context = dict(context, day_night="Night")
        rows = self._supplemental(night_context, group_by="city")
        if rows.empty:
            return self._empty("worst_night_margin", night_context, "Night margin/order = primary night margin ÷ night orders; no night rows in scope.", "Validated Stage 2 margin aggregate")
        rows = rows.copy()
        rows["primary_per_order"] = rows["primary_margin"] / rows["orders"]
        rows["refund_per_order"] = rows["refund_adjusted_margin"] / rows["orders"]
        rows = rows.sort_values("primary_per_order")
        worst = rows.iloc[0]
        answer = (
            f"**{worst['city']}** has the worst primary night contribution margin/order: "
            f"**{_fmt_inr(worst['primary_per_order'], 6)}** across **{int(worst['orders']):,}** night orders."
        )
        if not self._has_order_filters(context):
            answer += f" The refund-adjusted sensitivity is {_fmt_inr(worst['refund_per_order'], 6)} per night order."
        table = [{
            "City": r["city"], "Night orders": _fmt_int(r["orders"]),
            "Primary margin/order": _fmt_inr(r["primary_per_order"], 6),
            "Refund-adjusted/order": _fmt_inr(r["refund_per_order"], 6),
        } for _, r in rows.iterrows()]
        data = [{"city": r["city"], "orders": int(r["orders"]), "primary_per_order": float(r["primary_per_order"]), "refund_per_order": float(r["refund_per_order"])} for _, r in rows.iterrows()]
        return self._response(
            "worst_night_margin", answer, night_context,
            "Primary contribution margin ÷ night orders; existing allocated costs are retained. This is observational, not a causal night-delivery effect.",
            "Validated Stage 2 primary and refund-adjusted margin aggregates",
            scope=self._scope(night_context), table=table, data=data,
            metrics={"city": worst["city"], "primary_per_order": float(worst["primary_per_order"]), "refund_per_order": float(worst["refund_per_order"])},
        )

    def _aov(self, context):
        frame = self._frame(context)
        summary = metric_summary(frame)
        if summary["orders"] == 0:
            return self._empty("aov", context, "AOV = gross GMV ÷ delivered orders; denominator is zero.", "Dashboard metric layer")
        if (context.get("day_night") or "All") == "All":
            grouped = grouped_metrics(frame, "night_day").set_index("night_day")
            day_aov = float(grouped.loc["day", "aov"]) if "day" in grouped.index else None
            night_aov = float(grouped.loc["night", "aov"]) if "night" in grouped.index else None
            answer = f"AOV is **{_fmt_inr(summary['aov'], 6)}** overall in this scope. Day: **{_fmt_inr(day_aov, 6)}**; night: **{_fmt_inr(night_aov, 6)}**."
            table = [{"Population": "Overall", "Orders": _fmt_int(summary["orders"]), "AOV": _fmt_inr(summary["aov"], 6)}]
            for label in ("day", "night"):
                if label in grouped.index:
                    row = grouped.loc[label]
                    table.append({"Population": label.title(), "Orders": _fmt_int(row["orders"]), "AOV": _fmt_inr(row["aov"], 6)})
            data = [{"population": "overall", "orders": summary["orders"], "aov": summary["aov"]}]
            data += [{"population": label, "orders": int(grouped.loc[label, "orders"]), "aov": float(grouped.loc[label, "aov"])} for label in ("day", "night") if label in grouped.index]
            metrics = {"orders": summary["orders"], "aov": summary["aov"], "day_aov": day_aov, "night_aov": night_aov}
        else:
            answer = f"AOV is **{_fmt_inr(summary['aov'], 6)}** for {context['day_night']} orders in this scope."
            table = [{"Population": context["day_night"], "Orders": _fmt_int(summary["orders"]), "AOV": _fmt_inr(summary["aov"], 6)}]
            data = [{"population": context["day_night"].lower(), "orders": summary["orders"], "aov": summary["aov"]}]
            metrics = {"orders": summary["orders"], "aov": summary["aov"]}
        return self._response(
            "aov", answer, context, "Gross GMV ÷ delivered orders; ratios use filtered underlying totals.",
            "Validated dashboard metric layer", table=table, data=data, metrics=metrics,
        )

    def _night_repeat(self, context):
        night_context = dict(context, day_night="Night")
        frame = self._frame(night_context)
        summary = metric_summary(frame)
        if summary["orders"] == 0:
            return self._empty("night_repeat", night_context, "Repeat rate = customers with ≥2 night orders ÷ customers with ≥1 night order; no customers in scope.", "Dashboard metric layer")
        rate = summary["repeat_rate"] * 100
        answer = f"Night repeat rate is **{_fmt_pct(rate)}** (**{summary['repeat_customers']:,}/{summary['customers_with_orders']:,}** customers with night orders)."
        return self._response(
            "night_repeat", answer, night_context,
            "Customers with at least two night orders ÷ customers with at least one night order in the same filters.",
            "Validated dashboard metric layer",
            table=[{"Population": "Night · selected scope", "Repeat customers": _fmt_int(summary["repeat_customers"]), "Customers with night orders": _fmt_int(summary["customers_with_orders"]), "Repeat rate": _fmt_pct(rate)}],
            metrics={"repeat_rate_pct": rate, "repeat_customers": summary["repeat_customers"], "customers": summary["customers_with_orders"]},
            data=[{"repeat_rate_pct": rate, "repeat_customers": summary["repeat_customers"], "customers": summary["customers_with_orders"]}],
        )

    def _profitability_comparison(self, context):
        compare_context = dict(context, day_night="All")
        rows = self._supplemental(compare_context, group_by="night_day")
        if rows.empty:
            return self._empty("profitability_comparison", compare_context, "Day/night primary margin per order; no rows in scope.", "Validated Stage 2 margin aggregate")
        rows = rows.copy()
        rows["primary_per_order"] = rows["primary_margin"] / rows["orders"]
        rows["refund_per_order"] = rows["refund_adjusted_margin"] / rows["orders"]
        rows = rows.set_index("night_day")
        day = rows.loc["day"] if "day" in rows.index else None
        night = rows.loc["night"] if "night" in rows.index else None
        if day is None or night is None:
            return self._simple("Both day and night rows are needed for this comparison. Reset the day/night filter or choose a broader scope.", context, intent="profitability_comparison")
        refund_note = "Night is also negative on the refund-adjusted sensitivity" if night["refund_per_order"] < 0 else "Night is non-negative on the refund-adjusted sensitivity"
        answer = (
            f"Day primary margin/order is **{_fmt_inr(day['primary_per_order'], 6)}**, versus night **{_fmt_inr(night['primary_per_order'], 6)}** "
            f"in this scope. {refund_note} (**{_fmt_inr(night['refund_per_order'], 6)}**)."
        )
        table = []
        data = []
        for label, row in (("Day", day), ("Night", night)):
            table.append({"Population": label, "Orders": _fmt_int(row["orders"]), "Primary margin/order": _fmt_inr(row["primary_per_order"], 6), "Refund-adjusted/order": _fmt_inr(row["refund_per_order"], 6), "Primary total": _fmt_inr(row["primary_margin"])})
            data.append({"population": label.lower(), "orders": int(row["orders"]), "primary_per_order": float(row["primary_per_order"]), "refund_per_order": float(row["refund_per_order"]), "primary_margin": float(row["primary_margin"])})
        return self._response(
            "profitability_comparison", answer, compare_context,
            "Total primary contribution margin ÷ orders by day/night; refund-adjusted sensitivity is separate. Observational comparison only.",
            "Validated Stage 2 margin aggregates", scope=self._scope(compare_context, day_night="Day and night compared"),
            table=table, data=data,
            metrics={"day_primary_per_order": float(day["primary_per_order"]), "night_primary_per_order": float(night["primary_per_order"]), "night_refund_per_order": float(night["refund_per_order"])},
        )

    def _best_on_time(self, context):
        frame = self._frame(context)
        if frame.empty:
            return self._empty("best_on_time", context, "On-time rate = on-time orders ÷ delivered orders; denominator is zero.", "Dashboard metric layer")
        rows = grouped_metrics(frame, "city").sort_values("on_time_rate", ascending=False)
        best = rows.iloc[0]
        answer = f"**{best['city']}** has the best on-time performance in this scope: **{_fmt_pct(best['on_time_rate'] * 100)}** (**{int(best['on_time_orders']):,}/{int(best['orders']):,}** orders)."
        table = [{"City": r["city"], "Orders": _fmt_int(r["orders"]), "On-time orders": _fmt_int(r["on_time_orders"]), "On-time rate": _fmt_pct(r["on_time_rate"] * 100)} for _, r in rows.iterrows()]
        data = [{"city": r["city"], "orders": int(r["orders"]), "on_time_orders": int(r["on_time_orders"]), "on_time_rate": float(r["on_time_rate"])} for _, r in rows.iterrows()]
        return self._response(
            "best_on_time", answer, context,
            "On-time orders ÷ delivered orders by city, where delivered minutes ≤ promised minutes.",
            "Validated dashboard metric layer", table=table, data=data,
            metrics={"city": best["city"], "on_time_rate_pct": float(best["on_time_rate"] * 100), "orders": int(best["orders"])},
        )

    def _refund_rate(self, context):
        rows = self._supplemental(context, group_by="night_day")
        if rows.empty:
            return self._empty("refund_rate", context, "Refund rate = positive refunded GMV ÷ gross GMV; no rows in scope.", "Validated Stage 2 refund aggregate")
        rows = rows.copy()
        rows["refunded_gmv"] = -rows["refund_gmv"]
        rows["refund_rate_pct"] = 100 * rows["refunded_gmv"] / rows["gross_gmv"]
        overall_gross = float(rows["gross_gmv"].sum())
        overall_refunded = float(rows["refunded_gmv"].sum())
        overall_rate = 100 * overall_refunded / overall_gross if overall_gross else None
        if (context.get("day_night") or "All") == "All":
            answer = f"Overall refund rate is **{_fmt_pct(overall_rate)}** in this since-launch scope. Day: **{_fmt_pct(float(rows.loc[rows['night_day']=='day','refund_rate_pct'].iloc[0])) if (rows['night_day']=='day').any() else '—'}**; night: **{_fmt_pct(float(rows.loc[rows['night_day']=='night','refund_rate_pct'].iloc[0])) if (rows['night_day']=='night').any() else '—'}**."
        else:
            selected = rows.iloc[0]
            answer = f"Refund rate is **{_fmt_pct(float(selected['refund_rate_pct']))}** for {context['day_night']} orders in this scope."
        table = [{"Population": "Overall", "Orders": _fmt_int(rows["orders"].sum()), "Gross GMV": _fmt_inr(overall_gross), "Refunded GMV": _fmt_inr(overall_refunded), "Refund rate": _fmt_pct(overall_rate)}]
        data = [{"population": "overall", "orders": int(rows["orders"].sum()), "gross_gmv": overall_gross, "refunded_gmv": overall_refunded, "refund_rate_pct": overall_rate}]
        for _, row in rows.iterrows():
            table.append({"Population": row["night_day"].title(), "Orders": _fmt_int(row["orders"]), "Gross GMV": _fmt_inr(row["gross_gmv"]), "Refunded GMV": _fmt_inr(row["refunded_gmv"]), "Refund rate": _fmt_pct(row["refund_rate_pct"])})
            data.append({"population": row["night_day"], "orders": int(row["orders"]), "gross_gmv": float(row["gross_gmv"]), "refunded_gmv": float(row["refunded_gmv"]), "refund_rate_pct": float(row["refund_rate_pct"])})
        return self._response(
            "refund_rate", answer, context,
            "100 × positive refunded GMV ÷ gross GMV; negative refund adjustments are shown as positive refunded amounts.",
            "Validated Stage 2 refund aggregate", table=table, data=data,
            metrics={"refund_rate_pct": overall_rate, "gross_gmv": overall_gross, "refunded_gmv": overall_refunded},
        )

    # ------------------------------------------------------------------
    # Validated reference-only intents
    # ------------------------------------------------------------------
    def _quality_response(self, intent, context):
        if intent == "duplicates_removed":
            value = self.quality["duplicates"]
            answer = f"**{value:,} duplicate raw rows** were removed under the retained all-status rule. Alternatives: 3,579 non-refund and 3,477 delivered-only."
            calculation = "Validated raw-row count minus normalized deduplicated-row count; the Stage 1 pipeline was not rerun."
            source = "Validated Stage 1 data-quality result"
            metrics = {"duplicates_removed": value}
        else:
            value = self.quality["utc"]
            answer = f"**{value:,} raw UTC rows** were identified before filtering."
            calculation = "Validated count of raw timestamps ending in Z; the Stage 1 pipeline was not rerun."
            source = "Validated Stage 1 data-quality result"
            metrics = {"raw_utc_rows": value}
        scope = "Raw source population · all 16 weeks · dashboard/chat filters are not applicable"
        return self._response(intent, answer, context, calculation, source, scope=scope,
                              table=[{"Metric": intent.replace("_", " ").title(), "Value": _fmt_int(value)}], metrics=metrics)

    def _experiment_row(self, metric):
        rows = self.experiment_metrics[(self.experiment_metrics["analysis"] == "overall_itt") & (self.experiment_metrics["metric"] == metric)]
        if len(rows) != 1:
            raise ValueError(f"Validated experiment metric unavailable: {metric}")
        return rows.iloc[0]

    def _experiment_note(self, context):
        if self._has_order_filters(context):
            return " This is a national full-experiment ITT reference only; chat/dashboard filters are not applied, and no filtered subgroup causal conclusion is made."
        return " Full-experiment ITT; no filters applied."

    def _experiment_value(self, row, field):
        value = row[field]
        if _is_missing(value):
            return "—"
        unit = row["unit"]
        if unit == "proportion":
            if field in ("control_estimate", "treatment_estimate"):
                return _fmt_pct(float(value) * 100)
            return f"{float(value) * 100:+.6f} pp"
        if unit == "orders_per_assigned_user":
            return _fmt_num(value)
        if "margin" in row["metric"]:
            return _fmt_inr(value, 6)
        return _fmt_inr(value, 6)

    def _experiment_table(self, rows):
        table = []
        data = []
        for _, row in rows.iterrows():
            table.append({
                "Metric": row["metric"], "Control": self._experiment_value(row, "control_estimate"),
                "Free delivery": self._experiment_value(row, "treatment_estimate"),
                "Effect": self._experiment_value(row, "absolute_difference"),
                "95% CI": f"{self._experiment_value(row, 'ci95_low')} to {self._experiment_value(row, 'ci95_high')}",
                "p": _fmt_p(row["p_value"]),
            })
            data.append({key: row[key] for key in ["metric", "control_estimate", "treatment_estimate", "absolute_difference", "relative_lift_pct", "ci95_low", "ci95_high", "p_value"]})
        return table, data

    def _experiment_frequency(self, context):
        row = self._experiment_row("night_frequency")
        answer = (
            f"Yes. In the full randomized experiment, free delivery increased night orders per assigned user from "
            f"**{_fmt_num(row['control_estimate'])}** to **{_fmt_num(row['treatment_estimate'])}** "
            f"(**{row['relative_lift_pct']:+.6f}%**). The absolute effect was **{_fmt_signed_num(row['absolute_difference'])}** "
            f"[95% CI {_fmt_signed_num(row['ci95_low'])} to {_fmt_signed_num(row['ci95_high'])}]; p={_fmt_p(row['p_value'])}."
        ) + self._experiment_note(context)
        table, data = self._experiment_table(self.experiment_metrics[self.experiment_metrics["metric"] == "night_frequency"])
        return self._response(
            "experiment_frequency", answer, context,
            "Intention-to-treat treatment minus control; all assigned customers, including zero-order users, remain in the denominator.",
            "Validated Stage 3 full-experiment ITT reference",
            scope="All 42,000 assigned customers · eight post-launch weeks · unfiltered ITT",
            table=table, data=data,
            metrics={"relative_lift_pct": float(row["relative_lift_pct"]), "absolute_difference": float(row["absolute_difference"]), "p_value": float(row["p_value"])},
        )

    def _experiment_profitability(self, context):
        assigned = self._experiment_row("primary_margin_per_assigned_user")
        per_order = self._experiment_row("primary_margin_per_night_order")
        refund_assigned = self._experiment_row("refund_adjusted_margin_per_assigned_user")
        answer = (
            f"No. Free delivery worsened contribution profitability: the primary margin effect was **{_fmt_inr(assigned['absolute_difference'], 6)} per assigned customer** "
            f"[95% CI {_fmt_inr(assigned['ci95_low'], 6)} to {_fmt_inr(assigned['ci95_high'], 6)}], and "
            f"**{_fmt_inr(per_order['absolute_difference'], 6)} per night order**. "
            f"The refund-adjusted assigned-customer effect was {_fmt_inr(refund_assigned['absolute_difference'], 6)}."
        ) + self._experiment_note(context)
        rows = self.experiment_metrics[self.experiment_metrics["metric"].isin([
            "primary_margin_per_assigned_user", "primary_margin_per_night_order",
            "refund_adjusted_margin_per_assigned_user", "refund_adjusted_margin_per_night_order",
        ])]
        table, data = self._experiment_table(rows)
        return self._response(
            "experiment_profitability", answer, context,
            "Randomized ITT treatment minus control. Negative effects mean worse contribution margin; this is not an observational day/night comparison.",
            "Validated Stage 3 full-experiment ITT reference",
            scope="All 42,000 assigned customers · eight post-launch weeks · unfiltered ITT",
            table=table, data=data,
            metrics={"primary_margin_effect": float(assigned["absolute_difference"]), "primary_margin_ci_low": float(assigned["ci95_low"]), "primary_margin_ci_high": float(assigned["ci95_high"]), "p_value": float(assigned["p_value"])},
        )

    def _experiment_frequency_profitability(self, context):
        frequency = self._experiment_row("night_frequency")
        assigned = self._experiment_row("primary_margin_per_assigned_user")
        per_order = self._experiment_row("primary_margin_per_night_order")
        answer = (
            f"Free delivery increased night frequency from **{_fmt_num(frequency['control_estimate'])}** to "
            f"**{_fmt_num(frequency['treatment_estimate'])}** orders/assigned user "
            f"(**{frequency['relative_lift_pct']:+.6f}%**; effect {frequency['absolute_difference']:+.6f}, "
            f"p={_fmt_p(frequency['p_value'])}), but did **not** improve profitability. The primary margin effect was "
            f"**{_fmt_inr(assigned['absolute_difference'], 6)} per assigned customer** "
            f"[95% CI {_fmt_inr(assigned['ci95_low'], 6)} to {_fmt_inr(assigned['ci95_high'], 6)}] and "
            f"{_fmt_inr(per_order['absolute_difference'], 6)} per night order."
        ) + self._experiment_note(context)
        rows = self.experiment_metrics[self.experiment_metrics["metric"].isin([
            "night_frequency", "primary_margin_per_assigned_user", "primary_margin_per_night_order",
            "refund_adjusted_margin_per_assigned_user", "refund_adjusted_margin_per_night_order",
        ])]
        table, data = self._experiment_table(rows)
        return self._response(
            "experiment_frequency_profitability", answer, context,
            "Full-experiment randomized ITT treatment-minus-control estimates for frequency and contribution margin; no filtered subgroup inference.",
            "Validated Stage 3 full-experiment ITT reference",
            scope="All 42,000 assigned customers · eight post-launch weeks · unfiltered ITT",
            table=table, data=data,
            metrics={
                "relative_lift_pct": float(frequency["relative_lift_pct"]),
                "frequency_effect": float(frequency["absolute_difference"]),
                "primary_margin_effect": float(assigned["absolute_difference"]),
                "primary_margin_per_order_effect": float(per_order["absolute_difference"]),
            },
        )

    def _experiment_significance(self, context):
        rows = self.experiment_metrics[self.experiment_metrics["analysis"] == "overall_itt"].copy()
        rows["significant"] = rows["p_value"].astype(float) < 0.05
        significant = rows.loc[rows["significant"], "metric"].tolist()
        not_significant = rows.loc[~rows["significant"], "metric"].tolist()
        answer = (
            "The result is outcome-specific: **statistically significant** for " + ", ".join(significant) +
            "; **not statistically significant** for " + ", ".join(not_significant) + "."
        ) + self._experiment_note(context)
        table, data = self._experiment_table(rows)
        for row, (_, source_row) in zip(table, rows.iterrows()):
            row["Significant at 5%"] = "Yes" if bool(source_row["significant"]) else "No"
        return self._response(
            "experiment_significance", answer, context,
            "Validated two-sided customer-level tests and 95% CIs; significance is assessed separately for each outcome.",
            "Validated Stage 3 full-experiment ITT reference",
            scope="All 42,000 assigned customers · eight post-launch weeks · unfiltered ITT",
            table=table, data=data,
            metrics={"significant_metrics": significant, "not_significant_metrics": not_significant},
        )

    def _novelty_effect(self, context):
        frequency = self.weekly_experiment[self.weekly_experiment["metric"] == "night_frequency"].sort_values("week")
        conversion = self.weekly_experiment[self.weekly_experiment["metric"] == "night_conversion"].sort_values("week")
        if frequency.empty or conversion.empty or not self.novelty_reference:
            return self._simple("The validated weekly experiment reference is unavailable.", context, intent="novelty_effect", status="unsupported")
        first, last = frequency.iloc[0], frequency.iloc[-1]
        conv_first, conv_last = conversion.iloc[0], conversion.iloc[-1]
        freq_novel = self.novelty_reference["night_frequency"]
        conv_novel = self.novelty_reference["night_conversion"]
        answer = (
            "Yes—the early engagement lift attenuated. The validated early/late DiD for night frequency was "
            f"**{freq_novel['did']:+.4f} orders/assigned user** [95% CI {freq_novel['ci_low']:+.4f} to {freq_novel['ci_high']:+.4f}], "
            f"p={_fmt_p(freq_novel['p_value'])}; for conversion it was **{conv_novel['did']:+.4f} pp** "
            f"[{conv_novel['ci_low']:+.4f} to {conv_novel['ci_high']:+.4f}], p={_fmt_p(conv_novel['p_value'])}. "
            f"The weekly frequency gap moved from **{_fmt_signed_num(first['absolute_difference'])}** in week {int(first['week'])} "
            f"to **{_fmt_signed_num(last['absolute_difference'])}** in week {int(last['week'])} "
            f"(p={_fmt_p(last['p_value'])}). This is consistent with novelty attenuation, not proof of the mechanism."
        ) + self._experiment_note(context)
        table = []
        data = []
        for metric, label, ref, suffix in [
            ("night_frequency", "Night frequency", freq_novel, ""),
            ("night_conversion", "Night conversion (pp)", conv_novel, " pp"),
        ]:
            table.append({
                "Analysis": "Early/late DiD", "Metric": label,
                "Effect": f"{ref['did']:+.4f}{suffix}",
                "95% CI": f"{ref['ci_low']:+.4f} to {ref['ci_high']:+.4f}{suffix}",
                "p": _fmt_p(ref["p_value"]),
            })
            data.append({"analysis": "early_late_did", "metric": metric, "effect": ref["did"], "ci_low": ref["ci_low"], "ci_high": ref["ci_high"], "p_value": ref["p_value"]})
        for frame, metric, label, multiplier in [
            (frequency, "night_frequency", "Night frequency", 1.0),
            (conversion, "night_conversion", "Night conversion (pp)", 100.0),
        ]:
            for _, row in frame.iterrows():
                effect = float(row["absolute_difference"]) * multiplier
                low = float(row["ci95_low"]) * multiplier
                high = float(row["ci95_high"]) * multiplier
                suffix = " pp" if multiplier == 100 else ""
                table.append({
                    "Analysis": f"Week {int(row['week'])}", "Metric": label,
                    "Effect": f"{effect:+.6f}{suffix}",
                    "95% CI": f"{low:+.6f} to {high:+.6f}{suffix}", "p": _fmt_p(row["p_value"]),
                })
                data.append({"analysis": "weekly", "week": int(row["week"]), "metric": metric, "effect": effect, "ci_low": low, "ci_high": high, "p_value": float(row["p_value"])})
        return self._response(
            "novelty_effect", answer, context,
            "Validated early/late customer-level DiD and weekly treatment-minus-control gaps; no filtered subgroup inference or new statistical test.",
            "Validated experiment_report.md and weekly_experiment.csv",
            scope="Full experiment reference · early weeks 1–2 versus late weeks 7–8 · unfiltered ITT",
            table=table, data=data,
            metrics={
                "week1_frequency_gap": float(first["absolute_difference"]),
                "week8_frequency_gap": float(last["absolute_difference"]), "week8_p": float(last["p_value"]),
                "frequency_novelty_did": freq_novel["did"], "frequency_novelty_ci_low": freq_novel["ci_low"],
                "frequency_novelty_ci_high": freq_novel["ci_high"], "frequency_novelty_p": freq_novel["p_value"],
                "conversion_novelty_did_pp": conv_novel["did"],
            },
        )

    # ------------------------------------------------------------------
    # Stage 6A/6B and recommendation intents
    # ------------------------------------------------------------------
    def _daytime_night_users(self, context):
        if self._has_order_filters(context):
            return self._simple(
                "The validated Stage 6A daytime comparison is national only. I cannot infer a city-, week-, group-, hour-, or day/night-filtered result from it. Please reset the chat filters or ask a supported order metric.",
                context, intent="daytime_night_users", status="clarification",
            )
        rows = self.daytime_metrics[(self.daytime_metrics["section"] == "post_launch")]
        orders = rows[rows["metric"] == "daytime_orders_per_customer"].set_index("group")
        night = orders.loc["night_users"]
        non = orders.loc["non_night_users"]
        contrast = orders.loc["night_users_minus_non_night_users"]
        answer = (
            f"No meaningful difference was detected: night users averaged **{_fmt_num(night['value'])}** daytime orders/customer, "
            f"versus **{_fmt_num(non['value'])}** for non-night users. The difference was **{_fmt_signed_num(contrast['value'])}** "
            f"[95% CI {_fmt_signed_num(contrast['ci_low'])} to {_fmt_signed_num(contrast['ci_high'])}]; p={_fmt_p(contrast['p_value'])}."
        )
        table = []
        data = []
        for metric in ["daytime_orders_per_customer", "daytime_gmv_per_customer", "daytime_aov_gmv", "daytime_repeat_rate_pct"]:
            subset = rows[rows["metric"] == metric].set_index("group")
            for group in ["night_users", "non_night_users", "night_users_minus_non_night_users"]:
                if group not in subset.index:
                    continue
                row = subset.loc[group]
                table.append({"Metric": metric.replace("_", " ").title(), "Group": group.replace("_", " ").title(), "Value": _fmt_num(row["value"]), "95% CI": f"{_fmt_num(row['ci_low'])} to {_fmt_num(row['ci_high'])}" if not _is_missing(row["ci_low"]) else "—", "p": _fmt_p(row["p_value"])})
                data.append({"metric": metric, "group": group, "value": float(row["value"]), "ci_low": None if _is_missing(row["ci_low"]) else float(row["ci_low"]), "ci_high": None if _is_missing(row["ci_high"]) else float(row["ci_high"]), "p_value": None if _is_missing(row["p_value"]) else float(row["p_value"])})
        return self._response(
            "daytime_night_users", answer, context,
            "Eight post-launch weeks; full eligible customer population including zero-order customers; customer-level comparison.",
            "Validated Stage 6A aggregate metrics",
            scope="National eligible population · eight post-launch weeks · observational association",
            table=table, data=data,
            metrics={"night_daytime_orders": float(night["value"]), "non_night_daytime_orders": float(non["value"]), "difference": float(contrast["value"]), "ci_low": float(contrast["ci_low"]), "ci_high": float(contrast["ci_high"]), "p_value": float(contrast["p_value"])},
        )

    def _forecast_rows(self, context, city=None):
        rows = self.forecast_weekly.sort_values("forecast_week").copy()
        if context.get("week") is not None:
            if context["week"] not in {9, 10, 11, 12}:
                return None, "Historical weeks are 1–8; forecast weeks are 9–12. Please choose a forecast week or reset the chat filters."
            rows = rows[rows["forecast_week"] == int(context["week"])]
        if city:
            column = city.replace(" ", "_") + "_orders"
            if column not in rows.columns:
                return None, f"No validated forecast is available for {city}."
            rows[column] = rows[column].astype(float)
        return rows, None

    def _forecast_daily(self, rows, city=None):
        selected_weeks = rows["forecast_week"].astype(int).tolist()
        daily = self.forecast_daily[self.forecast_daily["forecast_week"].astype(int).isin(selected_weeks)].sort_values("forecast_date").copy()
        result = []
        for _, row in daily.iterrows():
            item = {
                "date": str(row["forecast_date"]), "week": int(row["forecast_week"]),
                "orders": float(row["national_orders"] if city is None else row[city.replace(" ", "_") + "_orders"]),
            }
            if city is None:
                item["national_lower_80"] = float(row["national_lower_80"])
                item["national_upper_80"] = float(row["national_upper_80"])
            result.append(item)
        return result

    def _forecast_national(self, context):
        if context.get("city"):
            return self._forecast_city(dict(context, intent="forecast_city"))
        rows, error = self._forecast_rows(context)
        if error:
            return self._simple(error, context, intent="forecast_national")
        if rows.empty:
            return self._simple("No forecast rows match this scope.", context, intent="forecast_national")
        values = rows["national_orders"].astype(float)
        answer = (
            f"**Forecast, not actual demand:** national night-order forecasts are " +
            ", ".join(f"W{int(row['forecast_week'])} {_fmt_int(row['national_orders'])}" for _, row in rows.iterrows()) +
            f". The {'four-week' if len(rows) == 4 else 'selected-week'} point total is **{_fmt_int(values.sum())}** orders."
        )
        if len(rows) == 4 and context.get("week") is None:
            answer += " Each weekly illustrative scenario range is 3,516–3,615 orders; it is not a calibrated prediction interval."
        if any([context.get("day_night") != "All", context.get("group"), context.get("hour_band")]):
            answer += " Day/night, experiment-group, and hour filters are not applied to this national forecast."
        daily = self._forecast_daily(rows)
        table = [{"Week": f"W{int(row['forecast_week'])}", "Dates": f"{row['week_start']} to {row['week_end']}", "Forecast orders": _fmt_int(row["national_orders"]), "Illustrative scenario": f"{_fmt_int(row['national_scenario_lower'])}–{_fmt_int(row['national_scenario_upper'])}"} for _, row in rows.iterrows()]
        data = [{"week": int(row["forecast_week"]), "national_orders": float(row["national_orders"]), "scenario_lower": float(row["national_scenario_lower"]), "scenario_upper": float(row["national_scenario_upper"])} for _, row in rows.iterrows()]
        return self._response(
            "forecast_national", answer, context,
            "Previous-week seasonal-naive forecast; weekly points are sums of daily forecasts. Scenario ranges are illustrative, not actual demand or calibrated prediction intervals.",
            "Validated Stage 6B forecast aggregate",
            scope="Forecast weeks 9–12 · 23 Nov–20 Dec 2026 · forecast, not actual demand",
            table=table, data=data, daily=daily, metrics={"weekly_forecasts": values.tolist(), "total": float(values.sum())},
            chart={"type": "line", "labels": [item["date"] for item in daily], "values": [item["orders"] for item in daily], "title": "Daily night-demand forecast · Weeks 9–12"},
        )

    def _forecast_city(self, context):
        city = context.get("city")
        if not city:
            return self._simple("Which city forecast would you like: Bengaluru, Mumbai, Gurugram, or Hyderabad?", context, intent="forecast_city")
        rows, error = self._forecast_rows(context, city)
        if error:
            return self._simple(error, context, intent="forecast_city")
        if rows.empty:
            return self._simple("No forecast rows match this scope.", context, intent="forecast_city")
        column = city.replace(" ", "_") + "_orders"
        values = rows[column].astype(float)
        answer = (
            f"**Forecast, not actual demand:** {city} is forecast at " +
            ", ".join(f"W{int(row['forecast_week'])} {_fmt_int(row[column])}" for _, row in rows.iterrows()) +
            f". The point total for the selected forecast weeks is **{_fmt_int(values.sum())}** orders across **{len(rows)}** week(s). "
            "City points reconcile to national totals; no city-specific prediction interval is available."
        )
        if any([context.get("day_night") != "All", context.get("group"), context.get("hour_band")]):
            answer += " Day/night, experiment-group, and hour filters are not applied to this city forecast."
        answer += " Daily ranges in the retained file are national empirical ranges, not city-specific prediction intervals."
        daily = self._forecast_daily(rows, city)
        table = [{"Week": f"W{int(row['forecast_week'])}", "City": city, "Forecast orders": _fmt_int(row[column]), "National orders": _fmt_int(row["national_orders"])} for _, row in rows.iterrows()]
        data = [{"week": int(row["forecast_week"]), "city": city, "forecast_orders": float(row[column]), "national_orders": float(row["national_orders"])} for _, row in rows.iterrows()]
        return self._response(
            "forecast_city", answer, context,
            "Validated city point forecast from the seasonal-naive output; city values reconcile to national. Forecasts are not actual demand.",
            "Validated Stage 6B forecast aggregate",
            scope=f"Forecast weeks 9–12 · {city} · forecast, not actual demand",
            table=table, data=data, daily=daily, metrics={"city": city, "weekly_forecasts": values.tolist(), "total": float(values.sum())},
            chart={"type": "line", "labels": [item["date"] for item in daily], "values": [item["orders"] for item in daily], "title": f"{city} · daily forecast · Weeks 9–12"},
        )

    def _continue_night(self, context):
        context = default_context()
        rows = self._supplemental(dict(context, day_night="All"), group_by="night_day")
        rows = rows.copy()
        rows["primary_per_order"] = rows["primary_margin"] / rows["orders"]
        rows = rows.set_index("night_day")
        day_value = float(rows.loc["day", "primary_per_order"]) if "day" in rows.index else None
        night_value = float(rows.loc["night", "primary_per_order"]) if "night" in rows.index else None
        frequency = self._experiment_row("night_frequency")
        margin = self._experiment_row("primary_margin_per_assigned_user")
        answer = (
            "**Continue only as a controlled, city-specific pilot; do not scale unconditionally.** "
            f"Observed night primary margin/order is {_fmt_inr(night_value, 6)} versus day {_fmt_inr(day_value, 6)}. "
            f"The randomized waiver lifted frequency by {frequency['relative_lift_pct']:+.6f}% but reduced primary margin by {_fmt_inr(margin['absolute_difference'], 6)} per assigned customer. "
            "Contribution margin is not net profit, and termination does not necessarily recover allocated fixed costs."
        )
        table = [
            {"Evidence": "Day primary margin/order", "Value": _fmt_inr(day_value, 6)},
            {"Evidence": "Night primary margin/order", "Value": _fmt_inr(night_value, 6)},
            {"Evidence": "Waiver frequency lift", "Value": f"{frequency['relative_lift_pct']:+.6f}%"},
            {"Evidence": "Waiver primary margin effect / assigned customer", "Value": _fmt_inr(margin["absolute_difference"], 6)},
        ]
        return self._response(
            "continue_night", answer, context,
            "National validated Stage 2/3 evidence. Night/day economics are observational; waiver effects are randomized ITT. Fixed-cost recovery is not guaranteed.",
            "Validated CFO memo and Stage 2/3 metric references",
            scope="National recommendation · validated historical evidence · no filtered causal inference",
            table=table, metrics={"day_primary_per_order": day_value, "night_primary_per_order": night_value, "waiver_frequency_lift_pct": float(frequency["relative_lift_pct"]), "waiver_margin_effect": float(margin["absolute_difference"])},
        )

    def _cfo_recommendation(self, context):
        context = default_context()
        night = self._supplemental(dict(context, day_night="Night"), group_by=None).iloc[0]
        day = self._supplemental(dict(context, day_night="Day"), group_by=None).iloc[0]
        night_margin = float(night["primary_margin"] / night["orders"])
        day_margin = float(day["primary_margin"] / day["orders"])
        frequency = self._experiment_row("night_frequency")
        margin = self._experiment_row("primary_margin_per_assigned_user")
        answer = (
            "**Midnight delivery:** continue only as a controlled, city-specific pilot; do not scale. "
            "**Universal free delivery:** do not continue as a universal waiver; replace it with a targeted, measured fee test. "
            f"Night primary margin/order is {_fmt_inr(night_margin, 6)} versus day {_fmt_inr(day_margin, 6)}; the waiver lifted frequency {frequency['relative_lift_pct']:+.6f}% but had a {_fmt_inr(margin['absolute_difference'], 6)} primary margin effect per assigned customer. "
            "Pause scaling, retain controlled tests, monitor contribution and fixed-cost behavior, and resolve refund/Q10 conventions. Do not claim termination recovers allocated fixed costs."
        )
        table = [
            {"Decision": "Midnight delivery", "Recommendation": "Controlled city-specific pilot; do not scale"},
            {"Decision": "Universal free delivery", "Recommendation": "Do not continue universally; use a targeted measured fee test"},
            {"Decision": "Financial interpretation", "Recommendation": "Contribution margin is not net profit; fixed-cost recovery is not guaranteed"},
        ]
        return self._response(
            "cfo_recommendation", answer, context,
            "Validated CFO memo recommendation using Stage 2/3 evidence. Randomized waiver effects and observational night profitability are kept separate.",
            "Validated CFO memo and Stage 2/3 metric references",
            scope="National CFO recommendation · validated historical evidence · no filtered causal inference",
            table=table, metrics={"night_primary_per_order": night_margin, "day_primary_per_order": day_margin, "waiver_frequency_lift_pct": float(frequency["relative_lift_pct"]), "waiver_margin_effect": float(margin["absolute_difference"])},
        )

    # ------------------------------------------------------------------
    # Follow-up comparisons and public entry point
    # ------------------------------------------------------------------
    def _comparison(self, intent, context):
        base_city = context.get("city")
        other_city = context.get("comparison_city")
        if not other_city:
            return None
        if base_city == other_city:
            return self._simple("Choose a different comparison city so the two scopes are distinct.", context, intent=intent)
        if base_city is None and intent in {"city_net_gmv", "worst_night_margin", "best_on_time"}:
            # A ranking question establishes a useful base city for a later
            # “Compare with …” follow-up instead of comparing all cities to one.
            reference_handler = {
                "city_net_gmv": self._city_net_gmv,
                "worst_night_margin": self._worst_night_margin,
                "best_on_time": self._best_on_time,
            }[intent]
            reference = reference_handler(default_context())
            base_city = reference.get("metrics", {}).get("city")
            if base_city == other_city:
                return self._simple("Choose a different comparison city so the two scopes are distinct.", context, intent=intent)
        labels = [base_city or "All cities", other_city]
        contexts = [dict(context, city=base_city, comparison_city=None), dict(context, city=other_city, comparison_city=None)]

        def values_for(ctx):
            frame = self._frame(ctx)
            summary = metric_summary(frame)
            supplemental = self._supplemental(ctx)
            night_ctx = dict(ctx, day_night="Night")
            day_ctx = dict(ctx, day_night="Day")
            night_summary = metric_summary(self._frame(night_ctx))
            day_summary = metric_summary(self._frame(day_ctx))
            night_supplemental = self._supplemental(night_ctx)
            gross = float(supplemental["gross_gmv"].iloc[0]) if not supplemental.empty else None
            refunded = -float(supplemental["refund_gmv"].iloc[0]) if not supplemental.empty else None
            return {
                "orders": summary["orders"],
                "aov": summary["aov"],
                "primary_margin_per_order": summary["primary_margin_per_order"],
                "on_time_rate": summary["on_time_rate"],
                "on_time_orders": summary["on_time_orders"],
                "net_gmv": float(supplemental["net_gmv"].iloc[0]) if not supplemental.empty else None,
                "gross_gmv": gross, "refunded_gmv": refunded,
                "refund_rate_pct": 100 * refunded / gross if gross else None,
                "night_orders": int((frame["night_day"] == "night").sum()) if not frame.empty else 0,
                "night_share_pct": 100 * int((frame["night_day"] == "night").sum()) / summary["orders"] if summary["orders"] else None,
                "night_repeat_rate_pct": night_summary["repeat_rate"] * 100 if night_summary["repeat_rate"] is not None else None,
                "night_repeat_customers": night_summary["repeat_customers"],
                "night_customers": night_summary["customers_with_orders"],
                "night_primary_margin_per_order": night_summary["primary_margin_per_order"],
                "night_refund_per_order": float(night_supplemental["refund_adjusted_margin"].iloc[0] / night_supplemental["orders"].iloc[0]) if not night_supplemental.empty else None,
                "day_primary_margin_per_order": day_summary["primary_margin_per_order"],
                "day_orders": day_summary["orders"], "night_population_orders": night_summary["orders"],
            }

        values = [values_for(ctx) for ctx in contexts]
        data = [dict({"scope": label}, **value) for label, value in zip(labels, values)]

        if intent == "delivered_orders":
            answer = f"**{labels[0]}: {values[0]['orders']:,} delivered orders; {labels[1]}: {values[1]['orders']:,} delivered orders.**"
            table = [{"Scope": label, "Delivered orders": _fmt_int(value["orders"])} for label, value in zip(labels, values)]
        elif intent == "night_share":
            answer = "; ".join(f"**{label}: {_fmt_pct(value['night_share_pct'])}** ({value['night_orders']:,}/{value['orders']:,})" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "Night orders": _fmt_int(value["night_orders"]), "Night share": _fmt_pct(value["night_share_pct"])} for label, value in zip(labels, values)]
        elif intent == "city_net_gmv":
            answer = "; ".join(f"**{label}: {_fmt_inr(value['net_gmv'])} net GMV**" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "Net GMV": _fmt_inr(value["net_gmv"])} for label, value in zip(labels, values)]
        elif intent == "worst_night_margin":
            answer = "; ".join(f"**{label}: {_fmt_inr(value['night_primary_margin_per_order'], 6)} primary night margin/order**" for label, value in zip(labels, values)) + ". Observational comparison."
            table = [{"Scope": label, "Night orders": _fmt_int(value["night_population_orders"]), "Primary margin/order": _fmt_inr(value["night_primary_margin_per_order"], 6), "Refund-adjusted/order": _fmt_inr(value["night_refund_per_order"], 6)} for label, value in zip(labels, values)]
        elif intent == "aov":
            answer = "; ".join(f"**{label}: {_fmt_inr(value['aov'], 6)} AOV**" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "AOV": _fmt_inr(value["aov"], 6)} for label, value in zip(labels, values)]
        elif intent == "night_repeat":
            answer = "; ".join(f"**{label}: {_fmt_pct(value['night_repeat_rate_pct'])}** night repeat rate" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Repeat customers": _fmt_int(value["night_repeat_customers"]), "Customers with night orders": _fmt_int(value["night_customers"]), "Repeat rate": _fmt_pct(value["night_repeat_rate_pct"])} for label, value in zip(labels, values)]
        elif intent == "profitability_comparison":
            answer = "; ".join(f"**{label}: day {_fmt_inr(value['day_primary_margin_per_order'], 6)}, night {_fmt_inr(value['night_primary_margin_per_order'], 6)} primary margin/order**" for label, value in zip(labels, values)) + ". These are observational comparisons."
            table = [{"Scope": label, "Day orders": _fmt_int(value["day_orders"]), "Day primary/order": _fmt_inr(value["day_primary_margin_per_order"], 6), "Night orders": _fmt_int(value["night_population_orders"]), "Night primary/order": _fmt_inr(value["night_primary_margin_per_order"], 6), "Night refund-adjusted/order": _fmt_inr(value["night_refund_per_order"], 6)} for label, value in zip(labels, values)]
        elif intent == "best_on_time":
            answer = "; ".join(f"**{label}: {_fmt_pct(value['on_time_rate'] * 100 if value['on_time_rate'] is not None else None)} on-time**" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "On-time orders": _fmt_int(value["on_time_orders"]), "On-time rate": _fmt_pct(value["on_time_rate"] * 100 if value["on_time_rate"] is not None else None)} for label, value in zip(labels, values)]
        elif intent == "refund_rate":
            answer = "; ".join(f"**{label}: {_fmt_pct(value['refund_rate_pct'])} refund rate**" for label, value in zip(labels, values)) + "."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "Gross GMV": _fmt_inr(value["gross_gmv"]), "Refunded GMV": _fmt_inr(value["refunded_gmv"]), "Refund rate": _fmt_pct(value["refund_rate_pct"])} for label, value in zip(labels, values)]
        else:
            answer = f"Comparison complete for **{labels[0]}** versus **{labels[1]}**; supporting aggregate metrics are shown."
            table = [{"Scope": label, "Orders": _fmt_int(value["orders"]), "AOV": _fmt_inr(value["aov"], 6)} for label, value in zip(labels, values)]
        return self._response(
            intent, answer, context,
            "Independent aggregate calculations for each city scope; no customer/order records or subgroup causal inference.",
            "Validated dashboard and Stage 2 aggregate metric layer",
            table=table, data=data, metrics={"comparison": labels, "orders": [value["orders"] for value in values]},
        )

    def ask(self, text, context=None):
        """Return one deterministic aggregate response and updated session context."""
        ctx = default_context() if context is None else dict(context)
        for key in DEFAULT_CONTEXT:
            ctx.setdefault(key, DEFAULT_CONTEXT[key])
        if not ctx.get("day_night"):
            ctx["day_night"] = "All"
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            return self._simple("Please enter a non-empty question of up to 500 characters.", ctx, status="invalid")
        raw = text.strip()
        lower = raw.lower()
        # Reject code, SQL, external requests, and record-level requests without
        # executing or echoing the input.
        if re.search(r"\b(?:select|drop|delete|insert|update|eval|exec|import|subprocess)\b|https?://|\bc\d{6}\b|\bo\d{7}\b|(?:^|\s)/[A-Za-z0-9_.-]+", lower) or re.search(r"\b(?:customer|order)\s+(?:id\s*)?[a-z]?\d{4,}\b", lower):
            return self._simple("I can only answer with approved aggregate metrics. I cannot execute code/SQL or expose customer/order records.", ctx, status="unsupported")
        if re.search(r"\b(?:customer|order)\s+(?:records?|details|data|individual)\b", lower):
            return self._simple("I can only return aggregate metrics, not individual customer or order records.", ctx, status="unsupported")
        if re.search(r"\b(?:reset|clear)\s+(?:chat\s+)?filters?\b|\ball filters?\b", lower):
            fresh = default_context()
            return self._response("reset", "Conversation filters have been reset. Ask a new question or choose a suggested question.", fresh, "No analytical calculation; context reset only.", "Guided deterministic assistant", scope=self._scope(fresh), status="answer")
        normalized = self._normalize(raw)
        invalid_hour = re.search(r"\bhour\s*(\d{1,3})\b", normalized)
        if invalid_hour and int(invalid_hour.group(1)) > 23:
            return self._simple("Hour bands must be between hour 0 and hour 23. Please choose a valid hour.", ctx, status="invalid")
        invalid_range = re.search(r"\b(\d{1,3}):00\s*-\s*(\d{1,3}):00\b", normalized)
        if invalid_range and (int(invalid_range.group(1)) > 23 or int(invalid_range.group(2)) > 24):
            return self._simple("Please choose a valid one-hour band between 00:00 and 24:00.", ctx, status="invalid")
        followup = self._is_followup(normalized)
        if followup and not ctx.get("intent") and re.fullmatch(r"only\s+(?:night|day)\s+orders?", normalized):
            followup = False
        # A supplied context is the current session scope. Complete questions
        # keep its filters but start a new topic; explicit follow-ups also keep
        # the prior topic. Clear conversation/reset filters starts fresh.
        base_context = dict(ctx)
        if not followup:
            base_context["intent"] = None
            base_context["comparison_city"] = None
        if followup and not base_context.get("intent"):
            updated = self._update_context(normalized, base_context)
            return self._simple("What metric would you like for that follow-up? Ask a complete question first, such as ‘How many orders were delivered?’", updated, intent=None)
        updated = self._update_context(normalized, base_context)
        recognized = self._recognize(normalized)
        # Do not silently ignore an unknown city in a city-specific request.
        unknown_city = self._unknown_city_phrase(normalized)
        if unknown_city and (recognized in (None, "delivered_orders") or followup):
            return self._simple(
                "I only have validated aggregates for Bengaluru, Mumbai, Gurugram, and Hyderabad. Please choose one of those cities or reset the scope.",
                updated, status="clarification",
            )
        if updated["week"] is not None and updated["week"] not in self.domains["weeks"]:
            week_topic = recognized or base_context.get("intent")
            is_forecast_week = updated["week"] in {9, 10, 11, 12} and week_topic in {"forecast_national", "forecast_city"}
            if not is_forecast_week:
                return self._simple(
                    "Historical filters use weeks 1–8. Forecast weeks are 9–12; please choose a valid week or reset the scope.",
                    updated, status="invalid",
                )
        if followup and base_context.get("intent"):
            # A follow-up normally reuses the prior metric. An explicit new
            # analytical topic (for example significance or refund rate) takes
            # over, while city/week/night-only follow-ups retain it.
            topic_switch = recognized is not None and (
                recognized != "delivered_orders"
                or re.search(r"\b(?:how many|order count|delivered orders?)\b", normalized)
            )
            intent = recognized if topic_switch else base_context["intent"]
        else:
            intent = recognized
            if intent is None and re.fullmatch(r"only\s+(night|day)\s+orders?", normalized):
                intent = "delivered_orders"
                updated["day_night"] = "Night" if "night" in normalized else "Day"
        if intent is None:
            return self._simple("I do not have an approved answer for that request. Please rephrase using a supported metric or choose a suggested question.", updated, status="unsupported")
        if intent in {"ambiguous_margin", "ambiguous_order_value"}:
            if intent == "ambiguous_margin":
                message = "Which margin would you like: day versus night profitability, city night margin, or experiment profitability?"
            else:
                message = "Do you mean average order value (AOV) or total order GMV?"
            return self._simple(message, updated, intent=None)
        if intent == "forecast_national" and not followup and not self._extract_city(normalized):
            # A complete national-forecast question starts nationally unless it
            # explicitly names a city; an entity-only follow-up can subsequently
            # select a city forecast.
            updated["city"] = None
        if intent == "night_share" and (not followup or recognized == "night_share"):
            # “Night share” is a ratio over all orders, not a Night-only filter.
            # An explicit “Only night orders” follow-up still applies Night.
            updated["day_night"] = "All"
        if intent == "daytime_night_users":
            # The question topic is not a day/night filter.
            updated["day_night"] = "All"
        if intent in {"night_repeat", "worst_night_margin"}:
            # These metrics are explicitly defined on the night population.
            updated["day_night"] = "Night"
        if updated.get("comparison_city") and intent in {
            "delivered_orders", "night_share", "city_net_gmv", "worst_night_margin", "aov",
            "night_repeat", "profitability_comparison", "best_on_time", "refund_rate",
        }:
            comparison = self._comparison(intent, updated)
            if comparison is not None:
                comparison["context"] = dict(updated)
                comparison["context"]["intent"] = comparison["intent"]
                return comparison
        handlers = {
            "delivered_orders": self._delivered_orders,
            "night_share": self._night_share,
            "city_net_gmv": self._city_net_gmv,
            "worst_night_margin": self._worst_night_margin,
            "aov": self._aov,
            "night_repeat": self._night_repeat,
            "profitability_comparison": self._profitability_comparison,
            "best_on_time": self._best_on_time,
            "refund_rate": self._refund_rate,
            "duplicates_removed": lambda c: self._quality_response("duplicates_removed", c),
            "raw_utc_rows": lambda c: self._quality_response("raw_utc_rows", c),
            "experiment_frequency": self._experiment_frequency,
            "experiment_profitability": self._experiment_profitability,
            "experiment_frequency_profitability": self._experiment_frequency_profitability,
            "experiment_significance": self._experiment_significance,
            "novelty_effect": self._novelty_effect,
            "daytime_night_users": self._daytime_night_users,
            "forecast_national": self._forecast_national,
            "forecast_city": self._forecast_city,
            "continue_night": self._continue_night,
            "cfo_recommendation": self._cfo_recommendation,
        }
        handler = handlers.get(intent)
        if handler is None:
            return self._simple("That request is not supported by the approved aggregate functions.", updated, intent=intent, status="unsupported")
        try:
            response = handler(updated)
        except (ValueError, KeyError, IndexError, duckdb.Error) as error:
            # Do not expose internal paths, SQL, credentials, or raw input.
            return self._simple("I could not calculate that aggregate with the current scope. Please broaden or reset the filters and try again.", updated, intent=intent, status="unsupported")
        response["context"] = dict(updated)
        response["context"]["intent"] = response["intent"]
        return response
