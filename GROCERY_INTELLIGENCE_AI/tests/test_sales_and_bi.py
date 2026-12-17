"""Tests for sales analytics, live sale deduction, KPIs, and BI insights."""

from __future__ import annotations

from datetime import date

from src.analytics import (
    compute_executive_kpis,
    generate_business_insights,
    get_category_performance,
    get_product_performance,
    get_sales_dataframe,
    get_time_series_sales,
    record_sale_transaction,
)
from src.inventory import get_inventory_overview


def test_executive_kpis_and_aggregations(isolated_db_url: str) -> None:
    kpis = compute_executive_kpis(database_url=isolated_db_url)
    assert kpis["total_products"] == 36
    assert kpis["total_sales_revenue"] > 0
    assert kpis["total_gross_profit"] > 0
    assert kpis["out_of_stock_products"] == 3
    assert kpis["contains_synthetic_data"] is True

    sales_df = get_sales_dataframe(database_url=isolated_db_url)
    for gran in ("Daily", "Weekly", "Monthly", "Yearly"):
        ts = get_time_series_sales(sales_df, granularity=gran)
        assert not ts.empty
        assert {"period", "total_revenue", "gross_profit", "revenue_growth_pct"}.issubset(ts.columns)

    cat_df = get_category_performance(sales_df)
    assert len(cat_df) == 8
    assert abs(cat_df["revenue_share_pct"].sum() - 100.0) < 0.2

    prod_df = get_product_performance(sales_df)
    assert len(prod_df) == 36


def test_live_sale_deducts_inventory_and_bi_insights(isolated_db_url: str) -> None:
    inv_before = get_inventory_overview(database_url=isolated_db_url)
    stock_before = int(inv_before.loc[inv_before["sku"] == "PROD-2001", "current_stock"].iloc[0])

    ok, msg = record_sale_transaction(
        sku="PROD-2001",
        quantity_sold=3,
        sale_date=date.today(),
        discount_pct=10.0,
        channel="Online",
        deduct_inventory=True,
        database_url=isolated_db_url,
    )
    assert ok is True
    assert "PROD-2001" in msg

    inv_after = get_inventory_overview(database_url=isolated_db_url)
    stock_after = int(inv_after.loc[inv_after["sku"] == "PROD-2001", "current_stock"].iloc[0])
    assert stock_after == stock_before - 3

    # Out-of-stock SKU sale should be blocked when deduct_inventory=True
    ok_oos, err_oos = record_sale_transaction(
        sku="PROD-1004",
        quantity_sold=1,
        deduct_inventory=True,
        database_url=isolated_db_url,
    )
    assert ok_oos is False
    assert "Insufficient stock" in err_oos

    bi = generate_business_insights(database_url=isolated_db_url)
    assert not bi["fast_movers"].empty
    assert not bi["slow_movers"].empty
    assert not bi["dow_seasonality"].empty
    assert len(bi["insights"]) >= 3
