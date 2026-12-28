"""Tasks of the Blender worker. Each render runs in its own process."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from backend.app.core.logging import get_logger
from backend.app.services import storage
from shared.contracts.export import RenderTask
from shared.enums import RenderQuality
from workers.celery_app import app

log = get_logger("render")
MINUTES = {RenderQuality.DRAFT: 15, RenderQuality.STANDARD: 60, RenderQuality.HIGH: 150}
MEDIA = {".png": "image/png", ".json": "application/json"}


@app.task(name="workers.render")
def render(job_id: str, data: dict) -> None:
    started = time.time()
    try:
        views = _render(job_id, RenderTask.model_validate(data))
        answer = {"ok": True, "views": views, "seconds": round(time.time() - started, 1)}
    except subprocess.TimeoutExpired:
        answer = {"ok": False, "error": "Rendering took too long and was stopped. Try fewer views or a lower quality."}
    except Exception as exc:
        log.exception("render failed", job_id=job_id)
        answer = {"ok": False, "error": str(exc) if isinstance(exc, RenderFailed) else "Blender could not finish the render."}
    app.send_task("workers.render_finished", args=[job_id, answer], queue="default")


class RenderFailed(RuntimeError):
    pass


def _render(job_id: str, task: RenderTask) -> list[str]:
    glb = storage.get(task.glb_key)
    if hashlib.sha256(glb).hexdigest() != task.glb_sha256:
        raise RenderFailed("The model file is not the one that was validated.")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "model.glb").write_bytes(glb)
        (root / "task.json").write_text(task.model_dump_json())
        out = root / "out"
        command = [sys.executable, "-m", "rendering_engine", str(root / "task.json"), str(root / "model.glb"), str(out)]
        deadline = time.time() + MINUTES[task.quality] * 60
        tail: list[str] = []
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
            for line in process.stdout:
                tail = [*tail[-20:], line.rstrip()]
                if line.startswith("PROGRESS"):
                    _, done, total, view = line.split()
                    app.send_task("workers.render_progress", args=[job_id, int(done), int(total), view], queue="default")
                if time.time() > deadline:
                    process.kill()
                    raise subprocess.TimeoutExpired(command, MINUTES[task.quality] * 60)
        if process.returncode != 0 or not (out / "render.json").exists():
            log.error("blender stopped", job_id=job_id, code=process.returncode, output=tail)
            raise RenderFailed("Blender stopped before the images were ready.")
        for path in sorted(out.iterdir()):
            if path.suffix != ".blend1":
                storage.put(f"{task.output_prefix}/{path.name}", path.read_bytes(), MEDIA.get(path.suffix, "application/octet-stream"))
    return list(task.views)
