"""Command line: ``python -m co_extract FILE`` prints the result JSON to stdout.

Only the JSON goes to stdout; review reasons, warnings and ``--explain``
output go to stderr, so the command can be piped.

Exit codes:
  0  JSON printed (check needs_review; an unreadable document is all-null + needs_review)
  2  usage error: file not found, bad arguments
  3  LLM configuration error (bad key, unknown model/URL, no quota); nothing printed
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .confidence import Calibrator
from .ingest import IngestError, load
from .llm import PROMPT_VERSION, LLMConfig, LLMConfigError, LLMError, LLMExtractor
from .pipeline import DEFAULT_REVIEW_THRESHOLD, run


def build_extractor(mode: str) -> LLMExtractor | None:
    if mode == "rules":
        return None
    config = LLMConfig.from_env()
    if config is None:
        if mode == "llm":
            raise SystemExit("error: --mode llm requires LLM_API_KEY (and usually LLM_BASE_URL / LLM_MODEL)")
        print("warning: LLM_API_KEY is not set; running rules-only extraction (lower recall, more review)", file=sys.stderr)
        return None
    try:
        return LLMExtractor(config)
    except LLMError as exc:
        raise SystemExit(f"error: {exc}") from exc


def calibration_note(llm: LLMExtractor | None, calibrator: Calibrator) -> str | None:
    """A one-line warning when LLM-mode confidence was fitted on another model or prompt."""
    if llm is None:
        return None
    fit = calibrator.meta.get("llm")
    if not isinstance(fit, dict) or not fit.get("model"):
        return "no LLM calibration is fitted, so LLM-mode confidence comes from priors (run `make calibrate`)"

    def tail(model: str | None) -> str:
        return str(model).rsplit("/", 1)[-1].lower()

    if tail(fit["model"]) != tail(llm.config.model) or fit.get("prompt_version") != PROMPT_VERSION:
        return (f"confidence calibration was fitted on {fit['model']} (prompt {fit.get('prompt_version')}); "
                f"scores for {llm.config.model} are approximate until `make calibrate` is run")
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="co_extract", description="Extract a change order to validated JSON.")
    ap.add_argument("file", help="PDF or text file; '-' reads pasted text from stdin")
    ap.add_argument("--mode", choices=["auto", "llm", "rules"], default="auto",
                    help="auto (default): use the LLM if LLM_API_KEY is set, else rules only")
    ap.add_argument("--threshold", type=float, default=DEFAULT_REVIEW_THRESHOLD,
                    help=f"fields below this confidence set needs_review (default {DEFAULT_REVIEW_THRESHOLD})")
    ap.add_argument("--calibration", help="calibration table to use (default calibration/calibration.json)")
    ap.add_argument("--explain", action="store_true", help="print per-field evidence and signals to stderr")
    ap.add_argument("-q", "--quiet", action="store_true", help="do not print review reasons to stderr")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s")

    try:
        doc = load(args.file)
    except IngestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        llm = build_extractor(args.mode)
        calibrator = Calibrator.load(args.calibration)
        note = calibration_note(llm, calibrator)
        if note and not args.quiet:
            print(f"note: {note}", file=sys.stderr)
        output, trace = run(doc, llm=llm, calibrator=calibrator, threshold=args.threshold)
    except LLMConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()
    if output["needs_review"] and not args.quiet:
        reasons = trace.get("review_reasons", [])
        print(f"needs_review: {len(reasons)} reason(s)", file=sys.stderr)
        for r in reasons:
            print(f"  - {r}", file=sys.stderr)
    if args.explain:
        print(json.dumps(trace, indent=2, ensure_ascii=False, default=str), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
