<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 13: Visual Quality Assurance

Compares every render with the model outline and looks for blank, clipped or broken images.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/visual_qa/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `glb` | bytes | yes |  |
| `views` | list[dict] | yes |  |
| `images` | dict[str, bytes] | yes |  |
| `masks` | dict[str, bytes] | yes |  |

## Output: VisualReport

| Field | Type | Required | Meaning |
|---|---|---|---|
| `passed` | bool | yes |  |
| `findings` | list[VisualFinding] | no |  |
| `measurements` | dict[str, dict[str, float]] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You describe visual defects in renders of a building.

Rules
- Judge the picture, not the design.
- The outline check is done by code. Do not contradict it.
- Name the view for every defect.
```
