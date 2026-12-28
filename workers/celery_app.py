"""Celery application, shared by the main worker and the Blender worker.

The Blender image has no database or geometry packages, so each worker loads only its own tasks.
"""

from __future__ import annotations

import os

from celery import Celery
from celery.signals import setup_logging

BLENDER = os.environ.get("AIEA_WORKER") == "blender"

app = Celery(
    "aiea",
    broker=os.environ.get("REDIS_URL", "redis://redis:6379/0"),
    include=["workers.rendering_tasks"] if BLENDER else ["workers.ai_tasks"],
)
app.conf.update(
    task_default_queue="default",
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,  # a job survives a worker that dies: it is delivered again and resumes
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3 * 3600},
    worker_max_tasks_per_child=None if BLENDER else 50,
)


@setup_logging.connect
def _logging(**_) -> None:
    from backend.app.core.logging import configure

    configure(os.environ.get("LOG_LEVEL", "INFO"))
