"""Validation beyond types: ranges and cross-field rules.

Each failed check becomes an ``Issue``. Issues always force ``needs_review``;
issues with ``caps_confidence`` also cap the confidence of the fields they
implicate (we know something is wrong with them, just not exactly what).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from .grounding import source_lines
from .normalize import squash

MAX_ABS_AMOUNT = 50_000_000.0      # larger than any single CO we expect; configurable
MAX_ABS_SCHEDULE_DAYS = 730        # +/- two years
MIN_DATE = date(1990, 1, 1)
FUTURE_DATE_SLACK = timedelta(days=60)
AMOUNT_TOLERANCE = 1.00            # dollars; rounding in source documents
LARGE_CO_FRACTION = 0.5            # |amount| > 50% of prior contract sum is unusual

# Words that make an amount an estimate rather than a firm price.
_ESTIMATE_WORDS = re.compile(
    r"\b(?:approx(?:imately|\.)?|estimated?|est\.|roughly|not[\s-]+to[\s-]+exceed|nte|tbd|to\s+be\s+determined"
    r"|subject\s+to\s+(?:final|change|confirmation|pricing|review|verification|adjustment)|budgetary"
    r"|rough\s+order\s+of\s+magnitude)\b|\b(?:about|around|up\s+to)\s+\$"
)
_NEG_WORDS = re.compile(r"\b(?:decrease[ds]?|deduct(?:ion|ive|ed)?|credit(?:ed)?|reduc(?:e|ed|tion)|less)\b")
_POS_WORDS = re.compile(r"\b(?:increase[ds]?|add(?:s|ed|ition|itional)?|extra)\b")


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    fields: tuple[str, ...] = ()
    caps_confidence: bool = True


def _money(v: float) -> str:
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


def check(values: dict[str, Any], context: dict[str, Any], evidence: dict[str, str | None],
          *, doc_text: str = "", today: date | None = None) -> list[Issue]:
    today = today or date.today()
    issues: list[Issue] = []
    amount = values.get("amount")
    days = values.get("schedule_impact_days")
    d = values.get("date")
    con = values.get("change_order_number")

    # ---- ranges ---------------------------------------------------------
    if amount is not None and abs(amount) > MAX_ABS_AMOUNT:
        issues.append(Issue("amount_out_of_range", f"amount {_money(amount)} exceeds the {_money(MAX_ABS_AMOUNT)} plausibility limit", ("amount",)))
    if days is not None and abs(days) > MAX_ABS_SCHEDULE_DAYS:
        issues.append(Issue("schedule_out_of_range", f"schedule impact of {days} days is outside +/-{MAX_ABS_SCHEDULE_DAYS}", ("schedule_impact_days",)))
    if d is not None and not (MIN_DATE <= d <= today + FUTURE_DATE_SLACK):
        issues.append(Issue("date_out_of_range", f"date {d.isoformat()} is implausible (before {MIN_DATE.year} or in the future)", ("date",)))
    if con is not None and (not re.search(r"\d", con) or len(con) > 20):
        issues.append(Issue("change_order_number_format", f"change order number {con!r} does not look like an identifier", ("change_order_number",)))

    # ---- cross-field ----------------------------------------------------
    before, after = context.get("contract_sum_before"), context.get("contract_sum_after")
    if amount is not None and before is not None and after is not None:
        if abs(before + amount - after) > AMOUNT_TOLERANCE:
            issues.append(Issue(
                "contract_sum_mismatch",
                f"contract sum before ({_money(before)}) + amount ({_money(amount)}) = {_money(before + amount)}, "
                f"but the document's new contract sum is {_money(after)}",
                ("amount",),
            ))
    if amount is not None and before and abs(amount) > LARGE_CO_FRACTION * abs(before):
        issues.append(Issue("amount_large_vs_contract", f"amount {_money(amount)} is more than {LARGE_CO_FRACTION:.0%} of the prior contract sum {_money(before)}", ("amount",)))

    items = [x for x in context.get("line_item_amounts") or [] if isinstance(x, (int, float))]
    if amount is not None and len(items) >= 2:
        total = round(sum(items), 2)
        if abs(abs(total) - abs(amount)) > AMOUNT_TOLERANCE:
            issues.append(Issue("line_items_mismatch", f"line items sum to {_money(total)} but the amount is {_money(amount)}", ("amount",)))

    oc, rc = context.get("original_completion_date"), context.get("revised_completion_date")
    if days is not None and isinstance(oc, date) and isinstance(rc, date):
        delta = (rc - oc).days
        if delta != days:
            issues.append(Issue("completion_dates_mismatch", f"completion date moves {oc.isoformat()} -> {rc.isoformat()} ({delta} days) but schedule impact is {days} days", ("schedule_impact_days",)))

    ev = squash(evidence.get("amount") or "")
    if amount is not None and ev:
        neg_lang = bool(_NEG_WORDS.search(ev))
        marked_neg = bool(re.search(r"\(\s*\$?\s*[\d,]+(?:\.\d+)?\s*\)|-\s*\$|\$\s*-", ev))
        if amount > 0 and (neg_lang or marked_neg) and not _POS_WORDS.search(ev):
            issues.append(Issue("amount_sign", f"amount is positive but its source text reads as a decrease/credit: {evidence['amount']!r}", ("amount",)))
        elif amount < 0 and _POS_WORDS.search(ev) and not (neg_lang or marked_neg):
            issues.append(Issue("amount_sign", f"amount is negative but its source text reads as an increase: {evidence['amount']!r}", ("amount",)))

    # An estimate is extracted as stated but always goes to a human. The value
    # itself may be exactly right, so confidence is not capped.
    around = source_lines(evidence.get("amount"), doc_text) or evidence.get("amount") or ""
    if amount is not None and (m := _ESTIMATE_WORDS.search(squash(around))):
        issues.append(Issue("amount_is_estimate", f"amount is stated as an estimate ({m.group(0)!r}): {around.strip()!r}",
                            ("amount",), caps_confidence=False))

    months = context.get("schedule_in_months")
    if months:
        detail = "no day count was extracted" if days is None else f"{days} days is a conversion, not stated"
        issues.append(Issue("schedule_in_months", f"time change is stated in months ({months!r}); a month is not a fixed number of days, {detail}",
                            ("schedule_impact_days",)))

    return issues


_VALIDATOR: Draft202012Validator | None = None


def schema_errors(output: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    global _VALIDATOR
    if _VALIDATOR is None or _VALIDATOR.schema is not schema:
        _VALIDATOR = Draft202012Validator(schema, format_checker=FormatChecker())
    return [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in _VALIDATOR.iter_errors(output)]
