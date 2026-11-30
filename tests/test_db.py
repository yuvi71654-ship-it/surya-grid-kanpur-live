import unittest
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from db import Database

class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_path = Path(self.temp_file.name)
        self.temp_file.close()
        self.db = Database(self.temp_path)

    def tearDown(self):
        try:
            self.temp_path.unlink()
        except Exception:
            pass

    def test_seed_plants(self):
        plants = self.db.list_plants()
        self.assertGreaterEqual(len(plants), 6)
        ids = [p["id"] for p in plants]
        self.assertIn("knp-iitk", ids)
        self.assertIn("knp-panki", ids)

    def test_upsert_and_get_plant(self):
        payload = {
            "id": "knp-custom-test",
            "name": "Custom Test Plant Kanpur",
            "capacity_kwp": 75.0,
            "latitude": 26.4700,
            "longitude": 80.3500,
            "status": "normal",
            "owner_type": "user",
            "owner_token": "usr-test-123",
            "zone": "Kanpur North",
            "inverter_sn": "SOLAX-TEST-01",
        }
        res = self.db.upsert_plant(payload)
        self.assertEqual(res["id"], "knp-custom-test")

        fetched = self.db.get_plant("knp-custom-test")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["name"], "Custom Test Plant Kanpur")

    def test_meter_reading_and_aggregates(self):
        reading = self.db.add_meter_reading(
            plant_id="knp-iitk",
            meter_id="MTR-IITK-01",
            reading_date="2026-11-30",
            energy_kwh=350.0,
            peak_kw=42.0,
            notes="Automated test reading",
            recorded_by="admin"
        )
        self.assertIsInstance(reading, dict)
        self.assertEqual(reading.get("meter_id"), "MTR-IITK-01")

        readings = self.db.list_meter_readings(limit=10)
        self.assertGreater(len(readings), 0)

        agg = self.db.get_energy_aggregates()
        self.assertIn("total_meter_kwh", agg)

    def test_create_and_get_user(self):
        user = self.db.create_user("citizen_test", "Citizen Kanpur", "hash_pw_123")
        self.assertEqual(user["username"], "citizen_test")

        found = self.db.get_user("citizen_test")
        self.assertIsNotNone(found)
        self.assertEqual(found["display_name"], "Citizen Kanpur")

    def test_health_ping(self):
        status = self.db.health_ping()
        self.assertEqual(status.get("status"), "ok")

if __name__ == "__main__":
    unittest.main()
