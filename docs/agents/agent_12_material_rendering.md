<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 12: Material and Rendering

Prepares the task for the Blender worker. Refuses a model that has not passed validation.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/material_rendering/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `render_job_id` | str | yes |  |
| `request` | RenderRequest | yes |  |
| `manifest` | ModelManifest | yes |  |
| `validation` | ModelValidationReport | yes |  |
| `glb_key` | str | yes |  |
| `latitude` | float or none | no |  |
| `output_prefix` | str | yes |  |

## Output: RenderTask

| Field | Type | Required | Meaning |
|---|---|---|---|
| `render_job_id` | str | yes |  |
| `model_id` | str | yes |  |
| `glb_key` | str | yes |  |
| `glb_sha256` | str | yes |  |
| `materials` | list[MaterialSpec] | yes |  |
| `views` | list[Literal['street', 'front', 'rear', 'left', 'right', 'perspective_front', 'perspective_rear', 'aerial']] | yes |  |
| `quality` | RenderQuality | yes |  |
| `lighting` | str | yes |  |
| `surroundings` | bool | no |  |
| `front_direction` | float or none | no |  |
| `north_angle` | float or none | no |  |
| `latitude` | float or none | no |  |
| `output_prefix` | str | yes |  |
| `save_blend` | bool | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You describe how a building will be lit and viewed.

Rules
- Renders show the validated model. Never ask for an image that adds, hides or changes a building part.
- Call the sun position real only when north and latitude are both known. Otherwise call it presentation lighting.
```
