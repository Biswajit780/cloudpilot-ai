"""Temporary guest access management for CloudPilot AI."""

import hashlib
import hmac
import secrets
import uuid

from datetime import datetime, timezone

from fastapi import HTTPException, status

from src.api.database import get_connection


GUEST_MODULES = {
    "dashboard",
    "servers",
    "services",
    "forecasting",
    "network",
    "incidents",
    "operations",
    "notifications",
    "logs",
    "observability",
    "infrastructure",
    "security",
}

GUEST_ACTIONS = {"read", "write"}


def _utc_now():
    return datetime.now(timezone.utc)


def _parse_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Invalid ISO 8601 datetime.") from exc
    else:
        raise ValueError("A valid ISO 8601 datetime is required.")

    if parsed.tzinfo is None:
        raise ValueError("Datetime values must include a timezone.")

    return parsed.astimezone(timezone.utc)


def _iso(value):
    return _parse_datetime(value).isoformat()


def _key_hash(access_key):
    return hashlib.sha256(access_key.encode("utf-8")).hexdigest()


def _require_super_admin(actor):
    if not isinstance(actor, dict) or actor.get("role") != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin can manage guest accounts.",
        )


def _validate_permissions(permissions):
    if not isinstance(permissions, (list, tuple, set)):
        raise ValueError("Permissions must be a list.")

    normalized = set()

    for permission in permissions:
        if not isinstance(permission, str):
            raise ValueError("Invalid permission.")

        parts = permission.split(":")
        if len(parts) != 2:
            raise ValueError(f"Invalid permission: {permission}")

        module, action = parts

        if module not in GUEST_MODULES or action not in GUEST_ACTIONS:
            raise ValueError(f"Permission is not allowed for guests: {permission}")

        normalized.add(permission)

    return sorted(normalized)


def _validate_window(starts_at, expires_at):
    start = _parse_datetime(starts_at)
    expiry = _parse_datetime(expires_at)

    if expiry <= start:
        raise ValueError("Expiry must be later than the start time.")

    return start.isoformat(), expiry.isoformat()


def initialize_guest_access_tables():
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS cp_guest_accounts (
                guest_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                access_key_hash TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'ACTIVE'
                    CHECK(status IN ('ACTIVE', 'REVOKED')),
                starts_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                session_version INTEGER NOT NULL DEFAULT 1,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_login TEXT
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS cp_guest_permissions (
                guest_id TEXT NOT NULL,
                module TEXT NOT NULL,
                action TEXT NOT NULL CHECK(action IN ('read', 'write')),
                PRIMARY KEY (guest_id, module, action),
                FOREIGN KEY (guest_id)
                    REFERENCES cp_guest_accounts(guest_id)
                    ON DELETE CASCADE
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_cp_guest_key_hash
            ON cp_guest_accounts(access_key_hash)
            """
        )


def create_guest(
    actor,
    display_name,
    starts_at,
    expires_at,
    permissions,
    description="",
):
    _require_super_admin(actor)

    display_name = str(display_name or "").strip()
    if not display_name or len(display_name) > 100:
        raise ValueError("Guest name must contain 1–100 characters.")

    description = str(description or "").strip()
    if len(description) > 500:
        raise ValueError("Description cannot exceed 500 characters.")

    start, expiry = _validate_window(starts_at, expires_at)
    permissions = _validate_permissions(permissions)

    guest_id = str(uuid.uuid4())
    access_key = secrets.token_urlsafe(32)
    now = _utc_now().isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO cp_guest_accounts (
                guest_id, display_name, description, access_key_hash,
                status, starts_at, expires_at, session_version,
                created_by, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, 1, ?, ?, ?)
            """,
            (
                guest_id,
                display_name,
                description,
                _key_hash(access_key),
                start,
                expiry,
                actor.get("user_id") or actor.get("username"),
                now,
                now,
            ),
        )

        for permission in permissions:
            module, action = permission.split(":")
            connection.execute(
                """
                INSERT INTO cp_guest_permissions (guest_id, module, action)
                VALUES (?, ?, ?)
                """,
                (guest_id, module, action),
            )

    return {
        "guest_id": guest_id,
        "display_name": display_name,
        "access_key": access_key,
        "starts_at": start,
        "expires_at": expiry,
        "permissions": permissions,
        "status": "SCHEDULED" if _parse_datetime(start) > _utc_now() else "ACTIVE",
    }


def get_guest_permissions(guest_id):
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT module, action
            FROM cp_guest_permissions
            WHERE guest_id = ?
            ORDER BY module, action
            """,
            (guest_id,),
        ).fetchall()

    return [f"{row['module']}:{row['action']}" for row in rows]


def _effective_status(guest):
    if guest["status"] == "REVOKED":
        return "REVOKED"

    now = _utc_now()
    start = _parse_datetime(guest["starts_at"])
    expiry = _parse_datetime(guest["expires_at"])

    if now < start:
        return "SCHEDULED"
    if now >= expiry:
        return "EXPIRED"

    return "ACTIVE"


def get_guest_for_session(guest_id):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT guest_id, display_name, description, status,
                   starts_at, expires_at, session_version, last_login
            FROM cp_guest_accounts
            WHERE guest_id = ?
            """,
            (guest_id,),
        ).fetchone()

    if not row:
        return None

    guest = dict(row)
    if _effective_status(guest) != "ACTIVE":
        return None

    return guest


