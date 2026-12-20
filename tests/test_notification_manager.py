import json
import sqlite3
from contextlib import contextmanager

import pytest

from src.api import notification_manager as manager


@pytest.fixture
def notification_db(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    connection.executescript("""
        CREATE TABLE notifications (
            notification_id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'INFO',
            created_at TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            read_at TEXT,
            UNIQUE(source_type, source_id, event_type)
        );

        CREATE TABLE notification_preferences (
            preference_id TEXT PRIMARY KEY,
            enabled_severities_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        INSERT INTO notification_preferences (
            preference_id,
            enabled_severities_json,
            updated_at
        )
        VALUES (
            'default',
            '["CRITICAL","HIGH","MEDIUM","WARNING","INFO","LOW"]',
            '2026-12-20T00:00:00+00:00'
        );
    """)

    @contextmanager
    def fake_connection():
        yield connection

    monkeypatch.setattr(manager, "get_connection", fake_connection)

    def add_notification(
        notification_id,
        severity="INFO",
        source_type="SERVER_INCIDENT",
        is_read=0,
        created_at=None,
    ):
        connection.execute("""
            INSERT INTO notifications (
                notification_id, source_type, source_id, event_type,
                title, message, severity, created_at, is_read
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            notification_id,
            source_type,
            notification_id,
            "CREATED",
            f"Title {notification_id}",
            f"Message {notification_id}",
            severity,
            created_at or f"2026-12-20T00:00:{int(notification_id[-1]):02d}+00:00",
            is_read,
        ))
        connection.commit()

    yield add_notification

    connection.close()


def test_notification_pagination(notification_db):
    for index in range(1, 6):
        notification_db(f"notification-{index}")

    first = manager.list_notifications(limit=2, offset=0)
    second = manager.list_notifications(limit=2, offset=2)

    assert first["total"] == 5
    assert len(first["notifications"]) == 2
    assert first["has_more"] is True
    assert second["offset"] == 2
    assert len(second["notifications"]) == 2
    assert second["has_more"] is True


def test_notification_filter_by_severity(notification_db):
    notification_db("notification-1", severity="CRITICAL")
    notification_db("notification-2", severity="INFO")

    result = manager.list_notifications(
        severity="CRITICAL",
        enabled_severities=sorted(manager.ALLOWED_SEVERITIES),
    )

    assert result["total"] == 1
    assert result["notifications"][0]["severity"] == "CRITICAL"


def test_notification_filter_by_source(notification_db):
    notification_db(
        "notification-1",
        source_type="SERVER_INCIDENT",
    )
    notification_db(
        "notification-2",
        source_type="FORECAST_ALERT",
    )

    result = manager.list_notifications(
        source_type="FORECAST_ALERT",
    )

    assert result["total"] == 1
    assert result["notifications"][0]["source_type"] == "FORECAST_ALERT"


def test_notification_read_filters(notification_db):
    notification_db("notification-1", is_read=0)
    notification_db("notification-2", is_read=1)

    unread = manager.list_notifications(unread_only=True)
    read = manager.list_notifications(read_only=True)

    assert unread["total"] == 1
    assert read["total"] == 1
    assert unread["notifications"][0]["is_read"] == 0
    assert read["notifications"][0]["is_read"] == 1


def test_notification_preferences_persist(notification_db):
    updated = manager.update_notification_preferences(
        ["CRITICAL", "HIGH"]
    )

    assert updated["enabled_severities"] == ["CRITICAL", "HIGH"]

    loaded = manager.get_notification_preferences()
    assert loaded["enabled_severities"] == ["CRITICAL", "HIGH"]


def test_notification_preferences_reject_invalid_values(notification_db):
    with pytest.raises(ValueError):
        manager.update_notification_preferences(["INVALID"])


def test_notification_preferences_require_one_severity(notification_db):
    with pytest.raises(ValueError):
        manager.update_notification_preferences([])


def test_mark_notification_read(notification_db):
    notification_db("notification-1")

    assert manager.mark_notification_read("notification-1") is True

    result = manager.list_notifications(read_only=True)

    assert result["total"] == 1
    assert result["notifications"][0]["is_read"] == 1


def test_mark_all_notifications_read(notification_db):
    notification_db("notification-1")
    notification_db("notification-2")

    assert manager.mark_all_notifications_read() == 2
    assert manager.get_unread_count() == 0


def test_delete_notification(notification_db):
    notification_db("notification-1")

    assert manager.delete_notification("notification-1") is True
    assert manager.delete_notification("notification-1") is False


def test_clear_read_notifications(notification_db):
    notification_db("notification-1", is_read=1)
    notification_db("notification-2", is_read=1)
    notification_db("notification-3", is_read=0)

    assert manager.clear_read_notifications() == 2

    remaining = manager.list_notifications()

    assert remaining["total"] == 1
    assert remaining["notifications"][0]["notification_id"] == "notification-3"
