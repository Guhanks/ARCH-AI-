# Architecture

## Data flow

```mermaid
flowchart TD
    A[DXF or PDF] --> B[Primitives: lines, arcs, texts, dimensions]
    B --> C{{Person confirms layers, scale and views}}
    C --> D[UABM: walls, openings, rooms, floors]
    D --> E{{Person confirms geometry, north and heights}}
    E --> F[Exterior concept]
    F --> G[Gate 1: concept against UABM]
    G --> H{{Person accepts assumptions and approves}}
    H --> I[One closed solid per component, GLB file]
    I --> J[Gate 2: the file is measured against the UABM]
    J --> K[Renders, compared with the model outline]
    J --> L[Exports, each read back and compared]
    L --> M[ZIP with report and manifest]
```

The **UABM** (Unified Architectural Building Model, `shared/contracts/building.py`) is the only description of the
building that later stages use. A value that is not known is `null`, and every value says whether it was read,
derived or confirmed by a person.

## Containers

| Container | Contents |
|---|---|
| `api` | FastAPI. Answers requests; never does long work |
| `worker` | Celery with LangGraph workflows: reading, geometry, design, checks, exports |
| `worker-blender` | Blender as a Python module, alone in its image. Renders and `.blend` files |
| `frontend` | React app. In production it is static files behind nginx |
| `db` | PostgreSQL with PostGIS: all records, versions, audit log and paused workflows |
| `redis` | Job queue and sign-in limits |
| `storage` | SeaweedFS, S3-compatible: originals, models, images, packages |

A long job is a LangGraph workflow that saves its state after every stage. It can pause for a person for days, and
continues after a worker crash without repeating finished stages.

## Rules between the packages

`tests/unit/test_boundaries.py` reads every import and fails the build when one of these is broken:

- `adaptability_engine` imports only `shared`. `validation_engine` may also import `adaptability_engine`. Neither can reach the designer, the model builder
  or an AI library, so a checker cannot repeat the designer's mistake by sharing its code.
- `drawing_engine` and `architecture_engine` import only themselves and `shared`.
- `shared/contracts` needs no geometry library, so the Blender container can load it.

Other rules that tests hold in place:

- Gate 2 opens the exported GLB and measures its triangles. It does not trust the model builder's own record.
- A gate outcome depends only on the individual checks. The score is for information.
- An original file never changes, nor does an approved version. Every change makes a new version with a parent.
- An AI model can only fill in a small form that is checked again by our own schema. It has no way to set
  coordinates, remove an opening or approve anything.

More detail: [geometry](docs/architecture/geometry.md), [orientation](docs/architecture/orientation.md),
[adaptability](docs/architecture/adaptability.md), [rendering](docs/architecture/rendering.md),
[agents](docs/agents/README.md).

## Security

- Passwords are hashed with Argon2. Sign-in is limited to 10 attempts per address and account in 15 minutes.
- Every request for a project's data checks membership and role (owner, editor, viewer). Someone outside the project
  gets "not found", so they cannot learn that it exists.
- The type of an upload is decided from its content. Size, pages, pixels and block nesting are limited.
- Files are only reachable through the API, never through a storage address.
- Uploads are **not** scanned for viruses. Add a scanner before accepting files from people you do not know.

## Differences from the specification

| Specification | Here | Why |
|---|---|---|
| Blender builds the geometry | `manifold3d` and `shapely` build it (`geometry_engine/kernel`); Blender renders and writes `.blend` | Cutting an opening always leaves a closed solid, and it can be tested without Blender |
| MinIO-style storage | SeaweedFS | MinIO no longer publishes community images |
| COLLADA through Blender | `pycollada` | Blender removed COLLADA in version 5.0 |
| SketchUp through its Ruby API | OpenSKP writes the file; a Ruby extension checks it inside SketchUp | No SketchUp licence |
| `Makefile` | `Makefile` and `dev.ps1` | Windows has no `make` |

The folder tree of section 12 is kept, with these exceptions. Folders that would have held nothing were left out.

| In the specification | Where it is |
|---|---|
| `geometry_engine/blender/` | `geometry_engine/kernel/` (walls, slabs, openings, roofs, additions) |
| `drawing_engine/preprocessing/`, `ocr/` | Together with scans in `drawing_engine/ingestion/raster.py` |
| `drawing_engine/validation/` | Reported while reading and rebuilding: `drawing_engine/analysis.py`, `reconstruction/building.py` |
| `validation_engine/{topology,dimensions,openings,orientation,multifloor}/` | One rule per file in `adaptability_engine/rules/`, used by both gates |
| `validation_engine/reports/` | `export_engine/reports.py` |
| `ai_engine/prompts/` | Beside each agent: `ai_engine/agents/<name>/prompt.md` |
| `ai_engine/schemas/` | Beside each agent: `contract.py` |
| `ai_engine/memory/` | Workflow state in Postgres: `ai_engine/orchestrator/checkpoints.py` |
| `ai_engine/evaluation/` | `scripts/evaluate_benchmarks.py` |
| `workers/*_tasks.py` | One task runs every workflow (`ai_tasks.py`); rendering has its own (`rendering_tasks.py`) |
| `storage/` | The object store, not a folder in the repository |
| `frontend/src/modules/` | `frontend/src/screens/`, one file per screen |

## Licences

This matters if you sell the software or let others use it over a network. It is a summary, not legal advice.

| Part | Licence | Where it is used |
|---|---|---|
| PyMuPDF | AGPL-3.0, or a paid licence from Artifex | Only in `drawing_engine/ingestion/pdf.py`, and in tests |
| Blender (`bpy`) | GPL-3.0 | Only in the `worker-blender` image, reached through a queue and files |
| IfcOpenShell | LGPL-3.0 | IFC export |
| Textures, skies and plants from Poly Haven | CC0, no conditions | Models and renders, see [assets/README.md](assets/README.md) |

With PyMuPDF's free licence, offering this app over a network obliges you to offer its source code to the users.
