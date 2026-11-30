"""Secure SolaX Cloud API client with caching, rate-limit protection, and simulation fallback."""

from __future__ import annotations

import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from config import Settings
from fault_classifier import classify_inverter_telemetry

IST = timezone(timedelta(hours=5, minutes=30))


def mask_sn(sn: str) -> str:
    """Mask serial number for public User responses."""
    if not sn:
        return ""
    if len(sn) <= 4:
        return "*" * len(sn)
    return f"{sn[:2]}{'*' * (len(sn) - 4)}{sn[-2:]}"


class SolaxClient:
    """Caches SolaX Cloud responses to protect rate limits and hide credentials."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, Any]] = {}
        self._minute_timestamps: list[float] = []
        self._daily_date: str = datetime.now(IST).date().isoformat()
        self._daily_calls: int = 0
        self._sim_fault_scenario: str = "none"

    @property
    def is_live_configured(self) -> bool:
        return bool(self.settings.solax_token_id and self.settings.solax_sn_list)

    def set_sim_fault_scenario(self, scenario: str) -> str:
        allowed = {"none", "inverter_fault_103", "grid_overvoltage", "stale_telemetry"}
        if scenario not in allowed:
            raise ValueError(f"Unsupported simulation scenario: {scenario}")
        with self._lock:
            self._sim_fault_scenario = scenario
            self._cache.clear()
        return scenario

    def get_sim_fault_scenario(self) -> str:
        with self._lock:
            return self._sim_fault_scenario

    def _prune_rate_counters(self) -> None:
        now = time.time()
        today = datetime.now(IST).date().isoformat()
        if today != self._daily_date:
            self._daily_date = today
            self._daily_calls = 0
        self._minute_timestamps = [t for t in self._minute_timestamps if now - t < 60.0]

    def _can_call_upstream(self) -> tuple[bool, Optional[str]]:
        self._prune_rate_counters()
        if len(self._minute_timestamps) >= 9:
            return False, "Per-minute SolaX safety limit (9 req/min) reached; serving cached data."
        if self._daily_calls >= self.settings.solax_daily_call_limit:
            return False, "Daily SolaX API budget reached; serving cached data."
        return True, None

    def _fetch_upstream(self, sn: str) -> dict[str, Any]:
        """Perform the actual HTTPS call to SolaX Cloud API v2 or v1."""
        t0 = time.perf_counter()
        if self.settings.solax_api_version == "v2":
            body = json.dumps({"wifiSn": sn}).encode("utf-8")
            req = urllib.request.Request(
                self.settings.solax_api_url,
                data=body,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "tokenId": self.settings.solax_token_id,
                    "User-Agent": "SURYA-GRID-Kanpur/1.0",
                },
            )
        else:
            qs = urllib.parse.urlencode({"tokenId": self.settings.solax_token_id, "sn": sn})
            url = f"{self.settings.solax_api_url}?{qs}"
            req = urllib.request.Request(
                url,
                method="GET",
                headers={"User-Agent": "SURYA-GRID-Kanpur/1.0"},
            )

        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                raw_text = resp.read().decode("utf-8")
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            payload = json.loads(raw_text)
        except urllib.error.HTTPError as exc:
            return {
                "error": f"SolaX HTTP {exc.code}: {exc.reason}",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            }
        except Exception as exc:  # noqa: BLE001 - network/JSON resilience
            return {
                "error": f"SolaX network error: {type(exc).__name__}: {exc}",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            }

        if not payload.get("success"):
            return {
                "error": payload.get("exception") or f"SolaX error code {payload.get('code')}",
                "latency_ms": latency_ms,
                "raw_code": payload.get("code"),
            }

        result = payload.get("result") or {}
        normalized = {
            "sn": result.get("sn", sn),
            "inverterSN": result.get("inverterSN", "UNKNOWN"),
            "acpower": float(result.get("acpower") or 0.0),
            "yieldtoday": float(result.get("yieldtoday") or 0.0),
            "yieldtotal": float(result.get("yieldtotal") or 0.0),
            "inverterStatus": str(result.get("inverterStatus") or "102"),
            "uploadTime": str(result.get("uploadTime") or ""),
            "powerdc1": float(result.get("powerdc1") or 0.0),
            "powerdc2": float(result.get("powerdc2") or 0.0),
            "vac1": float(result.get("vac1") or 231.5),
            "fac1": float(result.get("fac1") or 50.0),
            "batPower": float(result.get("batPower") or 0.0),
            "soc": result.get("soc"),
            "feedinpower": float(result.get("feedinpower") or 0.0),
            "latency_ms": latency_ms,
            "source": f"solax_{self.settings.solax_api_version}",
            "error": None,
        }
        return normalized

    def _build_simulated_telemetry(self, sn: str, scenario: str) -> dict[str, Any]:
        """Generate realistic Kanpur daytime solar curve telemetry when live keys are absent."""
        now_ist = datetime.now(IST)
        hour_float = now_ist.hour + now_ist.minute / 60.0
        # Kanpur solar irradiance curve peaking near 12:30 IST
        solar_factor = max(0.0, math.sin(math.pi * (hour_float - 6.0) / 12.0)) if 6.0 <= hour_float <= 18.0 else 0.0
        ac_power = round(4200.0 * solar_factor + (120.0 if solar_factor > 0 else 0.0), 1)
        dc1 = round(ac_power * 0.54, 1)
        dc2 = round(ac_power * 0.49, 1)
        yield_today = round(max(0.4, 21.8 * min(1.0, max(0.05, (hour_float - 6.0) / 10.0))), 2)
        status = "102" if solar_factor > 0.02 else "109"
        vac1 = 232.4
        fac1 = 50.01
        upload_time = (now_ist - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")

        if scenario == "inverter_fault_103":
            status = "103"
            ac_power = 0.0
            dc1 = 1180.0
            dc2 = 960.0
        elif scenario == "grid_overvoltage":
            status = "102"
            vac1 = 268.7
            fac1 = 50.72
        elif scenario == "stale_telemetry":
            upload_time = (now_ist - timedelta(minutes=34)).strftime("%Y-%m-%d %H:%M:%S")

        return {
            "sn": sn,
            "inverterSN": "SIM-H340006008",
            "acpower": ac_power,
            "yieldtoday": yield_today,
            "yieldtotal": 14820.6,
            "inverterStatus": status,
            "uploadTime": upload_time,
            "powerdc1": dc1,
            "powerdc2": dc2,
            "vac1": vac1,
            "fac1": fac1,
            "batPower": round(ac_power * 0.12, 1),
            "soc": 78,
            "feedinpower": round(ac_power * 0.72, 1),
            "latency_ms": 4.2,
            "source": "simulation",
            "error": None,
        }

    def get_inverter_snapshot(self, sn: str, force_refresh: bool = False) -> dict[str, Any]:
        """Return cached or freshly fetched inverter telemetry + fault classification."""
        now = time.time()
        with self._lock:
            cached = self._cache.get(sn)
            scenario = self._sim_fault_scenario

        if not self.is_live_configured:
            telemetry = self._build_simulated_telemetry(sn, scenario)
            classification = classify_inverter_telemetry(telemetry)
            return {
                "telemetry": telemetry,
                "classification": classification,
                "cache_hit": False,
                "cache_age_seconds": 0,
            }

        if cached and not force_refresh:
            age = now - cached["fetched_at"]
            if age < self.settings.solax_cache_ttl_seconds:
                return {
                    "telemetry": cached["telemetry"],
                    "classification": cached["classification"],
                    "cache_hit": True,
                    "cache_age_seconds": round(age, 1),
                }

        with self._lock:
            allowed, guard_msg = self._can_call_upstream()
            if not allowed and cached:
                age = now - cached["fetched_at"]
                return {
                    "telemetry": cached["telemetry"],
                    "classification": cached["classification"],
                    "cache_hit": True,
                    "cache_age_seconds": round(age, 1),
                    "rate_limit_notice": guard_msg,
                }
            if not allowed:
                err_payload = {"sn": sn, "error": guard_msg, "source": f"solax_{self.settings.solax_api_version}"}
                return {
                    "telemetry": err_payload,
                    "classification": classify_inverter_telemetry(err_payload),
                    "cache_hit": False,
                    "cache_age_seconds": 0,
                }
            self._minute_timestamps.append(now)
            self._daily_calls += 1

        telemetry = self._fetch_upstream(sn)
        classification = classify_inverter_telemetry(telemetry)

        with self._lock:
            self._cache[sn] = {
                "fetched_at": time.time(),
                "telemetry": telemetry,
                "classification": classification,
            }

        return {
            "telemetry": telemetry,
            "classification": classification,
            "cache_hit": False,
            "cache_age_seconds": 0,
        }

    def get_all_snapshots(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Fetch snapshots for all configured SNs (or one simulated primary SN)."""
        sns = list(self.settings.solax_sn_list) if self.is_live_configured else ["SIM-KANPUR-01"]
        return [self.get_inverter_snapshot(sn, force_refresh=force_refresh) for sn in sns]

    def get_meta(self, snapshots: list[dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            self._prune_rate_counters()
            return {
                "mode": "live" if self.is_live_configured else "simulation",
                "api_version": self.settings.solax_api_version,
                "sn_count": len(self.settings.solax_sn_list) if self.is_live_configured else 1,
                "cache_ttl": self.settings.solax_cache_ttl_seconds,
                "calls_last_minute": len(self._minute_timestamps),
                "daily_calls": self._daily_calls,
                "daily_limit": self.settings.solax_daily_call_limit,
                "sim_fault_scenario": self._sim_fault_scenario,
                "has_errors": any(bool(s["telemetry"].get("error")) for s in snapshots),
            }
