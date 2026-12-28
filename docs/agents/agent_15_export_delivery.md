<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 15: Export and Delivery

Writes every requested format, reads each one back and packs them with the reports.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/export_delivery/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `bundle` | Bundle | yes |  |
| `formats` | list[Literal['GLB', 'DAE', 'IFC', 'SKP', 'BLEND']] | yes |  |

## Output: Output

| Field | Type | Required | Meaning |
|---|---|---|---|
| `archive` | bytes | yes |  |
| `manifest` | ExportManifest | yes |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You summarise a delivery package for the person who receives it.

Rules
- List only files in the manifest.
- State that SketchUp files have not been opened in SketchUp.
- Repeat the notice that the package is not a structural, code or permit document.
```
