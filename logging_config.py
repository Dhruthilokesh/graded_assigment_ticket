"""Central logging setup using Python's built-in logging module.

Writes to logs/application.log (override with LOG_FILE env var) with timestamps
and levels. Passwords, hashes and session secrets are never logged.
"""
import logging
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = Path(os.getenv("LOG_FILE", BASE_DIR / "logs" / "application.log"))
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("support_ticket")
    if getattr(logger, "_configured", False):
        return logger
    logger.setLevel(logging.INFO)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT)

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    logger._configured = True
    return logger


logger = setup_logging()
