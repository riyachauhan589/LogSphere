"""Configuration module for NexaCore Cloud Service Operations Portal."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:
    _env_file = BASE_DIR / ".env"
    if _env_file.is_file():
        for _line in _env_file.read_text(encoding="utf-8").splitlines():
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _key, _val = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _val.strip().strip('"').strip("'"))


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str | None, default: int, minimum: int = 1, maximum: int | None = None) -> int:
    try:
        parsed = int(value) if value is not None else default
    except (TypeError, ValueError):
        parsed = default
    parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


class BaseConfig:
    """Shared base configuration read from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "NexaCore")
    APP_VERSION: str = os.getenv("APP_VERSION", "2.4.0")
    ENVIRONMENT: str = os.getenv("FLASK_ENV", "production").lower()

    DEBUG: bool = False
    TESTING: bool = False

    # Never commit hardcoded secrets. In production, SECRET_KEY must be set.
    SECRET_KEY: str = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    SECRET_KEY_CONFIGURED: bool = bool(os.getenv("SECRET_KEY"))

    # Controlled failure endpoints fail closed if this is empty.
    DEMO_CONTROL_TOKEN: str = os.getenv("DEMO_CONTROL_TOKEN", "").strip()

    # Logging settings
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_FILE: str = os.getenv("LOG_FILE", str(BASE_DIR / "logs" / "nexacore.log"))
    LOG_TO_FILE: bool = _as_bool(os.getenv("LOG_TO_FILE"), default=True)
    LOG_MAX_BYTES: int = _as_int(os.getenv("LOG_MAX_BYTES"), 10 * 1024 * 1024, minimum=1024 * 100)
    LOG_BACKUP_COUNT: int = _as_int(os.getenv("LOG_BACKUP_COUNT"), 5, minimum=1, maximum=30)

    # Telemetry and safety guardrails
    ACTIVITY_BUFFER_SIZE: int = _as_int(os.getenv("ACTIVITY_BUFFER_SIZE"), 500, minimum=50, maximum=5000)
    EVENT_BUFFER_SIZE: int = _as_int(os.getenv("EVENT_BUFFER_SIZE"), 500, minimum=50, maximum=5000)
    MAX_CPU_TEST_SECONDS: int = _as_int(os.getenv("MAX_CPU_TEST_SECONDS"), 10, minimum=1, maximum=15)

    # Cookie & HTTP security settings
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), default=False)
    MAX_CONTENT_LENGTH: int = 64 * 1024  # 64 KB request payload cap

    # Non-secret descriptive metadata for the Settings page
    DEPLOYMENT_REGION: str = os.getenv("DEPLOYMENT_REGION", "ap-south-1")
    OBSERVABILITY_STACK: str = os.getenv("OBSERVABILITY_STACK", "LogSphere / Amazon CloudWatch")
    TRUSTED_PROXY: bool = _as_bool(os.getenv("TRUSTED_PROXY"), default=False)

    # Separated frontend directory (defaults to sibling ../frontend in NexaCore_Complete)
    FRONTEND_DIR: str = os.getenv("FRONTEND_DIR", str(BASE_DIR.parent / "frontend"))


class DevelopmentConfig(BaseConfig):
    ENVIRONMENT: str = "development"
    DEBUG: bool = False  # Keep Werkzeug interactive debugger disabled by default
    SESSION_COOKIE_SECURE: bool = False


class ProductionConfig(BaseConfig):
    ENVIRONMENT: str = "production"
    DEBUG: bool = False
    TESTING: bool = False
    SESSION_COOKIE_SECURE: bool = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), default=True)
    TRUSTED_PROXY: bool = _as_bool(os.getenv("TRUSTED_PROXY"), default=True)


class TestingConfig(BaseConfig):
    ENVIRONMENT: str = "testing"
    DEBUG: bool = False
    TESTING: bool = True
    LOG_TO_FILE: bool = False
    DEMO_CONTROL_TOKEN: str = "test-control-token-nexacore"
    SESSION_COOKIE_SECURE: bool = False
    MAX_CPU_TEST_SECONDS: int = 3


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config(config_name: str | None = None) -> type[BaseConfig]:
    """Resolve configuration class from name or FLASK_ENV."""
    name = (config_name or os.getenv("FLASK_ENV") or "production").strip().lower()
    return CONFIG_MAP.get(name, ProductionConfig)
