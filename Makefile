# Change-order extraction pipeline
#   make extract FILE=path/to/change_order.pdf     -> JSON on stdout
#   make extract FILE=- < pasted.txt               -> read pasted text from stdin

# Keep stdout clean even when invoked from another make (no "Entering directory" lines).
MAKEFLAGS += --no-print-directory

PYTHON ?= python3
VENV   := .venv
PY     := $(VENV)/bin/python
STAMP  := $(VENV)/.installed
export PYTHONPATH := $(CURDIR)/src

# Load LLM_API_KEY / LLM_BASE_URL / LLM_MODEL from .env if present (never committed).
ifneq (,$(wildcard .env))
include .env
export
endif

.PHONY: extract setup test samples synthetic sample-pdfs calibrate eval all clean

# Batch targets share one response cache (so `samples` and `eval` score the same
# LLM replies) and retry rate limits longer than a single interactive extract.
BATCH_ENV := LLM_CACHE_DIR=$${LLM_CACHE_DIR:-.cache/llm} LLM_MAX_RETRIES=$${LLM_MAX_RETRIES:-8}

$(STAMP): requirements.txt requirements-dev.txt
	@$(PYTHON) -m venv $(VENV) 1>&2
	@$(PY) -m pip install -q --upgrade pip 1>&2
	@$(PY) -m pip install -q -r requirements-dev.txt 1>&2
	@touch $(STAMP)

setup: $(STAMP)

## Print the extraction JSON for one document to stdout (nothing else goes to stdout).
extract: | $(STAMP)
	@test -n "$(FILE)" || { echo "usage: make extract FILE=<path>   (FILE=- reads stdin)" 1>&2; exit 2; }
	@$(PY) -m co_extract "$(FILE)" $(ARGS)

test: | $(STAMP)
	$(PY) -m pytest

## Re-run every sample document and write samples/outputs/<name>.json
samples: | $(STAMP)
	@mkdir -p samples/outputs
	@for f in samples/docs/*; do \
	  out=samples/outputs/$$(basename "$${f%.*}").json; \
	  echo "extract $$f -> $$out" 1>&2; \
	  $(BATCH_ENV) $(PY) -m co_extract "$$f" > "$$out" || exit 1; \
	done

sample-pdfs: | $(STAMP)
	$(PY) scripts/build_sample_pdfs.py

synthetic: | $(STAMP)
	$(PY) scripts/generate_synthetic.py --n 60 --seed 7 --out data/synthetic

## Fit confidence calibration on the synthetic set (LLM mode if LLM_API_KEY is set, else rules-only).
calibrate: | $(STAMP)
	$(BATCH_ENV) $(PY) scripts/calibrate.py --docs data/synthetic/docs --expected data/synthetic/expected

## Score on the held-out hand-written samples and on the synthetic set; reports go to eval/.
eval: | $(STAMP)
	@mode=$$( [ -n "$$LLM_API_KEY" ] && echo llm || echo rules ); \
	export $(BATCH_ENV); \
	$(PY) scripts/evaluate.py --docs samples/docs --expected samples/expected \
	  --report eval/samples_$$mode.md --title "Held-out hand-written samples ($$mode mode)" && \
	$(PY) scripts/evaluate.py --docs samples/docs --expected samples/expected --calibration none \
	  --report eval/samples_$${mode}_uncalibrated.md --title "Held-out samples, priors only, no calibration ($$mode mode)" && \
	$(PY) scripts/evaluate.py --docs data/synthetic/docs --expected data/synthetic/expected \
	  --report eval/synthetic_$$mode.md --title "Synthetic calibration set, in-sample ($$mode mode)"

## Everything, in order: calibrate -> regenerate sample outputs -> evaluate -> tests
all: calibrate samples eval test

clean:
	rm -rf .pytest_cache .cache
