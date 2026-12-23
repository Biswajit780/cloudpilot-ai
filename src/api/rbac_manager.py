"""Database-backed role and permission management for CloudPilot AI."""

from datetime import datetime, timezone, timedelta
from math import ceil
import sqlite3

from src.api.database import get_connection


ROLES = {"OWNER", "USER"}
SUPER_ADMIN_ROLE = "SUPER_ADMIN"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _audit(event_type, actor, target=None, details=None):
    try:
        from src.api.observability_manager import record_audit_event

        record_audit_event(
            event_type,
            "SUCCESS",
            actor=(actor or {}).get("username")
            or (actor or {}).get("user_id")
            or "system",
            details={
                "target_user_id": target,
                **(details or {}),
            },
        )
    except Exception:
        # Audit failures must be visible in application logs, but must not
        # silently corrupt the account-management transaction.
        import logging
        logging.getLogger(__name__).exception("RBAC audit event failed")


def initialize_rbac_tables():
    """Create RBAC tables safely; existing application tables are untouched."""
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_users (
                user_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('OWNER', 'USER')),
                status TEXT NOT NULL DEFAULT 'ACTIVE'
                    CHECK(status IN ('ACTIVE', 'DISABLED')),
                owner_id TEXT,
                created_by TEXT NOT NULL,
                force_password_change INTEGER NOT NULL DEFAULT 1,
                session_version INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_login TEXT,
                FOREIGN KEY(owner_id) REFERENCES cp_users(user_id)
                    ON DELETE RESTRICT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_user_permissions (
                user_id TEXT NOT NULL,
                permission TEXT NOT NULL,
                granted_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(user_id, permission),
                FOREIGN KEY(user_id) REFERENCES cp_users(user_id)
                    ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_user_id_sequence (
                sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_groups (
                group_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ACTIVE'
                    CHECK(status IN ('ACTIVE', 'DISABLED')),
                owner_id TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(owner_id, name),
                FOREIGN KEY(owner_id) REFERENCES cp_users(user_id)
                    ON DELETE RESTRICT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_group_permissions (
                group_id TEXT NOT NULL,
                permission TEXT NOT NULL,
                granted_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(group_id, permission),
                FOREIGN KEY(group_id) REFERENCES cp_groups(group_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_user_groups (
                user_id TEXT NOT NULL,
                group_id TEXT NOT NULL,
                added_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(user_id, group_id),
                FOREIGN KEY(user_id) REFERENCES cp_users(user_id)
                    ON DELETE CASCADE,
                FOREIGN KEY(group_id) REFERENCES cp_groups(group_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_group_id_sequence (
                sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL
            )
        """)

        # Recycle Bin metadata; existing account and relationship rows
        # remain intact until their 60-day retention period expires.
        for table in ("cp_users", "cp_groups"):
            columns = {
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }
            for column, definition in (
                ("deleted_at", "TEXT"),
                ("deleted_by", "TEXT"),
                ("status_before_delete", "TEXT"),
            ):
                if column not in columns:
                    connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                    )

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_users_deleted
            ON cp_users(deleted_at)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_groups_deleted
            ON cp_groups(deleted_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_groups_owner
            ON cp_groups(owner_id, status)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_user_groups_group
            ON cp_user_groups(group_id, user_id)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_users_owner
            ON cp_users(owner_id, status)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_users_role
            ON cp_users(role, status)
        """)


def is_super_admin(actor):
    return bool(actor and actor.get("role") == SUPER_ADMIN_ROLE)


def _require_super_admin(actor):
    if not is_super_admin(actor):
        raise PermissionError("Only the Super Admin can perform this action.")


def _require_actor(actor):
    if not actor or actor.get("role") not in {
        SUPER_ADMIN_ROLE, "OWNER", "USER"
    }:
        raise PermissionError("Authentication is required.")


def get_user(user_id):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT user_id, display_name, role, status, owner_id,
                   created_by, force_password_change, session_version,
                   created_at, updated_at, last_login
            FROM cp_users WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        if not row:
            return None

        user = dict(row)
        permissions = connection.execute(
            """
            SELECT permission FROM cp_user_permissions
            WHERE user_id = ? ORDER BY permission
            """,
            (user_id,),
        ).fetchall()
        user["permissions"] = [item["permission"] for item in permissions]
        return user


def get_user_for_auth(user_id):
    """Return authentication fields; caller must verify the password hash."""
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT user_id, display_name, password_hash, role, status,
                   owner_id, force_password_change, session_version
            FROM cp_users WHERE user_id = ? AND deleted_at IS NULL
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None


def list_users(actor):
    _require_actor(actor)

    with get_connection() as connection:
        if is_super_admin(actor):
            rows = connection.execute("""
                SELECT user_id, display_name, role, status, owner_id,
                       created_by, force_password_change, session_version,
                       created_at, updated_at, last_login
                FROM cp_users WHERE deleted_at IS NULL ORDER BY created_at DESC
            """).fetchall()
        elif actor["role"] == "OWNER":
            rows = connection.execute("""
                SELECT user_id, display_name, role, status, owner_id,
                       created_by, force_password_change, session_version,
                       created_at, updated_at, last_login
                FROM cp_users
                WHERE owner_id = ? AND role = 'USER' AND deleted_at IS NULL
                ORDER BY created_at DESC
            """, (actor["user_id"],)).fetchall()
        else:
            raise PermissionError("You cannot manage user accounts.")

    result = []
    with get_connection() as connection:
        for row in rows:
            item = dict(row)
            user_id = item["user_id"]
            item["permissions"] = get_permissions(user_id)

            group_rows = connection.execute("""
                SELECT g.group_id, g.name, g.status
                FROM cp_user_groups ug
                JOIN cp_groups g ON g.group_id = ug.group_id
                WHERE ug.user_id = ?
                ORDER BY g.name
            """, (user_id,)).fetchall()

            item["groups"] = [dict(group) for group in group_rows]

            inherited_rows = connection.execute("""
                SELECT DISTINCT gp.permission
                FROM cp_user_groups ug
                JOIN cp_groups g ON g.group_id = ug.group_id
                JOIN cp_group_permissions gp ON gp.group_id = g.group_id
                WHERE ug.user_id = ? AND g.status = 'ACTIVE'
                ORDER BY gp.permission
            """, (user_id,)).fetchall()

            inherited = {entry["permission"] for entry in inherited_rows}
            inherited.discard("users:manage")

            # Owners do not inherit group permissions. Regular users can
            # inherit only permissions currently delegated by their Owner.
            if item["role"] == "OWNER":
                inherited.clear()
            elif item.get("owner_id"):
                delegated_rows = connection.execute("""
                    SELECT permission FROM cp_user_permissions
                    WHERE user_id = ?
                """, (item["owner_id"],)).fetchall()
                delegated = {entry["permission"] for entry in delegated_rows}
                inherited.intersection_update(delegated)

            item["inherited_permissions"] = sorted(inherited)
            item["effective_permissions"] = get_effective_permissions(user_id)
            result.append(item)

    return result


def get_permissions(user_id):
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT permission FROM cp_user_permissions
            WHERE user_id = ? ORDER BY permission
            """,
            (user_id,),
        ).fetchall()
    return [row["permission"] for row in rows]


def get_effective_permissions(user_id):
    """Resolve permissions while enforcing the Owner's current delegation."""
    with get_connection() as connection:
        user = connection.execute(
            "SELECT role, owner_id, status, deleted_at FROM cp_users WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not user or user["status"] != "ACTIVE" or user["deleted_at"]:
            return []

        direct_rows = connection.execute(
            "SELECT permission FROM cp_user_permissions WHERE user_id=?",
            (user_id,),
        ).fetchall()
        direct = {row["permission"] for row in direct_rows}

        if user["role"] == "OWNER":
            return sorted(direct)

        rows = connection.execute("""
            SELECT DISTINCT gp.permission
            FROM cp_user_groups ug
            JOIN cp_groups g ON g.group_id=ug.group_id
            JOIN cp_group_permissions gp ON gp.group_id=g.group_id
            WHERE ug.user_id=? AND g.status='ACTIVE'
        """, (user_id,)).fetchall()
        inherited = {row["permission"] for row in rows}

        if user["owner_id"]:
            owner_rows = connection.execute(
                "SELECT permission FROM cp_user_permissions WHERE user_id=?",
                (user["owner_id"],),
            ).fetchall()
            delegated = {row["permission"] for row in owner_rows}
            direct.intersection_update(delegated)
            inherited.intersection_update(delegated)

    inherited.discard("users:manage")
    direct.discard("users:manage")
    return sorted(direct | inherited)


def has_permission(actor, permission):
    if is_super_admin(actor):
        return True
    if not actor or actor.get("role") not in {"OWNER", "USER"}:
        return False
    return permission in get_effective_permissions(actor["user_id"])


def _validate_permissions(permissions):
    if not isinstance(permissions, (list, tuple, set)):
        raise ValueError("Permissions must be a list.")
    normalized = set()
    for permission in permissions:
        if not isinstance(permission, str):
            raise ValueError("Invalid permission.")
        permission = permission.strip().lower()
        parts = permission.split(":")
        if len(parts) != 2 or not all(parts):
            raise ValueError(
                f"Invalid permission '{permission}'. Use module:action."
            )
        if len(permission) > 100:
            raise ValueError("Permission is too long.")
        normalized.add(permission)
    return sorted(normalized)


def _check_delegation(connection, actor, role, owner_id, permissions):
    if is_super_admin(actor):
        if role == "OWNER" and owner_id is not None:
            raise ValueError("An Owner account cannot have a parent Owner.")
        if role == "USER" and owner_id:
            owner = connection.execute(
                "SELECT role, status FROM cp_users WHERE user_id = ?",
                (owner_id,),
            ).fetchone()
            if not owner or owner["role"] != "OWNER":
                raise ValueError("The selected Owner does not exist.")
            if owner["status"] != "ACTIVE":
                raise ValueError("Cannot assign a user to a disabled Owner.")
        return

    if actor.get("role") != "OWNER":
        raise PermissionError("You cannot create accounts.")

    if role != "USER":
        raise PermissionError("Owners can create regular users only.")

    if owner_id != actor.get("user_id"):
        raise PermissionError("Owners can create users only under themselves.")

    delegated = set(
        row["permission"]
        for row in connection.execute(
            """
            SELECT permission FROM cp_user_permissions WHERE user_id = ?
            """,
            (actor["user_id"],),
        ).fetchall()
    )
    if not set(permissions).issubset(delegated):
        raise PermissionError(
            "You cannot grant permissions outside your delegated scope."
        )


def create_user(actor, display_name, password_hash, role="USER",
                permissions=None, owner_id=None):
    _require_actor(actor)
    role = str(role).upper()
    if role not in ROLES:
        raise ValueError("Role must be OWNER or USER.")

    display_name = str(display_name).strip()
    if not display_name or len(display_name) > 100:
        raise ValueError("Display name must contain 1–100 characters.")
    if not password_hash:
        raise ValueError("A password hash is required.")

    permissions = _validate_permissions(permissions or [])
    if role == "OWNER":
        permissions = sorted(set(permissions) | {"users:manage"})
    now = _now()

    with get_connection() as connection:
        _check_delegation(
            connection, actor, role, owner_id, permissions
        )

        connection.execute(
            "INSERT INTO cp_user_id_sequence(created_at) VALUES (?)",
            (now,),
        )
        sequence = connection.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]
        user_id = f"CP-{sequence:06d}"

        connection.execute("""
            INSERT INTO cp_users (
                user_id, display_name, password_hash, role, status,
                owner_id, created_by, force_password_change,
                session_version, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, 1, 0, ?, ?)
        """, (
            user_id, display_name, password_hash, role, owner_id,
            actor.get("user_id") or actor.get("username") or "SUPER_ADMIN",
            now, now,
        ))

        for permission in permissions:
            connection.execute("""
                INSERT INTO cp_user_permissions
                    (user_id, permission, granted_by, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                user_id, permission,
                actor.get("user_id") or "SUPER_ADMIN", now,
            ))

    _audit("RBAC_USER_CREATED", actor, user_id, {
        "role": role,
        "owner_id": owner_id,
        "permission_count": len(permissions),
    })
    return get_user(user_id)


def _managed_user(connection, actor, target_id):
    row = connection.execute(
        """
        SELECT user_id, role, status, owner_id, deleted_at
        FROM cp_users WHERE user_id = ?
        """,
        (target_id,),
    ).fetchone()

    if not row or row["deleted_at"]:
        raise ValueError("User not found.")

    if is_super_admin(actor):
        return row

    if actor.get("role") == "OWNER":
        if row["role"] != "USER" or row["owner_id"] != actor["user_id"]:
            raise PermissionError(
                "You can manage only your own regular users."
            )
        return row

    raise PermissionError("You cannot manage user accounts.")


def update_user(actor, target_id, display_name=None, permissions=None):
    _require_actor(actor)
    now = _now()

    with get_connection() as connection:
        target = _managed_user(connection, actor, target_id)

        if target["user_id"] == actor.get("user_id"):
            raise PermissionError("You cannot manage your own account here.")

        if display_name is not None:
            display_name = str(display_name).strip()
            if not display_name or len(display_name) > 100:
                raise ValueError("Invalid display name.")
            connection.execute(
                "UPDATE cp_users SET display_name=?, updated_at=? "
                "WHERE user_id=?",
                (display_name, now, target_id),
            )

        if permissions is not None:
            new_permissions = _validate_permissions(permissions)
            if not is_super_admin(actor):
                delegated = {
                    row["permission"] for row in connection.execute(
                        "SELECT permission FROM cp_user_permissions "
                        "WHERE user_id=?",
                        (actor["user_id"],),
                    ).fetchall()
                }
                if not set(new_permissions).issubset(delegated):
                    raise PermissionError(
                        "Permission exceeds your delegated scope."
                    )

            connection.execute(
                "DELETE FROM cp_user_permissions WHERE user_id=?",
                (target_id,),
            )
            for permission in new_permissions:
                connection.execute("""
                    INSERT INTO cp_user_permissions
                        (user_id, permission, granted_by, created_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    target_id,
                    permission,
                    actor.get("user_id") or "SUPER_ADMIN",
                    now,
                ))

        connection.execute(
            "UPDATE cp_users SET updated_at=? WHERE user_id=?",
            (now, target_id),
        )

    _audit("RBAC_USER_UPDATED", actor, target_id)
    return get_user(target_id)


def set_user_status(actor, target_id, active):
    _require_actor(actor)
    now = _now()

    with get_connection() as connection:
        _managed_user(connection, actor, target_id)
        connection.execute("""
            UPDATE cp_users
            SET status=?, session_version=session_version+1, updated_at=?
            WHERE user_id=?
        """, ("ACTIVE" if active else "DISABLED", now, target_id))

    _audit(
        "RBAC_USER_ACTIVATED" if active else "RBAC_USER_DISABLED",
        actor, target_id,
    )
    return get_user(target_id)


def reset_user_password(actor, target_id, new_password_hash):
    _require_actor(actor)
    if not new_password_hash:
        raise ValueError("A password hash is required.")

    with get_connection() as connection:
        _managed_user(connection, actor, target_id)
        connection.execute("""
            UPDATE cp_users
            SET password_hash=?,
                force_password_change=1,
                session_version=session_version+1,
                updated_at=?
            WHERE user_id=?
        """, (new_password_hash, _now(), target_id))

    _audit("RBAC_PASSWORD_RESET", actor, target_id)
    return {"user_id": target_id, "sessions_revoked": True}


def revoke_user_sessions(actor, target_id):
    _require_actor(actor)
    with get_connection() as connection:
        _managed_user(connection, actor, target_id)
        connection.execute("""
            UPDATE cp_users
            SET session_version=session_version+1, updated_at=?
            WHERE user_id=?
        """, (_now(), target_id))

    _audit("RBAC_SESSIONS_REVOKED", actor, target_id)
    return {"user_id": target_id, "sessions_revoked": True}


def record_user_login(user_id):
    with get_connection() as connection:
        connection.execute("""
            UPDATE cp_users SET last_login=?, updated_at=?
            WHERE user_id=? AND status='ACTIVE'
        """, (_now(), _now(), user_id))


def change_own_password(user_id, new_password_hash):
    if not new_password_hash:
        raise ValueError("A password hash is required.")
    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE cp_users
            SET password_hash=?,
                force_password_change=0,
                session_version=session_version+1,
                updated_at=?
            WHERE user_id=? AND status='ACTIVE'
        """, (new_password_hash, _now(), user_id))
        if cursor.rowcount != 1:
            raise ValueError("Active user account not found.")
    return {"password_changed": True, "sessions_revoked": True}


# ============================================================
# RBAC Group Management
# ============================================================

def _group_actor_id(actor):
    return actor.get("user_id") or actor.get("username") or "SUPER_ADMIN"


def _managed_group(connection, actor, group_id):
    row = connection.execute(
        "SELECT * FROM cp_groups WHERE group_id=? AND deleted_at IS NULL",
        (group_id,),
    ).fetchone()

    if not row:
        raise ValueError("Group not found.")

    if is_super_admin(actor):
        return row

    if actor.get("role") == "OWNER" and row["owner_id"] == actor["user_id"]:
        return row

    raise PermissionError("You cannot manage this group.")


def _group_permissions(connection, group_id):
    rows = connection.execute("""
        SELECT permission FROM cp_group_permissions
        WHERE group_id=? ORDER BY permission
    """, (group_id,)).fetchall()
    return [row["permission"] for row in rows]


def list_groups(actor):
    _require_actor(actor)

    with get_connection() as connection:
        if is_super_admin(actor):
            rows = connection.execute("""
                SELECT * FROM cp_groups WHERE deleted_at IS NULL ORDER BY created_at DESC
            """).fetchall()
        elif actor.get("role") == "OWNER":
            rows = connection.execute("""
                SELECT * FROM cp_groups
                WHERE owner_id=? AND deleted_at IS NULL ORDER BY created_at DESC
            """, (actor["user_id"],)).fetchall()
        else:
            rows = connection.execute("""
                SELECT DISTINCT g.*
                FROM cp_groups g
                JOIN cp_user_groups ug ON ug.group_id=g.group_id
                WHERE ug.user_id=? AND g.deleted_at IS NULL
                ORDER BY g.name
            """, (actor["user_id"],)).fetchall()

        result = []
        for row in rows:
            item = dict(row)
            item["permissions"] = _group_permissions(
                connection, item["group_id"]
            )
            item["member_count"] = connection.execute(
                "SELECT COUNT(*) FROM cp_user_groups WHERE group_id=?",
                (item["group_id"],),
            ).fetchone()[0]
            result.append(item)

    return {"groups": result}


def get_group(actor, group_id):
    _require_actor(actor)
    with get_connection() as connection:
        group = _managed_group(connection, actor, group_id)
        item = dict(group)
        item["permissions"] = _group_permissions(connection, group_id)
        rows = connection.execute("""
            SELECT u.user_id, u.display_name, u.role, u.status
            FROM cp_user_groups ug
            JOIN cp_users u ON u.user_id=ug.user_id
            WHERE ug.group_id=? ORDER BY u.display_name
        """, (group_id,)).fetchall()
        item["members"] = [dict(row) for row in rows]
    return item


def create_group(actor, name, description="", permissions=None):
    _require_actor(actor)
    if actor.get("role") not in {"SUPER_ADMIN", "OWNER"}:
        raise PermissionError("Only administrators can create groups.")

    name = str(name).strip()
    description = str(description or "").strip()
    if not name or len(name) > 100:
        raise ValueError("Group name must contain 1–100 characters.")
    if len(description) > 500:
        raise ValueError("Group description is too long.")

    permissions = _validate_permissions(permissions or [])
    now = _now()
    owner_id = actor.get("user_id") if actor["role"] == "OWNER" else None

    with get_connection() as connection:
        if "users:manage" in permissions:
            raise PermissionError(
                "User-management permission cannot be granted through groups."
            )
        if owner_id:
            rows = connection.execute(
                "SELECT permission FROM cp_user_permissions WHERE user_id=?",
                (owner_id,),
            ).fetchall()
            delegated = {row["permission"] for row in rows}
            if not set(permissions).issubset(delegated):
                raise PermissionError(
                    "Group permissions exceed your delegated permission scope."
                )

        connection.execute(
            "INSERT INTO cp_group_id_sequence(created_at) VALUES (?)",
            (now,),
        )
        sequence = connection.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]
        group_id = f"GRP-{sequence:06d}"

        connection.execute("""
            INSERT INTO cp_groups(
                group_id, name, description, status, owner_id,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
        """, (
            group_id, name, description, owner_id,
            _group_actor_id(actor), now, now,
        ))

        for permission in permissions:
            connection.execute("""
                INSERT INTO cp_group_permissions(
                    group_id, permission, granted_by, created_at
                ) VALUES (?, ?, ?, ?)
            """, (group_id, permission, _group_actor_id(actor), now))

    _audit("RBAC_GROUP_CREATED", actor, group_id, {
        "name": name,
        "permission_count": len(permissions),
    })
    return get_group(actor, group_id)


def update_group(actor, group_id, name=None, description=None,
                 permissions=None):
    _require_actor(actor)
    now = _now()

    with get_connection() as connection:
        _managed_group(connection, actor, group_id)

        if name is not None:
            name = str(name).strip()
            if not name or len(name) > 100:
                raise ValueError("Invalid group name.")
            connection.execute(
                "UPDATE cp_groups SET name=?, updated_at=? WHERE group_id=?",
                (name, now, group_id),
            )

        if description is not None:
            description = str(description).strip()
            if len(description) > 500:
                raise ValueError("Group description is too long.")
            connection.execute(
                "UPDATE cp_groups SET description=?, updated_at=? "
                "WHERE group_id=?",
                (description, now, group_id),
            )

        if permissions is not None:
            permissions = _validate_permissions(permissions)
            group = connection.execute(
                "SELECT owner_id FROM cp_groups WHERE group_id=?",
                (group_id,),
            ).fetchone()

            if "users:manage" in permissions:
                raise PermissionError(
                    "User-management permission cannot be granted through groups."
                )
            if group["owner_id"] is not None:
                rows = connection.execute(
                    "SELECT permission FROM cp_user_permissions WHERE user_id=?",
                    (group["owner_id"],),
                ).fetchall()
                delegated = {row["permission"] for row in rows}
                if not set(permissions).issubset(delegated):
                    raise PermissionError(
                        "Group permissions exceed the Owner's delegated scope."
                    )

            connection.execute(
                "DELETE FROM cp_group_permissions WHERE group_id=?",
                (group_id,),
            )
            for permission in permissions:
                connection.execute("""
                    INSERT INTO cp_group_permissions(
                        group_id, permission, granted_by, created_at
                    ) VALUES (?, ?, ?, ?)
                """, (
                    group_id, permission, _group_actor_id(actor), now,
                ))

        connection.execute(
            "UPDATE cp_groups SET updated_at=? WHERE group_id=?",
            (now, group_id),
        )

    _audit("RBAC_GROUP_UPDATED", actor, group_id)
    return get_group(actor, group_id)


def set_group_status(actor, group_id, active):
    _require_actor(actor)
    with get_connection() as connection:
        _managed_group(connection, actor, group_id)
        connection.execute("""
            UPDATE cp_groups SET status=?, updated_at=? WHERE group_id=?
        """, ("ACTIVE" if active else "DISABLED", _now(), group_id))

    _audit(
        "RBAC_GROUP_ACTIVATED" if active else "RBAC_GROUP_DISABLED",
        actor, group_id,
    )
    return get_group(actor, group_id)


def delete_group(actor, group_id):
    _require_actor(actor)
    now = _now()
    with get_connection() as connection:
        group = _managed_group(connection, actor, group_id)
        connection.execute("""
            UPDATE cp_groups
            SET status='DISABLED', status_before_delete=status,
                deleted_at=?, deleted_by=?, updated_at=?
            WHERE group_id=?
        """, (now, _group_actor_id(actor), now, group_id))
    _audit("RBAC_GROUP_DELETED", actor, group_id, {
        "retention_days": 60,
        "name": group["name"],
    })
    return {"group_id": group_id, "deleted": True, "retention_days": 60}


def add_group_member(actor, group_id, user_id):
    _require_actor(actor)

    with get_connection() as connection:
        group = _managed_group(connection, actor, group_id)
        user = connection.execute(
            "SELECT user_id, role, status, owner_id FROM cp_users "
            "WHERE user_id=?",
            (user_id,),
        ).fetchone()

        if not user:
            raise ValueError("User not found.")
        if user["status"] != "ACTIVE":
            raise ValueError("Disabled users cannot be added to groups.")

        if actor.get("role") == "OWNER":
            if user["role"] != "USER" or user["owner_id"] != actor["user_id"]:
                raise PermissionError(
                    "Owners can add only their own regular users."
                )

        group_permissions = set(
            _group_permissions(connection, group_id)
        )
        if group["status"] != "ACTIVE":
            raise ValueError("Cannot add members to a disabled group.")

        if actor.get("role") == "OWNER":
            rows = connection.execute(
                "SELECT permission FROM cp_user_permissions WHERE user_id=?",
                (actor["user_id"],),
            ).fetchall()
            delegated = {row["permission"] for row in rows}
            if not group_permissions.issubset(delegated):
                raise PermissionError(
                    "Group exceeds your delegated permission scope."
                )

        connection.execute("""
            INSERT OR IGNORE INTO cp_user_groups(
                user_id, group_id, added_by, created_at
            ) VALUES (?, ?, ?, ?)
        """, (user_id, group_id, _group_actor_id(actor), _now()))

    _audit("RBAC_GROUP_MEMBER_ADDED", actor, user_id, {
        "group_id": group_id,
    })
    return {"group_id": group_id, "user_id": user_id, "member": True}


def remove_group_member(actor, group_id, user_id):
    _require_actor(actor)

    with get_connection() as connection:
        _managed_group(connection, actor, group_id)
        user = connection.execute(
            "SELECT role, owner_id FROM cp_users WHERE user_id=?",
            (user_id,),
        ).fetchone()

        if not user:
            raise ValueError("User not found.")

        if actor.get("role") == "OWNER":
            if user["role"] != "USER" or user["owner_id"] != actor["user_id"]:
                raise PermissionError(
                    "Owners can remove only their own regular users."
                )

        connection.execute("""
            DELETE FROM cp_user_groups
            WHERE group_id=? AND user_id=?
        """, (group_id, user_id))

    _audit("RBAC_GROUP_MEMBER_REMOVED", actor, user_id, {
        "group_id": group_id,
    })
    return {"group_id": group_id, "user_id": user_id, "member": False}


def get_user_groups(actor, user_id):
    _require_actor(actor)
    with get_connection() as connection:
        user = connection.execute(
            "SELECT role, owner_id FROM cp_users WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not user:
            raise ValueError("User not found.")

        if actor.get("role") == "OWNER":
            if user["role"] != "USER" or user["owner_id"] != actor["user_id"]:
                raise PermissionError("Access denied.")

        rows = connection.execute("""
            SELECT g.group_id, g.name, g.status
            FROM cp_user_groups ug
            JOIN cp_groups g ON g.group_id=ug.group_id
            WHERE ug.user_id=? ORDER BY g.name
        """, (user_id,)).fetchall()

    return {"user_id": user_id, "groups": [dict(row) for row in rows]}


# ============================================================
# Administration Recycle Bin (60-day retention)
# ============================================================

def delete_user(actor, user_id):
    _require_actor(actor)
    now = _now()

    with get_connection() as connection:
        target = _managed_user(connection, actor, user_id)

        if user_id == actor.get("user_id"):
            raise PermissionError("You cannot delete your own account.")

        if target["role"] == "OWNER":
            users = connection.execute(
                "SELECT COUNT(*) FROM cp_users WHERE owner_id=?",
                (user_id,),
            ).fetchone()[0]
            groups = connection.execute(
                "SELECT COUNT(*) FROM cp_groups WHERE owner_id=?",
                (user_id,),
            ).fetchone()[0]
            if users or groups:
                raise ValueError(
                    "This Owner still has active users or groups. "
                    "Delete or transfer them first."
                )

        connection.execute("""
            UPDATE cp_users
            SET status_before_delete=status, status='DISABLED',
                deleted_at=?, deleted_by=?, session_version=session_version+1,
                updated_at=?
            WHERE user_id=?
        """, (now, _group_actor_id(actor), now, user_id))

    _audit("RBAC_USER_DELETED", actor, user_id, {"retention_days": 60})
    return {"user_id": user_id, "deleted": True, "retention_days": 60}


def list_recycle_bin(actor):
    _require_super_admin(actor)
    now = datetime.now(timezone.utc)

    with get_connection() as connection:
        users = connection.execute("""
            SELECT user_id AS id, display_name AS name, role, deleted_at,
                   deleted_by, status_before_delete
            FROM cp_users WHERE deleted_at IS NOT NULL
            ORDER BY deleted_at DESC
        """).fetchall()

        groups = connection.execute("""
            SELECT group_id AS id, name, deleted_at, deleted_by,
                   status_before_delete
            FROM cp_groups WHERE deleted_at IS NOT NULL
            ORDER BY deleted_at DESC
        """).fetchall()

    def format_item(row, item_type):
        item = dict(row)
        deleted = datetime.fromisoformat(
            item["deleted_at"].replace("Z", "+00:00")
        )
        expires = deleted + timedelta(days=60)
        item["type"] = item_type
        item["expires_at"] = expires.isoformat()
        item["remaining_days"] = max(
            0, ceil((expires - now).total_seconds() / 86400)
        )
        return item

    return {
        "users": [format_item(row, "USER") for row in users],
        "groups": [format_item(row, "GROUP") for row in groups],
        "retention_days": 60,
    }


def _ensure_recycle_bin_item_not_expired(deleted_at):
    deleted = datetime.fromisoformat(
        deleted_at.replace("Z", "+00:00")
    )
    if deleted.tzinfo is None:
        deleted = deleted.replace(tzinfo=timezone.utc)

    if deleted <= datetime.now(timezone.utc) - timedelta(days=60):
        raise ValueError(
            "Recycle Bin item has expired and cannot be restored."
        )


def restore_recycle_bin_user(actor, user_id):
    _require_super_admin(actor)
    with get_connection() as connection:
        row = connection.execute(
            "SELECT deleted_at FROM cp_users WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not row or not row["deleted_at"]:
            raise ValueError("Deleted user not found.")

        _ensure_recycle_bin_item_not_expired(row["deleted_at"])

        connection.execute("""
            UPDATE cp_users
            SET deleted_at=NULL, deleted_by=NULL,
                status='DISABLED', status_before_delete=NULL, updated_at=?
            WHERE user_id=?
        """, (_now(), user_id))

    _audit("RBAC_USER_RESTORED", actor, user_id)
    return {"user_id": user_id, "restored": True, "status": "DISABLED"}


def restore_recycle_bin_group(actor, group_id):
    _require_super_admin(actor)
    with get_connection() as connection:
        row = connection.execute(
            "SELECT deleted_at, status_before_delete FROM cp_groups WHERE group_id=?",
            (group_id,),
        ).fetchone()
        if not row or not row["deleted_at"]:
            raise ValueError("Deleted group not found.")

        _ensure_recycle_bin_item_not_expired(row["deleted_at"])

        status = row["status_before_delete"] or "ACTIVE"
        connection.execute("""
            UPDATE cp_groups
            SET deleted_at=NULL, deleted_by=NULL,
                status=?, status_before_delete=NULL, updated_at=?
            WHERE group_id=?
        """, (status, _now(), group_id))

    _audit("RBAC_GROUP_RESTORED", actor, group_id)
    return {"group_id": group_id, "restored": True, "status": status}


def purge_recycle_bin_item(actor, item_type, item_id):
    _require_super_admin(actor)
    if item_type not in {"users", "groups"}:
        raise ValueError("Invalid Recycle Bin item type.")

    table = "cp_users" if item_type == "users" else "cp_groups"
    key = "user_id" if item_type == "users" else "group_id"

    with get_connection() as connection:
        row = connection.execute(
            (
                "SELECT deleted_at, role FROM cp_users WHERE user_id=?"
                if item_type == "users"
                else "SELECT deleted_at FROM cp_groups WHERE group_id=?"
            ),
            (item_id,),
        ).fetchone()
        if not row or not row["deleted_at"]:
            raise ValueError("Deleted item not found.")

        if item_type == "users" and row["role"] == "OWNER":
            users = connection.execute(
                "SELECT COUNT(*) FROM cp_users WHERE owner_id=?",
                (item_id,),
            ).fetchone()[0]
            groups = connection.execute(
                "SELECT COUNT(*) FROM cp_groups WHERE owner_id=?",
                (item_id,),
            ).fetchone()[0]
            if users or groups:
                raise ValueError(
                    "Owner cannot be permanently deleted while dependent records exist."
                )

        connection.execute(
            f"DELETE FROM {table} WHERE {key}=?",
            (item_id,),
        )

    _audit("RBAC_RECYCLE_BIN_PURGED", actor, item_id, {"type": item_type})
    return {"id": item_id, "type": item_type, "permanently_deleted": True}


def purge_expired_recycle_bin():
    cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    purged = {"users": 0, "groups": 0, "skipped": 0}

    with get_connection() as connection:
        expired_groups = connection.execute("""
            SELECT group_id FROM cp_groups
            WHERE deleted_at IS NOT NULL AND deleted_at <= ?
        """, (cutoff,)).fetchall()

        for row in expired_groups:
            connection.execute(
                "DELETE FROM cp_groups WHERE group_id=?",
                (row["group_id"],),
            )
            purged["groups"] += 1

        expired_users = connection.execute("""
            SELECT user_id, role FROM cp_users
            WHERE deleted_at IS NOT NULL AND deleted_at <= ?
        """, (cutoff,)).fetchall()

        for row in expired_users:
            if row["role"] == "OWNER":
                users = connection.execute(
                    "SELECT COUNT(*) FROM cp_users WHERE owner_id=?",
                    (row["user_id"],),
                ).fetchone()[0]
                groups = connection.execute(
                    "SELECT COUNT(*) FROM cp_groups WHERE owner_id=?",
                    (row["user_id"],),
                ).fetchone()[0]
                if users or groups:
                    purged["skipped"] += 1
                    continue

            connection.execute(
                "DELETE FROM cp_users WHERE user_id=?",
                (row["user_id"],),
            )
            purged["users"] += 1

    return purged
