"""Fault classification engine and system health checks for SURYA-GRID."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

IST = timezone(timedelta(hours=5, minutes=30))

SOLAX_STATUS_MAP: dict[str, dict[str, str]] = {
    "100": {
        "label": "Wait Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Inverter is waiting for sufficient PV DC voltage or grid stabilization.",
    },
    "101": {
        "label": "Check Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Inverter is running pre-grid startup synchronization checks.",
    },
    "102": {
        "label": "Normal Mode",
        "ui_status": "normal",
        "severity": "healthy",
        "description": "Inverter is operating normally and feeding AC power.",
    },
    "103": {
        "label": "Fault Mode",
        "ui_status": "fault",
        "severity": "critical",
        "description": "Recoverable inverter or grid protection fault detected.",
    },
    "104": {
        "label": "Permanent Fault Mode",
        "ui_status": "fault",
        "severity": "critical",
        "description": "Critical hardware or relay failure requiring physical inspection.",
    },
    "105": {
        "label": "Update Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Firmware update is currently in progress.",
    },
    "106": {
        "label": "EPS Check Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Emergency Power Supply (backup) circuit is verifying load isolation.",
    },
    "107": {
        "label": "EPS Mode",
        "ui_status": "normal",
        "severity": "warning",
        "description": "Grid outage fallback: inverter is supplying backup EPS loads.",
    },
    "108": {
        "label": "Self-Test Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Automated grid compliance self-test is active.",
    },
    "109": {
        "label": "Idle Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Inverter is idle (low solar irradiance or overnight standby).",
    },
    "110": {
        "label": "Standby Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Inverter is in low-power standby awaiting wake threshold.",
    },
    "111": {
        "label": "PV Wake-Up Battery",
        "ui_status": "wait",
        "severity": "info",
        "description": "PV array is waking battery management system.",
    },
    "112": {
        "label": "GenCheck Mode",
        "ui_status": "wait",
        "severity": "info",
        "description": "Checking auxiliary generator input synchronization.",
    },
    "113": {
        "label": "GenRun Mode",
        "ui_status": "normal",
        "severity": "info",
        "description": "Operating in auxiliary generator synchronization mode.",
    },
}


def _parse_upload_age_minutes(upload_time: str) -> Optional[float]:
    if not upload_time:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(upload_time[:19], fmt).replace(tzinfo=IST)
            return round((datetime.now(IST) - dt).total_seconds() / 60.0, 1)
        except ValueError:
            continue
    return None


def classify_inverter_telemetry(telemetry: dict[str, Any]) -> dict[str, Any]:
    """Classify SolaX inverter status codes and electrical/telemetry anomalies."""
    findings: list[dict[str, str]] = []
    api_error = telemetry.get("error")

    if api_error:
        findings.append(
            {
                "code": "API_UNREACHABLE",
                "severity": "critical",
                "category": "Communication",
                "title": "SolaX Cloud API Failure",
                "detail": str(api_error),
                "recommended_action": "Verify SOLAX_TOKEN_ID, wifiSn registration number, and outbound HTTPS connectivity.",
            }
        )
        return {
            "ui_status": "offline",
            "status_label": "Offline / API Error",
            "highest_severity": "critical",
            "findings": findings,
        }

    status_code = str(telemetry.get("inverterStatus", "102"))
    mapped = SOLAX_STATUS_MAP.get(
        status_code,
        {
            "label": f"Unknown Code ({status_code})",
            "ui_status": "wait",
            "severity": "warning",
            "description": "Unrecognized SolaX inverterStatus code returned by cloud API.",
        },
    )
    ui_status = mapped["ui_status"]

    findings.append(
        {
            "code": f"SOLAX_{status_code}",
            "severity": mapped["severity"],
            "category": "Inverter",
            "title": mapped["label"],
            "detail": mapped["description"],
            "recommended_action": (
                "Inspect DC isolator, AC breaker, and inverter LCD fault log on-site."
                if mapped["severity"] == "critical"
                else "No immediate intervention required."
            ),
        }
    )

    # Anomaly 1: Stale telemetry check (> 20 min since uploadTime)
    age_min = _parse_upload_age_minutes(str(telemetry.get("uploadTime", "")))
    if age_min is not None and age_min > 20.0:
        findings.append(
            {
                "code": "STALE_TELEMETRY",
                "severity": "warning",
                "category": "Telemetry",
                "title": f"Stale Cloud Upload ({age_min} min old)",
                "detail": "Pocket WiFi / LAN dongle has not pushed a sample within the expected 5-15 minute window.",
                "recommended_action": "Check router Wi-Fi signal at inverter site and Pocket WiFi LED indicator.",
            }
        )
        if ui_status == "normal":
            ui_status = "offline"

    # Anomaly 2: Grid voltage & frequency bounds (Indian LV grid: 230V +/- 10%, 50Hz)
    vac = telemetry.get("vac1")
    if isinstance(vac, (int, float)) and vac > 0:
        if vac > 258.0 or vac < 190.0:
            findings.append(
                {
                    "code": "GRID_VOLTAGE_OUT_OF_RANGE",
                    "severity": "critical" if vac > 265.0 or vac < 180.0 else "warning",
                    "category": "Grid",
                    "title": f"AC Grid Voltage Anomaly ({vac:.1f} V)",
                    "detail": "Grid voltage deviates from safe Indian 230V nominal operating band (190V-258V).",
                    "recommended_action": "Verify transformer tap setting and AC distribution neutral continuity.",
                }
            )
            if vac > 265.0 or vac < 180.0:
                ui_status = "fault"

    fac = telemetry.get("fac1")
    if isinstance(fac, (int, float)) and fac > 0:
        if fac > 50.6 or fac < 49.4:
            findings.append(
                {
                    "code": "GRID_FREQ_DEVIATION",
                    "severity": "warning",
                    "category": "Grid",
                    "title": f"Grid Frequency Drift ({fac:.2f} Hz)",
                    "detail": "AC grid frequency outside 49.4-50.6 Hz nominal window.",
                    "recommended_action": "Monitor feeder stability; inverter anti-islanding may trip if drift widens.",
                }
            )

    # Anomaly 3: High DC input but zero AC injection
    dc_total = float(telemetry.get("powerdc1") or 0) + float(telemetry.get("powerdc2") or 0)
    ac_power = float(telemetry.get("acpower") or 0)
    if dc_total > 400.0 and ac_power <= 10.0:
        findings.append(
            {
                "code": "ZERO_AC_INJECTION",
                "severity": "warning",
                "category": "Inverter",
                "title": "DC Power Present Without AC Output",
                "detail": f"PV strings supplying {dc_total:.0f} W DC while AC output is {ac_power:.0f} W.",
                "recommended_action": "Check AC grid relay, export-limit CT clamp orientation, or inverter curtailment.",
            }
        )

    severity_rank = {"healthy": 0, "info": 1, "warning": 2, "critical": 3}
    highest = max(findings, key=lambda f: severity_rank.get(f["severity"], 0))["severity"]

    return {
        "ui_status": ui_status,
        "status_label": mapped["label"],
        "highest_severity": highest,
        "upload_age_minutes": age_min,
        "findings": findings,
    }


def build_system_health_checks(
    db_health: dict[str, Any],
    solax_meta: dict[str, Any],
    settings_summary: dict[str, Any],
) -> list[dict[str, str]]:
    """Produce structured health checks for the Developer diagnostics panel."""
    checks = [
        {
            "name": "SQLite Persistence",
            "status": "pass" if db_health.get("status") == "ok" else "fail",
            "detail": (
                f"Connected ({db_health.get('latency_ms')} ms) — "
                f"{db_health.get('plants_count')} plants, {db_health.get('meter_readings_count')} meter logs"
            ),
        },
        {
            "name": "SolaX Cloud Integration",
            "status": (
                "warn"
                if solax_meta.get("mode") == "simulation"
                else ("fail" if solax_meta.get("has_errors") else "pass")
            ),
            "detail": (
                "Simulation Mode (configure SOLAX_TOKEN_ID & SOLAX_SN_LIST in backend/.env for live inverters)"
                if solax_meta.get("mode") == "simulation"
                else f"Live API ({solax_meta.get('api_version')}) — {solax_meta.get('sn_count')} SN(s), "
                     f"daily calls: {solax_meta.get('daily_calls')}/{solax_meta.get('daily_limit')}"
            ),
        },
        {
            "name": "Rate-Limit & Cache Guard",
            "status": "pass",
            "detail": (
                f"Cache TTL: {solax_meta.get('cache_ttl')}s | "
                f"Last-minute calls: {solax_meta.get('calls_last_minute')}/9"
            ),
        },
        {
            "name": "Auth & Secrets Hygiene",
            "status": (
                "warn"
                if settings_summary.get("using_default_passwords")
                or settings_summary.get("using_ephemeral_secret")
                else "pass"
            ),
            "detail": (
                "Default passwords or ephemeral AUTH_SECRET active — update backend/.env before public deployment."
                if settings_summary.get("using_default_passwords")
                or settings_summary.get("using_ephemeral_secret")
                else "Custom ADMIN_PASSWORD, DEV_PASSWORD, and persistent AUTH_SECRET configured."
            ),
        },
    ]
    return checks
