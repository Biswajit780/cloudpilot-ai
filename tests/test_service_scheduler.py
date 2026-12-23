import asyncio
from datetime import datetime, timedelta, timezone

from src.api import service_scheduler as scheduler_module
from src.api.service_scheduler import ServiceScheduler, service_is_due


def test_service_without_previous_check_is_due():
    service = {
        "service_id": "service-1",
        "interval_seconds": 60,
        "last_checked_at": None,
    }

    assert service_is_due(service, datetime.now(timezone.utc).isoformat())


def test_service_becomes_due_after_interval():
    now = datetime.now(timezone.utc)
    service = {
        "service_id": "service-1",
        "interval_seconds": 60,
        "last_checked_at": (now - timedelta(seconds=61)).isoformat(),
    }

    assert service_is_due(service, now.isoformat())


def test_service_is_not_due_before_interval():
    now = datetime.now(timezone.utc)
    service = {
        "service_id": "service-1",
        "interval_seconds": 60,
        "last_checked_at": (now - timedelta(seconds=30)).isoformat(),
    }

    assert not service_is_due(service, now.isoformat())


def test_invalid_last_check_timestamp_is_due():
    service = {
        "service_id": "service-1",
        "interval_seconds": 60,
        "last_checked_at": "not-a-timestamp",
    }

    assert service_is_due(service, datetime.now(timezone.utc).isoformat())


def test_scheduler_start_is_idempotent(monkeypatch):
    started = asyncio.Event()

    async def fake_scheduler_loop(stop_event):
        started.set()
        await stop_event.wait()

    monkeypatch.setattr(
        scheduler_module,
        "scheduler_loop",
        fake_scheduler_loop,
    )

    scheduler = ServiceScheduler()

    async def scenario():
        await scheduler.start()
        await started.wait()

        first_task = scheduler.task

        await scheduler.start()

        assert scheduler.task is first_task

        await scheduler.stop()

        assert scheduler.task is None
        assert scheduler.stop_event is None

    asyncio.run(scenario())


def test_scheduler_stop_is_safe_when_not_started():
    scheduler = ServiceScheduler()

    async def scenario():
        await scheduler.stop()

        assert scheduler.task is None
        assert scheduler.stop_event is None

    asyncio.run(scenario())


def test_scheduler_can_restart_after_stop(monkeypatch):
    start_count = 0

    async def fake_scheduler_loop(stop_event):
        nonlocal start_count
        start_count += 1
        await stop_event.wait()

    monkeypatch.setattr(
        scheduler_module,
        "scheduler_loop",
        fake_scheduler_loop,
    )

    scheduler = ServiceScheduler()

    async def scenario():
        await scheduler.start()
        await asyncio.sleep(0)
        await scheduler.stop()

        await scheduler.start()
        await asyncio.sleep(0)
        await scheduler.stop()

        assert start_count == 2
        assert scheduler.task is None

    asyncio.run(scenario())


def test_scheduler_stop_waits_for_active_work(monkeypatch):
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_scheduler_loop(stop_event):
        started.set()
        await release.wait()

    monkeypatch.setattr(
        scheduler_module,
        "scheduler_loop",
        fake_scheduler_loop,
    )

    scheduler = ServiceScheduler()

    async def scenario():
        await scheduler.start()
        await started.wait()

        stop_task = asyncio.create_task(scheduler.stop())

        await asyncio.sleep(0)

        assert not stop_task.done()
        assert scheduler.task is not None

        release.set()
        await stop_task

        assert scheduler.task is None
        assert scheduler.stop_event is None

    asyncio.run(scenario())


def test_cancelled_stop_does_not_cancel_scheduler(monkeypatch):
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_scheduler_loop(stop_event):
        started.set()
        await release.wait()

    monkeypatch.setattr(
        scheduler_module,
        "scheduler_loop",
        fake_scheduler_loop,
    )

    scheduler = ServiceScheduler()

    async def scenario():
        await scheduler.start()
        await started.wait()

        scheduler_task = scheduler.task
        stop_task = asyncio.create_task(scheduler.stop())

        await asyncio.sleep(0)

        stop_task.cancel()

        try:
            await stop_task
        except asyncio.CancelledError:
            pass

        assert not scheduler_task.cancelled()
        assert scheduler.task is scheduler_task

        release.set()
        await scheduler.stop()

        assert scheduler.task is None

    asyncio.run(scenario())
