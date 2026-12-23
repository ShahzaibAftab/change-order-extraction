"""Deterministic, label-driven extractor.

Two jobs:
  1. An independent second opinion. Agreement between this extractor and the
     LLM is the strongest confidence signal we have, *because* the two fail in
     different ways (regexes miss things; LLMs misread or invent things).
  2. A fallback when no LLM is configured or the LLM call fails.

It is tuned for precision, not recall: when a pattern is not clearly present
it returns nothing rather than a weak candidate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .normalize import NUM_ALT, duration_to_days, find_dates, find_money, parse_status, squash

FLAGS = re.I | re.M

# A value cell ends at 2+ spaces (next column in a PDF layout dump) or EOL.
_CELL = r"(?P<v>[^\s].*?)(?=\s{2,}|\s*$)"
_SEP = r"\s*(?:[:#\-]\s*|\s{2,})"
_MONEY = r"(?P<m>\(?\s*-?\s*(?:\$|USD\s?)\s*-?\s*[\d,]+(?:\.\d{1,2})?\s*\)?(?:\s*CR\b)?)"


@dataclass
class Candidate:
    value: Any
    evidence: str


@dataclass
class RulesResult:
    fields: dict[str, Candidate] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)
    context_evidence: dict[str, str] = field(default_factory=dict)


def _line_at(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return text[start : end if end != -1 else len(text)].strip()


def _first(patterns: list[str], text: str, *, skip_line: str | None = None):
    for pat in patterns:
        for m in re.finditer(pat, text, FLAGS):
            line = _line_at(text, m.start())
            if skip_line and re.search(skip_line, line, re.I):
                continue
            return m, line
    return None, None


def _clean_value(v: str) -> str | None:
    v = v.strip().strip(" ,;:-_|")
    if v.endswith(".") and not re.search(r"\b(?:inc|co|corp|ltd|llc|jr|sr|no|dept|assoc|bros|st|ave|blvd)\.$", v, re.I):
        v = v[:-1].rstrip()
    if not v or re.fullmatch(r"[_\-. ]+", v) or v.lower() in {"n/a", "na", "none", "tbd", "-"}:
        return None
    return v


def _project_name(text: str) -> Candidate | None:
    pat = rf"^\s*(?:project|job)(?:\s+(?:name|title))?(?!\s*(?:no\b|number|#|manager|mgr|id\b|engineer|location|address)){_SEP}{_CELL}"
    m, line = _first([pat], text)
    if m and (v := _clean_value(m["v"])) and not re.match(r"(?i)(no|number|#)\b", v):
        return Candidate(v, line)
    return None


def _contract_number(text: str) -> Candidate | None:
    pats = [
        r"\bcontract\s*(?:no\.?|number|num\.?|#|id)\s*[:#.]?\s*(?P<v>[A-Z0-9][A-Z0-9\-/.]*\d[A-Z0-9\-/.]*|\d[A-Z0-9\-/.]*)",
        r"\bcontract\s*:\s*(?P<v>[A-Z]{0,6}-?\d[A-Z0-9\-/.]{2,})\b",
    ]
    m, line = _first(pats, text)
    if m and (v := _clean_value(m["v"])):
        return Candidate(v, line)
    return None


def _change_order_number(text: str) -> Candidate | None:
    pats = [
        r"\bchange\s*order\s*(?:no\.?|number|num\.?|#)\s*[:#.]?\s*(?P<v>[A-Z]{0,4}-?\d+[A-Z0-9\-]*)",
        r"\bc\.?\s?o\.?\s*(?:no\.?|number|#)\s*[:#.]?\s*(?P<v>[A-Z]{0,4}-?\d+[A-Z0-9\-]*)",
        r"\bchange\s*order\s+(?P<v>\d+[A-Z]?)\b",
        r"(?<![A-Z])(?P<v>CO[-\s#]*\d+[A-Z]?)\b",
    ]
    m, line = _first(pats, text, skip_line=r"through|thru|\blog\b|included|previous|prior")
    if m and (v := _clean_value(m["v"])):
        return Candidate(v, line)
    return None


_NOT_DOC_DATE = r"contract\s+date|date\s+of\s+(?:the\s+)?contract|completion|substantial|signature|signed|\bby\b|due|start|commence|received|invoice|period"


def _date(text: str) -> Candidate | None:
    pat = r"(?:^|\s{2,}|\b)(?:change\s+order\s+date|date\s+of\s+issuance|issue\s+date|date\s+issued|date|dated|sent)\s*[:\-]?\s*(?P<v>[^\n]{4,40})"
    for m in re.finditer(pat, text, FLAGS):
        line = _line_at(text, m.start())
        if re.search(_NOT_DOC_DATE, line, re.I):
            continue
        dates = find_dates(m["v"])
        if dates:
            return Candidate(dates[0].isoformat(), line)
    return None


def _requested_by(text: str) -> Candidate | None:
    pat = rf"\b(?:requested|initiated|originated)\s+by{_SEP}{_CELL}"
    m, line = _first([pat], text)
    if m and (v := _clean_value(m["v"])):
        return Candidate(v, line)
    return None


_LABEL_LINE = re.compile(r"^\s*[A-Z][A-Za-z ./#]{1,40}:\s")


def _description(text: str) -> Candidate | None:
    pat = r"^\s*(?:description(?:\s+of\s+(?:the\s+)?(?:change|work|change\s+order))?|scope\s+of\s+(?:the\s+)?(?:change|work)|the\s+contract\s+is\s+changed\s+as\s+follows)\s*[:\-]?\s*(?P<v>.*)$"
    m = re.search(pat, text, FLAGS)
    if not m:
        return None
    parts = [m["v"].strip()] if m["v"].strip() else []
    for line in text[m.end() :].split("\n")[1:]:
        if not line.strip():
            if parts:
                break
            continue
        if _LABEL_LINE.match(line) or re.search(r"\$\s*[\d,]+", line) and parts:
            break
        parts.append(line.strip())
        if sum(map(len, parts)) > 400:
            break
    v = _clean_value(" ".join(parts))
    return Candidate(v, v) if v and len(v) >= 8 else None


_NEG_WORDS = r"decrease|deduct|credit|reduc|reduction|less"
_EXCLUDE_AMOUNT_LINE = r"previous|prior|original|revised|new\s+contract|adjusted|retain|retention|balance|due|paid|to\s+date|including\s+this"


def _amount(text: str) -> Candidate | None:
    flat = squash(text)
    # AIA-style sentence: "The Contract Sum will be increased by this Change Order in the amount of $X"
    m = re.search(
        r"contract\s+sum\s+will\s+be\s+(?P<dir>increased|decreased|unchanged)(?:\s+by\s+this\s+change\s+order)?(?:\s+in\s+the\s+amount\s+of|\s+by)?\s*(?P<m>\(?-?\s*\$\s*-?[\d,]+(?:\.\d{1,2})?\)?)?",
        flat,
    )
    if m:
        if m["dir"] == "unchanged":
            return Candidate(0.0, m.group(0))
        if m["m"]:
            vals = find_money(m["m"])
            if vals:
                v = abs(vals[0])
                return Candidate(-v if m["dir"] == "decreased" else v, m.group(0))
    m = re.search(r"\bcontract\s+sum\s*[:\-]\s*(?:no\s+change|unchanged|none)\b", flat)
    if m:
        return Candidate(0.0, m.group(0))
    labels = [
        rf"\b(?:change\s+order\s+(?:amount|total|value|sum)|amount\s+of\s+(?:this\s+)?change(?:\s+order)?|total\s+(?:change\s+order\s+)?amount|net\s+change(?:\s+(?:by|in|to)\s+this\s+change\s+order)?|co\s+amount|total\s+(?:this\s+)?change\s+order|this\s+change\s+order|total\s+credit|total\s+add|cost\s+of\s+change)\s*[:\-]?\s*{_MONEY}",
        rf"\b(?:credit|deduct)\s+(?:of|amount)?\s*[:\-]?\s*{_MONEY}",
    ]
    for pat in labels:
        for mm in re.finditer(pat, text, FLAGS):
            line = _line_at(text, mm.start())
            if re.search(_EXCLUDE_AMOUNT_LINE, line, re.I):
                continue
            vals = find_money(mm["m"])
            if not vals:
                continue
            v = vals[0]
            ctx = mm.group(0)
            if v > 0 and re.search(_NEG_WORDS, ctx, re.I):
                v = -v
            return Candidate(v, line)
    return None


# "five (5) calendar days", "2 weeks": the unit is required, so a bare number
# after "extended by" is never read as days.
_DURATION = r"(?:[a-z\-]+\s*)?\(?(?P<n>\d+)\)?\s*(?:calendar\s+|working\s+|business\s+)?(?P<unit>days?|weeks?|months?)\b"


def _days(m: re.Match, negative: bool) -> int | None:
    days = duration_to_days(int(m["n"]), m["unit"])  # months -> None: no fixed length
    if days is None:
        return None
    return -days if negative else days


def _schedule(text: str) -> Candidate | None:
    flat = squash(text)
    m = re.search(r"contract\s+time\s+will\s+be\s+unchanged", flat)
    if m:
        return Candidate(0, m.group(0))
    m = re.search(rf"contract\s+time\s+will\s+be\s+(?P<dir>increased|decreased|extended|reduced)(?:\s+by)?\s*{_DURATION}", flat)
    if m:
        d = _days(m, m["dir"] in ("decreased", "reduced"))
        return Candidate(d, m.group(0)) if d is not None else None
    m = re.search(
        r"(?:schedule\s+impact|time\s+extension|contract\s+time\s+(?:change|adjustment|extension|impact)|days?\s+added|change\s+in\s+contract\s+time|time\s+impact)"
        r"\s*[:\-]?\s*(?P<sign>[+-])?\s*(?P<n>\d+)\s*(?:(?:calendar\s+|working\s+|business\s+)?(?P<unit>days?|weeks?|months?)\b)?",
        flat,
    )
    if m:
        d = _days(m, m["sign"] == "-")
        return Candidate(d, m.group(0)) if d is not None else None
    m = re.search(
        r"(?:schedule\s+impact|time\s+extension|contract\s+time|time\s+impact|change\s+in\s+contract\s+time)\s*[:\-]\s*(?:none|no\s+change|n/?a\b|0\b|unchanged)",
        flat,
    )
    if m:
        return Candidate(0, m.group(0))
    m = re.search(r"\bno\s+(?:change|impact|adjustment)\s+(?:to|in|on)\s+(?:the\s+)?(?:contract\s+time|schedule|completion\s+date)", flat)
    if m:
        return Candidate(0, m.group(0))
    m = re.search(rf"\b(?P<dir>extended|reduced|extension|reduction)\s+(?:of|by)\s+{_DURATION}", flat)
    if m:
        d = _days(m, m["dir"].startswith("reduc"))
        return Candidate(d, m.group(0)) if d is not None else None
    return None


# A time change stated in months: not convertible to days without guessing.
_MONTHS_CHANGE = re.compile(
    rf"\b(?:extend\w*|extension|increas\w*|reduc\w*|decreas\w*|delay\w*|add\w*)\b[^.\n]{{0,40}}?\b(?:{NUM_ALT})\s*(?:\(\s*\d+\s*\)\s*)?months?\b"
)


def _status(text: str) -> Candidate | None:
    m = re.search(r"^\s*(?:status|approval\s+status|co\s+status)\s*[:\-]\s*(?P<v>[A-Za-z ]{3,40})", text, FLAGS)
    if m and (st := parse_status(m["v"])):
        return Candidate(st, _line_at(text, m.start()))
    m = re.search(r"^\s*[*#=\[]*\s*(?P<v>APPROVED|REJECTED|DENIED|DISAPPROVED)\s*[*#=\]]*\s*$", text, re.M)
    if m:
        return Candidate(parse_status(m["v"]), m.group(0).strip())
    return None


def _context(text: str, result: RulesResult) -> None:
    flat = squash(text)
    pats = {
        "contract_sum_before": r"(?:contract\s+sum\s+prior\s+to\s+this\s+change\s+order|contract\s+sum\s+before\s+this\s+change(?:\s+order)?)\s*(?:was|is)?\s*[:\-]?\s*(?P<m>\$\s*[\d,]+(?:\.\d{1,2})?)",
        "contract_sum_after": r"(?:new\s+contract\s+sum(?:\s+including\s+this\s+change\s+order)?|revised\s+contract\s+(?:sum|amount|value)|adjusted\s+contract\s+(?:sum|amount))\s*(?:will\s+be|is)?\s*[:\-]?\s*(?P<m>\$\s*[\d,]+(?:\.\d{1,2})?)",
    }
    for key, pat in pats.items():
        m = re.search(pat, flat)
        if m and (vals := find_money(m["m"])):
            result.context[key] = vals[0]
            result.context_evidence[key] = m.group(0)
    for key, pat in {
        "original_completion_date": r"original\s+(?:substantial\s+)?completion\s+date\s*[:\-]?\s*(?:was|is)?\s*(?P<v>[^\n]{6,30})",
        "revised_completion_date": r"(?:revised|new|adjusted)\s+(?:substantial\s+)?completion\s+date\s*[:\-]?\s*(?:will\s+be|is)?\s*(?P<v>[^\n]{6,30})",
    }.items():
        m = re.search(pat, text, re.I)
        if m and (d := find_dates(m["v"])):
            result.context[key] = d[0].isoformat()
            result.context_evidence[key] = m.group(0).strip()
    items = _line_items(text)
    if items:
        result.context["line_item_amounts"] = items
    m = _MONTHS_CHANGE.search(flat)
    if m:
        result.context["schedule_in_months"] = m.group(0)


_TOTAL_LINE = re.compile(r"^\s*(?:grand\s+|net\s+)?total\b|^\s*total\s+(?:change\s+order|credit|add|request)", re.I)
_SUBTOTAL = re.compile(r"sub\s*-?\s*tota", re.I)
_ENDS_WITH_MONEY = re.compile(r"(\(?\s*-?\s*\$\s*-?\s*[\d,]+(?:\.\d{1,2})?\s*\)?)\s*(?:CR|credit)?\s*$", re.I)


def _line_items(text: str) -> list[float]:
    """Amounts on the lines directly above the first 'Total ... $X' line."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if not (_TOTAL_LINE.search(line) and _ENDS_WITH_MONEY.search(line)):
            continue
        items: list[float] = []
        for prev in reversed(lines[:i]):
            if re.fullmatch(r"[\s\-_=.]*", prev):
                if items:
                    break
                continue  # separator rule above the total
            if _SUBTOTAL.search(prev):
                continue
            m = _ENDS_WITH_MONEY.search(prev)
            if not m:
                break
            vals = find_money(m.group(1))
            if vals:
                items.append(vals[0])
        return list(reversed(items)) if len(items) >= 2 else []
    return []


_EXTRACTORS = {
    "project_name": _project_name,
    "contract_number": _contract_number,
    "change_order_number": _change_order_number,
    "date": _date,
    "requested_by": _requested_by,
    "description": _description,
    "amount": _amount,
    "schedule_impact_days": _schedule,
    "approval_status": _status,
}


def extract(text: str) -> RulesResult:
    result = RulesResult()
    for name, fn in _EXTRACTORS.items():
        cand = fn(text)
        if cand is not None and cand.value is not None:
            result.fields[name] = cand
    _context(text, result)
    return result
