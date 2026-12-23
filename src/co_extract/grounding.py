"""Check that an LLM answer is actually supported by the document.

Two questions per field:
  1. Does the quoted evidence occur in the document?   (catches invented quotes)
  2. Can the value be read off that evidence?          (catches misreadings and
     values the model computed or remembered rather than copied)

Result levels, from strongest to weakest:
  "verified"    evidence is in the document AND the value is consistent with it
  "quote_only"  evidence is in the document but the value can't be read off it
                (e.g. a derived number, a paraphrased description)
  "unsupported" evidence is missing or not found in the document
"""

from __future__ import annotations

import difflib
import re
from datetime import date
from typing import Any

from .normalize import (
    canonical_id,
    canonical_text,
    content_words,
    find_dates,
    find_day_counts,
    find_money,
    find_numbers,
    squash,
    status_words_in,
)

VERIFIED, QUOTE_ONLY, UNSUPPORTED = "verified", "quote_only", "unsupported"

FUZZY_MIN = 0.90  # share of evidence characters that must match the document


def locate(evidence: str | None, doc_squashed: str) -> bool:
    """Is ``evidence`` in the document (whitespace/case-insensitive, OCR-tolerant)?"""
    if not evidence:
        return False
    ev = squash(evidence)
    if not ev:
        return False
    if ev in doc_squashed:
        return True
    # Models sometimes join a label and a value from two lines or drop an
    # ellipsis; accept if every "..."-separated piece is present.
    pieces = [p.strip() for p in re.split(r"\.{3}|…", ev) if p.strip()]
    if len(pieces) > 1 and all(p in doc_squashed for p in pieces):
        return True
    if len(ev) < 12:
        return False
    # Fuzzy: compare against the window around the longest exact match.
    sm = difflib.SequenceMatcher(None, doc_squashed, ev, autojunk=False)
    m = sm.find_longest_match(0, len(doc_squashed), 0, len(ev))
    if m.size == 0:
        return False
    lo = max(0, m.a - m.b - 10)
    hi = min(len(doc_squashed), m.a + (len(ev) - m.b) + 10)
    window = doc_squashed[lo:hi]
    matched = sum(b.size for b in difflib.SequenceMatcher(None, window, ev, autojunk=False).get_matching_blocks())
    return matched / len(ev) >= FUZZY_MIN


def source_lines(evidence: str | None, doc_text: str) -> str | None:
    """The full document line(s) containing ``evidence`` (whitespace/case-insensitive).

    Used to read the words around a quote, e.g. "approximately" just before
    an amount the model quoted without it.
    """
    if not evidence:
        return None
    tokens = re.findall(r"\S+", evidence)
    if not tokens:
        return None
    m = re.search(r"\s+".join(map(re.escape, tokens)), doc_text, re.I)
    if not m:
        return None
    start = doc_text.rfind("\n", 0, m.start()) + 1
    end = doc_text.find("\n", m.end())
    return doc_text[start : end if end != -1 else len(doc_text)]


def value_consistent(field: str, value: Any, evidence: str, doc_text: str) -> bool:
    """Can ``value`` be read off ``evidence`` (or, for names/ids, the document)?"""
    if value is None:
        return True
    if field == "amount":
        target = abs(float(value))
        if target == 0:
            return bool(re.search(r"\b(?:unchanged|no\s+(?:change|cost|charge)|\$?\s*0(?:\.00)?\b|zero)", squash(evidence)))
        return any(abs(abs(v) - target) < 0.005 for v in find_money(evidence) + find_numbers(evidence))
    if field == "date":
        return isinstance(value, date) and value in find_dates(evidence)
    if field == "schedule_impact_days":
        n = abs(int(value))
        if n in find_day_counts(evidence):
            return True
        if n == 0:
            return bool(re.search(r"\b(?:no\s+(?:change|impact|extension|adjustment)|unchanged|none)\b", squash(evidence)))
        return False
    if field == "approval_status":
        return value in status_words_in(evidence)
    if field in ("contract_number", "change_order_number"):
        return id_in_text(field, value, evidence)
    if field == "description":
        words = content_words(str(value))
        if not words:
            return False
        return len(words & content_words(doc_text)) / len(words) >= 0.6
    # project_name, requested_by: the value itself must appear in the document.
    cv = canonical_text(str(value))
    return bool(cv) and f" {cv} " in f" {canonical_text(doc_text)} "


def id_in_text(field: str, value: Any, text: str) -> bool:
    """Does an identifier token (or adjacent token pair) in ``text`` equal ``value``?"""
    co = field == "change_order_number"
    cid = canonical_id(value, change_order=co)
    if not cid:
        return False
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-/.]*", text)
    candidates = tokens + [a + b for a, b in zip(tokens, tokens[1:])]
    return any(canonical_id(t, change_order=co) == cid for t in candidates)


def ground(field: str, value: Any, evidence: str | None, doc_text: str, doc_squashed: str) -> str:
    if value is None:
        return VERIFIED
    if not locate(evidence, doc_squashed):
        # A misquoted name or a long id can still be confirmed against the
        # document itself; that earns "quote_only", never "verified".
        if field in ("project_name", "requested_by") and value_consistent(field, value, doc_text, doc_text):
            return QUOTE_ONLY
        if field == "contract_number" and len(canonical_id(value) or "") >= 4 and id_in_text(field, value, doc_text):
            return QUOTE_ONLY
        return UNSUPPORTED
    return VERIFIED if value_consistent(field, value, evidence or "", doc_text) else QUOTE_ONLY
