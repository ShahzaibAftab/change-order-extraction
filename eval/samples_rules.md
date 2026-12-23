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
| documents | 12 |
| scored fields | 87 |
| field accuracy | 65.5% |
| mean confidence | 0.626 |
| expected calibration error (ECE, lower is better) | 0.053 |
| Brier score (lower is better) | 0.091 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.935 |
| wrong fields | 30 |
| ...with confidence below review threshold | 30 |
| ...in documents flagged needs_review | 30 |
| **silent errors** (wrong field in an unflagged document) | **0** |
| documents flagged needs_review | 11 / 12 |
| documents with any error that were flagged | 8 / 8 |
| documents that must be flagged (gold) and were | 5 / 5 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 36 | 0.164 | 0.250 |
| 0.50-0.70 | 5 | 0.610 | 0.400 |
| 0.95-1.00 | 46 | 0.990 | 1.000 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 10 | 80.0% | 0.729 |
| contract_number | 10 | 90.0% | 0.771 |
| change_order_number | 10 | 80.0% | 0.714 |
| date | 9 | 77.8% | 0.750 |
| requested_by | 9 | 55.6% | 0.643 |
| description | 9 | 44.4% | 0.451 |
| amount | 10 | 50.0% | 0.354 |
| schedule_impact_days | 10 | 70.0% | 0.800 |
| approval_status | 10 | 40.0% | 0.422 |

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
