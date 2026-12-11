"""Format galat API yang seragam: {"error": {"code": ..., "messages": [...]}}."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from semweb_engine import DataError, EstimationError, ModelError


class ApiError(Exception):
    def __init__(self, status: int, code: str, messages: list[str] | str):
        self.status = status
        self.code = code
        self.messages = [messages] if isinstance(messages, str) else list(messages)
        super().__init__("; ".join(self.messages))


def not_found(what: str) -> ApiError:
    return ApiError(404, "tidak_ditemukan", f"{what} tidak ditemukan atau sudah dihapus.")


def _body(code: str, messages: list[str]) -> dict:
    return {"error": {"code": code, "messages": messages}}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(_body(exc.code, exc.messages), status_code=exc.status)

    @app.exception_handler(ModelError)
    async def _model(_: Request, exc: ModelError) -> JSONResponse:
        return JSONResponse(_body("model_tidak_valid", exc.messages), status_code=422)

    @app.exception_handler(DataError)
    async def _data(_: Request, exc: DataError) -> JSONResponse:
        return JSONResponse(_body("data_tidak_valid", exc.messages), status_code=422)

    @app.exception_handler(EstimationError)
    async def _est(_: Request, exc: EstimationError) -> JSONResponse:
        return JSONResponse(_body("estimasi_gagal", [str(exc)]), status_code=422)
