<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Data dictionary

27 tables. Migrations are in `database/migrations`.

## users

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `email` | VARCHAR(254) | unique |
| `name` | VARCHAR(120) |  |
| `password_hash` | VARCHAR(255) |  |
| `role` | VARCHAR(20) |  |
| `is_active` | BOOLEAN |  |
| `created_at` | DATETIME |  |

## projects

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `name` | VARCHAR(160) |  |
| `type` | VARCHAR(60) | may be empty |
| `status` | VARCHAR(30) |  |
| `allow_ai` | BOOLEAN |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `updated_at` | DATETIME |  |
| `created_at` | DATETIME |  |

## approval_records

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `entity_type` | VARCHAR(30) |  |
| `entity_id` | VARCHAR(36) |  |
| `reviewer` | VARCHAR(36) | refers to [users](#users) |
| `decision` | VARCHAR(20) |  |
| `note` | TEXT |  |
| `created_at` | DATETIME |  |

## audit_logs

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | key |
| `user_id` | VARCHAR(36) | may be empty, refers to [users](#users) |
| `project_id` | VARCHAR(36) | may be empty, refers to [projects](#projects) |
| `action` | VARCHAR(60) |  |
| `entity_type` | VARCHAR(30) | may be empty |
| `entity_id` | VARCHAR(36) | may be empty |
| `detail` | JSONB |  |
| `timestamp` | DATETIME |  |

## building_versions

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `version` | INTEGER |  |
| `parent_version` | VARCHAR(36) | may be empty, refers to [building_versions](#building_versions) |
| `status` | VARCHAR(20) |  |
| `reason` | TEXT |  |
| `uabm` | JSONB |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `updated_at` | DATETIME |  |
| `created_at` | DATETIME |  |

## jobs

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `workflow` | VARCHAR(30) |  |
| `subject_id` | VARCHAR(36) | may be empty |
| `status` | VARCHAR(20) |  |
| `current_agent` | VARCHAR(60) | may be empty |
| `waiting_for` | VARCHAR(60) | may be empty |
| `completed_stages` | JSONB |  |
| `pending_stages` | JSONB |  |
| `issues` | JSONB |  |
| `trace` | JSONB |  |
| `request` | JSONB |  |
| `error` | TEXT | may be empty |
| `attempts` | INTEGER |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `updated_at` | DATETIME |  |
| `created_at` | DATETIME |  |

## project_files

An uploaded original. Never changed after upload.

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `path` | VARCHAR(300) |  |
| `file_name` | VARCHAR(255) |  |
| `file_type` | VARCHAR(20) |  |
| `checksum` | VARCHAR(64) |  |
| `size` | INTEGER |  |
| `uploaded_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## project_members

| Column | Type | Notes |
|---|---|---|
| `project_id` | VARCHAR(36) | key, refers to [projects](#projects) |
| `user_id` | VARCHAR(36) | key, refers to [users](#users) |
| `role` | VARCHAR(20) |  |

## building_wings

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `building_version_id` | VARCHAR(36) | refers to [building_versions](#building_versions) |
| `floor_object_id` | VARCHAR(60) |  |
| `geometry` | geometry(POLYGON,0) |  |

## design_concepts

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `building_version_id` | VARCHAR(36) | refers to [building_versions](#building_versions) |
| `parent_id` | VARCHAR(36) | may be empty, refers to [design_concepts](#design_concepts) |
| `version` | INTEGER |  |
| `name` | VARCHAR(160) |  |
| `style` | VARCHAR(30) |  |
| `status` | VARCHAR(20) |  |
| `outcome` | VARCHAR(30) | may be empty |
| `generator` | VARCHAR(20) |  |
| `generator_model` | VARCHAR(80) | may be empty |
| `prompt_version` | VARCHAR(40) | may be empty |
| `concept` | JSONB |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## drawings

One drawing to read: a DXF file, an image, or one page of a PDF.

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `file_id` | VARCHAR(36) | refers to [project_files](#project_files) |
| `page` | INTEGER |  |
| `title` | VARCHAR(255) |  |
| `drawing_type` | VARCHAR(30) | may be empty |
| `scale` | FLOAT | may be empty |
| `scale_status` | VARCHAR(20) | may be empty |
| `units` | VARCHAR(30) | may be empty |
| `status` | VARCHAR(30) |  |
| `included` | BOOLEAN |  |
| `error` | TEXT | may be empty |
| `primitives_path` | VARCHAR(300) | may be empty |
| `preview_path` | VARCHAR(300) | may be empty |
| `analysis` | JSONB | may be empty |
| `confirmation` | JSONB | may be empty |
| `created_at` | DATETIME |  |

## facade_segments

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `building_version_id` | VARCHAR(36) | refers to [building_versions](#building_versions) |
| `object_id` | VARCHAR(60) |  |
| `side` | VARCHAR(20) | may be empty |
| `orientation` | VARCHAR(4) | may be empty |
| `outward_angle` | FLOAT |  |
| `geometry` | geometry(LINESTRING,0) |  |

## floors

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `building_version_id` | VARCHAR(36) | refers to [building_versions](#building_versions) |
| `object_id` | VARCHAR(60) |  |
| `name` | VARCHAR(60) |  |
| `floor_level` | INTEGER |  |
| `elevation` | FLOAT | may be empty |
| `geometry` | geometry(MULTIPOLYGON,0) | may be empty |

## orientation_records

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `building_version_id` | VARCHAR(36) | refers to [building_versions](#building_versions) |
| `north_angle` | FLOAT | may be empty |
| `front_direction` | FLOAT | may be empty |
| `source` | VARCHAR(120) | may be empty |
| `status` | VARCHAR(20) |  |
| `front_status` | VARCHAR(20) |  |
| `created_at` | DATETIME |  |

## adaptability_reports

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `concept_id` | VARCHAR(36) | refers to [design_concepts](#design_concepts) |
| `status` | VARCHAR(30) |  |
| `score` | FLOAT |  |
| `findings` | JSONB |  |
| `created_at` | DATETIME |  |

## facade_components

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `concept_id` | VARCHAR(36) | refers to [design_concepts](#design_concepts) |
| `object_id` | VARCHAR(80) |  |
| `component_type` | VARCHAR(30) |  |
| `source_id` | VARCHAR(80) |  |
| `geometry_spec` | JSONB |  |

## geometry_models

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `concept_id` | VARCHAR(36) | refers to [design_concepts](#design_concepts) |
| `version` | INTEGER |  |
| `status` | VARCHAR(20) |  |
| `artifact_path` | VARCHAR(300) |  |
| `checksum` | VARCHAR(64) |  |
| `manifest` | JSONB |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## materials

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `concept_id` | VARCHAR(36) | refers to [design_concepts](#design_concepts) |
| `object_id` | VARCHAR(60) |  |
| `name` | VARCHAR(120) |  |
| `properties` | JSONB |  |

## revisions

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `parent_version` | VARCHAR(36) | refers to [design_concepts](#design_concepts) |
| `result_version` | VARCHAR(36) | may be empty, refers to [design_concepts](#design_concepts) |
| `kind` | VARCHAR(20) |  |
| `change_request` | TEXT |  |
| `plan` | JSONB | may be empty |
| `impact` | JSONB | may be empty |
| `status` | VARCHAR(20) |  |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## rooms

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `floor_id` | VARCHAR(36) | refers to [floors](#floors) |
| `object_id` | VARCHAR(60) |  |
| `label` | VARCHAR(120) | may be empty |
| `room_type` | VARCHAR(60) | may be empty |
| `area` | FLOAT |  |
| `geometry` | geometry(POLYGON,0) |  |

## walls

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `floor_id` | VARCHAR(36) | refers to [floors](#floors) |
| `object_id` | VARCHAR(60) |  |
| `type` | VARCHAR(20) |  |
| `thickness` | FLOAT |  |
| `origin_type` | VARCHAR(20) |  |
| `confidence` | FLOAT | may be empty |
| `geometry` | geometry(LINESTRING,0) |  |

## compliance_reports

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `geometry_model_id` | VARCHAR(36) | refers to [geometry_models](#geometry_models) |
| `status` | VARCHAR(30) |  |
| `findings` | JSONB |  |
| `created_at` | DATETIME |  |

## exports

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `project_id` | VARCHAR(36) | refers to [projects](#projects) |
| `geometry_model_id` | VARCHAR(36) | refers to [geometry_models](#geometry_models) |
| `status` | VARCHAR(20) |  |
| `formats` | JSONB |  |
| `path` | VARCHAR(300) | may be empty |
| `size` | INTEGER | may be empty |
| `checksum` | VARCHAR(64) | may be empty |
| `manifest` | JSONB | may be empty |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## model_components

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `geometry_model_id` | VARCHAR(36) | refers to [geometry_models](#geometry_models) |
| `object_id` | VARCHAR(80) |  |
| `source_id` | VARCHAR(80) | may be empty |
| `component_type` | VARCHAR(30) |  |
| `origin_type` | VARCHAR(20) |  |
| `material_id` | VARCHAR(60) |  |
| `geometry_hash` | VARCHAR(64) |  |

## openings

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `wall_id` | VARCHAR(36) | refers to [walls](#walls) |
| `object_id` | VARCHAR(60) |  |
| `type` | VARCHAR(20) |  |
| `tag` | VARCHAR(20) | may be empty |
| `width` | FLOAT |  |
| `sill` | FLOAT | may be empty |
| `head` | FLOAT | may be empty |
| `geometry` | geometry(POINT,0) |  |

## render_jobs

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `geometry_model_id` | VARCHAR(36) | refers to [geometry_models](#geometry_models) |
| `status` | VARCHAR(20) |  |
| `request` | JSONB |  |
| `result` | JSONB | may be empty |
| `created_by` | VARCHAR(36) | refers to [users](#users) |
| `created_at` | DATETIME |  |

## render_assets

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(36) | key |
| `render_job_id` | VARCHAR(36) | refers to [render_jobs](#render_jobs) |
| `path` | VARCHAR(300) |  |
| `view_type` | VARCHAR(30) |  |
| `width` | INTEGER |  |
| `height` | INTEGER |  |
