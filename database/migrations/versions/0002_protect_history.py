"""Protect originals, approved versions and records inside the database itself."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FROZEN = ("project_files", "approval_records", "audit_logs", "adaptability_reports", "compliance_reports")


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION aiea_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% rows cannot be changed or deleted', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
        END $$;

        CREATE FUNCTION aiea_keep_approved_building() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'building versions cannot be deleted' USING ERRCODE = 'restrict_violation';
            END IF;
            IF NEW.version <> OLD.version OR NEW.parent_version IS DISTINCT FROM OLD.parent_version
               OR (OLD.status <> 'DRAFT' AND (NEW.uabm <> OLD.uabm OR NEW.status = 'DRAFT')) THEN
                RAISE EXCEPTION 'an approved building version cannot be changed' USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN NEW;
        END $$;

        CREATE FUNCTION aiea_keep_approved_concept() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'concepts cannot be deleted' USING ERRCODE = 'restrict_violation';
            END IF;
            IF NEW.version <> OLD.version OR NEW.parent_id IS DISTINCT FROM OLD.parent_id
               OR (OLD.status = 'APPROVED' AND NEW.concept <> OLD.concept) THEN
                RAISE EXCEPTION 'an approved concept cannot be changed' USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN NEW;
        END $$;

        CREATE FUNCTION aiea_keep_model() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' OR NEW.manifest <> OLD.manifest OR NEW.artifact_path <> OLD.artifact_path
               OR NEW.checksum <> OLD.checksum OR NEW.version <> OLD.version OR NEW.concept_id <> OLD.concept_id THEN
                RAISE EXCEPTION 'a stored model cannot be changed' USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN NEW;
        END $$;

        CREATE TRIGGER keep_building BEFORE UPDATE OR DELETE ON building_versions
            FOR EACH ROW EXECUTE FUNCTION aiea_keep_approved_building();
        CREATE TRIGGER keep_concept BEFORE UPDATE OR DELETE ON design_concepts
            FOR EACH ROW EXECUTE FUNCTION aiea_keep_approved_concept();
        CREATE TRIGGER keep_model BEFORE UPDATE OR DELETE ON geometry_models
            FOR EACH ROW EXECUTE FUNCTION aiea_keep_model();
        """
    )
    for table in FROZEN:
        op.execute(
            f"CREATE TRIGGER frozen BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION aiea_frozen()"
        )


def downgrade() -> None:
    for table in FROZEN:
        op.execute(f"DROP TRIGGER frozen ON {table}")
    op.execute("DROP TRIGGER keep_building ON building_versions")
    op.execute("DROP TRIGGER keep_concept ON design_concepts")
    op.execute("DROP TRIGGER keep_model ON geometry_models")
    for name in ("aiea_frozen", "aiea_keep_approved_building", "aiea_keep_approved_concept", "aiea_keep_model"):
        op.execute(f"DROP FUNCTION {name}()")
