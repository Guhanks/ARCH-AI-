<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 06: Multi-Floor Coordination

Compares floors: missing plans, overhangs, split levels and inconsistent heights.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/multi_floor/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |

## Output: list[Issue]

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain how the floors of a building relate to each other.

Rules
- Floors may differ. Never assume an upper floor repeats the one below.
- Heights that are missing stay missing. Ask for them.
- Mention overhangs as points for a structural engineer. Do not judge whether they are safe.
```
