import pytest

from co_extract import rules
from co_extract.confidence import Calibrator
from co_extract.evaluation import run_set

from conftest import ROOT


def values(text):
    return {k: c.value for k, c in rules.extract(text).fields.items()}


def test_contract_sum_sentence_with_direction():
    v = values("The Contract Sum will be decreased by this Change Order in the amount of $3,200.00\n"
               "The Contract Time will be increased by seven (7) days.")
    assert v["amount"] == -3200.0
    assert v["schedule_impact_days"] == 7


def test_weeks_convert_and_a_bare_number_is_not_days():
    # regression: "two (2) weeks" used to be read as 2 days
    assert values("The Contract Time will be extended by two (2) weeks.")["schedule_impact_days"] == 14
    assert values("Time Extension: 3 weeks")["schedule_impact_days"] == 21


def test_months_are_not_converted_but_recorded():
    r = rules.extract("The Contract Time will be extended by three (3) months.")
    assert "schedule_impact_days" not in r.fields
    assert "three (3) months" in r.context["schedule_in_months"]


def test_unchanged_sum_and_time_are_zero_not_null():
    v = values("The Contract Sum will be unchanged.\nNo change in Contract Time.")
    assert v["amount"] == 0.0
    assert v["schedule_impact_days"] == 0


def test_distractor_lines_are_not_taken_as_the_amount():
    v = values("Original Contract Sum: $2,415,000.00\nRevised Contract Sum: $2,433,750.00\n"
               "Previous Change Orders: $38,420.00\nAmount due: $133,239.25")
    assert "amount" not in v


def test_form_labels_in_layout_columns():
    text = ("PROJECT:          Riverside CHC - Phase 2          CHANGE ORDER NUMBER:004\n"
            "                  1180 Riverside Dr                DATE:        03/14/2025\n"
            "CONTRACT DATE:    06/03/2024                       CONTRACT NO.: RCH-2024-117\n")
    v = values(text)
    assert v["project_name"] == "Riverside CHC - Phase 2"
    assert v["change_order_number"] == "004"
    assert v["date"] == "2025-03-14"          # not the contract date
    assert v["contract_number"] == "RCH-2024-117"


def test_signature_dates_are_not_the_document_date():
    v = values("Approved by Owner: /s/ J. Smith   Date: 04/09/2024")
    assert "date" not in v


def test_line_items_above_total_skip_subtotals():
    text = ("  Electrical labor       $ 2,816.00\n  Material               $ 1,142.50\n"
            "  Subtotal               $ 3,958.50\n  OH&P 10%               $   395.85\n"
            "  TOTAL REQUEST          $ 4,354.35\n")
    assert rules.extract(text).context["line_item_amounts"] == [2816.0, 1142.5, 395.85]


@pytest.mark.parametrize("docs,expected", [
    ("samples/docs", "samples/expected"),
    ("data/synthetic/docs", "data/synthetic/expected"),
])
def test_rules_never_produce_a_wrong_value_on_labelled_sets(docs, expected):
    """Regression guard for the property the confidence model relies on:
    the rules extractor may miss things, but what it returns is right."""
    results = run_set(ROOT / docs, ROOT / expected, llm=None, calibrator=Calibrator())
    wrong = [(d.stem, f.field, f.pred, f.gold) for d in results for f in d.fields if not f.correct and f.pred is not None]
    assert wrong == []
