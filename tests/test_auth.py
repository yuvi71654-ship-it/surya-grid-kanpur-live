import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from auth import (
    hash_password,
    verify_password,
    create_token,
    parse_bearer_token,
    verify_role_credentials,
    has_role,
)
from config import load_settings

class TestAuth(unittest.TestCase):
    def setUp(self):
        self.settings = load_settings()

    def test_password_hashing(self):
        pw = "KanpurSolar@2026"
        hashed = hash_password(pw)
        self.assertTrue(verify_password(pw, hashed))
        self.assertFalse(verify_password("wrong_password", hashed))

    def test_jwt_token_lifecycle(self):
        token_info = create_token("developer", self.settings, subject="dev_user", display_name="Dev Engineer")
        self.assertIn("token", token_info)
        self.assertEqual(token_info["role"], "developer")
        self.assertEqual(token_info["username"], "dev_user")

        payload = parse_bearer_token(f"Bearer {token_info['token']}", self.settings)
        self.assertIsNotNone(payload)
        self.assertEqual(payload.get("sub"), "dev_user")
        self.assertEqual(payload.get("role"), "developer")

    def test_invalid_bearer_token(self):
        self.assertIsNone(parse_bearer_token("", self.settings))
        self.assertIsNone(parse_bearer_token("Bearer bad.jwt.token", self.settings))
        self.assertIsNone(parse_bearer_token("Basic 123456", self.settings))

    def test_role_hierarchy(self):
        admin_session = {"sub": "admin", "role": "admin"}
        self.assertTrue(has_role(admin_session, "admin"))
        self.assertTrue(has_role(admin_session, "user"))

        user_session = {"sub": "citizen1", "role": "user"}
        self.assertTrue(has_role(user_session, "user"))
        self.assertFalse(has_role(user_session, "admin"))
        self.assertFalse(has_role(user_session, "developer"))

    def test_verify_credentials(self):
        self.assertTrue(verify_role_credentials("admin", self.settings.admin_password, self.settings))
        self.assertTrue(verify_role_credentials("developer", self.settings.dev_password, self.settings))
        self.assertFalse(verify_role_credentials("admin", "wrong_admin_pass", self.settings))
        self.assertFalse(verify_role_credentials("unknown", "pass", self.settings))

if __name__ == "__main__":
    unittest.main()
