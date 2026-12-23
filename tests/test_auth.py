import jwt
import pytest

from fastapi import HTTPException
from starlette.requests import Request
from pwdlib import PasswordHash

from src.api import auth


@pytest.fixture
def auth_config(monkeypatch):
    password = "Test-Admin-Password-2026!"
    hashed = PasswordHash.recommended().hash(password)

    monkeypatch.setenv("CP_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("CP_ADMIN_PASSWORD_HASH", hashed)
    monkeypatch.setenv("CP_JWT_SECRET", "test-secret-key-at-least-32-bytes-long")

    return password


def make_request(cookies=None, headers=None):
    cookie_header = "; ".join(
        f"{key}={value}" for key, value in (cookies or {}).items()
    )

    request_headers = []

    if cookie_header:
        request_headers.append((b"cookie", cookie_header.encode()))

    for key, value in (headers or {}).items():
        request_headers.append((key.lower().encode(), value.encode()))

    return Request({
        "type": "http",
        "method": "GET",
        "path": "/test",
        "headers": request_headers,
        "query_string": b"",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    })


def test_admin_password_authentication(auth_config):
    assert auth.authenticate_admin("admin", auth_config)
    assert not auth.authenticate_admin("admin", "wrong-password")
    assert not auth.authenticate_admin("wrong-user", auth_config)


def test_create_and_validate_admin_session(auth_config):
    token, csrf_token = auth.create_access_token("admin")

    request = make_request({
        auth.SESSION_COOKIE: token,
    })

    admin = auth.get_current_admin(request)

    assert admin["username"] == "admin"
    assert admin["csrf"] == csrf_token


def test_missing_session_is_rejected(auth_config):
    request = make_request()

    with pytest.raises(HTTPException) as error:
        auth.get_current_admin(request)

    assert error.value.status_code == 401


def test_invalid_session_is_rejected(auth_config):
    request = make_request({
        auth.SESSION_COOKIE: "invalid-token",
    })

    with pytest.raises(HTTPException) as error:
        auth.get_current_admin(request)

    assert error.value.status_code == 401


def test_expired_session_is_rejected(auth_config, monkeypatch):
    token = jwt.encode(
        {
            "sub": "admin",
            "iat": 1,
            "exp": 2,
            "csrf": "test-csrf",
        },
        "test-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )

    request = make_request({
        auth.SESSION_COOKIE: token,
    })

    with pytest.raises(HTTPException) as error:
        auth.get_current_admin(request)

    assert error.value.status_code == 401


def test_csrf_validation(auth_config):
    token, csrf_token = auth.create_access_token("admin")

    request = make_request(
        cookies={
            auth.SESSION_COOKIE: token,
            auth.CSRF_COOKIE: csrf_token,
        },
        headers={
            "X-CSRF-Token": csrf_token,
        },
    )

    admin = auth.get_current_admin(request)

    assert auth.require_csrf(request, admin) == admin


def test_missing_csrf_header_is_rejected(auth_config):
    token, csrf_token = auth.create_access_token("admin")

    request = make_request(
        cookies={
            auth.SESSION_COOKIE: token,
            auth.CSRF_COOKIE: csrf_token,
        }
    )

    admin = auth.get_current_admin(request)

    with pytest.raises(HTTPException) as error:
        auth.require_csrf(request, admin)

    assert error.value.status_code == 403


def test_malformed_jwt_claim_is_rejected(auth_config):
    token = jwt.encode(
        {
            "sub": ["unexpected", "list"],
            "iat": 1,
            "exp": 4102444800,
            "csrf": "test-csrf",
        },
        "test-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )

    request = make_request({
        auth.SESSION_COOKIE: token,
    })

    with pytest.raises(HTTPException) as error:
        auth.get_current_admin(request)

    assert error.value.status_code == 401


def test_login_rate_limiter_locks_after_five_failures():
    limiter = auth.LoginRateLimiter()
    client_ip = "192.0.2.10"

    assert not limiter.is_locked(client_ip)

    for _ in range(4):
        limiter.record_failure(client_ip)

    assert not limiter.is_locked(client_ip)

    limiter.record_failure(client_ip)

    assert limiter.is_locked(client_ip)


def test_login_rate_limiter_resets_after_success():
    limiter = auth.LoginRateLimiter()
    client_ip = "192.0.2.11"

    for _ in range(5):
        limiter.record_failure(client_ip)

    assert limiter.is_locked(client_ip)

    limiter.record_success(client_ip)

    assert not limiter.is_locked(client_ip)


def test_login_rate_limiter_expires_failures(monkeypatch):
    limiter = auth.LoginRateLimiter()
    current_time = [1000.0]

    monkeypatch.setattr(
        auth.time,
        "monotonic",
        lambda: current_time[0],
    )

    client_ip = "192.0.2.20"

    for _ in range(4):
        limiter.record_failure(client_ip)

    assert not limiter.is_locked(client_ip)
    assert client_ip in limiter._attempts

    current_time[0] += auth.LOGIN_ATTEMPT_WINDOW_SECONDS + 1

    assert not limiter.is_locked(client_ip)
    assert client_ip not in limiter._attempts


def test_login_rate_limiter_locks_after_fifth_failure(monkeypatch):
    limiter = auth.LoginRateLimiter()
    current_time = [2000.0]

    monkeypatch.setattr(
        auth.time,
        "monotonic",
        lambda: current_time[0],
    )

    client_ip = "192.0.2.21"

    for _ in range(5):
        limiter.record_failure(client_ip)

    assert limiter.is_locked(client_ip)

    current_time[0] += auth.LOGIN_LOCKOUT_SECONDS + 1

    assert not limiter.is_locked(client_ip)
    assert client_ip not in limiter._attempts


def test_active_lockout_survives_attempt_window_expiration(monkeypatch):
    limiter = auth.LoginRateLimiter()
    current_time = [1000.0]

    monkeypatch.setattr(
        auth.time,
        "monotonic",
        lambda: current_time[0],
    )

    client_ip = "192.0.2.30"

    # Four failures at the start of the attempt window.
    for _ in range(4):
        limiter.record_failure(client_ip)

    # Fifth failure occurs close to the end of the window.
    current_time[0] += auth.LOGIN_ATTEMPT_WINDOW_SECONDS - 1
    limiter.record_failure(client_ip)

    assert limiter.is_locked(client_ip)

    # The attempt window expires, but the lockout must remain active.
    current_time[0] += 2

    assert limiter.is_locked(client_ip)


def test_lockout_expires_after_full_lockout_duration(monkeypatch):
    limiter = auth.LoginRateLimiter()
    current_time = [1000.0]

    monkeypatch.setattr(
        auth.time,
        "monotonic",
        lambda: current_time[0],
    )

    client_ip = "192.0.2.31"

    for _ in range(5):
        limiter.record_failure(client_ip)

    assert limiter.is_locked(client_ip)

    current_time[0] += auth.LOGIN_LOCKOUT_SECONDS + 1

    assert not limiter.is_locked(client_ip)
