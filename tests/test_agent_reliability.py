import json
import urllib.error
from unittest.mock import MagicMock

from src.agent import server_agent


def make_success_response():
    response = MagicMock()
    response.read.return_value = json.dumps({
        "hostname": "test-server",
        "status": "ONLINE",
        "timestamp": "2026-12-19T12:00:00+00:00",
    }).encode("utf-8")
    response.__enter__.return_value = response
    return response


def test_heartbeat_succeeds_on_first_attempt(monkeypatch):
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-token")
    monkeypatch.setattr(
        server_agent.urllib.request,
        "urlopen",
        lambda *args, **kwargs: make_success_response(),
    )

    assert server_agent.send_heartbeat({"server_id": "test"}) is True


def test_heartbeat_retries_after_connection_failure(monkeypatch):
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-token")

    responses = [
        urllib.error.URLError("Temporary network failure"),
        make_success_response(),
    ]

    def fake_urlopen(*args, **kwargs):
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(
        server_agent.urllib.request,
        "urlopen",
        fake_urlopen,
    )
    monkeypatch.setattr(server_agent.time, "sleep", lambda _: None)

    assert server_agent.send_heartbeat({"server_id": "test"}) is True
    assert responses == []


def test_heartbeat_retries_after_server_error(monkeypatch):
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-token")

    responses = [
        urllib.error.HTTPError(
            "http://localhost/servers/heartbeat",
            503,
            "Service Unavailable",
            {},
            None,
        ),
        make_success_response(),
    ]

    def fake_urlopen(*args, **kwargs):
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(
        server_agent.urllib.request,
        "urlopen",
        fake_urlopen,
    )
    monkeypatch.setattr(server_agent.time, "sleep", lambda _: None)

    assert server_agent.send_heartbeat({"server_id": "test"}) is True
    assert responses == []


def test_heartbeat_does_not_retry_authentication_error(monkeypatch):
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-token")
    calls = []

    def fake_urlopen(*args, **kwargs):
        calls.append(1)
        raise urllib.error.HTTPError(
            "http://localhost/servers/heartbeat",
            401,
            "Unauthorized",
            {},
            None,
        )

    monkeypatch.setattr(
        server_agent.urllib.request,
        "urlopen",
        fake_urlopen,
    )
    monkeypatch.setattr(server_agent.time, "sleep", lambda _: None)

    assert server_agent.send_heartbeat({"server_id": "test"}) is False
    assert len(calls) == 1


def test_heartbeat_returns_false_after_all_retries(monkeypatch):
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-token")
    calls = []

    def fake_urlopen(*args, **kwargs):
        calls.append(1)
        raise urllib.error.URLError("Network unavailable")

    monkeypatch.setattr(
        server_agent.urllib.request,
        "urlopen",
        fake_urlopen,
    )
    monkeypatch.setattr(server_agent.time, "sleep", lambda _: None)

    assert server_agent.send_heartbeat({"server_id": "test"}) is False
    assert len(calls) == 3


def test_heartbeat_requires_agent_token(monkeypatch):
    monkeypatch.delenv("CP_AGENT_TOKEN", raising=False)

    try:
        server_agent.send_heartbeat({"server_id": "test"})
        assert False, "Expected missing-token error"
    except RuntimeError as error:
        assert "CP_AGENT_TOKEN" in str(error)


def test_agent_continues_after_failed_heartbeat(monkeypatch):
    calls = []
    sleep_calls = []

    monkeypatch.setattr(
        server_agent,
        "collect_server_data",
        lambda: {"server_id": "test"},
    )

    def fake_send_heartbeat(data):
        calls.append(data)
        return len(calls) > 1

    monkeypatch.setattr(
        server_agent,
        "send_heartbeat",
        fake_send_heartbeat,
    )

    def fake_sleep(seconds):
        sleep_calls.append(seconds)
        if len(calls) >= 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(server_agent.time, "sleep", fake_sleep)

    server_agent.run_agent(interval=15)

    assert len(calls) == 2
    assert sleep_calls == [15, 15]
