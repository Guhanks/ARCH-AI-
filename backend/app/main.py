"""The HTTP application."""

from __future__ import annotations

import time
import uuid

import structlog
from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from starlette.exceptions import HTTPException

from backend.app.api.v1 import auth, buildings, concepts, drawings, jobs, models, projects, revisions, system
from backend.app.core.config import get_settings
from backend.app.core.exceptions import AppError
from backend.app.core.logging import configure, get_logger
from backend.app.services.metrics import LATENCY, REQUESTS, DatabaseCollector

settings = get_settings()
configure(settings.log_level)
log = get_logger("api")

app = FastAPI(
    title="AI Exterior Architect", version="2.0",
    docs_url=None if settings.environment == "production" else "/docs", redoc_url=None,
    openapi_url=None if settings.environment == "production" else "/openapi.json",
)  # fmt: skip
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
    )  # fmt: skip

v1 = APIRouter(prefix="/api/v1")
for module in (auth, projects, drawings, buildings, concepts, models, revisions, jobs, system):
    v1.include_router(module.router)
app.include_router(v1)
app.include_router(system.root)
REGISTRY.register(DatabaseCollector())


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.middleware("http")
async def observe(request: Request, call_next):
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
        return _error(413, "FILE_TOO_LARGE", f"The file is larger than {settings.max_upload_mb} MB.")
    request_id = uuid.uuid4().hex[:12]
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    began = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("request failed", method=request.method, path=request.url.path)
        response = _error(500, "SERVER_ERROR", f"Something went wrong on our side. Reference: {request_id}")
    took = time.perf_counter() - began
    route = getattr(request.scope.get("route"), "path", "unmatched")
    if not route.startswith(("/health", "/metrics")):
        REQUESTS.labels(request.method, route, response.status_code).inc()
        LATENCY.labels(route).observe(took)
        log.info("request", method=request.method, route=route, status=response.status_code, ms=round(took * 1000))
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _error(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": details}}, status)


@app.exception_handler(AppError)
async def known(_: Request, exc: AppError) -> JSONResponse:
    return _error(exc.status, exc.code, exc.message, exc.details)


@app.exception_handler(HTTPException)
async def http(_: Request, exc: HTTPException) -> JSONResponse:
    return _error(exc.status_code, "HTTP_ERROR", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected input is left out: it may hold a password.
    details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return _error(422, "INVALID_INPUT", "Some values are missing or not valid.", details)
