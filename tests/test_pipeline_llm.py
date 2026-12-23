"""End-to-end pipeline behaviour with a scripted LLM (no network).

Each test feeds a specific model reply for a real sample document and checks
how grounding, cross-checking and validation treat it.
"""

import httpx
import openai

import pytest

from co_extract.confidence import CHECK_FAILED_CAP
from co_extract.llm import LLMConfigError

from conftest import CO_002_CONTEXT, CO_002_FIELDS, SAMPLES, extract, fake_llm, llm_reply

CO_001 = SAMPLES / "co_001_standard_form.pdf"
CO_002 = SAMPLES / "co_002_credit_table.pdf"
CO_003 = SAMPLES / "co_003_email_thread.txt"


def test_faithful_reply_is_trusted_and_not_flagged():
    out, trace = extract(CO_002, fake_llm(llm_reply(CO_002_FIELDS, context=CO_002_CONTEXT)))
    assert out["amount"]["value"] == -12480.0
    assert out["schedule_impact_days"]["value"] == 0
    assert out["date"]["value"] == "2025-02-06"
    assert out["needs_review"] is False, trace["review_reasons"]
    assert all(out[f]["confidence"] >= 0.8 for f in CO_002_FIELDS)
    assert trace["fields"]["amount"]["profile"] == "llm|value|verified|agree|high"


def test_invented_evidence_withholds_value_instead_of_guessing():
    # Email has no contract number; the model invents one with a fake quote.
    fields = {"contract_number": ("RCH-2024-117", "Contract No. RCH-2024-117", "medium"),
              "change_order_number": ("6", "issued as Change Order No. 6", "high")}
    out, trace = extract(CO_003, fake_llm(llm_reply(fields)))
    assert out["contract_number"]["value"] is None
    assert trace["fields"]["contract_number"]["withheld"] == "RCH-2024-117"
    assert out["needs_review"] is True
    assert any("withheld" in r for r in trace["review_reasons"])


def test_sign_error_is_caught_by_validation_and_cross_check():
    fields = dict(CO_002_FIELDS, amount=(12480.0, "Net Change Order Amount: ($12,480.00) CREDIT", "high"))
    out, trace = extract(CO_002, fake_llm(llm_reply(fields, context=CO_002_CONTEXT)))
    assert out["needs_review"] is True
    assert out["amount"]["confidence"] <= CHECK_FAILED_CAP
    assert trace["fields"]["amount"]["profile"].startswith("llm|value|verified|disagree")
    assert any(r.startswith("amount_sign") for r in trace["review_reasons"])


def test_distractor_amount_is_caught_by_contract_sum_check():
    fields = {
        "change_order_number": ("004", "CHANGE ORDER NUMBER:004", "high"),
        "amount": (2472170.0, "The new Contract Sum including this Change Order will be $2,472,170.00", "high"),
    }
    ctx = {"contract_sum_before": 2453420.0, "contract_sum_after": 2472170.0}
    out, trace = extract(CO_001, fake_llm(llm_reply(fields, context=ctx)))
    assert out["needs_review"] is True
    reasons = " ".join(trace["review_reasons"])
    assert "contract_sum_mismatch" in reasons and "amount_large_vs_contract" in reasons
    assert out["amount"]["confidence"] <= CHECK_FAILED_CAP


def test_partial_date_from_model_is_not_completed():
    fields = dict(CO_002_FIELDS, date=("February 2025", "February 6, 2025", "medium"))
    out, trace = extract(CO_002, fake_llm(llm_reply(fields, context=CO_002_CONTEXT)))
    # model value is unusable; the independent rules value is used, at lower confidence
    assert out["date"]["value"] == "2025-02-06"
    assert trace["fields"]["date"]["profile"] == "rules|value|-|llm_withheld|-"
    assert out["needs_review"] is True


def test_model_null_but_rules_found_value_goes_to_review():
    fields = dict(CO_002_FIELDS, change_order_number=(None, None, "low"))
    out, trace = extract(CO_002, fake_llm(llm_reply(fields, context=CO_002_CONTEXT)))
    assert out["change_order_number"]["value"] == "11"
    assert trace["fields"]["change_order_number"]["profile"] == "rules|value|-|llm_null|-"
    assert out["needs_review"] is True


