"""Tasks of the main worker: run workflows and take results from the Blender worker."""

from __future__ import annotations

from workers.celery_app import app


@app.task(name="workers.run_job")
def run_job(job_id: str, decision: dict | None = None) -> str:
    from ai_engine.orchestrator.runner import run

    return run(job_id, decision)


@app.task(name="workers.render_progress")
def render_progress(job_id: str, done: int, total: int, view: str) -> None:
    from backend.app.services.jobs import part_done

    part_done(job_id, "blender_render", done, total, view)


@app.task(name="workers.render_finished", bind=True, max_retries=30)
def render_finished(self, job_id: str, answer: dict) -> str:
    from ai_engine.orchestrator.runner import run

    result = run(job_id, answer)
    if result == "NOT_WAITING":  # Blender was faster than the workflow that is waiting for it
        raise self.retry(countdown=2)
    return result
