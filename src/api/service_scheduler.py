"""Background scheduler for monitored HTTP services."""

import asyncio
import logging

from src.api.service_manager import (
    list_monitored_services,
    perform_service_check,
)

logger = logging.getLogger("cloudpilot.api.service_scheduler")

POLL_INTERVAL_SECONDS = 5
MAX_CONCURRENT_CHECKS = 5


def service_is_due(service, now):
    """Return whether a service is due for its next check."""

    last_checked = service.get("last_checked_at")

    if not last_checked:
        return True

    from datetime import datetime, timedelta

    try:
        last_time = datetime.fromisoformat(
            last_checked.replace("Z", "+00:00")
        )
        current_time = datetime.fromisoformat(
            now.replace("Z", "+00:00")
        )

        if last_time.tzinfo is None:
            from datetime import timezone
            last_time = last_time.replace(tzinfo=timezone.utc)

        if current_time.tzinfo is None:
            from datetime import timezone
            current_time = current_time.replace(tzinfo=timezone.utc)

        return current_time >= (
            last_time + timedelta(seconds=service["interval_seconds"])
        )

    except (TypeError, ValueError, OverflowError):
        logger.warning(
            "Invalid last_checked_at for service %s",
            service.get("service_id"),
        )
        return True


async def run_service_check(service_id, semaphore):
    """Run one blocking network check without blocking the event loop."""

    async with semaphore:
        try:
            return await asyncio.to_thread(
                perform_service_check,
                service_id,
            )
        except Exception:
            logger.exception(
                "Scheduled service check failed for service %s",
                service_id,
            )
            return None


async def scheduler_loop(stop_event):
    """Poll enabled services and execute checks when they are due."""

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

    logger.info("Service monitoring scheduler started")

    try:
        while not stop_event.is_set():
            try:
                from datetime import datetime, timezone

                now = datetime.now(timezone.utc).isoformat()
                services = await asyncio.to_thread(
                    list_monitored_services,
                    True,
                )

                due_services = [
                    service
                    for service in services
                    if service_is_due(service, now)
                ]

                if due_services:
                    await asyncio.gather(
                        *[
                            run_service_check(
                                service["service_id"],
                                semaphore,
                            )
                            for service in due_services
                        ]
                    )

            except Exception:
                logger.exception(
                    "Service scheduler iteration failed"
                )

            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=POLL_INTERVAL_SECONDS,
                )
            except asyncio.TimeoutError:
                pass

    finally:
        logger.info("Service monitoring scheduler stopped")


class ServiceScheduler:
    """Manage the lifecycle of the service monitoring task."""

    def __init__(self):
        self.stop_event = None
        self.task = None

    async def start(self):
        if self.task and not self.task.done():
            return

        self.stop_event = asyncio.Event()
        self.task = asyncio.create_task(
            scheduler_loop(self.stop_event),
            name="cloudpilot-service-scheduler",
        )

    async def stop(self):
        """Stop the scheduler and allow active checks to finish."""

        task = self.task

        if not task:
            return

        if self.stop_event:
            self.stop_event.set()

        try:
            # Do not cancel the scheduler while its worker threads
            # may still be performing blocking network checks.
            await asyncio.shield(task)

        finally:
            if task.done():
                self.task = None
                self.stop_event = None


service_scheduler = ServiceScheduler()
