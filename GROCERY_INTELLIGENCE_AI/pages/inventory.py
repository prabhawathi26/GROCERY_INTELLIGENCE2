"""Module 3 & 6: Inventory Control, Stock Movements, Valuation & Discrepancy Checks."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from src.inventory import (
    adjust_stock,
    detect_stock_discrepancies,
    get_inventory_overview,
    get_stock_movements,
    record_stock_in,
    record_stock_out,
    update_stock_thresholds,
)
from src.utilities.helpers import format_currency, format_number
from src.utilities.ui_components import (
    ensure_database_ready,
    render_kpi_card,
    render_page_header,
)

if not ensure_database_ready():
    st.stop()

render_page_header(
    "Inventory Control & Stock Ledger",
    "Track on-hand levels, execute stock-in/out/adjustments, monitor valuation, and audit discrepancies.",
    show_synthetic_notice=False,
)

inv_df = get_inventory_overview()
if inv_df.empty:
    st.info("No inventory records found.")
    st.stop()

# Valuation & Status KPIs
total_cost_val = float(inv_df["cost_valuation"].sum())
total_retail_val = float(inv_df["retail_valuation"].sum())
total_units = int(inv_df["current_stock"].sum())
oos_cnt = int((inv_df["stock_status"] == "Out of Stock").sum())

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card("Total Units On Hand", format_number(total_units), f"Across {len(inv_df)} SKUs", tone="info")
with k2:
    render_kpi_card("Inventory Cost Valuation", format_currency(total_cost_val), "At weighted purchase cost", tone="info")
with k3:
    render_kpi_card("Inventory Retail Valuation", format_currency(total_retail_val), f"Unrealized Margin: {format_currency(total_retail_val - total_cost_val)}", tone="good")
with k4:
    render_kpi_card("Out-of-Stock Items", format_number(oos_cnt), "Requires immediate replenishment", tone="crit" if oos_cnt > 0 else "good")

st.divider()

col_tbl, col_chart = st.columns([3, 2])
with col_tbl:
    st.subheader("Current Inventory Snapshot")
    status_opt = st.multiselect(
        "Filter by Stock Status",
        options=["Out of Stock", "Critical Low", "Low Stock", "Healthy", "Excess Stock"],
        default=[],
    )
    view_df = inv_df if not status_opt else inv_df[inv_df["stock_status"].isin(status_opt)]
    st.dataframe(
        view_df[
            [
                "sku",
                "name",
                "category",
                "current_stock",
                "min_stock_level",
                "reorder_level",
                "max_stock_level",
                "cost_valuation",
                "stock_status",
            ]
        ],
        hide_index=True,
        width="stretch",
    )

with col_chart:
    st.subheader("Stock Health Distribution")
    counts_df = inv_df["stock_status"].value_counts().reset_index()
    counts_df.columns = ["stock_status", "sku_count"]
    color_map = {
        "Healthy": "#10B981",
        "Low Stock": "#F59E0B",
        "Critical Low": "#EA580C",
        "Out of Stock": "#DC2626",
        "Excess Stock": "#0284C7",
    }
    fig = px.pie(
        counts_df,
        names="stock_status",
        values="sku_count",
        hole=0.48,
        color="stock_status",
        color_discrete_map=color_map,
    )
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, width="stretch")

st.divider()
skus = inv_df["sku"].tolist()
tab_in, tab_out, tab_adj, tab_thr, tab_hist, tab_disc = st.tabs(
    [
        "📥 Stock In",
        "📤 Stock Out / Spoilage",
        "⚖️ Cycle Adjustment",
        "🎚️ Thresholds",
        "📜 Movement Ledger",
        "🔍 Discrepancy Check",
    ]
)

with tab_in:
    with st.form("stock_in_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            sku_in = st.selectbox("SKU", skus, key="in_sku")
            mtype_in = st.selectbox("Movement Type", ["STOCK_IN", "RETURN"])
        with c2:
            qty_in = st.number_input("Quantity Received", min_value=1, value=25, step=1)
            ref_in = st.text_input("Reference / PO #", placeholder="PO-2026-041")
        with c3:
            reason_in = st.text_input("Reason", value="Supplier delivery received")
        if st.form_submit_button("Record Stock In", type="primary"):
            ok, msg, _ = record_stock_in(sku_in, int(qty_in), reference_no=ref_in, reason=reason_in, movement_type=mtype_in)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

with tab_out:
    with st.form("stock_out_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            sku_out = st.selectbox("SKU", skus, key="out_sku")
            mtype_out = st.selectbox("Movement Type", ["STOCK_OUT", "SALE", "SPOILAGE"])
        with c2:
            qty_out = st.number_input("Quantity Deducted", min_value=1, value=5, step=1)
            ref_out = st.text_input("Reference #", placeholder="DISP-104")
        with c3:
            reason_out = st.text_input("Reason", value="Order fulfillment / shrinkage")
        if st.form_submit_button("Record Stock Out", type="primary"):
            ok, msg, _ = record_stock_out(sku_out, int(qty_out), reference_no=ref_out, reason=reason_out, movement_type=mtype_out)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

with tab_adj:
    with st.form("stock_adj_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            sku_adj = st.selectbox("SKU", skus, key="adj_sku")
        with c2:
            curr_val = int(inv_df.loc[inv_df["sku"] == sku_adj, "current_stock"].iloc[0])
            new_lvl = st.number_input("Verified Physical Count", min_value=0, value=curr_val, step=1)
        with c3:
            reason_adj = st.text_input("Adjustment Reason", value="Physical cycle count reconciliation")
        if st.form_submit_button("Apply Stock Adjustment", type="primary"):
            ok, msg, _ = adjust_stock(sku_adj, int(new_lvl), reason=reason_adj)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

with tab_thr:
    with st.form("thresholds_form"):
        sku_thr = st.selectbox("Select SKU", skus, key="thr_sku")
        row_t = inv_df.loc[inv_df["sku"] == sku_thr].iloc[0]
        tc1, tc2, tc3, tc4 = st.columns(4)
        with tc1:
            t_min = st.number_input("Min Stock", min_value=0, value=int(row_t["min_stock_level"]))
        with tc2:
            t_reord = st.number_input("Reorder Level", min_value=0, value=int(row_t["reorder_level"]))
        with tc3:
            t_max = st.number_input("Max Stock", min_value=1, value=int(row_t["max_stock_level"]))
        with tc4:
            t_loc = st.text_input("Warehouse Bin", value=str(row_t["warehouse_location"]))
        if st.form_submit_button("Update Thresholds", type="primary"):
            ok, msg = update_stock_thresholds(sku_thr, int(t_min), int(t_reord), int(t_max), t_loc)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

with tab_hist:
    filter_sku = st.selectbox("Filter Ledger by SKU", ["All"] + skus)
    mov_df = get_stock_movements(sku=None if filter_sku == "All" else filter_sku, limit=250)
    if mov_df.empty:
        st.info("No stock movements recorded yet.")
    else:
        st.dataframe(mov_df, hide_index=True, width="stretch")

with tab_disc:
    st.markdown("Validates that on-hand `Inventory.current_stock` reconciles with the cumulative `StockMovement` audit ledger and threshold constraints.")
    disc_df = detect_stock_discrepancies()
    if disc_df.empty:
        st.success("Zero stock discrepancies or threshold misalignments detected across all SKUs.")
    else:
        st.warning(f"Detected {len(disc_df)} discrepancy item(s):")
        st.dataframe(disc_df, hide_index=True, width="stretch")
