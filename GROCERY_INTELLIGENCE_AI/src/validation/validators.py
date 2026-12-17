"""Data quality, business-rule, and upload validation routines."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import pandas as pd

SKU_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9\-_]{1,31}$")
VALID_PRODUCT_STATUSES = {"Active", "Discontinued", "Seasonal"}
VALID_MOVEMENT_TYPES = {
    "STOCK_IN",
    "STOCK_OUT",
    "ADJUSTMENT",
    "SALE",
    "RETURN",
    "SPOILAGE",
}


@dataclass
class ValidationResult:
    """Standard container for validation outcomes."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cleaned_df: pd.DataFrame | None = None


def validate_product_payload(payload: dict[str, Any]) -> ValidationResult:
    """Validate single product create/update payload against business rules."""
    errors: list[str] = []
    warnings: list[str] = []

    sku = str(payload.get("sku", "")).strip().upper()
    name = str(payload.get("name", "")).strip()

    if not sku:
        errors.append("SKU is required.")
    elif not SKU_PATTERN.match(sku):
        errors.append(
            "SKU must be 2-32 characters using uppercase letters, digits, '-' or '_'."
        )

    if not name or len(name) < 2:
        errors.append("Product name must be at least 2 characters long.")

    try:
        cost_price = float(payload.get("cost_price", -1))
        if cost_price < 0:
            errors.append("Cost price cannot be negative.")
    except (TypeError, ValueError):
        cost_price = -1.0
        errors.append("Cost price must be a valid number.")

    try:
        selling_price = float(payload.get("selling_price", 0))
        if selling_price <= 0:
            errors.append("Selling price must be greater than zero.")
    except (TypeError, ValueError):
        selling_price = 0.0
        errors.append("Selling price must be a valid number.")

    if cost_price >= 0 and selling_price > 0 and selling_price < cost_price:
        warnings.append(
            f"Selling price ({selling_price:.2f}) is lower than cost price ({cost_price:.2f}); negative margin."
        )

    status = str(payload.get("status", "Active")).strip()
    if status not in VALID_PRODUCT_STATUSES:
        errors.append(f"Status must be one of {sorted(VALID_PRODUCT_STATUSES)}.")

    # Stock thresholds when provided
    min_s = payload.get("min_stock_level")
    reorder_s = payload.get("reorder_level")
    max_s = payload.get("max_stock_level")
    current_s = payload.get("current_stock")

    for label, val in [
        ("Current stock", current_s),
        ("Minimum stock", min_s),
        ("Reorder level", reorder_s),
    ]:
        if val is not None:
            try:
                if float(val) < 0:
                    errors.append(f"{label} cannot be negative.")
            except (TypeError, ValueError):
                errors.append(f"{label} must be numeric.")

    if max_s is not None:
        try:
            if float(max_s) <= 0:
                errors.append("Maximum stock level must be greater than zero.")
        except (TypeError, ValueError):
            errors.append("Maximum stock level must be numeric.")

    if min_s is not None and max_s is not None:
        try:
            if float(min_s) > float(max_s):
                errors.append("Minimum stock level cannot exceed maximum stock level.")
        except (TypeError, ValueError):
            pass

    if min_s is not None and reorder_s is not None:
        try:
            if float(reorder_s) < float(min_s):
                warnings.append("Reorder level is below minimum stock level.")
        except (TypeError, ValueError):
            pass

    return ValidationResult(is_valid=len(errors) == 0, errors=errors, warnings=warnings)


