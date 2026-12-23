from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from src.api import database
from src.api import guest_access as guests


ADMIN = {"role": "SUPER_ADMIN", "user_id": "test-admin"}
OWNER = {"role": "OWNER", "user_id": "test-owner"}


@pytest.fixture
def guest_db(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    monkeypatch.setattr(database, "DATA_DIR", data_dir)
    monkeypatch.setattr(database, "DB_FILE", data_dir / "test.db")

    guests.initialize_guest_access_tables()
    return data_dir / "test.db"


def window(start_delta=-timedelta(minutes=1), end_delta=timedelta(hours=2)):
    now = datetime.now(timezone.utc)
    return (
        (now + start_delta).isoformat(),
        (now + end_delta).isoformat(),
    )


def create_sample(**overrides):
    start, expiry = window()
    values = {
        "actor": ADMIN,
        "display_name": "Temporary Auditor",
        "description": "Temporary read-only access",
        "starts_at": start,
        "expires_at": expiry,
        "permissions": ["dashboard:read", "servers:read"],
    }
    values.update(overrides)
    return guests.create_guest(**values)


def test_guest_tables_initialize(guest_db):
    with database.get_connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()
        }

    assert "cp_guest_accounts" in tables
    assert "cp_guest_permissions" in tables


def test_create_guest_stores_only_hashed_key(guest_db):
    created = create_sample()

    assert created["access_key"]
    assert len(created["access_key"]) > 30

    with database.get_connection() as connection:
        row = connection.execute(
            "SELECT access_key_hash FROM cp_guest_accounts WHERE guest_id = ?",
            (created["guest_id"],),
        ).fetchone()

    assert row["access_key_hash"] != created["access_key"]
    assert row["access_key_hash"] == guests._key_hash(created["access_key"])


def test_guest_authentication_and_permissions(guest_db):
    created = create_sample()

    authenticated = guests.authenticate_guest(created["access_key"])

    assert authenticated is not None
    assert authenticated["guest_id"] == created["guest_id"]
    assert guests.get_guest_permissions(created["guest_id"]) == [
        "dashboard:read",
        "servers:read",
    ]


def test_invalid_key_is_rejected(guest_db):
    create_sample()

    assert guests.authenticate_guest("not-a-valid-access-key") is None


def test_scheduled_guest_cannot_authenticate(guest_db):
    start, expiry = window(
        start_delta=timedelta(hours=1),
        end_delta=timedelta(hours=3),
    )
    created = create_sample(starts_at=start, expires_at=expiry)

    assert guests.authenticate_guest(created["access_key"]) is None
    assert guests.get_guest_for_session(created["guest_id"]) is None


def test_expired_guest_cannot_authenticate(guest_db):
    start, expiry = window(
        start_delta=-timedelta(hours=3),
        end_delta=-timedelta(hours=1),
    )
    created = create_sample(starts_at=start, expires_at=expiry)

    assert guests.authenticate_guest(created["access_key"]) is None
    assert guests.get_guest_for_session(created["guest_id"]) is None


def test_edit_invalidates_existing_session_and_changes_permissions(guest_db):
    created = create_sample()
    before = guests.get_guest_for_session(created["guest_id"])

    updated = guests.update_guest(
        ADMIN,
        created["guest_id"],
        display_name="Updated Guest",
        permissions=["incidents:read"],
    )

    after = guests.get_guest_for_session(created["guest_id"])

    assert updated["display_name"] == "Updated Guest"
    assert after["session_version"] == before["session_version"] + 1
    assert guests.get_guest_permissions(created["guest_id"]) == ["incidents:read"]


def test_revoke_and_regenerate_key(guest_db):
    created = create_sample()
    regenerated = guests.regenerate_guest_key(ADMIN, created["guest_id"])

    assert regenerated["access_key"] != created["access_key"]
    assert guests.authenticate_guest(created["access_key"]) is None
    assert guests.authenticate_guest(regenerated["access_key"]) is not None

    guests.revoke_guest(ADMIN, created["guest_id"])

    assert guests.authenticate_guest(regenerated["access_key"]) is None
    assert guests.get_guest_for_session(created["guest_id"]) is None


def test_owner_cannot_manage_guest_accounts(guest_db):
    with pytest.raises(HTTPException) as error:
        create_sample(actor=OWNER)

    assert error.value.status_code == 403


def test_invalid_permission_and_time_window_are_rejected(guest_db):
    start, expiry = window()

    with pytest.raises(ValueError):
        create_sample(permissions=["users:manage"])

    with pytest.raises(ValueError):
        create_sample(starts_at=expiry, expires_at=start)
