"""Async job manager with capped concurrency and cancellation support."""
from __future__ import annotations

import asyncio
from typing import Any, Optional

from .config import settings
from .runner import execute_run


class JobManager:
    def __init__(self, max_concurrent: int = 2) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._cancel_events: dict[str, asyncio.Event] = {}

    def submit_run(
        self,
        *,
        run_id: str,
        target_url: str,
        rules: list[str],
        select_addon: bool = False,
        timer_delay_seconds: Optional[float] = None,
        timer_tolerance_ms: Optional[int] = None,
        parent_run_id: Optional[str] = None,
        retested_finding_id: Optional[str] = None,
    ) -> None:
        cancel_event = asyncio.Event()
        self._cancel_events[run_id] = cancel_event

        async def _worker() -> None:
            from .db import update_run, utc_now_iso

            try:
                async with self._semaphore:
                    await asyncio.wait_for(
                        execute_run(
                            run_id,
                            target_url,
                            rules,
                            select_addon=select_addon,
                            timer_delay_seconds=timer_delay_seconds,
                            timer_tolerance_ms=timer_tolerance_ms,
                            parent_run_id=parent_run_id,
                            retested_finding_id=retested_finding_id,
                            cancel_event=cancel_event,
                        ),
                        timeout=settings.run_timeout_seconds,
                    )
            except asyncio.CancelledError:
                update_run(
                    run_id,
                    status="cancelled",
                    current_step="Cancelled by user",
                    finished_at=utc_now_iso(),
                    error="Run was cancelled before completion.",
                )
            except asyncio.TimeoutError:
                update_run(
                    run_id,
                    status="failed",
                    current_step="Timed out",
                    finished_at=utc_now_iso(),
                    error=f"Run exceeded {settings.run_timeout_seconds}s timeout limit.",
                )
            finally:
                self._tasks.pop(run_id, None)
                self._cancel_events.pop(run_id, None)

        task = asyncio.create_task(_worker())
        self._tasks[run_id] = task

    def cancel_run(self, run_id: str) -> bool:
        ev = self._cancel_events.get(run_id)
        if not ev:
            return False
        ev.set()
        from .db import update_run, utc_now_iso

        update_run(
            run_id,
            status="cancelled",
            current_step="Cancelling…",
            finished_at=utc_now_iso(),
            error="Run was cancelled by user.",
        )
        task = self._tasks.get(run_id)
        if task and not task.done():
            task.cancel()
        return True

    def active_count(self) -> int:
        return len(self._tasks)


job_manager = JobManager(max_concurrent=settings.max_concurrent_runs)
