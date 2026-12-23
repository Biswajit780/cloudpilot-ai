import asyncio
from pathlib import Path

import pytest

from src.api import backup_scheduler as module


def test_backup_is_due_without_existing_backups(monkeypatch):
    monkeypatch.setattr(module, "list_backups", lambda: [])
    assert module.backup_is_due() is True


def test_backup_is_not_due_with_recent_backup(monkeypatch, tmp_path):
    backup = tmp_path / "cloudpilot_auto_test.sqlite3"
    backup.touch()

    monkeypatch.setattr(module, "list_backups", lambda: [backup])
    monkeypatch.setattr(
        Path,
        "stat",
        lambda self: type("Stat", (), {"st_mtime": 1000})(),
    )

    assert module.backup_is_due(now=1000 + 3600) is False


def test_backup_becomes_due_after_24_hours(monkeypatch, tmp_path):
    backup = tmp_path / "cloudpilot_auto_test.sqlite3"
    backup.touch()

    monkeypatch.setattr(module, "list_backups", lambda: [backup])
    monkeypatch.setattr(
        Path,
        "stat",
        lambda self: type("Stat", (), {"st_mtime": 1000})(),
    )

    assert module.backup_is_due(
        now=1000 + module.BACKUP_INTERVAL_SECONDS
    ) is True


def test_run_backup_cycle_creates_and_prunes(monkeypatch):
    calls = []

    def fake_create_backup():
        calls.append("create")
        return {
            "valid": True,
            "backup_path": "/tmp/test.sqlite3",
            "size_bytes": 100,
        }

    def fake_prune(retain):
        calls.append(("prune", retain))
        return []

    monkeypatch.setattr(module, "create_backup", fake_create_backup)
    monkeypatch.setattr(module, "prune_backups", fake_prune)

    result = asyncio.run(module.run_backup_cycle())

    assert result["valid"] is True
    assert calls == [
        "create",
        ("prune", module.BACKUP_RETENTION_COUNT),
    ]


def test_invalid_backup_does_not_prune(monkeypatch):
    pruned = []

    monkeypatch.setattr(
        module,
        "create_backup",
        lambda: {"valid": False},
    )
    monkeypatch.setattr(
        module,
        "prune_backups",
        lambda retain: pruned.append(retain),
    )

    with pytest.raises(RuntimeError, match="verification"):
        asyncio.run(module.run_backup_cycle())

    assert pruned == []


def test_backup_scheduler_start_is_idempotent(monkeypatch):
    async def fake_loop(stop_event):
        await stop_event.wait()

    monkeypatch.setattr(module, "backup_scheduler_loop", fake_loop)

    async def scenario():
        scheduler = module.BackupScheduler()

        await scheduler.start()
        first_task = scheduler.task

        await scheduler.start()

        assert scheduler.task is first_task

        await scheduler.stop()

        assert scheduler.task is None
        assert scheduler.stop_event is None

    asyncio.run(scenario())


def test_backup_scheduler_stop_without_start():
    async def scenario():
        scheduler = module.BackupScheduler()
        await scheduler.stop()

        assert scheduler.task is None
        assert scheduler.stop_event is None

    asyncio.run(scenario())


def test_backup_scheduler_restarts_after_stop(monkeypatch):
    async def fake_loop(stop_event):
        await stop_event.wait()

    monkeypatch.setattr(module, "backup_scheduler_loop", fake_loop)

    async def scenario():
        scheduler = module.BackupScheduler()

        await scheduler.start()
        await scheduler.stop()

        await scheduler.start()
        assert scheduler.task is not None

        await scheduler.stop()
        assert scheduler.task is None

    asyncio.run(scenario())
