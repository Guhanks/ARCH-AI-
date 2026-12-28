"""Start the render worker. This is what the Blender container runs.

Checks first that Blender can be loaded, so a broken image stops at once with a clear message
and does not take jobs that it cannot do.
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    os.environ["AIEA_WORKER"] = "blender"
    try:
        import bpy
    except ImportError as exc:
        print(f"Blender's Python module is not available here ({exc}). Run this in the worker-blender container.")
        return 1
    print(f"Blender {bpy.app.version_string}", flush=True)
    level = f"--loglevel={os.environ.get('LOG_LEVEL', 'INFO')}"
    # One job at a time: Cycles already uses every processor core.
    os.execvp("celery", ["celery", "-A", "workers.celery_app", "worker", "-Q", "blender", "-c", "1", "-n", "blender@%h", level])


if __name__ == "__main__":
    sys.exit(main())
