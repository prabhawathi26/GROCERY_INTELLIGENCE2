"""Tests for database initialization, schema constraints, and integrity."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from src.database import (
    Product,
    check_database_integrity,
    get_database_summary,
    get_session,
    init_database,
    is_database_populated,
)


def test_schema_initialization_creates_all_tables(tmp_path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'schema_only.db').as_posix()}"
    tables = init_database(database_url=db_url, drop_existing=True)
    expected = {
        "categories",
        "suppliers",
        "products",
        "inventory",
        "stock_movements",
        "sales",
        "forecasts",
        "purchase_recommendations",
    }
    assert expected.issubset(set(tables))
    assert not is_database_populated(database_url=db_url)


def test_seeded_database_integrity_and_counts(isolated_db_url: str) -> None:
    assert is_database_populated(database_url=isolated_db_url)
    summary = get_database_summary(database_url=isolated_db_url)
    assert summary["categories"] == 8
    assert summary["suppliers"] == 6
    assert summary["products"] == 36
    assert summary["inventory"] == 36
    assert summary["sales"] > 1000

    integrity = check_database_integrity(database_url=isolated_db_url)
    assert integrity["integrity_ok"] is True
    assert integrity["foreign_keys_ok"] is True


def test_foreign_key_constraint_enforced(isolated_db_url: str) -> None:
    with pytest.raises(IntegrityError):
        with get_session(isolated_db_url) as session:
            session.add(
                Product(
                    sku="BAD-FK-999",
                    name="Invalid FK Product",
                    category_id=99999,
                    supplier_id=99999,
                    cost_price=1.0,
                    selling_price=2.0,
                )
            )
