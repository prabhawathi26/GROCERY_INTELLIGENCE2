"""Sales analytics engine supporting daily, weekly, monthly, yearly, category, and product analysis."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from src.database.connection import get_session
from src.database.models import Inventory, Product, Sale, StockMovement
from src.utilities.helpers import normalize_sku, safe_divide
from src.utilities.logger import get_logger
from src.validation.validators import validate_sale_payload

logger = get_logger(__name__)


def get_sales_dataframe(
    start_date: date | None = None,
    end_date: date | None = None,
    category: str = "All",
    sku: str = "All",
    channel: str = "All",
    database_url: str | None = None,
) -> pd.DataFrame:
    """Fetch sales joined with product and category dimensions as a DataFrame."""
    with get_session(database_url) as session:
        stmt = (
            select(Sale)
            .options(joinedload(Sale.product).joinedload(Product.category))
            .order_by(Sale.sale_date.asc(), Sale.id.asc())
        )
        if start_date is not None:
            stmt = stmt.where(Sale.sale_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(Sale.sale_date <= end_date)

        rows = session.execute(stmt).scalars().all()
        records: list[dict[str, Any]] = []
        for s in rows:
            prod = s.product
            cat_name = prod.category.name if (prod and prod.category) else "Uncategorized"
            prod_sku = prod.sku if prod else "UNKNOWN"
            prod_name = prod.name if prod else "Unknown Product"

            if category != "All" and cat_name != category:
                continue
            if sku != "All" and prod_sku != sku:
                continue
            if channel != "All" and s.channel != channel:
                continue

            records.append(
                {
                    "id": s.id,
                    "transaction_id": s.transaction_id,
                    "sale_date": pd.Timestamp(s.sale_date),
                    "product_id": s.product_id,
                    "sku": prod_sku,
                    "product_name": prod_name,
                    "category": cat_name,
                    "quantity_sold": int(s.quantity_sold),
                    "unit_price": float(s.unit_price),
                    "unit_cost": float(s.unit_cost),
                    "cogs": round(float(s.quantity_sold) * float(s.unit_cost), 2),
                    "discount_pct": float(s.discount_pct),
                    "total_revenue": float(s.total_revenue),
                    "gross_profit": float(s.gross_profit),
                    "channel": s.channel,
                    "is_synthetic": bool(s.is_synthetic),
                }
            )
        return pd.DataFrame(records)


def record_sale_transaction(
    sku: str,
    quantity_sold: int,
    sale_date: date | None = None,
    discount_pct: float = 0.0,
    channel: str = "In-Store",
    deduct_inventory: bool = True,
    database_url: str | None = None,
) -> tuple[bool, str]:
    """Record a validated live sale and optionally deduct inventory."""
    norm_sku = normalize_sku(sku)
    sdate = sale_date or date.today()

    with get_session(database_url) as session:
        product = session.execute(
            select(Product).options(joinedload(Product.inventory)).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None:
            return False, f"Product '{norm_sku}' not found."

        payload = {
            "quantity_sold": quantity_sold,
            "unit_price": product.selling_price,
            "discount_pct": discount_pct,
            "sale_date": sdate,
        }
        val = validate_sale_payload(payload)
        if not val.is_valid:
            return False, "; ".join(val.errors)

        if deduct_inventory and product.inventory is not None:
            if product.inventory.current_stock < quantity_sold:
                return (
                    False,
                    f"Insufficient stock for {norm_sku}: {product.inventory.current_stock} available, {quantity_sold} requested.",
                )
            prev_stock = product.inventory.current_stock
            new_stock = prev_stock - quantity_sold
            product.inventory.current_stock = new_stock
            session.add(
                StockMovement(
                    product_id=product.id,
                    movement_type="SALE",
                    quantity_change=-int(quantity_sold),
                    previous_stock=prev_stock,
                    new_stock=new_stock,
                    unit_cost=product.cost_price,
                    reference_no=f"SALE-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    reason=f"Live {channel} sale",
                    created_by="pos_checkout",
                )
            )

        net_unit_price = product.selling_price * (1.0 - float(discount_pct) / 100.0)
        revenue = round(quantity_sold * net_unit_price, 2)
        profit = round(revenue - (quantity_sold * product.cost_price), 2)
        tx_id = f"TX-{datetime.now().strftime('%Y%m%d%H%M%S%f')[:18]}"

        session.add(
            Sale(
                transaction_id=tx_id,
                product_id=product.id,
                sale_date=sdate,
                quantity_sold=int(quantity_sold),
                unit_price=product.selling_price,
                unit_cost=product.cost_price,
                discount_pct=float(discount_pct),
                total_revenue=revenue,
                gross_profit=profit,
                channel=channel,
                is_synthetic=False,
            )
        )
        return True, f"Recorded sale {tx_id} for {quantity_sold} x {norm_sku} (${revenue:.2f})."


def compute_executive_kpis(
    days_window: int | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Compute top-level executive BI metrics across products, inventory, and sales."""
    with get_session(database_url) as session:
        products = session.execute(
            select(Product).options(joinedload(Product.inventory))
        ).scalars().all()

        total_products = len(products)
        active_products = sum(1 for p in products if p.status == "Active")
        inv_cost_value = 0.0
        inv_retail_value = 0.0
        total_units_in_stock = 0
        low_stock_count = 0
        out_of_stock_count = 0
        excess_stock_count = 0

        for p in products:
            inv = p.inventory
            if inv is None:
                continue
            total_units_in_stock += inv.current_stock
            inv_cost_value += inv.current_stock * p.cost_price
            inv_retail_value += inv.current_stock * p.selling_price
            if p.status != "Discontinued":
                if inv.current_stock == 0:
                    out_of_stock_count += 1
                elif inv.current_stock <= inv.reorder_level:
                    low_stock_count += 1
                elif inv.current_stock > inv.max_stock_level:
                    excess_stock_count += 1

    sales_df = get_sales_dataframe(database_url=database_url)
    if not sales_df.empty and days_window is not None:
        max_dt = sales_df["sale_date"].max()
        cutoff = max_dt - pd.Timedelta(days=days_window - 1)
        sales_df = sales_df[sales_df["sale_date"] >= cutoff]

    if sales_df.empty:
        return {
            "total_products": total_products,
            "active_products": active_products,
            "total_units_in_stock": total_units_in_stock,
            "total_inventory_cost_value": round(inv_cost_value, 2),
            "total_inventory_retail_value": round(inv_retail_value, 2),
            "total_sales_revenue": 0.0,
            "total_gross_profit": 0.0,
            "profit_margin_pct": 0.0,
            "total_units_sold": 0,
            "low_stock_products": low_stock_count,
            "out_of_stock_products": out_of_stock_count,
            "excess_stock_products": excess_stock_count,
            "inventory_turnover": 0.0,
            "contains_synthetic_data": False,
        }

    total_revenue = float(sales_df["total_revenue"].sum())
    total_profit = float(sales_df["gross_profit"].sum())
    total_cogs = float(sales_df["cogs"].sum())
    total_units_sold = int(sales_df["quantity_sold"].sum())

    # Annualize COGS relative to observed date span so turnover is comparable
    span_days = max(int((sales_df["sale_date"].max() - sales_df["sale_date"].min()).days) + 1, 1)
    annualized_cogs = total_cogs * (365.0 / span_days)
    inventory_turnover = safe_divide(annualized_cogs, max(inv_cost_value, 1.0))

    return {
        "total_products": total_products,
        "active_products": active_products,
        "total_units_in_stock": total_units_in_stock,
        "total_inventory_cost_value": round(inv_cost_value, 2),
        "total_inventory_retail_value": round(inv_retail_value, 2),
        "total_sales_revenue": round(total_revenue, 2),
        "total_gross_profit": round(total_profit, 2),
        "profit_margin_pct": round(safe_divide(total_profit, total_revenue) * 100.0, 2),
        "total_units_sold": total_units_sold,
        "low_stock_products": low_stock_count,
        "out_of_stock_products": out_of_stock_count,
        "excess_stock_products": excess_stock_count,
        "inventory_turnover": round(inventory_turnover, 2),
        "contains_synthetic_data": bool(sales_df["is_synthetic"].any()),
    }


