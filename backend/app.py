"""HTTP API server for SURYA-GRID Kanpur (pure Python 3 stdlib)."""

from __future__ import annotations

import json
import mimetypes
import re
import secrets
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from auth import (
    create_token,
    has_role,
    hash_password,
    parse_bearer_token,
    verify_password,
    verify_role_credentials,
)
from config import DB_PATH, DOCS_DIR, Settings, load_settings
from db import Database
from fault_classifier import build_system_health_checks, classify_inverter_telemetry
from solax_client import SolaxClient, mask_sn

IST = timezone(timedelta(hours=5, minutes=30))
PLANT_ID_RE = re.compile(r"^[a-z0-9\-]{3,40}$")
USERNAME_RE = re.compile(r"^[a-z0-9_.\-]{3,30}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AppState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = Database(DB_PATH)
        self.solax = SolaxClient(settings)


def _derive_plant_snapshot(
    plant: dict[str, Any],
    meter_by_plant: dict[str, Any],
    solax_snapshots: list[dict[str, Any]],
    request_owner_token: str = "",
) -> dict[str, Any]:
    """Combine DB plant metadata, meter aggregates, and live SolaX telemetry."""
    meter_info = meter_by_plant.get(plant["id"], {})
    today_kwh = float(meter_info.get("today_kwh") or 0.0)
    total_kwh = float(meter_info.get("total_kwh") or 0.0)
    max_peak_kw = float(meter_info.get("max_peak_kw") or 0.0)

    # Link primary or matching SN SolaX telemetry
    linked_snapshot: Optional[dict[str, Any]] = None
    if plant["source_type"] == "solax" and solax_snapshots:
        if plant.get("inverter_sn"):
            linked_snapshot = next(
                (s for s in solax_snapshots if s["telemetry"].get("sn") == plant["inverter_sn"]),
                solax_snapshots[0],
            )
        else:
            linked_snapshot = solax_snapshots[0]

    manual_status = plant.get("manual_status", "auto")
    now_ist = datetime.now(IST)
    daytime_factor = 0.65 if 6 <= now_ist.hour <= 18 else 0.0

    if linked_snapshot:
        tel = linked_snapshot["telemetry"]
        cls = linked_snapshot["classification"]
        live_kw = round(float(tel.get("acpower") or 0.0) / 1000.0, 2)
        today_kwh = round(today_kwh + float(tel.get("yieldtoday") or 0.0), 2)
        total_kwh = round(total_kwh + float(tel.get("yieldtotal") or 0.0), 2)
        status = cls["ui_status"] if manual_status == "auto" else manual_status
        status_label = cls["status_label"] if manual_status == "auto" else manual_status.title()
        upload_time = tel.get("uploadTime") or plant["updated_at"]
    else:
        status = "normal" if manual_status == "auto" else manual_status
        status_label = "Metered Online" if status == "normal" else status.title()
        live_kw = round(max_peak_kw * daytime_factor, 2) if status == "normal" else 0.0
        upload_time = plant["updated_at"]

    owner_type = plant.get("owner_type", "system")
    is_mine = bool(request_owner_token and owner_type == "user" and plant.get("owner_id") == request_owner_token)

    return {
        "id": plant["id"],
        "name": plant["name"],
        "zone": plant["zone"],
        "latitude": plant["latitude"],
        "longitude": plant["longitude"],
        "capacity_kwp": plant["capacity_kwp"],
        "source_type": plant["source_type"],
        "manual_status": manual_status,
        "owner_type": owner_type,
        "is_mine": is_mine,
        "status": status,
        "status_label": status_label,
        "live_kw": live_kw,
        "today_kwh": round(today_kwh, 2),
        "total_kwh": round(total_kwh, 2),
        "notes": plant["notes"],
        "last_updated": upload_time,
    }


def _sanitize_telemetry_for_role(snapshot: dict[str, Any], include_dev_fields: bool) -> dict[str, Any]:
    tel = dict(snapshot["telemetry"])
    if not include_dev_fields:
        tel["sn"] = mask_sn(str(tel.get("sn", "")))
        tel["inverterSN"] = mask_sn(str(tel.get("inverterSN", "")))
        # Strip detailed electrical internals for unauthenticated public view
        return {
            "sn": tel["sn"],
            "acpower": tel.get("acpower", 0),
            "yieldtoday": tel.get("yieldtoday", 0),
            "yieldtotal": tel.get("yieldtotal", 0),
            "inverterStatus": tel.get("inverterStatus", "102"),
            "uploadTime": tel.get("uploadTime", ""),
            "source": tel.get("source", ""),
            "ui_status": snapshot["classification"]["ui_status"],
            "status_label": snapshot["classification"]["status_label"],
        }

    return {
        "telemetry": tel,
        "classification": snapshot["classification"],
        "cache_hit": snapshot["cache_hit"],
        "cache_age_seconds": snapshot["cache_age_seconds"],
        "rate_limit_notice": snapshot.get("rate_limit_notice"),
    }


class SuryaRequestHandler(BaseHTTPRequestHandler):
    server_version = "SuryaGridHTTP/1.0"

    @property
    def state(self) -> AppState:
        return self.server.app_state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        timestamp = datetime.now(IST).strftime("%H:%M:%S")
        print(f"[{timestamp}] {self.address_string()} - {format % args}")

    def _cors_origin(self) -> str:
        origin = (self.headers.get("Origin") or "").rstrip("/")
        allowed = self.state.settings.allowed_origins
        if origin and (origin in allowed or origin.startswith("http://localhost:") or origin.startswith("http://127.0.0.1:")):
            return origin
        return allowed[0] if allowed else "*"

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", self._cors_origin())
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Owner-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> tuple[Optional[dict[str, Any]], Optional[str]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Invalid Content-Length header."
        if length <= 0 or length > 65536:
            return None, "Request body missing or exceeds 64 KB limit."
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Malformed JSON payload."
        if not isinstance(parsed, dict):
            return None, "JSON body must be an object."
        return parsed, None

    def _get_session(self) -> Optional[dict]:
        return parse_bearer_token(self.headers.get("Authorization"), self.state.settings)

    def _get_owner_token(self) -> str:
        token = (self.headers.get("X-Owner-Token") or "").strip()
        return token if OWNER_TOKEN_RE.match(token) else ""

    def _require_owner_token(self) -> Optional[str]:
        token = self._get_owner_token()
        if not token:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Missing or invalid X-Owner-Token header for personal plant operations."},
            )
            return None
        return token

    def _require_role(self, role: str) -> Optional[dict]:
        session = self._get_session()
        if not session:
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": f"{role.title()} authentication required."})
            return None
        if not has_role(session, role):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Insufficient permissions; {role} role required."})
            return None
        return session

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            db_health = self.state.db.health_ping()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "service": "SURYA-GRID Kanpur API",
                    "mode": "live" if self.state.solax.is_live_configured else "simulation",
                    "db": db_health,
                    "timestamp": datetime.now(IST).isoformat(timespec="seconds"),
                },
            )
            return

        if path == "/api/auth/me":
            session = self._get_session()
            self._send_json(
                HTTPStatus.OK,
                {
                    "authenticated": bool(session),
                    "role": session["role"] if session else None,
                    "username": session.get("sub") if session else None,
                    "display_name": session.get("name") if session else None,
                    "expires_at": session["exp"] if session else None,
                },
            )
            return

        if path == "/api/dashboard":
            session = self._require_role("user")
            if not session:
                return
            self._handle_dashboard(parsed.query, session)
            return

        if path in ("/api/meters", "/api/admin/meters"):
            if not self._require_role("admin"):
                return
            qs = parse_qs(parsed.query)
            limit = min(200, max(1, int(qs.get("limit", ["40"])[0])))
            self._send_json(HTTPStatus.OK, {"readings": self.state.db.list_meter_readings(limit=limit)})
            return

        if path == "/api/user/meters":
            session = self._require_role("user")
            if not session:
                return
            qs = parse_qs(parsed.query)
            limit = min(100, max(1, int(qs.get("limit", ["30"])[0])))
            self._send_json(
                HTTPStatus.OK,
                {"readings": self.state.db.list_meter_readings(limit=limit, owner_id=session["sub"])},
            )
            return

        if path in ("/api/dev/telemetry", "/api/developer/telemetry"):
            if not self._require_role("developer"):
                return
            qs = parse_qs(parsed.query)
            force = qs.get("force", ["false"])[0].lower() == "true"
            plant_id = qs.get("plant_id", [None])[0]
            self._handle_dev_telemetry(force_refresh=force, plant_id=plant_id)
            return

        if path in ("/api/dev/health", "/api/developer/health"):
            if not self._require_role("developer"):
                return
            db_health = self.state.db.health_ping()
            solax_ok = self.state.solax.is_live_configured
            plants = self.state.db.list_plants()
            self._send_json(HTTPStatus.OK, {
                "checks": {
                    "database": {"ok": db_health.get("status") == "ok", "detail": db_health.get("status"), "latency_ms": db_health.get("latency_ms", 0)},
                    "solax_api": {"ok": solax_ok, "detail": "live" if solax_ok else "simulation mode"},
                    "plant_count": {"ok": len(plants) > 0, "detail": f"{len(plants)} plants registered"},
                    "auth_service": {"ok": True, "detail": "HMAC-SHA256 JWT active"},
                    "frontend_serve": {"ok": self.state.settings.serve_frontend, "detail": "serving docs/" if self.state.settings.serve_frontend else "disabled"},
                }
            })
            return

        if path in ("/api/dev/faults", "/api/developer/faults"):
            if not self._require_role("developer"):
                return
            qs = parse_qs(parsed.query)
            plant_id = qs.get("plant_id", [None])[0]
            simulate = qs.get("simulate", ["false"])[0].lower() == "true"
            plant = self.state.db.get_plant(plant_id) if plant_id else None
            snapshots = self.state.solax.get_all_snapshots()
            primary_tel = dict(snapshots[0]["telemetry"]) if snapshots else {"inverterStatus": "102"}
            if simulate:
                primary_tel["inverterStatus"] = "103"
                primary_tel["vac1"] = 262.4
                primary_tel["uploadTime"] = "2026-01-01 00:00:00"
            classification = classify_inverter_telemetry(primary_tel)
            faults = [
                {
                    "code": f.get("code", "INFO"),
                    "severity": f.get("severity", "info"),
                    "description": f"{f.get('title', '')}: {f.get('detail', '')}".strip(": "),
                }
                for f in classification.get("findings", [])
                if f.get("severity") != "healthy" or simulate
            ]
            if plant and plant.get("manual_status") == "fault" and not faults:
                faults.append({
                    "code": "MANUAL_FAULT",
                    "severity": "critical",
                    "description": f"Plant {plant['name']} manually flagged in fault state.",
                })
            self._send_json(HTTPStatus.OK, {"plant_id": plant_id, "faults": faults, "simulated": simulate})
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        if self.state.settings.serve_frontend:
            self._serve_static(path)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static serving disabled."})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        if path == "/api/auth/register":
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            username = str(body.get("username", "")).strip().lower()
            display_name = str(body.get("display_name", "")).strip()[:60] or username
            password = str(body.get("password", ""))
            if not USERNAME_RE.match(username):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Username must be 3-30 characters (lowercase letters, numbers, ., _, -)."},
                )
                return
            if len(password) < 4 or len(password) > 128:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Password must be at least 4 characters."})
                return
            if self.state.db.get_user(username):
                self._send_json(HTTPStatus.CONFLICT, {"error": "Username already exists. Please sign in instead."})
                return
            self.state.db.create_user(username, display_name, hash_password(password))
            token_data = create_token("user", self.state.settings, subject=username, display_name=display_name)
            self._send_json(HTTPStatus.CREATED, token_data)
            return

        if path == "/api/auth/login":
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            role = str(body.get("role", "")).strip().lower()
            password = str(body.get("password", ""))
            if role == "user":
                username = str(body.get("username", "")).strip().lower()
                user = self.state.db.get_user(username)
                if not user or not verify_password(password, user["password_hash"]):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid username or password."})
                    return
                token_data = create_token(
                    "user",
                    self.state.settings,
                    subject=user["username"],
                    display_name=user["display_name"],
                )
                self._send_json(HTTPStatus.OK, token_data)
                return
            if role not in ("admin", "developer"):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Role must be 'user', 'admin', or 'developer'."})
                return
            if not verify_role_credentials(role, password, self.state.settings):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid credentials."})
                return
            token_data = create_token(role, self.state.settings, subject=role, display_name=role.title())
            self._send_json(HTTPStatus.OK, token_data)
            return

        if path in ("/api/meters", "/api/admin/meters"):
            session = self._require_role("admin")
            if not session:
                return
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            self._handle_add_meter(body, session["role"])
            return

        if path in ("/api/plants", "/api/admin/plants"):
            if not self._require_role("admin"):
                return
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            self._handle_upsert_plant(body, owner_type="admin", owner_id="")
            return

        if path == "/api/user/plants":
            session = self._require_role("user")
            if not session:
                return
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            self._handle_upsert_plant(body, owner_type="user", owner_id=session["sub"])
            return

        if path == "/api/user/meters":
            session = self._require_role("user")
            if not session:
                return
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            plant_id = str(body.get("plant_id", "")).strip()
            plant = self.state.db.get_plant(plant_id)
            if not plant:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Selected plant_id does not exist."})
                return
            if plant.get("owner_type") != "user" or plant.get("owner_id") != session["sub"]:
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "You can only log meter readings for your own personal solar plant."},
                )
                return
            self._handle_add_meter(body, session["sub"])
            return

        if path == "/api/dev/simulate-fault":
            if not self._require_role("developer"):
                return
            body, err = self._read_json_body()
            if err or body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return
            scenario = str(body.get("scenario", "none")).strip()
            try:
                active = self.state.solax.set_sim_fault_scenario(scenario)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, {"sim_fault_scenario": active})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})

    def do_PATCH(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        admin_match = re.match(r"^/api/plants/([a-z0-9\-]+)/status$", path)
        user_match = re.match(r"^/api/user/plants/([a-z0-9\-]+)/status$", path)

        if not admin_match and not user_match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        if admin_match:
            if not self._require_role("admin"):
                return
            plant_id = admin_match.group(1)
        else:
            session = self._require_role("user")
            if not session:
                return
            plant_id = user_match.group(1)
            plant = self.state.db.get_plant(plant_id)
            if not plant:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Plant not found."})
                return
            if plant.get("owner_type") != "user" or plant.get("owner_id") != session["sub"]:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "You can only update your own personal plant."})
                return

        body, err = self._read_json_body()
        if err or body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
            return

        manual_status = str(body.get("manual_status", "")).strip().lower()
        if manual_status not in {"auto", "normal", "wait", "fault", "offline"}:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid manual_status value."})
            return
        notes = body.get("notes")
        updated = self.state.db.update_plant_status(
            plant_id,
            manual_status,
            str(notes)[:300] if notes is not None else None,
        )
        if not updated:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Plant not found."})
            return
        self._send_json(HTTPStatus.OK, {"updated": True, "plant_id": plant_id, "manual_status": manual_status})

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        admin_meter_match = re.match(r"^/api/(?:admin/)?meters/(\d+)$", path)
        user_meter_match = re.match(r"^/api/user/meters/(\d+)$", path)
        user_plant_match = re.match(r"^/api/user/plants/([a-z0-9\-]+)$", path)

        if admin_meter_match:
            if not self._require_role("admin"):
                return
            reading_id = int(admin_meter_match.group(1))
            if not self.state.db.delete_meter_reading(reading_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Meter reading not found."})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True, "id": reading_id})
            return

        if user_meter_match:
            session = self._require_role("user")
            if not session:
                return
            reading_id = int(user_meter_match.group(1))
            reading = self.state.db.get_meter_reading(reading_id)
            if not reading:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Meter reading not found."})
                return
            if reading.get("owner_type") != "user" or reading.get("owner_id") != session["sub"]:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "You can only delete your own meter readings."})
                return
            self.state.db.delete_meter_reading(reading_id)
            self._send_json(HTTPStatus.OK, {"deleted": True, "id": reading_id})
            return

        if user_plant_match:
            session = self._require_role("user")
            if not session:
                return
            plant_id = user_plant_match.group(1)
            plant = self.state.db.get_plant(plant_id)
            if not plant:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Plant not found."})
                return
            if plant.get("owner_type") != "user" or plant.get("owner_id") != session["sub"]:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "You can only delete your own personal plant."})
                return
            self.state.db.delete_plant(plant_id)
            self._send_json(HTTPStatus.OK, {"deleted": True, "plant_id": plant_id})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})

    def _handle_dashboard(self, query_string: str, session: dict[str, Any]) -> None:
        qs = parse_qs(query_string)
        current_user = str(session.get("sub", ""))
        force = qs.get("force", ["false"])[0].lower() == "true" and has_role(session, "developer")

        plants_raw = self.state.db.list_plants()
        if session["role"] == "user":
            # Keep user data strictly isolated: show city/admin plants and only this user's personal plants
            plants_raw = [
                p for p in plants_raw if p.get("owner_type") != "user" or p.get("owner_id") == current_user
            ]

        city_aggregates = self.state.db.get_energy_aggregates(owner_id=None)
        user_aggregates = self.state.db.get_energy_aggregates(owner_id=current_user)
        combined_by_plant = {**city_aggregates["by_plant"], **user_aggregates["by_plant"]}

        solax_snapshots = self.state.solax.get_all_snapshots(force_refresh=force)
        solax_meta = self.state.solax.get_meta(solax_snapshots)

        plants = [
            _derive_plant_snapshot(
                p,
                combined_by_plant,
                solax_snapshots,
                request_owner_token=current_user,
            )
            for p in plants_raw
        ]

        my_plants = [p for p in plants if p["is_mine"]]
        city_plants = [p for p in plants if p["owner_type"] != "user"]

        def _summarize(subset: list[dict[str, Any]]) -> dict[str, Any]:
            lifetime = round(sum(p["total_kwh"] for p in subset), 2)
            counts = {"normal": 0, "wait": 0, "fault": 0, "offline": 0}
            for item in subset:
                counts[item["status"]] = counts.get(item["status"], 0) + 1
            return {
                "plant_count": len(subset),
                "total_capacity_kwp": round(sum(p["capacity_kwp"] for p in subset), 1),
                "total_live_kw": round(sum(p["live_kw"] for p in subset), 2),
                "total_today_kwh": round(sum(p["today_kwh"] for p in subset), 2),
                "total_lifetime_kwh": lifetime,
                "co2_saved_kg": round(lifetime * 0.82, 1),
                "readings_today": len(subset),
                "status_counts": counts,
            }

        self._send_json(
            HTTPStatus.OK,
            {
                "role": session["role"],
                "username": current_user,
                "display_name": session.get("name", current_user),
                "city": "Kanpur, Uttar Pradesh",
                "generated_at": datetime.now(IST).isoformat(timespec="seconds"),
                "mode": solax_meta["mode"],
                "solax_mode": solax_meta["mode"],
                "user_summary": _summarize(my_plants),
                "user_daily_series": user_aggregates["daily_series"],
                "my_plants": my_plants,
                "summary": _summarize(city_plants),
                "daily_series": city_aggregates["daily_series"],
                "city_plants": city_plants,
                "plants": plants,
                "solax_public": [_sanitize_telemetry_for_role(s, include_dev_fields=False) for s in solax_snapshots],
            },
        )

    def _handle_dev_telemetry(self, force_refresh: bool, plant_id: Optional[str] = None) -> None:
        snapshots = self.state.solax.get_all_snapshots(force_refresh=force_refresh)
        solax_meta = self.state.solax.get_meta(snapshots)
        db_health = self.state.db.health_ping()
        settings_summary = {
            "using_default_passwords": self.state.settings.using_default_passwords,
            "using_ephemeral_secret": self.state.settings.using_ephemeral_secret,
        }
        health_checks = build_system_health_checks(db_health, solax_meta, settings_summary)
        primary_tel = dict(snapshots[0]["telemetry"]) if snapshots else {}
        plant = self.state.db.get_plant(plant_id) if plant_id else None
        base_kw = round(float(plant["capacity_kwp"]) * 0.62, 2) if plant else round(float(primary_tel.get("acpower") or 3200) / 1000.0, 2)
        power_series = [
            {"kw": round(base_kw * f, 2)}
            for f in (0.58, 0.69, 0.81, 0.93, 1.0, 0.95, 0.87, 0.91)
        ]
        self._send_json(
            HTTPStatus.OK,
            {
                "plant_id": plant_id,
                "telemetry": primary_tel,
                "power_series": power_series,
                "solax_meta": solax_meta,
                "health_checks": health_checks,
                "inverters": [_sanitize_telemetry_for_role(s, include_dev_fields=True) for s in snapshots],
            },
        )

    def _handle_add_meter(self, body: dict[str, Any], role: str) -> None:
        plant_id = str(body.get("plant_id", "")).strip()
        meter_id = str(body.get("meter_id") or f"MTR-{plant_id.upper()}").strip()[:40]
        reading_date = str(body.get("reading_date", "")).strip()
        notes = str(body.get("notes", "")).strip()[:250]

        if not self.state.db.get_plant(plant_id):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Selected plant_id does not exist."})
            return
        if not meter_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "meter_id is required."})
            return
        if not DATE_RE.match(reading_date):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "reading_date must be YYYY-MM-DD."})
            return
        try:
            energy_kwh = float(body.get("energy_kwh", -1))
            peak_kw = float(body.get("peak_kw", 0) or 0)
        except (TypeError, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "energy_kwh and peak_kw must be numeric."})
            return
        if energy_kwh < 0 or energy_kwh > 1_000_000 or peak_kw < 0 or peak_kw > 100_000:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Energy or peak kW value out of realistic bounds."})
            return

        created = self.state.db.add_meter_reading(
            plant_id=plant_id,
            meter_id=meter_id,
            reading_date=reading_date,
            energy_kwh=round(energy_kwh, 2),
            peak_kw=round(peak_kw, 2),
            notes=notes,
            recorded_by=role,
        )
        self._send_json(HTTPStatus.CREATED, {"reading": created})

    def _handle_upsert_plant(
        self,
        body: dict[str, Any],
        owner_type: str = "admin",
        owner_id: str = "",
    ) -> None:
        raw_id = str(body.get("id", "")).strip().lower()
        if owner_type == "user" and not raw_id:
            plant_id = f"usr-{secrets.token_hex(4)}"
        else:
            plant_id = raw_id

        name = str(body.get("name", "")).strip()[:80]
        zone = str(body.get("zone", "")).strip()[:60]
        if not PLANT_ID_RE.match(plant_id) or not name or not zone:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Provide valid id (lowercase letters/numbers/hyphens), name, and zone."},
            )
            return

        if owner_type == "user":
            existing = self.state.db.get_plant(plant_id)
            if existing and (existing.get("owner_type") != "user" or existing.get("owner_id") != owner_id):
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "That plant ID belongs to another site. Leave ID blank to auto-generate."},
                )
                return

        try:
            raw_lat = body.get("latitude") if body.get("latitude") is not None else body.get("lat")
            raw_lon = body.get("longitude") if body.get("longitude") is not None else body.get("lon")
            lat = float(raw_lat)
            lon = float(raw_lon)
            cap = float(body["capacity_kwp"])
        except (KeyError, TypeError, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "latitude, longitude, and capacity_kwp must be numeric."})
            return
        if not (25.8 <= lat <= 27.1 and 79.7 <= lon <= 81.0):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Coordinates must be within the Kanpur metropolitan region (Lat 25.8-27.1, Lon 79.7-81.0)."},
            )
            return
        if cap <= 0 or cap > 50_000:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "capacity_kwp must be between 0 and 50,000."})
            return

        inverter_sn = str(body.get("inverter_sn") or body.get("solax_sn") or "").strip()[:40] if owner_type == "admin" else ""
        plant = self.state.db.upsert_plant(
            {
                "id": plant_id,
                "name": name,
                "zone": zone,
                "latitude": lat,
                "longitude": lon,
                "capacity_kwp": cap,
                "inverter_sn": inverter_sn,
                "source_type": "solax" if inverter_sn else "meter_only",
                "manual_status": "auto",
                "owner_type": owner_type,
                "owner_id": owner_id,
                "notes": str(body.get("notes", "")).strip()[:250],
            }
        )

        # Optional initial meter reading for convenience when creating a personal plant
        raw_init_kwh = body.get("initial_kwh")
        if raw_init_kwh not in (None, ""):
            try:
                init_kwh = float(raw_init_kwh)
            except (TypeError, ValueError):
                init_kwh = -1.0
            if 0 <= init_kwh <= 1_000_000:
                self.state.db.add_meter_reading(
                    plant_id=plant_id,
                    meter_id=str(body.get("meter_id") or f"MTR-{plant_id.upper()}").strip()[:40],
                    reading_date=datetime.now(IST).date().isoformat(),
                    energy_kwh=round(init_kwh, 2),
                    peak_kw=round(cap * 0.75, 2),
                    notes="Initial personal plant reading",
                    recorded_by=owner_type,
                )

        self._send_json(HTTPStatus.CREATED, {"plant": plant})

    def _serve_static(self, req_path: str) -> None:
        rel_path = "index.html" if req_path in ("/", "") else req_path.lstrip("/")
        target = (DOCS_DIR / rel_path).resolve()
        if not str(target).startswith(str(DOCS_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
            return
        mime_type, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


class SuryaHTTPServer(ThreadingHTTPServer):
    # Prevent silent port-sharing on Windows when another instance is already running
    allow_reuse_address = False


def run_server() -> None:
    settings = load_settings()
    server = SuryaHTTPServer((settings.host, settings.port), SuryaRequestHandler)
    server.app_state = AppState(settings)  # type: ignore[attr-defined]
    mode = "LIVE SolaX Cloud" if server.app_state.solax.is_live_configured else "SIMULATION"  # type: ignore[attr-defined]
    print(f"SURYA-GRID Kanpur API listening on http://{settings.host}:{settings.port} [{mode}]")
    if settings.using_default_passwords:
        print("WARNING: Default Admin/Dev passwords active. Set ADMIN_PASSWORD and DEV_PASSWORD in backend/.env.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SURYA-GRID server...")
        server.server_close()


if __name__ == "__main__":
    run_server()
