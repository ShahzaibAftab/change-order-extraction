# Write-up: change-order extraction

## Approach

Two independent extractors whose errors are uncorrelated, then checks that need no model:

1. **LLM extractor.** One call to any OpenAI-compatible endpoint, temperature 0, JSON mode. For
   each field the model returns a value, a **verbatim evidence quote** and a certainty rating.
   It also returns context used only for cross-checks: contract sum before/after, line items,
   and original/revised completion dates. The prompt sets explicit policies for the ambiguous
   cases (which date, which amount, requests vs approved orders, blank signature lines).
2. **Rules extractor.** Label and phrase regexes tuned for precision, not recall. On all 73
   labelled documents it never returned a wrong value: 369 of 369 non-null values correct
   (enforced by a test), but it misses many fields. It serves as the second opinion and the
   no-key fallback.
3. **Grounding.** Is the quote actually in the document (whitespace-insensitive, with a
   fuzzy fallback for OCR)? Can the value be read off the quote? If the quote is invented,
   the value is withheld and becomes `null` plus a review reason. That is how "null, never
   a guess" is enforced rather than just requested in the prompt.
4. **Validation.** Ranges plus cross-field rules: before + amount = after, line items sum to
   the total, amount sign agrees with credit/deduct wording, completion-date delta = schedule
   days, and implausibly large changes. Estimated amounts ("approximately", "not to exceed")
   and time stated in months (no fixed length, so never converted) also go to review.
   Failures force review and cap the implicated field at 0.45.
5. **Exact output contract.** stdout carries only the nine `{value, confidence}` fields and
   `needs_review`. The schema forbids anything else. The reasons for review go to stderr,
   and evidence and signals are available with `--explain`.

## Why the confidence scores mean something

Confidence is **not** the model's self-rating. Each field gets an *evidence profile* from
signals the code can check: source (LLM or rules), grounded (verified or quote-only),
agreement with the other extractor (agree, disagree, or only one found it), and the model's
certainty as one input among several. The score is the **measured accuracy of that profile
on labelled documents**: per field, backed off to the pooled estimate, smoothed toward a prior
when data is thin, and clamped to [0.01, 0.99]. So "0.9" literally means "fields with this
evidence pattern were right about 90% of the time". `make calibrate` fits it; `make eval`
tests it.

The evidence is out-of-sample. The table is fitted on 60 generated, labelled documents
(`data/synthetic`) and evaluated on 13 hand-written ones (`samples/`) that were never used
for fitting. Each hand-written document targets a failure mode: credit in parentheses, an
email thread with distractor numbers, OCR damage, line items that don't add up, a time-only
change with dates instead of days, a rejected request, a terse field note, a pay application
that isn't a change order, a letter with five dollar amounts, a scanned PDF, a change order
log, and a change stated in weeks with an estimated price.

### Held-out results

LLM mode used `openai/gpt-oss-120b` served by Groq, with prompt version `2026-12-23.2`. The
committed `samples/outputs/` come from this run. Rules-only mode is the same pipeline with no
key. Full reports: [`eval/`](eval).

13 documents, 96 scored fields:

| | rules only | LLM + rules |
|---|---|---|
| fields correct | 65 / 96 (68%) | **93 / 96 (97%)** |
| invented values (a value where the document has none) | 0 | **0** (9 of 9 absent fields returned null) |
| wrong values | 0 | 2 |
| missed (null where the document states a value) | 31 | 1 |
| documents with an error that were flagged | 9 / 9 | 2 / 2 |
| silent errors (wrong field in an unflagged document) | 0 | **0** |
| documents flagged for review | 12 / 13 | 12 / 13 |

Does calibration help? Compare priors only with the fitted table:

| | rules: priors | rules: calibrated | LLM: priors | LLM: calibrated |
|---|---|---|---|---|
| expected calibration error | 0.249 | **0.051** | 0.054 | **0.015** |
| Brier score | 0.144 | **0.083** | 0.026 | **0.025** |
| AUROC (confidence ranks right above wrong) | 0.91 | **0.95** | **0.89** | 0.80 |

How to read this:

- **The scores mean what they say.** In LLM mode, 86 fields scored 0.99 and 85 of them were
  right (98.8%). In rules-only mode, 54 fields scored 0.99 and all were right, and fields
  under 0.5 averaged 0.16 confidence and were right 24% of the time.
- **Every document that must be flagged was flagged (6/6), in both modes.** That covers the
  pay application, the CO log, the scanned PDF, line items that don't add up, the field note,
  and the estimate.