def validate_stock_movement_payload(
    current_stock: int,
    movement_type: str,
    quantity: int,
) -> ValidationResult:
    """Validate an inventory movement operation before persisting."""
    errors: list[str] = []
    warnings: list[str] = []

    mtype = movement_type.strip().upper()
    if mtype not in VALID_MOVEMENT_TYPES:
        errors.append(f"Invalid movement type '{movement_type}'.")

    if not isinstance(quantity, int):
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            errors.append("Quantity must be an integer.")
            return ValidationResult(is_valid=False, errors=errors)

    if mtype != "ADJUSTMENT" and quantity <= 0:
        errors.append("Quantity for this movement type must be greater than zero.")

    if mtype in {"STOCK_OUT", "SALE", "SPOILAGE"} and current_stock - quantity < 0:
        errors.append(
            f"Insufficient stock: current stock is {current_stock}, requested deduction is {quantity}."
        )

    if mtype == "ADJUSTMENT" and quantity < 0:
        errors.append("Adjusted stock level cannot be negative.")

    if mtype == "ADJUSTMENT" and quantity == current_stock:
        warnings.append("New stock equals current stock; no quantity change recorded.")

    return ValidationResult(is_valid=len(errors) == 0, errors=errors, warnings=warnings)


def validate_sale_payload(payload: dict[str, Any]) -> ValidationResult:
    """Validate a single sales transaction payload."""
    errors: list[str] = []
    warnings: list[str] = []

    try:
        qty = int(payload.get("quantity_sold", 0))
        if qty <= 0:
            errors.append("Quantity sold must be greater than zero.")
    except (TypeError, ValueError):
        errors.append("Quantity sold must be an integer.")

    try:
        price = float(payload.get("unit_price", -1))
        if price < 0:
            errors.append("Unit price cannot be negative.")
    except (TypeError, ValueError):
        errors.append("Unit price must be numeric.")

    try:
        discount = float(payload.get("discount_pct", 0.0))
        if discount < 0 or discount > 100:
            errors.append("Discount percentage must be between 0 and 100.")
    except (TypeError, ValueError):
        errors.append("Discount percentage must be numeric.")

    sale_date = payload.get("sale_date")
    if sale_date is None:
        errors.append("Sale date is required.")
    elif not isinstance(sale_date, (date, datetime)):
        try:
            pd.to_datetime(sale_date)
        except Exception:
            errors.append("Sale date could not be parsed.")

    return ValidationResult(is_valid=len(errors) == 0, errors=errors, warnings=warnings)


def validate_products_dataframe(df: pd.DataFrame) -> ValidationResult:
    """Validate an uploaded products DataFrame (CSV/Excel import)."""
    errors: list[str] = []
    warnings: list[str] = []

    if df is None or df.empty:
        return ValidationResult(is_valid=False, errors=["Uploaded products file is empty."])

    working = df.copy()
    working.columns = [str(c).strip().lower() for c in working.columns]

    required_cols = {"sku", "name", "category", "cost_price", "selling_price"}
    missing = required_cols - set(working.columns)
    if missing:
        errors.append(f"Missing required columns: {', '.join(sorted(missing))}")
        return ValidationResult(is_valid=False, errors=errors)

    # Check missing values in required fields
    for col in ["sku", "name", "category", "cost_price", "selling_price"]:
        null_count = int(working[col].isna().sum())
        if null_count > 0:
            errors.append(f"Column '{col}' contains {null_count} missing value(s).")

    # Normalize SKU and detect duplicates
    working["sku"] = working["sku"].astype(str).str.strip().str.upper()
    dup_skus = working[working.duplicated(subset=["sku"], keep=False)]["sku"].unique().tolist()
    if dup_skus:
        errors.append(f"Duplicate SKUs detected in upload: {', '.join(dup_skus[:10])}")

    # Numeric coercion and range checks
    numeric_parse_ok = True
    for num_col in ["cost_price", "selling_price"]:
        working[num_col] = pd.to_numeric(working[num_col], errors="coerce")
        bad = int(working[num_col].isna().sum())
        if bad > 0:
            errors.append(f"Column '{num_col}' contains {bad} non-numeric value(s).")
            numeric_parse_ok = False

    if not numeric_parse_ok:
        return ValidationResult(is_valid=False, errors=errors, warnings=warnings)

    neg_cost = int((working["cost_price"] < 0).sum())
    if neg_cost > 0:
        errors.append(f"{neg_cost} row(s) have negative cost_price.")

    non_pos_sell = int((working["selling_price"] <= 0).sum())
    if non_pos_sell > 0:
        errors.append(f"{non_pos_sell} row(s) have selling_price <= 0.")

    neg_margin = int((working["selling_price"] < working["cost_price"]).sum())
    if neg_margin > 0:
        warnings.append(f"{neg_margin} product(s) have selling_price below cost_price.")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        cleaned_df=working,
    )


