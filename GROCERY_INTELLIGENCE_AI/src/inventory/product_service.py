"""Product master catalog CRUD, search, filtering, and deletion safeguards."""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from src.database.connection import get_session
from src.database.models import Category, Inventory, Product, Sale, StockMovement, Supplier
from src.utilities.helpers import normalize_sku, safe_divide
from src.utilities.logger import get_logger
from src.validation.validators import validate_product_payload

logger = get_logger(__name__)


def get_categories(database_url: str | None = None) -> list[dict[str, Any]]:
    """Return all product categories sorted alphabetically."""
    with get_session(database_url) as session:
        rows = session.execute(select(Category).order_by(Category.name)).scalars().all()
        return [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "target_margin_pct": c.target_margin_pct,
            }
            for c in rows
        ]


def get_suppliers(database_url: str | None = None) -> list[dict[str, Any]]:
    """Return all active suppliers sorted alphabetically."""
    with get_session(database_url) as session:
        rows = session.execute(select(Supplier).order_by(Supplier.name)).scalars().all()
        return [
            {
                "id": s.id,
                "name": s.name,
                "contact_person": s.contact_person,
                "email": s.email,
                "phone": s.phone,
                "lead_time_days": s.lead_time_days,
                "reliability_score": s.reliability_score,
                "is_active": s.is_active,
            }
            for s in rows
        ]


def list_products(
    search: str = "",
    category_name: str = "All",
    status: str = "All",
    supplier_name: str = "All",
    database_url: str | None = None,
) -> pd.DataFrame:
    """Query products joined with category, supplier, and inventory details."""
    with get_session(database_url) as session:
        stmt = (
            select(Product)
            .options(
                joinedload(Product.category),
                joinedload(Product.supplier),
                joinedload(Product.inventory),
            )
            .order_by(Product.sku)
        )
        products = session.execute(stmt).scalars().all()

        records: list[dict[str, Any]] = []
        search_q = search.strip().lower()
        for p in products:
            cat_n = p.category.name if p.category else "Uncategorized"
            supp_n = p.supplier.name if p.supplier else "Unknown"
            if category_name != "All" and cat_n != category_name:
                continue
            if status != "All" and p.status != status:
                continue
            if supplier_name != "All" and supp_n != supplier_name:
                continue
            if search_q and (
                search_q not in p.sku.lower()
                and search_q not in p.name.lower()
                and search_q not in cat_n.lower()
                and search_q not in supp_n.lower()
            ):
                continue

            inv = p.inventory
            curr_stock = inv.current_stock if inv else 0
            margin_pct = safe_divide(p.selling_price - p.cost_price, p.selling_price) * 100.0
            records.append(
                {
                    "id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "category": cat_n,
                    "supplier": supp_n,
                    "lead_time_days": p.supplier.lead_time_days if p.supplier else 3,
                    "unit_of_measure": p.unit_of_measure,
                    "cost_price": round(p.cost_price, 2),
                    "selling_price": round(p.selling_price, 2),
                    "margin_pct": round(margin_pct, 1),
                    "current_stock": curr_stock,
                    "min_stock_level": inv.min_stock_level if inv else 0,
                    "reorder_level": inv.reorder_level if inv else 0,
                    "max_stock_level": inv.max_stock_level if inv else 0,
                    "is_perishable": p.is_perishable,
                    "shelf_life_days": p.shelf_life_days,
                    "status": p.status,
                    "data_source": p.data_source,
                }
            )
        return pd.DataFrame(records)


def get_product_by_sku(sku: str, database_url: str | None = None) -> dict[str, Any] | None:
    """Fetch a single product record by SKU."""
    norm = normalize_sku(sku)
    with get_session(database_url) as session:
        prod = session.execute(
            select(Product)
            .options(
                joinedload(Product.category),
                joinedload(Product.supplier),
                joinedload(Product.inventory),
            )
            .where(Product.sku == norm)
        ).scalar_one_or_none()
        if prod is None:
            return None
        return {
            "id": prod.id,
            "sku": prod.sku,
            "name": prod.name,
            "category_id": prod.category_id,
            "category": prod.category.name if prod.category else None,
            "supplier_id": prod.supplier_id,
            "supplier": prod.supplier.name if prod.supplier else None,
            "unit_of_measure": prod.unit_of_measure,
            "cost_price": prod.cost_price,
            "selling_price": prod.selling_price,
            "is_perishable": prod.is_perishable,
            "shelf_life_days": prod.shelf_life_days,
            "status": prod.status,
            "data_source": prod.data_source,
            "current_stock": prod.inventory.current_stock if prod.inventory else 0,
            "min_stock_level": prod.inventory.min_stock_level if prod.inventory else 15,
            "reorder_level": prod.inventory.reorder_level if prod.inventory else 30,
            "max_stock_level": prod.inventory.max_stock_level if prod.inventory else 200,
        }


