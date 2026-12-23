import json
import os
import shutil
import subprocess
import sys

import pytest
from jsonschema import Draft202012Validator

from co_extract.validate import schema_errors

from conftest import ROOT, SAMPLES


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
    good.update(needs_review=True, review_reasons=["x"])
    assert schema_errors(good, schema) == []
    for patch in (
        {"amount": {"value": "12,480", "confidence": 0.9}},           # string amount
        {"date": {"value": "03/14/2025", "confidence": 0.9}},         # not ISO
        {"schedule_impact_days": {"value": 2.5, "confidence": 0.9}},  # not an integer
        {"approval_status": {"value": "maybe", "confidence": 0.9}},
        {"project_name": {"value": "X", "confidence": 1.2}},
        {"project_name": {"value": "X"}},                             # confidence missing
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
    assert "LLM_API_KEY is not set" in proc.stderr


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
