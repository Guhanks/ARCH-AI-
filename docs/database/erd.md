<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# Tables and how they refer to each other

```mermaid
erDiagram
    users ||--o{ projects : created_by
    projects ||--o{ approval_records : project_id
    users ||--o{ approval_records : reviewer
    users ||--o{ audit_logs : user_id
    projects ||--o{ audit_logs : project_id
    projects ||--o{ building_versions : project_id
    building_versions ||--o{ building_versions : parent_version
    users ||--o{ building_versions : created_by
    projects ||--o{ jobs : project_id
    users ||--o{ jobs : created_by
    projects ||--o{ project_files : project_id
    users ||--o{ project_files : uploaded_by
    projects ||--o{ project_members : project_id
    users ||--o{ project_members : user_id
    building_versions ||--o{ building_wings : building_version_id
    projects ||--o{ design_concepts : project_id
    building_versions ||--o{ design_concepts : building_version_id
    design_concepts ||--o{ design_concepts : parent_id
    users ||--o{ design_concepts : created_by
    projects ||--o{ drawings : project_id
    project_files ||--o{ drawings : file_id
    building_versions ||--o{ facade_segments : building_version_id
    building_versions ||--o{ floors : building_version_id
    building_versions ||--o{ orientation_records : building_version_id
    design_concepts ||--o{ adaptability_reports : concept_id
    design_concepts ||--o{ facade_components : concept_id
    projects ||--o{ geometry_models : project_id
    design_concepts ||--o{ geometry_models : concept_id
    users ||--o{ geometry_models : created_by
    design_concepts ||--o{ materials : concept_id
    projects ||--o{ revisions : project_id
    design_concepts ||--o{ revisions : parent_version
    design_concepts ||--o{ revisions : result_version
    users ||--o{ revisions : created_by
    floors ||--o{ rooms : floor_id
    floors ||--o{ walls : floor_id
    geometry_models ||--o{ compliance_reports : geometry_model_id
    projects ||--o{ exports : project_id
    geometry_models ||--o{ exports : geometry_model_id
    users ||--o{ exports : created_by
    geometry_models ||--o{ model_components : geometry_model_id
    walls ||--o{ openings : wall_id
    geometry_models ||--o{ render_jobs : geometry_model_id
    users ||--o{ render_jobs : created_by
    render_jobs ||--o{ render_assets : render_job_id
```
