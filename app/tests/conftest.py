import os
import time

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ROUTER_API_KEY", "test-key")
os.environ.setdefault("ROUTER_MODEL", "smart")

from app import ratelimit  # noqa: E402
from app.main import app  # noqa: E402


def _role(messages) -> str:
    """Baris pertama system prompt memuat label peran; dipakai untuk mencocokkan."""
    if not messages:
        return ""
    return str(messages[0].content).split("\n", 1)[0]


class FakeResponse:
    def __init__(self, content="jawaban", tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []
        self.usage_metadata = {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18}


class ScriptLLM:
    """LLM palsu: antrean respons, atau jawaban berdasarkan kata kunci di system prompt."""

    model_name = "fake-model"

    def __init__(self, script=None, delay=0.0, by_keyword=None):
        self.script = list(script or [])
        self.delay = delay
        self.by_keyword = by_keyword or {}
        self.calls = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.calls.append(messages)
        if self.delay:
            time.sleep(self.delay)
        if self.script:
            return self.script.pop(0)
        role = _role(messages)
        for key, content in self.by_keyword.items():
            if key in role:
                return FakeResponse(content)
        return FakeResponse("ok")

    def count(self, keyword):
        return sum(1 for m in self.calls if keyword in _role(m))


class FakeTool:
    def __init__(self, name="echo", result="out", error=None):
        self.name = name
        self.result = result
        self.error = error

    def invoke(self, args):
        if self.error:
            raise RuntimeError(self.error)
        return self.result


class FakeSearch:
    def run(self, query):
        return "hasil pencarian palsu"


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    ratelimit.reset()
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setenv("ROUTER_API_KEY", "test-key")
    yield
    ratelimit.reset()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