def test_llm_failure_falls_back_to_rules_and_flags():
    err = openai.APIConnectionError(request=httpx.Request("POST", "http://x/v1/chat/completions"))
    out, trace = extract(CO_002, fake_llm(err))
    assert trace["mode"] == "rules (llm failed)"
    assert out["amount"]["value"] == -12480.0   # rules still recover what they can
    assert out["needs_review"] is True
    assert any("LLM extraction failed" in r for r in trace["review_reasons"])


def test_non_change_order_is_flagged():
    fields = {"project_name": ("Riverside Community Health Center - Phase 2", "Project: Riverside Community Health Center - Phase 2", "high")}
    out, trace = extract(SAMPLES / "co_009_pay_application.txt", fake_llm(llm_reply(fields, is_change_order=False)))
    assert out["needs_review"] is True
    assert "document does not appear to be a change order" in trace["review_reasons"]


def test_multiple_change_orders_are_flagged():
    out, trace = extract(SAMPLES / "co_012_change_order_log.txt", fake_llm(llm_reply({}, multiple=True)))
    assert any("more than one change order" in r for r in trace["review_reasons"])


def test_malformed_reply_gets_one_repair_attempt():
    llm = fake_llm("Sure! Here is the data you asked for.", llm_reply(CO_002_FIELDS, context=CO_002_CONTEXT))
    out, trace = extract(CO_002, llm)
    assert out["amount"]["value"] == -12480.0
    assert len(llm.client.chat.completions.calls) == 2


def test_omitted_fields_are_reported():
    out, trace = extract(CO_002, fake_llm(llm_reply(CO_002_FIELDS, context=CO_002_CONTEXT, omit=("approval_status",))))
    assert any("omitted fields: approval_status" in r for r in trace["review_reasons"])


def test_scanned_pdf_returns_all_null_and_flags():
    out, trace = extract(SAMPLES / "co_011_scanned_no_text_layer.pdf", fake_llm())  # LLM must not even be called
    assert all(out[f]["value"] is None for f in CO_002_FIELDS)
    assert out["needs_review"] is True
    assert "no usable text layer" in trace["review_reasons"][0]


def test_bad_credentials_stop_the_run_instead_of_degrading():
    err = openai.AuthenticationError("invalid api key", response=httpx.Response(401, request=httpx.Request("POST", "http://x")), body=None)
    with pytest.raises(LLMConfigError):
        extract(CO_002, fake_llm(err))


def test_output_is_exactly_the_contract():
    out, trace = extract(CO_002, fake_llm(llm_reply(CO_002_FIELDS, context=CO_002_CONTEXT)))
    assert set(out) == set(CO_002_FIELDS) | {"needs_review"}
    assert all(set(v) == {"value", "confidence"} for k, v in out.items() if k != "needs_review")
    assert trace["review_reasons"] == []


def test_weeks_are_days_and_estimates_are_flagged():
    doc = SAMPLES / "co_013_weeks_and_estimate.txt"
    fields = {
        "change_order_number": ("18", "CHANGE ORDER No. 18", "high"),
        "amount": (7500.0, "approximately $7,500.00", "high"),
        "schedule_impact_days": (14, "Contract Time: extended by two (2) weeks.", "high"),
    }
    out, trace = extract(doc, fake_llm(llm_reply(fields)))
    assert out["schedule_impact_days"]["value"] == 14
    assert trace["fields"]["schedule_impact_days"]["profile"] == "llm|value|verified|agree|high"
    assert out["amount"]["value"] == 7500.0
    assert out["needs_review"] is True
    assert any(r.startswith("amount_is_estimate") for r in trace["review_reasons"])


def test_weeks_left_unconverted_by_the_model_disagree_with_rules():
    doc = SAMPLES / "co_013_weeks_and_estimate.txt"
    fields = {"schedule_impact_days": (2, "Contract Time: extended by two (2) weeks.", "high")}
    out, trace = extract(doc, fake_llm(llm_reply(fields)))
    assert trace["fields"]["schedule_impact_days"]["profile"] == "llm|value|quote_only|disagree|high"
    assert out["schedule_impact_days"]["confidence"] < 0.8
