import pytest
from fastapi import HTTPException

from src.api import auth
from src.api import guest_access


GUEST = {
    "role": "GUEST",
    "guest_id": "guest-test-001",
    "user_id": None,
}


def test_guest_can_access_own_session_endpoints():
    assert auth.permission_for_request("/auth/me", "GET", GUEST) is None
    assert auth.permission_for_request("/auth/logout", "POST", GUEST) is None


@pytest.mark.parametrize(
    "path",
    [
        "/auth/change-password",
        "/auth/session-settings",
        "/admin/guests",
        "/admin/users",
        "/admin/groups",
        "/admin/recycle-bin",
    ],
)
def test_guest_cannot_access_auth_or_admin_endpoints(path):
    with pytest.raises(HTTPException) as error:
        auth.permission_for_request(path, "GET", GUEST)

    assert error.value.status_code == 403


def test_guest_can_access_assigned_read_permission(monkeypatch):
    monkeypatch.setattr(
        guest_access,
        "get_guest_permissions",
        lambda guest_id: ["dashboard:read"],
    )

    assert auth.permission_for_request("/dashboard", "GET", GUEST) is None


def test_guest_cannot_access_unassigned_module(monkeypatch):
    monkeypatch.setattr(
        guest_access,
        "get_guest_permissions",
        lambda guest_id: ["dashboard:read"],
    )

    with pytest.raises(HTTPException) as error:
        auth.permission_for_request("/servers", "GET", GUEST)

    assert error.value.status_code == 403


def test_guest_write_requires_explicit_write_permission(monkeypatch):
    monkeypatch.setattr(
        guest_access,
        "get_guest_permissions",
        lambda guest_id: ["servers:read"],
    )

    with pytest.raises(HTTPException) as error:
        auth.permission_for_request("/servers", "POST", GUEST)

    assert error.value.status_code == 403


def test_guest_can_write_when_explicitly_assigned(monkeypatch):
    monkeypatch.setattr(
        guest_access,
        "get_guest_permissions",
        lambda guest_id: ["servers:write"],
    )

    assert auth.permission_for_request("/servers", "POST", GUEST) is None


def test_super_admin_permission_bypass_is_preserved():
    admin = {"role": "SUPER_ADMIN"}

    assert auth.permission_for_request("/admin/guests", "GET", admin) is None
    assert auth.permission_for_request("/auth/change-password", "POST", admin) is None
