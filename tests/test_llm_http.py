"""The LLM client against a local fake OpenAI-compatible server.

Exercises the real HTTP path (openai SDK, base URL, auth header, JSON mode
fallback, repair, caching) without a real API key.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from co_extract.llm import LLMConfig, LLMError, LLMExtractor

from conftest import CO_002_FIELDS, llm_reply


class FakeOpenAI:
    def __init__(self):
        self.requests: list[dict] = []
        self.script: list[tuple[int, str]] = []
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


@pytest.fixture
def server():
    s = FakeOpenAI()
    yield s
    s.close()


def make(server, **kw) -> LLMExtractor:
    return LLMExtractor(LLMConfig(api_key="sk-test-123", base_url=server.base_url, model="any-model", timeout=5, **kw))


def test_request_shape_auth_and_parsing(server):
    server.script = [(200, llm_reply(CO_002_FIELDS))]
    result = make(server).extract("Change Order 11 ...")
    req = server.requests[0]
    assert req["path"] == "/v1/chat/completions"
    assert req["auth"] == "Bearer sk-test-123"
    assert req["body"]["model"] == "any-model"
    assert req["body"]["response_format"] == {"type": "json_object"}
    assert req["body"]["temperature"] == 0
    assert "<document>" in req["body"]["messages"][1]["content"]
    assert result["fields"]["amount"]["value"] == -12480.0


def test_json_mode_rejected_retries_without_it(server):
    server.script = [(400, "response_format is not supported by this model"), (200, llm_reply(CO_002_FIELDS))]
    result = make(server).extract("doc")
    assert "response_format" not in server.requests[1]["body"]
    assert result["fields"]["change_order_number"]["value"] == "11"


def test_reply_in_code_fence_is_accepted(server):
    server.script = [(200, "```json\n" + llm_reply(CO_002_FIELDS) + "\n```")]
    assert make(server).extract("doc")["fields"]["date"]["value"] == "2025-02-06"


def test_two_bad_replies_raise(server):
    server.script = [(200, "no json here"), (200, "still none")]
    with pytest.raises(LLMError):
        make(server).extract("doc")


def test_auth_error_raises_llm_error(server):
    server.script = [(401, "invalid api key")]
    with pytest.raises(LLMError, match="401"):
        make(server).extract("doc")


def test_cache_avoids_second_call(server, tmp_path):
    server.script = [(200, llm_reply(CO_002_FIELDS))]
    ex = make(server, cache_dir=str(tmp_path))
    first = ex.extract("same document")
    second = ex.extract("same document")
    assert len(server.requests) == 1
    assert first["fields"] == second["fields"]


def test_config_from_env(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert LLMConfig.from_env() is None
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "m")
    cfg = LLMConfig.from_env()
    assert (cfg.api_key, cfg.base_url, cfg.model) == ("k", "https://example.invalid/v1", "m")
