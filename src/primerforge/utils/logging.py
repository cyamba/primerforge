"""structlog configuration — single-line JSON logs for Google Cloud Logging.

Logs are written to **stderr** (not stdout): the MCP server speaks JSON-RPC over
stdout, and any log line there would corrupt the protocol. Cloud Run captures
stderr too, and because each line is JSON carrying a ``severity`` field, Cloud
Logging classifies it correctly.
"""

import logging
import sys

import structlog

from primerforge.models.config import settings

_configured = False


def _rename_level_to_severity(logger, method_name, event_dict):
    """Map structlog's 'level' onto Cloud Logging's 'severity' field."""
    if "level" in event_dict:
        event_dict["severity"] = str(event_dict.pop("level")).upper()
    return event_dict


def configure_logging() -> None:
    """Configure structlog + stdlib logging from ``settings.log_level``.

    Idempotent — safe to call from both the FastAPI lifespan and the MCP server.
    """
    global _configured
    if _configured:
        return

    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(format="%(message)s", stream=sys.stderr, level=level)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            _rename_level_to_severity,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )
    _configured = True
