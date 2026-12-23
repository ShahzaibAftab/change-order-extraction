"""Fit the confidence calibration table on a labelled set.

For every scored field we record (field, evidence profile, correct?). The
table stores counts per profile; at run time confidence is the smoothed
accuracy of that profile (see src/co_extract/confidence.py).

Profiles produced in rules-only mode (agreement "solo") and in LLM mode are
disjoint, so a run only replaces the buckets of the mode it ran in: fitting
rules-only today does not erase an LLM fit, and vice versa.

    python scripts/calibrate.py --docs data/synthetic/docs --expected data/synthetic/expected
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from co_extract.cli import build_extractor  # noqa: E402
from co_extract.confidence import DEFAULT_CALIBRATION, Calibrator, build_table  # noqa: E402
from co_extract.evaluation import run_set  # noqa: E402
from co_extract.llm import PROMPT_VERSION, LLMConfig  # noqa: E402


def key_mode(key: str) -> str:
    return "rules" if key.split("|")[3] == "solo" else "llm"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="data/synthetic/docs")
    ap.add_argument("--expected", default="data/synthetic/expected")
    ap.add_argument("--mode", choices=["auto", "llm", "rules"], default="auto")
    ap.add_argument("--out", default=str(DEFAULT_CALIBRATION))
    args = ap.parse_args()

    llm = build_extractor(args.mode)
    mode = "llm" if llm else "rules"
    try:
        docs = run_set(args.docs, args.expected, llm=llm, calibrator=Calibrator(),
                       on_doc=lambda d: print(f"  {d.stem}", file=sys.stderr),
                       require_llm=True)
    except RuntimeError as exc:
        print(f"error: LLM call failed, stopping so the fallback is not scored as LLM output: {exc}\n"
              "Responses so far are cached; re-run to resume.", file=sys.stderr)
        return 1
    records = [(f.field, f.profile, f.correct) for d in docs for f in d.fields
               if not f.profile.startswith("none|") and key_mode(f.profile) == mode]
    cfg = LLMConfig.from_env()
    run_meta = {
        "fitted_on": f"{args.docs} ({len(docs)} documents, {len(records)} fields)",
        "date": date.today().isoformat(),
        "model": cfg.model if (llm and cfg) else None,
        "prompt_version": PROMPT_VERSION if llm else None,
    }
    new = build_table(records, run_meta)

    out = Path(args.out)
    old = json.loads(out.read_text()) if out.is_file() else {"meta": {}, "pooled": {}, "per_field": {}}
    pooled = {k: v for k, v in old.get("pooled", {}).items() if key_mode(k) != mode}
    pooled.update(new["pooled"])
    per_field = {}
    for fname in set(old.get("per_field", {})) | set(new["per_field"]):
        kept = {k: v for k, v in old.get("per_field", {}).get(fname, {}).items() if key_mode(k) != mode}
        kept.update(new["per_field"].get(fname, {}))
        per_field[fname] = dict(sorted(kept.items()))
    meta = dict(old.get("meta", {}))
    meta[mode] = run_meta
    meta["fitted_on"] = "; ".join(f"{m}: {v['fitted_on']}" for m, v in meta.items() if isinstance(v, dict))
    table = {"meta": meta, "pooled": dict(sorted(pooled.items())), "per_field": dict(sorted(per_field.items()))}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table, indent=1) + "\n")

    print(f"{mode} calibration: {len(records)} field observations from {len(docs)} documents -> {out}")
    for k, v in sorted(new["pooled"].items(), key=lambda kv: -kv[1]["n"]):
        print(f"  {k:45} n={v['n']:4d}  accuracy={v['correct'] / v['n']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
