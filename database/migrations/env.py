"""Alembic environment. The address comes from DATABASE_URL, never from a file."""

from alembic import context
from geoalchemy2 import alembic_helpers

from backend.app.database import engine
from backend.app.models import Base

EXTENSION_TABLES = {"spatial_ref_sys", "checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table" and (name in EXTENSION_TABLES or obj.schema in ("tiger", "topology")):
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


with engine().connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_object=include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
