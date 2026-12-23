
import pytest

from src.api import database
from src.api import rbac_manager as rbac


SUPER = {"role": "SUPER_ADMIN", "username": "test-admin"}


@pytest.fixture
def rbac_db(tmp_path, monkeypatch):
    db_file = tmp_path / "rbac-test.db"
    monkeypatch.setattr(database, "DB_FILE", db_file)
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(rbac, "_audit", lambda *args, **kwargs: None)

    rbac.initialize_rbac_tables()
    return db_file


@pytest.fixture
def accounts(rbac_db):
    owner_a = rbac.create_user(
        SUPER, "Owner A", "test-hash-a",
        role="OWNER",
        permissions=["servers:read", "incidents:read"],
    )
    owner_b = rbac.create_user(
        SUPER, "Owner B", "test-hash-b",
        role="OWNER",
        permissions=["logs:read"],
    )

    user_a = rbac.create_user(
        SUPER, "User A", "test-hash-user-a",
        role="USER",
        owner_id=owner_a["user_id"],
        permissions=["servers:read"],
    )
    user_b = rbac.create_user(
        SUPER, "User B", "test-hash-user-b",
        role="USER",
        owner_id=owner_b["user_id"],
        permissions=["logs:read"],
    )

    return {
        "owner_a": owner_a,
        "owner_b": owner_b,
        "user_a": user_a,
        "user_b": user_b,
        "actor_a": {
            "role": "OWNER",
            "user_id": owner_a["user_id"],
            "username": "Owner A",
        },
        "actor_b": {
            "role": "OWNER",
            "user_id": owner_b["user_id"],
            "username": "Owner B",
        },
    }


def test_group_permissions_are_inherited(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "NOC Team", "Monitoring access",
        ["servers:read", "incidents:read"],
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])

    effective = rbac.get_effective_permissions(user["user_id"])
    assert "servers:read" in effective
    assert "incidents:read" in effective


def test_removing_member_preserves_direct_permissions(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "Incident Team", permissions=["incidents:read"]
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])

    assert "incidents:read" in rbac.get_effective_permissions(
        user["user_id"]
    )

    rbac.remove_group_member(owner, group["group_id"], user["user_id"])

    effective = rbac.get_effective_permissions(user["user_id"])
    assert "servers:read" in effective
    assert "incidents:read" not in effective


def test_disabled_group_stops_granting_permissions(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "Network Team", permissions=["incidents:read"]
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])

    rbac.set_group_status(owner, group["group_id"], False)

    assert "incidents:read" not in rbac.get_effective_permissions(
        user["user_id"]
    )


def test_owner_cannot_manage_another_owners_group(accounts):
    group = rbac.create_group(
        accounts["actor_b"], "Private Group",
        permissions=["logs:read"],
    )

    with pytest.raises(PermissionError):
        rbac.get_group(accounts["actor_a"], group["group_id"])


def test_owner_cannot_add_another_owners_user(accounts):
    group = rbac.create_group(
        accounts["actor_a"], "Team A",
        permissions=["servers:read"],
    )

    with pytest.raises(PermissionError):
        rbac.add_group_member(
            accounts["actor_a"],
            group["group_id"],
            accounts["user_b"]["user_id"],
        )


def test_owner_cannot_create_group_outside_delegation(accounts):
    with pytest.raises(PermissionError):
        rbac.create_group(
            accounts["actor_a"], "Unauthorized",
            permissions=["security:write"],
        )


def test_group_cannot_grant_user_management(accounts):
    with pytest.raises(PermissionError):
        rbac.create_group(
            SUPER, "Privilege Escalation",
            permissions=["users:manage"],
        )


def test_regular_user_cannot_create_group(accounts):
    user_actor = {
        "role": "USER",
        "user_id": accounts["user_a"]["user_id"],
    }

    with pytest.raises(PermissionError):
        rbac.create_group(
            user_actor, "Unauthorized",
            permissions=["servers:read"],
        )


def test_global_group_is_still_limited_by_owner_delegation(accounts):
    user = accounts["user_a"]

    global_group = rbac.create_group(
        SUPER, "Global Security",
        permissions=["security:read"],
    )
    rbac.add_group_member(
        SUPER, global_group["group_id"], user["user_id"]
    )

    assert "security:read" not in rbac.get_effective_permissions(
        user["user_id"]
    )


def test_owner_delegation_reduction_removes_direct_and_inherited_access(
    accounts,
):
    owner_id = accounts["owner_a"]["user_id"]
    user_id = accounts["user_a"]["user_id"]
    owner_actor = accounts["actor_a"]

    group = rbac.create_group(
        owner_actor, "Incident Team",
        permissions=["incidents:read"],
    )
    rbac.add_group_member(owner_actor, group["group_id"], user_id)

    assert "incidents:read" in rbac.get_effective_permissions(user_id)

    # Super Admin reduces the Owner's delegated permission scope.
    rbac.update_user(
        SUPER, owner_id,
        permissions=["servers:read"],
    )

    effective = rbac.get_effective_permissions(user_id)
    assert "servers:read" in effective
    assert "incidents:read" not in effective


