"""CSV/Excel data import, export, validation, and safe SQLite backup utilities."""

from __future__ import annotations

import io
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select

from config.settings import get_settings
from src.database.connection import get_session
from src.database.models import Category, Inventory, Product, Sale, StockMovement, Supplier
from src.utilities.helpers import normalize_sku, sanitize_filename
from src.utilities.logger import get_logger
from src.validation.validators import (
    ValidationResult,
    validate_inventory_dataframe,
    validate_products_dataframe,
    validate_sales_dataframe,
)

logger = get_logger(__name__)


def load_tabular_file(file_obj: Any, filename: str) -> pd.DataFrame:
    """Load an uploaded CSV or Excel file into a Pandas DataFrame safely."""
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return pd.read_csv(file_obj)
    if ext in {".xlsx", ".xls"}:
        return pd.read_excel(file_obj, engine="openpyxl")
    raise ValueError(f"Unsupported file extension '{ext}'. Please upload CSV or XLSX.")


def import_products_dataframe(
    df: pd.DataFrame,
    database_url: str | None = None,
) -> tuple[ValidationResult, dict[str, int]]:
    """Validate and upsert products from an uploaded DataFrame."""
    validation = validate_products_dataframe(df)
    stats = {"inserted": 0, "updated": 0, "skipped": 0}
    if not validation.is_valid or validation.cleaned_df is None:
        return validation, stats

    clean = validation.cleaned_df
    with get_session(database_url) as session:
        categories = {c.name.lower(): c for c in session.execute(select(Category)).scalars().all()}
        suppliers = {s.name.lower(): s for s in session.execute(select(Supplier)).scalars().all()}

        # Ensure a fallback supplier exists if none specified
        default_supplier = next(iter(suppliers.values()), None)

        for row in clean.to_dict(orient="records"):
            sku = normalize_sku(str(row["sku"]))
            cat_name = str(row["category"]).strip()
            cat = categories.get(cat_name.lower())
            if cat is None:
                cat = Category(name=cat_name, description=f"Imported category: {cat_name}")
                session.add(cat)
                session.flush()
                categories[cat_name.lower()] = cat

            supp_name = str(row.get("supplier", "")).strip()
            supp = suppliers.get(supp_name.lower()) if supp_name else default_supplier
            if supp is None:
                supp = Supplier(name=supp_name or "Default Imported Supplier", lead_time_days=3)
                session.add(supp)
                session.flush()
                suppliers[supp.name.lower()] = supp

            existing = session.execute(select(Product).where(Product.sku == sku)).scalar_one_or_none()
            if existing is not None:
                existing.name = str(row["name"]).strip()
                existing.category_id = cat.id
                existing.supplier_id = supp.id
                existing.cost_price = float(row["cost_price"])
                existing.selling_price = float(row["selling_price"])
                existing.unit_of_measure = str(row.get("unit_of_measure", existing.unit_of_measure))
                existing.status = str(row.get("status", existing.status))
                existing.data_source = "imported"
                stats["updated"] += 1
            else:
                prod = Product(
                    sku=sku,
                    name=str(row["name"]).strip(),
                    category_id=cat.id,
                    supplier_id=supp.id,
                    unit_of_measure=str(row.get("unit_of_measure", "Unit")),
                    cost_price=float(row["cost_price"]),
                    selling_price=float(row["selling_price"]),
                    is_perishable=bool(row.get("is_perishable", False)),
                    shelf_life_days=(
                        int(row["shelf_life_days"])
                        if pd.notna(row.get("shelf_life_days"))
                        else None
                    ),
                    status=str(row.get("status", "Active")),
                    data_source="imported",
                )
                session.add(prod)
                session.flush()

                init_stock = int(row["current_stock"]) if pd.notna(row.get("current_stock")) else 0
                session.add(
                    Inventory(
                        product_id=prod.id,
                        current_stock=max(init_stock, 0),
                        min_stock_level=int(row.get("min_stock_level", 15))
                        if pd.notna(row.get("min_stock_level"))
                        else 15,
                        reorder_level=int(row.get("reorder_level", 30))
                        if pd.notna(row.get("reorder_level"))
                        else 30,
                        max_stock_level=int(row.get("max_stock_level", 200))
                        if pd.notna(row.get("max_stock_level"))
                        else 200,
                    )
                )
                stats["inserted"] += 1

    return validation, stats


