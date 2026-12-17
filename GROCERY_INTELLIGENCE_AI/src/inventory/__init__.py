"""Product catalog and inventory management services."""

from src.inventory.inventory_service import (
    StockAlert,
    adjust_stock,
    detect_stock_discrepancies,
    get_inventory_alerts,
    get_inventory_overview,
    get_stock_movements,
    record_stock_in,
    record_stock_out,
    update_stock_thresholds,
)
from src.inventory.product_service import (
    create_product,
    delete_product,
    get_categories,
    get_product_by_sku,
    get_suppliers,
    list_products,
    update_product,
)

__all__ = [
    "StockAlert",
    "adjust_stock",
    "create_product",
    "delete_product",
    "detect_stock_discrepancies",
    "get_categories",
    "get_inventory_alerts",
    "get_inventory_overview",
    "get_product_by_sku",
    "get_stock_movements",
    "get_suppliers",
    "list_products",
    "record_stock_in",
    "record_stock_out",
    "update_product",
    "update_stock_thresholds",
]
