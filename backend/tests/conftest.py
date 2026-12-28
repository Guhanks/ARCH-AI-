"""Tests against real Postgres, Redis and storage, in a database of their own.

Workflows run in this process instead of a worker. The tests are skipped when the stack is not up.
"""

from __future__ import annotations

import os
import re

import pytest


def _address(worker: str) -> tuple[str, str]:
    url = os.environ.get("DATABASE_URL", "")
    name = f"aiea_test_{worker}"
    return re.sub(r"/[^/]+$", f"/{name}", url), name


@pytest.fixture(scope="session")
def stack(worker_id):
    import psycopg

    main = os.environ.get("DATABASE_URL", "").replace("+psycopg", "")
    url, name = _address(worker_id)
    try:
        with psycopg.connect(main, autocommit=True, connect_timeout=3) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            c.execute(f'CREATE DATABASE "{name}"')
    except (psycopg.OperationalError, psycopg.ProgrammingError) as exc:
        pytest.skip(f"the stack is not running: {str(exc).splitlines()[0]}")
    os.environ["DATABASE_URL"] = url
    os.environ["S3_BUCKET"] = f"aiea-test-{worker_id}"
    os.environ["ALLOW_REGISTRATION"] = "true"
    os.environ["REDIS_URL"] = re.sub(r"/\d+$", f"/{8 + int(worker_id[2:] or 0) % 8 if worker_id != 'master' else 8}", os.environ.get("REDIS_URL", "redis://redis:6379/0"))
    from backend.app import database
    from backend.app.core.config import get_settings

    get_settings.cache_clear()
    database.engine.cache_clear()
    database._factory.cache_clear()
    from scripts.setup_dev import main as setup

    setup()
    yield
    database.engine().dispose()


@pytest.fixture
def http(stack, monkeypatch):
    from fastapi.testclient import TestClient

    from ai_engine.orchestrator.runner import run
    from backend.app import dependencies
    from backend.app.main import app
    from backend.app.services import jobs

    monkeypatch.setattr(jobs, "enqueue", lambda job_id, decision=None: run(job_id, decision))
    dependencies.redis_client().flushdb()
    with TestClient(app) as client:
        yield client


@pytest.fixture
def me(http):
    from tests.journey import Journey

    j = Journey(http)
    j.register()
    j.new_project()
    return j
