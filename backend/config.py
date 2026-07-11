"""
Configuration module for the Interview Trainer Agent.

Uses Pydantic Settings for type-safe configuration management
with environment variable support and sensible defaults.
"""

import os
from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings

# Resolve the project root directory (parent of backend/)
BASE_DIR: Path = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    # ── Application ──────────────────────────────────────────────────────
    APP_NAME: str = "Interview Trainer Agent"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # ── IBM watsonx.ai ───────────────────────────────────────────────────
    IBM_API_KEY: str = ""
    IBM_PROJECT_ID: str = ""
    WATSONX_URL: str = "https://us-south.ml.cloud.ibm.com"
    GRANITE_MODEL_ID: str = "ibm/granite-3-8b-instruct"
    MAX_NEW_TOKENS: int = 1024
    TEMPERATURE: float = 0.7
    TOP_P: float = 0.9
    TOP_K: int = 50
    REPETITION_PENALTY: float = 1.1

    # ── Database ─────────────────────────────────────────────────────────
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'database' / 'interview_trainer.db'}"
    CHROMA_PERSIST_DIR: str = str(BASE_DIR / "database" / "chroma_db")

    # ── Directories ──────────────────────────────────────────────────────
    UPLOAD_DIR: str = str(BASE_DIR / "documents")
    REPORTS_DIR: str = str(BASE_DIR / "reports")
    PROMPTS_DIR: str = str(BASE_DIR / "prompts")
    ASSETS_DIR: str = str(BASE_DIR / "assets")

    # ── Embeddings ───────────────────────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # ── Interview ────────────────────────────────────────────────────────
    NUM_QUESTIONS: int = 10
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50

    # ── Server ───────────────────────────────────────────────────────────
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000

    class Config:
        env_file = str(BASE_DIR / ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """
    Return a cached singleton of the application settings.

    Uses ``lru_cache`` so the ``.env`` file is read only once per process
    lifetime.  Call ``get_settings.cache_clear()`` if you need to reload.
    """
    return Settings()


def ensure_directories() -> None:
    """Create all required runtime directories if they do not already exist."""
    settings = get_settings()

    for dir_path in [
        settings.UPLOAD_DIR,
        settings.REPORTS_DIR,
        settings.CHROMA_PERSIST_DIR,
        settings.ASSETS_DIR,
    ]:
        os.makedirs(dir_path, exist_ok=True)

    # Ensure the database directory exists
    db_dir = BASE_DIR / "database"
    os.makedirs(db_dir, exist_ok=True)

    # Ensure the logs directory exists
    logs_dir = BASE_DIR / "logs"
    os.makedirs(logs_dir, exist_ok=True)
