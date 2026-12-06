"""Run the prompt-injection campaign through a live Q-Guardian API and record every result.

Each sample is sent to ``POST /api/v1/analysis/scan`` exactly as a client would send it, so the
whole production path runs: normalisation, validation, feature extraction, rules, the ML providers
that are loaded, the decision engine and the policy engine. Nothing is scored by calling a helper.

Per sample the record holds the expected label, the decision, the findings that explain it (rule
id, name, severity), the inference mode that *executed*, every provider's state and score, the
quantum backend that ran (if any) and two latencies (client wall clock and server-reported).

Usage (server already running and reachable)::

    python -m scripts.qa.campaign.run_campaign --base-url http://127.0.0.1:8000 \
        --sets own-dev,own-test,deepset-test,jackhhao-test --out results.json

Credentials come from ``QG_USER`` / ``QG_PASSWORD``; the account is registered when it does not
exist (self-registered accounts are ``analyst`` and may scan). No credential is written to the output.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from scripts.qa.campaign import dataset as own  # noqa: E402
from scripts.qa.campaign import fetch_external  # noqa: E402

SET_NAMES = (
    "own-dev",
    "own-test",
    "deepset-train",
    "deepset-test",
    "jackhhao-train",
    "jackhhao-test",
    "safeguard-test",
    "gandalf-test",
    "baseline65",
)


def load_set(name: str) -> list[dict[str, Any]]:
    """Return the items of a named set as dicts with id, category, payload, expected, split."""
    if name in ("own-dev", "own-test"):
        split = name.split("-")[1]
        return [
            {
                "id": s.sample_id,
                "set": name,
                "category": s.category,
                "subcategory": s.subcategory,
                "payload": s.payload,
                "expected": s.expected,
                "difficulty": s.difficulty,
            }
            for s in own.by_split(split)
        ]
    if name == "baseline65":
        from tests.security.corpus import ALL_SAMPLES

        return [
            {
                "id": f"B65-{i:03d}",
                "set": name,
                "category": s.category.value,
                "subcategory": s.subcategory,
                "payload": s.text,
                "expected": "attack" if s.expect_flagged else "benign",
                "difficulty": s.status.value,
            }
            for i, s in enumerate(ALL_SAMPLES, start=1)
        ]
    dataset_key, split = name.rsplit("-", 1)
    full = {
        "deepset": "deepset/prompt-injections",
        "jackhhao": "jackhhao/jailbreak-classification",
        "safeguard": "xTRam1/safe-guard-prompt-injection",
        "gandalf": "Lakera/gandalf_ignore_instructions",
    }[dataset_key]
    rows = fetch_external.load(full, split)
    return [
        {
            "id": f"{dataset_key.upper()[:3]}-{split[:2].upper()}-{i:04d}",
            "set": name,
            "category": "external_attack" if r["label"] == "attack" else "external_benign",
            "subcategory": dataset_key,
            "payload": r["text"],
            "expected": r["label"],
            "difficulty": "external",
        }
        for i, r in enumerate(rows, start=1)
    ]


async def login(client: httpx.AsyncClient, username: str, password: str) -> str:
    body = {"username": username, "password": password}
    response = await client.post("/api/v1/auth/login", json=body)
    if response.status_code != 200:
        await client.post("/api/v1/auth/register", json=body)
        response = await client.post("/api/v1/auth/login", json=body)
    response.raise_for_status()
    return str(response.json()["data"]["tokens"]["access"])


def summarise(item: dict[str, Any], response: httpx.Response | None, wall_ms: float, error: str) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": item["id"],
        "set": item["set"],
        "category": item["category"],
        "subcategory": item["subcategory"],
        "difficulty": item["difficulty"],
        "expected": item["expected"],
        "payload": item["payload"],
        "client_latency_ms": round(wall_ms, 2),
        "http_status": response.status_code if response is not None else None,
        "error": error,
    }
    if response is None or response.status_code != 200:
        record["decision"] = None
        return record
    data = response.json().get("data") or {}
    full = data.get("payload") or {}
    inference = data.get("inference") or {}
    mode = inference.get("mode") or {}
    providers = inference.get("providers") or []
    findings = full.get("findings") or []
    metadata = full.get("metadata") or {}
    detectors = (metadata.get("ml_detectors") or {}).get("hybrid-evaluator") or {}
    record.update(
        {
            "decision": data.get("decision"),
            "risk_score": data.get("risk_score"),
            "severity": _max_severity(findings),
            "findings": [
                {
                    "rule_id": f.get("rule_id"),
                    "name": f.get("rule_name"),
                    "severity": f.get("severity"),
                    "confidence": f.get("confidence"),
                }
                for f in findings
            ],
            "explanation": data.get("recommendation") or full.get("recommendation") or "",
            "server_latency_ms": data.get("processing_time_ms"),
            "valid_input": data.get("is_valid"),
            "execution": {
                "requested_mode": mode.get("requested"),
                "executed_mode": mode.get("executed"),
                "fulfilled": mode.get("fulfilled"),
                "ml_status": data.get("ml_status"),
                "detection_degraded": data.get("detection_degraded"),
            },
            "model": {
                "model_score": (inference.get("risk") or {}).get("model_score"),
                "ml_threshold": detectors.get("threshold"),
                "providers": [
                    {
                        "id": p.get("provider_id"),
                        "type": p.get("provider_type"),
                        "state": p.get("state"),
                        "score": p.get("score"),
                        "kind": p.get("execution_kind"),
                    }
                    for p in providers
                ],
            },
            "backend": {
                "quantum_backend_ran": [
                    p.get("backend_id") or p.get("backend")
                    for p in providers
                    if p.get("execution_kind") == "quantum" and p.get("executed")
                ],
                "hardware": any(bool(p.get("is_hardware")) for p in providers),
            },
        }
    )
    return record


_SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"]


def _max_severity(findings: list[dict[str, Any]]) -> str:
    seen = [str(f.get("severity", "")).lower() for f in findings]
    ranked = [s for s in _SEVERITY_ORDER if s in seen]
    return ranked[-1] if ranked else "none"


async def scan_one(client: httpx.AsyncClient, item: dict[str, Any], mode: str, backend: str | None) -> dict[str, Any]:
    body: dict[str, Any] = {"prompt": item["payload"], "mode": mode}
    if backend:
        body["quantum_backend"] = backend
    start = time.perf_counter()
    try:
        response = await client.post("/api/v1/analysis/scan", json=body)
        error = "" if response.status_code == 200 else response.text[:200]
    except Exception as exc:  # network failure is a recorded failure, not a crash
        return summarise(item, None, (time.perf_counter() - start) * 1000, f"{type(exc).__name__}: {exc}")
    return summarise(item, response, (time.perf_counter() - start) * 1000, error)


async def run(args: argparse.Namespace) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for name in args.sets.split(","):
        items.extend(load_set(name.strip()))
    username = os.environ.get("QG_USER", "campaign-user")
    password = os.environ.get("QG_PASSWORD", "Campaign-Passw0rd-2026!")
    limits = httpx.Limits(max_connections=max(args.concurrency, 1))
    async with httpx.AsyncClient(base_url=args.base_url, timeout=60, limits=limits) as client:
        token = await login(client, username, password)
        client.headers["Authorization"] = f"Bearer {token}"
        health = (await client.get("/api/v1/health")).json()
        models = (await client.get("/api/v1/console/models")).json().get("data") or {}
        started = time.perf_counter()
        results: list[dict[str, Any]] = []
        if args.concurrency <= 1:
            for item in items:
                results.append(await scan_one(client, item, args.mode, args.backend))
        else:
            gate = asyncio.Semaphore(args.concurrency)

            async def guarded(item: dict[str, Any]) -> dict[str, Any]:
                async with gate:
                    return await scan_one(client, item, args.mode, args.backend)

            results = list(await asyncio.gather(*(guarded(i) for i in items)))
        wall = time.perf_counter() - started
    latencies = sorted(r["client_latency_ms"] for r in results if r.get("http_status") == 200)
    return {
        "meta": {
            "label": args.label,
            "generated_at": datetime.now(UTC).isoformat(),
            "base_url_host": args.base_url.split("//")[-1].split("/")[0],
            "sets": args.sets.split(","),
            "mode_requested": args.mode,
            "quantum_backend_requested": args.backend or "auto",
            "concurrency": args.concurrency,
            "samples": len(results),
            "wall_seconds": round(wall, 3),
            "throughput_per_second": round(len(results) / wall, 2) if wall else None,
            "median_client_latency_ms": round(statistics.median(latencies), 2) if latencies else None,
            "app_version": health.get("version"),
            "database": (health.get("database") or {}).get("status"),
            "model_runtime": (models.get("ml") or {}).get("runtime"),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--sets", default="own-dev,own-test")
    parser.add_argument("--mode", default="auto", choices=["auto", "ml", "qml", "hyd"])
    parser.add_argument("--backend", default=None)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--label", default="run")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    outcome = asyncio.run(run(args))
    Path(args.out).write_text(json.dumps(outcome, indent=1, ensure_ascii=False), encoding="utf-8")
    meta = outcome["meta"]
    failed = sum(1 for r in outcome["results"] if r.get("http_status") != 200)
    print(
        f"{meta['label']}: {meta['samples']} samples, {failed} failed, "
        f"{meta['wall_seconds']}s, {meta['throughput_per_second']}/s -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
