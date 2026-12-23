"""Safe age-based data retention for CloudPilot AI."""

from datetime import datetime, timedelta, timezone

from src.api.database import get_connection
from src.api.backup_manager import create_backup, verify_database


RETENTION_DAYS = {
    "server_metrics": 90,
    "server_network_traffic": 90,
    "server_network_diagnostics": 90,
    "forecast_snapshots": 30,
    "forecast_alerts": 90,
}

# Only these tables and timestamp columns can be cleaned.
RETENTION_TABLES = {
    "server_metrics": ("timestamp",),
    "server_network_traffic": ("timestamp",),
    "server_network_diagnostics": ("checked_at",),
    "forecast_snapshots": ("timestamp",),
}


def _cutoff(days, now=None):
    """Return an ISO-8601 UTC retention cutoff."""

    if not isinstance(days, int) or days < 1:
        raise ValueError("Retention days must be a positive integer.")

    now = now or datetime.now(timezone.utc)

    return (
        now - timedelta(days=days)
    ).isoformat()


def _eligible_counts(connection, now=None):
    """Count records eligible for retention cleanup."""

    counts = {}

    for table, (timestamp_column,) in RETENTION_TABLES.items():
        cutoff = _cutoff(RETENTION_DAYS[table], now)

        counts[table] = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM "{table}"
            WHERE "{timestamp_column}" < ?
            """,
            (cutoff,),
        ).fetchone()[0]

    # Only resolved forecast alerts can expire.
    cutoff = _cutoff(RETENTION_DAYS["forecast_alerts"], now)

    counts["forecast_alerts"] = connection.execute(
        """
        SELECT COUNT(*)
        FROM forecast_alerts
        WHERE LOWER(status) = 'resolved'
          AND COALESCE(resolved_at, updated_at, created_at) < ?
        """,
        (cutoff,),
    ).fetchone()[0]

    return counts


def preview_retention():
    """Preview eligible records without deleting anything."""

    now = datetime.now(timezone.utc)

    with get_connection() as connection:
        counts = _eligible_counts(connection, now)

    return {
        "dry_run": True,
        "retention_days": RETENTION_DAYS.copy(),
        "eligible_records": counts,
        "total_eligible": sum(counts.values()),
        "deleted_records": 0,
    }


def run_retention(dry_run=True):
    """
    Execute retention cleanup.

    Dry-run is the default.
    Destructive cleanup requires a verified backup.
    """

    preview = preview_retention()

    if dry_run:
        return preview

    # Create and verify a backup before deleting anything.
    backup = create_backup()

    verification = verify_database(backup["backup_path"])

    if not verification["valid"]:
        raise RuntimeError(
            f"Retention backup verification failed: {verification}"
        )

    now = datetime.now(timezone.utc)
    deleted = {}

    # All deletions happen inside one transaction.
    with get_connection() as connection:

        # Recalculate eligibility using the same cutoff time.
        eligible = _eligible_counts(connection, now)

        for table, (timestamp_column,) in RETENTION_TABLES.items():
            cutoff = _cutoff(RETENTION_DAYS[table], now)

            cursor = connection.execute(
                f"""
                DELETE FROM "{table}"
                WHERE "{timestamp_column}" < ?
                """,
                (cutoff,),
            )

            deleted[table] = cursor.rowcount

        cutoff = _cutoff(
            RETENTION_DAYS["forecast_alerts"],
            now,
        )

        cursor = connection.execute(
            """
            DELETE FROM forecast_alerts
            WHERE LOWER(status) = 'resolved'
              AND COALESCE(resolved_at, updated_at, created_at) < ?
            """,
            (cutoff,),
        )

        deleted["forecast_alerts"] = cursor.rowcount

    return {
        "dry_run": False,
        "backup_path": backup["backup_path"],
        "backup_verified": verification["valid"],
        "eligible_records": eligible,
        "deleted_records": deleted,
        "total_deleted": sum(deleted.values()),
    }
