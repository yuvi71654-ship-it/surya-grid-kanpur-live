import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from fault_classifier import classify_inverter_telemetry, build_system_health_checks

class TestFaultClassifier(unittest.TestCase):
    def test_normal_inverter_telemetry(self):
        sample = {
            "inverter_sn": "SOLAX-KNP-01",
            "upload_time": "2026-11-30 14:00:00",
            "inverterStatus": "102",
            "ac_power_w": 5000,
            "dc_power_pv1_w": 2600,
            "dc_power_pv2_w": 2500,
            "grid_voltage_v": 230.5,
            "inverter_temp_c": 45.0,
            "yield_today_kwh": 28.5,
            "yield_total_kwh": 12500.0,
        }
        res = classify_inverter_telemetry(sample)
        self.assertEqual(res["ui_status"], "normal")
        self.assertEqual(res["highest_severity"], "healthy")

    def test_fault_mode_classification(self):
        sample = {
            "inverter_sn": "SOLAX-KNP-02",
            "upload_time": "2026-11-30 14:00:00",
            "inverterStatus": "103",
            "ac_power_w": 0,
            "grid_voltage_v": 175.0,
            "inverter_temp_c": 88.0,
        }
        res = classify_inverter_telemetry(sample)
        self.assertEqual(res["ui_status"], "fault")
        self.assertEqual(res["highest_severity"], "critical")
        self.assertGreater(len(res["findings"]), 0)

    def test_system_health_checks(self):
        db_health = {"status": "ok", "latency_ms": 1.2}
        solax_meta = {"is_live": False, "mode": "simulation", "daily_calls_used": 5}
        settings_summary = {"host": "127.0.0.1", "port": 8000}
        checks = build_system_health_checks(db_health, solax_meta, settings_summary)
        self.assertIsInstance(checks, list)
        self.assertGreater(len(checks), 0)
        self.assertIn("name", checks[0])

if __name__ == "__main__":
    unittest.main()
