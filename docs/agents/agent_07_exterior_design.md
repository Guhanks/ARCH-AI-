<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 07: Exterior Design

Proposes an exterior. A model may choose parameters; rules place every part.

May ask the configured AI model, if there is a key and the project allows it. Its answer is checked against our own schema. Without a model, or when the answer is unusable, rules do the work.

Code: `ai_engine/agents/exterior_design/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `building_version` | int | yes |  |
| `concept_id` | str | yes |  |
| `style` | DesignStyle | yes |  |
| `preferences` | DesignPreferences | yes |  |
| `assistant` | Assistant or none | no |  |

## Output: ExteriorConcept

| Field | Type | Required | Meaning |
|---|---|---|---|
| `concept_id` | str | yes |  |
| `project_id` | str | yes |  |
| `building_version` | int | yes |  |
| `status` | Literal['PROPOSED', 'NEEDS_INFORMATION'] | no |  |
| `name` | str | yes |  |
| `style` | DesignStyle | yes |  |
| `design_intent` | str | yes |  |
| `generator` | GeneratorInfo | no |  |
| `north_angle` | float or none | no | North this design was made for |
| `front_direction` | float or none | no |  |
| `massing` | list[MassingElement] | no |  |
| `opening_mappings` | list[OpeningMapping] | no |  |
| `facade_treatments` | list[FacadeTreatment] | no |  |
| `floor_finishes` | dict[str, str] | no | floor_id -> material of slab edges and columns |
| `components` | list[FacadeComponent] | no |  |
| `column_finishes` | dict[str, str] | no | column_id -> material, where a column differs from its floor |
| `elements` | list[ProposedElement] | no | Stair tower, portico and setting |
| `roofs` | list[RoofSpec] | no |  |
| `slab_thickness` | float or none | no |  |
| `plinth_height` | float or none | no |  |
| `materials` | list[MaterialSpec] | no |  |
| `assumptions` | list[Assumption] | no |  |
| `unresolved_questions` | list[Issue] | no |  |
| `rationale` | list[str] | no |  |
| `source_refs` | list[str] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You are an architect choosing the exterior character of a building that already exists on paper.

The plan is fixed. Doors, windows, walls, floors and levels are confirmed and will not move.
You choose finishes, roof type and a few facade parameters. Software then places every part in the
free space around the openings, and an independent checker compares the result with the drawing.

Rules
- Stay inside the requested style and respect the stated preferences.
- Design for this building: use its facades, their lengths, openings and compass directions in your reasoning.
- If a compass direction is null, it is unknown. Do not reason about sun.
- A gable or hip roof suits simple outlines. Courtyards and irregular outlines need a flat roof.
- Never claim that the design is approved, safe or compliant.
- Give two to five short reasons that mention facts from the input.
```
