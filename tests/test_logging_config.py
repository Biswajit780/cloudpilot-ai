import logging

import pytest

from src.logging import config


@pytest.fixture
def isolated_logging(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)

    for name in ("cloudpilot.api", "cloudpilot.agent"):
        logger = logging.getLogger(name)

        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()

    yield tmp_path

    for name in ("cloudpilot.api", "cloudpilot.agent"):
        logger = logging.getLogger(name)

        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()


def test_configure_api_logging_creates_log_file(isolated_logging):
    logger = config.configure_logging("api")

    logger.info("API test message")

    for handler in logger.handlers:
        handler.flush()

    log_file = isolated_logging / "api.log"

    assert log_file.exists()
    assert "API test message" in log_file.read_text()


def test_configure_agent_logging_creates_separate_file(isolated_logging):
    logger = config.configure_logging("agent")

    logger.info("Agent test message")

    for handler in logger.handlers:
        handler.flush()

    log_file = isolated_logging / "agent.log"

    assert log_file.exists()
    assert "Agent test message" in log_file.read_text()


def test_logging_does_not_duplicate_handlers(isolated_logging):
    logger = config.configure_logging("api")
    initial_count = len(logger.handlers)

    config.configure_logging("api")

    assert len(logger.handlers) == initial_count


def test_invalid_component_is_rejected(isolated_logging):
    with pytest.raises(ValueError):
        config.configure_logging("invalid")


def test_log_directory_permissions(isolated_logging):
    config.configure_logging("api")

    assert (isolated_logging.stat().st_mode & 0o777) == 0o700


def test_log_file_permissions(isolated_logging):
    logger = config.configure_logging("api")

    logger.info("Permission test message")

    for handler in logger.handlers:
        handler.flush()

    log_file = isolated_logging / "api.log"

    assert log_file.exists()
    assert (log_file.stat().st_mode & 0o777) == 0o600
