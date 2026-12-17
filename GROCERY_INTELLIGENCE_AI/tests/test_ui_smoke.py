"""Smoke tests verifying all Streamlit UI pages render without exceptions."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_streamlit_entrypoint_renders() -> None:
    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"))
    at.run(timeout=30)
    assert not at.exception


@pytest.mark.parametrize(
    "page_path",
    [
        "pages/dashboard.py",
        "pages/products.py",
        "pages/inventory.py",
        "pages/sales.py",
        "pages/forecasting.py",
        "pages/recommendations.py",
        "pages/reports.py",
    ],
)
def test_streamlit_page_renders_without_exception(page_path: str) -> None:
    abs_page = PROJECT_ROOT / page_path
    at = AppTest.from_file(str(abs_page))
    at.run(timeout=30)
    assert not at.exception
