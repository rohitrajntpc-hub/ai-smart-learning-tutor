import httpx
import pytest

from app.core.errors import AppError
from app.services import ai_providers


@pytest.mark.parametrize(("error", "expected_code", "expected_message"), [
    ({"type": "insufficient_quota", "code": "credit_balance_exhausted"}, "provider_quota", "credits are exhausted"),
    ({"code": "api_key_spend_limit_exceeded"}, "provider_quota", "spending limit"),
    ({"type": "insufficient_quota"}, "provider_quota", "quota is exhausted"),
    ({"type": "rate_limit_error", "code": "slow_down"}, "provider_rate_limited", "too many requests"),
    (None, "provider_rate_limited", "too many requests"),
])
def test_provider_429_returns_actionable_error_without_retry(monkeypatch, error, expected_code, expected_message):
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        if error is None:
            return httpx.Response(429, text="Provider proxy rate limited this request")
        return httpx.Response(429, json={"error": error})

    monkeypatch.setattr(ai_providers.httpx, "post", post)
    source = ai_providers.Provider("openai", "fixture", "https://api.openai.com/v1", "fixture")
    with pytest.raises(AppError) as result:
        ai_providers.post_json(source, "/chat/completions", {})

    assert result.value.status == 429
    assert result.value.code == expected_code
    assert expected_message in result.value.message
    assert len(calls) == 1


def test_provider_retries_transient_server_error(monkeypatch):
    responses = iter([httpx.Response(503), httpx.Response(200, json={"ok": True})])
    monkeypatch.setattr(ai_providers.httpx, "post", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(ai_providers, "sleep", lambda _: None)
    source = ai_providers.Provider("openai", "fixture", "https://api.openai.com/v1", "fixture")
    assert ai_providers.post_json(source, "/chat/completions", {}) == {"ok": True}


@pytest.mark.parametrize("primary_status", [200, 401, 429, 503, None])
def test_chat_backup_only_handles_transient_or_quota_errors(monkeypatch, primary_status):
    primary_url = "https://primary.example/v1"
    backup_url = "https://backup.example/v1"
    settings = ai_providers.settings
    for name, value in {
        "llm_provider": "openai-compatible",
        "llm_model": "primary-model",
        "llm_base_url": primary_url,
        "llm_api_key": type(settings.llm_api_key)("primary-key"),
        "llm_backup_provider": "openai-compatible",
        "llm_backup_model": "backup-model",
        "llm_backup_base_url": backup_url,
        "llm_backup_api_key": type(settings.llm_backup_api_key)("backup-key"),
    }.items():
        monkeypatch.setattr(settings, name, value)
    calls = []
    messages = [{"role": "user", "content": "Return a JSON object."}]

    def post(url, *, headers, json, timeout):
        calls.append((url, headers, json))
        if url.startswith(primary_url) and primary_status is None:
            raise httpx.ReadTimeout("fixture timeout")
        if url.startswith(primary_url) and primary_status != 200:
            return httpx.Response(primary_status)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    monkeypatch.setattr(ai_providers.httpx, "post", post)
    source = ai_providers.chat_provider()
    if primary_status == 401:
        with pytest.raises(AppError, match="rejected its credentials"):
            ai_providers.generate(source, messages, 100)
    else:
        answer = ai_providers.generate(source, messages, 100)
        assert answer.content == "{}"
        assert answer.source.model == ("primary-model" if primary_status == 200 else "backup-model")
    assert [call[0] for call in calls] == [
        base + "/chat/completions" for base in ([primary_url] if primary_status in (200, 401) else [primary_url, backup_url])
    ]
    for (_, headers, payload), name in zip(calls, ["primary", "backup"]):
        assert headers == {"Authorization": f"Bearer {name}-key"}
        assert payload["model"] == f"{name}-model"
        assert payload["messages"] == messages


def test_modality_key_reuse_matches_provider_and_api_root(monkeypatch):
    primary = ai_providers.Provider("openai-compatible", "primary", "https://primary.example/v1", "primary-key")
    backup = ai_providers.Provider("openai-compatible", "backup", "https://backup.example/v1", "backup-key")
    monkeypatch.setattr(ai_providers, "chat_provider", lambda: ai_providers.replace(primary, backup=backup))
    assert ai_providers.matching_chat_key("openai-compatible", "https://primary.example/v1/") == "primary-key"
    assert ai_providers.matching_chat_key("openai-compatible", "https://backup.example/v1") == "backup-key"
    assert ai_providers.matching_chat_key("openai-compatible", "https://backup.example/somewhere-else") == ""
    assert ai_providers.matching_chat_key("openai-compatible", "https://backup.example.invalid/v1") == ""
    assert ai_providers.matching_chat_key("disabled", "https://backup.example/v1") == ""
