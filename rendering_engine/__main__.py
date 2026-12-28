"""Command line: python -m rendering_engine task.json model.glb output_folder

Each job runs in its own process because Blender keeps global state.
"""

from __future__ import annotations

import sys
from pathlib import Path

from shared.contracts.export import RenderTask


def main() -> None:
    from rendering_engine.blender.scene import render

    task = RenderTask.model_validate_json(Path(sys.argv[1]).read_text())
    render(Path(sys.argv[2]), task, Path(sys.argv[3]), lambda i, n, v: print(f"PROGRESS {i} {n} {v}", flush=True))
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
