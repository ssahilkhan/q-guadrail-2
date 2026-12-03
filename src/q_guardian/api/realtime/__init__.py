"""Realtime scan event streaming for Q-Guardian.

Implements the WebSocket channel through which the console dashboard receives
live progress, status, completion and failure events for security scan jobs.
The channel is a real-time projection of the persisted job store: the HTTP API
remains the source of truth, and the WebSocket is best-effort delivery with
replay support for late/redisconnected subscribers.

Event payloads are JSON objects in a single machine-readable schema:

``{"type", "scan_id", "job_id", "owner", "status", "progress", "message",
"timestamp", "result", "error"}``

where ``type`` is one of ``scan.status``, ``scan.progress``,
``scan.completed``, ``scan.failed``. Terminal events (``completed`` /
``failed``) always carry the terminal ``status`` so clients can stop the
connection and fetch the persisted result through the HTTP API.
"""
