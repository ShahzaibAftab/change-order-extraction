from datetime import date

from co_extract.grounding import QUOTE_ONLY, UNSUPPORTED, VERIFIED, ground, locate
from co_extract.normalize import squash

DOC = """CHANGE ORDER
Project:      Westerville Public Library Renovati0n
Contract N0.: WPL-23-0056       COR #:  9
Date:         11/O4/2024
The Contract Sum will be increased by this Change Order in the amount of $18,750.00
The Contract Time will be increased by five (5) days.
Change Order No. 17
"""
SQ = squash(DOC)


def g(field, value, evidence):
    return ground(field, value, evidence, DOC, SQ)


def test_locate_is_whitespace_and_case_insensitive():
    assert locate("contract n0.: wpl-23-0056", SQ)
    assert locate("in the amount of\n $18,750.00", SQ)


def test_locate_rejects_invented_quotes():
    assert not locate("Total credit to owner: $12,480.00", SQ)
    assert not locate(None, SQ)


def test_locate_tolerates_small_ocr_repairs_in_long_quotes():
    # the model "fixed" 0->o in the quote; still the same span
    assert locate("Project: Westerville Public Library Renovation", SQ)


def test_verified_when_value_reads_off_evidence():
    assert g("amount", 18750.0, "increased by this Change Order in the amount of $18,750.00") == VERIFIED
    assert g("schedule_impact_days", 5, "The Contract Time will be increased by five (5) days.") == VERIFIED
    assert g("contract_number", "WPL-23-0056", "Contract N0.: WPL-23-0056") == VERIFIED


def test_quote_only_when_value_is_not_in_the_quote():
    # date was repaired from OCR text: quote exists, value can't be read off it
    assert g("date", date(2024, 11, 4), "Date:         11/O4/2024") == QUOTE_ONLY
    # amount from a real quote that doesn't contain that number
    assert g("amount", 20000.0, "increased by this Change Order in the amount of $18,750.00") == QUOTE_ONLY


def test_unsupported_when_quote_is_not_in_document():
    assert g("amount", -12480.0, "Net credit: ($12,480.00)") == UNSUPPORTED


def test_short_ids_are_matched_as_tokens_not_substrings():
    # "7" must not be "found" inside "17"
    assert g("change_order_number", "7", "Change Order No. 17") == QUOTE_ONLY
    assert g("change_order_number", "17", "Change Order No. 17") == VERIFIED


def test_null_values_are_trivially_grounded():
    assert g("amount", None, None) == VERIFIED


def test_schedule_in_weeks_grounds_as_days():
    doc = "Contract Time: extended by two (2) weeks."
    sq = squash(doc)
    assert ground("schedule_impact_days", 14, doc, doc, sq) == VERIFIED
    assert ground("schedule_impact_days", 2, doc, doc, sq) == QUOTE_ONLY
