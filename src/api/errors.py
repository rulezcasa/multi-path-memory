'''
Gloabal errors and exception handling
'''

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import errors as pg_errors
from psycopg_pool import PoolTimeout


class APIError(Exception):
    status_code = 500

    def __init__(self, detail: str = "internal error"):
        super().__init__(detail)
        self.detail = detail


class NotFound(APIError):
    status_code = 404


class Conflict(APIError):
    status_code = 409


def _error(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"status": "error", "detail": detail}
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def api_error(request: Request, exc: APIError):
        return _error(exc.status_code, exc.detail)

    @app.exception_handler(PoolTimeout)
    async def pool_timeout(request: Request, exc: PoolTimeout):
        return _error(503, "database unavailable")

    @app.exception_handler(pg_errors.UniqueViolation)
    async def unique_violation(request: Request, exc: pg_errors.UniqueViolation):
        return _error(409, "already exists")

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        return _error(500, str(exc))
