import json

import pytest

from src.llm.deepseek_client import DeepSeekConfig, call_deepseek_chat, has_deepseek_configured
from src.llm.client import configured_llm_provider, generate_response


class FakeDeepSeekResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(
            {"choices": [{"message": {"content": "这是基于公开信息的安全回答。"}}]},
            ensure_ascii=False,
        ).encode("utf-8")


def test_has_deepseek_configured_reads_env(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert not has_deepseek_configured()

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    assert has_deepseek_configured()
    assert configured_llm_provider() == "DeepSeek"


def test_call_deepseek_chat_uses_openai_compatible_endpoint(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["auth"] = request.headers["Authorization"]
        return FakeDeepSeekResponse()

    monkeypatch.setattr("src.llm.deepseek_client.urlopen", fake_urlopen)

    answer = call_deepseek_chat(
        [{"role": "user", "content": "解释最大回撤"}],
        config=DeepSeekConfig(api_key="abc", base_url="https://api.deepseek.com", timeout=7),
    )

    assert answer == "这是基于公开信息的安全回答。"
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["timeout"] == 7
    assert captured["body"]["model"] == "deepseek-chat"
    assert captured["auth"] == "Bearer abc"


def test_generate_response_falls_back_without_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    response = generate_response("什么是最大回撤？", prefer_llm=True)

    assert response.answer
    assert response.intent in {"education_question", "unknown"}
