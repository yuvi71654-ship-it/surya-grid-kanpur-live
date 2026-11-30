"""SQLite persistence layer for Kanpur solar plants and meter readings."""

from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from auth import hash_password

IST = timezone(timedelta(hours=5, minutes=30))


class Database:
    """Thread-safe SQLite store for plants and verified meter readings."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS plants (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    capacity_kwp REAL NOT NULL,
                    inverter_sn TEXT DEFAULT '',
                    source_type TEXT NOT NULL DEFAULT 'meter_only',
                    manual_status TEXT NOT NULL DEFAULT 'auto',
                    owner_type TEXT NOT NULL DEFAULT 'system',
                    owner_id TEXT NOT NULL DEFAULT '',
                    notes TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS meter_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plant_id TEXT NOT NULL,
                    meter_id TEXT NOT NULL,
                    reading_date TEXT NOT NULL,
                    energy_kwh REAL NOT NULL,
                    peak_kw REAL DEFAULT 0,
                    notes TEXT DEFAULT '',
                    recorded_by TEXT NOT NULL DEFAULT 'admin',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (plant_id) REFERENCES plants(id) ON DELETE CASCADE
                );
                """
            )
            existing_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(plants)").fetchall()
            }
            if "owner_type" not in existing_cols:
                conn.execute("ALTER TABLE plants ADD COLUMN owner_type TEXT NOT NULL DEFAULT 'system'")
            if "owner_id" not in existing_cols:
                conn.execute("ALTER TABLE plants ADD COLUMN owner_id TEXT NOT NULL DEFAULT ''")
            self._seed_if_empty(conn)
            self._seed_demo_user(conn)

    def _seed_if_empty(self, conn: sqlite3.Connection) -> None:
        count = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
        if count > 0:
            return

        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        kanpur_plants = [
            (
                "knp-iitk",
                "IIT Kanpur Microgrid Array",
                "Kalyanpur / IIT Zone",
                26.5123,
                80.2329,
                250.0,
                "",
                "solax",
                "auto",
                "Primary academic rooftop grid linked to SolaX telemetry.",
                now_iso,
            ),
            (
                "knp-panki",
                "Panki Industrial Solar Park",
                "Panki Industrial Area",
                26.4628,
                80.2356,
                420.0,
                "",
                "meter_only",
                "auto",
                "High-load industrial feeder with net-metering.",
                now_iso,
            ),
            (
                "knp-jajmau",
                "Jajmau Substation Solar Unit",
                "Jajmau East",
                26.4326,
                80.4023,
                180.0,
                "",
                "meter_only",
                "auto",
                "Substation auxiliary PV array along Ganga corridor.",
                now_iso,
            ),
            (
                "knp-kidwai",
                "Kidwai Nagar Smart Feeder",
                "South Kanpur",
                26.4368,
                80.3248,
                120.0,
                "",
                "meter_only",
                "auto",
                "Community residential rooftop cluster.",
                now_iso,
            ),
            (
                "knp-swaroop",
                "Swaroop Nagar Civic Rooftop",
                "Central Kanpur",
                26.4796,
                80.3125,
                95.0,
                "",
                "meter_only",
                "auto",
                "Municipal office building solar installation.",
                now_iso,
            ),
            (
                "knp-mandhana",
                "Mandhana Agro-Solar Node",
                "North Kanpur",
                26.5565,
                80.2145,
                160.0,
                "",
                "meter_only",
                "auto",
                "Cold-storage & irrigation feeder array.",
                now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO plants (
                id, name, zone, latitude, longitude, capacity_kwp,
                inverter_sn, source_type, manual_status, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            kanpur_plants,
        )

        # Seed 7 days of baseline meter readings for realistic production trends.
        today = datetime.now(IST).date()
        baseline_kwh = {
            "knp-iitk": 980.0,
            "knp-panki": 1680.0,
            "knp-jajmau": 710.0,
            "knp-kidwai": 465.0,
            "knp-swaroop": 360.0,
            "knp-mandhana": 620.0,
        }
        readings = []
        for day_offset in range(6, -1, -1):
            date_str = (today - timedelta(days=day_offset)).isoformat()
            weather_factor = 0.88 + ((6 - day_offset) % 4) * 0.05
            for plant_id, base in baseline_kwh.items():
                kwh = round(base * weather_factor, 1)
                peak = round(kwh / 4.8, 1)
                readings.append(
                    (
                        plant_id,
                        f"MTR-{plant_id.split('-')[1].upper()}-01",
                        date_str,
                        kwh,
                        peak,
                        "Baseline verified smart-meter reading",
                        "system",
                        now_iso,
                    )
                )
        conn.executemany(
            """
            INSERT INTO meter_readings (
                plant_id, meter_id, reading_date, energy_kwh, peak_kw,
                notes, recorded_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            readings,
        )

    def _seed_demo_user(self, conn: sqlite3.Connection) -> None:
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count > 0:
            return
        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        conn.execute(
            """
            INSERT INTO users (username, display_name, password_hash, created_at)
            VALUES (?, ?, ?, ?)
            """,
            ("kanpur_user", "Kanpur Solar Homeowner", hash_password("surya-user-123"), now_iso),
        )
        # Seed one personal plant & 3 days of readings for kanpur_user
        conn.execute(
            """
            INSERT OR IGNORE INTO plants (
                id, name, zone, latitude, longitude, capacity_kwp,
                inverter_sn, source_type, manual_status, owner_type, owner_id, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "usr-kakadeo-demo",
                "Kakadeo Home Rooftop 5kW",
                "Kakadeo",
                26.4735,
                80.2948,
                5.0,
                "",
                "meter_only",
                "auto",
                "user",
                "kanpur_user",
                "Personal residential net-metered rooftop array",
                now_iso,
            ),
        )
        today = datetime.now(IST).date()
        demo_readings = []
        for offset, kwh in ((2, 19.4), (1, 21.8), (0, 17.6)):
            d = (today - timedelta(days=offset)).isoformat()
            demo_readings.append(
                (
                    "usr-kakadeo-demo",
                    "MTR-KAKADEO-01",
                    d,
                    kwh,
                    4.1,
                    "Personal rooftop smart meter",
                    "kanpur_user",
                    now_iso,
                )
            )
        conn.executemany(
            """
            INSERT INTO meter_readings (
                plant_id, meter_id, reading_date, energy_kwh, peak_kw,
                notes, recorded_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            demo_readings,
        )

    def get_user(self, username: str) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            return dict(row) if row else None

    def create_user(self, username: str, display_name: str, password_hash: str) -> dict[str, Any]:
        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (username, display_name, password_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (username, display_name, password_hash, now_iso),
            )
            row = conn.execute("SELECT username, display_name, created_at FROM users WHERE username = ?", (username,)).fetchone()
            return dict(row)

    def health_ping(self) -> dict[str, Any]:
        """Measure DB query latency and row counts for health checks."""
        t0 = time.perf_counter()
        with self._lock, self._connect() as conn:
            plants_count = conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0]
            meters_count = conn.execute("SELECT COUNT(*) FROM meter_readings").fetchone()[0]
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "status": "ok",
            "latency_ms": latency_ms,
            "plants_count": plants_count,
            "meter_readings_count": meters_count,
        }

    def list_plants(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM plants ORDER BY capacity_kwp DESC").fetchall()
            return [dict(r) for r in rows]

    def get_plant(self, plant_id: str) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            return dict(row) if row else None

    def update_plant_status(self, plant_id: str, manual_status: str, notes: Optional[str] = None) -> bool:
        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            if notes is not None:
                cur = conn.execute(
                    "UPDATE plants SET manual_status = ?, notes = ?, updated_at = ? WHERE id = ?",
                    (manual_status, notes, now_iso, plant_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE plants SET manual_status = ?, updated_at = ? WHERE id = ?",
                    (manual_status, now_iso, plant_id),
                )
            return cur.rowcount > 0

    def upsert_plant(self, payload: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        plant_id = payload["id"]
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO plants (
                    id, name, zone, latitude, longitude, capacity_kwp,
                    inverter_sn, source_type, manual_status, owner_type, owner_id, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    zone = excluded.zone,
                    latitude = excluded.latitude,
                    longitude = excluded.longitude,
                    capacity_kwp = excluded.capacity_kwp,
                    inverter_sn = excluded.inverter_sn,
                    source_type = excluded.source_type,
                    manual_status = excluded.manual_status,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    plant_id,
                    payload["name"],
                    payload["zone"],
                    float(payload["latitude"]),
                    float(payload["longitude"]),
                    float(payload["capacity_kwp"]),
                    payload.get("inverter_sn", ""),
                    payload.get("source_type", "meter_only"),
                    payload.get("manual_status", "auto"),
                    payload.get("owner_type", "admin"),
                    payload.get("owner_id", ""),
                    payload.get("notes", ""),
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
            return dict(row)

    def delete_plant(self, plant_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM plants WHERE id = ?", (plant_id,))
            return cur.rowcount > 0

    def add_meter_reading(
        self,
        plant_id: str,
        meter_id: str,
        reading_date: str,
        energy_kwh: float,
        peak_kw: float,
        notes: str,
        recorded_by: str,
    ) -> dict[str, Any]:
        now_iso = datetime.now(IST).isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO meter_readings (
                    plant_id, meter_id, reading_date, energy_kwh, peak_kw,
                    notes, recorded_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plant_id,
                    meter_id,
                    reading_date,
                    energy_kwh,
                    peak_kw,
                    notes,
                    recorded_by,
                    now_iso,
                ),
            )
            row = conn.execute(
                """
                SELECT m.*, p.name AS plant_name
                FROM meter_readings m
                JOIN plants p ON p.id = m.plant_id
                WHERE m.id = ?
                """,
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def list_meter_readings(self, limit: int = 50, owner_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if owner_id is not None:
                rows = conn.execute(
                    """
                    SELECT m.*, p.name AS plant_name
                    FROM meter_readings m
                    JOIN plants p ON p.id = m.plant_id
                    WHERE p.owner_type = 'user' AND p.owner_id = ?
                    ORDER BY m.reading_date DESC, m.id DESC
                    LIMIT ?
                    """,
                    (owner_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.*, p.name AS plant_name
                    FROM meter_readings m
                    JOIN plants p ON p.id = m.plant_id
                    ORDER BY m.reading_date DESC, m.id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_meter_reading(self, reading_id: int) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT m.*, p.owner_type, p.owner_id
                FROM meter_readings m
                JOIN plants p ON p.id = m.plant_id
                WHERE m.id = ?
                """,
                (reading_id,),
            ).fetchone()
            return dict(row) if row else None

    def delete_meter_reading(self, reading_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM meter_readings WHERE id = ?", (reading_id,))
            return cur.rowcount > 0

    def get_energy_aggregates(self, owner_id: Optional[str] = None) -> dict[str, Any]:
        """Compute total metered kWh, today's metered kWh, per-plant totals, and daily series."""
        today_str = datetime.now(IST).date().isoformat()
        where_clause = "WHERE p.owner_type = 'user' AND p.owner_id = ?" if owner_id is not None else "WHERE p.owner_type != 'user'"
        params_today: tuple[Any, ...] = (today_str, owner_id) if owner_id is not None else (today_str,)
        params_only: tuple[Any, ...] = (owner_id,) if owner_id is not None else ()

        with self._lock, self._connect() as conn:
            totals_row = conn.execute(
                f"""
                SELECT
                    COALESCE(SUM(m.energy_kwh), 0) AS total_kwh,
                    COALESCE(SUM(CASE WHEN m.reading_date = ? THEN m.energy_kwh ELSE 0 END), 0) AS today_kwh
                FROM meter_readings m
                JOIN plants p ON p.id = m.plant_id
                {where_clause}
                """,
                params_today,
            ).fetchone()

            by_plant_rows = conn.execute(
                f"""
                SELECT
                    m.plant_id,
                    COALESCE(SUM(m.energy_kwh), 0) AS total_kwh,
                    COALESCE(SUM(CASE WHEN m.reading_date = ? THEN m.energy_kwh ELSE 0 END), 0) AS today_kwh,
                    MAX(m.peak_kw) AS max_peak_kw,
                    COUNT(*) AS readings_count
                FROM meter_readings m
                JOIN plants p ON p.id = m.plant_id
                {where_clause}
                GROUP BY m.plant_id
                """,
                params_today,
            ).fetchall()

            daily_rows = conn.execute(
                f"""
                SELECT m.reading_date, ROUND(SUM(m.energy_kwh), 2) AS total_kwh
                FROM meter_readings m
                JOIN plants p ON p.id = m.plant_id
                {where_clause}
                GROUP BY m.reading_date
                ORDER BY m.reading_date DESC
                LIMIT 14
                """,
                params_only,
            ).fetchall()

        return {
            "total_meter_kwh": round(float(totals_row["total_kwh"]), 2),
            "today_meter_kwh": round(float(totals_row["today_kwh"]), 2),
            "by_plant": {r["plant_id"]: dict(r) for r in by_plant_rows},
            "daily_series": [dict(r) for r in reversed(daily_rows)],
        }
