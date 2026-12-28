<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# HTTP API

The exact schemas are at `/docs` and `/openapi.json` on a development installation. Send `Authorization: Bearer <token>` from `POST /api/v1/auth/login`. Long work answers with a job: ask `GET /api/v1/jobs/{job_id}` until its status is `SUCCEEDED`, `FAILED` or `WAITING_FOR_USER`.

## Accounts

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/auth/register` | Make an account and log in. Switched off unless ALLOW_REGISTRATION is true. | `Register` | `TokenOut` |
| `POST /api/v1/auth/login` | Get an access token. Ten attempts per address and account in 15 minutes. | `Login` | `TokenOut` |
| `GET /api/v1/auth/me` | The person this token belongs to. |  | `UserOut` |

## Projects

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/projects` | Start a project. Whoever makes it becomes its owner. | `ProjectIn` | `ProjectOut` |
| `GET /api/v1/projects` | Projects you belong to, last changed first. |  | list of `ProjectCard` |
| `GET /api/v1/projects/{project_id}` | One project and your role in it. |  | `ProjectOut` |
| `PATCH /api/v1/projects/{project_id}` | Rename or archive a project, or allow AI in it. Owners only. | `ProjectPatch` | `ProjectOut` |
| `GET /api/v1/projects/{project_id}/steps` | How far the project is, step by step. |  | list of `Step` |
| `GET /api/v1/projects/{project_id}/activity` | Who did what and when, newest first. |  | list of `ActivityOut` |
| `GET /api/v1/projects/{project_id}/members` | Everyone in the project and their roles. |  | list of `MemberOut` |
| `PUT /api/v1/projects/{project_id}/members` | Add someone who has an account, or change their role. Owners only. | `MemberIn` | list of `MemberOut` |
| `DELETE /api/v1/projects/{project_id}/members/{user_id}` | Take someone out of the project. One owner always remains. |  | list of `MemberOut` |

## Drawings

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/drawings/upload` | Store one file and start reading it. A PDF gives one drawing per page. | `Body_upload_api_v1_drawings_upload_post` | `UploadOut` |
| `GET /api/v1/projects/{project_id}/drawings` | All drawings, in the order they were uploaded. |  | list of `DrawingOut` |
| `GET /api/v1/drawings/{drawing_id}` | One drawing: what was found, what was confirmed and what is still open. |  | `DrawingDetail` |
| `PATCH /api/v1/drawings/{drawing_id}` | Rename a drawing, or leave it out of the building. The original file never changes. | `DrawingPatch` | `DrawingOut` |
| `GET /api/v1/drawings/{drawing_id}/preview` | Simplified linework to draw on screen, with the layer of every line. |  | `DrawingPreview` |
| `GET /api/v1/drawings/{drawing_id}/original` | The uploaded file, byte for byte. |  | file |
| `POST /api/v1/drawings/{drawing_id}/analyse` | Read the drawing again. |  | `JobOut` |
| `PATCH /api/v1/drawings/{drawing_id}/confirm` | Set layer roles, scale and what each view shows. ``open_points`` lists what is still missing. | `DrawingConfirmation-Input` | `DrawingDetail` |
| `POST /api/v1/drawings/{drawing_id}/reconstruct` | Rebuild the building this drawing belongs to, from all confirmed drawings of the project. |  | `JobOut` |
| `POST /api/v1/projects/{project_id}/reconstruct` | Rebuild the building from all confirmed drawings. Says at once what is missing. |  | `JobOut` |

## Building

| Request | What it does | Body | Answer |
|---|---|---|---|
| `GET /api/v1/projects/{project_id}/buildings` | Newest first. |  | list of `BuildingOut` |
| `GET /api/v1/buildings/{building_id}` | One building version with its facades, open points and what may be done next. |  | `BuildingDetail` |
| `GET /api/v1/buildings/{building_id}/geometry` | The whole building model (UABM) of one version. |  | `UABM` |
| `POST /api/v1/buildings/{building_id}/classify` | Work out the outline, wings and complexity again from the geometry. Nothing is saved. |  | `BuildingInfo` |
| `POST /api/v1/buildings/{building_id}/edits` | Correct walls, openings and rooms. All edits apply, or none does. | `EditsIn` | `BuildingDetail` |
| `GET /api/v1/buildings/{building_id}/height-suggestions` | Common values to start from. They count only after a person sends them back. |  | `HeightInput-Output` |
| `PUT /api/v1/buildings/{building_id}/heights` | Confirm floor heights, sills and heads. Saves a new version. | `HeightInput-Input` | `BuildingDetail` |
| `PUT /api/v1/buildings/{building_id}/site` | Set the building type and what is known about the site. Saves a new version. | `SiteIn` | `BuildingDetail` |
| `GET /api/v1/orientation/{building_id}` | North, front, and the evidence for them. |  | `OrientationOut` |
| `PATCH /api/v1/orientation/{building_id}/confirm` | Confirm north and the front, or say that north is not known. Saves a new version. | `OrientationConfirmation` | `BuildingDetail` |
| `POST /api/v1/buildings/{building_id}/approve` | Freeze this version. Design work always starts from an approved version. | `DecisionIn` | `BuildingDetail` |

## Concepts

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/concepts/generate` | Design exteriors for an approved building. Every design is checked before it is shown. | `ConceptsIn` | `JobOut` |
| `GET /api/v1/projects/{project_id}/concepts` | Newest first. |  | list of `ConceptOut` |
| `GET /api/v1/concepts/{concept_id}` | One design with its check report, assumptions and sources. |  | `ConceptDetail` |
| `POST /api/v1/concepts/{concept_id}/adaptability` | Run the independent check again and keep the report. |  | `GateReport` |
| `POST /api/v1/concepts/{concept_id}/approve` | Approve a design that passed the check. Every open assumption must be accepted by name. | `ApproveConcept` | `ConceptDetail` |
| `POST /api/v1/concepts/{concept_id}/reject` | Turn a design down. It stays in the history. | `DecisionIn` | `ConceptDetail` |

