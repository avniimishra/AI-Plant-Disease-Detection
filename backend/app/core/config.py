"""Centralized application settings read from environment variables.

Secrets and deployment-specific settings are never hardcoded to real values:
every setting has a safe local-development default and can be overridden via
environment variables or a local ``.env`` file (repo root or ``backend/.env``).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"

# Load .env files if present; real OS environment variables always win.
load_dotenv(dotenv_path=REPO_ROOT / ".env", override=False)
load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)
load_dotenv(override=False)  # Also support a .env in the current working directory.

APP_ENV = (os.getenv("APP_ENV") or "development").strip().lower()
IS_PRODUCTION = APP_ENV in {"production", "prod"}
LOG_LEVEL = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()

# --- Database ---
DEFAULT_DATABASE_URL = "sqlite:///./plant_disease.db"


def normalize_database_url(url: str) -> str:
    """Normalize plain postgres:// / postgresql:// URLs to the psycopg2 driver."""
    url = url.strip()
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL)

# --- JWT / Auth ---
DEFAULT_DEV_JWT_SECRET = "dev-only-secret-key-change-me-in-production"
JWT_SECRET_KEY = (
    os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY") or DEFAULT_DEV_JWT_SECRET
).strip()
if JWT_SECRET_KEY == DEFAULT_DEV_JWT_SECRET and IS_PRODUCTION:
    logger.warning(
        "JWT_SECRET_KEY is set to the insecure development default while APP_ENV=%s. "
        "Set a strong random JWT_SECRET_KEY for production.",
        APP_ENV,
    )

JWT_ALGORITHM = (os.getenv("JWT_ALGORITHM") or "HS256").strip() or "HS256"


def _int_from_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Invalid integer for %s=%r; using default %s.", name, raw, default)
        return default
    if value < minimum:
        logger.warning("Out-of-range value for %s=%s; using default %s.", name, value, default)
        return default
    return value


ACCESS_TOKEN_EXPIRE_MINUTES = _int_from_env("ACCESS_TOKEN_EXPIRE_MINUTES", 30)

# --- CORS ---
DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def parse_cors_origins(raw: str | None) -> list[str]:
    """Parse CORS_ORIGINS from a comma-separated string or JSON array string."""
    if not raw or not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)

    text = raw.strip()
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, list):
            origins = [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
            return origins or list(DEFAULT_CORS_ORIGINS)

    origins = [part.strip().rstrip("/") for part in text.split(",") if part.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


CORS_ORIGINS = parse_cors_origins(os.getenv("CORS_ORIGINS"))

# --- Model & Uploads ---
DEFAULT_MODEL_FILENAME = "mobilenetv3_plant_disease.pth"


def resolve_model_path(raw: str | None) -> Path:
    """Resolve MODEL_PATH; relative paths fall back to the repo root."""
    if not raw or not raw.strip():
        return REPO_ROOT / "models_saved" / DEFAULT_MODEL_FILENAME

    candidate = Path(raw.strip()).expanduser()
    if candidate.is_absolute():
        return candidate

    cwd_candidate = Path.cwd() / candidate
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    return (REPO_ROOT / candidate).resolve()


MODEL_PATH = resolve_model_path(os.getenv("MODEL_PATH"))

MAX_UPLOAD_SIZE_MB = _int_from_env("MAX_UPLOAD_SIZE_MB", 10)
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
ALLOWED_IMAGE_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