def create_product(
    payload: dict[str, Any],
    database_url: str | None = None,
) -> tuple[bool, list[str], int | None]:
    """Validate and create a new product along with its initial inventory record."""
    norm_payload = dict(payload)
    norm_payload["sku"] = normalize_sku(str(payload.get("sku", "")))

    validation = validate_product_payload(norm_payload)
    if not validation.is_valid:
        return False, validation.errors, None

    with get_session(database_url) as session:
        existing = session.execute(
            select(Product).where(Product.sku == norm_payload["sku"])
        ).scalar_one_or_none()
        if existing is not None:
            return False, [f"SKU '{norm_payload['sku']}' already exists."], None

        category = session.get(Category, int(norm_payload["category_id"]))
        if category is None:
            return False, ["Selected category does not exist."], None

        supplier = session.get(Supplier, int(norm_payload["supplier_id"]))
        if supplier is None:
            return False, ["Selected supplier does not exist."], None

        init_stock = int(norm_payload.get("current_stock", 0))
        min_stock = int(norm_payload.get("min_stock_level", 15))
        reorder_lvl = int(norm_payload.get("reorder_level", 30))
        max_stock = int(norm_payload.get("max_stock_level", 200))

        product = Product(
            sku=norm_payload["sku"],
            name=str(norm_payload["name"]).strip(),
            category_id=category.id,
            supplier_id=supplier.id,
            unit_of_measure=str(norm_payload.get("unit_of_measure", "Unit")).strip(),
            cost_price=float(norm_payload["cost_price"]),
            selling_price=float(norm_payload["selling_price"]),
            is_perishable=bool(norm_payload.get("is_perishable", False)),
            shelf_life_days=(
                int(norm_payload["shelf_life_days"])
                if norm_payload.get("shelf_life_days")
                else None
            ),
            status=str(norm_payload.get("status", "Active")),
            data_source=str(norm_payload.get("data_source", "manual")),
        )
        session.add(product)
        session.flush()

        session.add(
            Inventory(
                product_id=product.id,
                current_stock=init_stock,
                min_stock_level=min_stock,
                reorder_level=reorder_lvl,
                max_stock_level=max_stock,
                warehouse_location=str(norm_payload.get("warehouse_location", "MAIN-A1")),
            )
        )
        session.add(
            StockMovement(
                product_id=product.id,
                movement_type="STOCK_IN",
                quantity_change=init_stock,
                previous_stock=0,
                new_stock=init_stock,
                unit_cost=product.cost_price,
                reference_no="PROD-INIT",
                reason="Initial stock upon product creation",
                created_by="user",
            )
        )
        logger.info("Created product %s (%s)", product.sku, product.name)
        return True, validation.warnings, product.id


def update_product(
    sku: str,
    updates: dict[str, Any],
    database_url: str | None = None,
) -> tuple[bool, list[str]]:
    """Update an existing product's metadata and pricing safely."""
    norm_sku = normalize_sku(sku)
    with get_session(database_url) as session:
        product = session.execute(
            select(Product).where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None:
            return False, [f"Product with SKU '{norm_sku}' not found."]

        merged = {
            "sku": product.sku,
            "name": updates.get("name", product.name),
            "cost_price": updates.get("cost_price", product.cost_price),
            "selling_price": updates.get("selling_price", product.selling_price),
            "status": updates.get("status", product.status),
        }
        validation = validate_product_payload(merged)
        if not validation.is_valid:
            return False, validation.errors

        if "category_id" in updates:
            if session.get(Category, int(updates["category_id"])) is None:
                return False, ["Selected category does not exist."]
            product.category_id = int(updates["category_id"])
        if "supplier_id" in updates:
            if session.get(Supplier, int(updates["supplier_id"])) is None:
                return False, ["Selected supplier does not exist."]
            product.supplier_id = int(updates["supplier_id"])

        product.name = str(merged["name"]).strip()
        product.cost_price = float(merged["cost_price"])
        product.selling_price = float(merged["selling_price"])
        product.status = str(merged["status"])
        if "unit_of_measure" in updates:
            product.unit_of_measure = str(updates["unit_of_measure"]).strip()
        if "is_perishable" in updates:
            product.is_perishable = bool(updates["is_perishable"])
        if "shelf_life_days" in updates:
            product.shelf_life_days = (
                int(updates["shelf_life_days"]) if updates["shelf_life_days"] else None
            )

        logger.info("Updated product %s", product.sku)
        return True, validation.warnings


def delete_product(
    sku: str,
    force: bool = False,
    database_url: str | None = None,
) -> tuple[bool, str]:
    """Delete a product with safeguards against losing sales/stock history.

    By default, refuses deletion when the product has historical sales or
    positive on-hand stock, recommending marking it ``Discontinued`` instead.
    """
    norm_sku = normalize_sku(sku)
    with get_session(database_url) as session:
        product = session.execute(
            select(Product)
            .options(joinedload(Product.inventory))
            .where(Product.sku == norm_sku)
        ).scalar_one_or_none()
        if product is None:
            return False, f"Product '{norm_sku}' was not found."

        sale_count = int(
            session.execute(
                select(func.count(Sale.id)).where(Sale.product_id == product.id)
            ).scalar_one()
            or 0
        )
        curr_stock = product.inventory.current_stock if product.inventory else 0

        if not force and (sale_count > 0 or curr_stock > 0):
            return (
                False,
                (
                    f"Deletion blocked by safeguard: '{norm_sku}' has {curr_stock} units in stock "
                    f"and {sale_count} historical sale record(s). Mark status as 'Discontinued' "
                    "to preserve audit integrity, or confirm forced deletion."
                ),
            )

        session.delete(product)
        logger.info("Deleted product %s (force=%s)", norm_sku, force)
        return True, f"Product '{norm_sku}' deleted successfully."
