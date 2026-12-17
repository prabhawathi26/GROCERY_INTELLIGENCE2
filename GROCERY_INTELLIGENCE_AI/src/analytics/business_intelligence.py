"""Business intelligence insights: velocity classification, seasonal patterns, and inventory risks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from src.analytics.sales_analytics import (
    get_category_performance,
    get_product_performance,
    get_sales_dataframe,
)
from src.inventory.inventory_service import get_inventory_overview
from src.utilities.helpers import safe_divide


@dataclass
class BusinessInsight:
    """Actionable BI insight card for decision makers."""

    category: str
    severity: str  # INFO, OPPORTUNITY, WARNING, CRITICAL
    title: str
    metric_label: str
    description: str
    recommended_action: str


def generate_business_insights(
    database_url: str | None = None,
) -> dict[str, Any]:
    """Produce structured fast/slow movers, seasonality, risk analysis, and narrative insights."""
    sales_df = get_sales_dataframe(database_url=database_url)
    inv_df = get_inventory_overview(database_url=database_url)

    if sales_df.empty or inv_df.empty:
        return {
            "fast_movers": pd.DataFrame(),
            "slow_movers": pd.DataFrame(),
            "category_summary": pd.DataFrame(),
            "dow_seasonality": pd.DataFrame(),
            "monthly_seasonality": pd.DataFrame(),
            "stock_risks": pd.DataFrame(),
            "excess_opportunities": pd.DataFrame(),
            "insights": [],
        }

    prod_perf = get_product_performance(sales_df)
    cat_perf = get_category_performance(sales_df)

    merged = inv_df.merge(
        prod_perf[["sku", "quantity_sold", "total_revenue", "gross_profit", "avg_daily_units"]],
        on="sku",
        how="left",
    ).fillna({"quantity_sold": 0, "total_revenue": 0.0, "gross_profit": 0.0, "avg_daily_units": 0.0})

    merged["days_of_supply"] = merged.apply(
        lambda r: round(safe_divide(r["current_stock"], max(r["avg_daily_units"], 0.1), default=999.0), 1),
        axis=1,
    )

    # Fast vs slow movers based on velocity quantiles
    q75 = float(merged["avg_daily_units"].quantile(0.75))
    q25 = float(merged["avg_daily_units"].quantile(0.25))

    fast_movers = merged[merged["avg_daily_units"] >= q75].sort_values(
        "avg_daily_units", ascending=False
    )
    slow_movers = merged[merged["avg_daily_units"] <= q25].sort_values(
        "avg_daily_units", ascending=True
    )

    # Shortage risk: active products where days_of_supply <= lead_time_days + 2
    stock_risks = merged[
        (merged["status"] != "Discontinued")
        & (merged["days_of_supply"] <= (merged["lead_time_days"] + 3))
    ].sort_values("days_of_supply", ascending=True)

    # Excess stock opportunities: current_stock > max_stock_level OR (> 45 days supply for slow movers)
    excess_opps = merged[
        (merged["current_stock"] > merged["max_stock_level"])
        | ((merged["days_of_supply"] > 35) & (merged["current_stock"] > merged["reorder_level"]))
    ].sort_values("cost_valuation", ascending=False)

    # Seasonality patterns: Day-of-Week & Month
    sales_copy = sales_df.copy()
    sales_copy["day_name"] = sales_copy["sale_date"].dt.day_name()
    sales_copy["day_num"] = sales_copy["sale_date"].dt.day_of_week
    dow_df = (
        sales_copy.groupby(["day_num", "day_name"], as_index=False)
        .agg(
            avg_daily_revenue=("total_revenue", "sum"),
            total_units=("quantity_sold", "sum"),
        )
        .sort_values("day_num")
    )
    n_weeks = max(sales_copy["sale_date"].dt.isocalendar().week.nunique(), 1)
    dow_df["avg_daily_revenue"] = (dow_df["avg_daily_revenue"] / n_weeks).round(2)

    sales_copy["month_num"] = sales_copy["sale_date"].dt.month
    sales_copy["month_name"] = sales_copy["sale_date"].dt.strftime("%b")
    monthly_df = (
        sales_copy.groupby(["month_num", "month_name"], as_index=False)
        .agg(
            total_revenue=("total_revenue", "sum"),
            total_units=("quantity_sold", "sum"),
            gross_profit=("gross_profit", "sum"),
        )
        .sort_values("month_num")
    )
    monthly_df["total_revenue"] = monthly_df["total_revenue"].round(2)

    # Generate narrative BusinessInsight cards
    insights: list[BusinessInsight] = []

    if not cat_perf.empty:
        top_cat = cat_perf.iloc[0]
        insights.append(
            BusinessInsight(
                category="Revenue Leader",
                severity="INFO",
                title=f"Top Revenue Category: {top_cat['category']}",
                metric_label=f"${top_cat['total_revenue']:,.2f} ({top_cat['revenue_share_pct']:.1f}% share)",
                description=(
                    f"{top_cat['category']} generated {top_cat['quantity_sold']:,} units sold "
                    f"with a {top_cat['margin_pct']:.1f}% gross margin."
                ),
                recommended_action="Protect shelf availability and prioritize supplier SLAs for top SKUs in this category.",
            )
        )

    if not stock_risks.empty:
        top_risk = stock_risks.iloc[0]
        insights.append(
            BusinessInsight(
                category="Stockout Risk",
                severity="CRITICAL",
                title=f"{len(stock_risks)} SKU(s) Threatened Within Lead Time",
                metric_label=f"Highest risk: {top_risk['sku']} ({top_risk['days_of_supply']}d supply)",
                description=(
                    f"{top_risk['name']} has {int(top_risk['current_stock'])} units on hand vs "
                    f"{top_risk['avg_daily_units']:.1f}/day velocity and a {int(top_risk['lead_time_days'])}-day supplier lead time."
                ),
                recommended_action="Trigger immediate purchase orders via Smart Reorder Recommendations.",
            )
        )

    if not excess_opps.empty:
        tied_capital = float(excess_opps["cost_valuation"].sum())
        insights.append(
            BusinessInsight(
                category="Working Capital",
                severity="WARNING",
                title=f"Excess Stock Holding ${tied_capital:,.2f} Cost Capital",
                metric_label=f"{len(excess_opps)} overstocked SKU(s)",
                description=(
                    "Overstocked items increase storage costs and spoilage exposure, especially for perishables."
                ),
                recommended_action="Run targeted weekend bundle promotions or temporary 10-15% markdowns on overstocked SKUs.",
            )
        )

    if not dow_df.empty:
        peak_day = dow_df.sort_values("avg_daily_revenue", ascending=False).iloc[0]
        low_day = dow_df.sort_values("avg_daily_revenue", ascending=True).iloc[0]
        lift_pct = safe_divide(
            peak_day["avg_daily_revenue"] - low_day["avg_daily_revenue"],
            low_day["avg_daily_revenue"],
        ) * 100.0
        insights.append(
            BusinessInsight(
                category="Demand Seasonality",
                severity="OPPORTUNITY",
                title=f"Peak Demand on {peak_day['day_name']} (+{lift_pct:.0f}% vs {low_day['day_name']})",
                metric_label=f"${peak_day['avg_daily_revenue']:,.2f} avg {peak_day['day_name']} sales",
                description=(
                    f"Store throughput peaks on {peak_day['day_name']} and troughs on {low_day['day_name']}."
                ),
                recommended_action=f"Schedule fresh produce and dairy deliveries 24-48 hours before {peak_day['day_name']}.",
            )
        )

    return {
        "fast_movers": fast_movers,
        "slow_movers": slow_movers,
        "category_summary": cat_perf,
        "dow_seasonality": dow_df,
        "monthly_seasonality": monthly_df,
        "stock_risks": stock_risks,
        "excess_opportunities": excess_opps,
        "insights": insights,
    }