def import_inventory_dataframe(
    df: pd.DataFrame,
    database_url: str | None = None,
) -> tuple[ValidationResult, dict[str, int]]:
    """Validate and apply inventory stock snapshots by SKU."""
    validation = validate_inventory_dataframe(df)
    stats = {"updated": 0, "unknown_sku": 0}
    if not validation.is_valid or validation.cleaned_df is None:
        return validation, stats

    clean = validation.cleaned_df
    with get_session(database_url) as session:
        products = {
            p.sku: p for p in session.execute(select(Product)).scalars().all()
        }
        for row in clean.to_dict(orient="records"):
            sku = normalize_sku(str(row["sku"]))
            prod = products.get(sku)
            if prod is None or prod.inventory is None:
                stats["unknown_sku"] += 1
                validation.warnings.append(f"SKU '{sku}' not found in catalog; skipped.")
                continue

            new_qty = int(row["current_stock"])
            prev_qty = prod.inventory.current_stock
            prod.inventory.current_stock = new_qty
            prod.inventory.last_counted_at = datetime.now()
            if pd.notna(row.get("min_stock_level")):
                prod.inventory.min_stock_level = int(row["min_stock_level"])
            if pd.notna(row.get("reorder_level")):
                prod.inventory.reorder_level = int(row["reorder_level"])
            if pd.notna(row.get("max_stock_level")):
                prod.inventory.max_stock_level = int(row["max_stock_level"])

            session.add(
                StockMovement(
                    product_id=prod.id,
                    movement_type="ADJUSTMENT",
                    quantity_change=new_qty - prev_qty,
                    previous_stock=prev_qty,
                    new_stock=new_qty,
                    unit_cost=prod.cost_price,
                    reference_no="CSV-IMPORT",
                    reason="Bulk inventory count import",
                    created_by="import_tool",
                )
            )
            stats["updated"] += 1

    return validation, stats


def import_sales_dataframe(
    df: pd.DataFrame,
    database_url: str | None = None,
) -> tuple[ValidationResult, dict[str, int]]:
    """Validate and insert historical sales records from an uploaded DataFrame."""
    validation = validate_sales_dataframe(df)
    stats = {"inserted": 0, "unknown_sku": 0}
    if not validation.is_valid or validation.cleaned_df is None:
        return validation, stats

    clean = validation.cleaned_df
    with get_session(database_url) as session:
        products = {p.sku: p for p in session.execute(select(Product)).scalars().all()}
        for idx, row in enumerate(clean.to_dict(orient="records"), start=1):
            sku = normalize_sku(str(row["sku"]))
            prod = products.get(sku)
            if prod is None:
                stats["unknown_sku"] += 1
                validation.warnings.append(f"SKU '{sku}' not found in catalog; sale skipped.")
                continue

            qty = int(row["quantity_sold"])
            unit_price = float(row["unit_price"])
            unit_cost = float(row["unit_cost"]) if pd.notna(row.get("unit_cost")) else prod.cost_price
            disc = float(row["discount_pct"]) if pd.notna(row.get("discount_pct")) else 0.0
            net_rev = round(qty * unit_price * (1.0 - disc / 100.0), 2)
            profit = round(net_rev - (qty * unit_cost), 2)
            sale_dt = pd.to_datetime(row["sale_date"]).date()
            tx_id = str(row.get("transaction_id") or f"IMP-{date.today().strftime('%Y%m%d')}-{idx}")

            session.add(
                Sale(
                    transaction_id=tx_id,
                    product_id=prod.id,
                    sale_date=sale_dt,
                    quantity_sold=qty,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    discount_pct=disc,
                    total_revenue=net_rev,
                    gross_profit=profit,
                    channel=str(row.get("channel", "In-Store")),
                    is_synthetic=False,
                )
            )
            stats["inserted"] += 1

    return validation, stats


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def dataframe_to_excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Serialize one or more DataFrames to an Excel (.xlsx) byte buffer."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            safe_sheet = sanitize_filename(sheet_name)[:31] or "Sheet1"
            frame.to_excel(writer, sheet_name=safe_sheet, index=False)
    output.seek(0)
    return output.getvalue()


def create_database_backup(
    database_url: str | None = None,
    backup_dir: Path | None = None,
) -> Path:
    """Create a consistent online backup of the SQLite database."""
    settings = get_settings()
    db_path = settings.sqlite_db_path
    if database_url and database_url.startswith("sqlite:///"):
        db_path = Path(database_url[len("sqlite:///") :]).resolve()

    if db_path is None or not db_path.exists():
        raise FileNotFoundError("SQLite database file not found for backup.")

    target_dir = backup_dir or (settings.processed_data_dir / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = target_dir / f"grocery_intelligence_backup_{timestamp}.db"

    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(str(backup_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    logger.info("Created SQLite database backup at %s", backup_path)
    return backup_path
