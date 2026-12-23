"""Confidence = estimated probability that a field's output is correct.

We do NOT use the model's self-reported confidence as the score. Instead each
field gets an *evidence profile* built from signals we can check:

  source      llm | rules             who produced the value
  kind        value | null            a value, or "not in the document"
  grounding   verified | quote_only   (see grounding.py)
  agreement   agree | disagree | single | solo
              single = the other extractor found nothing; solo = only one ran
  certainty   high | medium | low     the model's own rating (one signal of several)

The confidence for a profile is the empirical accuracy of past predictions
with that profile on labelled documents (``calibration/calibration.json``,
produced by ``make calibrate``), smoothed towards a prior so that rarely-seen
profiles are not over-trusted:

    p = (correct + K * prior) / (seen + K)

Accuracy is tracked per field and pooled across fields; the per-field estimate
backs off to the pooled one when a field has little data. Validation failures
then cap the score (a value that breaks a cross-field rule is not trustworthy
however it was produced).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CALIBRATION = Path(__file__).resolve().parents[2] / "calibration" / "calibration.json"
SMOOTHING_K = 4.0
CHECK_FAILED_CAP = 0.45  # a field involved in a failed validation check
# Never claim certainty: even 300/300 correct observations leave a ~1% upper
# bound on the error rate (rule of three), and the data are not the future.
MIN_CONFIDENCE, MAX_CONFIDENCE = 0.01, 0.99


@dataclass(frozen=True)
class Profile:
    source: str
    kind: str
    grounding: str = "-"
    agreement: str = "-"
    certainty: str = "-"

    @property
    def key(self) -> str:
        return "|".join((self.source, self.kind, self.grounding, self.agreement, self.certainty))


# Priors: starting beliefs before any labelled data is seen. They encode the
# ordering we expect (verified > quote-only; agreement > single > disagreement)
# and are deliberately modest; calibration data overrides them.
_GROUNDING_PRIOR = {"verified": 0.90, "quote_only": 0.70, "-": 0.80}
_AGREEMENT_ADJ = {"agree": +0.07, "single": 0.0, "solo": 0.0, "disagree": -0.30, "-": 0.0}
_CERTAINTY_ADJ = {"high": +0.02, "medium": -0.08, "low": -0.25, "-": 0.0}


def prior(p: Profile) -> float:
    if p.kind == "null":
        # P(field truly absent).
        return {
            ("llm", "both_null"): 0.85,
            ("llm", "withheld"): 0.25,
            ("llm", "llm_null_rules_found"): 0.40,
            ("rules", "solo"): 0.55,
            ("none", "-"): 0.10,
        }.get((p.source, p.agreement), 0.5)
    if p.source == "rules":
        return {"solo": 0.80, "llm_null": 0.50, "llm_withheld": 0.55}.get(p.agreement, 0.7)
    base = _GROUNDING_PRIOR.get(p.grounding, 0.6) + _AGREEMENT_ADJ.get(p.agreement, 0) + _CERTAINTY_ADJ.get(p.certainty, 0)
    return min(0.97, max(0.05, base))


class Calibrator:
    def __init__(self, table: dict[str, Any] | None = None):
        table = table or {}
        self.pooled: dict[str, dict[str, int]] = table.get("pooled", {})
        self.per_field: dict[str, dict[str, dict[str, int]]] = table.get("per_field", {})
        self.meta: dict[str, Any] = table.get("meta", {})

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Calibrator":
        p = Path(path) if path else DEFAULT_CALIBRATION
        if p.is_file():
            return cls(json.loads(p.read_text()))
        return cls()

    def score(self, field: str, profile: Profile) -> float:
        pr = prior(profile)
        pooled = self.pooled.get(profile.key, {})
        p_pooled = (pooled.get("correct", 0) + SMOOTHING_K * pr) / (pooled.get("n", 0) + SMOOTHING_K)
        own = self.per_field.get(field, {}).get(profile.key, {})
        p = (own.get("correct", 0) + SMOOTHING_K * p_pooled) / (own.get("n", 0) + SMOOTHING_K)
        return min(MAX_CONFIDENCE, max(MIN_CONFIDENCE, p))


def build_table(records: list[tuple[str, str, bool]], meta: dict[str, Any]) -> dict[str, Any]:
    """records: (field, profile_key, correct) -> calibration table."""
    pooled: dict[str, dict[str, int]] = {}
    per_field: dict[str, dict[str, dict[str, int]]] = {}
    for field, key, ok in records:
        for bucket in (pooled.setdefault(key, {"n": 0, "correct": 0}),
                       per_field.setdefault(field, {}).setdefault(key, {"n": 0, "correct": 0})):
            bucket["n"] += 1
            bucket["correct"] += int(ok)
    return {"meta": meta, "pooled": dict(sorted(pooled.items())), "per_field": per_field}
