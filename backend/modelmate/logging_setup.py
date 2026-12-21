"""Structured logging configuration (structlog over stdlib)."""

from __future__ import annotations

import logging
import sys

import structlog


def configure_logging(level: str = "INFO", json: bool = False) -> None:
    logging.basicConfig(stream=sys.stdout, level=level.upper(), format="%(message)s")
    processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _redact_secrets,
    ]
    processors.append(structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer())
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        cache_logger_on_first_use=True,
    )


_SECRET_KEYS = ("api_key", "authorization", "token", "secret", "password")


def _redact_secrets(_logger, _method, event_dict: dict) -> dict:
    """Never let anything that looks like a credential reach the logs."""
    for key in list(event_dict):
        if any(s in key.lower() for s in _SECRET_KEYS):
            event_dict[key] = "***redacted***"
    return event_dict


def get_logger(name: str | None = None):
    return structlog.get_logger(name)
