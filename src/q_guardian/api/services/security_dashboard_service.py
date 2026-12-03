"""Security dashboard aggregation service (Phase 5).

Aggregates the real backend sources (application configuration, pipeline
component health, the bounded persisted analysis history, the persisted scan
job history and the analytics summary) into a single security dashboard
snapshot for the console UI.

Every value in the returned snapshot is computed from real data; nothing is
fabricated or hardcoded. Bounded history windows keep the aggregation cheap
for the console surface.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog

from q_guardian.api.services import analytics_service, scan_service
from q_guardian.api.services.analysis import AnalysisService, get_analysis_service

logger = structlog.get_logger("api.security_dashboard")

DEFAULT_HISTORY_LIMIT = 200
DEFAULT_SCAN_LIMIT = 6


def _default_scan_history(limit: int) -> list[dict[str, Any]]:
    return scan_service.history(limit=limit)


class SecurityDashboardService:
    """Compose the Phase 5 security dashboard snapshot."""

    def __init__(
        self,
        analysis_service: AnalysisService | None = None,
        scan_history: Any = None,
        analytics_summary: Any = None,
    ) -> None:
        self._analysis = (
            analysis_service if analysis_service is not None else get_analysis_service()
        )
        self._scan_history = scan_history if scan_history is not None else _default_scan_history
        self._analytics_summary = (
            analytics_summary if analytics_summary is not None else analytics_service.summary
        )

    async def dashboard(
        self,
        *,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
        scan_limit: int = DEFAULT_SCAN_LIMIT,
    ) -> dict[str, Any]:
        """Compute the security dashboard snapshot.

        Args:
            history_limit: Maximum number of persisted analysis records aggregated.
            scan_limit: Maximum number of recent scan records surfaced.

        Returns:
            Dashboard snapshot with posture, threats, risk distribution,
            trends, system health, detection statistics and recent events.
        """
        configuration = self._analysis.configuration()
        components = self._analysis.components()
        history = await self._analysis.history()
        scans = self._scan_history(scan_limit)
        summary = self._analytics_summary()

        threats = self._threats(history[:history_limit])
        return {
            "posture": self._posture(configuration),
            "threats": threats,
            "risk_distribution": self._risk_distribution(summary),
            "recent_scans": scans,
            "trends": self._trends(summary),
            "system_health": {"components": components},
            "detection": self._detection(summary),
            "recent_security_events": threats["recent_events"],
            "generated_at": datetime.now(UTC).isoformat(),
        }

    def _posture(self, configuration: dict[str, Any]) -> dict[str, Any]:
        application = configuration.get("application") or {}
        database = configuration.get("database") or {}
        security = configuration.get("security") or {}
        ml = configuration.get("ml") or {}
        return {
            "environment": application.get("environment") or "unknown",
            "version": application.get("version") or "unknown",
            "debug": bool(application.get("debug")),
            "secret_key_configured": bool(security.get("secret_key_configured")),
            "jwt_algorithm": security.get("jwt_algorithm") or "unknown",
            "jwt_expiration_minutes": security.get("jwt_expiration_minutes"),
            "database_configured": bool(database.get("configured")),
            "database": database.get("database") or "unknown",
            "database_url_redacted": database.get("url_redacted") or "",
            "prompt_security": configuration.get("prompt_security") or {},
            "ml": ml,
        }

    def _threats(self, history: list[dict[str, Any]]) -> dict[str, Any]:
        decisions: dict[str, int] = {
            "allow": 0,
            "warn": 0,
            "review": 0,
            "block": 0,
            "unknown": 0,
        }
        findings_by_severity: dict[str, int] = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        total_findings = 0
        critical_high_findings = 0
        events: list[dict[str, Any]] = []

        for record in history:
            decision = str(record.get("decision") or "unknown").lower()
            decisions[decision] = decisions.get(decision, 0) + 1
            # Persisted history records keep ``findings`` at the top level; the
            # API list view nests them under ``payload``. Accept both shapes so
            # real threats are never reported as zero findings.
            findings = record.get("findings")
            if not isinstance(findings, list):
                payload = record.get("payload")
                findings = payload.get("findings") if isinstance(payload, dict) else None
            findings_list = (
                [finding for finding in (findings or []) if isinstance(finding, dict)]
                if isinstance(findings, list)
                else []
            )
            record_critical_high = 0
            for finding in findings_list:
                severity = str(finding.get("severity") or "low").lower()
                if severity in findings_by_severity:
                    findings_by_severity[severity] += 1
                total_findings += 1
                if severity in ("critical", "high"):
                    critical_high_findings += 1
                    record_critical_high += 1
            events.append(
                {
                    "analysis_id": record.get("analysis_id") or "",
                    "timestamp": record.get("timestamp") or record.get("created_at") or "",
                    "decision": decision,
                    "risk_score": record.get("risk_score"),
                    "finding_count": record.get("finding_count") or len(findings_list),
                    "critical_high_findings": record_critical_high,
                }
            )

        return {
            "scans_considered": len(history),
            "decisions": decisions,
            "findings": {"total": total_findings, "by_severity": findings_by_severity},
            "critical_high_findings": critical_high_findings,
            "recent_events": events,
        }

    def _risk_distribution(self, summary: dict[str, Any]) -> dict[str, Any]:
        scans = summary.get("scans") or {}
        by_verdict = scans.get("by_verdict") or {}
        distribution = {
            "low_risk": int(by_verdict.get("low_risk") or 0),
            "review": int(by_verdict.get("review") or 0),
            "high_risk": int(by_verdict.get("high_risk") or 0),
            "unknown": int(by_verdict.get("unknown") or 0),
            "total": int(scans.get("total") or 0),
            "avg_detection_rate": scans.get("avg_detection_rate"),
        }
        return {
            "verdicts": distribution,
            "source": "persisted_scan_verdicts",
        }

    def _detection(self, summary: dict[str, Any]) -> dict[str, Any]:
        scans = summary.get("scans") or {}
        detection = {
            "scans_total": int(scans.get("total") or 0),
            "scans_with_metrics": int(scans.get("scans_with_metrics") or 0),
            "avg_detection_rate": scans.get("avg_detection_rate"),
            "verdicts": scans.get("by_verdict") or {},
        }
        training = summary.get("training") or {}
        detection["trained_models"] = training.get("trained_models")
        detection["training_runs"] = training.get("runs")
        return detection

    def _trends(self, summary: dict[str, Any]) -> dict[str, Any]:
        timeline = summary.get("timeline") or []
        return {
            "days": [
                {"date": day.get("date") or "", "scans": int(day.get("scans") or 0)}
                for day in timeline
                if isinstance(day, dict)
            ],
            "scans_total": int((summary.get("scans") or {}).get("total") or 0),
            "generated_at": summary.get("generated_at"),
        }


_security_dashboard_service = SecurityDashboardService()


def get_security_dashboard_service() -> SecurityDashboardService:
    """Return the shared SecurityDashboardService singleton."""
    return _security_dashboard_service
