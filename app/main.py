"""
Lang — FastAPI service untuk LangChain + LangGraph agents
Akses: http://localhost:8765

Router tipis: validasi -> context -> llm -> respons + meta.
Prompt ada di app/prompts.py, budget konteks di app/context.py.
"""
import asyncio
import operator
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, List, TypedDict

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from langchain_community.tools import DuckDuckGoSearchRun, WikipediaQueryRun
from langchain_community.utilities import WikipediaAPIWrapper
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_experimental.tools import PythonREPLTool
from langgraph.graph import END, StateGraph

from . import context, errors, observability, prompts, ratelimit, tools_loop
from .llm import make_llm

# ─── Konfigurasi ─────────────────────────────────────────────────────────

def require_key() -> None:
    if not os.getenv("ROUTER_API_KEY"):
        raise errors.ConfigError("ROUTER_API_KEY kosong. Isi .env sebelum menjalankan service.")


def timeout_s(mode: str) -> float:
    return float(os.getenv(f"TIMEOUT_{mode.upper()}_S", {"chat": "90", "tools": "240", "research": "600"}[mode]))


@asynccontextmanager
async def lifespan(_: FastAPI):
    require_key()
    observability.log(event="startup", model=os.getenv("ROUTER_MODEL", "smart"))
    yield


app = FastAPI(
    title="Lang",
    description="LangChain + LangGraph agents via 9router Agent Smart",
    version="1.1.0",
    lifespan=lifespan,
)
errors.install(app)


# ─── Skema ───────────────────────────────────────────────────────────────

class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    # Kosong = pakai ROUTER_MODEL dari .env (default "smart").
    model: str = ""
    # Kosong = pakai prompt registry. Diisi = override, dipotong 500 karakter.
    system: str = ""
    history: list[HistoryMessage] = []


class ToolsRequest(BaseModel):
    message: str
    model: str = ""
    history: list[HistoryMessage] = []


class ResearchRequest(BaseModel):
    topic: str
    model: str = ""


# ─── Helper ──────────────────────────────────────────────────────────────

async def run_blocking(fn, mode: str):
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn), timeout=timeout_s(mode))
    except asyncio.TimeoutError:
        raise errors.UpstreamTimeout(f"Melewati batas {timeout_s(mode):.0f} detik untuk mode {mode}") from None


def usage_of(response) -> dict | None:
    u = getattr(response, "usage_metadata", None) or {}
    if not u:
        return None
    return {
        "input": u.get("input_tokens", 0),
        "output": u.get("output_tokens", 0),
        "total": u.get("total_tokens", 0),
        "unit": "TOKENS",
    }


def call_llm(llm, trace, name: str, system: str, human: str, history=()):
    """Satu panggilan LLM dengan trace, usage, dan error taxonomy."""
    started = time.time()
    messages = [SystemMessage(content=system)]
    messages += [
        AIMessage(content=c) if role == "assistant" else HumanMessage(content=c) for role, c in history
    ]
    messages.append(HumanMessage(content=human))
    try:
        response = llm.invoke(messages)
    except Exception as exc:
        trace.generation(
            name,
            model=llm.model_name,
            input=human,
            error=str(exc)[:300],
            latency_ms=int((time.time() - started) * 1000),
        )
        raise errors.LLMError(f"Model gagal menjawab: {str(exc)[:200]}") from exc
    latency = int((time.time() - started) * 1000)
    trace.generation(
        name,
        model=llm.model_name,
        input=human,
        output=str(response.content)[:2000],
        usage=usage_of(response),
        latency_ms=latency,
    )
    return response


def history_pairs(history) -> list[tuple[str, str]]:
    return [(m.role, m.content) for m in history]


def make_meta(rid: str, prompt_ref: str, built_meta: dict, started: float, **extra) -> dict:
    meta = {
        "trace_id": rid,
        "prompt_version": prompt_ref,
        "latency_ms": int((time.time() - started) * 1000),
        **built_meta,
        **extra,
    }
    return meta


def new_request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None) or f"req-{uuid.uuid4().hex[:8]}"
    request.state.request_id = rid
    return rid


