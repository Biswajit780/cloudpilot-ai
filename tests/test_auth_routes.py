import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from cryptography.fernet import Fernet
import pyotp
import time

from src.api import auth, database
from src.api.main import app


TEST_USERNAME = "cloudpilot_test_admin"
TEST_PASSWORD = "Test-Password-2026!"
TEST_JWT_SECRET = "test-only-jwt-secret-at-least-32-characters"
TEST_AGENT_TOKEN = "test-only-agent-token"


@pytest.fixture
def client(monkeypatch, tmp_path):
    password_hash = PasswordHash.recommended().hash(TEST_PASSWORD)

    monkeypatch.setenv("CP_ADMIN_USERNAME", TEST_USERNAME)
    monkeypatch.setenv("CP_ADMIN_PASSWORD_HASH", password_hash)
    monkeypatch.setenv("CP_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("CP_COOKIE_SECURE", "false")
    monkeypatch.setenv(
        "CP_ALLOWED_ORIGINS",
        "http://testserver,http://localhost:5173,http://127.0.0.1:5173",
    )
    monkeypatch.setenv("CP_AGENT_TOKEN", TEST_AGENT_TOKEN)
    monkeypatch.setenv(
        "CP_MFA_ENCRYPTION_KEY",
        Fernet.generate_key().decode(),
    )

    # Give every test an isolated SQLite database.
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_FILE", tmp_path / "cloudpilot_test.db")

    # Initialize every application schema against this temporary database.
    database.initialize_database()

    from src.api.rbac_manager import initialize_rbac_tables
    from src.api.guest_access import initialize_guest_access_tables
    from src.api.mfa import initialize_mfa_tables

    initialize_rbac_tables()
    initialize_guest_access_tables()
    initialize_mfa_tables()

    # Reset the in-memory test client's rate-limit state.
    with auth.login_rate_limiter._lock:
        auth.login_rate_limiter._attempts.clear()

    with TestClient(app) as test_client:
        yield test_client


def login(client):
    return client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )


def test_api_responses_include_security_headers(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert (
        response.headers["referrer-policy"]
        == "strict-origin-when-cross-origin"
    )
    assert (
        response.headers["permissions-policy"]
        == "camera=(), microphone=(), geolocation=()"
    )


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200


def test_servers_requires_admin_login(client):
    response = client.get("/servers")
    assert response.status_code == 401


def test_login_rejects_invalid_credentials(client):
    response = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={
            "username": TEST_USERNAME,
            "password": "wrong-password",
        },
    )
    assert response.status_code == 401


def test_login_creates_session_cookies(client):
    response = login(client)

    assert response.status_code == 200
    assert response.json()["authenticated"] is True

    session_cookie = response.cookies.get("cp_admin_session")
    csrf_cookie = response.cookies.get("cp_csrf")

    assert session_cookie
    assert csrf_cookie

    assert "httponly" in response.headers.get("set-cookie", "").lower()


def test_authenticated_admin_can_access_session(client):
    response = login(client)
    assert response.status_code == 200

    session_response = client.get("/auth/me")

    assert session_response.status_code == 200
    assert session_response.json()["authenticated"] is True
    assert session_response.json()["username"] == TEST_USERNAME


def test_authenticated_admin_can_access_servers(client):
    response = login(client)
    assert response.status_code == 200

    response = client.get("/servers")
    assert response.status_code == 200


def test_logout_requires_csrf_token(client):
    response = login(client)
    assert response.status_code == 200

    logout_response = client.post("/auth/logout")

    assert logout_response.status_code == 403


def test_logout_rejects_invalid_csrf_token(client):
    response = login(client)
    assert response.status_code == 200

    logout_response = client.post(
        "/auth/logout",
        headers={"X-CSRF-Token": "invalid-csrf-token"},
    )

    assert logout_response.status_code == 403


