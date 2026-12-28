"""Where packages live in storage and what they are called when downloaded."""

from __future__ import annotations

import re


def key(project_id: str, export_id: str) -> str:
    return f"projects/{project_id}/exports/{export_id}.zip"


def download_name(project_name: str, model_version: int) -> str:
    safe = re.sub(r"[^A-Za-z0-9]+", "-", project_name).strip("-").lower() or "exterior"
    return f"{safe[:60]}-model-v{model_version}.zip"
