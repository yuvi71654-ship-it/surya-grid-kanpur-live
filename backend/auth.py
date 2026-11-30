"""Stateless HMAC-SHA256 authentication and role-based access control."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional

from config import Settings

ROLE_LEVELS = {
    "user": 0,
    "admin": 1,
    "developer": 2,
}

TOKEN_TTL_SECONDS = 8 * 3600


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def verify_role_credentials(role: str, password: str, settings: Settings) -> bool:
    """Verify password for admin or developer using constant-time comparison."""
    if role == "admin":
        expected = settings.admin_password
    elif role == "developer":
        expected = settings.dev_password
    else:
        return False
    return hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8"))


def hash_password(password: str) -> str:
    """Hash a user password with PBKDF2-HMAC-SHA256 and a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a PBKDF2-HMAC-SHA256 hash."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected_hex = parts
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def create_token(
    role: str,
    settings: Settings,
    subject: str = "",
    display_name: str = "",
    ttl_seconds: int = TOKEN_TTL_SECONDS,
) -> dict:
    """Create a signed HMAC-SHA256 bearer token for the requested role."""
    now = int(time.time())
    sub = subject or role
    name = display_name or role.title()
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload_dict = {
        "role": role,
        "sub": sub,
        "name": name,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload = _b64url_encode(json.dumps(payload_dict).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    token = f"{header}.{payload}.{_b64url_encode(sig)}"
    return {
        "token": token,
        "role": role,
        "username": sub,
        "display_name": name,
        "expires_at": payload_dict["exp"],
    }


def parse_bearer_token(auth_header: Optional[str], settings: Settings) -> Optional[dict]:
    """Validate Authorization: Bearer <token> and return payload if valid."""
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    parts = token.split(".")
    if len(parts) != 3:
        return None

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None

    if not isinstance(payload, dict) or payload.get("role") not in ROLE_LEVELS:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def has_role(session: Optional[dict], minimum_role: str) -> bool:
    """Return True when the session meets or exceeds minimum_role privilege."""
    current_role = session.get("role", "user") if session else "user"
    return ROLE_LEVELS.get(current_role, 0) >= ROLE_LEVELS[minimum_role]