def test_session_revocation_increments_session_version(accounts):
    user_id = accounts["user_a"]["user_id"]
    before = rbac.get_user_for_auth(user_id)["session_version"]

    result = rbac.revoke_user_sessions(SUPER, user_id)

    after = rbac.get_user_for_auth(user_id)["session_version"]
    assert result["sessions_revoked"] is True
    assert after == before + 1


def test_owner_cannot_revoke_another_owners_user_sessions(accounts):
    with pytest.raises(PermissionError):
        rbac.revoke_user_sessions(
            accounts["actor_a"],
            accounts["user_b"]["user_id"],
        )


def test_disabled_user_cannot_authenticate(accounts):
    user_id = accounts["user_a"]["user_id"]
    rbac.set_user_status(SUPER, user_id, False)

    user = rbac.get_user_for_auth(user_id)
    assert user["status"] == "DISABLED"



def test_metrics_endpoint_uses_dashboard_read_permission(monkeypatch):
    from src.api import auth

    monkeypatch.setattr(
        rbac, "has_permission",
        lambda identity, permission: permission == "dashboard:read",
    )

    identity = {"role": "USER", "user_id": "CP-TEST01"}
    assert auth.permission_for_request("/metrics", "GET", identity) is None


def test_metrics_endpoint_denied_without_dashboard_read_permission(monkeypatch):
    from fastapi import HTTPException
    from src.api import auth

    monkeypatch.setattr(rbac, "has_permission", lambda *args: False)
    identity = {"role": "USER", "user_id": "CP-TEST02"}

    try:
        auth.permission_for_request("/metrics", "GET", identity)
    except HTTPException as exc:
        assert exc.status_code == 403
        assert exc.detail == "Permission required: dashboard:read"
    else:
        raise AssertionError("Expected permission denial")


def test_deleting_group_revokes_inherited_permissions_and_preserves_direct(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "Delete Test Team", permissions=["incidents:read"]
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])

    assert "incidents:read" in rbac.get_effective_permissions(user["user_id"])

    result = rbac.delete_group(owner, group["group_id"])

    assert result["deleted"] is True
    effective = rbac.get_effective_permissions(user["user_id"])
    assert "incidents:read" not in effective
    assert "servers:read" in effective

    with database.get_connection() as connection:
        membership = connection.execute(
            "SELECT 1 FROM cp_user_groups WHERE group_id=?",
            (group["group_id"],),
        ).fetchone()
        group_permissions = connection.execute(
            "SELECT 1 FROM cp_group_permissions WHERE group_id=?",
            (group["group_id"],),
        ).fetchone()
        deleted_group = connection.execute(
            "SELECT status, deleted_at FROM cp_groups WHERE group_id=?",
            (group["group_id"],),
        ).fetchone()

    # Recycle Bin retains relationships and permissions for restoration.
    assert membership is not None
    assert group_permissions is not None
    assert deleted_group["status"] == "DISABLED"
    assert deleted_group["deleted_at"] is not None


def test_list_users_includes_group_and_inherited_permissions(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "Visible NOC Team", permissions=["incidents:read"]
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])

    listed = rbac.list_users(owner)
    item = next(entry for entry in listed if entry["user_id"] == user["user_id"])

    assert item["permissions"] == ["servers:read"]
    assert any(entry["group_id"] == group["group_id"] for entry in item["groups"])
    assert "incidents:read" in item["inherited_permissions"]
    assert "servers:read" in item["effective_permissions"]
    assert "incidents:read" in item["effective_permissions"]


def test_deleted_group_can_be_restored_with_memberships_and_permissions(accounts):
    owner = accounts["actor_a"]
    user = accounts["user_a"]

    group = rbac.create_group(
        owner, "Recoverable Team", permissions=["incidents:read"]
    )
    rbac.add_group_member(owner, group["group_id"], user["user_id"])
    rbac.delete_group(owner, group["group_id"])

    result = rbac.restore_recycle_bin_group(SUPER, group["group_id"])

    assert result["restored"] is True
    assert result["status"] == "ACTIVE"
    assert "incidents:read" in rbac.get_effective_permissions(user["user_id"])


def test_deleted_user_can_be_restored_disabled(accounts):
    user_id = accounts["user_a"]["user_id"]

    result = rbac.delete_user(SUPER, user_id)
    assert result["deleted"] is True
    assert rbac.get_effective_permissions(user_id) == []

    restored = rbac.restore_recycle_bin_user(SUPER, user_id)

    assert restored["restored"] is True
    assert restored["status"] == "DISABLED"
    assert rbac.get_effective_permissions(user_id) == []


def test_owner_cannot_be_deleted_while_deleted_group_exists(accounts):
    owner = accounts["actor_a"]
    owner_id = owner["user_id"]

    group = rbac.create_group(
        owner, "Retained Dependent Group",
        permissions=["incidents:read"],
    )
    rbac.delete_group(owner, group["group_id"])

    with pytest.raises(ValueError, match="Owner still has"):
        rbac.delete_user(SUPER, owner_id)
