from datetime import date

import pytest

from co_extract.normalize import (
    canonical_id,
    find_dates,
    find_day_counts,
    find_money,
    parse_date,
    parse_days,
    parse_money,
    parse_status,
    same_value,
)


@pytest.mark.parametrize("raw,expected", [
    ("$1,250.00", 1250.0),
    ("($12,480.00)", -12480.0),
    ("-$1,250", -1250.0),
    ("$ -1,250.00", -1250.0),
    ("1,250.00 CR", -1250.0),
    ("credit of $300", -300.0),
    ("USD 4,000", 4000.0),
    (18750, 18750.0),
    (-99.5, -99.5),
    ("4310", 4310.0),
    ("$1,000 and $2,000", None),   # ambiguous -> no guess
    ("TBD", None),
    ("", None),
    (None, None),
    (True, None),
])
def test_parse_money(raw, expected):
    assert parse_money(raw) == expected


def test_find_money_keeps_local_sign():
    assert find_money("adds $31,200.00 to the revised sum of $6,928,500.00") == [31200.0, 6928500.0]
    assert find_money("Net: ($12,480.00) CREDIT") == [-12480.0]
    assert find_money("Labor  $2,816.00   Material  $1,142.50 CR") == [2816.0, -1142.5]


@pytest.mark.parametrize("raw,expected", [
    ("03/14/2025", date(2025, 3, 14)),
    ("3/4/25", date(2025, 3, 4)),
    ("2025-01-27", date(2025, 1, 27)),
    ("March 3rd, 2025", date(2025, 3, 3)),
    ("Mar. 3, 2025", date(2025, 3, 3)),
    ("8 July 2025", date(2025, 7, 8)),
    ("4th of March, 2025", date(2025, 3, 4)),
    ("Tuesday, April 22, 2025 4:51 PM", date(2025, 4, 22)),
    ("25/12/2024", date(2024, 12, 25)),   # first part can't be a month -> day-first
    ("March 2025", None),                 # no day -> never fill one in
    ("6/3", None),                        # no year -> never fill one in
    ("02/30/2025", None),                 # impossible date
    ("11/O4/2024", None),                 # OCR damage is not silently repaired
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_find_dates_in_order_without_double_counting():
    text = "Original Substantial Completion Date: June 30, 2026  Revised: 2026-07-21"
    assert find_dates(text) == [date(2026, 6, 30), date(2026, 7, 21)]


@pytest.mark.parametrize("raw,expected", [
    (5, 5), ("+5", 5), ("-3", -3), ("14 calendar days", 14), ("3 working days", 3),
    (4.0, 4), (4.5, None), ("TBD", None), (None, None),
    ("two weeks", 14), ("two (2) weeks", 14), ("-1 week", -7), ("twenty-one days", 21),
    ("3 months", None),   # a month is not a fixed number of days: never converted
])
def test_parse_days(raw, expected):
    assert parse_days(raw) == expected


def test_day_counts_include_number_words():
    assert {14, 5} <= find_day_counts("extended by fourteen (14) days; five more")
    assert 21 in find_day_counts("twenty-one days")


@pytest.mark.parametrize("raw,expected", [
    ("APPROVED", "approved"), ("Approved - proceed", "approved"), ("not approved", "rejected"),
    ("Denied", "rejected"), ("Submitted for approval", "pending"), ("Pending Owner Approval", "pending"),
    ("pending", "pending"), ("maybe", None),
])
def test_parse_status(raw, expected):
    assert parse_status(raw) == expected


def test_change_order_ids_compare_canonically():
    assert canonical_id("CO-007", change_order=True) == "7"
    assert canonical_id("C.O. #7", change_order=True) == "7"
    assert canonical_id("Change Order No. 007", change_order=True) == "7"
    assert canonical_id("17", change_order=True) == "17"
    assert same_value("change_order_number", "CO-007", "7")
    assert not same_value("change_order_number", "17", "7")


def test_same_value_names_and_amounts():
    assert same_value("requested_by", "Owner (Franklin County Health District)", "Franklin County Health District")
    assert not same_value("requested_by", "Franklin County", "Keystone Builders")
    assert same_value("amount", "($12,480.00)", -12480)
    assert not same_value("amount", 12480, -12480)
    assert same_value("date", "March 14, 2025", "2025-03-14")


def test_status_evidence_words_handle_signatures_and_negation():
    from co_extract.normalize import status_words_in
    assert status_words_in("BY: /s/ T. Okafor") == {"approved"}
    assert status_words_in("Signed: Dr. A. Mensah, Superintendent") == {"approved"}
    assert status_words_in("not signed by owner") == {"pending"}
    assert status_words_in("Change order not approved") == {"rejected"}


def test_day_counts_respect_units():
    assert find_day_counts("extended by two (2) weeks") == {14}   # not 2
    assert find_day_counts("extended by three (3) months") == set()
    assert find_day_counts("Days: 4") == {4}                      # bare table cell kept
