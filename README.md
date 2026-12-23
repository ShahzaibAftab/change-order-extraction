# Change-order extraction pipeline

Turns a messy construction change order (PDF or pasted text) into validated JSON:
nine fields, each `{"value", "confidence"}`, plus `needs_review`.

- Output schema: [`schema/change_order.schema.json`](schema/change_order.schema.json)
- Write-up (approach, how confidence is validated, failure modes): [`WRITEUP.md`](WRITEUP.md)
- Sample documents → outputs: [`samples/docs/`](samples/docs) → [`samples/outputs/`](samples/outputs)
- Evaluation reports: [`eval/`](eval). Held-out, LLM mode (`openai/gpt-oss-120b`):
  93 of 96 fields correct, 0 invented values, 0 silent errors; fields scored 0.99 were right
  85 of 86 times.

## Quick start

```bash
cp .env.example .env          # set LLM_API_KEY and LLM_BASE_URL (any OpenAI-compatible API); LLM_MODEL optional
make extract FILE=samples/docs/co_002_credit_table.pdf
make extract FILE=- < some_pasted_change_order.txt        # pasted text on stdin
```

The first `make` call creates `.venv/` and installs dependencies (Python 3.10+; `make setup` does it explicitly).
Only the JSON goes to stdout; review reasons and warnings go to stderr, so the output can be piped.

| variable | default | |
|---|---|---|
| `LLM_API_KEY` | none | enables the LLM path; without it the pipeline runs rules-only and says so on stderr |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | any OpenAI-compatible endpoint (OpenRouter, Together, Groq, vLLM, Ollama, ...) |
| `LLM_MODEL` | chosen from the endpoint | if unset, the pipeline lists the endpoint's models and uses `gpt-oss-120b` (the model the confidence table was fitted on), else `gpt-4o-mini`, else another chat model; the choice is printed on stderr. With a different model than the table's, stderr also says the scores are approximate until `make calibrate` |
| `LLM_CACHE_DIR` | none | caches raw responses by (endpoint, model, prompt version, text); `make samples`/`calibrate`/`eval` use `.cache/llm` |
| `LLM_MAX_RETRIES` | `2` | SDK retries for rate limits, 5xx and timeouts (honours `Retry-After`); batch targets use 8 |

Options pass through `ARGS`: `make extract FILE=x.pdf ARGS="--explain --threshold 0.9"`.
`--explain` prints per-field evidence, which extractor produced the value, the other
extractor's value and the confidence profile to stderr. `--mode rules|llm|auto` forces a mode;
`--quiet` drops the review reasons from stderr.

| exit code | meaning |
|---|---|
| `0` | JSON printed. Check `needs_review`. A damaged, encrypted, image-only or empty file still prints one all-null object with `needs_review: true` |
| `2` | usage error: file not found, bad arguments. Nothing on stdout |
| `3` | LLM configuration error: rejected key, unknown model or URL, no quota. Nothing on stdout. Configuration problems fail loudly instead of silently degrading to rules-only output. Transient failures (timeouts, 5xx after retries) fall back to rules and flag the record |

## Output

Example: [`samples/outputs/co_002_credit_table.json`](samples/outputs/co_002_credit_table.json),
from the committed LLM-mode run (`openai/gpt-oss-120b` via Groq). Every field is quoted
correctly and the rules extractor agrees on all nine. (`description` is shortened here.)

```json
{
  "project_name":         {"value": "Eastside Bus Maintenance Facility", "confidence": 0.99},
  "contract_number":      {"value": "LRTA-C-22-0391", "confidence": 0.99},
  "change_order_number":  {"value": "11", "confidence": 0.99},
  "date":                 {"value": "2025-02-06", "confidence": 0.99},
  "requested_by":         {"value": "Lakeshore Regional Transit Authority (Owner)", "confidence": 0.99},
  "description":          {"value": "Delete the automatic irrigation system ...", "confidence": 0.99},
  "amount":               {"value": -12480.0, "confidence": 0.99},
  "schedule_impact_days": {"value": 0, "confidence": 0.99},
  "approval_status":      {"value": "approved", "confidence": 0.99},
  "needs_review": false
}
```

- The object is exactly the requested contract: nine `{value, confidence}` fields plus
  `needs_review`, nothing else (`additionalProperties: false` throughout the schema).
- `null` means "not in the document". It is never a guess: a value the pipeline cannot
  trace back to the document is withheld (and the review reason says what was withheld).
- `amount`: positive increase, negative credit/deduct, `0` for a stated no-cost change.
  `schedule_impact_days` likewise, `0` only when the document says there is no change;
  weeks are converted (×7), months are not (a month has no fixed length) and are flagged.
  `date` is ISO `YYYY-MM-DD`; `approval_status` is `approved | pending | rejected | null`.
