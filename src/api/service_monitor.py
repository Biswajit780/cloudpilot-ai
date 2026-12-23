import ipaddress
import socket
from urllib.parse import quote, urlsplit

import http.client
import ssl
import time
from datetime import datetime, timezone


class ServiceURLValidationError(ValueError):
    """Raised when a monitored service URL is unsafe or invalid."""


def validate_service_url(url):
    """
    Validate HTTP/HTTPS service URLs and reject unsafe destinations.

    Private, loopback, link-local, reserved and non-global IP
    addresses are blocked by default.
    """

    if not isinstance(url, str) or not url.strip():
        raise ServiceURLValidationError("URL is required.")

    url = url.strip()

    if len(url) > 2048 or any(ord(char) < 32 or ord(char) == 127 for char in url):
        raise ServiceURLValidationError(
            "URL is too long or contains invalid control characters.")

    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ServiceURLValidationError("Invalid URL.") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise ServiceURLValidationError(
            "Only HTTP and HTTPS URLs are supported."
        )

    if not parsed.hostname:
        raise ServiceURLValidationError("URL hostname is required.")

    if parsed.username or parsed.password:
        raise ServiceURLValidationError(
            "URLs containing credentials are not allowed."
        )

    if parsed.fragment:
        raise ServiceURLValidationError(
            "URL fragments are not allowed."
        )

    try:
        port = parsed.port
    except ValueError as exc:
        raise ServiceURLValidationError("Invalid URL port.") from exc

    if port is not None and not 1 <= port <= 65535:
        raise ServiceURLValidationError("Invalid URL port.")

    hostname = parsed.hostname.lower().rstrip(".")

    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise ServiceURLValidationError(
            "Localhost destinations are not allowed."
        )

    try:
        ip = ipaddress.ip_address(hostname)
        addresses = [ip]
    except ValueError:
        try:
            resolved = socket.getaddrinfo(
                hostname,
                port or (443 if parsed.scheme.lower() == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        except socket.gaierror as exc:
            raise ServiceURLValidationError(
                "Hostname could not be resolved."
            ) from exc

        addresses = []

        for result in resolved:
            addresses.append(ipaddress.ip_address(result[4][0]))

    if not addresses:
        raise ServiceURLValidationError(
            "Hostname did not resolve to an IP address."
        )

    for address in addresses:
        if not address.is_global:
            raise ServiceURLValidationError(
                "Private or non-public IP destinations are not allowed."
            )

    return url


class ServiceCheckError(Exception):
    """Raised when a service health check cannot be completed."""


def check_service(
    url,
    timeout_seconds=10,
    expected_status_code=200,
):
    """
    Perform an HTTP health check using a validated, pinned IP address.

    Redirects and environment proxies are not used.
    """

    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
    ):
        raise ValueError("Timeout must be numeric.")

    if not 1 <= timeout_seconds <= 30:
        raise ValueError("Timeout must be between 1 and 30 seconds.")

    if (
        not isinstance(expected_status_code, int)
        or isinstance(expected_status_code, bool)
        or not 100 <= expected_status_code <= 599
    ):
        raise ValueError("Invalid expected HTTP status code.")

    validate_service_url(url)

    parsed = urlsplit(url)
    hostname = parsed.hostname
    scheme = parsed.scheme.lower()
    port = parsed.port or (443 if scheme == "https" else 80)

    # Resolve again immediately before connecting.
    try:
        resolved = socket.getaddrinfo(
            hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        raise ServiceCheckError("DNS resolution failed.")

    addresses = []

    for result in resolved:
        address = ipaddress.ip_address(result[4][0])

        if not address.is_global:
            raise ServiceCheckError(
                "Unsafe destination detected during connection."
            )

        addresses.append((result[0], result[4]))

    if not addresses:
        raise ServiceCheckError("No valid destination address found.")

    path = parsed.path or "/"

    if parsed.query:
        path += "?" + parsed.query

    started = time.perf_counter()
    response = None
    connection = None

    try:
        last_error = None

        for family, sockaddr in addresses:
            raw_socket = socket.socket(
                family,
                socket.SOCK_STREAM,
            )
            raw_socket.settimeout(timeout_seconds)

            try:
                raw_socket.connect(sockaddr)
                connection = raw_socket
                break
            except OSError as exc:
                last_error = exc
                raw_socket.close()

        if connection is None:
            raise ServiceCheckError(
                "Could not connect to the service."
            ) from last_error

        if scheme == "https":
            context = ssl.create_default_context()
            connection = context.wrap_socket(
                connection,
                server_hostname=hostname,
            )

        connection.settimeout(timeout_seconds)

        request_path = quote(
            path,
            safe="/%?=&;:+,$@!~*'()-._#",
        )

        host_header = f"[{hostname}]" if ":" in hostname else hostname

        if port != (443 if scheme == "https" else 80):
            host_header = f"{host_header}:{port}"

        connection.sendall(
            (
                f"GET {request_path} HTTP/1.1\r\n"
                f"Host: {host_header}\r\n"
                "User-Agent: CloudPilot-Service-Monitor/1.0\r\n"
                "Accept: */*\r\n"
                "Connection: close\r\n"
                "\r\n"
            ).encode("ascii")
        )

        response = http.client.HTTPResponse(connection)
        response.begin()

        status_code = response.status

        # Do not follow redirects.
        available = status_code == expected_status_code

        response_time_ms = round(
            (time.perf_counter() - started) * 1000,
            2,
        )

        return {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "status": "UP" if available else "DOWN",
            "is_available": available,
            "http_status_code": status_code,
            "response_time_ms": response_time_ms,
            "error_type": None,
            "error_message": None,
        }

    except ServiceCheckError:
        raise

    except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
        raise ServiceCheckError(
            f"HTTP health check failed: {type(exc).__name__}."
        ) from exc

    finally:
        if response is not None:
            response.close()
        elif connection is not None:
            connection.close()
