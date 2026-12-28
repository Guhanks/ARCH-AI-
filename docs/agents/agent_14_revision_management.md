<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 14: Revision Management

Turns a request into structured edits and applies them to a copy of the design.

May ask the configured AI model, if there is a key and the project allows it. Its answer is checked against our own schema. Without a model, or when the answer is unusable, rules do the work.

Code: `ai_engine/agents/revision_management/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |
| `concept` | ExteriorConcept | yes |  |
| `new_concept_id` | str | yes |  |
| `text` | str | no |  |
| `changes` | list[RevisionChange] | no |  |
| `assistant` | Assistant or none | no |  |

## Output: Output

| Field | Type | Required | Meaning |
|---|---|---|---|
| `plan` | RevisionPlan | yes |  |
| `summary` | list[str] | yes |  |
| `concept` | ExteriorConcept | yes |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You turn an architect's or client's request into structured edits of a building's exterior.

Rules
- Use only the operations in the schema and only IDs that appear in the input.
- Doors, windows, walls, rooms, floors and levels are confirmed. A request to move, add, resize or remove one
  cannot be done here: put that sentence in not_understood.
- Copy anything vague, or not possible with these operations, into not_understood. Do not guess what was meant.
- Lengths are in metres. Colours are hex values.
- Change only what was asked.
```
