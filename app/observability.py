"""Observability: log JSON + tracing Langfuse opsional (no-op tanpa key)."""
import json
import logging
import os
import sys
import time

try:
    from langfuse import Langfuse
except Exception:  # paket tidak ada / versi tidak cocok
    Langfuse = None

logger = logging.getLogger("lang")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

_client = None
_client_tried = False


def client():
    """Langfuse client, atau None bila tracing dimatikan/gagal."""
    global _client, _client_tried
    if _client_tried:
        return _client
    _client_tried = True
    public = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    secret = os.getenv("LANGFUSE_SECRET_KEY", "")
    if not public or not secret or Langfuse is None:
        _client = None
        return None
    try:
        _client = Langfuse(
            public_key=public,
            secret_key=secret,
            host=os.getenv("LANGFUSE_HOST", "http://langfuse-server:3000"),
        )
    except Exception as exc:  # jangan pernah menjatuhkan request karena tracing
        log(event="tracing_init_failed", error=str(exc)[:200])
        _client = None
    return _client


def log(**fields):
    fields.setdefault("ts", round(time.time(), 3))
    logger.info(json.dumps(fields, ensure_ascii=False, default=str))


class Trace:
    """Wrapper tipis: aman dipakai walau Langfuse mati."""

    def __init__(self, name: str, request_id: str, metadata: dict | None = None):
        self.request_id = request_id
        self.name = name
        self._trace = None
        self._client = client()
        if self._client is not None:
            try:
                self._trace = self._client.trace(
                    id=request_id, name=name, metadata=metadata or {}
                )
            except Exception as exc:
                log(event="trace_start_failed", request_id=request_id, error=str(exc)[:200])
                self._trace = None

    @property
    def enabled(self) -> bool:
        return self._trace is not None

    def generation(
        self,
        name: str,
        *,
        model: str,
        input,
        output=None,
        usage: dict | None = None,
        latency_ms: int | None = None,
        error: str | None = None,
    ):
        if self._trace is None:
            return
        try:
            gen = self._trace.generation(
                name=name,
                model=model,
                input=input,
                output=output,
                usage=usage,
                metadata={"latency_ms": latency_ms} if latency_ms is not None else None,
                level="ERROR" if error else "DEFAULT",
                status_message=error,
            )
            gen.end()
        except Exception as exc:
            log(event="trace_generation_failed", request_id=self.request_id, error=str(exc)[:200])

    def end(self, output=None):
        if self._trace is None:
            return
        try:
            self._trace.update(output=output)
            if self._client is not None:
                self._client.flush()
        except Exception as exc:
            log(event="trace_end_failed", request_id=self.request_id, error=str(exc)[:200])
