import logging
import traceback

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }


def api_error(status_code: int, code: str, message: str, details: dict | None = None) -> HTTPException:
    return HTTPException(status_code=status_code, detail=error_body(code, message, details))


async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        content = exc.detail
    else:
        content = error_body("HTTP_ERROR", str(exc.detail))
    return JSONResponse(status_code=exc.status_code, content=content)


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_body(
            "VALIDATION_ERROR",
            "Request validation failed.",
            {"errors": exc.errors()},
        ),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch any unhandled Python exception and return a structured error body.

    Without this handler FastAPI returns plain ``{"detail": "Internal Server Error"}``,
    which the UI surfaces as the unhelpful "Request failed with status 500".
    Here we expose the exception class + message so the operator can act on it,
    while still logging the full traceback server-side.
    """
    logger.exception("Unhandled exception at %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=error_body(
            "INTERNAL_SERVER_ERROR",
            f"{exc.__class__.__name__}: {exc}",
            {
                "path": request.url.path,
                "method": request.method,
                "traceback": traceback.format_exc().splitlines()[-6:],
            },
        ),
    )