@app.middleware("http")
async def access_log(request: Request, call_next):
    request.state.request_id = f"req-{uuid.uuid4().hex[:8]}"
    started = time.time()
    try:
        ratelimit.check(f"{request.client.host if request.client else 'local'}:{request.url.path}")
        response = await call_next(request)
    except errors.AppError as exc:
        observability.log(
            event="request",
            request_id=request.state.request_id,
            path=request.url.path,
            status=exc.status,
            error=exc.code,
            latency_ms=int((time.time() - started) * 1000),
        )
        return JSONResponse(status_code=exc.status, content=errors.body(exc.code, exc.message))
    observability.log(
        event="request",
        request_id=request.state.request_id,
        path=request.url.path,
        status=response.status_code,
        latency_ms=int((time.time() - started) * 1000),
    )
    return response


# ─── Endpoint: Chat biasa ────────────────────────────────────────────────

@app.post("/chat")
async def chat(req: ChatRequest, request: Request):
    rid = new_request_id(request)
    started = time.time()
    system = prompts.with_override("chat.system", req.system)
    built = context.build(system, req.message, history=history_pairs(req.history))
    trace = observability.Trace("chat", rid, {"endpoint": "/chat"})
    llm = make_llm(req.model or None)

    response = await run_blocking(
        lambda: call_llm(
            llm, trace, "chat.answer", built.system, built.question, history=built.history
        ),
        "chat",
    )
    reply = str(response.content or "")
    usage = usage_of(response) or {}
    trace.end(output=reply[:2000])

    if not reply.strip():
        raise errors.LLMError("Model mengembalikan jawaban kosong")

    return {
        "reply": reply,
        "model": llm.model_name,
        "meta": make_meta(
            rid,
            prompts.ref("chat.system"),
            built.meta,
            started,
            tokens_out=usage.get("output", 0),
            rounds=1,
            stop_reason="completed",
        ),
    }


# ─── Endpoint: Agent dengan Tools ────────────────────────────────────────

@tool
def baca_file(path: str) -> str:
    """Baca isi file dari path yang diberikan."""
    try:
        with open(os.path.expanduser(path), "r") as f:
            return context.truncate(f.read(), 800)
    except Exception as exc:
        return f"Error: {exc}"


def tool_set() -> list:
    return [
        DuckDuckGoSearchRun(name="search_internet"),
        WikipediaQueryRun(api_wrapper=WikipediaAPIWrapper(top_k_results=1)),
        PythonREPLTool(),
        baca_file,
    ]


@app.post("/tools")
async def tools_agent(req: ToolsRequest, request: Request):
    rid = new_request_id(request)
    started = time.time()
    system = prompts.get("tools.system")
    built = context.build(system, req.message, history=history_pairs(req.history))
    trace = observability.Trace("tools", rid, {"endpoint": "/tools"})
    llm = make_llm(req.model or None, temperature=0)

    def work():
        result = tools_loop.run_tools(
            llm, tool_set(), built.system, built.question, history=built.history
        )
        trace.generation(
            "tools.answer",
            model=llm.model_name,
            input=built.question,
            output=result.content[:2000],
            latency_ms=0,
        )
        return result

    result = await run_blocking(work, "tools")
    trace.end(output=result.content[:2000])
    if not result.content.strip():
        raise errors.LLMError("Model mengembalikan jawaban kosong")

    return {
        "reply": result.content,
        "model": llm.model_name,
        "meta": make_meta(
            rid,
            prompts.ref("tools.system"),
            built.meta,
            started,
            rounds=result.rounds,
            stop_reason=result.stop_reason,
        ),
    }


# ─── Endpoint: Multi-Agent Research ──────────────────────────────────────

class ResearchState(TypedDict):
    topic: str
    plan: str
    search_results: str
    draft: str
    review: str
    final: str
    rounds: int
    stop_reason: str
    messages: Annotated[List, operator.add]


def review_max_rounds() -> int:
    return int(os.getenv("REVIEW_MAX_ROUNDS", "2"))


def route_after_review(state: ResearchState) -> str:
    review = (state.get("review") or "").upper()
    if "PERLU_REVISI" in review and state.get("rounds", 0) < review_max_rounds():
        return "revisi"
    return "selesai"


