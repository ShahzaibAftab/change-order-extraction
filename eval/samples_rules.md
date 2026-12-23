# Held-out hand-written samples (rules mode)

- docs: `samples/docs`
- mode: `rules-only`
- model: `None`
- prompt_version: `None`
- calibration: `calibration/calibration.json`
- calibration_fitted_on: `rules: data/synthetic/docs (60 documents, 540 fields)`
- review_threshold: `0.8`
- run_date: `2026-12-23`

## Summary

| metric | value |
|---|---|
| documents | 13 |
| scored fields | 96 |
| field accuracy | 67.7% |
| mean confidence | 0.650 |
| expected calibration error (ECE, lower is better) | 0.051 |
| Brier score (lower is better) | 0.083 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.945 |
| fields present in the document, extracted correctly | 56 / 87 |
| fields absent from the document, returned as null | 9 / 9 |
| wrong fields | 31 |
| ...**invented** (a value where the document has none) | **0** |
| ...missed (null where the document has a value) | 31 |
| ...wrong value (both have a value, ours differs) | 0 |
| ...with confidence below review threshold | 31 |
| ...in documents flagged needs_review | 31 |
| **silent errors** (wrong field in an unflagged document) | **0** |
| documents flagged needs_review | 12 / 13 |
| documents with any error that were flagged | 9 / 9 |
| documents that must be flagged (gold) and were | 6 / 6 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 37 | 0.157 | 0.243 |
| 0.50-0.70 | 5 | 0.630 | 0.400 |
| 0.95-1.00 | 54 | 0.990 | 1.000 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 11 | 81.8% | 0.753 |
| contract_number | 11 | 90.9% | 0.791 |
| change_order_number | 11 | 81.8% | 0.739 |
| date | 10 | 80.0% | 0.771 |
| requested_by | 10 | 60.0% | 0.678 |
| description | 10 | 50.0% | 0.505 |
| amount | 11 | 45.5% | 0.324 |
| schedule_impact_days | 11 | 72.7% | 0.826 |
| approval_status | 11 | 45.5% | 0.466 |

## Per document

| document | wrong fields | needs_review | gold expects review |
|---|---|---|---|
| co_001_standard_form.pdf | approval_status (`None`) | True | False |
| co_002_credit_table.pdf | - | False | False |
| co_003_email_thread.txt | project_name (`None`), requested_by (`None`), description (`None`), amount (`None`), schedule_impact_days (`None`), approval_status (`None`) | True | None |
| co_004_ocr_scan.txt | contract_number (`None`), change_order_number (`None`), date (`None`), description (`None`), amount (`None`) | True | None |
| co_005_line_items_mismatch.txt | approval_status (`None`) | True | True |
| co_006_time_only.pdf | requested_by (`None`), schedule_impact_days (`None`), approval_status (`None`) | True | None |
| co_007_rejected_request.txt | change_order_number (`None`), description (`None`), amount (`None`), schedule_impact_days (`None`), approval_status (`None`) | True | None |
| co_008_field_note.txt | requested_by (`None`), description (`None`), amount (`None`), approval_status (`None`) | True | True |
| co_009_pay_application.txt | - | True | True |
| co_010_letter_many_amounts.pdf | project_name (`None`), date (`None`), requested_by (`None`), description (`None`), amount (`None`) | True | None |
| co_011_scanned_no_text_layer.pdf | - | True | True |
| co_012_change_order_log.txt | - | True | True |
| co_013_weeks_and_estimate.txt | amount (`None`) | True | True |
