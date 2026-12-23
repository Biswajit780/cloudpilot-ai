"""Background scheduler for verified SQLite backups."""

import asyncio
import logging
import threading
from datetime import datetime, timezone

from src.api.backup_manager import (
    BACKUP_RETENTION_COUNT,
    create_backup,
    list_backups,
    prune_backups,
)

logger = logging.getLogger("cloudpilot.api.backup_scheduler")

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
BACKUP_RETRY_SECONDS = 5 * 60

_backup_state = {
    "last_attempt_at": None,
    "last_success_at": None,
    "last_error": None,
    "last_result": None,
}
_backup_state_lock = threading.Lock()


def get_backup_health():
    backups = list_backups()
    now = datetime.now(timezone.utc)
    latest = backups[0] if backups else None

    latest_time = (
        datetime.fromtimestamp(latest.stat().st_mtime, timezone.utc)
        if latest else None
    )
    age_seconds = (
        max(0, int((now - latest_time).total_seconds()))
        if latest_time else None
    )

    next_backup_time = (
        latest_time.timestamp() + BACKUP_INTERVAL_SECONDS
        if latest_time else now.timestamp()
    )
    seconds_until_next_backup = max(
        0, int(next_backup_time - now.timestamp())
    )

    with _backup_state_lock:
        state = dict(_backup_state)

    healthy = (
        latest is not None
        and age_seconds < BACKUP_INTERVAL_SECONDS + BACKUP_RETRY_SECONDS
        and state["last_error"] is None
    )

    return {
        "status": "HEALTHY" if healthy else "WARNING",
        "backup_count": len(backups),
        "retention_target": BACKUP_RETENTION_COUNT,
        "latest_backup": latest.name if latest else None,
        "latest_backup_at": latest_time.isoformat() if latest_time else None,
        "latest_backup_age_seconds": age_seconds,
        "next_backup_at": datetime.fromtimestamp(
            next_backup_time, timezone.utc
        ).isoformat(),
        "seconds_until_next_backup": seconds_until_next_backup,
        "backup_due": seconds_until_next_backup == 0,
        **state,
    }


def _update_backup_state(**values):
    with _backup_state_lock:
        _backup_state.update(values)


def backup_is_due(now=None):
    """Return True when no automatic backup exists or the newest is 24h old."""

    backups = list_backups()

    if not backups:
        return True

    current_time = (
        datetime.now(timezone.utc).timestamp()
        if now is None else now
    )
    newest_backup_time = max(path.stat().st_mtime for path in backups)

    return current_time - newest_backup_time >= BACKUP_INTERVAL_SECONDS


async def run_backup_cycle():
    """Create and verify a backup, then prune older automatic backups."""

    _update_backup_state(
        last_attempt_at=datetime.now(timezone.utc).isoformat(),
        last_error=None,
    )
    result = await asyncio.to_thread(create_backup)

    if not result.get("valid"):
        raise RuntimeError(f"Backup verification failed: {result}")

    removed = await asyncio.to_thread(
        prune_backups,
        BACKUP_RETENTION_COUNT,
    )

    _update_backup_state(
        last_success_at=datetime.now(timezone.utc).isoformat(),
        last_error=None,
        last_result={
            "backup_path": result["backup_path"],
            "size_bytes": result["size_bytes"],
        },
    )

    logger.info(
        "Automatic backup completed: %s (%s bytes); pruned %s old backups",
        result["backup_path"],
        result["size_bytes"],
        len(removed),
    )

    return result


async def backup_scheduler_loop(stop_event):
    """Run due backups, retry failures, and respect shutdown requests."""

    logger.info("Automatic backup scheduler started")

    try:
        while not stop_event.is_set():
            delay = BACKUP_INTERVAL_SECONDS

            try:
                due = await asyncio.to_thread(backup_is_due)

                if due:
                    await run_backup_cycle()
                else:
                    logger.info(
                        "Automatic backup skipped; latest backup is less than 24 hours old"
                    )

            except Exception:
                error = "Automatic backup cycle failed"
                _update_backup_state(
                    last_attempt_at=datetime.now(timezone.utc).isoformat(),
                    last_error=error,
                )
                logger.exception(error)
                delay = BACKUP_RETRY_SECONDS

            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=delay,
                )
            except asyncio.TimeoutError:
                pass

    finally:
        logger.info("Automatic backup scheduler stopped")


class BackupScheduler:
    """Manage the lifecycle of the automatic backup task."""

    def __init__(self):
        self.stop_event = None
        self.task = None

    async def start(self):
        if self.task and not self.task.done():
            return

        self.stop_event = asyncio.Event()
        self.task = asyncio.create_task(
            backup_scheduler_loop(self.stop_event),
            name="cloudpilot-backup-scheduler",
        )

    async def stop(self):
        task = self.task

        if not task:
            return

        if self.stop_event:
            self.stop_event.set()

        try:
            await asyncio.shield(task)
        finally:
            if task.done():
                self.task = None
                self.stop_event = None


backup_scheduler = BackupScheduler()
