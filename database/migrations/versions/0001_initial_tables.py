"""initial tables"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS postgis')
    op.create_table('users',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_index(op.f('ix_users_created_at'), 'users', ['created_at'], unique=False)
    op.create_table('projects',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('type', sa.String(length=60), nullable=True),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('allow_ai', sa.Boolean(), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_projects_created_by'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_projects'))
    )
    op.create_index(op.f('ix_projects_created_at'), 'projects', ['created_at'], unique=False)
    op.create_index(op.f('ix_projects_created_by'), 'projects', ['created_by'], unique=False)
    op.create_table('approval_records',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('entity_type', sa.String(length=30), nullable=False),
    sa.Column('entity_id', sa.String(length=36), nullable=False),
    sa.Column('reviewer', sa.String(length=36), nullable=False),
    sa.Column('decision', sa.String(length=20), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_approval_records_project_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reviewer'], ['users.id'], name=op.f('fk_approval_records_reviewer'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approval_records'))
    )
    op.create_index(op.f('ix_approval_records_created_at'), 'approval_records', ['created_at'], unique=False)
    op.create_index(op.f('ix_approval_records_entity_id'), 'approval_records', ['entity_id'], unique=False)
    op.create_index(op.f('ix_approval_records_project_id'), 'approval_records', ['project_id'], unique=False)
    op.create_index(op.f('ix_approval_records_reviewer'), 'approval_records', ['reviewer'], unique=False)
    op.create_table('audit_logs',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=True),
    sa.Column('project_id', sa.String(length=36), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('entity_type', sa.String(length=30), nullable=True),
    sa.Column('entity_id', sa.String(length=36), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_audit_logs_project_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_audit_logs_user_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    op.create_index(op.f('ix_audit_logs_project_id'), 'audit_logs', ['project_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_timestamp'), 'audit_logs', ['timestamp'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_table('building_versions',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('parent_version', sa.String(length=36), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('uabm', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_building_versions_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['parent_version'], ['building_versions.id'], name=op.f('fk_building_versions_parent_version'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_building_versions_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_building_versions')),
    sa.UniqueConstraint('project_id', 'version', name=op.f('uq_building_versions_project_id'))
    )
    op.create_index(op.f('ix_building_versions_created_at'), 'building_versions', ['created_at'], unique=False)
    op.create_index(op.f('ix_building_versions_created_by'), 'building_versions', ['created_by'], unique=False)
    op.create_index(op.f('ix_building_versions_parent_version'), 'building_versions', ['parent_version'], unique=False)
    op.create_index(op.f('ix_building_versions_project_id'), 'building_versions', ['project_id'], unique=False)
    op.create_table('jobs',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('workflow', sa.String(length=30), nullable=False),
    sa.Column('subject_id', sa.String(length=36), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('current_agent', sa.String(length=60), nullable=True),
    sa.Column('waiting_for', sa.String(length=60), nullable=True),
    sa.Column('completed_stages', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('pending_stages', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('issues', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('trace', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('request', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_jobs_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_jobs_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_jobs'))
    )
    op.create_index(op.f('ix_jobs_created_at'), 'jobs', ['created_at'], unique=False)
    op.create_index(op.f('ix_jobs_created_by'), 'jobs', ['created_by'], unique=False)
    op.create_index(op.f('ix_jobs_project_id'), 'jobs', ['project_id'], unique=False)
    op.create_index(op.f('ix_jobs_status'), 'jobs', ['status'], unique=False)
    op.create_index(op.f('ix_jobs_subject_id'), 'jobs', ['subject_id'], unique=False)
    op.create_table('project_files',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('path', sa.String(length=300), nullable=False),
    sa.Column('file_name', sa.String(length=255), nullable=False),
    sa.Column('file_type', sa.String(length=20), nullable=False),
    sa.Column('checksum', sa.String(length=64), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.Column('uploaded_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_project_files_project_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name=op.f('fk_project_files_uploaded_by'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_project_files'))
    )
    op.create_index(op.f('ix_project_files_created_at'), 'project_files', ['created_at'], unique=False)
    op.create_index(op.f('ix_project_files_project_id'), 'project_files', ['project_id'], unique=False)
    op.create_index(op.f('ix_project_files_uploaded_by'), 'project_files', ['uploaded_by'], unique=False)
    op.create_table('project_members',
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_project_members_project_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_project_members_user_id')),
    sa.PrimaryKeyConstraint('project_id', 'user_id', name=op.f('pk_project_members'))
    )
    op.create_index(op.f('ix_project_members_user_id'), 'project_members', ['user_id'], unique=False)
    op.create_geospatial_table('building_wings',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('building_version_id', sa.String(length=36), nullable=False),
    sa.Column('floor_object_id', sa.String(length=60), nullable=False),
    sa.Column('geometry', Geometry(geometry_type='POLYGON', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.ForeignKeyConstraint(['building_version_id'], ['building_versions.id'], name=op.f('fk_building_wings_building_version_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_building_wings'))
    )
    op.create_geospatial_index('idx_building_wings_geometry', 'building_wings', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_building_wings_building_version_id'), 'building_wings', ['building_version_id'], unique=False)
    op.create_table('design_concepts',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('building_version_id', sa.String(length=36), nullable=False),
    sa.Column('parent_id', sa.String(length=36), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('style', sa.String(length=30), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('outcome', sa.String(length=30), nullable=True),
    sa.Column('generator', sa.String(length=20), nullable=False),
    sa.Column('generator_model', sa.String(length=80), nullable=True),
    sa.Column('prompt_version', sa.String(length=40), nullable=True),
    sa.Column('concept', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['building_version_id'], ['building_versions.id'], name=op.f('fk_design_concepts_building_version_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_design_concepts_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['parent_id'], ['design_concepts.id'], name=op.f('fk_design_concepts_parent_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_design_concepts_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_design_concepts')),
    sa.UniqueConstraint('project_id', 'version', name=op.f('uq_design_concepts_project_id'))
    )
    op.create_index(op.f('ix_design_concepts_building_version_id'), 'design_concepts', ['building_version_id'], unique=False)
    op.create_index(op.f('ix_design_concepts_created_at'), 'design_concepts', ['created_at'], unique=False)
    op.create_index(op.f('ix_design_concepts_created_by'), 'design_concepts', ['created_by'], unique=False)
    op.create_index(op.f('ix_design_concepts_parent_id'), 'design_concepts', ['parent_id'], unique=False)
    op.create_index(op.f('ix_design_concepts_project_id'), 'design_concepts', ['project_id'], unique=False)
    op.create_table('drawings',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('file_id', sa.String(length=36), nullable=False),
    sa.Column('page', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('drawing_type', sa.String(length=30), nullable=True),
    sa.Column('scale', sa.Float(), nullable=True),
    sa.Column('scale_status', sa.String(length=20), nullable=True),
    sa.Column('units', sa.String(length=30), nullable=True),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('included', sa.Boolean(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('primitives_path', sa.String(length=300), nullable=True),
    sa.Column('preview_path', sa.String(length=300), nullable=True),
    sa.Column('analysis', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('confirmation', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['file_id'], ['project_files.id'], name=op.f('fk_drawings_file_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_drawings_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_drawings'))
    )
    op.create_index(op.f('ix_drawings_created_at'), 'drawings', ['created_at'], unique=False)
    op.create_index(op.f('ix_drawings_file_id'), 'drawings', ['file_id'], unique=False)
    op.create_index(op.f('ix_drawings_project_id'), 'drawings', ['project_id'], unique=False)
    op.create_geospatial_table('facade_segments',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('building_version_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('side', sa.String(length=20), nullable=True),
    sa.Column('orientation', sa.String(length=4), nullable=True),
    sa.Column('outward_angle', sa.Float(), nullable=False),
    sa.Column('geometry', Geometry(geometry_type='LINESTRING', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.ForeignKeyConstraint(['building_version_id'], ['building_versions.id'], name=op.f('fk_facade_segments_building_version_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_facade_segments'))
    )
    op.create_geospatial_index('idx_facade_segments_geometry', 'facade_segments', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_facade_segments_building_version_id'), 'facade_segments', ['building_version_id'], unique=False)
    op.create_geospatial_table('floors',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('building_version_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('floor_level', sa.Integer(), nullable=False),
    sa.Column('elevation', sa.Float(), nullable=True),
    sa.Column('geometry', Geometry(geometry_type='MULTIPOLYGON', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.ForeignKeyConstraint(['building_version_id'], ['building_versions.id'], name=op.f('fk_floors_building_version_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_floors'))
    )
    op.create_geospatial_index('idx_floors_geometry', 'floors', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_floors_building_version_id'), 'floors', ['building_version_id'], unique=False)
    op.create_table('orientation_records',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('building_version_id', sa.String(length=36), nullable=False),
    sa.Column('north_angle', sa.Float(), nullable=True),
    sa.Column('front_direction', sa.Float(), nullable=True),
    sa.Column('source', sa.String(length=120), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('front_status', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['building_version_id'], ['building_versions.id'], name=op.f('fk_orientation_records_building_version_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_orientation_records'))
    )
    op.create_index(op.f('ix_orientation_records_building_version_id'), 'orientation_records', ['building_version_id'], unique=False)
    op.create_index(op.f('ix_orientation_records_created_at'), 'orientation_records', ['created_at'], unique=False)
    op.create_table('adaptability_reports',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('concept_id', sa.String(length=36), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('score', sa.Float(), nullable=False),
    sa.Column('findings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['concept_id'], ['design_concepts.id'], name=op.f('fk_adaptability_reports_concept_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_adaptability_reports'))
    )
    op.create_index(op.f('ix_adaptability_reports_concept_id'), 'adaptability_reports', ['concept_id'], unique=False)
    op.create_index(op.f('ix_adaptability_reports_created_at'), 'adaptability_reports', ['created_at'], unique=False)
    op.create_table('facade_components',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('concept_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=80), nullable=False),
    sa.Column('component_type', sa.String(length=30), nullable=False),
    sa.Column('source_id', sa.String(length=80), nullable=False),
    sa.Column('geometry_spec', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['concept_id'], ['design_concepts.id'], name=op.f('fk_facade_components_concept_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_facade_components'))
    )
    op.create_index(op.f('ix_facade_components_concept_id'), 'facade_components', ['concept_id'], unique=False)
    op.create_table('geometry_models',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('concept_id', sa.String(length=36), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('artifact_path', sa.String(length=300), nullable=False),
    sa.Column('checksum', sa.String(length=64), nullable=False),
    sa.Column('manifest', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['concept_id'], ['design_concepts.id'], name=op.f('fk_geometry_models_concept_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_geometry_models_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_geometry_models_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_geometry_models')),
    sa.UniqueConstraint('project_id', 'version', name=op.f('uq_geometry_models_project_id'))
    )
    op.create_index(op.f('ix_geometry_models_concept_id'), 'geometry_models', ['concept_id'], unique=False)
    op.create_index(op.f('ix_geometry_models_created_at'), 'geometry_models', ['created_at'], unique=False)
    op.create_index(op.f('ix_geometry_models_created_by'), 'geometry_models', ['created_by'], unique=False)
    op.create_index(op.f('ix_geometry_models_project_id'), 'geometry_models', ['project_id'], unique=False)
    op.create_table('materials',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('concept_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('properties', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['concept_id'], ['design_concepts.id'], name=op.f('fk_materials_concept_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_materials'))
    )
    op.create_index(op.f('ix_materials_concept_id'), 'materials', ['concept_id'], unique=False)
    op.create_table('revisions',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('parent_version', sa.String(length=36), nullable=False),
    sa.Column('result_version', sa.String(length=36), nullable=True),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('change_request', sa.Text(), nullable=False),
    sa.Column('plan', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('impact', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_revisions_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['parent_version'], ['design_concepts.id'], name=op.f('fk_revisions_parent_version'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_revisions_project_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['result_version'], ['design_concepts.id'], name=op.f('fk_revisions_result_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_revisions'))
    )
    op.create_index(op.f('ix_revisions_created_at'), 'revisions', ['created_at'], unique=False)
    op.create_index(op.f('ix_revisions_created_by'), 'revisions', ['created_by'], unique=False)
    op.create_index(op.f('ix_revisions_parent_version'), 'revisions', ['parent_version'], unique=False)
    op.create_index(op.f('ix_revisions_project_id'), 'revisions', ['project_id'], unique=False)
    op.create_index(op.f('ix_revisions_result_version'), 'revisions', ['result_version'], unique=False)
    op.create_geospatial_table('rooms',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('floor_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('label', sa.String(length=120), nullable=True),
    sa.Column('room_type', sa.String(length=60), nullable=True),
    sa.Column('area', sa.Float(), nullable=False),
    sa.Column('geometry', Geometry(geometry_type='POLYGON', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.ForeignKeyConstraint(['floor_id'], ['floors.id'], name=op.f('fk_rooms_floor_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rooms'))
    )
    op.create_geospatial_index('idx_rooms_geometry', 'rooms', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_rooms_floor_id'), 'rooms', ['floor_id'], unique=False)
    op.create_geospatial_table('walls',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('floor_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('thickness', sa.Float(), nullable=False),
    sa.Column('origin_type', sa.String(length=20), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=True),
    sa.Column('geometry', Geometry(geometry_type='LINESTRING', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.ForeignKeyConstraint(['floor_id'], ['floors.id'], name=op.f('fk_walls_floor_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_walls'))
    )
    op.create_geospatial_index('idx_walls_geometry', 'walls', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_walls_floor_id'), 'walls', ['floor_id'], unique=False)
    op.create_table('compliance_reports',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('geometry_model_id', sa.String(length=36), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('findings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['geometry_model_id'], ['geometry_models.id'], name=op.f('fk_compliance_reports_geometry_model_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_compliance_reports'))
    )
    op.create_index(op.f('ix_compliance_reports_created_at'), 'compliance_reports', ['created_at'], unique=False)
    op.create_index(op.f('ix_compliance_reports_geometry_model_id'), 'compliance_reports', ['geometry_model_id'], unique=False)
    op.create_table('exports',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('project_id', sa.String(length=36), nullable=False),
    sa.Column('geometry_model_id', sa.String(length=36), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('formats', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('path', sa.String(length=300), nullable=True),
    sa.Column('size', sa.Integer(), nullable=True),
    sa.Column('checksum', sa.String(length=64), nullable=True),
    sa.Column('manifest', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_exports_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['geometry_model_id'], ['geometry_models.id'], name=op.f('fk_exports_geometry_model_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name=op.f('fk_exports_project_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exports'))
    )
    op.create_index(op.f('ix_exports_created_at'), 'exports', ['created_at'], unique=False)
    op.create_index(op.f('ix_exports_created_by'), 'exports', ['created_by'], unique=False)
    op.create_index(op.f('ix_exports_geometry_model_id'), 'exports', ['geometry_model_id'], unique=False)
    op.create_index(op.f('ix_exports_project_id'), 'exports', ['project_id'], unique=False)
    op.create_table('model_components',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('geometry_model_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=80), nullable=False),
    sa.Column('source_id', sa.String(length=80), nullable=True),
    sa.Column('component_type', sa.String(length=30), nullable=False),
    sa.Column('origin_type', sa.String(length=20), nullable=False),
    sa.Column('material_id', sa.String(length=60), nullable=False),
    sa.Column('geometry_hash', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['geometry_model_id'], ['geometry_models.id'], name=op.f('fk_model_components_geometry_model_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_model_components'))
    )
    op.create_index(op.f('ix_model_components_geometry_model_id'), 'model_components', ['geometry_model_id'], unique=False)
    op.create_geospatial_table('openings',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('wall_id', sa.String(length=36), nullable=False),
    sa.Column('object_id', sa.String(length=60), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('tag', sa.String(length=20), nullable=True),
    sa.Column('width', sa.Float(), nullable=False),
    sa.Column('sill', sa.Float(), nullable=True),
    sa.Column('head', sa.Float(), nullable=True),
    sa.Column('geometry', Geometry(geometry_type='POINT', srid=0, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.ForeignKeyConstraint(['wall_id'], ['walls.id'], name=op.f('fk_openings_wall_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_openings'))
    )
    op.create_geospatial_index('idx_openings_geometry', 'openings', ['geometry'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_openings_wall_id'), 'openings', ['wall_id'], unique=False)
    op.create_table('render_jobs',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('geometry_model_id', sa.String(length=36), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('request', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_by', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_render_jobs_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['geometry_model_id'], ['geometry_models.id'], name=op.f('fk_render_jobs_geometry_model_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_render_jobs'))
    )
    op.create_index(op.f('ix_render_jobs_created_at'), 'render_jobs', ['created_at'], unique=False)
    op.create_index(op.f('ix_render_jobs_created_by'), 'render_jobs', ['created_by'], unique=False)
    op.create_index(op.f('ix_render_jobs_geometry_model_id'), 'render_jobs', ['geometry_model_id'], unique=False)
    op.create_table('render_assets',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('render_job_id', sa.String(length=36), nullable=False),
    sa.Column('path', sa.String(length=300), nullable=False),
    sa.Column('view_type', sa.String(length=30), nullable=False),
    sa.Column('width', sa.Integer(), nullable=False),
    sa.Column('height', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['render_job_id'], ['render_jobs.id'], name=op.f('fk_render_assets_render_job_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_render_assets'))
    )
    op.create_index(op.f('ix_render_assets_render_job_id'), 'render_assets', ['render_job_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_render_assets_render_job_id'), table_name='render_assets')
    op.drop_table('render_assets')
    op.drop_index(op.f('ix_render_jobs_geometry_model_id'), table_name='render_jobs')
    op.drop_index(op.f('ix_render_jobs_created_by'), table_name='render_jobs')
    op.drop_index(op.f('ix_render_jobs_created_at'), table_name='render_jobs')
    op.drop_table('render_jobs')
    op.drop_index(op.f('ix_openings_wall_id'), table_name='openings')
    op.drop_geospatial_index('idx_openings_geometry', table_name='openings', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('openings')
    op.drop_index(op.f('ix_model_components_geometry_model_id'), table_name='model_components')
    op.drop_table('model_components')
    op.drop_index(op.f('ix_exports_project_id'), table_name='exports')
    op.drop_index(op.f('ix_exports_geometry_model_id'), table_name='exports')
    op.drop_index(op.f('ix_exports_created_by'), table_name='exports')
    op.drop_index(op.f('ix_exports_created_at'), table_name='exports')
    op.drop_table('exports')
    op.drop_index(op.f('ix_compliance_reports_geometry_model_id'), table_name='compliance_reports')
    op.drop_index(op.f('ix_compliance_reports_created_at'), table_name='compliance_reports')
    op.drop_table('compliance_reports')
    op.drop_index(op.f('ix_walls_floor_id'), table_name='walls')
    op.drop_geospatial_index('idx_walls_geometry', table_name='walls', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('walls')
    op.drop_index(op.f('ix_rooms_floor_id'), table_name='rooms')
    op.drop_geospatial_index('idx_rooms_geometry', table_name='rooms', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('rooms')
    op.drop_index(op.f('ix_revisions_result_version'), table_name='revisions')
    op.drop_index(op.f('ix_revisions_project_id'), table_name='revisions')
    op.drop_index(op.f('ix_revisions_parent_version'), table_name='revisions')
    op.drop_index(op.f('ix_revisions_created_by'), table_name='revisions')
    op.drop_index(op.f('ix_revisions_created_at'), table_name='revisions')
    op.drop_table('revisions')
    op.drop_index(op.f('ix_materials_concept_id'), table_name='materials')
    op.drop_table('materials')
    op.drop_index(op.f('ix_geometry_models_project_id'), table_name='geometry_models')
    op.drop_index(op.f('ix_geometry_models_created_by'), table_name='geometry_models')
    op.drop_index(op.f('ix_geometry_models_created_at'), table_name='geometry_models')
    op.drop_index(op.f('ix_geometry_models_concept_id'), table_name='geometry_models')
    op.drop_table('geometry_models')
    op.drop_index(op.f('ix_facade_components_concept_id'), table_name='facade_components')
    op.drop_table('facade_components')
    op.drop_index(op.f('ix_adaptability_reports_created_at'), table_name='adaptability_reports')
    op.drop_index(op.f('ix_adaptability_reports_concept_id'), table_name='adaptability_reports')
    op.drop_table('adaptability_reports')
    op.drop_index(op.f('ix_orientation_records_created_at'), table_name='orientation_records')
    op.drop_index(op.f('ix_orientation_records_building_version_id'), table_name='orientation_records')
    op.drop_table('orientation_records')
    op.drop_index(op.f('ix_floors_building_version_id'), table_name='floors')
    op.drop_geospatial_index('idx_floors_geometry', table_name='floors', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('floors')
    op.drop_index(op.f('ix_facade_segments_building_version_id'), table_name='facade_segments')
    op.drop_geospatial_index('idx_facade_segments_geometry', table_name='facade_segments', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('facade_segments')
    op.drop_index(op.f('ix_drawings_project_id'), table_name='drawings')
    op.drop_index(op.f('ix_drawings_file_id'), table_name='drawings')
    op.drop_index(op.f('ix_drawings_created_at'), table_name='drawings')
    op.drop_table('drawings')
    op.drop_index(op.f('ix_design_concepts_project_id'), table_name='design_concepts')
    op.drop_index(op.f('ix_design_concepts_parent_id'), table_name='design_concepts')
    op.drop_index(op.f('ix_design_concepts_created_by'), table_name='design_concepts')
    op.drop_index(op.f('ix_design_concepts_created_at'), table_name='design_concepts')
    op.drop_index(op.f('ix_design_concepts_building_version_id'), table_name='design_concepts')
    op.drop_table('design_concepts')
    op.drop_index(op.f('ix_building_wings_building_version_id'), table_name='building_wings')
    op.drop_geospatial_index('idx_building_wings_geometry', table_name='building_wings', postgresql_using='gist', column_name='geometry')
    op.drop_geospatial_table('building_wings')
    op.drop_index(op.f('ix_project_members_user_id'), table_name='project_members')
    op.drop_table('project_members')
    op.drop_index(op.f('ix_project_files_uploaded_by'), table_name='project_files')
    op.drop_index(op.f('ix_project_files_project_id'), table_name='project_files')
    op.drop_index(op.f('ix_project_files_created_at'), table_name='project_files')
    op.drop_table('project_files')
    op.drop_index(op.f('ix_jobs_subject_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_status'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_project_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_created_by'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_created_at'), table_name='jobs')
    op.drop_table('jobs')
    op.drop_index(op.f('ix_building_versions_project_id'), table_name='building_versions')
    op.drop_index(op.f('ix_building_versions_parent_version'), table_name='building_versions')
    op.drop_index(op.f('ix_building_versions_created_by'), table_name='building_versions')
    op.drop_index(op.f('ix_building_versions_created_at'), table_name='building_versions')
    op.drop_table('building_versions')
    op.drop_index(op.f('ix_audit_logs_user_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_timestamp'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_project_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index(op.f('ix_approval_records_reviewer'), table_name='approval_records')
    op.drop_index(op.f('ix_approval_records_project_id'), table_name='approval_records')
    op.drop_index(op.f('ix_approval_records_entity_id'), table_name='approval_records')
    op.drop_index(op.f('ix_approval_records_created_at'), table_name='approval_records')
    op.drop_table('approval_records')
    op.drop_index(op.f('ix_projects_created_by'), table_name='projects')
    op.drop_index(op.f('ix_projects_created_at'), table_name='projects')
    op.drop_table('projects')
    op.drop_index(op.f('ix_users_created_at'), table_name='users')
    op.drop_table('users')
