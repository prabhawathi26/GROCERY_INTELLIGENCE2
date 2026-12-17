"""Module 1 & 8: Executive Business Intelligence Dashboard."""

from __future__ import annotations

import html

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    compute_executive_kpis,
    generate_business_insights,
    get_category_performance,
    get_product_performance,
    get_sales_dataframe,
    get_time_series_sales,
)
from src.inventory import get_inventory_alerts
from src.utilities.helpers import format_currency, format_number
from src.utilities.ui_components import (
    ensure_database_ready,
    render_kpi_card,
    render_page_header,
)

if not ensure_database_ready():
    st.stop()

kpis = compute_executive_kpis()
render_page_header(
    "Executive Intelligence Dashboard",
    "Real-time overview of inventory health, sales velocity, category margins, and operational risks.",
    show_synthetic_notice=kpis["contains_synthetic_data"],
)

# Row 1: Commercial & Inventory Valuation KPIs
c1, c2, c3, c4 = st.columns(4)
with c1:
    render_kpi_card(
        "Total Products",
        format_number(kpis["total_products"]),
        f"{kpis['active_products']} Active SKUs",
        tone="info",
    )
with c2:
    render_kpi_card(
        "Inventory Cost Value",
        format_currency(kpis["total_inventory_cost_value"]),
        f"Retail Value: {format_currency(kpis['total_inventory_retail_value'])}",
        tone="info",
    )
with c3:
    render_kpi_card(
        "Total Sales Revenue",
        format_currency(kpis["total_sales_revenue"]),
        f"Gross Profit: {format_currency(kpis['total_gross_profit'])} ({kpis['profit_margin_pct']:.1f}%)",
        tone="good",
    )
with c4:
    render_kpi_card(
        "Total Units Sold",
        format_number(kpis["total_units_sold"]),
        f"On-Hand Stock: {format_number(kpis['total_units_in_stock'])} units",
        tone="good",
    )

st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

# Row 2: Stock Risk & Efficiency KPIs
r1, r2, r3, r4 = st.columns(4)
with r1:
    render_kpi_card(
        "Low-Stock SKUs",
        format_number(kpis["low_stock_products"]),
        "At or below reorder threshold",
        tone="warn" if kpis["low_stock_products"] > 0 else "good",
    )
with r2:
    render_kpi_card(
        "Out-of-Stock SKUs",
        format_number(kpis["out_of_stock_products"]),
        "Immediate lost-sales exposure",
        tone="crit" if kpis["out_of_stock_products"] > 0 else "good",
    )
with r3:
    render_kpi_card(
        "Excess-Stock SKUs",
        format_number(kpis["excess_stock_products"]),
        "Above maximum warehouse capacity",
        tone="warn" if kpis["excess_stock_products"] > 0 else "good",
    )
with r4:
    render_kpi_card(
        "Inventory Turnover",
        f"{kpis['inventory_turnover']:.1f}x",
        "Annualized COGS / Inventory Cost",
        tone="info",
    )

st.divider()

sales_df = get_sales_dataframe()
if sales_df.empty:
    st.info("No sales transactions available yet. Record sales or import historical data.")
    st.stop()

# Sales Performance & Monthly Revenue Trends
col_left, col_right = st.columns([3, 2])
with col_left:
    st.subheader("Sales & Monthly Revenue Trends")
    granularity = st.radio(
        "Trend Granularity",
        ["Monthly", "Weekly", "Daily"],
        horizontal=True,
        key="dash_trend_gran",
    )
    ts_df = get_time_series_sales(sales_df, granularity=granularity)
    fig_trend = go.Figure()
    fig_trend.add_trace(
        go.Scatter(
            x=ts_df["period"],
            y=ts_df["total_revenue"],
            name="Revenue ($)",
            mode="lines+markers",
            line=dict(color="#0284C7", width=2.5),
            fill="tozeroy",
            fillcolor="rgba(2, 132, 199, 0.08)",
        )
    )
    fig_trend.add_trace(
        go.Scatter(
            x=ts_df["period"],
            y=ts_df["gross_profit"],
            name="Gross Profit ($)",
            mode="lines+markers",
            line=dict(color="#059669", width=2.2),
        )
    )
    fig_trend.update_layout(
        height=360,
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        yaxis_title="Amount ($)",
        hovermode="x unified",
    )
    st.plotly_chart(fig_trend, width="stretch")

