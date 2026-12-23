import pytest
import socket

from unittest.mock import patch

from src.api.service_monitor import (
    validate_service_url,
    ServiceURLValidationError,
    ServiceCheckError,
    check_service,
)


@pytest.mark.parametrize("url", [
    "http://localhost",
    "http://127.0.0.1",
    "http://169.254.169.254",
    "ftp://example.com",
    "https://user:password@example.com",
    "http://192.168.1.10",
    "http://10.0.0.1",
])
def test_rejects_unsafe_urls(url):
    with pytest.raises(ServiceURLValidationError):
        validate_service_url(url)


def test_accepts_public_https_url():
    with patch(
        "src.api.service_monitor.socket.getaddrinfo"
    ) as mock_dns:
        mock_dns.return_value = [
            (
                2,
                1,
                6,
                "",
                ("93.184.216.34", 443),
            )
        ]

        result = validate_service_url("https://example.com")

    assert result == "https://example.com"


def test_rejects_private_dns_resolution():
    with patch(
        "src.api.service_monitor.socket.getaddrinfo"
    ) as mock_dns:
        mock_dns.return_value = [
            (
                2,
                1,
                6,
                "",
                ("192.168.1.10", 443),
            )
        ]

        with pytest.raises(ServiceURLValidationError):
            validate_service_url("https://example.com")


def test_rejects_unresolvable_hostname():
    import socket

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        side_effect=socket.gaierror,
    ):
        with pytest.raises(ServiceURLValidationError):
            validate_service_url("https://invalid.example")

class FakeSocket:
    def __init__(self):
        self.request = None
        self.connected_to = None

    def settimeout(self, timeout):
        self.timeout = timeout

    def connect(self, address):
        self.connected_to = address

    def sendall(self, data):
        self.request = data

    def close(self):
        pass


class FakeResponse:
    def __init__(self, status):
        self.status = status

    def begin(self):
        pass

    def close(self):
        pass


def run_mocked_check(status_code):
    fake_socket = FakeSocket()
    fake_response = FakeResponse(status_code)

    public_dns = [
        (2, 1, 6, "", ("93.184.216.34", 80))
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        return_value=public_dns,
    ), patch(
        "src.api.service_monitor.socket.socket",
        return_value=fake_socket,
    ), patch(
        "src.api.service_monitor.http.client.HTTPResponse",
        return_value=fake_response,
    ):
        result = check_service("http://example.com")

    return result, fake_socket


def test_http_200_reports_service_up():
    result, _ = run_mocked_check(200)

    assert result["status"] == "UP"
    assert result["is_available"] is True
    assert result["http_status_code"] == 200


def test_http_500_reports_service_down():
    result, _ = run_mocked_check(500)

    assert result["status"] == "DOWN"
    assert result["is_available"] is False
    assert result["http_status_code"] == 500


def test_http_redirect_is_not_followed():
    result, fake_socket = run_mocked_check(302)

    assert result["status"] == "DOWN"
    assert result["http_status_code"] == 302
    assert b"GET " in fake_socket.request
    assert b"Host: example.com" in fake_socket.request


def test_dns_rebinding_to_private_ip_is_blocked():
    import socket

    public_dns = [
        (2, 1, 6, "", ("93.184.216.34", 80))
    ]

    private_dns = [
        (2, 1, 6, "", ("192.168.1.10", 80))
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        side_effect=[public_dns, private_dns],
    ), patch(
        "src.api.service_monitor.socket.socket"
    ) as mock_socket:

        with pytest.raises(ServiceCheckError):
            check_service("http://example.com")

        mock_socket.assert_not_called()


def test_connection_timeout_is_reported():
    import socket

    fake_socket = FakeSocket()

    def timeout_connect(address):
        raise socket.timeout("connection timed out")

    fake_socket.connect = timeout_connect

    public_dns = [
        (2, 1, 6, "", ("93.184.216.34", 80))
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        return_value=public_dns,
    ), patch(
        "src.api.service_monitor.socket.socket",
        return_value=fake_socket,
    ):
        with pytest.raises(ServiceCheckError):
            check_service("http://example.com")

def test_rejects_invalid_timeout():
    with pytest.raises(ValueError):
        check_service("http://example.com", timeout_seconds=0)

    with pytest.raises(ValueError):
        check_service("http://example.com", timeout_seconds=31)


def test_rejects_invalid_expected_status_code():
    with pytest.raises(ValueError):
        check_service(
            "http://example.com",
            expected_status_code=99,
        )

    with pytest.raises(ValueError):
        check_service(
            "http://example.com",
            expected_status_code=True,
        )

def test_rejects_boolean_timeout():
    with pytest.raises(ValueError):
        check_service(
            "http://example.com",
            timeout_seconds=True,
        )

def test_rejects_mixed_public_and_private_dns_answers():
    mixed_dns = [
        (2, 1, 6, "", ("93.184.216.34", 443)),
        (2, 1, 6, "", ("192.168.1.10", 443)),
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        return_value=mixed_dns,
    ):
        with pytest.raises(ServiceURLValidationError):
            validate_service_url("https://example.com")


def test_accepts_public_ipv6_literal():
    result = validate_service_url(
        "https://[2606:4700:4700::1111]"
    )

    assert result == "https://[2606:4700:4700::1111]"


def test_rejects_private_ipv6_literal():
    with pytest.raises(ServiceURLValidationError):
        validate_service_url("http://[::1]")


def test_check_service_rejects_mixed_dns_before_connecting():
    public_dns = [
        (2, 1, 6, "", ("93.184.216.34", 80)),
    ]

    mixed_dns = [
        (2, 1, 6, "", ("93.184.216.34", 80)),
        (2, 1, 6, "", ("10.0.0.5", 80)),
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        side_effect=[public_dns, mixed_dns],
    ), patch(
        "src.api.service_monitor.socket.socket"
    ) as mock_socket:
        with pytest.raises(ServiceCheckError):
            check_service("http://example.com")

        mock_socket.assert_not_called()


def test_ipv6_service_check_uses_bracketed_host_header():
    fake_socket = FakeSocket()
    fake_response = FakeResponse(200)

    ipv6_dns = [
        (
            socket.AF_INET6,
            socket.SOCK_STREAM,
            6,
            "",
            ("2606:4700:4700::1111", 80, 0, 0),
        )
    ]

    with patch(
        "src.api.service_monitor.socket.getaddrinfo",
        return_value=ipv6_dns,
    ), patch(
        "src.api.service_monitor.socket.socket",
        return_value=fake_socket,
    ), patch(
        "src.api.service_monitor.http.client.HTTPResponse",
        return_value=fake_response,
    ):
        result = check_service(
            "http://[2606:4700:4700::1111]"
        )

    assert result["status"] == "UP"
    assert fake_socket.connected_to[0] == "2606:4700:4700::1111"
    assert b"Host: [2606:4700:4700::1111]" in fake_socket.request