def build_research_graph(llm, trace):
    search = DuckDuckGoSearchRun()

    def planner(s: ResearchState):
        r = call_llm(llm, trace, "research.planner", prompts.get("research.planner"), s["topic"])
        return {"plan": r.content, "messages": [r]}

    def researcher(s: ResearchState):
        try:
            raw = search.run(s["topic"])
        except Exception as exc:
            # Error pencarian jangan jadi "data": cukup tandai kosong, log penyebabnya.
            observability.log(event="search_failed", error=str(exc)[:200])
            raw = ""
        human = prompts.wrap_context(
            f"Rencana:\n{s['plan']}\n\nHasil pencarian:\n"
            f"{context.truncate(raw, 800) or 'data tidak tersedia'}"
        )
        r = call_llm(llm, trace, "research.researcher", prompts.get("research.researcher"), human)
        return {"search_results": r.content, "messages": [r]}

    def writer(s: ResearchState):
        human = prompts.wrap_context(f"Topik: {s['topic']}\nData riset:\n{s['search_results']}")
        r = call_llm(llm, trace, "research.writer", prompts.get("research.writer"), human)
        return {"draft": r.content, "messages": [r]}

    def reviewer(s: ResearchState):
        human = prompts.wrap_context(s["draft"])
        r = call_llm(llm, trace, "research.reviewer", prompts.get("research.reviewer"), human)
        return {"review": r.content, "messages": [r]}

    def reviser(s: ResearchState):
        human = prompts.wrap_context(f"Draft:\n{s['draft']}\n\nSaran reviewer:\n{s['review']}")
        r = call_llm(llm, trace, "research.reviser", prompts.get("research.reviser"), human)
        return {
            "draft": r.content,
            "rounds": s.get("rounds", 0) + 1,
            "messages": [r],
        }

    def finalizer(s: ResearchState):
        human = prompts.wrap_context(f"Draft:\n{s['draft']}\n\nSaran reviewer:\n{s['review']}")
        r = call_llm(llm, trace, "research.finalizer", prompts.get("research.finalizer"), human)
        revisi = "PERLU_REVISI" in (s.get("review") or "").upper()
        return {
            "final": r.content,
            "stop_reason": "max_rounds" if revisi and s.get("rounds", 0) >= review_max_rounds() else "completed",
            "messages": [r],
        }

    g = StateGraph(ResearchState)
    for name, fn in [
        ("planner", planner),
        ("researcher", researcher),
        ("writer", writer),
        ("reviewer", reviewer),
        ("reviser", reviser),
        ("finalizer", finalizer),
    ]:
        g.add_node(name, fn)
    g.set_entry_point("planner")
    g.add_edge("planner", "researcher")
    g.add_edge("researcher", "writer")
    g.add_edge("writer", "reviewer")
    g.add_conditional_edges("reviewer", route_after_review, {"revisi": "reviser", "selesai": "finalizer"})
    g.add_edge("reviser", "reviewer")
    g.add_edge("finalizer", END)
    return g.compile()


@app.post("/research")
async def research(req: ResearchRequest, request: Request):
    rid = new_request_id(request)
    started = time.time()
    trace = observability.Trace("research", rid, {"endpoint": "/research"})
    llm = make_llm(req.model or None)
    graph = build_research_graph(llm, trace)

    result = await run_blocking(
        lambda: graph.invoke(
            {
                "topic": req.topic,
                "plan": "",
                "search_results": "",
                "draft": "",
                "review": "",
                "final": "",
                "rounds": 0,
                "stop_reason": "completed",
                "messages": [],
            }
        ),
        "research",
    )
    trace.end(output=str(result.get("final", ""))[:2000])
    if not str(result.get("final", "")).strip():
        raise errors.LLMError("Model mengembalikan artikel kosong")

    tokens_out = sum(
        (getattr(m, "usage_metadata", None) or {}).get("output_tokens", 0)
        for m in result.get("messages", [])
    )

    return {
        "topic": req.topic,
        "plan": result["plan"],
        "research": result["search_results"],
        "article": result["final"],
        "model": llm.model_name,
        "meta": make_meta(
            rid,
            prompts.ref("research.planner"),
            {"tokens_in": 0, "budget": 0},
            started,
            tokens_out=tokens_out,
            rounds=result.get("rounds", 0),
            stop_reason=result.get("stop_reason", "completed"),
        ),
    }


# ─── Health check ────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "service": "Lang",
        "version": "1.1.0",
        "endpoints": ["/chat", "/tools", "/research", "/docs"],
        "model": os.getenv("ROUTER_MODEL", "smart"),
        "router": os.getenv("ROUTER_BASE_URL", "http://host.docker.internal:20130/v1"),
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "checks": {
            "router_key": bool(os.getenv("ROUTER_API_KEY")),
            "tracing": observability.client() is not None,
        },
    }
