import pytest

from src.api import database
from src.api import service_manager


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    db_file = data_dir / "cloudpilot-test.db"

    monkeypatch.setattr(database, "DATA_DIR", data_dir)
    monkeypatch.setattr(database, "DB_FILE", db_file)

    database.initialize_database()

    monkeypatch.setattr(
        service_manager,
        "validate_service_url",
        lambda url: url,
    )

    return db_file


def create_service():
    return service_manager.create_monitored_service(
        name="Test Website",
        url="https://example.com",
        interval_seconds=60,
        timeout_seconds=5,
        expected_status_code=200,
    )


def test_create_and_get_service(isolated_database):
    created = create_service()

    service = service_manager.get_monitored_service(
        created["service_id"]
    )

    assert service is not None
    assert service["name"] == "Test Website"
    assert service["url"] == "https://example.com"
    assert service["enabled"] == 1
    assert service["last_status"] == "UNKNOWN"


def test_list_enabled_services(isolated_database):
    created = create_service()

    services = service_manager.list_monitored_services(
        enabled_only=True
    )

    assert len(services) == 1
    assert services[0]["service_id"] == created["service_id"]


def test_update_service_configuration(isolated_database):
    created = create_service()

    updated = service_manager.update_monitored_service(
        created["service_id"],
        name="Updated Website",
        interval_seconds=120,
    )

    assert updated["name"] == "Updated Website"
    assert updated["interval_seconds"] == 120


def test_disabling_service_resolves_active_incident(
    isolated_database,
):
    created = create_service()
    service_id = created["service_id"]

    incident_id = "test-service-incident"
    timestamp = service_manager.utc_now()

    with database.get_connection() as connection:
        connection.execute("""
            INSERT INTO service_incidents (
                incident_id,
                service_id,
                severity,
                status,
                message,
                first_observed,
                last_observed,
                event_count
            )
            VALUES (?, ?, 'CRITICAL', 'ACTIVE', ?, ?, ?, 2)
        """, (
            incident_id,
            service_id,
            "Test outage",
            timestamp,
            timestamp,
        ))

    updated = service_manager.update_monitored_service(
        service_id,
        enabled=False,
    )

    assert updated["enabled"] == 0

    timeline = service_manager.get_service_incident_timeline(
        incident_id
    )

    assert timeline["incident"]["status"] == "RESOLVED"
    assert timeline["incident"]["resolved_at"] is not None
    assert any(
        event["event_type"] == "DISABLED"
        for event in timeline["events"]
    )

    with database.get_connection() as connection:
        notification = connection.execute(
            """
            SELECT *
            FROM notifications
            WHERE source_type = 'SERVICE_INCIDENT'
              AND source_id = ?
              AND event_type = 'RESOLVED'
            """,
            (incident_id,),
        ).fetchone()

    assert notification is not None
    assert "resolved" in notification["title"].lower()


def test_delete_service(isolated_database):
    created = create_service()

    assert service_manager.delete_monitored_service(
        created["service_id"]
    )

    assert service_manager.get_monitored_service(
        created["service_id"]
    ) is None


def test_invalid_service_configuration_rejected(isolated_database):
    with pytest.raises(ValueError):
        service_manager.create_monitored_service(
            name="Invalid",
            url="https://example.com",
            interval_seconds=5,
        )


def test_missing_service_update_returns_none(isolated_database):
    result = service_manager.update_monitored_service(
        "missing-service",
        name="Updated",
    )

    assert result is None
