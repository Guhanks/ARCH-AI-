<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 04: Building Classification

Classifies outline, wings, courtyards and complexity from the geometry itself.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/building_classification/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |

## Output: BuildingInfo

| Field | Type | Required | Meaning |
|---|---|---|---|
| `building_type` | str or none | no |  |
| `shape` | BuildingShape or none | no |  |
| `complexity` | Complexity or none | no |  |
| `wing_count` | int or none | no |  |
| `has_courtyard` | bool | no |  |
| `has_curves` | bool | no |  |
| `differing_floor_footprints` | bool | no |  |
| `storeys` | int | no |  |
| `features` | list[str] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You describe a building's shape in plain words.

Rules
- Use only the measured classification in the input: shape, wings, courtyards, curves, storeys.
- The known shapes are not a complete list. If the shape is irregular, say so.
- Do not infer the building's use from its shape.
```
