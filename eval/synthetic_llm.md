# Synthetic calibration set, in-sample (llm mode)

- docs: `data/synthetic/docs`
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
| documents | 60 |
| scored fields | 540 |
| field accuracy | 99.3% |
| mean confidence | 0.974 |
| expected calibration error (ECE, lower is better) | 0.021 |
| Brier score (lower is better) | 0.011 |
| AUROC: confidence separates right from wrong (0.5 = chance) | 0.957 |
| fields present in the document, extracted correctly | 499 / 499 |
| fields absent from the document, returned as null | 37 / 41 |
| wrong fields | 4 |
| ...**invented** (a value where the document has none) | **4** |
| ...missed (null where the document has a value) | 0 |
| ...wrong value (both have a value, ours differs) | 0 |
| ...with confidence below review threshold | 1 |
| ...in documents flagged needs_review | 1 |
| **silent errors** (wrong field in an unflagged document) | **3** |
| documents flagged needs_review | 13 / 60 |
| documents with any error that were flagged | 1 / 4 |
| documents that must be flagged (gold) and were | 9 / 10 |

## Reliability (is a 0.9 right 90% of the time?)

| confidence bin | fields | mean confidence | actual accuracy |
|---|---|---|---|
| 0.00-0.50 | 10 | 0.450 | 1.000 |
| 0.50-0.70 | 1 | 0.570 | 0.000 |
| 0.70-0.80 | 1 | 0.770 | 1.000 |
| 0.90-0.95 | 37 | 0.920 | 0.919 |
| 0.95-1.00 | 491 | 0.990 | 1.000 |

## Per field

| field | n | accuracy | mean confidence |
|---|---|---|---|
| project_name | 60 | 95.0% | 0.948 |
| contract_number | 60 | 100.0% | 0.990 |
| change_order_number | 60 | 100.0% | 0.990 |
| amount | 60 | 100.0% | 0.896 |
| schedule_impact_days | 60 | 100.0% | 0.989 |
| approval_status | 60 | 100.0% | 0.990 |
| date | 60 | 100.0% | 0.990 |
| requested_by | 60 | 98.3% | 0.983 |
| description | 60 | 100.0% | 0.990 |

## Silent errors

| doc | field | predicted | gold | confidence |
|---|---|---|---|---|
| syn_022_letter.txt | project_name | `Copper Canyon Fire District` | `null` | 0.92 |
| syn_032_letter.txt | project_name | `Lincoln Technical College` | `null` | 0.92 |
| syn_037_letter.txt | project_name | `Lincoln Technical College` | `null` | 0.92 |

## Per document

| document | wrong fields | needs_review | gold expects review |
|---|---|---|---|
| syn_000_form.txt | - | True | True |
| syn_001_form.txt | - | False | None |
| syn_002_letter.pdf | - | False | None |
| syn_003_email.txt | requested_by (`David Okonkwo`) | True | None |
| syn_004_note.txt | - | False | None |
| syn_005_form.txt | - | False | None |
| syn_006_form.pdf | - | False | None |
| syn_007_letter.txt | - | False | None |
| syn_008_email.pdf | - | False | None |
| syn_009_note.txt | - | False | None |
| syn_010_form.txt | - | False | None |
| syn_011_form.txt | - | False | None |
| syn_012_letter.txt | - | False | None |
| syn_013_email.pdf | - | False | None |
| syn_014_note.txt | - | False | None |
| syn_015_form.txt | - | True | True |
| syn_016_form.txt | - | False | None |
| syn_017_letter.txt | - | False | None |
| syn_018_email.txt | - | False | None |
| syn_019_note.txt | - | True | None |
| syn_020_form.txt | - | False | None |
| syn_021_form.pdf | - | False | None |
| syn_022_letter.txt | project_name (`Copper Canyon Fire District`) | False | None |
| syn_023_email.txt | - | False | None |
| syn_024_note.txt | - | True | None |
| syn_025_form.txt | - | False | None |
| syn_026_form.txt | - | True | True |
| syn_027_letter.txt | - | False | None |
| syn_028_email.txt | - | False | None |
| syn_029_note.txt | - | False | None |
| syn_030_form.txt | - | False | None |
| syn_031_form.txt | - | False | None |
| syn_032_letter.txt | project_name (`Lincoln Technical College`) | False | None |
| syn_033_email.txt | - | False | None |
| syn_034_note.txt | - | False | None |
| syn_035_form.txt | - | True | True |
| syn_036_form.txt | - | False | None |
| syn_037_letter.txt | project_name (`Lincoln Technical College`) | False | None |
| syn_038_email.txt | - | False | None |
| syn_039_note.txt | - | True | True |
| syn_040_form.txt | - | False | None |
| syn_041_form.txt | - | True | True |
| syn_042_letter.pdf | - | False | None |
| syn_043_email.txt | - | False | None |
| syn_044_note.txt | - | False | None |
| syn_045_form.txt | - | False | None |
| syn_046_form.txt | - | False | None |
| syn_047_letter.pdf | - | False | None |
| syn_048_email.txt | - | False | None |
| syn_049_note.txt | - | False | None |
| syn_050_form.pdf | - | True | True |
| syn_051_form.txt | - | False | None |
| syn_052_letter.txt | - | False | None |
| syn_053_email.txt | - | False | True |
| syn_054_note.pdf | - | True | None |
| syn_055_form.txt | - | True | True |
| syn_056_form.txt | - | True | True |
| syn_057_letter.txt | - | False | None |
| syn_058_email.pdf | - | False | None |
| syn_059_note.pdf | - | False | None |
