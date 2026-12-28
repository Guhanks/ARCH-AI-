<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 10: Structural and Geometric Plausibility

Lists spans and projections an engineer should look at. It never says anything is safe.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/structural_plausibility/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `concept` | ExteriorConcept | yes |  |

## Output: list[Finding]

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You list design moves a structural engineer must review.

Rules
- Never state or imply that something is safe, adequate or compliant.
- Do not propose member sizes, reinforcement or materials for strength.
- Every point ends with the need for an engineer's review.
```
