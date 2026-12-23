"""Persistent administrator-controlled session duration settings."""

from src.api.database import get_connection

DEFAULT_SESSION_DURATION_MINUTES = 24 * 60
MIN_SESSION_DURATION_MINUTES = 60
MAX_SESSION_DURATION_MINUTES = 24 * 60


def _ensure_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS application_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        INSERT OR IGNORE INTO application_settings
            (setting_key, setting_value, updated_at)
        VALUES (
            'session_duration_minutes',
            ?,
            strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        )
    """, (str(DEFAULT_SESSION_DURATION_MINUTES),))


def get_session_duration_minutes():
    with get_connection() as connection:
        _ensure_table(connection)
        row = connection.execute("""
            SELECT setting_value
            FROM application_settings
            WHERE setting_key = 'session_duration_minutes'
        """).fetchone()

        try:
            value = int(row["setting_value"])
        except (TypeError, ValueError):
            value = DEFAULT_SESSION_DURATION_MINUTES

        if (
            value < MIN_SESSION_DURATION_MINUTES
            or value > MAX_SESSION_DURATION_MINUTES
            or value % 60 != 0
        ):
            value = DEFAULT_SESSION_DURATION_MINUTES

        return value


def set_session_duration_minutes(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < MIN_SESSION_DURATION_MINUTES
        or value > MAX_SESSION_DURATION_MINUTES
        or value % 60 != 0
    ):
        raise ValueError(
            "Session duration must be a whole number of hours "
            "between 1 and 24."
        )

    with get_connection() as connection:
        _ensure_table(connection)
        connection.execute("""
            INSERT INTO application_settings
                (setting_key, setting_value, updated_at)
            VALUES (
                'session_duration_minutes',
                ?,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            )
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value = excluded.setting_value,
                updated_at = excluded.updated_at
        """, (str(value),))

    return value


def get_mfa_enforcement_enabled():
    """Return whether Super Admin requires MFA for privileged accounts."""
    with get_connection() as connection:
        _ensure_table(connection)
        row = connection.execute("""
            SELECT setting_value
            FROM application_settings
            WHERE setting_key = 'mfa_enforcement_enabled'
        """).fetchone()

        return bool(row and row["setting_value"].lower() == "true")


def set_mfa_enforcement_enabled(enabled):
    """Persist the Super Admin-controlled MFA enforcement policy."""
    if not isinstance(enabled, bool):
        raise ValueError("MFA enforcement must be a boolean value.")

    with get_connection() as connection:
        _ensure_table(connection)
        connection.execute("""
            INSERT INTO application_settings
                (setting_key, setting_value, updated_at)
            VALUES (
                'mfa_enforcement_enabled',
                ?,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            )
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value = excluded.setting_value,
                updated_at = excluded.updated_at
        """, ("true" if enabled else "false",))

    return enabled
