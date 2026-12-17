"""Database package exposing ORM models, engine helpers, and initialization."""

from src.database.connection import check_database_integrity, get_engine, get_session, reset_engine_cache
from src.database.init_db import get_database_summary, init_database, is_database_populated
from src.database.models import (
    Base,
    Category,
    Forecast,
    Inventory,
    Product,
    PurchaseRecommendation,
    Sale,
    StockMovement,
    Supplier,
)

__all__ = [
    "Base",
    "Category",
    "Forecast",
    "Inventory",
    "Product",
    "PurchaseRecommendation",
    "Sale",
    "StockMovement",
    "Supplier",
    "check_database_integrity",
    "get_database_summary",
    "get_engine",
    "get_session",
    "init_database",
    "is_database_populated",
    "reset_engine_cache",
]
