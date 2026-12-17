"""Shared pytest fixtures providing isolated SQLite test databases."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_sample_data import seed_database_with_synthetic_data
from src.database.connection import reset_engine_cache


@pytest.fixture()
def isolated_db_url(tmp_path: Path) -> str:
    """Create a fresh, isolated, seeded SQLite database for each test."""
    reset_engine_cache()
    db_file = tmp_path / "test_grocery.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    seed_database_with_synthetic_data(database_url=db_url, days=75, reset_existing=True)
    yield db_url
    reset_engine_cache()
