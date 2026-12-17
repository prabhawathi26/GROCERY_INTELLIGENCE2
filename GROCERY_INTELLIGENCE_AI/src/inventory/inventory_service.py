"""Inventory tracking, stock movements, valuation, discrepancy checks, and stock alerts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from src.database.connection import get_session
from src.database.models import Inventory, Product, StockMovement
from src.utilities.helpers import normalize_sku, safe_divide
from src.utilities.logger import get_logger
from src.validation.validators import validate_stock_movement_payload

logger = get_logger(__name__)


@dataclass
class StockAlert:
    """Structured inventory risk alert for a product."""

    sku: str
    product_name: str
    category: str
    supplier: str
    current_stock: int
    min_stock_level: int
    reorder_level: int
    max_stock_level: int
    alert_type: str  # OUT_OF_STOCK, LOW_STOCK, BELOW_MINIMUM, EXCESS_STOCK
    severity: str    # CRITICAL, HIGH, MEDIUM
    risk_score: int  # 0-100
    message: str


def get_inventory_overview(database_url: str | None = None) -> pd.DataFrame:
    """Return full inventory snapshot with stock valuation and status classification."""
    with get_session(database_url) as session:
        rows = session.execute(
            select(Inventory)
            .options(
                joinedload(Inventory.product).joinedload(Product.category),
                joinedload(Inventory.product).joinedload(Product.supplier),
            )
            .order_by(Inventory.current_stock.asc())
        ).scalars().all()

        records: list[dict[str, Any]] = []
        for inv in rows:
            prod = inv.product
            if prod is None:
                continue
            cost_val = inv.current_stock * prod.cost_price
            retail_val = inv.current_stock * prod.selling_price

            if inv.current_stock == 0:
                stock_status = "Out of Stock"
            elif inv.current_stock <= inv.min_stock_level:
                stock_status = "Critical Low"
            elif inv.current_stock <= inv.reorder_level:
                stock_status = "Low Stock"
            elif inv.current_stock > inv.max_stock_level:
                stock_status = "Excess Stock"
            else:
                stock_status = "Healthy"

            records.append(
                {
                    "product_id": prod.id,
                    "sku": prod.sku,
                    "name": prod.name,
                    "category": prod.category.name if prod.category else "Uncategorized",
                    "supplier": prod.supplier.name if prod.supplier else "Unknown",
                    "lead_time_days": prod.supplier.lead_time_days if prod.supplier else 3,
                    "status": prod.status,
                    "current_stock": inv.current_stock,
                    "min_stock_level": inv.min_stock_level,
                    "reorder_level": inv.reorder_level,
                    "max_stock_level": inv.max_stock_level,
                    "unit_cost": round(prod.cost_price, 2),
                    "selling_price": round(prod.selling_price, 2),
                    "cost_valuation": round(cost_val, 2),
                    "retail_valuation": round(retail_val, 2),
                    "warehouse_location": inv.warehouse_location,
                    "stock_status": stock_status,
                    "last_counted_at": inv.last_counted_at,
                }
            )
        return pd.DataFrame(records)


def record_stock_in(
    sku: str,
    quantity: int,
    reference_no: str = "",
    reason: str = "Supplier replenishment",
    movement_type: str = "STOCK_IN",
    created_by: str = "inventory_manager",
    database_url: str | None = None,
) -> tuple[bool, str, int | None]:
    """Increase product stock and append an audit stock movement."""
    norm_sku = normalize_sku(sku)
    mtype = movement_type.strip().upper()
    if mtype not in {"STOCK_IN", "RETURN"}:
        return False, "Stock-in movement_type must be STOCK_IN or RETURN.", None

    with get_session(database_url) as session:
        product = session.execute(
            select(Product).options(joinedload(Product.inventory)).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None or product.inventory is None:
            return False, f"Product '{norm_sku}' not found.", None

        prev = product.inventory.current_stock
        val = validate_stock_movement_payload(prev, mtype, quantity)
        if not val.is_valid:
            return False, "; ".join(val.errors), None

        new_stock = prev + int(quantity)
        product.inventory.current_stock = new_stock
        product.inventory.updated_at = datetime.now()

        session.add(
            StockMovement(
                product_id=product.id,
                movement_type=mtype,
                quantity_change=int(quantity),
                previous_stock=prev,
                new_stock=new_stock,
                unit_cost=product.cost_price,
                reference_no=reference_no or f"IN-{datetime.now().strftime('%Y%m%d%H%M')}",
                reason=reason,
                created_by=created_by,
            )
        )
        logger.info("Stock IN for %s: +%d (%d -> %d)", norm_sku, quantity, prev, new_stock)
        return True, f"Added {quantity} units to {norm_sku}. New stock: {new_stock}.", new_stock


def record_stock_out(
    sku: str,
    quantity: int,
    reference_no: str = "",
    reason: str = "Order fulfillment / dispatch",
    movement_type: str = "STOCK_OUT",
    created_by: str = "inventory_manager",
    database_url: str | None = None,
) -> tuple[bool, str, int | None]:
    """Decrease product stock with negative-stock prevention and audit logging."""
    norm_sku = normalize_sku(sku)
    mtype = movement_type.strip().upper()
    if mtype not in {"STOCK_OUT", "SALE", "SPOILAGE"}:
        return False, "Stock-out movement_type must be STOCK_OUT, SALE, or SPOILAGE.", None

    with get_session(database_url) as session:
        product = session.execute(
            select(Product).options(joinedload(Product.inventory)).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None or product.inventory is None:
            return False, f"Product '{norm_sku}' not found.", None

        prev = product.inventory.current_stock
        val = validate_stock_movement_payload(prev, mtype, quantity)
        if not val.is_valid:
            return False, "; ".join(val.errors), None

        new_stock = prev - int(quantity)
        product.inventory.current_stock = new_stock
        product.inventory.updated_at = datetime.now()

        session.add(
            StockMovement(
                product_id=product.id,
                movement_type=mtype,
                quantity_change=-int(quantity),
                previous_stock=prev,
                new_stock=new_stock,
                unit_cost=product.cost_price,
                reference_no=reference_no or f"OUT-{datetime.now().strftime('%Y%m%d%H%M')}",
                reason=reason,
                created_by=created_by,
            )
        )
        logger.info("Stock OUT for %s: -%d (%d -> %d)", norm_sku, quantity, prev, new_stock)
        return True, f"Deducted {quantity} units from {norm_sku}. New stock: {new_stock}.", new_stock


def adjust_stock(
    sku: str,
    new_stock_level: int,
    reason: str = "Physical cycle count reconciliation",
    reference_no: str = "",
    created_by: str = "inventory_auditor",
    database_url: str | None = None,
) -> tuple[bool, str, int | None]:
    """Adjust inventory to a physically verified stock count."""
    norm_sku = normalize_sku(sku)
    with get_session(database_url) as session:
        product = session.execute(
            select(Product).options(joinedload(Product.inventory)).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None or product.inventory is None:
            return False, f"Product '{norm_sku}' not found.", None

        prev = product.inventory.current_stock
        val = validate_stock_movement_payload(prev, "ADJUSTMENT", new_stock_level)
        if not val.is_valid:
            return False, "; ".join(val.errors), None

        delta = int(new_stock_level) - prev
        product.inventory.current_stock = int(new_stock_level)
        product.inventory.last_counted_at = datetime.now()
        product.inventory.updated_at = datetime.now()

        session.add(
            StockMovement(
                product_id=product.id,
                movement_type="ADJUSTMENT",
                quantity_change=delta,
                previous_stock=prev,
                new_stock=int(new_stock_level),
                unit_cost=product.cost_price,
                reference_no=reference_no or f"ADJ-{datetime.now().strftime('%Y%m%d%H%M')}",
                reason=reason,
                created_by=created_by,
            )
        )
        return (
            True,
            f"Adjusted {norm_sku} from {prev} to {new_stock_level} (delta {delta:+d}).",
            int(new_stock_level),
        )


def update_stock_thresholds(
    sku: str,
    min_stock_level: int,
    reorder_level: int,
    max_stock_level: int,
    warehouse_location: str | None = None,
    database_url: str | None = None,
) -> tuple[bool, str]:
    """Update min, reorder, and max stock thresholds with rule validation."""
    if min_stock_level < 0 or reorder_level < 0 or max_stock_level <= 0:
        return False, "Thresholds must be non-negative and max stock must exceed zero."
    if min_stock_level > max_stock_level:
        return False, "Minimum stock level cannot exceed maximum stock level."
    if reorder_level > max_stock_level:
        return False, "Reorder level cannot exceed maximum stock level."

    norm_sku = normalize_sku(sku)
    with get_session(database_url) as session:
        product = session.execute(
            select(Product).options(joinedload(Product.inventory)).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None or product.inventory is None:
            return False, f"Product '{norm_sku}' not found."

        product.inventory.min_stock_level = int(min_stock_level)
        product.inventory.reorder_level = int(reorder_level)
        product.inventory.max_stock_level = int(max_stock_level)
        if warehouse_location:
            product.inventory.warehouse_location = warehouse_location.strip()
        return True, f"Updated stock thresholds for {norm_sku}."


def get_stock_movements(
    sku: str | None = None,
    limit: int = 200,
    database_url: str | None = None,
) -> pd.DataFrame:
    """Return recent stock movement ledger entries."""
    with get_session(database_url) as session:
        stmt = (
            select(StockMovement)
            .options(joinedload(StockMovement.product))
            .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
            .limit(limit)
        )
        if sku:
            norm = normalize_sku(sku)
            stmt = stmt.join(Product).where(Product.sku == norm)

        rows = session.execute(stmt).scalars().all()
        records = [
            {
                "id": m.id,
                "timestamp": m.created_at,
                "sku": m.product.sku if m.product else "UNKNOWN",
                "product_name": m.product.name if m.product else "UNKNOWN",
                "movement_type": m.movement_type,
                "quantity_change": m.quantity_change,
                "previous_stock": m.previous_stock,
                "new_stock": m.new_stock,
                "reference_no": m.reference_no,
                "reason": m.reason,
                "created_by": m.created_by,
            }
            for m in rows
        ]
        return pd.DataFrame(records)


def detect_stock_discrepancies(database_url: str | None = None) -> pd.DataFrame:
    """Compare on-hand inventory against the stock movement ledger & threshold rules."""
    with get_session(database_url) as session:
        products = session.execute(
            select(Product).options(joinedload(Product.inventory))
        ).scalars().all()

        ledger_sums = dict(
            session.execute(
                select(
                    StockMovement.product_id,
                    func.coalesce(func.sum(StockMovement.quantity_change), 0),
                ).group_by(StockMovement.product_id)
            ).all()
        )

        issues: list[dict[str, Any]] = []
        for p in products:
            if p.inventory is None:
                issues.append(
                    {
                        "sku": p.sku,
                        "product_name": p.name,
                        "issue_type": "MISSING_INVENTORY_RECORD",
                        "recorded_stock": None,
                        "ledger_expected_stock": ledger_sums.get(p.id, 0),
                        "variance": None,
                        "severity": "CRITICAL",
                        "details": "Product has no linked row in inventory table.",
                    }
                )
                continue

            inv = p.inventory
            expected_from_ledger = int(ledger_sums.get(p.id, 0))
            variance = inv.current_stock - expected_from_ledger
            if variance != 0:
                issues.append(
                    {
                        "sku": p.sku,
                        "product_name": p.name,
                        "issue_type": "LEDGER_VARIANCE",
                        "recorded_stock": inv.current_stock,
                        "ledger_expected_stock": expected_from_ledger,
                        "variance": variance,
                        "severity": "HIGH",
                        "details": (
                            f"On-hand stock ({inv.current_stock}) differs from movement ledger "
                            f"sum ({expected_from_ledger}) by {variance:+d} units."
                        ),
                    }
                )
            if inv.min_stock_level > inv.reorder_level:
                issues.append(
                    {
                        "sku": p.sku,
                        "product_name": p.name,
                        "issue_type": "THRESHOLD_MISALIGNMENT",
                        "recorded_stock": inv.current_stock,
                        "ledger_expected_stock": expected_from_ledger,
                        "variance": 0,
                        "severity": "MEDIUM",
                        "details": (
                            f"min_stock_level ({inv.min_stock_level}) exceeds "
                            f"reorder_level ({inv.reorder_level})."
                        ),
                    }
                )
        return pd.DataFrame(issues)


def get_inventory_alerts(database_url: str | None = None) -> list[StockAlert]:
    """Generate prioritized stock risk alerts (Out-of-Stock, Critical, Low, Excess)."""
    inv_df = get_inventory_overview(database_url=database_url)
    if inv_df.empty:
        return []

    alerts: list[StockAlert] = []
    for row in inv_df.to_dict(orient="records"):
        if row["status"] == "Discontinued":
            continue
        curr = int(row["current_stock"])
        min_s = int(row["min_stock_level"])
        reord = int(row["reorder_level"])
        max_s = int(row["max_stock_level"])
        sku = str(row["sku"])
        name = str(row["name"])
        cat = str(row["category"])
        supp = str(row["supplier"])

        if curr == 0:
            alerts.append(
                StockAlert(
                    sku=sku,
                    product_name=name,
                    category=cat,
                    supplier=supp,
                    current_stock=curr,
                    min_stock_level=min_s,
                    reorder_level=reord,
                    max_stock_level=max_s,
                    alert_type="OUT_OF_STOCK",
                    severity="CRITICAL",
                    risk_score=100,
                    message=f"STOCKOUT: {name} ({sku}) has 0 units on hand. Immediate emergency order needed from {supp}.",
                )
            )
        elif curr <= min_s:
            ratio = safe_divide(curr, max(min_s, 1))
            alerts.append(
                StockAlert(
                    sku=sku,
                    product_name=name,
                    category=cat,
                    supplier=supp,
                    current_stock=curr,
                    min_stock_level=min_s,
                    reorder_level=reord,
                    max_stock_level=max_s,
                    alert_type="BELOW_MINIMUM",
                    severity="CRITICAL",
                    risk_score=min(95, int(80 + (1.0 - ratio) * 15)),
                    message=f"CRITICAL LOW: {name} ({sku}) at {curr} units, below safety minimum ({min_s}).",
                )
            )
        elif curr <= reord:
            alerts.append(
                StockAlert(
                    sku=sku,
                    product_name=name,
                    category=cat,
                    supplier=supp,
                    current_stock=curr,
                    min_stock_level=min_s,
                    reorder_level=reord,
                    max_stock_level=max_s,
                    alert_type="LOW_STOCK",
                    severity="HIGH",
                    risk_score=70,
                    message=f"REORDER TRIGGER: {name} ({sku}) at {curr} units <= reorder point ({reord}).",
                )
            )
        elif curr > max_s:
            over_pct = safe_divide(curr - max_s, max(max_s, 1)) * 100.0
            alerts.append(
                StockAlert(
                    sku=sku,
                    product_name=name,
                    category=cat,
                    supplier=supp,
                    current_stock=curr,
                    min_stock_level=min_s,
                    reorder_level=reord,
                    max_stock_level=max_s,
                    alert_type="EXCESS_STOCK",
                    severity="MEDIUM",
                    risk_score=min(60, int(35 + over_pct * 0.3)),
                    message=f"EXCESS INVENTORY: {name} ({sku}) holds {curr} units ({over_pct:.0f}% above max {max_s}). Consider markdown/promo.",
                )
            )

    alerts.sort(key=lambda a: a.risk_score, reverse=True)
    return alerts
