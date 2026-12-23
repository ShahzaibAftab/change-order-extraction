"""The LLM client against a local fake OpenAI-compatible server.

Exercises the real HTTP path (openai SDK, base URL, auth header, JSON mode
fallback, repair, caching) without a real API key.
"""

from __future__ import annotations

import pytest

from co_extract.cli import calibration_note
from co_extract.confidence import Calibrator
from co_extract.llm import (DEFAULT_MODEL, PROMPT_VERSION, LLMConfig, LLMConfigError, LLMError,
                            LLMExtractor, choose_model)

from conftest import CO_002_FIELDS, FakeOpenAI, llm_reply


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


def test_auth_error_is_a_config_error(server):
    server.script = [(401, "invalid api key")]
    with pytest.raises(LLMConfigError, match="LLM_API_KEY"):
        make(server).extract("doc")


def test_unknown_model_is_a_config_error(server):
    server.script = [(404, "The model `nope` does not exist")]
    with pytest.raises(LLMConfigError, match="LLM_MODEL"):
        make(server).extract("doc")


def test_server_error_is_transient_not_config(server):
    server.script = [(500, "boom")] * 3  # the SDK retries 5xx twice
    with pytest.raises(LLMError) as info:
        make(server).extract("doc")
    assert not isinstance(info.value, LLMConfigError)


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


GROQ_LIKE = ["allam-2-7b", "whisper-large-v3", "meta-llama/llama-prompt-guard-2-86m",
             "openai/gpt-oss-20b", "openai/gpt-oss-120b", "canopylabs/orpheus-v1-english"]
OPENAI_LIKE = ["gpt-4o-mini-transcribe", "gpt-4o-mini-tts", "gpt-4o-mini", "gpt-4.1", "text-embedding-3-small"]


def test_choose_model_prefers_the_calibrated_model_then_the_default():
    assert choose_model(GROQ_LIKE) == "openai/gpt-oss-120b"          # provider prefix ignored
    assert choose_model(OPENAI_LIKE) == "gpt-4o-mini"                # not the -tts / -transcribe variants
    assert choose_model(["gpt-4.1-mini", "gpt-5-mini", "gpt-5"]) == "gpt-5-mini"
    assert choose_model(["whisper-large-v3", "llama-3.3-70b-versatile"]) == "llama-3.3-70b-versatile"
    assert choose_model(["whisper-large-v3", "text-embedding-3-small"]) is None
    assert choose_model([]) is None


def test_unset_model_is_chosen_from_the_endpoint(server):
    # Reviewers may set only LLM_API_KEY and LLM_BASE_URL: ask the endpoint instead of assuming gpt-4o-mini.
    server.models = GROQ_LIKE
    ext = LLMExtractor(LLMConfig(api_key="sk-test-123", base_url=server.base_url, timeout=5))
    assert ext.config.model == "openai/gpt-oss-120b"
    server.script = [(200, llm_reply(CO_002_FIELDS))]
    ext.extract("Change Order 11 ...")
    assert server.requests[0]["body"]["model"] == "openai/gpt-oss-120b"


def test_unset_model_falls_back_when_the_endpoint_cannot_list(server):
    ext = LLMExtractor(LLMConfig(api_key="sk-test-123", base_url=server.base_url, timeout=5))
    assert ext.config.model == DEFAULT_MODEL


def test_calibration_note_when_model_or_prompt_differs():
    def ext(model):
        return LLMExtractor(LLMConfig(api_key="k", model=model), client=object())

    fitted = Calibrator({"meta": {"llm": {"model": "openai/gpt-oss-120b", "prompt_version": PROMPT_VERSION}}})
    assert calibration_note(None, fitted) is None                    # rules-only: nothing to say
    assert calibration_note(ext("gpt-oss-120b"), fitted) is None     # same model on another host
    assert "approximate" in calibration_note(ext("gpt-4o-mini"), fitted)
    stale = Calibrator({"meta": {"llm": {"model": "openai/gpt-oss-120b", "prompt_version": "old"}}})
    assert "approximate" in calibration_note(ext("openai/gpt-oss-120b"), stale)
    assert "priors" in calibration_note(ext("gpt-4o-mini"), Calibrator())
