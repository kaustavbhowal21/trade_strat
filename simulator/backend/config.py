"""Application configuration for the trading simulator."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


SIMULATOR_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Runtime settings loaded from defaults and optional SIMULATOR_* env vars."""

    app_name: str = "Quant Trading Simulator"
    app_version: str = "0.1.0"
    base_dir: Path = SIMULATOR_ROOT
    data_dir: Path = SIMULATOR_ROOT / "data"
    strategies_dir: Path = SIMULATOR_ROOT / "strategies"
    frontend_dist_dir: Path = SIMULATOR_ROOT / "frontend" / "dist"
    cache_db_path: Path = SIMULATOR_ROOT / "data" / "market_cache.sqlite3"
    live_cache_ttl_seconds: int = 900
    historical_cache_ttl_seconds: int = 7 * 86400
    metadata_cache_ttl_seconds: int = 86400
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    model_config = SettingsConfigDict(
        env_prefix="SIMULATOR_",
        extra="ignore",
    )


def get_settings() -> Settings:
    """Return application settings and ensure the data directory exists."""
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.cache_db_path.parent.mkdir(parents=True, exist_ok=True)
    return settings
