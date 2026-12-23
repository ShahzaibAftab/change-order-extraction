"""Scoring against labelled documents: accuracy, calibration, review behaviour.

Gold files (``<stem>.json`` next to ``<stem>.pdf|.txt``) look like::

    {"fields": {"amount": -12480.0, "requested_by": {"any_of": ["Owner", "City of X"]},
                "description": {"keywords": ["irrigation", "delete"]}, "contract_number": null},
     "expect_needs_review": true}

Only fields present in ``fields`` are scored. ``null`` means "must be null".
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable

from .confidence import Calibrator
from .ingest import load
from .llm import LLMExtractor
from .normalize import canonical_text, same_value
from .pipeline import DEFAULT_REVIEW_THRESHOLD, run

BINS = [(0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 0.95), (0.95, 1.0001)]


def matches(field_name: str, pred: Any, spec: Any) -> bool:
    if isinstance(spec, dict) and "any_of" in spec:
        return any(matches(field_name, pred, s) for s in spec["any_of"])
    if isinstance(spec, dict) and "keywords" in spec:
        if pred is None:
            return False
        p = canonical_text(str(pred))
        kws = spec["keywords"]
        hits = sum(1 for k in kws if canonical_text(k) in p)
        return hits / len(kws) >= 0.6
    if spec is None:
        return pred is None
    if pred is None:
        return False
    return same_value(field_name, pred, spec)


def _gold_is_null(spec: Any) -> bool:
    if isinstance(spec, dict) and "any_of" in spec:
        return all(_gold_is_null(s) for s in spec["any_of"])
    return spec is None


def error_kind(pred: Any, spec: Any) -> str:
    """Classify a WRONG field: invented / missed / wrong_value."""
    if pred is None:
        return "missed"          # the document has it; we returned null
    if _gold_is_null(spec):
        return "invented"        # the document doesn't have it; we returned a value
    return "wrong_value"         # both have a value; ours is wrong


@dataclass
class FieldRecord:
    doc: str
    field: str
    profile: str
    confidence: float
    correct: bool
    pred: Any
    gold: Any


@dataclass
class DocRecord:
    stem: str
    output: dict[str, Any]
    trace: dict[str, Any]
    gold: dict[str, Any]
    fields: list[FieldRecord] = field(default_factory=list)

    @property
    def n_wrong(self) -> int:
        return sum(not f.correct for f in self.fields)


def find_pairs(docs_dir: str | Path, expected_dir: str | Path) -> list[tuple[Path, Path]]:
    docs = {p.stem: p for p in sorted(Path(docs_dir).iterdir()) if p.suffix.lower() in (".pdf", ".txt", ".md", ".eml")}
    pairs = []
    for stem, p in docs.items():
        g = Path(expected_dir) / f"{stem}.json"
        if g.is_file():
            pairs.append((p, g))
    return pairs


def run_set(
    docs_dir: str | Path,
    expected_dir: str | Path,
    *,
    llm: LLMExtractor | None,
    calibrator: Calibrator,
    threshold: float = DEFAULT_REVIEW_THRESHOLD,
    today: date | None = None,
    on_doc: Callable[[DocRecord], None] | None = None,
    require_llm: bool = False,
) -> list[DocRecord]:
    """Run the pipeline over every labelled document.

    ``require_llm`` stops at the first document where the LLM call failed and
    the pipeline fell back to rules: in a calibration or evaluation run that
    result would be scored as LLM-mode evidence and quietly skew the numbers.
    Cached responses make a re-run resume where this one stopped.
    """
    out = []
    for doc_path, gold_path in find_pairs(docs_dir, expected_dir):
        gold = json.loads(gold_path.read_text())
        output, trace = run(load(str(doc_path)), llm=llm, calibrator=calibrator, threshold=threshold, today=today)
        if require_llm and llm is not None and trace.get("mode") != "llm":
            raise RuntimeError(f"{doc_path.name}: {'; '.join(trace.get('review_reasons', [])) or trace.get('mode')}")
        rec = DocRecord(doc_path.name, output, trace, gold)
        for fname, spec in gold.get("fields", {}).items():
            pred = output[fname]["value"]
            profile = trace.get("fields", {}).get(fname, {}).get("profile", "none|null|-|-|-")
            rec.fields.append(FieldRecord(doc_path.name, fname, profile, output[fname]["confidence"],
                                          matches(fname, pred, spec), pred, spec))
        out.append(rec)
        if on_doc:
            on_doc(rec)
    return out


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------

def _auroc(scores_pos: list[float], scores_neg: list[float]) -> float | None:
    """P(confidence of a correct field > confidence of a wrong one)."""
    if not scores_pos or not scores_neg:
        return None
    wins = 0.0
    for p in scores_pos:
        for n in scores_neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(scores_pos) * len(scores_neg))


def metrics(docs: list[DocRecord], threshold: float = DEFAULT_REVIEW_THRESHOLD) -> dict[str, Any]:
    recs = [f for d in docs for f in d.fields]
    n = len(recs)
    m: dict[str, Any] = {"documents": len(docs), "scored_fields": n}
    if n:
        m["field_accuracy"] = sum(f.correct for f in recs) / n
        m["mean_confidence"] = sum(f.confidence for f in recs) / n
        m["brier"] = sum((f.confidence - f.correct) ** 2 for f in recs) / n
        table = []
        ece = 0.0
        for lo, hi in BINS:
            b = [f for f in recs if lo <= f.confidence < hi]
            if not b:
                continue
            conf = sum(f.confidence for f in b) / len(b)
            acc = sum(f.correct for f in b) / len(b)
            ece += len(b) / n * abs(acc - conf)
            table.append({"bin": f"{lo:.2f}-{min(hi, 1):.2f}", "n": len(b), "mean_confidence": conf, "accuracy": acc})
        m["reliability"] = table
        m["ece"] = ece
        m["auroc"] = _auroc([f.confidence for f in recs if f.correct], [f.confidence for f in recs if not f.correct])
        per_field = {}
        for fname in dict.fromkeys(f.field for f in recs):
            fr = [f for f in recs if f.field == fname]
            per_field[fname] = {"n": len(fr), "accuracy": sum(f.correct for f in fr) / len(fr),
                                "mean_confidence": sum(f.confidence for f in fr) / len(fr)}
        m["per_field"] = per_field
        wrong = [f for f in recs if not f.correct]
        kinds = [error_kind(f.pred, f.gold) for f in wrong]
        m["errors_by_kind"] = {k: kinds.count(k) for k in ("invented", "missed", "wrong_value")}
        gold_null = [f for f in recs if _gold_is_null(f.gold)]
        m["gold_null_fields"] = len(gold_null)
        m["gold_null_returned_null"] = sum(f.pred is None for f in gold_null)
        gold_val = [f for f in recs if not _gold_is_null(f.gold)]
        m["gold_value_fields"] = len(gold_val)
        m["gold_value_correct"] = sum(f.correct for f in gold_val)
        flagged_docs = {d.stem for d in docs if d.output["needs_review"]}
        m["wrong_fields"] = len(wrong)
        m["wrong_fields_below_threshold"] = sum(f.confidence < threshold for f in wrong)
        m["wrong_fields_in_flagged_docs"] = sum(f.doc in flagged_docs for f in wrong)
        m["silent_errors"] = [
            {"doc": f.doc, "field": f.field, "pred": f.pred, "gold": f.gold, "confidence": f.confidence}
            for f in wrong if f.doc not in flagged_docs
        ]
    m["docs_flagged"] = sum(d.output["needs_review"] for d in docs)
    m["docs_with_errors"] = sum(d.n_wrong > 0 for d in docs)
    m["docs_with_errors_flagged"] = sum(d.n_wrong > 0 and d.output["needs_review"] for d in docs)
    m["docs_clean_and_unflagged"] = sum(d.n_wrong == 0 and not d.output["needs_review"] for d in docs)
    exp = [d for d in docs if d.gold.get("expect_needs_review") is True]
    m["expected_flags"] = len(exp)
    m["expected_flags_met"] = sum(d.output["needs_review"] for d in exp)
    return m


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.3f}"
    return "n/a" if v is None else str(v)


def report_markdown(title: str, docs: list[DocRecord], m: dict[str, Any], meta: dict[str, Any]) -> str:
    L = [f"# {title}", ""]
    L += [f"- {k}: `{v}`" for k, v in meta.items()]
    L += ["", "## Summary", "",
          f"| metric | value |", "|---|---|",
          f"| documents | {m['documents']} |",
          f"| scored fields | {m['scored_fields']} |"]
    if m.get("scored_fields"):
        L += [
            f"| field accuracy | {m['field_accuracy']:.1%} |",
            f"| mean confidence | {m['mean_confidence']:.3f} |",
            f"| expected calibration error (ECE, lower is better) | {m['ece']:.3f} |",
            f"| Brier score (lower is better) | {m['brier']:.3f} |",
            f"| AUROC: confidence separates right from wrong (0.5 = chance) | {_fmt(m['auroc'])} |",
            f"| fields present in the document, extracted correctly | {m['gold_value_correct']} / {m['gold_value_fields']} |",
            f"| fields absent from the document, returned as null | {m['gold_null_returned_null']} / {m['gold_null_fields']} |",
            f"| wrong fields | {m['wrong_fields']} |",
            f"| ...**invented** (a value where the document has none) | **{m['errors_by_kind']['invented']}** |",
            f"| ...missed (null where the document has a value) | {m['errors_by_kind']['missed']} |",
            f"| ...wrong value (both have a value, ours differs) | {m['errors_by_kind']['wrong_value']} |",
            f"| ...with confidence below review threshold | {m['wrong_fields_below_threshold']} |",
            f"| ...in documents flagged needs_review | {m['wrong_fields_in_flagged_docs']} |",
            f"| **silent errors** (wrong field in an unflagged document) | **{len(m['silent_errors'])}** |",
        ]
    L += [
        f"| documents flagged needs_review | {m['docs_flagged']} / {m['documents']} |",
        f"| documents with any error that were flagged | {m['docs_with_errors_flagged']} / {m['docs_with_errors']} |",
        f"| documents that must be flagged (gold) and were | {m['expected_flags_met']} / {m['expected_flags']} |",
    ]
    if m.get("reliability"):
        L += ["", "## Reliability (is a 0.9 right 90% of the time?)", "",
              "| confidence bin | fields | mean confidence | actual accuracy |", "|---|---|---|---|"]
        L += [f"| {r['bin']} | {r['n']} | {r['mean_confidence']:.3f} | {r['accuracy']:.3f} |" for r in m["reliability"]]
        L += ["", "## Per field", "", "| field | n | accuracy | mean confidence |", "|---|---|---|---|"]
        L += [f"| {k} | {v['n']} | {v['accuracy']:.1%} | {v['mean_confidence']:.3f} |" for k, v in m["per_field"].items()]
    if m.get("silent_errors"):
        L += ["", "## Silent errors", "", "| doc | field | predicted | gold | confidence |", "|---|---|---|---|---|"]
        L += [f"| {e['doc']} | {e['field']} | `{e['pred']}` | `{json.dumps(e['gold'])}` | {e['confidence']:.2f} |" for e in m["silent_errors"]]
    L += ["", "## Per document", "", "| document | wrong fields | needs_review | gold expects review |", "|---|---|---|---|"]
    for d in docs:
        wrong = ", ".join(f"{f.field} (`{f.pred}`)" for f in d.fields if not f.correct) or "-"
        L.append(f"| {d.stem} | {wrong} | {d.output['needs_review']} | {d.gold.get('expect_needs_review')} |")
    return "\n".join(L) + "\n"
