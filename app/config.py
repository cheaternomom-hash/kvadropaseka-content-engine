"""Environment-based application settings."""
from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    app_name: str = "Kvadropaseka Content Engine"
    log_level: str = "INFO"
    database_path: str = "data/content_engine.sqlite3"
    publishing_enabled: bool = False


def get_settings(env_file: str | Path | None = None) -> Settings:
    """Load settings; publishing is disabled unless explicitly enabled."""
    load_dotenv(dotenv_path=env_file, override=False)
    return Settings(
        app_name=os.getenv("APP_NAME", "Kvadropaseka Content Engine"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        database_path=os.getenv("DATABASE_PATH", "data/content_engine.sqlite3"),
        publishing_enabled=os.getenv("PUBLISHING_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"},
    )
