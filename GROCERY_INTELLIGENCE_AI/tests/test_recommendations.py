"""Tests for smart reorder recommendations, safety stock math, and PO workflow."""

from __future__ import annotations

from src.recommendations import (
    generate_reorder_recommendations,
    get_saved_recommendations,
    update_recommendation_status,
)


def test_reorder_recommendations_math_and_workflow(isolated_db_url: str) -> None:
    recs = generate_reorder_recommendations(
        review_horizon_days=14,
        service_level_z=1.65,
        persist_to_db=True,
        database_url=isolated_db_url,
    )
    assert len(recs) == 36

    # Out-of-stock SKU PROD-1004 must receive CRITICAL recommendation with qty > 0
    oos_rec = next(r for r in recs if r.sku == "PROD-1004")
    assert oos_rec.urgency == "CRITICAL"
    assert oos_rec.recommended_order_qty > 0
    assert oos_rec.reorder_point >= oos_rec.safety_stock
    assert "ROP" in oos_rec.explanation

    # Excess stock slow-mover PROD-5006 (118 units, ~2.2/day) must not trigger a reorder
    excess_rec = next(r for r in recs if r.sku == "PROD-5006")
    assert excess_rec.urgency == "NONE"
    assert excess_rec.recommended_order_qty == 0

    saved = get_saved_recommendations(limit=50, database_url=isolated_db_url)
    assert not saved.empty
    first_id = int(saved.iloc[0]["id"])

    ok_upd, _ = update_recommendation_status(
        first_id, "APPROVED", database_url=isolated_db_url
    )
    assert ok_upd is True

    ok_bad, _ = update_recommendation_status(
        first_id, "INVALID_STATUS", database_url=isolated_db_url
    )
    assert ok_bad is False
