"""Configuration loader for SURYA-GRID Kanpur backend."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
DOCS_DIR = PROJECT_ROOT / "docs"
DB_PATH = BASE_DIR / "surya_grid.db"


def _load_dotenv_file(path: Path) -> None:
    """Populate os.environ from a .env file without overriding existing OS variables."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_file(BASE_DIR / ".env")
_load_dotenv_file(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    serve_frontend: bool
    allowed_origins: tuple[str, ...]
    admin_password: str
    dev_password: str
    using_default_passwords: bool
    auth_secret: str
    using_ephemeral_secret: bool
    solax_token_id: str
    solax_sn_list: tuple[str, ...]
    solax_api_version: str
    solax_api_url: str
    solax_cache_ttl_seconds: int
    solax_daily_call_limit: int


def load_settings() -> Settings:
    """Build immutable runtime settings from environment variables."""
    admin_pw = os.environ.get("ADMIN_PASSWORD", "surya-admin-change-me")
    dev_pw = os.environ.get("DEV_PASSWORD", "surya-dev-change-me")
    using_default_pw = (
        admin_pw == "surya-admin-change-me" or dev_pw == "surya-dev-change-me"
    )

    raw_secret = os.environ.get("AUTH_SECRET", "").strip()
    using_ephemeral_secret = (
        not raw_secret or raw_secret == "replace-with-a-random-64-char-hex-secret"
    )
    auth_secret = secrets.token_hex(32) if using_ephemeral_secret else raw_secret

    raw_origins = os.environ.get(
        "ALLOWED_ORIGIN",
        "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5500,http://localhost:5500",
    )
    allowed_origins = tuple(
        o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip()
    )

    raw_sns = os.environ.get("SOLAX_SN_LIST", "")
    sn_list = tuple(s.strip() for s in raw_sns.split(",") if s.strip())

    api_version = os.environ.get("SOLAX_API_VERSION", "v2").strip().lower()
    if api_version not in ("v1", "v2"):
        api_version = "v2"

    default_url = (
        "https://global.solaxcloud.com/api/v2/dataAccess/realtimeInfo/get"
        if api_version == "v2"
        else "https://www.solaxcloud.com:9443/proxy/api/getRealtimeInfo.do"
    )
    api_url = os.environ.get("SOLAX_API_URL", "").strip() or default_url

    return Settings(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        serve_frontend=os.environ.get("SERVE_FRONTEND", "true").lower() == "true",
        allowed_origins=allowed_origins,
        admin_password=admin_pw,
        dev_password=dev_pw,
        using_default_passwords=using_default_pw,
        auth_secret=auth_secret,
        using_ephemeral_secret=using_ephemeral_secret,
        solax_token_id=os.environ.get("SOLAX_TOKEN_ID", "").strip(),
        solax_sn_list=sn_list,
        solax_api_version=api_version,
        solax_api_url=api_url,
        solax_cache_ttl_seconds=max(15, int(os.environ.get("SOLAX_CACHE_TTL_SECONDS", "60"))),
        solax_daily_call_limit=max(100, int(os.environ.get("SOLAX_DAILY_CALL_LIMIT", "9000"))),
    )
