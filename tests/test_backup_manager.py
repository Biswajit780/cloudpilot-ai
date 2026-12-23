import sqlite3

import pytest

from src.api import backup_manager


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    backup_dir = data_dir / "backups"
    data_dir.mkdir()
    backup_dir.mkdir()

    db_file = data_dir / "cloudpilot.db"

    connection = sqlite3.connect(db_file)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        "CREATE TABLE metrics (id INTEGER PRIMARY KEY, value TEXT)"
    )
    connection.execute("INSERT INTO metrics VALUES (1, 'original')")
    connection.commit()
    connection.close()

    monkeypatch.setattr(backup_manager, "DATA_DIR", data_dir)
    monkeypatch.setattr(backup_manager, "DB_FILE", db_file)
    monkeypatch.setattr(backup_manager, "BACKUP_DIR", backup_dir)

    return db_file, backup_dir


def test_create_backup_and_verify(isolated_database):
    db_file, backup_dir = isolated_database

    result = backup_manager.create_backup()

    backup = result["backup_path"]

    assert result["valid"] is True
    assert result["integrity"] == "ok"
    assert result["foreign_key_violations"] == 0
    assert backup_dir in __import__("pathlib").Path(backup).parents
    assert backup_manager.verify_database(backup)["valid"] is True
    assert __import__("os").stat(backup).st_mode & 0o777 == 0o600


def test_verify_database_detects_corruption(tmp_path):
    corrupt_db = tmp_path / "corrupt.sqlite3"
    corrupt_db.write_bytes(b"not a valid sqlite database")

    with pytest.raises(sqlite3.DatabaseError):
        backup_manager.verify_database(corrupt_db)


def test_prune_backups_preserves_newest(isolated_database):
    _, backup_dir = isolated_database

    for index in range(4):
        path = backup_dir / f"cloudpilot_auto_{index}.sqlite3"
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE test (value INTEGER)")
        connection.execute("INSERT INTO test VALUES (?)", (index,))
        connection.commit()
        connection.close()

    backups = sorted(backup_dir.glob("cloudpilot_auto_*.sqlite3"))

    removed = backup_manager.prune_backups(retain=2)

    remaining = backup_manager.list_backups()

    assert len(removed) == 2
    assert len(remaining) == 2
    assert set(remaining) == set(backups[-2:])


def test_prune_backups_rejects_zero_retention():
    with pytest.raises(ValueError):
        backup_manager.prune_backups(retain=0)


def test_restore_requires_application_shutdown(isolated_database):
    db_file, _ = isolated_database

    with pytest.raises(RuntimeError, match="Stop the CloudPilot"):
        backup_manager.restore_backup(
            db_file,
            application_stopped=False,
        )


def test_restore_rejects_live_database(isolated_database):
    db_file, _ = isolated_database

    with pytest.raises(ValueError, match="live database"):
        backup_manager.restore_backup(
            db_file,
            application_stopped=True,
        )


def test_restore_creates_safety_backup(isolated_database):
    db_file, _ = isolated_database

    backup = backup_manager.create_backup()

    connection = sqlite3.connect(db_file)
    connection.execute("UPDATE metrics SET value='changed'")
    connection.commit()
    connection.close()

    result = backup_manager.restore_backup(
        backup["backup_path"],
        application_stopped=True,
    )

    connection = sqlite3.connect(db_file)
    value = connection.execute(
        "SELECT value FROM metrics WHERE id=1"
    ).fetchone()[0]
    connection.close()

    assert value == "original"
    assert result["integrity"] == "ok"
    assert result["valid"] is True
    assert result["safety_backup"]
    assert __import__("pathlib").Path(
        result["safety_backup"]
    ).exists()


def test_create_backup_enforces_directory_permissions(isolated_database):
    _, backup_dir = isolated_database

    backup_dir.chmod(0o755)

    result = backup_manager.create_backup()

    assert result["valid"] is True
    assert backup_dir.stat().st_mode & 0o777 == 0o700


def test_failed_backup_removes_partial_file(
    isolated_database,
    monkeypatch,
):
    _, backup_dir = isolated_database

    def fail_copy(source, destination):
        destination = __import__("pathlib").Path(destination)
        destination.write_bytes(b"partial backup")
        raise OSError("Simulated backup failure")

    monkeypatch.setattr(
        backup_manager,
        "_copy_database",
        fail_copy,
    )

    with pytest.raises(OSError, match="Simulated backup failure"):
        backup_manager.create_backup()

    assert backup_manager.list_backups() == []


def test_restore_failure_recovers_original_database(
    isolated_database,
    monkeypatch,
):
    db_file, _ = isolated_database

    backup = backup_manager.create_backup()

    with sqlite3.connect(db_file) as connection:
        connection.execute(
            "UPDATE metrics SET value='changed'"
        )

    original_copy = backup_manager._copy_database
    calls = {"count": 0}

    def fail_first_restore(source, destination):
        calls["count"] += 1

        # Copy 1 creates the safety backup.
        # Copy 2 attempts the requested restore.
        # Copy 3 recovers the original database.
        if calls["count"] == 2:
            raise OSError("Simulated restore failure")

        return original_copy(source, destination)

    monkeypatch.setattr(
        backup_manager,
        "_copy_database",
        fail_first_restore,
    )

    with pytest.raises(
        RuntimeError,
        match="original database was recovered",
    ):
        backup_manager.restore_backup(
            backup["backup_path"],
            application_stopped=True,
        )

    with sqlite3.connect(db_file) as connection:
        value = connection.execute(
            "SELECT value FROM metrics WHERE id=1"
        ).fetchone()[0]

    assert value == "changed"
    assert calls["count"] == 3


def test_prune_backups_rejects_boolean_retention():
    with pytest.raises(ValueError):
        backup_manager.prune_backups(retain=True)
