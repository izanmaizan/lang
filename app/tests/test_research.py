from app.tests.conftest import FakeSearch, ScriptLLM

REVISI = "Saran: perbaiki paragraf 2.\nPERLU_REVISI"
SELESAI = "Draft memadai.\nSELESAI"

# Label peran = baris pertama prompt registry (lihat app/prompts.py).
ROLE = {
    "planner": "Peran: perencana",
    "researcher": "Peran: peneliti",
    "writer": "Peran: penulis artikel",
    "reviewer": "Peran: reviewer",
    "reviser": "Peran: penulis revisi",
    "finalizer": "Peran: editor akhir",
}


def _install(monkeypatch, reviewer_text):
    from app import main

    fake = ScriptLLM(
        by_keyword={
            ROLE["reviewer"]: reviewer_text,
            ROLE["planner"]: "1. rencana a",
            ROLE["researcher"]: "poin riset",
            ROLE["writer"]: "draft awal",
            ROLE["reviser"]: "draft revisi",
            ROLE["finalizer"]: "artikel final",
        }
    )
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    monkeypatch.setattr(main, "DuckDuckGoSearchRun", lambda *a, **k: FakeSearch())
    return fake


def test_research_revision_loop_bounded(client, monkeypatch):
    monkeypatch.setenv("REVIEW_MAX_ROUNDS", "2")
    fake = _install(monkeypatch, REVISI)
    res = client.post("/research", json={"topic": "topik uji"})
    assert res.status_code == 200
    body = res.json()
    assert body["article"] == "artikel final"
    assert body["meta"]["rounds"] == 2
    assert body["meta"]["stop_reason"] == "max_rounds"
    assert fake.count(ROLE["reviewer"]) == 3
    assert fake.count(ROLE["reviser"]) == 2


def test_research_completed_without_revision(client, monkeypatch):
    monkeypatch.setenv("REVIEW_MAX_ROUNDS", "2")
    fake = _install(monkeypatch, SELESAI)
    res = client.post("/research", json={"topic": "topik uji"})
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["rounds"] == 0
    assert body["meta"]["stop_reason"] == "completed"
    assert fake.count(ROLE["reviewer"]) == 1
    assert fake.count(ROLE["reviser"]) == 0


def test_research_meta_shape(client, monkeypatch):
    fake = _install(monkeypatch, SELESAI)
    body = client.post("/research", json={"topic": "x"}).json()
    for key in ("trace_id", "prompt_version", "tokens_out", "latency_ms", "rounds", "stop_reason"):
        assert key in body["meta"], key
    assert body["meta"]["tokens_out"] > 0
    assert fake.calls


class _BrokenSearch:
    def run(self, query):
        raise RuntimeError("sertifikat SSL kedaluwarsa")


def test_search_failure_not_passed_as_data(client, monkeypatch):
    from app import main

    fake = ScriptLLM(by_keyword={ROLE["reviewer"]: SELESAI, ROLE["finalizer"]: "artikel final"})
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    monkeypatch.setattr(main, "DuckDuckGoSearchRun", lambda *a, **k: _BrokenSearch())
    res = client.post("/research", json={"topic": "x"})
    assert res.status_code == 200
    researcher_input = [m[-1].content for m in fake.calls if ROLE["researcher"] in m[0].content][0]
    assert "sertifikat SSL" not in researcher_input
    assert "data tidak tersedia" in researcher_input


def test_research_empty_article_is_error(client, monkeypatch):
    from app import main

    fake = ScriptLLM(by_keyword={ROLE["reviewer"]: SELESAI, ROLE["finalizer"]: "  "})
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    monkeypatch.setattr(main, "DuckDuckGoSearchRun", lambda *a, **k: FakeSearch())
    res = client.post("/research", json={"topic": "x"})
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "llm_error"
