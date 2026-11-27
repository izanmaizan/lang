"""Taxonomy error: satu bentuk JSON untuk semua kegagalan."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    code = "internal_error"
    status = 500

    def __init__(self, message: str, *, code: str | None = None, status: int | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status:
            self.status = status


class LLMError(AppError):
    code = "llm_error"
    status = 502


class ToolError(AppError):
    code = "tool_error"
    status = 502


class UpstreamTimeout(AppError):
    code = "timeout"
    status = 504


class RateLimited(AppError):
    code = "rate_limited"
    status = 429


class ConfigError(AppError):
    code = "config_error"
    status = 500


def body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status, content=body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", [])[1:]) or "body"
        return JSONResponse(
            status_code=422,
            content=body("validation_error", f"{where}: {first.get('msg', 'tidak valid')}"),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content=body("internal_error", str(exc)[:300] or "gagal"))
