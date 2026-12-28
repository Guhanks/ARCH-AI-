"""Service boundaries from spec section 13, enforced by reading the imports."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

#: package -> project packages it may import
ALLOWED = {
    "shared": {"shared"},
    "drawing_engine": {"drawing_engine", "shared"},
    "architecture_engine": {"architecture_engine", "shared"},
    "adaptability_engine": {"adaptability_engine", "shared"},
    "validation_engine": {"validation_engine", "adaptability_engine", "shared"},
    "geometry_engine": {"geometry_engine", "architecture_engine", "shared"},
    "rendering_engine": {"rendering_engine", "geometry_engine", "shared"},
}
PROJECT = {
    "ai_engine", "backend", "workers", "revision_engine", "export_engine", *ALLOWED,
}  # fmt: skip


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


@pytest.mark.parametrize("package", sorted(ALLOWED))
def test_package_only_imports_what_it_may(package):
    for path in (ROOT / package).rglob("*.py"):
        if "tests" in path.parts:
            continue
        bad = (imports(path) & PROJECT) - ALLOWED[package]
        assert not bad, f"{path.relative_to(ROOT)} imports {sorted(bad)}"


@pytest.mark.parametrize("package", ["adaptability_engine", "validation_engine"])
def test_validators_never_touch_an_llm(package):
    for path in (ROOT / package).rglob("*.py"):
        assert not imports(path) & {"google", "openai", "anthropic", "langgraph"}, path


def test_contracts_do_not_need_shapely():
    """The Blender worker loads the contracts without the geometry libraries."""
    for path in (ROOT / "shared" / "contracts").rglob("*.py"):
        assert not imports(path) & {"shapely", "numpy", "manifold3d"}, path
        assert "plan_geometry" not in path.read_text(encoding="utf-8")
