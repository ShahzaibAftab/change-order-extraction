from datetime import date

from co_extract.validate import check

TODAY = date(2026, 12, 23)


def codes(values, context=None, evidence=None, doc_text=""):
    base = {"amount": None, "schedule_impact_days": None, "date": None, "change_order_number": None}
    base.update(values)
    return {i.code for i in check(base, context or {}, evidence or {}, doc_text=doc_text, today=TODAY)}


def test_clean_record_has_no_issues():
    assert codes(
        {"amount": 18750.0, "schedule_impact_days": 5, "date": date(2025, 3, 14), "change_order_number": "004"},
        {"contract_sum_before": 2453420.0, "contract_sum_after": 2472170.0, "line_item_amounts": [14200, 2950, 1600]},
        {"amount": "increased by this Change Order in the amount of $18,750.00"},
    ) == set()


def test_ranges():
    assert "amount_out_of_range" in codes({"amount": 75_000_000.0})
    assert "schedule_out_of_range" in codes({"schedule_impact_days": 1200})
    assert "date_out_of_range" in codes({"date": date(1985, 1, 1)})
    assert "date_out_of_range" in codes({"date": date(2027, 6, 1)})
    assert "change_order_number_format" in codes({"change_order_number": "pending"})


def test_contract_sums_must_reconcile():
    ctx = {"contract_sum_before": 2453420.0, "contract_sum_after": 2472170.0}
    assert "contract_sum_mismatch" not in codes({"amount": 18750.0}, ctx)
    # the classic distractor: the new contract sum taken as the change amount
    assert "contract_sum_mismatch" in codes({"amount": 2472170.0}, ctx)


def test_large_change_relative_to_contract():
    assert "amount_large_vs_contract" in codes({"amount": 2472170.0}, {"contract_sum_before": 2453420.0})


def test_line_items_must_sum_to_amount():
    assert "line_items_mismatch" in codes({"amount": 9510.0}, {"line_item_amounts": [1850.0, 4960.0, 2340.0]})
    assert "line_items_mismatch" not in codes({"amount": 9150.0}, {"line_item_amounts": [1850.0, 4960.0, 2340.0]})
    # credits: items and total may be signed differently in the source; compare magnitudes
    assert "line_items_mismatch" not in codes({"amount": -12480.0}, {"line_item_amounts": [-9860.0, -3120.0, 500.0]})


def test_completion_dates_must_match_schedule_impact():
    ctx = {"original_completion_date": date(2026, 6, 30), "revised_completion_date": date(2026, 7, 21)}
    assert "completion_dates_mismatch" not in codes({"schedule_impact_days": 21}, ctx)
    assert "completion_dates_mismatch" in codes({"schedule_impact_days": 14}, ctx)


def test_amount_sign_against_source_language():
    assert "amount_sign" in codes({"amount": 12480.0}, evidence={"amount": "Net Change Order Amount: ($12,480.00) CREDIT"})
    assert "amount_sign" not in codes({"amount": -12480.0}, evidence={"amount": "Net Change Order Amount: ($12,480.00) CREDIT"})
    assert "amount_sign" in codes({"amount": -4310.0}, evidence={"amount": "This change order adds $4,310.00"})


def test_estimated_amounts_go_to_review_without_capping_confidence():
    doc = "Cost: the Contractor's estimate is approximately $7,500.00, subject to final\npricing."
    issues = check({"amount": 7500.0}, {}, {"amount": "$7,500.00"}, doc_text=doc, today=TODAY)
    est = [i for i in issues if i.code == "amount_is_estimate"]
    assert est and est[0].caps_confidence is False     # quote alone lacked the word; its line has it
    assert "amount_is_estimate" in codes({"amount": 850.0}, evidence={"amount": "Price: $850 NTE, T&M."})
    assert "amount_is_estimate" not in codes({"amount": 18750.0}, evidence={"amount": "in the amount of $18,750.00"})


def test_time_stated_in_months_is_flagged():
    ctx = {"schedule_in_months": "extended by three (3) months"}
    assert "schedule_in_months" in codes({"schedule_impact_days": None}, ctx)
    assert "schedule_in_months" in codes({"schedule_impact_days": 90}, ctx)   # a conversion is a guess
