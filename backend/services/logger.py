"""
Structured logging module for the Interview Trainer Agent.

Provides a ``get_logger`` factory that returns a named ``logging.Logger``
wired to both a rotating file handler and a colour-coded console handler.
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.config import BASE_DIR, get_settings

# ── Constants ────────────────────────────────────────────────────────────────

_LOG_DIR: Path = BASE_DIR / "logs"
_LOG_FILE: Path = _LOG_DIR / "app.log"
_MAX_LOG_BYTES: int = 5 * 1024 * 1024  # 5 MB per file
_BACKUP_COUNT: int = 5
_LOG_FORMAT: str = (
    "%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s"
)
_DATE_FORMAT: str = "%Y-%m-%dT%H:%M:%S%z"

# ── ANSI colour codes for console output ─────────────────────────────────────

_COLOURS: dict[int, str] = {
    logging.DEBUG: "\033[36m",      # Cyan
    logging.INFO: "\033[32m",       # Green
    logging.WARNING: "\033[33m",    # Yellow
    logging.ERROR: "\033[31m",      # Red
    logging.CRITICAL: "\033[1;31m", # Bold Red
}
_RESET: str = "\033[0m"


# ── Custom Colour Formatter ─────────────────────────────────────────────────


class _ColourFormatter(logging.Formatter):
    """A ``logging.Formatter`` that prepends ANSI colour codes by log level."""

    def __init__(self, fmt: str, datefmt: str | None = None) -> None:
        super().__init__(fmt=fmt, datefmt=datefmt)

    def format(self, record: logging.LogRecord) -> str:
        colour = _COLOURS.get(record.levelno, "")
        formatted = super().format(record)
        return f"{colour}{formatted}{_RESET}" if colour else formatted


# ── Internal setup (runs once) ───────────────────────────────────────────────

_initialised: bool = False


def _ensure_setup() -> None:
    """Create the log directory and configure the root logger once."""
    global _initialised
    if _initialised:
        return

    os.makedirs(_LOG_DIR, exist_ok=True)

    settings = get_settings()
    root_level = logging.DEBUG if settings.DEBUG else logging.INFO

    # ── File handler (rotating) ──────────────────────────────────────────
    file_handler = RotatingFileHandler(
        filename=str(_LOG_FILE),
        maxBytes=_MAX_LOG_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(fmt=_LOG_FORMAT, datefmt=_DATE_FORMAT))

    # ── Console handler (colour) ─────────────────────────────────────────
    console_handler = logging.StreamHandler(stream=sys.stdout)
    console_handler.setLevel(root_level)
    console_handler.setFormatter(_ColourFormatter(fmt=_LOG_FORMAT, datefmt=_DATE_FORMAT))

    # ── Root logger ──────────────────────────────────────────────────────
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Avoid duplicate handlers if this is called more than once
    if not root_logger.handlers:
        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)

    # Silence noisy third-party loggers
    for noisy in (
        "httpx",
        "httpcore",
        "urllib3",
        "chromadb",
        "sentence_transformers",
        "sqlalchemy.engine",
        "uvicorn.access",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _initialised = True


# ── Public API ───────────────────────────────────────────────────────────────


def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger with file and console handlers configured.

    Parameters
    ----------
    name : str
        Logger name — typically ``__name__`` of the calling module.

    Returns
    -------
    logging.Logger
        A fully configured logger instance.

    Example
    -------
    >>> from backend.services.logger import get_logger
    >>> logger = get_logger(__name__)
    >>> logger.info("Service started.")
    """
    _ensure_setup()
    return logging.getLogger(name)
