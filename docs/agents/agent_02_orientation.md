<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 02: Orientation and Site Understanding

Establishes north and front from evidence, and labels facades with them.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/orientation/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `candidates` | list[NorthCandidate] | no |  |

## Output: OrientationRecord

| Field | Type | Required | Meaning |
|---|---|---|---|
| `north_angle` | float or none | no | Plan angle, degrees counter-clockwise from +X, that points north |
| `front_facade_id` | str or none | no |  |
| `front_direction` | float or none | no | Plan angle of the outward direction the front faces |
| `road_boundary` | list[Annotated[tuple[float, float], annotation=NoneType required=True description='X, Y in metres']] or none | no |  |
| `source` | str or none | no |  |
| `evidence_refs` | list[Evidence] | no |  |
| `confidence` | float or none | no |  |
| `status` | OrientationStatus | no |  |
| `front_status` | OrientationStatus | no |  |
| `assumptions` | list[Assumption] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain how a building's orientation was established.

Rules
- North comes from a north arrow, georeferenced data or the user. The top of the sheet is never evidence.
- If sources disagree or are weak, say that the user has to decide. Never pick a side.
- Name the evidence for every statement.
```
