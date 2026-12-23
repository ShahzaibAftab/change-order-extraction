# Write-up: change-order extraction

## Approach

Two independent extractors whose errors are uncorrelated, then checks that need no model:

1. **LLM extractor.** One call to any OpenAI-compatible endpoint, temperature 0, JSON mode. For
   each field the model returns a value, a **verbatim evidence quote** and a certainty rating.
   It also returns context used only for cross-checks: contract sum before/after, line items,
   and original/revised completion dates. The prompt sets explicit policies for the ambiguous
   cases (which date, which amount, requests vs approved orders, blank signature lines).
2. **Rules extractor.** Label and phrase regexes tuned for precision, not recall. On all 72
   labelled documents it never returned a wrong value: 361 of 361 non-null values correct
   (enforced by a test), but it misses many fields. It serves as the second opinion and the
   no-key fallback.
3. **Grounding.** Is the quote actually in the document (whitespace-insensitive, with a
   fuzzy fallback for OCR)? Can the value be read off the quote? If the quote is invented,
   the value is withheld and becomes `null` plus a review reason. That is how "null, never
   a guess" is enforced rather than just requested in the prompt.
4. **Validation.** Ranges plus cross-field rules: before + amount = after, line items sum to
   the total, amount sign agrees with credit/deduct wording, completion-date delta = schedule
   days, and implausibly large changes. Failures force review and cap the implicated field
   at 0.45.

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
(`data/synthetic`) and evaluated on 12 hand-written ones (`samples/`) that were never used
for fitting. Each hand-written document targets a failure mode: credit in parentheses, an
email thread with distractor numbers, OCR damage, line items that don't add up, a time-only
change with dates instead of days, a rejected request, a terse field note, a pay application
that isn't a change order, a letter with five dollar amounts, a scanned PDF, and a change
order log.

Held-out results, **rules-only mode** (the outputs committed here were produced without a
model key):

| | priors only | calibrated |
|---|---|---|
| expected calibration error | 0.250 | **0.053** |
| Brier score | 0.152 | **0.091** |
| AUROC (confidence ranks right above wrong) | 0.89 | **0.93** |
| silent errors (wrong field in an unflagged doc) | 0 | **0** |

Fields at 0.99 were right 46/46 times. Fields under 0.5 averaged 0.16 confidence and were
right 25% of the time. Every document with an error was flagged (8/8), and so was every
document that must be flagged (5/5). Rules-only accuracy is only 65%, which is why it flags
11 of 12 documents. That is the honest result without a model, and the confidence says so.

**Not yet measured: LLM mode.** The LLM path is covered by tests (scripted replies, plus the
real HTTP client against a fake OpenAI-compatible server). Until `make calibrate` runs with
a key, LLM-mode confidences come from priors. `make all` with `LLM_API_KEY` set fits the
LLM buckets, regenerates the outputs, and writes `eval/samples_llm.md` with the same tables.

Caveats: 87 held-out field observations is a small sample. I wrote both labelled sets myself,
so they share my blind spots. Calibration is specific to a model and prompt version (both are
recorded in the table). It should be refitted on a few dozen of your real documents before
the scores are trusted in production.

## Failure modes

- **Scanned PDFs.** There is no OCR, so every field comes back null and the record is flagged.
  Next step: OCR, or a vision model.
- **Wrong-but-real quotes.** If the model quotes a genuine span but picks the wrong one (a
  signature date as the document date, a previous CO's amount), grounding passes. The only
  defences are rules disagreement and the cross-field checks. When neither applies (no
  labels, no sums, no line items), this error can be confident and silent. This is the
  main residual risk.
- **Distractor amounts.** Caught when the document states contract sums or line items, or
  when the rules extractor finds the labelled amount. Otherwise it rests on the prompt.
- **Day/month order.** `03/04/2025` is read as US order. A day-first document from elsewhere
  is misread with no signal.
- **Policy ambiguity.** "Requested by", the date of a rejected request, and approval shown
  only by signatures all involve judgment. The prompt encodes one policy and a reviewer may
  disagree.
- **Multiple change orders in one document.** The first one is extracted and the document
  flagged. This works in LLM mode only; rules-only mode cannot detect it.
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
