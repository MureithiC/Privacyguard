"""Queue a background job, or run it inline when TASKS_EAGER=true (development, tests, single-box demos)."""

from __future__ import annotations

from app.core.config import get_settings


def dispatch(name: str, *args: str) -> None:
    from app.worker import tasks

    eager = {"run_scan": tasks.run_scan_job, "run_schedule": tasks.run_schedule_job}
    queued = {"run_scan": tasks.task_run_scan, "run_schedule": tasks.task_run_schedule}
    if get_settings().tasks_eager:
        eager[name](*args)
    else:
        queued[name].delay(*args)
