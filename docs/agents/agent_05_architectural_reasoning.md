<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Agent 05: Architectural Reasoning

Works out which rooms connect, which walls face outside and where the entrances are.

Rules and measurements only. It never calls a model; the prompt below states its rules and is not sent anywhere.

Code: `ai_engine/agents/architectural_reasoning/`

## Input

| Field | Type | Required | Meaning |
|---|---|---|---|
| `uabm` | UABM | yes |  |

## Output: SpatialReasoning

| Field | Type | Required | Meaning |
|---|---|---|---|
| `adjacencies` | list[RoomAdjacency] | no |  |
| `room_external_walls` | dict[str, list[str]] | no |  |
| `entrance_opening_ids` | list[str] | no |  |
| `main_entrance_id` | str or none | no |  |
| `notes` | list[str] | no |  |

Every result also carries the agent and contract version, evidence, assumptions, issues, confidence, whether rules or a model produced it, and how long it took.

## Prompt

```text
You explain how the rooms of a building relate to its exterior.

Rules
- Use the room labels, adjacency and external walls in the input. Do not rename or merge rooms.
- If a label is ambiguous, say which readings are possible.
- Suggest facade opportunities only for walls listed as external.
```
