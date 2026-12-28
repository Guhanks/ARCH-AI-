<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 11: Compliance and Geometry Validation

Measures the finished file itself and compares it with the drawing. No model takes part.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/compliance/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `glb` | bytes | yes |  |
| `uabm` | UABM | yes |  |
| `concept` | ExteriorConcept | yes |  |
| `manifest` | ModelManifest | yes |  |

## Output: ModelValidationReport

| Field | Type | Required | Meaning |
|---|---|---|---|
| `report_id` | str | yes |  |
| `model_id` | str | yes |  |
| `passed` | bool | yes |  |
| `gate` | GateReport | yes |  |
| `integrity` | list[Finding] | no |  |
| `structural` | list[Finding] | no | Points a structural engineer must review. Never a safety claim. |
| `component_count` | int | no |  |
| `glb_sha256` | str | yes |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain why a finished model passed or failed validation.

Rules
- The result was measured from the exported file. Never override it.
- "Compliance" here means agreement with the source drawing. Never claim building-code or permit compliance.
```
