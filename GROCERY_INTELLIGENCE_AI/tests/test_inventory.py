"""Tests for inventory operations, movement audit ledger, discrepancy checks, and alerts."""

from __future__ import annotations

from sqlalchemy import select

from src.database import Inventory, Product, get_session
from src.inventory import (
    adjust_stock,
    detect_stock_discrepancies,
    get_inventory_alerts,
    get_inventory_overview,
    get_stock_movements,
    record_stock_in,
    record_stock_out,
    update_stock_thresholds,
)


def test_stock_in_out_and_adjustment_workflow(isolated_db_url: str) -> None:
    inv_before = get_inventory_overview(database_url=isolated_db_url)
    start_qty = int(inv_before.loc[inv_before["sku"] == "PROD-1001", "current_stock"].iloc[0])

    ok_in, _, after_in = record_stock_in(
        "PROD-1001", 20, reference_no="PO-TEST-1", database_url=isolated_db_url
    )
    assert ok_in is True
    assert after_in == start_qty + 20

    ok_out, _, after_out = record_stock_out(
        "PROD-1001", 5, reference_no="DISP-TEST-1", database_url=isolated_db_url
    )
    assert ok_out is True
    assert after_out == start_qty + 15

    # Prevent negative stock deduction
    ok_fail, err_msg, _ = record_stock_out(
        "PROD-1001", 999999, database_url=isolated_db_url
    )
    assert ok_fail is False
    assert "Insufficient stock" in err_msg

    ok_adj, _, after_adj = adjust_stock(
        "PROD-1001", 50, reason="Test cycle count", database_url=isolated_db_url
    )
    assert ok_adj is True
    assert after_adj == 50

    movements = get_stock_movements(sku="PROD-1001", database_url=isolated_db_url)
    assert len(movements) >= 4
    assert movements.iloc[0]["movement_type"] == "ADJUSTMENT"


def test_discrepancy_detection_and_alerts(isolated_db_url: str) -> None:
    # Seeded state should have zero ledger variances
    clean_disc = detect_stock_discrepancies(database_url=isolated_db_url)
    assert clean_disc.empty

    # Inject an unrecorded direct DB inventory tamper to simulate discrepancy
    with get_session(isolated_db_url) as session:
        prod = session.execute(select(Product).where(Product.sku == "PROD-1002")).scalar_one()
        inv = session.execute(select(Inventory).where(Inventory.product_id == prod.id)).scalar_one()
        inv.current_stock += 17

    found_disc = detect_stock_discrepancies(database_url=isolated_db_url)
    assert not found_disc.empty
    assert "PROD-1002" in found_disc["sku"].values

    # Threshold validation prevents min > max
    ok_bad_thr, _ = update_stock_thresholds(
        "PROD-1002", min_stock_level=500, reorder_level=40, max_stock_level=100, database_url=isolated_db_url
    )
    assert ok_bad_thr is False

    # Stock alerts should classify out-of-stock, low, and excess items
    alerts = get_inventory_alerts(database_url=isolated_db_url)
    alert_types = {a.alert_type for a in alerts}
    assert "OUT_OF_STOCK" in alert_types
    assert "EXCESS_STOCK" in alert_types
