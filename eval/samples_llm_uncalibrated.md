# Held-out samples, priors only, no calibration (llm mode)

- docs: `samples/docs`
- mode: `llm`
- model: `openai/gpt-oss-120b`
- prompt_version: `2026-12-23.2`
- calibration: `priors only`
- calibration_fitted_on: `None`
- review_threshold: `0.8`
- run_date: `2026-12-23`

## Summary

| metric | value |
|---|---|
| documents | 13 |
| scored fields | 96 |
| field accuracy | 96.9% |
| mean confidence | 0.918 |
| expected calibration error (ECE, lower is better) | 0.054 |
| Brier score (lower is better) | 0.026 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.892 |
| fields present in the document, extracted correctly | 84 / 87 |
| fields absent from the document, returned as null | 9 / 9 |
| wrong fields | 3 |
| ...**invented** (a value where the document has none) | **0** |
| ...missed (null where the document has a value) | 1 |
| ...wrong value (both have a value, ours differs) | 2 |
| ...with confidence below review threshold | 2 |
| ...in documents flagged needs_review | 3 |
| **silent errors** (wrong field in an unflagged document) | **0** |
| documents flagged needs_review | 11 / 13 |
| documents with any error that were flagged | 2 / 2 |
| documents that must be flagged (gold) and were | 6 / 6 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 2 | 0.350 | 0.500 |
| 0.50-0.70 | 1 | 0.620 | 1.000 |
| 0.70-0.80 | 3 | 0.720 | 0.667 |
| 0.80-0.90 | 11 | 0.845 | 1.000 |
| 0.90-0.95 | 25 | 0.920 | 0.960 |
| 0.95-1.00 | 54 | 0.970 | 1.000 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 11 | 100.0% | 0.950 |
| contract_number | 11 | 100.0% | 0.944 |
| change_order_number | 11 | 100.0% | 0.950 |
| date | 10 | 100.0% | 0.918 |
| requested_by | 10 | 100.0% | 0.940 |
| description | 10 | 100.0% | 0.945 |
| amount | 11 | 90.9% | 0.875 |
| schedule_impact_days | 11 | 90.9% | 0.855 |
| approval_status | 11 | 90.9% | 0.891 |

## Per document

| document | wrong fields | needs_review | gold expects review |
|---|---|---|---|
| co_001_standard_form.pdf | approval_status (`pending`) | True | False |
| co_002_credit_table.pdf | - | False | False |
| co_003_email_thread.txt | - | False | None |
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
