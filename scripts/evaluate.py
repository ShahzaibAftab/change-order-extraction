"""Score the pipeline against a labelled set and write a markdown report.

    python scripts/evaluate.py --docs samples/docs --expected samples/expected \
        --report eval/samples_rules.md --mode rules
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from co_extract.cli import build_extractor  # noqa: E402
from co_extract.confidence import Calibrator  # noqa: E402
from co_extract.evaluation import metrics, report_markdown, run_set  # noqa: E402
from co_extract.llm import PROMPT_VERSION, LLMConfig  # noqa: E402
from co_extract.pipeline import DEFAULT_REVIEW_THRESHOLD  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="samples/docs")
    ap.add_argument("--expected", default="samples/expected")
    ap.add_argument("--mode", choices=["auto", "llm", "rules"], default="auto")
    ap.add_argument("--calibration", default=None, help="calibration file, or 'none' for priors only")
    ap.add_argument("--threshold", type=float, default=DEFAULT_REVIEW_THRESHOLD)
    ap.add_argument("--report", help="write a markdown report here")
    ap.add_argument("--title", default=None)
    args = ap.parse_args()

    llm = build_extractor(args.mode)
    cal = Calibrator() if args.calibration == "none" else Calibrator.load(args.calibration)
    try:
        docs = run_set(args.docs, args.expected, llm=llm, calibrator=cal, threshold=args.threshold,
                       on_doc=lambda d: print(f"  {d.stem}: {d.n_wrong} wrong, needs_review={d.output['needs_review']}", file=sys.stderr),
                       require_llm=True)
    except RuntimeError as exc:
        print(f"error: LLM call failed, stopping so the fallback is not scored as LLM output: {exc}\n"
              "Responses so far are cached; re-run to resume.", file=sys.stderr)
        return 1
    m = metrics(docs, args.threshold)
    cfg = LLMConfig.from_env()
    meta = {
        "docs": args.docs,
        "mode": "llm" if llm else "rules-only",
        "model": cfg.model if (llm and cfg) else None,
        "prompt_version": PROMPT_VERSION if llm else None,
        "calibration": "priors only" if args.calibration == "none" else (args.calibration or "calibration/calibration.json"),
        "calibration_fitted_on": cal.meta.get("fitted_on"),
        "review_threshold": args.threshold,
        "run_date": date.today().isoformat(),
    }
    summary = {k: v for k, v in m.items() if k not in ("reliability", "per_field", "silent_errors")}
    summary["silent_errors"] = len(m.get("silent_errors", []))
    print(json.dumps(summary, indent=2, default=str))
    if args.report:
        title = args.title or f"Evaluation: {args.docs} ({meta['mode']})"
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(report_markdown(title, docs, m, meta))
        print(f"report written to {args.report}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