- `confidence` is the estimated probability that the value (including a `null`) is correct.
  A confidently-absent field is a `null` with *high* confidence, not 0.
- Why `needs_review` is true is printed to stderr, one line per reason, e.g.
  `line_items_mismatch: line items sum to $9,150.00 but the amount is $9,510.00`.

Every output is validated against the schema before it is printed; a schema failure is
treated as a bug and raises.

## How it works

```
file ─► ingest ─┬─► LLM extractor (value + verbatim evidence quote + certainty per field) ─┐
 (pypdf layout  │                                                                           ├─► normalise ─► ground ─► merge ─► validate ─► confidence ─► needs_review ─► schema check ─► stdout
  text / stdin) └─► rules extractor (label/phrase regexes, high precision, low recall) ────┘
```

| stage | module | what it does |
|---|---|---|
| ingest | [`ingest.py`](src/co_extract/ingest.py) | PDF text via pypdf layout mode (keeps form columns); text/stdin; detects image-only PDFs |
| LLM | [`llm.py`](src/co_extract/llm.py) | one chat-completions call, JSON mode (falls back if the server rejects it), one repair retry, optional cache. Asks for a verbatim evidence quote and a certainty per field, plus context used only for cross-checks (contract sums before/after, line items, completion dates) |
| rules | [`rules.py`](src/co_extract/rules.py) | independent regex extractor; second opinion and offline fallback |
| normalise | [`normalize.py`](src/co_extract/normalize.py) | strict parsers: money (`($1,200.00)`, `1,200 CR`), dates (no year → `null`), day counts, status |
| ground | [`grounding.py`](src/co_extract/grounding.py) | is the quote really in the document? can the value be read off it? |
| validate | [`validate.py`](src/co_extract/validate.py) | ranges and cross-field rules (below) |
| confidence | [`confidence.py`](src/co_extract/confidence.py) | calibrated probability per field from checkable signals |

### Validation (beyond types)

| check | rule |
|---|---|
| `contract_sum_mismatch` | sum before + amount = sum after (±$1), when the document states both |
| `line_items_mismatch` | line items add up to the amount (±$1) |
| `amount_sign` | a positive amount whose source text says credit/deduct/decrease or uses `( )`, or the reverse |
| `amount_large_vs_contract` | \|amount\| > 50% of the prior contract sum |
| `completion_dates_mismatch` | revised − original completion date = schedule impact |
| `amount_is_estimate` | the amount's source line says approximately / estimated / not to exceed / subject to final pricing: extracted as stated, sent to review (confidence not capped: the number may be exactly right) |
| `schedule_in_months` | the time change is stated in months: no day count is guessed, record sent to review |
| ranges | \|amount\| ≤ $50M, \|days\| ≤ 730, 1990 ≤ date ≤ today + 60 days, CO number looks like an identifier |
| document-level | not a change order; several change orders in one document; truncated input; unreadable file or no text layer; transient LLM failure (rules fallback) |
| required | `change_order_number`, `description`, `amount` missing → review even if confidently absent |

A failed check sets `needs_review` and (except `amount_is_estimate`) caps the implicated
field's confidence at 0.45. So does any field below the review threshold (default 0.80).

## Make targets

| target | |
|---|---|
| `make extract FILE=...` | one document → JSON on stdout |
| `make test` | 130 tests: parsers, grounding, validation, rules precision on every labelled document, pipeline behaviour with scripted LLM replies, batch runs stopping when the LLM falls back, model choice when `LLM_MODEL` is unset, the HTTP client against a fake OpenAI-compatible server (auth/404/5xx/JSON-mode/repair/cache), CLI exit codes and stdout contract, schema strictness |
| `make samples` | re-run all `samples/docs/*` → `samples/outputs/*.json` |
| `make calibrate` | fit the confidence table on the synthetic labelled set → `calibration/calibration.json` |
| `make eval` | score the held-out samples (calibrated and priors-only) and the synthetic set → `eval/*.md` |
| `make all` | calibrate → samples → eval → test |
| `make synthetic` / `make sample-pdfs` | regenerate the synthetic set / the sample PDFs |

## Repository layout

```
schema/change_order.schema.json   published output schema
src/co_extract/                   pipeline (cli, ingest, llm, rules, normalize, grounding, validate, confidence, pipeline, evaluation)
samples/docs/                     13 hand-written documents, each targeting a failure mode (5 PDF, 8 text)
samples/expected/                 gold labels (held out: never used for fitting)
samples/outputs/                  committed pipeline outputs (LLM mode, openai/gpt-oss-120b)
data/synthetic/                   60 generated, labelled documents used to fit calibration
calibration/calibration.json      fitted confidence table
eval/                             evaluation reports
scripts/                          calibrate, evaluate, synthetic generator, sample-PDF builder
tests/                            pytest suite
```
