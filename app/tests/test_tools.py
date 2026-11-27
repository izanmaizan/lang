from app import tools_loop
from app.tests.conftest import FakeResponse, FakeTool, ScriptLLM


def _call(name, args, idx):
    return {"name": name, "args": args, "id": f"c{idx}"}


def test_tools_iteration_cap():
    fake = ScriptLLM(
        script=[FakeResponse("", tool_calls=[_call("echo", {"i": i}, i)]) for i in range(10)]
    )
    run = tools_loop.run_tools(fake, [FakeTool()], "sistem", "tanya", limit=3)
    assert run.rounds == 3
    assert run.stop_reason == "max_iterations"


def test_repeated_tool_stops():
    fake = ScriptLLM(
        script=[
            FakeResponse("", tool_calls=[_call("echo", {"i": 1}, 1)]),
            FakeResponse("", tool_calls=[_call("echo", {"i": 1}, 2)]),
        ]
    )
    run = tools_loop.run_tools(fake, [FakeTool()], "sistem", "tanya", limit=5)
    assert run.stop_reason == "repeated_tool"
    assert run.rounds == 2


def test_tool_error_stops_after_retry():
    fake = ScriptLLM(
        script=[
            FakeResponse("", tool_calls=[_call("rusak", {"i": 1}, 1)]),
            FakeResponse("", tool_calls=[_call("rusak", {"i": 1}, 2)]),
        ]
    )
    run = tools_loop.run_tools(fake, [FakeTool(name="rusak", error="meledak")], "sistem", "tanya", limit=5)
    assert run.stop_reason == "tool_error"
    assert run.rounds == 2


def test_tools_endpoint_reports_stop_reason(client, monkeypatch):
    from app import main

    fake = ScriptLLM(script=[FakeResponse("jawaban tools")])
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: fake)
    monkeypatch.setattr(main, "tool_set", lambda: [FakeTool()])
    res = client.post("/tools", json={"message": "halo"})
    assert res.status_code == 200
    body = res.json()
    assert body["reply"] == "jawaban tools"
    assert body["meta"]["stop_reason"] == "completed"
    assert body["meta"]["rounds"] == 1
    assert body["meta"]["prompt_version"] == "tools.system:v1"


def test_tools_endpoint_empty_reply_is_error(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "make_llm", lambda *a, **k: ScriptLLM(script=[FakeResponse("")]))
    monkeypatch.setattr(main, "tool_set", lambda: [FakeTool()])
    res = client.post("/tools", json={"message": "halo"})
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "llm_error"
