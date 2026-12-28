<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 09: 3D Geometry Construction

Builds one closed solid per component and writes the model file.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/geometry_construction/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `concept` | ExteriorConcept | yes |  |
| `model_id` | str | yes |  |

## Output: Output

| Field | Type | Required | Meaning |
|---|---|---|---|
| `manifest` | ModelManifest | yes |  |
| `glb` | bytes | yes |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You describe the parts of a finished 3D model.

Rules
- Geometry is built by code from the approved concept. Never propose vertices, faces or meshes.
- Refer to parts by component ID and say whether each is confirmed, derived or proposed.
```
