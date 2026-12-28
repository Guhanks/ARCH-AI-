"""The generated documents match the code, and links between documents lead somewhere."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKIP = {".venv", "node_modules", "artifacts", ".git", "dist"}


def _documents():
    for folder, inside, names in os.walk(ROOT):
        inside[:] = [d for d in inside if d not in SKIP]
        yield from (Path(folder) / n for n in names if n.endswith(".md"))


def test_generated_documents_are_current():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("the API needs its settings to load")
    from scripts.make_docs import DOCS, pages

    old = [n for n, text in pages().items() if not (DOCS / n).exists() or (DOCS / n).read_text("utf-8") != text]
    assert not old, "run python -m scripts.make_docs"


def test_links_between_documents_work():
    broken = []
    for doc in _documents():
        for target in re.findall(r"\]\((?!https?:|#|mailto:)([^)#\s]+)", doc.read_text("utf-8")):
            if not (doc.parent / target).exists():
                broken.append(f"{doc.relative_to(ROOT)}: {target}")
    assert not broken, broken


def test_tests_named_in_documents_exist():
    code = "\n".join(p.read_text("utf-8") for d in ("tests", "backend/tests", "adaptability_engine/tests") for p in (ROOT / d).rglob("*.py"))
    for doc in _documents():
        for name in re.findall(r"`(test_\w+)`", doc.read_text("utf-8")):
            assert f"def {name}(" in code, f"{doc.name} names {name}, which does not exist"
