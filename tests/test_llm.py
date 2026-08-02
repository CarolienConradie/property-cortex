"""Tests for the free, local RAG LLM layer and its graceful fallback.

None of these tests touch the network: the Ollama HTTP call is always mocked,
so CI stays green whether or not a local model is installed.
"""

import httpx
import pytest
from app.infrastructure.rag import assistant, llm


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_generate_disabled_when_provider_is_template(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "template")
    assert llm.generate("anything", "some context") is None


def test_generate_returns_none_when_ollama_unreachable(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "auto")

    def _boom(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(llm.httpx, "post", _boom)
    assert llm.generate("q", "ctx") is None


def test_generate_returns_answer_when_ollama_responds(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "ollama")
    captured = {}

    def _post(url, json, timeout):
        captured["url"] = url
        captured["prompt"] = json["prompt"]
        return _FakeResponse({"response": "  Claremont looks like a solid buy.  "})

    monkeypatch.setattr(llm.httpx, "post", _post)

    answer = llm.generate("Is Claremont a good buy?", "[suburb] Claremont data")
    assert answer == "Claremont looks like a solid buy."
    assert captured["url"].endswith("/api/generate")
    # The retrieved context must be grounded into the prompt.
    assert "Claremont data" in captured["prompt"]


def test_generate_treats_empty_response_as_unavailable(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "auto")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _FakeResponse({"response": "   "}))
    assert llm.generate("q", "ctx") is None


def test_unknown_provider_falls_back(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "gpt-9000")
    assert llm.generate("q", "ctx") is None


@pytest.fixture
def _one_result(monkeypatch):
    result = [
        {
            "source_type": "suburb",
            "content": "Suburb: Claremont. Population: 25000",
            "metadata": {"name": "Claremont", "population": 25000},
        }
    ]
    monkeypatch.setattr(assistant.vector_store, "search_similar", lambda *a, **k: result)
    return result


def test_assistant_uses_llm_answer_when_available(_one_result, monkeypatch):
    monkeypatch.setattr(assistant.llm, "generate", lambda query, context: "Grounded LLM answer.")
    monkeypatch.setattr(assistant.llm, "provider_label", lambda: "ollama:llama3.2")

    out = assistant.query_assistant(db=None, query="tell me about Claremont")
    assert out["summary"] == "Grounded LLM answer."
    assert out["generated_by"] == "ollama:llama3.2"


def test_assistant_falls_back_to_template_when_no_llm(_one_result, monkeypatch):
    monkeypatch.setattr(assistant.llm, "generate", lambda query, context: None)

    out = assistant.query_assistant(db=None, query="tell me about Claremont suburb")
    assert out["generated_by"] == "template"
    assert "Claremont" in out["summary"]
