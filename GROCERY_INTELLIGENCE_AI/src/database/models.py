"""Normalized SQLAlchemy ORM models for Grocery Intelligence AI."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base declarative class for all ORM entities."""


class Category(Base):
    """Product category lookup table."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_margin_pct: Mapped[float] = mapped_column(Float, nullable=False, default=28.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    products: Mapped[list[Product]] = relationship(back_populates="category")


class Supplier(Base):
    """Grocery supplier master table."""

    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint("lead_time_days >= 1", name="ck_supplier_lead_time_pos"),
        CheckConstraint(
            "reliability_score >= 0.0 AND reliability_score <= 1.0",
            name="ck_supplier_reliability_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    contact_person: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.95)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    products: Mapped[list[Product]] = relationship(back_populates="supplier")
    recommendations: Mapped[list[PurchaseRecommendation]] = relationship(
        back_populates="supplier"
    )


class Product(Base):
    """Master grocery product SKU catalog."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("cost_price >= 0", name="ck_product_cost_non_neg"),
        CheckConstraint("selling_price > 0", name="ck_product_sell_pos"),
        CheckConstraint("shelf_life_days IS NULL OR shelf_life_days > 0", name="ck_product_shelf_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    unit_of_measure: Mapped[str] = mapped_column(String(30), nullable=False, default="Unit")
    cost_price: Mapped[float] = mapped_column(Float, nullable=False)
    selling_price: Mapped[float] = mapped_column(Float, nullable=False)
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="Active")
    data_source: Mapped[str] = mapped_column(String(24), nullable=False, default="synthetic")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    category: Mapped[Category] = relationship(back_populates="products")
    supplier: Mapped[Supplier] = relationship(back_populates="products")
    inventory: Mapped[Inventory | None] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    stock_movements: Mapped[list[StockMovement]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    sales: Mapped[list[Sale]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    forecasts: Mapped[list[Forecast]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    recommendations: Mapped[list[PurchaseRecommendation]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class Inventory(Base):
    """Current stock and threshold levels per product (1-to-1 with Product)."""

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("current_stock >= 0", name="ck_inv_current_non_neg"),
        CheckConstraint("min_stock_level >= 0", name="ck_inv_min_non_neg"),
        CheckConstraint("reorder_level >= 0", name="ck_inv_reorder_non_neg"),
        CheckConstraint("max_stock_level > 0", name="ck_inv_max_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    current_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_stock_level: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    max_stock_level: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    warehouse_location: Mapped[str] = mapped_column(String(60), nullable=False, default="MAIN-A1")
    last_counted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    product: Mapped[Product] = relationship(back_populates="inventory")


class StockMovement(Base):
    """Immutable audit log of every stock increase, deduction, or adjustment."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("previous_stock >= 0", name="ck_mov_prev_non_neg"),
        CheckConstraint("new_stock >= 0", name="ck_mov_new_non_neg"),
        Index("ix_stock_movements_prod_created", "product_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity_change: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    new_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    reference_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(60), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True
    )

    product: Mapped[Product] = relationship(back_populates="stock_movements")


class Sale(Base):
    """Daily/transactional sales records."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("quantity_sold > 0", name="ck_sale_qty_pos"),
        CheckConstraint("unit_price >= 0", name="ck_sale_price_non_neg"),
        CheckConstraint("discount_pct >= 0 AND discount_pct <= 100", name="ck_sale_disc_range"),
        CheckConstraint("total_revenue >= 0", name="ck_sale_rev_non_neg"),
        Index("ix_sales_date_product", "sale_date", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    discount_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_revenue: Mapped[float] = mapped_column(Float, nullable=False)
    gross_profit: Mapped[float] = mapped_column(Float, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="Online")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    product: Mapped[Product] = relationship(back_populates="sales")


class Forecast(Base):
    """Persisted demand forecast predictions and evaluation metrics."""

    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint("predicted_demand >= 0", name="ck_forecast_pred_non_neg"),
        Index("ix_forecasts_scope_date", "scope", "forecast_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True
    )
    scope: Mapped[str] = mapped_column(String(24), nullable=False, default="product")
    category_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    predicted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    mape: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    is_synthetic_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    model_artifact_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True
    )

    product: Mapped[Product | None] = relationship(back_populates="forecasts")


class PurchaseRecommendation(Base):
    """Generated smart reorder recommendations with mathematical explanations."""

    __tablename__ = "purchase_recommendations"
    __table_args__ = (
        CheckConstraint("recommended_order_qty >= 0", name="ck_rec_qty_non_neg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    current_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    forecasted_demand: Mapped[float] = mapped_column(Float, nullable=False)
    safety_stock: Mapped[float] = mapped_column(Float, nullable=False)
    reorder_point: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_order_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_order_cost: Mapped[float] = mapped_column(Float, nullable=False)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="NONE")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    is_synthetic_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True
    )

    product: Mapped[Product] = relationship(back_populates="recommendations")
    supplier: Mapped[Supplier] = relationship(back_populates="recommendations")
