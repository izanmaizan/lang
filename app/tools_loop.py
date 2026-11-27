"""Loop tools agent dengan batas iterasi, deteksi tool berulang, dan stop reason eksplisit."""
import json
import os
from dataclasses import dataclass

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage


@dataclass
class ToolRun:
    content: str
    rounds: int
    stop_reason: str


def max_iterations() -> int:
    return int(os.getenv("MAX_TOOL_ITERATIONS", "6"))


def _call_key(name: str, args: dict) -> tuple[str, str]:
    return name, json.dumps(args, sort_keys=True, default=str)


def _last_ai_text(messages) -> str:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content:
            return str(msg.content)
    return ""


def run_tools(llm, tools, system: str, question: str, history=(), limit: int | None = None) -> ToolRun:
    """Jalankan loop tool-calling. Setiap loop punya counter dan alasan berhenti."""
    limit = limit or max_iterations()
    by_name = {t.name: t for t in tools}
    messages = [SystemMessage(content=system)]
    messages += [
        AIMessage(content=c) if role == "assistant" else HumanMessage(content=c) for role, c in history
    ]
    messages.append(HumanMessage(content=question))

    bound = llm.bind_tools(tools)
    seen: set[tuple[str, str]] = set()
    failed: set[tuple[str, str]] = set()

    for round_no in range(1, limit + 1):
        ai = bound.invoke(messages)
        messages.append(ai)
        calls = getattr(ai, "tool_calls", None) or []
        if not calls:
            return ToolRun(str(ai.content or ""), round_no, "completed")

        for call in calls:
            name = call.get("name", "")
            args = call.get("args", {}) or {}
            key = _call_key(name, args)
            if key in failed:
                return ToolRun(f"Tool '{name}' gagal dua kali.", round_no, "tool_error")
            if key in seen:
                return ToolRun(
                    str(ai.content or "") or "Berhenti: tool dipanggil berulang dengan argumen sama.",
                    round_no,
                    "repeated_tool",
                )
            seen.add(key)

            tool = by_name.get(name)
            if tool is None:
                messages.append(ToolMessage(content=f"Error: tool '{name}' tidak ada", tool_call_id=call.get("id", "")))
                continue
            try:
                result = str(tool.invoke(args))
            except Exception as exc:
                failed.add(key)
                messages.append(
                    ToolMessage(content=f"Error: {exc}. Coba sekali lagi dengan argumen berbeda.", tool_call_id=call.get("id", ""))
                )
                continue
            messages.append(ToolMessage(content=result, tool_call_id=call.get("id", "")))

    return ToolRun(_last_ai_text(messages) or "Batas iterasi tercapai.", limit, "max_iterations")
