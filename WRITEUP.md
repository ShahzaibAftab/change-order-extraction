# Write-up: change-order extraction

## Approach

Two extractors with different failure modes, then checks that need no model:

1. **LLM.** One call to any OpenAI-compatible endpoint (JSON mode, temperature 0). For each
   field the model returns a value, a **verbatim quote** from the document, and a certainty.
   It also returns contract sums, line items and completion dates, used only for cross-checks.
2. **Rules.** Label regexes tuned for precision over recall. On all 73 labelled documents
   they never returned a wrong value (369 of 369, enforced by a test), but they miss many
   fields. They are the second opinion and the fallback when there is no key.
3. **Grounding.** The quote must be in the document and the value must be readable from it.
   If not, the value is withheld and becomes `null` with a review reason. That is how "null,
   never a guess" is enforced rather than just asked for in the prompt.
4. **Validation.** Ranges plus cross-field rules: sum before + change = sum after, line
   items add up to the amount, the sign matches credit or deduct wording, and completion
   dates match the schedule days. Estimated amounts and time stated in months go to review.
   A failed check sets `needs_review` and caps the field's confidence at 0.45.

stdout carries only the nine `{value, confidence}` fields and `needs_review`, as the schema
requires. Review reasons go to stderr; `--explain` prints each field's evidence.

## Why the confidence scores mean something

Confidence is not the model's self-rating. Each field gets an *evidence profile* from
signals the code can check: LLM or rules, quote verified or not, whether the other
extractor agrees, and the model's certainty. The score is the **measured accuracy of that
profile on labelled documents**, smoothed when data is thin and clamped to [0.01, 0.99].
So 0.9 means "fields with this evidence were right about 90% of the time".

The table is fitted on 60 generated documents (`data/synthetic`) and tested on 13
hand-written ones (`samples/`) that were never used for fitting. Each hand-written document
targets a failure mode: a credit in parentheses, distractor amounts in an email thread, OCR
damage, line items that don't add up, a rejected request, a pay application that isn't a
change order, a scanned PDF, a change order log, a change stated in weeks with an estimate.

Held-out results with `openai/gpt-oss-120b` (the committed outputs) and with no key:

| 13 documents, 96 fields | rules only | LLM + rules |
|---|---|---|
| fields correct | 65 (68%) | **93 (97%)** |
| invented values (a value where the document has none) | 0 | **0** |
| silent errors (wrong field in an unflagged document) | 0 | **0** |
| documents that must be flagged, flagged | 6 / 6 | 6 / 6 |
| calibration error (ECE): priors → fitted table | 0.249 → 0.051 | 0.054 → **0.015** |

- **The scores track accuracy.** In LLM mode, 86 fields scored 0.99 and 85 were right. In
  rules-only mode, fields under 0.5 averaged 0.16 and were right 24% of the time.
- **Every document with an error was flagged**, in both modes.
- AUROC (does confidence rank right above wrong?) is in `eval/`, but with three LLM errors
  it is too coarse to mean much.

**The one confident error.** In a rejected $6,200 request, the model quoted "No change to
Contract Sum" and returned amount 0 at 0.99. The quote is real, so grounding passed, and the
document was flagged only because another field failed. This is the main residual risk.

Caveats: 96 fields is a small sample, and I wrote both labelled sets. The synthetic set is
easy for the model (99%), so rarer evidence profiles still score from priors. Calibration is
specific to the model and prompt: with another model the CLI says the scores are
approximate. Refit with `make calibrate` on a few dozen real documents before relying on it.

## Failure modes

- **Wrong-but-real quotes.** If the model quotes a genuine span but the wrong one, grounding
  passes; only rules disagreement and the cross-field checks can catch it. The run shows it
  twice: the zero amount above, and a letter's addressee taken as the project name (0.92,
  unflagged, on three synthetic letters). Both are left unfixed: fixing them now would tune
  the pipeline to the documents it is scored on.
- **Scanned PDFs.** No OCR, so every field is null and the document is flagged.
- **Day/month order.** `03/04/2025` is read as US order; a day-first document is misread
  with no signal.
- **Judgment calls.** "Requested by", the date of a rejected request, and approval shown only
  by signatures. The prompt encodes one policy; a reviewer may disagree.
- **Several change orders in one document.** The first is extracted and the document
  flagged. LLM mode only.
- **Estimates and months.** Estimated amounts are extracted as stated and flagged. Months
  are never converted to days; weeks are (×7).
- **Bad input or configuration.** A damaged or empty file still gives one schema-valid,
  all-null, flagged object. A rejected key, unknown model or exhausted quota exits with code
  3 instead of quietly degrading. Timeouts and server errors fall back to rules and flag the
  record. With `LLM_MODEL` unset, a model is chosen from the endpoint's list.
- **Prompt injection.** Document text is treated as data, and an injected value must still
  appear in the document to survive grounding, but a document could steer which real span
  is chosen.
- **Limits.** Text over 60k characters is truncated and flagged. One currency is assumed.
  Working days are reported as stated.
