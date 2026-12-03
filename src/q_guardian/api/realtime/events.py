"""Scan event schema and mapping helpers for the realtime channel.

Q-Guardian scan events follow one schema shared by the backend publisher and
the console frontend:

.. code-block:: json

    {
      "type": "scan.progress",
      "scan_id": "<job id>",
      "job_id": "<job id>",
      "owner": "<principal subject>",
      "status": "running",
      "progress": 45,
      "message": "Running k-fold cross-validation",
      "timestamp": "2026-09-17T10:00:00Z",
      "result": null,
      "error": null
    }

``scan.completed`` events include the persisted ``result`` dict and
``scan.failed`` events include the ``error`` string. ``progress`` is an
optional 0-100 integer; ``message`` is a human-readable progress line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from q_guardian.api.services.job_runner import Job

#: Event emitted with an initial snapshot / state change (no progress step).
EVENT_STATUS = "scan.status"
#: Event emitted for a progress update (``progress`` may be null).
EVENT_PROGRESS = "scan.progress"
#: Terminal success event; carries the persisted scan result.
EVENT_COMPLETED = "scan.completed"
#: Terminal failure event; carries the error message.
EVENT_FAILED = "scan.failed"

#: Statuses that terminate a scan feed (stop reconnects, clean up).
TERMINAL_EVENT_TYPES = frozenset({EVENT_COMPLETED, EVENT_FAILED})

_TERMINAL_STATUSES = frozenset({"succeeded", "failed"})


def job_to_scan_event(job: Job, *, message: str | None = None) -> dict[str, Any]:
    """Build a realtime scan event dict from a live ``Job`` record.

    Args:
        job: The job record being projected onto the channel.
        message: Optional override for the human-readable message; falls back
            to ``job.label``.

    Returns:
        A scan event payload following the module schema.

    Raises:
        ValueError: If the job is not a ``scan.run`` job.
    """
    if job.kind != "scan.run":
        msg = f"job {job.id} is not a scan.run job ({job.kind})"
        raise ValueError(msg)

    if job.status == "succeeded":
        event_type = EVENT_COMPLETED
    elif job.status == "failed":
        event_type = EVENT_FAILED
    elif job.status == "running":
        event_type = EVENT_PROGRESS
    else:
        event_type = EVENT_STATUS

    return {
        "type": event_type,
        "scan_id": job.id,
        "job_id": job.id,
        # ``Job`` has no owner or numeric progress (it is __slots__-only); the schema allows null.
        "owner": getattr(job, "owner", None),
        "status": job.status,
        "progress": getattr(job, "progress_value", None),
        "message": message if message is not None else (job.label or ""),
        "timestamp": job.finished_at or job.started_at or job.created_at,
        "result": job.result if job.status == "succeeded" else None,
        "error": job.error if job.status == "failed" else None,
    }


def record_to_scan_event(record: dict[str, Any]) -> dict[str, Any] | None:
    """Map a generic job-runner record to a scan event, or ``None``.

    The job runner emits generic records (``kind``, ``status``, ``message``,
    ``progress``, ``result``, ``error``, ``timestamp``). Only ``scan.run``
    records are forwarded to the scan channel.

    Args:
        record: A generic event record from :class:`JobRunner`.

    Returns:
        A scan event dict, or ``None`` when the record is not a scan job.
    """
    if record.get("kind") != "scan.run":
        return None
    status = str(record.get("status", "queued"))
    if status == "succeeded":
        event_type = EVENT_COMPLETED
    elif status == "failed":
        event_type = EVENT_FAILED
    elif isinstance(record.get("message"), str) and record.get("message"):
        event_type = EVENT_PROGRESS
    else:
        event_type = EVENT_STATUS
    return {
        "type": event_type,
        "scan_id": record.get("job_id"),
        "job_id": record.get("job_id"),
        "owner": record.get("owner"),
        "status": status,
        "progress": record.get("progress"),
        "message": record.get("message", ""),
        "timestamp": record.get("timestamp", ""),
        "result": record.get("result") if status == "succeeded" else None,
        "error": record.get("error") if status == "failed" else None,
    }


def is_terminal_status(status: str) -> bool:
    """Return ``True`` when a job status is terminal for the channel."""
    return status in _TERMINAL_STATUSES
