"""Write the reference documents from the code: agents, HTTP API, error codes and database.

    python -m scripts.make_docs

Run it after changing a contract, an endpoint or a table. A test fails while the files are out of date.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, get_args, get_origin

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
NOTE = "<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->\n\n"


def _type(t: Any) -> str:
    if t is type(None):
        return "none"
    if get_origin(t) is not None and get_args(t):
        name = getattr(get_origin(t), "__name__", str(get_origin(t)))
        parts = [_type(a) if not isinstance(a, str) else repr(a) for a in get_args(t)]
        return " or ".join(parts) if name in ("Union", "UnionType") else f"{name}[{', '.join(parts)}]"
    return getattr(t, "__name__", str(t).replace("typing.", ""))


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _fields(model) -> str:
    rows = [
        f"| `{n}` | {_cell(_type(f.annotation))} | {'yes' if f.is_required() else 'no'} | {_cell(f.description or '')} |"
        for n, f in model.model_fields.items()
    ]
    return "\n".join(["| Field | Type | Required | Meaning |", "|---|---|---|---|", *rows])


def agents() -> dict[str, str]:
    import importlib

    from ai_engine.agents.registry import AGENTS

    out, rows = {}, []
    for a in sorted(AGENTS.values(), key=lambda a: a.number):
        contract = importlib.import_module(f"ai_engine.agents.{a.name}.contract")
        about = importlib.import_module(f"ai_engine.agents.{a.name}.agent").__doc__.strip()
        output = contract.Output
        fields = f"\n\n{_fields(output)}" if hasattr(output, "model_fields") else ""
        how = (
            "May ask the configured AI model, if there is a key and the project allows it. Its answer is checked "
            "against our own schema. Without a model, or when the answer is unusable, rules do the work."
            if a.uses_model
            else "Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere."
        )
        file = f"agent_{a.number:02}_{a.name}.md"
        rows.append(f"| {a.number:02} | [{a.title}]({file}) | {_cell(about)} | {'optional' if a.uses_model else 'no'} |")
        out[f"agents/{file}"] = (
            f"# Agent {a.number:02}: {a.title}\n\n{about}\n\n{how}\n\n"
            f"Code: `ai_engine/agents/{a.name}/`\n\n## Input\n\n{_fields(contract.Input)}\n\n"
            f"## Output: {_type(output)}{fields}\n\n"
            "Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, "
            "whether rules or a model produced it, and how long it took.\n\n"
            f"## Prompt\n\n```text\n{a.prompt().strip()}\n```\n"
        )
    table = "\n".join(["| No. | Agent | What it does | AI model |", "|---|---|---|---|", *rows])
    out["agents/README.md"] = f"# The 15 agents\n\n{table}\n"
    return out


def api() -> dict[str, str]:
    from backend.app.main import app

    spec = app.openapi()
    groups: dict[str, list[str]] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            body = op.get("requestBody", {}).get("content", {})
            takes = ", ".join(_schema(c.get("schema", {})) for c in body.values())
            good = next((r for code, r in op["responses"].items() if code.startswith("2")), {})
            gives = ", ".join(_schema(c.get("schema", {})) for c in good.get("content", {}).values())
            text = op.get("description") or op.get("summary", "")
            row = f"| `{method.upper()} {path}` | {_cell(text)} | {takes} | {gives} |"
            groups.setdefault(op.get("tags", ["other"])[0], []).append(row)
    parts = [
        f"## {tag.capitalize()}\n\n| Request | What it does | Body | Answer |\n|---|---|---|---|\n" + "\n".join(rows)
        for tag, rows in groups.items()
    ]
    text = (
        "# HTTP API\n\nThe exact schemas are at `/docs` and `/openapi.json` on a development installation. Send "
        "`Authorization: Bearer <token>` from `POST /api/v1/auth/login`. Long work answers with a job: "
        "ask `GET /api/v1/jobs/{job_id}` until its status is `SUCCEEDED`, `FAILED` or `WAITING_FOR_USER`.\n\n"
    )
    return {"api/reference.md": text + "\n\n".join(parts) + "\n", "api/errors.md": _errors()}


def _schema(s: dict) -> str:
    if "$ref" in s:
        return f"`{s['$ref'].rsplit('/', 1)[1]}`"
    if s.get("type") == "array":
        return f"list of {_schema(s.get('items', {}))}"
    return s.get("type", "file")


def _errors() -> str:
    import ast

    from backend.app.core import exceptions as e

    kinds = {n: k for n, k in vars(e).items() if isinstance(k, type) and issubclass(k, e.AppError)}
    rows = {(k.status, k.code) for k in kinds.values()} | {(422, "INVALID_INPUT"), (500, "SERVER_ERROR")}
    for path in (ROOT / "backend" / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            # Exceptions given a code of their own: Name("message", "CODE", ...)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in kinds:
                for value in (*node.args[1:2], *(k.value for k in node.keywords if k.arg == "code")):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        rows.add((kinds[node.func.id].status, value.value))
    table = "\n".join(f"| {status} | `{code}` |" for status, code in sorted(rows))
    return (
        "# Errors\n\nEvery error has the same shape, and the message can be shown to a person as it is:\n\n"
        '```json\n{"error": {"code": "HEIGHTS_UNKNOWN", "message": "...", "details": null}}\n```\n\n'
        "`BLOCKED` means that a gate stopped the work; `details` lists what is missing. A job that stops carries "
        "`issues` in the same way. `SERVER_ERROR` (500) gives a reference that is also in the log.\n\n"
        f"| Status | Code |\n|---|---|\n{table}\n"
    )


def database() -> dict[str, str]:
    from backend.app.models.base import Base

    tables = Base.metadata.sorted_tables
    lines, parts = [], []
    for t in tables:
        owner = next((m.class_ for m in Base.registry.mappers if m.local_table is t), None)
        about = _cell((owner.__doc__ or "").split("\n\n")[0]) if owner and owner.__doc__ else ""
        if about.startswith(f"{owner.__name__}("):  # SQLAlchemy's own text, not ours
            about = ""
        rows = []
        for c in t.columns:
            links = ", ".join(f"[{f.column.table.name}](#{f.column.table.name})" for f in c.foreign_keys)
            notes = [w for w, on in (("key", c.primary_key), ("unique", c.unique), ("may be empty", c.nullable)) if on]
            notes += [f"refers to {links}"] if links else []
            rows.append(f"| `{c.name}` | {_cell(str(c.type))} | {', '.join(notes)} |")
            for f in c.foreign_keys:
                lines.append(f"    {f.column.table.name} ||--o{{ {t.name} : {c.name}")
        parts.append(f"## {t.name}\n\n{about}\n\n| Column | Type | Notes |\n|---|---|---|\n".replace("\n\n\n\n", "\n\n") + "\n".join(rows))
    return {
        "database/erd.md": "# Tables and how they refer to each other\n\n```mermaid\nerDiagram\n" + "\n".join(dict.fromkeys(lines)) + "\n```\n",
        "database/data-dictionary.md": f"# Data dictionary\n\n{len(tables)} tables. Migrations are in `database/migrations`.\n\n" + "\n\n".join(parts) + "\n",
    }


def pages() -> dict[str, str]:
    return {name: NOTE + text for name, text in {**agents(), **api(), **database()}.items()}


def main() -> int:
    for name, text in pages().items():
        path = DOCS / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8", newline="\n")
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
