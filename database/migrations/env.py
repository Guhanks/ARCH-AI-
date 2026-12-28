"""Alembic environment. The address comes from DATABASE_URL, never from a file."""

from alembic import context
from geoalchemy2 import Geometry, alembic_helpers

from backend.app.database import engine
from backend.app.models import Base


def include_object(obj, name, type_, reflected, compare_to):
    # PostGIS and the workflow checkpoints keep tables here too. Only ours are managed.
    if type_ == "table" and name not in Base.metadata.tables:
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def compare_type(context_, column, model_column, found, wanted):
    # PostGIS reports "no reference system" differently from how it is declared.
    return found.geometry_type != wanted.geometry_type if isinstance(wanted, Geometry) else None


with engine().connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_object=include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
        compare_type=compare_type,
    )
    with context.begin_transaction():
        context.run_migrations()
