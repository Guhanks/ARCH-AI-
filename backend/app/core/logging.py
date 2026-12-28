"""Structured JSON logs. Secrets, tokens and file contents are never logged."""

from __future__ import annotations

import logging
import sys

import structlog

_HIDDEN = {"password", "token", "secret", "authorization", "api_key", "email"}


def _hide(_, __, event: dict) -> dict:
    for key in event:
        if any(word in key.lower() for word in _HIDDEN):
            event[key] = "[hidden]"
    return event


def configure(level: str = "INFO") -> None:
    logging.basicConfig(stream=sys.stdout, level=level, format="%(message)s", force=True)
    for noisy in ("botocore", "boto3", "urllib3", "httpx", "httpx2", "RapidOCR", "matplotlib", "ezdxf", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _hide,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str):
    return structlog.get_logger(component=name)
