# Held-out hand-written samples (llm mode)

- docs: `samples/docs`
- mode: `llm`
- model: `openai/gpt-oss-120b`
- prompt_version: `2026-12-23.2`
- calibration: `calibration/calibration.json`
- calibration_fitted_on: `rules: data/synthetic/docs (60 documents, 540 fields); llm: data/synthetic/docs (60 documents, 540 fields)`
- review_threshold: `0.8`
- run_date: `2026-12-23`

## Summary

| metric | value |
|---|---|
| documents | 13 |
| scored fields | 96 |
| field accuracy | 96.9% |
| mean confidence | 0.956 |
| expected calibration error (ECE, lower is better) | 0.015 |
| Brier score (lower is better) | 0.025 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.805 |
| fields present in the document, extracted correctly | 84 / 87 |
| fields absent from the document, returned as null | 9 / 9 |
| wrong fields | 3 |
| ...**invented** (a value where the document has none) | **0** |
| ...missed (null where the document has a value) | 1 |
| ...wrong value (both have a value, ours differs) | 2 |
| ...with confidence below review threshold | 2 |
| ...in documents flagged needs_review | 3 |
| **silent errors** (wrong field in an unflagged document) | **0** |
| documents flagged needs_review | 12 / 13 |
| documents with any error that were flagged | 2 / 2 |
| documents that must be flagged (gold) and were | 6 / 6 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 2 | 0.350 | 0.500 |
| 0.50-0.70 | 2 | 0.595 | 1.000 |
| 0.70-0.80 | 4 | 0.732 | 0.750 |
| 0.90-0.95 | 2 | 0.920 | 1.000 |
| 0.95-1.00 | 86 | 0.990 | 0.988 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 11 | 100.0% | 0.977 |
| contract_number | 11 | 100.0% | 0.990 |
| change_order_number | 11 | 100.0% | 0.990 |
| date | 10 | 100.0% | 0.953 |
| requested_by | 10 | 100.0% | 0.948 |
| description | 10 | 100.0% | 0.990 |
| amount | 11 | 90.9% | 0.921 |
| schedule_impact_days | 11 | 90.9% | 0.898 |
| approval_status | 11 | 90.9% | 0.941 |

## Per document

| document | wrong fields | needs_review | gold expects review |
|---|---|---|---|
| co_001_standard_form.pdf | approval_status (`pending`) | True | False |
| co_002_credit_table.pdf | - | False | False |
| co_003_email_thread.txt | - | True | None |
| co_004_ocr_scan.txt | - | True | None |
| co_005_line_items_mismatch.txt | - | True | True |
| co_006_time_only.pdf | - | True | None |
| co_007_rejected_request.txt | amount (`0.0`), schedule_impact_days (`None`) | True | None |
| co_008_field_note.txt | - | True | True |
| co_009_pay_application.txt | - | True | True |
| co_010_letter_many_amounts.pdf | - | True | None |
| co_011_scanned_no_text_layer.pdf | - | True | True |
| co_012_change_order_log.txt | - | True | True |
| co_013_weeks_and_estimate.txt | - | True | True |
