<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Errors

Every error has the same shape, and the message can be shown to a person as it is:

```json
{"error": {"code": "HEIGHTS_UNKNOWN", "message": "...", "details": null}}
```

`BLOCKED` means that a gate stopped the work; `details` lists what is missing. A job that stops carries `issues` in the same way. `SERVER_ERROR` (500) gives a reference that is also in the log.

| Status | Code |
|---|---|
| 400 | `BAD_REQUEST` |
| 400 | `EDIT_REFUSED` |
| 400 | `EMPTY_FILE` |
| 400 | `FILE_TOO_LARGE` |
| 400 | `HEIGHTS_REFUSED` |
| 400 | `NO_CHANGE` |
| 400 | `ROLLBACK_REFUSED` |
| 400 | `TOO_MANY_PAGES` |
| 400 | `UNKNOWN_FACADE` |
| 400 | `UNSUPPORTED_FILE` |
| 401 | `UNAUTHORISED` |
| 401 | `WRONG_LOGIN` |
| 403 | `FORBIDDEN` |
| 404 | `NOT_FOUND` |
| 409 | `BUILDING_NOT_APPROVED` |
| 409 | `CONCEPT_NOT_APPROVED` |
| 409 | `CONFLICT` |
| 409 | `DUPLICATE_FILE` |
| 409 | `EMAIL_TAKEN` |
| 409 | `RENDER_FIRST` |
| 422 | `ADAPTABILITY_FAILED` |
| 422 | `ASSUMPTIONS_OPEN` |
| 422 | `BLOCKED` |
| 422 | `BUILDING_INCOMPLETE` |
| 422 | `DRAWINGS_UNCONFIRMED` |
| 422 | `INVALID_INPUT` |
| 422 | `NO_FLOOR_PLAN` |
| 429 | `TOO_MANY_REQUESTS` |
| 500 | `SERVER_ERROR` |
