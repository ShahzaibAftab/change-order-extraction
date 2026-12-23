"""Orchestration: document -> validated output object."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import rules, validate
from .confidence import CHECK_FAILED_CAP, Calibrator, Profile
from .fields import FIELDS, REQUIRED_FOR_PROCESSING
from .grounding import UNSUPPORTED, ground
from .ingest import Document
from .llm import LLMConfigError, LLMError, LLMExtractor
from .normalize import clean_text, parse_date, parse_days, parse_money, parse_status, same_value, squash

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "change_order.schema.json"
DEFAULT_REVIEW_THRESHOLD = 0.80
_TYPED_FIELDS = ("amount", "date", "schedule_impact_days", "approval_status")


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text())


@dataclass
class FieldResult:
    value: Any
    source: str
    evidence: str | None
    profile: Profile
    confidence: float = 0.0
    other_value: Any = None       # the other extractor's value, for explanations
    withheld: Any = None          # model value dropped because it was unsupported
    issues: list[str] = field(default_factory=list)


def normalize_value(name: str, raw: Any) -> Any:
    if raw is None:
        return None
    if name == "amount":
        return parse_money(raw)
    if name == "date":
        return parse_date(raw)
    if name == "schedule_impact_days":
        return parse_days(raw)
    if name == "approval_status":
        return parse_status(raw)
    if isinstance(raw, (dict, list)):
        return None
    s = re.sub(r"\s+", " ", clean_text(str(raw))).strip()
    if name == "change_order_number":
        s = re.sub(r"^(?:no\.?|number|#)\s*", "", s, flags=re.I).strip()
    if s.lower() in ("", "null", "none", "n/a", "unknown", "not stated", "not provided"):
        return None
    return s


def _normalize_context(llm_ctx: dict[str, Any] | None, rules_ctx: dict[str, Any]) -> dict[str, Any]:
    llm_ctx = llm_ctx or {}
    out: dict[str, Any] = {}
    for key in ("contract_sum_before", "contract_sum_after"):
        v = parse_money(llm_ctx.get(key))
        out[key] = v if v is not None else rules_ctx.get(key)
    for key in ("original_completion_date", "revised_completion_date"):
        v = parse_date(llm_ctx.get(key)) or parse_date(rules_ctx.get(key))
        out[key] = v
    items = [x for x in (parse_money(v) for v in llm_ctx.get("line_item_amounts") or []) if x is not None]
    out["line_item_amounts"] = items or list(rules_ctx.get("line_item_amounts") or [])
    out["schedule_in_months"] = rules_ctx.get("schedule_in_months")
    return out


def _explain(name: str, r: FieldResult) -> str:
    p = r.profile
    if p.source == "none":
        return "no text could be read from the document"
    if p.kind == "null":
        return {
            "both_null": "neither extractor found it",
            "withheld": f"model proposed {r.withheld!r} but its quoted evidence is not in the document; value withheld",
            "solo": "rule-based extractor found nothing (rules-only mode)",
        }.get(p.agreement, "not found")
    if p.source == "rules":
        return {
            "solo": "rules-only extraction, no independent confirmation",
            "llm_null": "only the rule-based extractor found this; the model returned null",
            "llm_withheld": "model's value was unsupported; using the rule-based value",
        }.get(p.agreement, "rule-based value")
    bits = {"verified": "quote and value verified in document", "quote_only": "value not directly readable from the quoted text"}[p.grounding]
    agree = {
        "agree": "rule-based extractor agrees",
        "single": "no independent confirmation",
        "disagree": f"rule-based extractor found {_jsonable(r.other_value)!r}",
    }[p.agreement]
    cert = f"; model certainty {p.certainty}" if p.certainty in ("medium", "low") else ""
    return f"{bits}; {agree}{cert}"


def _jsonable(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else v


def _empty_output() -> dict[str, Any]:
    conf = round(Calibrator().score("", Profile("none", "null")), 2)
    out: dict[str, Any] = {f: {"value": None, "confidence": conf} for f in FIELDS}
    out["needs_review"] = True
    return out


def run(
    doc: Document,
    *,
    llm: LLMExtractor | None = None,
    calibrator: Calibrator | None = None,
    threshold: float = DEFAULT_REVIEW_THRESHOLD,
    today: date | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract one document.

    Returns (output, trace). ``output`` is exactly the published contract:
    nine {value, confidence} fields plus needs_review. Everything else
    (review reasons, evidence, signals) is in ``trace``; the CLI prints the
    reasons to stderr.
    """
    calibrator = calibrator or Calibrator.load()
    reasons: list[str] = list(doc.warnings)
    trace: dict[str, Any] = {"source": doc.source, "kind": doc.kind, "mode": "llm" if llm else "rules",
                             "review_reasons": reasons}

    if not doc.has_text:
        if not reasons:
            reasons.append("document contains no readable text")
        out = _empty_output()
        _assert_schema(out)
        return out, trace

    rules_res = rules.extract(doc.text)
    rules_vals = {f: normalize_value(f, c.value) for f, c in rules_res.fields.items()}

    llm_res = None
    if llm is not None:
        try:
            llm_res = llm.extract(doc.text)
        except LLMConfigError:
            raise  # affects every document: stop, don't degrade silently
        except LLMError as exc:
            reasons.append(f"LLM extraction failed ({exc}); fell back to rules-only extraction")
            trace["mode"] = "rules (llm failed)"

    doc_sq = squash(doc.text)
    results: dict[str, FieldResult] = {}
    for name in FIELDS:
        r_val = rules_vals.get(name)
        r_ev = rules_res.fields[name].evidence if name in rules_res.fields else None

        if llm_res is None:
            kind = "value" if r_val is not None else "null"
            results[name] = FieldResult(r_val, "rules", r_ev, Profile("rules", kind, agreement="solo"))
            continue

        lf = llm_res["fields"][name]
        l_raw = lf["value"]
        l_val = normalize_value(name, l_raw)
        withheld = None
        grounding = None
        if l_raw is not None and l_val is None and name in _TYPED_FIELDS:
            withheld = l_raw  # e.g. "two weeks", "March 2025": not a complete value
        elif l_val is not None:
            grounding = ground(name, l_val, lf["evidence"], doc.text, doc_sq)
            if grounding == UNSUPPORTED:
                withheld, l_val = _jsonable(l_val), None

        if l_val is not None:
            if r_val is None:
                agreement = "single"
            else:
                agreement = "agree" if same_value(name, l_val, r_val) else "disagree"
            profile = Profile("llm", "value", grounding, agreement, lf["certainty"])
            results[name] = FieldResult(l_val, "llm", lf["evidence"], profile, other_value=r_val)
        elif r_val is not None:
            profile = Profile("rules", "value", agreement="llm_withheld" if withheld is not None else "llm_null")
            results[name] = FieldResult(r_val, "rules", r_ev, profile, withheld=withheld)
        else:
            profile = Profile("llm", "null", agreement="withheld" if withheld is not None else "both_null")
            results[name] = FieldResult(None, "llm", None, profile, withheld=withheld)

    # ---- document-level checks -----------------------------------------
    if llm_res is not None:
        if not llm_res["is_change_order"]:
            reasons.append("document does not appear to be a change order")
        if llm_res["multiple_change_orders"]:
            reasons.append("document contains more than one change order; only the first was extracted")
        if llm_res.get("truncated"):
            reasons.append("document was too long and was truncated before extraction")
        if llm_res["missing_fields"]:
            reasons.append(f"model response omitted fields: {', '.join(llm_res['missing_fields'])}")

    # ---- validation -----------------------------------------------------
    context = _normalize_context(llm_res["context"] if llm_res else None, rules_res.context)
    values = {n: r.value for n, r in results.items()}
    issues = validate.check(values, context, {n: r.evidence for n, r in results.items()}, doc_text=doc.text, today=today)
    for issue in issues:
        reasons.append(f"{issue.code}: {issue.message}")
        if issue.caps_confidence:
            for f in issue.fields:
                results[f].issues.append(issue.code)

    # ---- confidence & review -------------------------------------------
    for name, r in results.items():
        c = calibrator.score(name, r.profile)
        if r.issues:
            c = min(c, CHECK_FAILED_CAP)
        r.confidence = round(c, 2)
        if r.value is None and name in REQUIRED_FOR_PROCESSING:
            reasons.append(f"{name}: not found in document ({_explain(name, r)})")
        elif r.confidence < threshold and not r.issues:
            reasons.append(f"{name}: confidence {r.confidence:.2f} below {threshold:.2f} ({_explain(name, r)})")

    out: dict[str, Any] = {n: {"value": _jsonable(r.value), "confidence": r.confidence} for n, r in results.items()}
    out["needs_review"] = bool(reasons)
    _assert_schema(out)

    trace["fields"] = {
        n: {
            "value": _jsonable(r.value),
            "source": r.source,
            "profile": r.profile.key,
            "evidence": r.evidence,
            "other_extractor": _jsonable(r.other_value),
            "withheld": r.withheld,
            "issues": r.issues,
            "why": _explain(n, r),
        }
        for n, r in results.items()
    }
    trace["context"] = {k: _jsonable(v) for k, v in context.items()}
    trace["rules"] = {f: _jsonable(v) for f, v in rules_vals.items()}
    if llm_res is not None:
        trace["llm"] = llm_res
    return out, trace


class OutputSchemaError(RuntimeError):
    pass


def _assert_schema(out: dict[str, Any]) -> None:
    errors = validate.schema_errors(out, load_schema())
    if errors:  # a bug in this code, never a property of the input
        raise OutputSchemaError("output failed schema validation: " + "; ".join(errors))
