import pytest

from app import errors, observability, ratelimit
from app.llm import make_llm


def test_llm_retry_and_timeout(monkeypatch):
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("LLM_TIMEOUT_S", "42")
    llm = make_llm()
    assert llm.max_retries == 3
    assert llm.request_timeout == 42
    assert llm.model_name == "smart"


def test_llm_model_override(monkeypatch):
    monkeypatch.setenv("ROUTER_MODEL", "claude-pro")
    assert make_llm().model_name == "claude-pro"
    assert make_llm("gpt-x").model_name == "gpt-x"


def test_validation_error_shape(client):
    res = client.post("/chat", json={})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"


def test_unknown_error_shape(client, monkeypatch):
    from app import main

    def boom(*args, **kwargs):
        raise errors.ToolError("tool rusak")

    monkeypatch.setattr(main, "make_llm", lambda *a, **k: boom())
    res = client.post("/chat", json={"message": "halo"})
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "tool_error"


def test_timeout_returns_504(client, monkeypatch):
    from app import main
    from app.tests.conftest import ScriptLLM

    monkeypatch.setenv("TIMEOUT_CHAT_S", "0.01")
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: ScriptLLM(delay=0.2))
    res = client.post("/chat", json={"message": "lambat"})
    assert res.status_code == 504
    assert res.json()["error"]["code"] == "timeout"


def test_tracing_noop_without_keys(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    observability._client = None
    observability._client_tried = False
    assert observability.client() is None
    trace = observability.Trace("uji", "req-1")
    assert trace.enabled is False
    trace.generation("x", model="m", input="i", output="o")
    trace.end(output="o")


def test_rate_limit_returns_429(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "2")
    ratelimit.reset()
    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    res = client.get("/health")
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "rate_limited"


def test_startup_requires_key(monkeypatch):
    from app import main

    monkeypatch.delenv("ROUTER_API_KEY", raising=False)
    with pytest.raises(errors.ConfigError):
        main.require_key()


def test_health_reports_checks(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["checks"]["router_key"] is True
    assert body["checks"]["tracing"] is False
