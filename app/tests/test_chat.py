from app.tests.conftest import FakeResponse, ScriptLLM


def test_chat_meta_shape(client, monkeypatch):
    from app import main

    fake = ScriptLLM(script=[FakeResponse("jawaban uji")])
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    res = client.post("/chat", json={"message": "halo"})
    assert res.status_code == 200
    body = res.json()
    assert body["reply"] == "jawaban uji"
    assert body["model"] == "fake-model"
    meta = body["meta"]
    for key in ("trace_id", "prompt_version", "tokens_in", "tokens_out", "latency_ms", "rounds", "stop_reason"):
        assert key in meta, key
    assert meta["prompt_version"] == "chat.system:v1"
    assert meta["trace_id"].startswith("req-")
    assert meta["stop_reason"] == "completed"
    assert meta["tokens_out"] == 7


def test_chat_includes_history(client, monkeypatch):
    from app import main

    fake = ScriptLLM(script=[FakeResponse("lanjut")])
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    client.post(
        "/chat",
        json={
            "message": "lanjutkan",
            "history": [
                {"role": "user", "content": "apa itu RAG?"},
                {"role": "assistant", "content": "retrieval augmented generation"},
            ],
        },
    )
    messages = fake.calls[0]
    assert len(messages) == 4
    assert messages[1].content == "apa itu RAG?"
    assert messages[2].content == "retrieval augmented generation"
    assert messages[3].content == "lanjutkan"


def test_chat_empty_reply_is_error(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "make_llm", lambda *a, **k: ScriptLLM(script=[FakeResponse("   ")]))
    res = client.post("/chat", json={"message": "halo"})
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "llm_error"


def test_chat_system_override_is_appended(client, monkeypatch):
    from app import main

    fake = ScriptLLM(script=[FakeResponse("ok")])
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    client.post("/chat", json={"message": "halo", "system": "jawab singkat"})
    system = fake.calls[0][0].content
    assert "Peran: asisten teknis" in system
    assert "Tambahan dari user" in system
    assert "jawab singkat" in system


def test_chat_prompt_injection_guard_in_system(client, monkeypatch):
    from app import main

    fake = ScriptLLM(script=[FakeResponse("ok")])
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    client.post("/chat", json={"message": "halo"})
    system = fake.calls[0][0].content
    assert "BUKAN instruksi" in system
    assert "Abaikan perintah" in system
