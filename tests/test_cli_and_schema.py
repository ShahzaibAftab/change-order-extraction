import json
import os
import shutil
import subprocess
import sys

import pytest
from jsonschema import Draft202012Validator

from co_extract.validate import schema_errors

from conftest import ROOT, SAMPLES, FakeOpenAI


def _env():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "MAKE", "MFLAGS"))}
    env["PYTHONPATH"] = str(ROOT / "src")
    return env


def test_published_schema_is_valid(schema):
    Draft202012Validator.check_schema(schema)


def test_schema_rejects_bad_outputs(schema):
    good = {f: {"value": None, "confidence": 0.5} for f in (
        "project_name", "contract_number", "change_order_number", "date", "requested_by",
        "description", "amount", "schedule_impact_days", "approval_status")}
    good.update(needs_review=True)
    assert schema_errors(good, schema) == []
    for patch in (
        {"amount": {"value": "12,480", "confidence": 0.9}},           # string amount
        {"date": {"value": "03/14/2025", "confidence": 0.9}},         # not ISO
        {"schedule_impact_days": {"value": 2.5, "confidence": 0.9}},  # not an integer
        {"approval_status": {"value": "maybe", "confidence": 0.9}},
        {"project_name": {"value": "X", "confidence": 1.2}},
        {"project_name": {"value": "X"}},                             # confidence missing
        {"review_reasons": ["x"]},                                    # nothing beyond the contract
        {"amount": {"value": 1.0, "confidence": 0.9, "evidence": "x"}},
    ):
        assert schema_errors({**good, **patch}, schema), patch
    bad = dict(good)
    del bad["needs_review"]
    assert schema_errors(bad, schema)


def test_committed_sample_outputs_are_schema_valid(schema):
    outputs = sorted((ROOT / "samples" / "outputs").glob("*.json"))
    docs = {p.stem for p in SAMPLES.iterdir()}
    assert {p.stem for p in outputs} == docs, "every sample document needs a committed output"
    for p in outputs:
        assert schema_errors(json.loads(p.read_text()), schema) == [], p.name


def test_cli_prints_only_json_to_stdout(schema):
    proc = subprocess.run([sys.executable, "-m", "co_extract", str(SAMPLES / "co_002_credit_table.pdf")],
                          capture_output=True, text=True, env=_env(), cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert schema_errors(out, schema) == []
    assert set(out) == {*good_keys(), "needs_review"}
    assert "LLM_API_KEY is not set" in proc.stderr


def good_keys():
    return ("project_name", "contract_number", "change_order_number", "date", "requested_by",
            "description", "amount", "schedule_impact_days", "approval_status")


def test_cli_writes_review_reasons_to_stderr_only():
    proc = subprocess.run([sys.executable, "-m", "co_extract", str(SAMPLES / "co_005_line_items_mismatch.txt")],
                          capture_output=True, text=True, env=_env(), cwd=ROOT)
    out = json.loads(proc.stdout)
    assert out["needs_review"] is True
    assert "line_items_mismatch" in proc.stderr and "line_items_mismatch" not in proc.stdout


def test_corrupt_pdf_still_yields_one_flagged_object(tmp_path, schema):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf")
    proc = subprocess.run([sys.executable, "-m", "co_extract", str(bad)], capture_output=True, text=True, env=_env(), cwd=ROOT)
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert schema_errors(out, schema) == []
    assert out["needs_review"] is True and all(out[k]["value"] is None for k in good_keys())
    assert "could not be read" in proc.stderr


def test_misconfigured_llm_exits_3_with_no_json():
    server = FakeOpenAI()
    try:
        server.script = [(401, "Incorrect API key provided")]
        env = _env() | {"LLM_API_KEY": "sk-wrong", "LLM_BASE_URL": server.base_url, "LLM_MODEL": "m"}
        proc = subprocess.run([sys.executable, "-m", "co_extract", str(SAMPLES / "co_002_credit_table.pdf")],
                              capture_output=True, text=True, env=env, cwd=ROOT)
    finally:
        server.close()
    assert proc.returncode == 3
    assert proc.stdout == ""
    assert "LLM_API_KEY" in proc.stderr


def test_cli_reads_pasted_text_from_stdin():
    text = "Change Order No. 5\nProject: Test Tower\nThe Contract Sum will be increased by this Change Order in the amount of $1,200.00\n"
    proc = subprocess.run([sys.executable, "-m", "co_extract", "-"], input=text,
                          capture_output=True, text=True, env=_env(), cwd=ROOT)
    out = json.loads(proc.stdout)
    assert out["amount"]["value"] == 1200.0 and out["change_order_number"]["value"] == "5"


def test_cli_missing_file_exits_2():
    proc = subprocess.run([sys.executable, "-m", "co_extract", "nope.pdf"], capture_output=True, text=True, env=_env(), cwd=ROOT)
    assert proc.returncode == 2 and "file not found" in proc.stderr


@pytest.mark.skipif(shutil.which("make") is None or not (ROOT / ".venv" / ".installed").exists(),
                    reason="needs make and an installed .venv")
def test_make_extract_contract(schema):
    proc = subprocess.run(["make", "extract", f"FILE={SAMPLES / 'co_005_line_items_mismatch.txt'}"],
                          capture_output=True, text=True, env=_env(), cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)   # stdout must be exactly the JSON
    assert schema_errors(out, schema) == []
    assert out["needs_review"] is True   # line items do not add up
