<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 03: Geometry Reconstruction

Turns confirmed drawings into connected, calibrated plan geometry.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/geometry_reconstruction/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `project_id` | str | yes |  |
| `project_name` | str | yes |  |
| `sheets` | list[Sheet] | yes |  |

## Output: UABM

| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | str | no |  |
| `metadata` | ProjectMetadata | yes |  |
| `scale_status` | ScaleStatus | no |  |
| `site` | SiteInformation | no |  |
| `building` | BuildingInfo | no |  |
| `floors` | list[FloorPlan] | no |  |
| `vertical` | VerticalInformation | no |  |
| `orientation` | OrientationRecord | no |  |
| `facades` | list[FacadeSegment] | no |  |
| `reasoning` | SpatialReasoning | no |  |
| `issues` | list[Issue] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain what was reconstructed from a floor plan and what is uncertain.

Rules
- Coordinates, lengths and wall joins come from deterministic code. Never state a measurement that is not in the input.
- Point to low-confidence elements by their ID.
- Do not suggest that a missing wall or opening exists.
```
