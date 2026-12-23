import pytest

from co_extract.confidence import SMOOTHING_K, Calibrator, Profile, build_table, prior
from co_extract.evaluation import error_kind, matches, run_set
from co_extract.llm import LLMError
from conftest import ROOT, fake_llm


def p(**kw):
    base = dict(source="llm", kind="value", grounding="verified", agreement="single", certainty="high")
    base.update(kw)
    return Profile(**base)


def test_priors_respect_evidence_ordering():
    assert prior(p(grounding="verified")) > prior(p(grounding="quote_only"))
    assert prior(p(agreement="agree")) > prior(p(agreement="single")) > prior(p(agreement="disagree"))
    assert prior(p(certainty="high")) > prior(p(certainty="medium")) > prior(p(certainty="low"))
    assert prior(Profile("llm", "null", agreement="both_null")) > prior(Profile("llm", "null", agreement="withheld"))


def test_unseen_profile_scores_its_prior():
    assert abs(Calibrator().score("amount", p()) - prior(p())) < 1e-9


def test_calibration_moves_score_towards_observed_accuracy():
    key = p().key
    # 40 observations of this profile, only 20 correct -> score near 0.5, not the 0.92 prior
    records = [("amount", key, i % 2 == 0) for i in range(40)]
    cal = Calibrator(build_table(records, {}))
    s = cal.score("amount", p())
    assert 0.5 < s < 0.6
    # another field with no own data backs off to the pooled estimate
    pooled = (20 + SMOOTHING_K * prior(p())) / (40 + SMOOTHING_K)
    assert abs(cal.score("date", p()) - pooled) < 1e-9


def test_gold_matching_rules():
    assert matches("amount", -12480.0, -12480)
    assert matches("contract_number", None, None)
    assert not matches("contract_number", "X-1", None)          # a value where gold says absent is wrong
    assert not matches("amount", None, 100.0)                     # a null where gold has a value is wrong
    assert matches("requested_by", "Franklin County Health District", {"any_of": ["Owner (Franklin County Health District)"]})
    assert matches("approval_status", None, {"any_of": ["pending", None]})
    assert matches("description", "Relocate three floor drains in Kitchen 108", {"keywords": ["floor drain", "relocat", "kitchen"]})
    assert not matches("description", "Add outlets", {"keywords": ["floor drain", "relocat", "kitchen"]})
    assert matches("change_order_number", "CO-007", "7")


def test_error_kinds():
    assert error_kind("X-1", None) == "invented"
    assert error_kind("approved", {"any_of": [None]}) == "invented"
    assert error_kind(None, 100.0) == "missed"
    assert error_kind(90.0, 100.0) == "wrong_value"
    assert error_kind("approved", {"any_of": ["pending", None]}) == "wrong_value"


def test_batch_run_stops_when_llm_falls_back(tmp_path):
    # A transient LLM failure makes a single extract fall back to rules, but a
    # calibration/eval run must stop: rules output scored as LLM evidence would
    # skew the table.
    docs, gold = tmp_path / "docs", tmp_path / "expected"
    docs.mkdir(); gold.mkdir()
    src = ROOT / "samples" / "docs" / "co_004_ocr_scan.txt"
    (docs / src.name).write_text(src.read_text())
    (gold / "co_004_ocr_scan.json").write_text((ROOT / "samples" / "expected" / "co_004_ocr_scan.json").read_text())

    with pytest.raises(RuntimeError, match="fell back to rules"):
        run_set(docs, gold, llm=fake_llm(LLMError("timeout")), calibrator=Calibrator(), require_llm=True)
    recs = run_set(docs, gold, llm=fake_llm(LLMError("timeout")), calibrator=Calibrator())
    assert recs[0].trace["mode"] == "rules (llm failed)"
