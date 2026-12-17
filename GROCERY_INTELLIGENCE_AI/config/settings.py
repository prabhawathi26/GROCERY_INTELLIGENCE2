"""Centralized configuration settings for Grocery Intelligence AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR: Path = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    app_name: str
    app_version: str
    environment: str
    base_dir: Path
    data_dir: Path
    sample_data_dir: Path
    processed_data_dir: Path
    models_dir: Path
    reports_dir: Path
    assets_dir: Path
    database_url: str
    log_level: str
    default_forecast_horizon_days: int
    default_service_level_z: float
    default_ordering_cost: float
    default_holding_cost_rate: float
    currency_symbol: str
    max_upload_size_mb: int

    @property
    def sqlite_db_path(self) -> Path | None:
        """Return the local SQLite database file path if using SQLite."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            raw_path = self.database_url[len(prefix) :]
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                return (self.base_dir / db_path).resolve()
            return db_path
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache application settings from environment with safe defaults."""
    data_dir = BASE_DIR / "data"
    default_db_path = (data_dir / "processed" / "grocery_intelligence.db").as_posix()
    db_url = os.getenv("DATABASE_URL", f"sqlite:///{default_db_path}")

    return Settings(
        app_name=os.getenv("APP_NAME", "GROCERY INTELLIGENCE AI"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        environment=os.getenv("APP_ENV", "development"),
        base_dir=BASE_DIR,
        data_dir=data_dir,
        sample_data_dir=data_dir / "sample",
        processed_data_dir=data_dir / "processed",
        models_dir=BASE_DIR / "models",
        reports_dir=BASE_DIR / "reports",
        assets_dir=BASE_DIR / "assets",
        database_url=db_url,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        default_forecast_horizon_days=int(os.getenv("FORECAST_HORIZON_DAYS", "30")),
        default_service_level_z=float(os.getenv("SERVICE_LEVEL_Z", "1.65")),
        default_ordering_cost=float(os.getenv("ORDERING_COST", "25.0")),
        default_holding_cost_rate=float(os.getenv("HOLDING_COST_RATE", "0.20")),
        currency_symbol=os.getenv("CURRENCY_SYMBOL", "$"),
        max_upload_size_mb=int(os.getenv("MAX_UPLOAD_SIZE_MB", "25")),
    )
