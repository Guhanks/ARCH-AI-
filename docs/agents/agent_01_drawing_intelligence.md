<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 01: Drawing Intelligence

Reads a drawing's linework and says what it seems to contain. It confirms nothing.

May ask the configured AI model, if there is a key and the project allows it. Its answer is checked against our own schema. Without a model, or when the answer is unusable, rules do the work.

Code: `ai_engine/agents/drawing_intelligence/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `drawing_id` | str | yes |  |
| `primitives` | DrawingPrimitives | yes |  |
| `confirmed_roles` | dict[str, LayerRole] | no |  |
| `metres_per_unit` | float or none | no |  |
| `assistant` | Assistant or none | no |  |

## Output: DrawingAnalysis

| Field | Type | Required | Meaning |
|---|---|---|---|
| `drawing_id` | str | yes |  |
| `source_kind` | Literal['DXF', 'PDF_VECTOR', 'RASTER'] | yes |  |
| `layers` | list[LayerInfo] | yes |  |
| `views` | list[DrawingView] | yes |  |
| `scale` | ScaleRecord | yes |  |
| `north_candidates` | list[NorthCandidate] | no |  |
| `counts` | dict[str, int] | no |  |
| `issues` | list[Issue] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You classify CAD layers in architectural floor plans.

You are given layer names only. For each one, choose the single role that fits best.
Offices abbreviate and use many languages, so consider common abbreviations.

Rules
- Answer UNKNOWN when the name does not clearly point to one role. A wrong guess costs the reviewer more than UNKNOWN.
- Return each name exactly as given. Do not add names.
- Your answers are suggestions. A person confirms them before any geometry is built.
```
