"""Module 4: Sales Analytics, Profit Analysis & Live POS Entry."""

from __future__ import annotations

from datetime import date

import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
import seaborn as sns
import streamlit as st

from src.analytics import (
    get_category_performance,
    get_channel_breakdown,
    get_product_performance,
    get_sales_dataframe,
    get_time_series_sales,
    record_sale_transaction,
)
from src.inventory import get_categories, list_products
from src.utilities.helpers import format_currency, format_number, safe_divide
from src.utilities.ui_components import (
    ensure_database_ready,
    render_kpi_card,
    render_page_header,
)

if not ensure_database_ready():
    st.stop()

all_sales = get_sales_dataframe()
is_synth = bool(all_sales["is_synthetic"].any()) if not all_sales.empty else False

render_page_header(
    "Sales & Revenue Analytics",
    "Analyze daily, weekly, monthly, and yearly revenue, gross profit, category mix, and growth trends.",
    show_synthetic_notice=is_synth,
)

if all_sales.empty:
    st.info("No sales transactions found yet.")
    st.stop()

min_d = all_sales["sale_date"].min().date()
max_d = all_sales["sale_date"].max().date()

# Filter bar
fc1, fc2, fc3, fc4 = st.columns(4)
with fc1:
    date_range = st.date_input("Date Window", value=(min_d, max_d), min_value=min_d, max_value=max_d)
with fc2:
    cat_opt = st.selectbox("Category", ["All"] + [c["name"] for c in get_categories()])
with fc3:
    chan_opt = st.selectbox("Sales Channel", ["All", "In-Store", "Online", "Express"])
with fc4:
    granularity = st.selectbox("Time Granularity", ["Daily", "Weekly", "Monthly", "Yearly"], index=2)

start_d, end_d = (date_range[0], date_range[1]) if isinstance(date_range, tuple) and len(date_range) == 2 else (min_d, max_d)
filtered = get_sales_dataframe(start_date=start_d, end_date=end_d, category=cat_opt, channel=chan_opt)

if filtered.empty:
    st.warning("No sales records match the selected filters.")
    st.stop()

tot_rev = float(filtered["total_revenue"].sum())
tot_prof = float(filtered["gross_profit"].sum())
tot_units = int(filtered["quantity_sold"].sum())
margin_pct = safe_divide(tot_prof, tot_rev) * 100.0

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card("Filtered Revenue", format_currency(tot_rev), f"{len(filtered):,} transactions", tone="good")
with k2:
    render_kpi_card("Estimated Gross Profit", format_currency(tot_prof), f"Margin: {margin_pct:.1f}%", tone="good")
with k3:
    render_kpi_card("Units Sold", format_number(tot_units), f"Avg basket units: {tot_units / max(len(filtered), 1):.1f}", tone="info")
with k4:
    avg_order = safe_divide(tot_rev, len(filtered))
    render_kpi_card("Avg Transaction Value", format_currency(avg_order), f"{start_d} to {end_d}", tone="info")

st.divider()

# Time-Series & Growth Visualization
ts_df = get_time_series_sales(filtered, granularity=granularity)
col_ts, col_gr = st.columns([3, 2])
with col_ts:
    st.subheader(f"{granularity} Revenue & Profit Trajectory")
    fig_ts = go.Figure()
    fig_ts.add_trace(go.Bar(x=ts_df["period"], y=ts_df["total_revenue"], name="Revenue", marker_color="#0284C7"))
    fig_ts.add_trace(go.Scatter(x=ts_df["period"], y=ts_df["gross_profit"], name="Gross Profit", mode="lines+markers", line=dict(color="#059669", width=2.5)))
    fig_ts.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10), hovermode="x unified")
    st.plotly_chart(fig_ts, width="stretch")

with col_gr:
    st.subheader(f"{granularity} Period Growth (%)")
    fig_gr = px.bar(
        ts_df,
        x="period",
        y="revenue_growth_pct",
        color=ts_df["revenue_growth_pct"] >= 0,
        color_discrete_map={True: "#10B981", False: "#EF4444"},
        labels={"revenue_growth_pct": "Growth %", "period": "Period"},
    )
    fig_gr.update_layout(height=360, showlegend=False, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_gr, width="stretch")

# Category, Channel & Seaborn Heatmap
col_cat, col_chan, col_heat = st.columns([2, 1.4, 2.2])
with col_cat:
    st.subheader("Category Revenue Share")
    cat_df = get_category_performance(filtered)
    fig_c = px.pie(cat_df, names="category", values="total_revenue", hole=0.45)
    fig_c.update_layout(height=340, margin=dict(l=5, r=5, t=20, b=5))
    st.plotly_chart(fig_c, width="stretch")

with col_chan:
    st.subheader("Channel Mix")
    ch_df = get_channel_breakdown(filtered)
    fig_ch = px.bar(ch_df, x="channel", y="total_revenue", color="channel", text_auto=".2s")
    fig_ch.update_layout(height=340, showlegend=False, margin=dict(l=5, r=5, t=20, b=5))
    st.plotly_chart(fig_ch, width="stretch")

with col_heat:
    st.subheader("Category × Weekday Units Heatmap")
    heat_src = filtered.copy()
    heat_src["weekday"] = heat_src["sale_date"].dt.day_name().str[:3]
    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    piv = heat_src.pivot_table(index="category", columns="weekday", values="quantity_sold", aggfunc="sum", fill_value=0)
    piv = piv.reindex(columns=[d for d in day_order if d in piv.columns])
    fig_mpl, ax = plt.subplots(figsize=(6.2, 3.8))
    sns.heatmap(piv, cmap="YlGnBu", annot=False, linewidths=0.4, ax=ax)
    ax.set_xlabel("")
    ax.set_ylabel("")
    plt.tight_layout()
    st.pyplot(fig_mpl)
    plt.close(fig_mpl)

st.divider()
st.subheader("Product-Wise Sales Performance")
prod_df = get_product_performance(filtered)
st.dataframe(prod_df, hide_index=True, width="stretch")

st.divider()
with st.expander("🧾 Record New Live Sale Transaction (POS Entry)"):
    prods = list_products(status="Active")
    if prods.empty:
        st.info("No active products available.")
    else:
        with st.form("pos_sale_form"):
            sc1, sc2, sc3, sc4 = st.columns(4)
            with sc1:
                sale_sku = st.selectbox("Product SKU", prods["sku"].tolist())
            with sc2:
                sale_qty = st.number_input("Quantity Sold", min_value=1, value=2, step=1)
            with sc3:
                sale_disc = st.number_input("Discount %", min_value=0.0, max_value=100.0, value=0.0, step=1.0)
            with sc4:
                sale_chan = st.selectbox("Channel", ["In-Store", "Online", "Express"])
                sale_dt = st.date_input("Sale Date", value=date.today())
            deduct_inv = st.checkbox("Deduct from On-Hand Inventory", value=True)
            if st.form_submit_button("Submit Sale", type="primary"):
                ok, msg = record_sale_transaction(
                    sku=sale_sku,
                    quantity_sold=int(sale_qty),
                    sale_date=sale_dt,
                    discount_pct=float(sale_disc),
                    channel=sale_chan,
                    deduct_inventory=deduct_inv,
                )
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
