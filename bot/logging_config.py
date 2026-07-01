"""Logging setup - rotating file under logs/ plus console output.

Nothing here scrubs secrets itself; client._redact() handles that before
anything gets passed in.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

_DEFAULT_LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def configure_logging(log_dir: str = _DEFAULT_LOG_DIR, level: int = logging.INFO,
                      log_file: str = "trading_bot.log") -> str:
    # safe to call more than once - handlers only get attached the first time
    global _configured

    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, log_file)

    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)  # let the handlers filter, not the logger

    if _configured:
        return log_path

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # 5 x 1MB rotating file, always DEBUG - this is the audit trail
    file_handler = RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False

    _configured = True
    return log_path


def get_logger(name: str = "trading_bot") -> logging.Logger:
    if name == "trading_bot":
        return logging.getLogger(name)
    return logging.getLogger("trading_bot").getChild(name)
