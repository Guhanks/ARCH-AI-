"""Health, metrics and what this installation can do."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import get_args

from fastapi import APIRouter, Response
from sqlalchemy import text

from backend.app import schemas as S
from backend.app.core.config import get_settings
from backend.app.database import engine
from backend.app.dependencies import redis_client
from backend.app.services import storage
from shared.contracts.export import ExportFormat

root = APIRouter(tags=["system"])
router = APIRouter(tags=["system"])


@router.get("/system")
def system() -> S.SystemOut:
    """What this installation offers, readable without an account."""
    s = get_settings()
    return S.SystemOut(
        ai_available=s.ai_available, ai_design_model=s.gemini_design_model if s.ai_available else None,
        allow_registration=s.allow_registration, max_upload_mb=s.max_upload_mb, formats=list(get_args(ExportFormat)),
    )  # fmt: skip


@root.get("/health/live")
def live() -> dict[str, str]:
    """The API process is up. Says nothing about the other parts."""
    return {"status": "ok"}


@root.get("/health")
def health(response: Response) -> S.HealthOut:
    """Every part the application needs, asked directly."""
    checks = {"database": _database, "redis": lambda: redis_client().ping(), "storage": storage.healthy}
    with ThreadPoolExecutor(5) as pool:
        found = {name: pool.submit(_try, check) for name, check in checks.items()}
        workers = pool.submit(_workers)
        result = {name: job.result() for name, job in found.items()} | workers.result()
    good = all(result.values())
    if not good:
        response.status_code = 503
    return S.HealthOut(status="ok" if good else "degraded", checks=result)


def _try(check) -> bool:
    try:
        return bool(check())
    except Exception:
        return False


def _database() -> bool:
    with engine().connect() as c:
        return c.execute(text("SELECT 1")).scalar() == 1


def _workers() -> dict[str, bool]:
    from workers.celery_app import app

    kinds = {"worker": "main@", "worker_blender": "blender@"}
    found = dict.fromkeys(kinds, False)
    # The first ping returns as soon as two workers answer. With more workers running, both answers can
    # come from the same kind, so only then is the full time waited.
    for limit in (len(kinds), None):
        try:
            names = [next(iter(r)) for r in app.control.ping(timeout=1.5, limit=limit)]
        except Exception:
            break
        found = {kind: any(n.startswith(start) for n in names) for kind, start in kinds.items()}
        if all(found.values()) or len(names) < len(kinds):
            break
    return found
