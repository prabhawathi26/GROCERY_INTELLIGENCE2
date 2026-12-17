"""Tests for CSV/Excel validation, import/export, and SQLite backup."""

from __future__ import annotations

import pandas as pd

from src.inventory import get_product_by_sku
from src.utilities.io_handler import (
    create_database_backup,
    dataframe_to_csv_bytes,
    dataframe_to_excel_bytes,
    import_products_dataframe,
    import_sales_dataframe,
)
from src.validation import (
    validate_inventory_dataframe,
    validate_products_dataframe,
    validate_sales_dataframe,
)


def test_dataframe_validation_catches_errors() -> None:
    bad_products = pd.DataFrame(
        [
            {"sku": "DUP-1", "name": "Item A", "category": "Dairy & Eggs", "cost_price": -5, "selling_price": 2.0},
            {"sku": "DUP-1", "name": "Item B", "category": "Dairy & Eggs", "cost_price": 1.0, "selling_price": 0.0},
        ]
    )
    res_p = validate_products_dataframe(bad_products)
    assert res_p.is_valid is False
    assert any("Duplicate" in e for e in res_p.errors)
    assert any("negative cost_price" in e for e in res_p.errors)

    bad_sales = pd.DataFrame(
        [{"sku": "PROD-1001", "sale_date": "not-a-date", "quantity_sold": 0, "unit_price": 1.0}]
    )
    res_s = validate_sales_dataframe(bad_sales)
    assert res_s.is_valid is False

    bad_inv = pd.DataFrame([{"sku": "PROD-1001", "current_stock": -10}])
    res_i = validate_inventory_dataframe(bad_inv)
    assert res_i.is_valid is False


def test_import_export_and_backup(isolated_db_url: str, tmp_path) -> None:
    new_prods = pd.DataFrame(
        [
            {
                "sku": "IMP-501",
                "name": "Imported Matcha Latte",
                "category": "Beverages",
                "supplier": "Fizz & Frost Logistics",
                "cost_price": 2.1,
                "selling_price": 4.5,
                "current_stock": 40,
            }
        ]
    )
    val_p, stats_p = import_products_dataframe(new_prods, database_url=isolated_db_url)
    assert val_p.is_valid is True
    assert stats_p["inserted"] == 1
    assert get_product_by_sku("IMP-501", database_url=isolated_db_url) is not None

    new_sales = pd.DataFrame(
        [
            {
                "transaction_id": "EXT-TX-1",
                "sku": "IMP-501",
                "sale_date": "2026-12-01",
                "quantity_sold": 5,
                "unit_price": 4.5,
                "channel": "Online",
            }
        ]
    )
    val_s, stats_s = import_sales_dataframe(new_sales, database_url=isolated_db_url)
    assert val_s.is_valid is True
    assert stats_s["inserted"] == 1

    csv_bytes = dataframe_to_csv_bytes(new_prods)
    assert b"IMP-501" in csv_bytes

    xlsx_bytes = dataframe_to_excel_bytes({"Products": new_prods, "Sales": new_sales})
    assert len(xlsx_bytes) > 1000

    backup_path = create_database_backup(database_url=isolated_db_url, backup_dir=tmp_path / "backups")
    assert backup_path.exists()
    assert backup_path.stat().st_size > 10000
