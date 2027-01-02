from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from backend.app.core import config


def test_parse_cors_origins_defaults_and_comma_separated():
    assert config.parse_cors_origins(None) == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert config.parse_cors_origins("   ") == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert config.parse_cors_origins(" http://localhost:5173/ , , https://app.example.com ") == [
        "http://localhost:5173",
        "https://app.example.com",
    ]
    assert config.parse_cors_origins('["https://a.example.com", "https://b.example.com"]') == [
        "https://a.example.com",
        "https://b.example.com",
    ]
    # Wildcard is never a fallback default.
    assert "*" not in config.parse_cors_origins("")


def test_normalize_database_url():
    assert config.normalize_database_url("postgres://u:p@h:5432/db") == (
        "postgresql+psycopg2://u:p@h:5432/db"
    )
    assert config.normalize_database_url("postgresql://u:p@h:5432/db") == (
        "postgresql+psycopg2://u:p@h:5432/db"
    )
    assert config.normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_resolve_model_path(tmp_path: Path):
    default_path = config.resolve_model_path(None)
    assert default_path == config.REPO_ROOT / "models_saved" / "mobilenetv3_plant_disease.pth"

    abs_target = tmp_path / "custom.pth"
    assert config.resolve_model_path(str(abs_target)) == abs_target

    rel = config.resolve_model_path("models_saved/mobilenetv3_plant_disease.pth")
    assert rel.is_absolute()
    assert rel.name == "mobilenetv3_plant_disease.pth"


def test_settings_read_environment_variables_in_clean_process():
    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    for key in ("JWT_SECRET_KEY", "SECRET_KEY", "DATABASE_URL", "CORS_ORIGINS", "MODEL_PATH"):
        env.pop(key, None)
    env.update(
        {
            "PYTHONPATH": str(repo_root),
            "DATABASE_URL": "postgresql://user:pass@localhost:5432/custom_db",
            "JWT_SECRET_KEY": "env-jwt-secret-value",
            "SECRET_KEY": "legacy-should-not-win",
            "CORS_ORIGINS": "https://frontend.example.com, https://admin.example.com",
            "MODEL_PATH": "models_saved/custom_checkpoint.pth",
        }
    )

    code = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **kw: False; "
        "from backend.app.core import config; "
        "assert config.DATABASE_URL == 'postgresql+psycopg2://user:pass@localhost:5432/custom_db', config.DATABASE_URL; "
        "assert config.JWT_SECRET_KEY == 'env-jwt-secret-value', config.JWT_SECRET_KEY; "
        "assert config.CORS_ORIGINS == ['https://frontend.example.com', 'https://admin.example.com'], config.CORS_ORIGINS; "
        "assert str(config.MODEL_PATH).endswith('custom_checkpoint.pth'), config.MODEL_PATH; "
        "from backend.app import auth; "
        "assert auth.SECRET_KEY == 'env-jwt-secret-value', auth.SECRET_KEY"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_legacy_secret_key_fallback_and_cors_default_in_clean_process():
    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    for key in ("JWT_SECRET_KEY", "SECRET_KEY", "CORS_ORIGINS"):
        env.pop(key, None)
    env.update({"PYTHONPATH": str(repo_root), "SECRET_KEY": "legacy-secret-only"})
    # CORS_ORIGINS unset -> defaults, SECRET_KEY -> JWT fallback, DATABASE_URL -> sqlite default.
    env.pop("DATABASE_URL", None)

    code = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **kw: False; "
        "from backend.app.core import config; "
        "assert config.JWT_SECRET_KEY == 'legacy-secret-only'; "
        "assert config.CORS_ORIGINS == ['http://localhost:5173', 'http://127.0.0.1:5173']; "
        "assert config.DATABASE_URL.startswith('sqlite'), config.DATABASE_URL"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
