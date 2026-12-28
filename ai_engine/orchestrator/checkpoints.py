"""Workflow state is saved in Postgres after every stage, so work can stop and resume."""

from __future__ import annotations

from functools import lru_cache

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.app.core.config import get_settings


@lru_cache
def saver() -> PostgresSaver:
    address = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
    pool = ConnectionPool(
        address, min_size=0, max_size=4, open=True, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    )
    # State holds plain JSON values only, so nothing executable is ever loaded back.
    return PostgresSaver(pool, serde=JsonPlusSerializer(pickle_fallback=False))


def setup() -> None:
    saver().setup()