def authenticate_guest(access_key):
    if not isinstance(access_key, str) or not access_key.strip():
        return None

    supplied_hash = _key_hash(access_key.strip())

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT guest_id, display_name, description, status,
                   starts_at, expires_at, session_version
            FROM cp_guest_accounts
            WHERE access_key_hash = ?
            """,
            (supplied_hash,),
        ).fetchone()

        if not row:
            return None

        guest = dict(row)
        if _effective_status(guest) != "ACTIVE":
            return None

        connection.execute(
            """
            UPDATE cp_guest_accounts
            SET last_login = ?
            WHERE guest_id = ?
            """,
            (_utc_now().isoformat(), guest["guest_id"]),
        )

    return guest


def list_guests(actor):
    _require_super_admin(actor)

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT guest_id, display_name, description, status,
                   starts_at, expires_at, session_version,
                   created_by, created_at, updated_at, last_login
            FROM cp_guest_accounts
            ORDER BY created_at DESC
            """
        ).fetchall()

    guests = []
    for row in rows:
        guest = dict(row)
        guest["effective_status"] = _effective_status(guest)
        guest["permissions"] = get_guest_permissions(guest["guest_id"])
        guests.append(guest)

    return guests


def update_guest(
    actor,
    guest_id,
    display_name=None,
    description=None,
    starts_at=None,
    expires_at=None,
    permissions=None,
):
    _require_super_admin(actor)

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT display_name, description, starts_at, expires_at
            FROM cp_guest_accounts
            WHERE guest_id = ?
            """,
            (guest_id,),
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Guest account not found.")

        current = dict(row)

        new_name = current["display_name"] if display_name is None else str(display_name).strip()
        new_description = current["description"] if description is None else str(description).strip()

        if not new_name or len(new_name) > 100:
            raise ValueError("Guest name must contain 1–100 characters.")
        if len(new_description) > 500:
            raise ValueError("Description cannot exceed 500 characters.")

        start, expiry = _validate_window(
            starts_at if starts_at is not None else current["starts_at"],
            expires_at if expires_at is not None else current["expires_at"],
        )

        validated_permissions = (
            _validate_permissions(permissions) if permissions is not None else None
        )

        connection.execute(
            """
            UPDATE cp_guest_accounts
            SET display_name = ?, description = ?,
                starts_at = ?, expires_at = ?,
                session_version = session_version + 1,
                updated_at = ?
            WHERE guest_id = ?
            """,
            (
                new_name,
                new_description,
                start,
                expiry,
                _utc_now().isoformat(),
                guest_id,
            ),
        )

        if validated_permissions is not None:
            connection.execute(
                "DELETE FROM cp_guest_permissions WHERE guest_id = ?",
                (guest_id,),
            )

            for permission in validated_permissions:
                module, action = permission.split(":")
                connection.execute(
                    """
                    INSERT INTO cp_guest_permissions (guest_id, module, action)
                    VALUES (?, ?, ?)
                    """,
                    (guest_id, module, action),
                )

    return {
        "guest_id": guest_id,
        "display_name": new_name,
        "starts_at": start,
        "expires_at": expiry,
        "permissions": (
            validated_permissions
            if validated_permissions is not None
            else get_guest_permissions(guest_id)
        ),
        "updated": True,
    }


def revoke_guest(actor, guest_id):
    _require_super_admin(actor)

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE cp_guest_accounts
            SET status = 'REVOKED',
                session_version = session_version + 1,
                updated_at = ?
            WHERE guest_id = ? AND status != 'REVOKED'
            """,
            (_utc_now().isoformat(), guest_id),
        )

        if cursor.rowcount == 0:
            exists = connection.execute(
                "SELECT 1 FROM cp_guest_accounts WHERE guest_id = ?",
                (guest_id,),
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Guest account not found.")

    return {"guest_id": guest_id, "status": "REVOKED"}


def regenerate_guest_key(actor, guest_id):
    _require_super_admin(actor)

    new_key = secrets.token_urlsafe(32)

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE cp_guest_accounts
            SET access_key_hash = ?,
                session_version = session_version + 1,
                updated_at = ?
            WHERE guest_id = ? AND status = 'ACTIVE'
            """,
            (_key_hash(new_key), _utc_now().isoformat(), guest_id),
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Active guest account not found.",
            )

    return {"guest_id": guest_id, "access_key": new_key}
