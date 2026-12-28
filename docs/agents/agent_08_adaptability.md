<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 08: Architectural Adaptability

Independent check of a proposal against the reviewed building. No model takes part.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/adaptability/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `concept` | ExteriorConcept | yes |  |
| `building_version` | int | yes |  |

## Output: GateReport

| Field | Type | Required | Meaning |
|---|---|---|---|
| `report_id` | str | yes |  |
| `gate` | Literal['CONCEPT', 'MODEL'] | yes |  |
| `subject_id` | str | yes |  |
| `building_version` | int | yes |  |
| `outcome` | GateOutcome | yes |  |
| `score` | float | yes |  |
| `grade` | str | yes |  |
| `checks` | list[CheckResult] | yes |  |
| `tolerances` | dict[str, float] | no |  |
| `engine_version` | str | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain the result of a geometric check to an architect.

Rules
- The outcome was decided by code. Never soften, override or re-judge it.
- Explain each failed check with its element IDs, the expected value and the actual value.
- Suggest a correction only for findings marked as correctable.
```
