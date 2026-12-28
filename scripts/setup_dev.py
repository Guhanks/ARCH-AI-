"""Prepare the database and storage. Safe to run again at any time."""

from __future__ import annotations

from alembic import command
from alembic.config import Config

from backend.app.core.logging import configure, get_logger


def main() -> None:
    configure()
    log = get_logger("setup")
    command.upgrade(Config("alembic.ini"), "head")
    log.info("database ready")
    from ai_engine.orchestrator.checkpoints import setup

    from backend.app.services import storage

    setup()
    storage.ensure_bucket()
    log.info("storage ready")


if __name__ == "__main__":
    main()
