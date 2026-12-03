"""job_to_scan_event must work on a real Job (it used to read attributes Job does not have)."""

from __future__ import annotations

import pytest

from q_guardian.api.realtime.events import (
    EVENT_COMPLETED,
    EVENT_FAILED,
    EVENT_PROGRESS,
    EVENT_STATUS,
    job_to_scan_event,
)
from q_guardian.api.services.job_runner import Job


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("queued", EVENT_STATUS),
        ("running", EVENT_PROGRESS),
        ("succeeded", EVENT_COMPLETED),
        ("failed", EVENT_FAILED),
    ],
)
def test_event_for_each_job_state(status: str, expected: str) -> None:
    job = Job(kind="scan.run", label="scan")
    job.status = status
    job.result, job.error = {"verdict": "ok"}, "boom"
    ev = job_to_scan_event(job)
    assert ev["type"] == expected and ev["job_id"] == job.id
    assert ev["owner"] is None and ev["progress"] is None
    assert (ev["result"] is not None) == (status == "succeeded")
    assert (ev["error"] is not None) == (status == "failed")


def test_non_scan_job_rejected() -> None:
    with pytest.raises(ValueError, match=r"not a scan.run job"):
        job_to_scan_event(Job(kind="training.run", label="x"))
