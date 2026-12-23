# Synthetic calibration set, in-sample (rules mode)

- docs: `data/synthetic/docs`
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
| documents | 60 |
| scored fields | 540 |
| field accuracy | 66.1% |
| mean confidence | 0.649 |
| expected calibration error (ECE, lower is better) | 0.012 |
| Brier score (lower is better) | 0.050 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.980 |
| wrong fields | 183 |
| ...with confidence below review threshold | 183 |
| ...in documents flagged needs_review | 183 |
| **silent errors** (wrong field in an unflagged document) | **0** |
| documents flagged needs_review | 57 / 60 |
| documents with any error that were flagged | 51 / 51 |
| documents that must be flagged (gold) and were | 8 / 8 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 209 | 0.149 | 0.158 |
| 0.50-0.70 | 22 | 0.610 | 0.682 |
| 0.95-1.00 | 309 | 0.990 | 1.000 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 60 | 45.0% | 0.454 |
| contract_number | 60 | 78.3% | 0.771 |
| change_order_number | 60 | 88.3% | 0.883 |
| amount | 60 | 43.3% | 0.386 |
| schedule_impact_days | 60 | 88.3% | 0.851 |
| approval_status | 60 | 68.3% | 0.671 |
| date | 60 | 83.3% | 0.822 |
| requested_by | 60 | 61.7% | 0.613 |
| description | 60 | 38.3% | 0.392 |

## Per document

| document | wrong fields | needs_review | gold expects review |
|---|---|---|---|
| syn_000_form.txt | contract_number (`None`), amount (`None`), requested_by (`None`) | True | True |
| syn_001_form.txt | change_order_number (`None`), schedule_impact_days (`None`) | True | None |
| syn_002_letter.pdf | project_name (`None`), amount (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_003_email.txt | project_name (`None`), amount (`None`), description (`None`) | True | None |
| syn_004_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_005_form.txt | - | False | None |
| syn_006_form.pdf | - | True | None |
| syn_007_letter.txt | project_name (`None`), amount (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_008_email.pdf | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_009_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_010_form.txt | change_order_number (`None`) | True | None |
| syn_011_form.txt | - | True | None |
| syn_012_letter.txt | project_name (`None`), approval_status (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_013_email.pdf | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_014_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_015_form.txt | change_order_number (`None`) | True | True |
| syn_016_form.txt | approval_status (`None`) | True | None |
| syn_017_letter.txt | project_name (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_018_email.txt | amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_019_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_020_form.txt | change_order_number (`None`) | True | None |
| syn_021_form.pdf | approval_status (`None`) | True | None |
| syn_022_letter.txt | amount (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_023_email.txt | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_024_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), schedule_impact_days (`None`), description (`None`) | True | None |
| syn_025_form.txt | project_name (`None`), amount (`None`), description (`None`) | True | None |
| syn_026_form.txt | - | True | True |
| syn_027_letter.txt | project_name (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_028_email.txt | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_029_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_030_form.txt | change_order_number (`None`) | True | None |
| syn_031_form.txt | - | False | None |
| syn_032_letter.txt | amount (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_033_email.txt | project_name (`None`), amount (`None`), schedule_impact_days (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_034_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_035_form.txt | - | True | True |
| syn_036_form.txt | approval_status (`None`) | True | None |
| syn_037_letter.txt | date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_038_email.txt | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_039_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), schedule_impact_days (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_040_form.txt | - | True | None |
| syn_041_form.txt | approval_status (`None`) | True | True |
| syn_042_letter.pdf | project_name (`None`), amount (`None`), schedule_impact_days (`None`), approval_status (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_043_email.txt | project_name (`None`), amount (`None`), description (`None`) | True | None |
| syn_044_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_045_form.txt | approval_status (`None`) | True | None |
| syn_046_form.txt | - | True | None |
| syn_047_letter.pdf | project_name (`None`), amount (`None`), approval_status (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_048_email.txt | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_049_note.txt | project_name (`None`), contract_number (`None`), amount (`None`), schedule_impact_days (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_050_form.pdf | change_order_number (`None`) | True | True |
| syn_051_form.txt | - | False | None |
| syn_052_letter.txt | project_name (`None`), amount (`None`), description (`None`) | True | None |
| syn_053_email.pdf | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_054_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_055_form.txt | schedule_impact_days (`None`) | True | True |
| syn_056_form.txt | change_order_number (`None`), approval_status (`None`) | True | True |
| syn_057_letter.txt | project_name (`None`), amount (`None`), date (`None`), requested_by (`None`), description (`None`) | True | None |
| syn_058_email.pdf | project_name (`None`), amount (`None`), approval_status (`None`), description (`None`) | True | None |
| syn_059_note.pdf | project_name (`None`), contract_number (`None`), amount (`None`), requested_by (`None`), description (`None`) | True | None |
