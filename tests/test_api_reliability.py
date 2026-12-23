import logging

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from cryptography.fernet import Fernet

from src.api import auth, database
from src.api.main import app


TEST_USERNAME = "cloudpilot_test_admin"
TEST_PASSWORD = "Test-Password-2026!"
TEST_JWT_SECRET = "test-only-jwt-secret-at-least-32-characters"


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
    monkeypatch.setenv("CP_AGENT_TOKEN", "test-only-agent-token")
    monkeypatch.setenv(
        "CP_MFA_ENCRYPTION_KEY", Fernet.generate_key().decode()
    )

    # Isolate this test from persistent application and MFA data.
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_FILE", tmp_path / "cloudpilot_test.db")

    database.initialize_database()
    from src.api.rbac_manager import initialize_rbac_tables
    from src.api.guest_access import initialize_guest_access_tables
    from src.api.mfa import initialize_mfa_tables
    initialize_rbac_tables()
    initialize_guest_access_tables()
    initialize_mfa_tables()

    with auth.login_rate_limiter._lock:
        auth.login_rate_limiter._attempts.clear()

    with TestClient(app, raise_server_exceptions=False) as test_client:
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


def test_unexpected_exception_returns_generic_500(client, monkeypatch):
    assert login(client).status_code == 200

    def raise_error():
        raise RuntimeError("Sensitive internal database details")

    monkeypatch.setattr("src.api.main.get_servers", raise_error)

    response = client.get("/servers")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "Sensitive internal database details" not in response.text


def test_unexpected_exception_is_logged(client, monkeypatch, caplog):
    assert login(client).status_code == 200

    def raise_error():
        raise RuntimeError("Test internal failure")

    monkeypatch.setattr("src.api.main.get_servers", raise_error)

    with caplog.at_level(logging.ERROR, logger="cloudpilot.api"):
        response = client.get("/servers")

    assert response.status_code == 500
    assert "GET /servers" in caplog.text
    assert "Test internal failure" in caplog.text


def test_public_health_endpoint_still_works(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_unauthenticated_request_keeps_401_response(client):
    response = client.get("/servers")

    assert response.status_code == 401
    assert response.json()["detail"] == "Administrator authentication required"