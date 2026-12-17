"""Inventory optimization and explainable smart reorder recommendation engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from config.settings import get_settings
from src.analytics.sales_analytics import get_sales_dataframe
from src.database.connection import get_session
from src.database.models import Forecast, Product, PurchaseRecommendation
from src.utilities.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ReorderRecommendation:
    """Explainable purchase order recommendation for a single SKU."""

    product_id: int
    sku: str
    product_name: str
    category: str
    supplier_id: int
    supplier_name: str
    lead_time_days: int
    current_stock: int
    avg_daily_demand: float
    forecast_daily_demand: float
    demand_std_daily: float
    safety_stock: float
    reorder_point: float
    recommended_order_qty: int
    unit_cost: float
    estimated_order_cost: float
    urgency: str  # CRITICAL, HIGH, MEDIUM, LOW, NONE
    days_of_supply: float
    explanation: str
    is_synthetic_data: bool


def _compute_eoq(
    annual_demand: float,
    unit_cost: float,
    ordering_cost: float,
    holding_cost_rate: float,
) -> float:
    """Compute Economic Order Quantity (Wilson EOQ formula)."""
    if annual_demand <= 0 or unit_cost <= 0 or holding_cost_rate <= 0:
        return 0.0
    holding_cost_per_unit = unit_cost * holding_cost_rate
    return math.sqrt((2.0 * annual_demand * ordering_cost) / holding_cost_per_unit)


def generate_reorder_recommendations(
    review_horizon_days: int = 14,
    service_level_z: float | None = None,
    persist_to_db: bool = True,
    database_url: str | None = None,
) -> list[ReorderRecommendation]:
    """Compute mathematically grounded reorder quantities and explanations for all active SKUs."""
    settings = get_settings()
    z_val = service_level_z if service_level_z is not None else settings.default_service_level_z
    ordering_cost = settings.default_ordering_cost
    holding_rate = settings.default_holding_cost_rate

    sales_df = get_sales_dataframe(database_url=database_url)
    is_synth = bool(sales_df["is_synthetic"].any()) if not sales_df.empty else True

    # Build daily demand lookup per product over recent 90 days for current velocity & volatility
    daily_stats: dict[int, tuple[float, float]] = {}
    if not sales_df.empty:
        max_dt = sales_df["sale_date"].max()
        recent_cutoff = max_dt - pd.Timedelta(days=89)
        recent = sales_df[sales_df["sale_date"] >= recent_cutoff]
        full_dates = pd.date_range(start=recent["sale_date"].min(), end=max_dt, freq="D")

        for pid, grp in recent.groupby("product_id"):
            s = (
                grp.groupby("sale_date")["quantity_sold"]
                .sum()
                .reindex(full_dates, fill_value=0.0)
            )
            daily_stats[int(pid)] = (float(s.mean()), float(s.std(ddof=1)) if len(s) > 1 else 0.0)

    recommendations: list[ReorderRecommendation] = []
    with get_session(database_url) as session:
        products = session.execute(
            select(Product)
            .options(
                joinedload(Product.category),
                joinedload(Product.supplier),
                joinedload(Product.inventory),
            )
            .where(Product.status != "Discontinued")
            .order_by(Product.sku)
        ).scalars().all()

        # Check latest persisted product-level forecasts if available
        latest_forecasts: dict[int, float] = {}
        fc_rows = session.execute(
            select(Forecast)
            .where(Forecast.product_id.is_not(None))
            .order_by(Forecast.created_at.desc())
        ).scalars().all()
        fc_grouped: dict[int, list[float]] = {}
        for f in fc_rows:
            if f.product_id is not None:
                fc_grouped.setdefault(f.product_id, []).append(f.predicted_demand)
        for pid, vals in fc_grouped.items():
            latest_forecasts[pid] = float(np.mean(vals[:review_horizon_days]))

        for p in products:
            if p.inventory is None or p.supplier is None:
                continue

            curr_stock = int(p.inventory.current_stock)
            max_stock = int(p.inventory.max_stock_level)
            lead_time = max(int(p.supplier.lead_time_days), 1)
            avg_daily, std_daily = daily_stats.get(p.id, (0.0, 0.0))

            # Use ML forecasted daily rate when persisted, else weighted recent daily demand
            forecast_daily = latest_forecasts.get(p.id, avg_daily)
            effective_daily = max(0.6 * forecast_daily + 0.4 * avg_daily, avg_daily)

            # Safety stock = Z * sigma_daily * sqrt(Lead Time)
            safety_stock = round(z_val * std_daily * math.sqrt(lead_time), 1)
            # Ensure safety stock also respects a reasonable minimum floor for fast items
            safety_stock = max(safety_stock, round(0.5 * effective_daily, 1))

            # Dynamic Reorder Point = Demand during Lead Time + Safety Stock
            lead_time_demand = effective_daily * lead_time
            rop = round(lead_time_demand + safety_stock, 1)

            days_of_supply = (
                round(curr_stock / effective_daily, 1) if effective_daily > 0.05 else 999.0
            )

            # Determine urgency & whether an order is triggered
            if curr_stock == 0:
                urgency = "CRITICAL"
            elif curr_stock <= safety_stock or days_of_supply <= lead_time:
                urgency = "CRITICAL"
            elif curr_stock <= rop:
                urgency = "HIGH"
            elif curr_stock <= rop * 1.15:
                urgency = "MEDIUM"
            else:
                urgency = "NONE"

            if urgency == "NONE":
                rec_qty = 0
                explanation = (
                    f"Stock healthy ({curr_stock} units = {days_of_supply:.1f} days of supply) "
                    f"above calculated Reorder Point ({rop:.1f} units = {lead_time_demand:.1f} lead-time demand "
                    f"+ {safety_stock:.1f} safety stock). No purchase order required."
                )
            else:
                annual_demand = effective_daily * 365.0
                eoq = _compute_eoq(annual_demand, p.cost_price, ordering_cost, holding_rate)
                # Target stock covers lead time + review cycle + safety stock
                target_level = lead_time_demand + (effective_daily * review_horizon_days) + safety_stock
                net_needed = max(target_level - curr_stock, eoq if curr_stock <= rop else 0.0)

                # Cap by warehouse max capacity and perishable shelf-life constraint
                capacity_cap = max(max_stock - curr_stock, 0)
                if p.is_perishable and p.shelf_life_days:
                    shelf_cap = max(int(effective_daily * max(p.shelf_life_days - 1, 1)) - curr_stock, 0)
                    # Always at least cover lead-time shortfall if out of stock
                    effective_cap = max(min(capacity_cap, shelf_cap), int(math.ceil(rop - curr_stock)))
                    cap_note = f"capped by {p.shelf_life_days}-day perishable shelf life & warehouse max ({max_stock})"
                else:
                    effective_cap = capacity_cap
                    cap_note = f"bounded by warehouse max capacity ({max_stock})"

                rec_qty = int(max(1, min(round(net_needed), max(effective_cap, 1))))
                explanation = (
                    f"[{urgency}] On-hand ({curr_stock} units, ~{days_of_supply:.1f}d supply) is at/below "
                    f"ROP ({rop:.1f} = {effective_daily:.1f}/day × {lead_time}d lead time + {safety_stock:.1f} safety stock at Z={z_val:.2f}). "
                    f"EOQ={eoq:.0f}; recommending {rec_qty} units from {p.supplier.name} ({cap_note})."
                )

            est_cost = round(rec_qty * p.cost_price, 2)
            rec = ReorderRecommendation(
                product_id=p.id,
                sku=p.sku,
                product_name=p.name,
                category=p.category.name if p.category else "Uncategorized",
                supplier_id=p.supplier.id,
                supplier_name=p.supplier.name,
                lead_time_days=lead_time,
                current_stock=curr_stock,
                avg_daily_demand=round(avg_daily, 2),
                forecast_daily_demand=round(forecast_daily, 2),
                demand_std_daily=round(std_daily, 2),
                safety_stock=safety_stock,
                reorder_point=rop,
                recommended_order_qty=rec_qty,
                unit_cost=round(p.cost_price, 2),
                estimated_order_cost=est_cost,
                urgency=urgency,
                days_of_supply=days_of_supply,
                explanation=explanation,
                is_synthetic_data=is_synth,
            )
            recommendations.append(rec)

            if persist_to_db and rec_qty > 0:
                session.add(
                    PurchaseRecommendation(
                        product_id=p.id,
                        supplier_id=p.supplier.id,
                        current_stock=curr_stock,
                        forecasted_demand=round(effective_daily * review_horizon_days, 2),
                        safety_stock=safety_stock,
                        reorder_point=rop,
                        recommended_order_qty=rec_qty,
                        estimated_order_cost=est_cost,
                        urgency=urgency,
                        explanation=explanation,
                        status="PENDING",
                        is_synthetic_data=is_synth,
                    )
                )

    urgency_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "NONE": 4}
    recommendations.sort(key=lambda r: (urgency_rank.get(r.urgency, 5), -r.recommended_order_qty))
    return recommendations


def get_saved_recommendations(
    limit: int = 100,
    database_url: str | None = None,
) -> pd.DataFrame:
    """Retrieve persisted purchase recommendations from the database."""
    with get_session(database_url) as session:
        rows = session.execute(
            select(PurchaseRecommendation)
            .options(
                joinedload(PurchaseRecommendation.product),
                joinedload(PurchaseRecommendation.supplier),
            )
            .order_by(PurchaseRecommendation.created_at.desc(), PurchaseRecommendation.id.desc())
            .limit(limit)
        ).scalars().all()

        return pd.DataFrame(
            [
                {
                    "id": r.id,
                    "created_at": r.created_at,
                    "sku": r.product.sku if r.product else "UNKNOWN",
                    "product_name": r.product.name if r.product else "UNKNOWN",
                    "supplier": r.supplier.name if r.supplier else "UNKNOWN",
                    "current_stock": r.current_stock,
                    "forecasted_demand": r.forecasted_demand,
                    "safety_stock": r.safety_stock,
                    "reorder_point": r.reorder_point,
                    "recommended_order_qty": r.recommended_order_qty,
                    "estimated_order_cost": r.estimated_order_cost,
                    "urgency": r.urgency,
                    "status": r.status,
                    "explanation": r.explanation,
                    "is_synthetic_data": r.is_synthetic_data,
                }
                for r in rows
            ]
        )


def update_recommendation_status(
    rec_id: int,
    new_status: str,
    database_url: str | None = None,
) -> tuple[bool, str]:
    """Update status of a saved purchase recommendation."""
    allowed = {"PENDING", "APPROVED", "ORDERED", "DISMISSED"}
    status_up = new_status.strip().upper()
    if status_up not in allowed:
        return False, f"Invalid status '{new_status}'. Allowed: {sorted(allowed)}."

    with get_session(database_url) as session:
        rec = session.get(PurchaseRecommendation, int(rec_id))
        if rec is None:
            return False, f"Recommendation #{rec_id} not found."
        rec.status = status_up
        return True, f"Recommendation #{rec_id} updated to {status_up}."
