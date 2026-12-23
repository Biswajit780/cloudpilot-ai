"""SQLite backup and restore utilities for CloudPilot AI."""

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "cloudpilot.db"
BACKUP_DIR = DATA_DIR / "backups"

BACKUP_RETENTION_COUNT = 7


def verify_database(db_path):
    """Verify SQLite integrity and foreign-key consistency."""

    db_path = Path(db_path).resolve()

    connection = sqlite3.connect(
        f"{db_path.as_uri()}?mode=ro",
        uri=True,
    )

    try:
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        return {
            "integrity": integrity,
            "foreign_key_violations": len(violations),
            "valid": integrity == "ok" and not violations,
        }

    finally:
        connection.close()


def _copy_database(source_path, destination_path):
    """Copy a database using SQLite's consistent online backup API."""

    source_path = Path(source_path).resolve()
    destination_path = Path(destination_path).resolve()

    source = sqlite3.connect(
        f"{source_path.as_uri()}?mode=ro",
        uri=True,
        timeout=30,
    )

    destination = None

    try:
        destination = sqlite3.connect(
            destination_path,
            timeout=30,
        )

        source.backup(destination)
        destination.commit()

    finally:
        if destination is not None:
            destination.close()

        source.close()


def create_backup():
    """Create and verify a consistent online SQLite backup."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.chmod(0o700)

    if not DB_FILE.is_file():
        raise FileNotFoundError(DB_FILE)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_path = BACKUP_DIR / (
        f"cloudpilot_auto_{timestamp}.sqlite3"
    )

    try:
        _copy_database(DB_FILE, backup_path)

        os.chmod(backup_path, 0o600)

        verification = verify_database(backup_path)

        if not verification["valid"]:
            raise RuntimeError(
                f"Backup verification failed: {verification}"
            )

        return {
            "backup_path": str(backup_path),
            "size_bytes": backup_path.stat().st_size,
            **verification,
        }

    except Exception:
        backup_path.unlink(missing_ok=True)
        raise


def list_backups():
    """List available CloudPilot backups."""

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    return sorted(
        BACKUP_DIR.glob("cloudpilot_auto_*.sqlite3"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def prune_backups(retain=BACKUP_RETENTION_COUNT):
    """Keep the newest configured number of backups."""

    if (
        isinstance(retain, bool)
        or not isinstance(retain, int)
        or retain < 1
    ):
        raise ValueError("At least one backup must be retained.")

    backups = list_backups()
    removed = []

    for backup in backups[retain:]:
        backup.unlink()
        removed.append(str(backup))

    return removed


def restore_backup(backup_path, *, application_stopped=False):
    """Restore a verified backup with automatic safety recovery."""

    if not application_stopped:
        raise RuntimeError(
            "Stop the CloudPilot backend and agent before restoring."
        )

    backup_path = Path(backup_path).resolve()
    live_database = DB_FILE.resolve()

    if not backup_path.is_file():
        raise FileNotFoundError(backup_path)

    if backup_path == live_database:
        raise ValueError("Cannot restore the live database as a backup.")

    verification = verify_database(backup_path)

    if not verification["valid"]:
        raise RuntimeError(
            f"Backup is invalid: {verification}"
        )

    # Preserve the current database before attempting restoration.
    safety_backup = create_backup()
    safety_path = safety_backup["backup_path"]

    DB_FILE.parent.mkdir(parents=True, exist_ok=True)

    try:
        _copy_database(backup_path, DB_FILE)
        os.chmod(DB_FILE, 0o600)

        restored_verification = verify_database(DB_FILE)

        if not restored_verification["valid"]:
            raise RuntimeError(
                "Restored database verification failed: "
                f"{restored_verification}"
            )

    except Exception as restore_error:
        # Attempt to recover the original database.
        try:
            _copy_database(safety_path, DB_FILE)
            os.chmod(DB_FILE, 0o600)

            safety_verification = verify_database(DB_FILE)

            if not safety_verification["valid"]:
                raise RuntimeError(
                    f"Safety database verification failed: "
                    f"{safety_verification}"
                )

        except Exception as recovery_error:
            raise RuntimeError(
                "Database restore failed and automatic recovery also "
                f"failed. Preserve the safety backup at: {safety_path}. "
                f"Recovery error: {recovery_error}"
            ) from recovery_error

        raise RuntimeError(
            "Database restore failed. The original database was "
            f"recovered from safety backup: {safety_path}"
        ) from restore_error

    return {
        "restored_from": str(backup_path),
        "safety_backup": safety_path,
        **restored_verification,
    }