def validate_sales_dataframe(df: pd.DataFrame) -> ValidationResult:
    """Validate an uploaded sales transactions DataFrame."""
    errors: list[str] = []
    warnings: list[str] = []

    if df is None or df.empty:
        return ValidationResult(is_valid=False, errors=["Uploaded sales file is empty."])

    working = df.copy()
    working.columns = [str(c).strip().lower() for c in working.columns]

    required_cols = {"sku", "sale_date", "quantity_sold", "unit_price"}
    missing = required_cols - set(working.columns)
    if missing:
        errors.append(f"Missing required columns: {', '.join(sorted(missing))}")
        return ValidationResult(is_valid=False, errors=errors)

    for col in ["sku", "sale_date", "quantity_sold", "unit_price"]:
        null_count = int(working[col].isna().sum())
        if null_count > 0:
            errors.append(f"Column '{col}' has {null_count} missing value(s).")

    working["sku"] = working["sku"].astype(str).str.strip().str.upper()
    working["sale_date"] = pd.to_datetime(working["sale_date"], errors="coerce")
    bad_dates = int(working["sale_date"].isna().sum())
    if bad_dates > 0:
        errors.append(f"{bad_dates} row(s) have unparseable sale_date values.")

    working["quantity_sold"] = pd.to_numeric(working["quantity_sold"], errors="coerce")
    working["unit_price"] = pd.to_numeric(working["unit_price"], errors="coerce")
    if int(working["quantity_sold"].isna().sum()) > 0:
        errors.append("Column 'quantity_sold' contains non-numeric values.")
    if int(working["unit_price"].isna().sum()) > 0:
        errors.append("Column 'unit_price' contains non-numeric values.")

    if "transaction_id" in working.columns:
        dups = int(working.duplicated(subset=["transaction_id", "sku"]).sum())
        if dups > 0:
            warnings.append(
                f"{dups} potentially duplicate (transaction_id, sku) row(s) detected."
            )

    if not errors:
        if int((working["quantity_sold"] <= 0).sum()) > 0:
            errors.append("All sales rows must have quantity_sold > 0.")
        if int((working["unit_price"] < 0).sum()) > 0:
            errors.append("unit_price cannot be negative.")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        cleaned_df=working,
    )


def validate_inventory_dataframe(df: pd.DataFrame) -> ValidationResult:
    """Validate an uploaded inventory snapshot DataFrame."""
    errors: list[str] = []
    warnings: list[str] = []

    if df is None or df.empty:
        return ValidationResult(is_valid=False, errors=["Uploaded inventory file is empty."])

    working = df.copy()
    working.columns = [str(c).strip().lower() for c in working.columns]

    required_cols = {"sku", "current_stock"}
    missing = required_cols - set(working.columns)
    if missing:
        errors.append(f"Missing required columns: {', '.join(sorted(missing))}")
        return ValidationResult(is_valid=False, errors=errors)

    working["sku"] = working["sku"].astype(str).str.strip().str.upper()
    dups = int(working.duplicated(subset=["sku"]).sum())
    if dups > 0:
        errors.append(f"{dups} duplicate SKU row(s) found in inventory upload.")

    working["current_stock"] = pd.to_numeric(working["current_stock"], errors="coerce")
    if int(working["current_stock"].isna().sum()) > 0:
        errors.append("Column 'current_stock' contains non-numeric values.")
    elif int((working["current_stock"] < 0).sum()) > 0:
        errors.append("current_stock cannot be negative.")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        cleaned_df=working,
    )
