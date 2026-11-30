import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from config import load_settings
from auth import create_token, parse_bearer_token

class TestAPIConfigAndSecurity(unittest.TestCase):
    def setUp(self):
        self.settings = load_settings()

    def test_server_configuration(self):
        self.assertEqual(self.settings.host, "127.0.0.1")
        self.assertEqual(self.settings.port, 8000)
        self.assertTrue(self.settings.serve_frontend)
        self.assertIsInstance(self.settings.allowed_origins, tuple)

    def test_token_exchange(self):
        for role in ["admin", "developer", "user"]:
            token_info = create_token(role, self.settings, subject=f"{role}_test")
            decoded = parse_bearer_token(f"Bearer {token_info['token']}", self.settings)
            self.assertIsNotNone(decoded)
            self.assertEqual(decoded["role"], role)

if __name__ == "__main__":
    unittest.main()