## 3d models

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/models/generate` | Build the 3D model of an approved design and measure it against the drawing. | `ModelIn` | `JobOut` |
| `GET /api/v1/projects/{project_id}/models` | Newest first. |  | list of `ModelOut` |
| `GET /api/v1/models/{model_id}` | One model: its parts, materials and validation reports. |  | `ModelDetail` |
| `GET /api/v1/models/{model_id}/glb` | The model file that was validated. |  | file |
| `POST /api/v1/models/{model_id}/validate` | Measure the stored file again and keep the report. |  | `ModelValidationReport` |
| `POST /api/v1/models/{model_id}/render` | Render views of a validated model. | `RenderIn` | `RenderOut` |
| `GET /api/v1/projects/{project_id}/renders` | Newest first. |  | list of `RenderOut` |
| `GET /api/v1/renders/{asset_id}/image` | One rendered image. |  | file |
| `POST /api/v1/models/{model_id}/export` | Start a package. Asking for it is the person's approval to release the model. | `ExportIn` | `ExportOut` |
| `GET /api/v1/projects/{project_id}/exports` | Newest first. |  | list of `ExportOut` |
| `GET /api/v1/exports/{export_id}/download` | The finished package as a ZIP file. |  | file |

## Revisions

| Request | What it does | Body | Answer |
|---|---|---|---|
| `POST /api/v1/revisions` | Ask for a change, in words, as structured edits, or both. Nothing changes until it is accepted. | `RevisionIn` | `RevisionOut` |
| `POST /api/v1/revisions/rollback` | Make a new version from an earlier one. The versions in between are kept. | `RollbackIn` | `RevisionOut` |
| `GET /api/v1/projects/{project_id}/revisions` | Newest first. |  | list of `RevisionOut` |
| `GET /api/v1/revisions/{revision_id}` | One change request: what was understood, what changed and what stayed the same. |  | `RevisionOut` |
| `POST /api/v1/revisions/{revision_id}/accept` | Approve the changed design and build its model. | `ApproveConcept` | `RevisionOut` |
| `POST /api/v1/revisions/{revision_id}/discard` | Drop the changed design. The current version stays. | `DecisionIn` | `RevisionOut` |

## Jobs

| Request | What it does | Body | Answer |
|---|---|---|---|
| `GET /api/v1/jobs/{job_id}` | Status, stages and open questions of one job. |  | `JobOut` |
| `GET /api/v1/projects/{project_id}/jobs` | Newest first. |  | list of `JobOut` |
| `POST /api/v1/jobs/{job_id}/retry` | Start the same work again as a new job. The old one stays in the history. |  | `JobOut` |

## System

| Request | What it does | Body | Answer |
|---|---|---|---|
| `GET /api/v1/system` | What this installation offers, readable without an account. |  | `SystemOut` |
| `GET /health/live` | The API process is up. Says nothing about the other parts. |  | object |
| `GET /health` | Every part the application needs, asked directly. |  | `HealthOut` |
