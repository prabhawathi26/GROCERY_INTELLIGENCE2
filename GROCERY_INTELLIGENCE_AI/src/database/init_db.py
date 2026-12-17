"""Database schema initialization and sample seeding orchestrator."""

from __future__ import annotations

from sqlalchemy import inspect, select

from src.database.connection import get_engine, get_session
from src.database.models import Base, Category, Product, Supplier
from src.utilities.logger import get_logger

logger = get_logger(__name__)


def init_database(database_url: str | None = None, drop_existing: bool = False) -> list[str]:
    """Create all database tables if they do not exist.

    Args:
        database_url: Optional SQLAlchemy URL override.
        drop_existing: When True, drops existing tables before recreating.

    Returns:
        List of created/existing table names in the database.
    """
    engine = get_engine(database_url)
    if drop_existing:
        logger.warning("Dropping all existing database tables prior to re-initialization.")
        Base.metadata.drop_all(bind=engine)

    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    logger.info("Initialized database schema with %d tables: %s", len(tables), tables)
    return tables


def is_database_populated(database_url: str | None = None) -> bool:
    """Return True if at least one Product exists in the database."""
    try:
        with get_session(database_url) as session:
            first_prod = session.execute(select(Product.id).limit(1)).scalar_one_or_none()
            return first_prod is not None
    except Exception:
        return False


def get_database_summary(database_url: str | None = None) -> dict[str, int]:
    """Return row counts for core entities."""
    from sqlalchemy import func

    from src.database.models import Forecast, Inventory, PurchaseRecommendation, Sale, StockMovement

    counts: dict[str, int] = {}
    models = {
        "categories": Category,
        "suppliers": Supplier,
        "products": Product,
        "inventory": Inventory,
        "stock_movements": StockMovement,
        "sales": Sale,
        "forecasts": Forecast,
        "purchase_recommendations": PurchaseRecommendation,
    }
    with get_session(database_url) as session:
        for name, model in models.items():
            counts[name] = int(session.execute(select(func.count(model.id))).scalar_one() or 0)
    return counts
