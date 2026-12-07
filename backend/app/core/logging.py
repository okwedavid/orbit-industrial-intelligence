from __future__ import annotations

import logging
import sys

import structlog

from app.core.config import settings


def configure_logging() -> None:
    logging.basicConfig(stream=sys.stdout, level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            _redact,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, settings.log_level.upper(), logging.INFO)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


SECRET_KEYS = {"password", "password_hash", "token", "jwt", "authorization", "api_key", "secret"}


def _redact(_logger, _method, event_dict):
    for k in list(event_dict.keys()):
        if any(s in k.lower() for s in SECRET_KEYS):
            event_dict[k] = "***redacted***"
    return event_dict


log = structlog.get_logger("orbit")