with col_right:
    st.subheader("Category-Wise Performance")
    cat_df = get_category_performance(sales_df)
    fig_cat = px.bar(
        cat_df,
        x="total_revenue",
        y="category",
        orientation="h",
        color="margin_pct",
        color_continuous_scale="Tealgrn",
        text=cat_df["total_revenue"].apply(lambda v: f"${v:,.0f}"),
        labels={
            "total_revenue": "Total Revenue ($)",
            "category": "Category",
            "margin_pct": "Margin %",
        },
    )
    fig_cat.update_layout(
        height=400,
        margin=dict(l=10, r=10, t=20, b=10),
        yaxis=dict(categoryorder="total ascending"),
    )
    st.plotly_chart(fig_cat, width="stretch")

st.divider()

# Best-Selling vs Slow-Moving Products
prod_perf = get_product_performance(sales_df)
col_best, col_slow = st.columns(2)
with col_best:
    st.subheader("Top 8 Best-Selling Products")
    best_df = prod_perf.head(8)[
        ["sku", "product_name", "category", "quantity_sold", "total_revenue", "margin_pct"]
    ]
    st.dataframe(best_df, hide_index=True, width="stretch")

with col_slow:
    st.subheader("Bottom 8 Slow-Moving Products")
    slow_df = (
        prod_perf.sort_values("quantity_sold", ascending=True)
        .head(8)[["sku", "product_name", "category", "quantity_sold", "avg_daily_units", "total_revenue"]]
    )
    st.dataframe(slow_df, hide_index=True, width="stretch")

st.divider()

# Actionable Business Intelligence & Priority Alerts
bi = generate_business_insights()
alerts = get_inventory_alerts()

col_ins, col_al = st.columns(2)
with col_ins:
    st.subheader("AI & Business Intelligence Insights")
    for ins in bi["insights"]:
        badge_cls = {
            "CRITICAL": "gi-badge-critical",
            "WARNING": "gi-badge-high",
            "OPPORTUNITY": "gi-badge-medium",
            "INFO": "gi-badge-info",
        }.get(ins.severity, "gi-badge-info")
        st.markdown(
            f"""
            <div class="gi-insight-card">
                <span class="gi-badge {badge_cls}">{html.escape(ins.severity)} • {html.escape(ins.category)}</span>
                <div style="font-weight:700;margin-top:0.35rem;color:#0F172A;">{html.escape(ins.title)}</div>
                <div style="font-size:0.84rem;color:#0284C7;font-weight:600;">{html.escape(ins.metric_label)}</div>
                <div style="font-size:0.86rem;color:#475569;margin-top:0.25rem;">{html.escape(ins.description)}</div>
                <div style="font-size:0.82rem;color:#065F46;margin-top:0.35rem;"><strong>Action:</strong> {html.escape(ins.recommended_action)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

with col_al:
    st.subheader(f"Active Stock Risk Alerts ({len(alerts)})")
    if not alerts:
        st.success("All products are currently within healthy stock thresholds.")
    else:
        for alert in alerts[:6]:
            if alert.severity == "CRITICAL":
                st.error(alert.message)
            elif alert.severity == "HIGH":
                st.warning(alert.message)
            else:
                st.info(alert.message)
        if len(alerts) > 6:
            st.caption(f"Showing top 6 of {len(alerts)} alerts. See 'Smart Reorder & Alerts' for full list.")
