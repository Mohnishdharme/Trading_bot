"""
Logging configuration for the trading bot.
Provides structured, colored console output and a rotating file log.
"""

import logging
import logging.handlers
import os
import sys


# ANSI color codes
_COLORS = {
    "DEBUG":    "\033[36m",   # Cyan
    "INFO":     "\033[32m",   # Green
    "WARNING":  "\033[33m",   # Yellow
    "ERROR":    "\033[31m",   # Red
    "CRITICAL": "\033[35m",   # Magenta
    "RESET":    "\033[0m",
}

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
LOG_FILE = os.path.join(LOG_DIR, "trading_bot.log")


class _ColorFormatter(logging.Formatter):
    """Console formatter that adds ANSI color to the level name."""

    FMT = "[%(asctime)s] %(levelname)-8s %(name)s — %(message)s"
    DATE_FMT = "%Y-%m-%d %H:%M:%S"

    def format(self, record: logging.LogRecord) -> str:  # noqa: D102
        color = _COLORS.get(record.levelname, _COLORS["RESET"])
        reset = _COLORS["RESET"]
        record.levelname = f"{color}{record.levelname}{reset}"
        return super().format(record)


def setup_logging(level: str = "INFO") -> logging.Logger:
    """
    Configure root logger with:
      - A colored StreamHandler (stdout).
      - A RotatingFileHandler writing plain text to logs/trading_bot.log.

    Args:
        level: Logging level string (DEBUG / INFO / WARNING / ERROR).

    Returns:
        The root logger.
    """
    os.makedirs(LOG_DIR, exist_ok=True)

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(numeric_level)

    # Avoid adding duplicate handlers on repeated calls
    if root.handlers:
        return root

    # Console handler (colored)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(
        _ColorFormatter(fmt=_ColorFormatter.FMT, datefmt=_ColorFormatter.DATE_FMT)
    )

    # Rotating file handler (plain text, 5 MB × 3 backups)
    file_formatter = logging.Formatter(
        fmt="[%(asctime)s] %(levelname)-8s %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(file_formatter)

    root.addHandler(console_handler)
    root.addHandler(file_handler)

    return root