- **The LLM AUROC rests on three errors.** That is too few to rank anything; one error moves
  it by about a third. Calibration lowered it because of one confident error, described
  next.
- **The one confident error.** In the rejected request (co_007), the model quoted "No change
  to Contract Sum" and returned amount `0` at 0.99. The labelled answer, and the prompt's
  policy, is the requested $6,200. The quote is real, so grounding passed, and the rules
  extractor had no amount to disagree with. The document was flagged only because the
  model's schedule quote was not verbatim. If that quote had been exact, this would have been
  a silent error. It is the "wrong-but-real quote" failure below, and the fix belongs in
  validation, not in the score: a zero amount next to a priced request should be a conflict.
- **The other two errors were caught by low confidence.** On co_001 the model read "NOT
  VALID UNTIL SIGNED" as pending although the document is signed (0.72, quote-only). On
  co_007 the schedule quote was invented, so the value was withheld (0.25).
- **The review rate is high on purpose here.** 12 of 13 held-out documents were flagged, but
  each one was built around a hard case. On the synthetic set, which looks more like
  ordinary paperwork, 13 of 60 were flagged in LLM mode.

### What the in-sample run showed

On the 60 synthetic documents the model scored 99.3% (536/540 fields), with 3 silent errors.
All three are one pattern: a letter addressed to the owner with no project name, where the
model returned the addressee ("Copper Canyon Fire District") as `project_name` at 0.92. The
name is in the document, so grounding cannot catch it. This is a real weakness of this
model and prompt, listed below.

Caveats:
- 96 held-out fields with 3 LLM errors is a small sample: it shows the scores are not
  overconfident, but it cannot pin accuracy down to the percent.
- I wrote both labelled sets myself, so they share my blind spots.
- The synthetic set is easy for the model (99%), so the fitted LLM table mostly learned
  "verified quotes are right". Rarer evidence profiles, such as quote-only or disagreement,
  still score from priors.
- Calibration is specific to a model and prompt version (both are recorded in the table).
  It should be refitted on a few dozen of your real documents before the scores are
  trusted in production.

## Failure modes

- **Scanned PDFs.** There is no OCR, so every field comes back null and the record is flagged.
  Next step: OCR, or a vision model.
- **Wrong-but-real quotes.** If the model quotes a genuine span but picks the wrong one (a
  signature date as the document date, a previous CO's amount), grounding passes. The only
  defences are rules disagreement and the cross-field checks. When neither applies (no
  labels, no sums, no line items), this error can be confident and silent. This is the
  main residual risk, and the measured run shows it twice:
  - "No change to Contract Sum" read as amount 0 on a rejected $6,200 request (0.99,
    caught only by another field).
  - A letter's addressee taken as the project name (0.92, silent, three synthetic letters).

  Next steps: a validation rule for zero amounts beside a priced request, and a prompt rule
  that an addressee is not a project.
- **Distractor amounts.** Caught when the document states contract sums or line items, or
  when the rules extractor finds the labelled amount. Otherwise it rests on the prompt.
- **Day/month order.** `03/04/2025` is read as US order. A day-first document from elsewhere
  is misread with no signal.
- **Policy ambiguity.** "Requested by", the date of a rejected request, and approval shown
  only by signatures all involve judgment. The prompt encodes one policy and a reviewer may
  disagree.
- **Multiple change orders in one document.** The first one is extracted and the document
  flagged. This works in LLM mode only; rules-only mode cannot detect it.
- **Estimates and months.** An estimated or not-to-exceed amount is extracted as the stated
  number and sent to review. Time stated in months is never turned into days and is sent
  to review. Weeks are converted (×7).
- **Bad input and bad configuration.** A damaged, encrypted, empty or image-only file still
  produces one schema-valid, all-null object flagged for review. A rejected key, unknown
  model or URL, or exhausted quota exits with code 3 and a clear message instead of quietly
  producing rules-only output. Timeouts and 5xx errors (after retries with backoff) fall
  back to rules and flag the record.
- **OCR repairs.** Values the model corrects ("11/O4/2024" → 2024-11-04) are not verifiable
  against the text, so they score lower and usually go to review. This is by design.
- **Limits.** Text over 60k characters is truncated (flagged). Currency is assumed to be
  single and unconverted. Working days are reported as stated, not converted. The schedule
  check assumes calendar days.
- **Prompt injection** in document text. It is treated as data, and grounding means
  injected values must still appear in the document, but a document could still steer which
  real span is chosen.
- **Calibration drift.** A new model, prompt, or document mix changes profile accuracy.
  Refit with `make calibrate`.