def test_logout_succeeds_with_valid_csrf_token(client):
    response = login(client)
    assert response.status_code == 200

    csrf_token = client.cookies.get("cp_csrf")
    assert csrf_token

    logout_response = client.post(
        "/auth/logout",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert logout_response.status_code == 200
    assert logout_response.json()["authenticated"] is False

    session_response = client.get("/auth/me")
    assert session_response.status_code == 401


def test_heartbeat_rejects_missing_agent_token(client):
    payload = {
        "server_id": "auth-test-server",
        "hostname": "auth-test-host",
        "ip_address": "192.0.2.10",
        "platform": "Ubuntu",
        "agent_version": "test",
        "timestamp": "2026-12-19T12:00:00+00:00",
        "cpu_usage": 10.0,
        "memory_usage": 20.0,
        "available_memory_mb": 1024.0,
        "disk_usage": 30.0,
        "network_sent_bytes": 100,
        "network_recv_bytes": 200,
    }

    response = client.post(
        "/servers/heartbeat",
        json=payload,
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid agent token"

def test_heartbeat_rejects_invalid_agent_token(client):
    payload = {
        "server_id": "auth-test-server",
        "hostname": "auth-test-host",
        "ip_address": "192.0.2.10",
        "platform": "Ubuntu",
        "agent_version": "test",
        "timestamp": "2026-12-19T12:00:00+00:00",
        "cpu_usage": 10.0,
        "memory_usage": 20.0,
        "available_memory_mb": 1024.0,
        "disk_usage": 30.0,
        "network_sent_bytes": 100,
        "network_recv_bytes": 200,
    }

    response = client.post(
        "/servers/heartbeat",
        json=payload,
        headers={"X-Agent-Token": "incorrect-agent-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid agent token"


def test_login_rejects_missing_origin(client):
    response = client.post(
        "/auth/login",
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 403


def test_login_rejects_untrusted_origin(client):
    response = client.post(
        "/auth/login",
        headers={"Origin": "https://evil.example"},
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Untrusted request origin"


def test_login_accepts_trusted_origin(client):
    response = client.post(
        "/auth/login",
        headers={"Origin": "http://localhost:5173"},
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/services",
        "/notifications",
    ],
)
def test_service_and_notification_routes_require_admin(client, path):
    response = client.get(path)

    assert response.status_code == 401


def test_login_route_enforces_rate_limit(client):
    for _ in range(auth.LOGIN_MAX_ATTEMPTS):
        response = client.post(
            "/auth/login",
            headers={"Origin": "http://testserver"},
            json={
                "username": TEST_USERNAME,
                "password": "incorrect-password",
            },
        )
        assert response.status_code == 401

    response = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 429


def test_login_sets_secure_cookies_when_enabled(client, monkeypatch):
    monkeypatch.setenv("CP_COOKIE_SECURE", "true")

    response = login(client)

    assert response.status_code == 200

    cookies = response.headers.get_list("set-cookie")

    assert any(
        "cp_admin_session=" in cookie
        and "secure" in cookie.lower()
        and "httponly" in cookie.lower()
        for cookie in cookies
    )

    assert any(
        "cp_csrf=" in cookie
        and "secure" in cookie.lower()
        for cookie in cookies
    )


def test_login_allows_http_cookies_in_local_development(client, monkeypatch):
    monkeypatch.setenv("CP_COOKIE_SECURE", "false")

    response = login(client)

    assert response.status_code == 200

    cookies = response.headers.get_list("set-cookie")

    assert cookies
    assert all("secure" not in cookie.lower() for cookie in cookies)


def test_mfa_login_requires_verification_before_session(client):
    # First authenticate using the existing password-only flow.
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")
    assert csrf

    # Start MFA enrollment.
    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    assert enrollment.status_code == 200
    secret = enrollment.json()["secret"]

    # Confirm enrollment with a valid TOTP.
    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirmation.status_code == 200
    assert confirmation.json()["recovery_codes"]

    # Remove the previous authenticated session.
    client.cookies.clear()

    # Password verification must now return a challenge only.
    challenge_response = login(client)
    assert challenge_response.status_code == 200

    challenge = challenge_response.json()
    assert challenge["mfa_required"] is True
    assert challenge["challenge_token"]

    assert not client.cookies.get("cp_admin_session")
    assert not client.cookies.get("cp_csrf")

    # Complete the second factor.
    verification = client.post(
        "/auth/mfa/verify",
        headers={"Origin": "http://testserver"},
        json={
            "challenge_token": challenge["challenge_token"],
            "code": pyotp.TOTP(secret).generate_otp(
                int(time.time()) // 30 + 1
            ),
        },
    )

    assert verification.status_code == 200
    assert verification.json()["authenticated"] is True
    assert client.cookies.get("cp_admin_session")
    assert client.cookies.get("cp_csrf")

    session = client.get("/auth/me")
    assert session.status_code == 200


def test_mfa_login_rejects_invalid_code_without_session(client):
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")

    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    assert enrollment.status_code == 200
    secret = enrollment.json()["secret"]

    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirmation.status_code == 200

    client.cookies.clear()

    challenge_response = login(client)
    challenge = challenge_response.json()

    response = client.post(
        "/auth/mfa/verify",
        headers={"Origin": "http://testserver"},
        json={
            "challenge_token": challenge["challenge_token"],
            "code": (
                "000000"
                if pyotp.TOTP(secret).generate_otp(
                    int(time.time()) // 30 + 1
                ) != "000000"
                else "000001"
            ),
        },
    )

    assert response.status_code == 401
    assert not client.cookies.get("cp_admin_session")

def test_mfa_verification_respects_ip_rate_limit(client):
    # Authenticate once so the account can enroll MFA.
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")

    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    assert enrollment.status_code == 200
    secret = enrollment.json()["secret"]

    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirmation.status_code == 200

    # Start a fresh login and obtain a valid MFA challenge.
    client.cookies.clear()
    challenge_response = login(client)
    assert challenge_response.status_code == 200

    challenge = challenge_response.json()
    assert challenge["mfa_required"] is True

    # Simulate the IP reaching the shared login lockout threshold.
    client_ip = "testclient"
    for _ in range(auth.LOGIN_MAX_ATTEMPTS):
        auth.login_rate_limiter.record_failure(client_ip)

    valid_code = pyotp.TOTP(secret).generate_otp(
        int(time.time()) // 30 + 1
    )

    verification = client.post(
        "/auth/mfa/verify",
        headers={"Origin": "http://testserver"},
        json={
            "challenge_token": challenge["challenge_token"],
            "code": valid_code,
        },
    )

    assert verification.status_code == 429
    assert not client.cookies.get("cp_admin_session")
    assert not client.cookies.get("cp_csrf")


def test_mfa_enrollment_writes_audit_event(client):
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")
    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    assert enrollment.status_code == 200

    secret = enrollment.json()["secret"]
    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirmation.status_code == 200

    from src.api.database import get_connection
    with get_connection() as connection:
        row = connection.execute("""
            SELECT event_type, outcome, actor, details_json
            FROM security_audit_events
            WHERE event_type = 'MFA_ENROLLMENT_COMPLETED'
            ORDER BY event_id DESC LIMIT 1
        """).fetchone()

    assert row is not None
    assert row["outcome"] == "SUCCESS"
    assert row["actor"] == TEST_USERNAME
    assert "recovery_codes_issued" in row["details_json"]


def test_failed_mfa_verification_writes_audit_event(client):
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")
    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    secret = enrollment.json()["secret"]

    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirmation.status_code == 200

    client.cookies.clear()
    challenge = login(client).json()

    invalid_code = (
        "000000"
        if pyotp.TOTP(secret).generate_otp(int(time.time()) // 30 + 1) != "000000"
        else "000001"
    )

    response = client.post(
        "/auth/mfa/verify",
        headers={"Origin": "http://testserver"},
        json={
            "challenge_token": challenge["challenge_token"],
            "code": invalid_code,
        },
    )
    assert response.status_code == 401

    from src.api.database import get_connection
    with get_connection() as connection:
        row = connection.execute("""
            SELECT outcome, severity
            FROM security_audit_events
            WHERE event_type = 'MFA_LOGIN_VERIFICATION'
            ORDER BY event_id DESC LIMIT 1
        """).fetchone()

    assert row is not None
    assert row["outcome"] == "FAILED"
    assert row["severity"] == "WARNING"


def test_recovery_code_use_writes_audit_event(client):
    response = login(client)
    assert response.status_code == 200

    csrf = client.cookies.get("cp_csrf")
    enrollment = client.post(
        "/auth/mfa/enroll",
        headers={"X-CSRF-Token": csrf},
    )
    secret = enrollment.json()["secret"]

    confirmation = client.post(
        "/auth/mfa/confirm",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    recovery_code = confirmation.json()["recovery_codes"][0]

    client.cookies.clear()
    challenge = login(client).json()

    response = client.post(
        "/auth/mfa/verify",
        headers={"Origin": "http://testserver"},
        json={
            "challenge_token": challenge["challenge_token"],
            "code": recovery_code,
        },
    )
    assert response.status_code == 200

    from src.api.database import get_connection
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT event_type, outcome, details_json
            FROM security_audit_events
            WHERE event_type IN (
                'MFA_LOGIN_VERIFICATION',
                'MFA_RECOVERY_CODE_USED'
            )
            ORDER BY event_id
        """).fetchall()

    events = {row["event_type"]: row for row in rows}
    assert events["MFA_LOGIN_VERIFICATION"]["outcome"] == "SUCCESS"
    assert events["MFA_RECOVERY_CODE_USED"]["outcome"] == "SUCCESS"
    assert '"method": "recovery_code"' in events["MFA_LOGIN_VERIFICATION"]["details_json"]



def test_logout_cookie_deletion_preserves_security_attributes(monkeypatch):
    from starlette.responses import Response

    monkeypatch.setenv("CP_COOKIE_SECURE", "true")

    response = Response()
    auth.clear_auth_cookies(response)

    cookies = response.headers.getlist("set-cookie")

    session_cookie = next(
        cookie for cookie in cookies if "cp_admin_session=" in cookie
    )
    csrf_cookie = next(
        cookie for cookie in cookies if "cp_csrf=" in cookie
    )

    for cookie in (session_cookie, csrf_cookie):
        assert "secure" in cookie.lower()
        assert "samesite=strict" in cookie.lower()
        assert "path=/" in cookie.lower()
        assert "max-age=0" in cookie.lower()

    assert "httponly" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()


def test_forced_password_change_blocks_protected_routes(client):
    from src.api.rbac_manager import create_user

    password = "Temporary-Password-2026!"
    password_hash = PasswordHash.recommended().hash(password)

    user = create_user(
        {"role": "SUPER_ADMIN", "username": TEST_USERNAME},
        "Temporary Password User",
        password_hash,
        role="OWNER",
        permissions=["servers:read"],
    )

    response = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={
            "username": user["user_id"],
            "password": password,
        },
    )

    assert response.status_code == 200
    assert response.json()["force_password_change"] is True

    session_response = client.get("/auth/me")
    assert session_response.status_code == 200

    protected_response = client.get("/servers")
    assert protected_response.status_code == 403
    assert "temporary password" in protected_response.json()["detail"].lower()


def test_password_change_revokes_old_session(client):
    from src.api.rbac_manager import create_user

    old_password = "Temporary-Password-2026!"
    new_password = "Permanent-Password-2026!"

    user = create_user(
        {"role": "SUPER_ADMIN", "username": TEST_USERNAME},
        "Password Change User",
        PasswordHash.recommended().hash(old_password),
        role="OWNER",
        permissions=["servers:read"],
    )

    login_response = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={
            "username": user["user_id"],
            "password": old_password,
        },
    )

    assert login_response.status_code == 200

    old_session = client.cookies.get("cp_admin_session")
    csrf_token = client.cookies.get("cp_csrf")

    assert old_session
    assert csrf_token

    change_response = client.post(
        "/auth/change-password",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "current_password": old_password,
            "new_password": new_password,
        },
    )

    assert change_response.status_code == 200
    assert change_response.json()["password_changed"] is True

    new_session = change_response.cookies.get("cp_admin_session")
    assert new_session
    assert new_session != old_session

    # Present the old token explicitly, independently of the client's
    # automatically updated cookie jar.
    old_session_response = client.get(
        "/auth/me",
        headers={
            "Cookie": f"cp_admin_session={old_session}; cp_csrf={csrf_token}"
        },
    )
    assert old_session_response.status_code == 401

    # The replacement session issued by password change must remain valid.
    new_session_response = client.get("/auth/me")
    assert new_session_response.status_code == 200
    assert new_session_response.json()["authenticated"] is True
    assert new_session_response.json()["force_password_change"] is False



def test_admin_session_revocation_invalidates_existing_user_token(client):
    from src.api.rbac_manager import create_user

    password = "Session-Revocation-2026!"

    user = create_user(
        {"role": "SUPER_ADMIN", "username": TEST_USERNAME},
        "Session Revocation User",
        PasswordHash.recommended().hash(password),
        role="OWNER",
        permissions=["servers:read"],
    )

    # Authenticate as Super Admin and preserve its cookies.
    assert login(client).status_code == 200
    admin_session = client.cookies.get("cp_admin_session")
    admin_csrf = client.cookies.get("cp_csrf")
    assert admin_session and admin_csrf

    # Reuse the same TestClient to authenticate as the target user.
    client.cookies.clear()
    user_login = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={"username": user["user_id"], "password": password},
    )
    assert user_login.status_code == 200

    user_session = client.cookies.get("cp_admin_session")
    user_csrf = client.cookies.get("cp_csrf")
    assert user_session and user_csrf
    assert client.get("/auth/me").status_code == 200

    # Restore Super Admin cookies and revoke the target user's sessions.
    client.cookies.clear()
    client.cookies.set("cp_admin_session", admin_session)
    client.cookies.set("cp_csrf", admin_csrf)

    revoke_response = client.delete(
        f"/admin/users/{user['user_id']}/sessions",
        headers={
            "Origin": "http://testserver",
            "X-CSRF-Token": admin_csrf,
        },
    )
    assert revoke_response.status_code == 200
    assert revoke_response.json()["sessions_revoked"] is True
    assert client.get("/auth/me").status_code == 200

    # Restore the target user's old cookies and verify revocation.
    client.cookies.clear()
    client.cookies.set("cp_admin_session", user_session)
    client.cookies.set("cp_csrf", user_csrf)

    old_session_response = client.get("/auth/me")
    assert old_session_response.status_code == 401
    assert "revoked" in old_session_response.json()["detail"].lower()

def test_global_audit_feed_is_available_to_super_admin(client):
    from src.api.observability_manager import record_audit_event

    assert login(client).status_code == 200
    record_audit_event(
        "PHASE4_TEST_EVENT",
        "SUCCESS",
        actor=TEST_USERNAME,
        details={"component": "security"},
    )

    response = client.get("/security/audit-events")

    assert response.status_code == 200
    assert any(
        event["event_type"] == "PHASE4_TEST_EVENT"
        for event in response.json()["events"]
    )


def test_global_audit_feed_is_denied_to_owner_even_with_security_read(client):
    from src.api.rbac_manager import create_user

    password = "Owner-Test-Password-2026!"
    owner = create_user(
        {"role": "SUPER_ADMIN", "username": TEST_USERNAME},
        "Audit Feed Owner",
        PasswordHash.recommended().hash(password),
        role="OWNER",
        permissions=["security:read"],
    )

    response = client.post(
        "/auth/login",
        headers={"Origin": "http://testserver"},
        json={"username": owner["user_id"], "password": password},
    )
    assert response.status_code == 200

    audit_response = client.get("/security/audit-events")
    assert audit_response.status_code == 403


def test_global_audit_feed_requires_authentication(client):
    response = client.get("/security/audit-events")
    assert response.status_code == 401


def test_audit_writer_redacts_nested_secrets_and_bounds_values(client):
    from src.api.observability_manager import (
        record_audit_event,
        get_audit_events,
    )

    record_audit_event(
        "PHASE4_REDACTION_TEST",
        "SUCCESS",
        details={
            "username": "safe-user",
            "password": "must-not-persist",
            "nested": {
                "access_token": "must-not-persist-either",
                "recovery_code": "123456-secret",
                "description": "safe detail",
            },
            "items": ["visible"] * 55,
        },
    )

    result = get_audit_events(event_type="PHASE4_REDACTION_TEST")
    event = result["events"][0]
    details = event["details"]

    assert details["username"] == "safe-user"
    assert details["password"] == "[REDACTED]"
    assert details["nested"]["access_token"] == "[REDACTED]"
    assert details["nested"]["recovery_code"] == "[REDACTED]"
    assert details["nested"]["description"] == "safe detail"
    assert details["items"][-1] == "[TRUNCATED]"

    serialized = str(details)
    assert "must-not-persist" not in serialized
    assert "123456-secret" not in serialized




def test_security_configuration_accepts_valid_environment(client):
    auth.validate_security_configuration()


def test_security_configuration_rejects_missing_admin_configuration(
    client, monkeypatch
):
    monkeypatch.delenv("CP_ADMIN_USERNAME")
    with pytest.raises(Exception):
        auth.validate_security_configuration()


def test_security_configuration_rejects_short_jwt_secret(
    client, monkeypatch
):
    monkeypatch.setenv("CP_JWT_SECRET", "too-short")
    with pytest.raises(RuntimeError, match="32 bytes"):
        auth.validate_security_configuration()


def test_security_configuration_rejects_invalid_password_hash(
    client, monkeypatch
):
    monkeypatch.setenv("CP_ADMIN_PASSWORD_HASH", "invalid-hash")
    with pytest.raises(RuntimeError, match="PASSWORD_HASH"):
        auth.validate_security_configuration()


def test_security_configuration_rejects_invalid_mfa_key(
    client, monkeypatch
):
    monkeypatch.setenv("CP_MFA_ENCRYPTION_KEY", "invalid-key")
    with pytest.raises(RuntimeError, match="MFA_ENCRYPTION_KEY"):
        auth.validate_security_configuration()


def test_security_configuration_rejects_ambiguous_cookie_setting(
    client, monkeypatch
):
    monkeypatch.setenv("CP_COOKIE_SECURE", "yes")
    with pytest.raises(RuntimeError, match="CP_COOKIE_SECURE"):
        auth.validate_security_configuration()


def test_security_configuration_rejects_invalid_allowed_origin(
    client, monkeypatch
):
    monkeypatch.setenv(
        "CP_ALLOWED_ORIGINS",
        "http://localhost:8080,https://untrusted.example/path",
    )
    with pytest.raises(RuntimeError, match="CP_ALLOWED_ORIGINS"):
        auth.validate_security_configuration()
