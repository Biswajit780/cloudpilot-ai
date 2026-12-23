import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
LOG_DIR = BASE_DIR / "logs"

MAX_LOG_SIZE = 5 * 1024 * 1024  # 5 MB
BACKUP_COUNT = 5

LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s %(message)s"
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging(component: str) -> logging.Logger:
    """
    Configure centralized logging for a CloudPilot component.

    Separate files prevent API and agent processes from rotating
    the same log file concurrently.
    """

    allowed_components = {"api", "agent"}

    if component not in allowed_components:
        raise ValueError(
            f"Unsupported logging component: {component}"
        )

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.chmod(0o700)

    logger = logging.getLogger(f"cloudpilot.{component}")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Reuse handlers only when they target the current log file.
    expected_log_file = (LOG_DIR / f"{component}.log").resolve()

    existing_file_handler = next(
        (
            handler
            for handler in logger.handlers
            if isinstance(handler, RotatingFileHandler)
            and Path(handler.baseFilename).resolve() == expected_log_file
        ),
        None,
    )

    if existing_file_handler:
        return logger

    # Remove stale handlers before configuring the current destination.
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        LOG_FORMAT,
        datefmt=DATE_FORMAT,
    )

    formatter.converter = __import__("time").gmtime

    log_file = LOG_DIR / f"{component}.log"

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=MAX_LOG_SIZE,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )

    os.chmod(log_file, 0o600)

    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.INFO)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
