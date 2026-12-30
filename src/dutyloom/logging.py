"""Structured logging with a small typed facade.

structlog carries the events; this module owns the configuration and exposes a
:class:`Logger` protocol so the rest of the codebase never touches structlog
directly and mypy can still check every call site.
"""

from __future__ import annotations

import logging as stdlib_logging
import sys
from typing import Any, Protocol, TextIO, cast

import structlog

from dutyloom.errors import DutyloomError, ErrorCode


class Logger(Protocol):
    """The logging surface the rest of the package is allowed to use."""

    def debug(self, event: str, **fields: Any) -> None: ...

    def info(self, event: str, **fields: Any) -> None: ...

    def warning(self, event: str, **fields: Any) -> None: ...

    def error(self, event: str, **fields: Any) -> None: ...

    def bind(self, **fields: Any) -> Logger: ...


def configure_logging(
    level: str,
    *,
    json_output: bool = False,
    stream: TextIO | None = None,
    actor: str | None = None,
) -> Logger:
    """Configure structlog once and return the root logger for this process."""
    numeric = _level_number(level)
    target = stream or sys.stderr
    stdlib_logging.basicConfig(format="%(message)s", stream=target, level=numeric)
    renderer: Any = (
        structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer(colors=False)
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=structlog.PrintLoggerFactory(file=target),
        cache_logger_on_first_use=True,
    )
    logger = cast(Logger, structlog.get_logger("dutyloom"))
    if actor:
        logger = logger.bind(actor=actor)
    return logger


def _level_number(level: str) -> int:
    mapping = {
        "debug": stdlib_logging.DEBUG,
        "info": stdlib_logging.INFO,
        "warning": stdlib_logging.WARNING,
        "error": stdlib_logging.ERROR,
    }
    try:
        return mapping[level.strip().lower()]
    except KeyError as exc:
        raise DutyloomError(
            ErrorCode.CONFIG_INVALID,
            "unknown log level",
            details={"level": level, "allowed": sorted(mapping)},
        ) from exc


def silent_logger() -> Logger:
    """A logger bound for tests and library callers that discard the output."""
    return cast(Logger, structlog.get_logger("dutyloom.silent").bind())
