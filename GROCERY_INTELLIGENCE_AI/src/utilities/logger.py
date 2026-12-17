"""Application logging utility with consistent formatting."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from config.settings import get_settings


def get_logger(name: str, log_to_file: bool = False) -> logging.Logger:
    """Create or retrieve a configured logger instance.

    Args:
        name: Logger namespace (typically ``__name__``).
        log_to_file: When True, also attach a file handler under ``reports/``.

    Returns:
        Configured :class:`logging.Logger` instance.
    """
    settings = get_settings()
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    level = getattr(logging, settings.log_level, logging.INFO)
    logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_to_file:
        log_dir: Path = settings.reports_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_dir / "app.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger
