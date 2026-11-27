"""Factory LLM: retry, timeout, model dari env, plus trace opsional."""
import os

from langchain_openai import ChatOpenAI


def make_llm(model: str | None = None, temperature: float = 0.7) -> ChatOpenAI:
    return ChatOpenAI(
        model=model or os.getenv("ROUTER_MODEL", "smart"),
        openai_api_key=os.getenv("ROUTER_API_KEY"),
        openai_api_base=os.getenv("ROUTER_BASE_URL", "http://host.docker.internal:20130/v1"),
        temperature=temperature,
        max_retries=int(os.getenv("LLM_MAX_RETRIES", "2")),
        timeout=float(os.getenv("LLM_TIMEOUT_S", "60")),
    )
