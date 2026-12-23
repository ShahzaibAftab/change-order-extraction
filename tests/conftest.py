from __future__ import annotations

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from co_extract.confidence import Calibrator
from co_extract.fields import FIELDS
from co_extract.ingest import load
from co_extract.llm import LLMConfig, LLMExtractor
from co_extract.pipeline import run

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "docs"
TODAY = date(2026, 12, 23)


class FakeCompletions:
    """Stands in for ``client.chat.completions``; replays scripted replies."""

    def __init__(self, replies: list[Any]):
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply), finish_reason="stop")])


class FakeOpenAI:
    def __init__(self):
        self.requests: list[dict] = []
        self.script: list[tuple[int, str]] = []
        self.models: list[str] | None = None  # GET /models; None -> 404 (endpoint can't list)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
                status, content = outer.script.pop(0) if outer.script else (500, "script exhausted")
                if status == 200:
                    payload = {"id": "chatcmpl-test", "object": "chat.completion", "created": 0, "model": body["model"],
                               "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
                else:
                    payload = {"error": {"message": content, "type": "invalid_request_error"}}
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # noqa: N802
                if self.path.endswith("/models") and outer.models is not None:
                    status = 200
                    payload = {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "x"}
                                                          for m in outer.models]}
                else:
                    status, payload = 404, {"error": {"message": "not found", "type": "invalid_request_error"}}
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self):
        self.server.shutdown()


def fake_llm(*replies: Any) -> LLMExtractor:
    client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(list(replies))))
    return LLMExtractor(LLMConfig(api_key="test", model="fake"), client=client)


def llm_reply(fields: dict[str, tuple[Any, str | None, str]], *, context: dict | None = None,
              is_change_order: bool = True, multiple: bool = False, omit: tuple[str, ...] = ()) -> str:
    """Build a model reply. ``fields`` maps name -> (value, evidence, certainty); unspecified fields are null."""
    out = {}
    for name in FIELDS:
        if name in omit:
            continue
        value, evidence, certainty = fields.get(name, (None, None, "high"))
        out[name] = {"value": value, "evidence": evidence, "certainty": certainty}
    return json.dumps({"is_change_order": is_change_order, "multiple_change_orders": multiple,
                       "fields": out, "context": context or {}})


# A faithful reply for samples/docs/co_002_credit_table.pdf
CO_002_FIELDS = {
    "project_name": ("Eastside Bus Maintenance Facility", "Project: Eastside Bus Maintenance Facility", "high"),
    "contract_number": ("LRTA-C-22-0391", "Contract #: LRTA-C-22-0391", "high"),
    "change_order_number": ("11", "C.O. No.: 11", "high"),
    "date": ("2025-02-06", "Date Issued: February 6, 2025", "high"),
    "requested_by": ("Lakeshore Regional Transit Authority (Owner)", "Initiated By: Lakeshore Regional Transit Authority (Owner)", "high"),
    "description": ("Delete the automatic irrigation system and controller at the north landscape buffer; restore planting beds.",
                    "Delete the automatic irrigation system and associated controller at the north landscape buffer", "high"),
    "amount": (-12480.0, "Net Change Order Amount: ($12,480.00) CREDIT", "high"),
    "schedule_impact_days": (0, "No change in Contract Time.", "high"),
    "approval_status": ("approved", "Status: APPROVED", "high"),
}
CO_002_CONTEXT = {"line_item_amounts": [-9860.0, -3120.0, 500.0]}


def extract(path: Path | str, llm: LLMExtractor | None = None, calibrator: Calibrator | None = None):
    return run(load(str(path)), llm=llm, calibrator=calibrator or Calibrator(), today=TODAY)


@pytest.fixture
def schema() -> dict:
    return json.loads((ROOT / "schema" / "change_order.schema.json").read_text())
