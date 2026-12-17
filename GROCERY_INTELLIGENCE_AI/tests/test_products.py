"""Tests for product catalog CRUD, filtering, and deletion safeguards."""

from __future__ import annotations

from src.inventory import (
    create_product,
    delete_product,
    get_categories,
    get_product_by_sku,
    get_suppliers,
    list_products,
    update_product,
)


def test_create_search_update_and_delete_product(isolated_db_url: str) -> None:
    cats = get_categories(database_url=isolated_db_url)
    supps = get_suppliers(database_url=isolated_db_url)

    ok, msgs, pid = create_product(
        {
            "sku": "prod-9901",
            "name": "Organic Almond Butter (300g)",
            "category_id": cats[0]["id"],
            "supplier_id": supps[0]["id"],
            "cost_price": 4.20,
            "selling_price": 8.49,
            "current_stock": 0,
            "min_stock_level": 10,
            "reorder_level": 20,
            "max_stock_level": 100,
            "status": "Active",
        },
        database_url=isolated_db_url,
    )
    assert ok is True
    assert pid is not None
    assert msgs == []

    fetched = get_product_by_sku("PROD-9901", database_url=isolated_db_url)
    assert fetched is not None
    assert fetched["name"] == "Organic Almond Butter (300g)"

    filtered = list_products(search="Almond Butter", database_url=isolated_db_url)
    assert len(filtered) == 1
    assert filtered.iloc[0]["sku"] == "PROD-9901"

    ok_upd, _ = update_product(
        "PROD-9901",
        {"selling_price": 9.29, "status": "Seasonal"},
        database_url=isolated_db_url,
    )
    assert ok_upd is True
    updated = get_product_by_sku("PROD-9901", database_url=isolated_db_url)
    assert updated["selling_price"] == 9.29
    assert updated["status"] == "Seasonal"

    # Zero stock and zero sales -> normal delete succeeds
    ok_del, _ = delete_product("PROD-9901", force=False, database_url=isolated_db_url)
    assert ok_del is True
    assert get_product_by_sku("PROD-9901", database_url=isolated_db_url) is None


def test_duplicate_sku_and_invalid_pricing_rejected(isolated_db_url: str) -> None:
    cats = get_categories(database_url=isolated_db_url)
    supps = get_suppliers(database_url=isolated_db_url)

    ok_dup, errs_dup, _ = create_product(
        {
            "sku": "PROD-1001",
            "name": "Duplicate SKU",
            "category_id": cats[0]["id"],
            "supplier_id": supps[0]["id"],
            "cost_price": 2.0,
            "selling_price": 4.0,
        },
        database_url=isolated_db_url,
    )
    assert ok_dup is False
    assert any("already exists" in e for e in errs_dup)

    ok_bad, errs_bad, _ = create_product(
        {
            "sku": "PROD-9902",
            "name": "Bad Price",
            "category_id": cats[0]["id"],
            "supplier_id": supps[0]["id"],
            "cost_price": -1.0,
            "selling_price": 0.0,
        },
        database_url=isolated_db_url,
    )
    assert ok_bad is False
    assert len(errs_bad) >= 2


def test_delete_safeguard_blocks_product_with_sales(isolated_db_url: str) -> None:
    ok_blocked, msg = delete_product("PROD-1001", force=False, database_url=isolated_db_url)
    assert ok_blocked is False
    assert "safeguard" in msg.lower()

    ok_forced, _ = delete_product("PROD-1001", force=True, database_url=isolated_db_url)
    assert ok_forced is True