def get_time_series_sales(
    sales_df: pd.DataFrame,
    granularity: str = "Daily",
) -> pd.DataFrame:
    """Aggregate sales into Daily, Weekly, Monthly, or Yearly buckets with growth %."""
    if sales_df.empty:
        return pd.DataFrame(
            columns=[
                "period",
                "total_revenue",
                "gross_profit",
                "quantity_sold",
                "transactions",
                "revenue_growth_pct",
            ]
        )

    freq_map = {
        "Daily": "D",
        "Weekly": "W-MON",
        "Monthly": "ME",
        "Yearly": "YE",
    }
    freq = freq_map.get(granularity, "D")

    ts = (
        sales_df.set_index("sale_date")
        .resample(freq)
        .agg(
            total_revenue=("total_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            quantity_sold=("quantity_sold", "sum"),
            transactions=("id", "count"),
        )
        .reset_index()
        .rename(columns={"sale_date": "period"})
    )
    ts["total_revenue"] = ts["total_revenue"].round(2)
    ts["gross_profit"] = ts["gross_profit"].round(2)
    ts["revenue_growth_pct"] = (ts["total_revenue"].pct_change() * 100.0).fillna(0.0).round(2)
    return ts


def get_category_performance(sales_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate revenue, units sold, profit, and revenue share by category."""
    if sales_df.empty:
        return pd.DataFrame()

    cat_df = (
        sales_df.groupby("category", as_index=False)
        .agg(
            total_revenue=("total_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            quantity_sold=("quantity_sold", "sum"),
            transactions=("id", "count"),
        )
        .sort_values("total_revenue", ascending=False)
    )
    total_rev = float(cat_df["total_revenue"].sum())
    cat_df["margin_pct"] = (
        cat_df.apply(
            lambda r: safe_divide(r["gross_profit"], r["total_revenue"]) * 100.0, axis=1
        )
    ).round(2)
    cat_df["revenue_share_pct"] = (
        cat_df["total_revenue"].apply(lambda v: safe_divide(v, total_rev) * 100.0)
    ).round(2)
    cat_df["total_revenue"] = cat_df["total_revenue"].round(2)
    cat_df["gross_profit"] = cat_df["gross_profit"].round(2)
    return cat_df.reset_index(drop=True)


def get_product_performance(sales_df: pd.DataFrame) -> pd.DataFrame:
    """Compute product-level sales volume, revenue, profit, and daily velocity."""
    if sales_df.empty:
        return pd.DataFrame()

    span_days = max(int((sales_df["sale_date"].max() - sales_df["sale_date"].min()).days) + 1, 1)

    prod_df = (
        sales_df.groupby(["sku", "product_name", "category"], as_index=False)
        .agg(
            quantity_sold=("quantity_sold", "sum"),
            total_revenue=("total_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            active_sale_days=("sale_date", "nunique"),
        )
        .sort_values("total_revenue", ascending=False)
    )
    prod_df["avg_daily_units"] = (prod_df["quantity_sold"] / span_days).round(2)
    prod_df["margin_pct"] = (
        prod_df.apply(
            lambda r: safe_divide(r["gross_profit"], r["total_revenue"]) * 100.0, axis=1
        )
    ).round(2)
    prod_df["total_revenue"] = prod_df["total_revenue"].round(2)
    prod_df["gross_profit"] = prod_df["gross_profit"].round(2)
    return prod_df.reset_index(drop=True)


def get_channel_breakdown(sales_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize revenue and units across sales channels."""
    if sales_df.empty:
        return pd.DataFrame()
    df = (
        sales_df.groupby("channel", as_index=False)
        .agg(
            total_revenue=("total_revenue", "sum"),
            quantity_sold=("quantity_sold", "sum"),
            transactions=("id", "count"),
        )
        .sort_values("total_revenue", ascending=False)
    )
    df["total_revenue"] = df["total_revenue"].round(2)
    return df.reset_index(drop=True)
