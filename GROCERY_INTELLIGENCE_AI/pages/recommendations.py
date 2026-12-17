"""Module 6 & 7: Intelligent Stock Alerts & Explainable Smart Reorder Recommendations."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.inventory import get_inventory_alerts
from src.recommendations import (
    generate_reorder_recommendations,
    get_saved_recommendations,
    update_recommendation_status,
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
    "Smart Reorder Engine & Stock Alerts",
    "Optimization-driven purchase recommendations using forecasted demand, supplier lead times, safety stock, and EOQ.",
    show_synthetic_notice=True,
)

# Optimization Parameter Controls
p1, p2, p3 = st.columns([1.2, 1.4, 1.4])
with p1:
    review_days = st.slider("Review Cycle Horizon (Days)", min_value=7, max_value=30, value=14)
with p2:
    service_opt = st.selectbox(
        "Target Service Level (Z-Score)",
        options=[(1.28, "90% Service Level (Z=1.28)"), (1.65, "95% Service Level (Z=1.65)"), (2.33, "99% Service Level (Z=2.33)")],
        index=1,
        format_func=lambda x: x[1],
    )
with p3:
    st.markdown("<div style='height:1.6rem;'></div>", unsafe_allow_html=True)
    refresh_btn = st.button("⚡ Compute & Save Reorder Plan", type="primary")

if "latest_recs" not in st.session_state or refresh_btn:
    with st.spinner("Calculating dynamic reorder points, safety stocks, and EOQ recommendations..."):
        recs = generate_reorder_recommendations(
            review_horizon_days=int(review_days),
            service_level_z=float(service_opt[0]),
            persist_to_db=refresh_btn,
        )
        st.session_state["latest_recs"] = recs
        if refresh_btn:
            st.success("Computed and persisted actionable purchase recommendations to the database.")

recs = st.session_state["latest_recs"]
alerts = get_inventory_alerts()

actionable = [r for r in recs if r.recommended_order_qty > 0]
crit_cnt = sum(1 for r in actionable if r.urgency == "CRITICAL")
total_order_units = sum(r.recommended_order_qty for r in actionable)
total_order_cost = sum(r.estimated_order_cost for r in actionable)

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card("SKUs Needing Reorder", format_number(len(actionable)), f"{crit_cnt} CRITICAL priority", tone="crit" if crit_cnt > 0 else "good")
with k2:
    render_kpi_card("Recommended Order Units", format_number(total_order_units), f"Across {len(actionable)} purchase lines", tone="info")
with k3:
    render_kpi_card("Estimated Procurement Spend", format_currency(total_order_cost), "At current supplier cost", tone="warn")
with k4:
    render_kpi_card("Active Stock Alerts", format_number(len(alerts)), "Includes OOS, Low & Excess", tone="warn" if alerts else "good")

st.divider()

tab_rec, tab_alert, tab_po = st.tabs(
    ["📋 Smart Reorder Recommendations", "🚨 Stock Risk Alerts", "✅ Saved Purchase Workflow"]
)

with tab_rec:
    urg_filter = st.multiselect(
        "Filter Urgency",
        ["CRITICAL", "HIGH", "MEDIUM", "NONE"],
        default=["CRITICAL", "HIGH", "MEDIUM"],
    )
    filtered_recs = [r for r in recs if r.urgency in urg_filter] if urg_filter else recs

    if not filtered_recs:
        st.success("No products currently require reordering under the selected filter.")
    else:
        rec_df = pd.DataFrame(
            [
                {
                    "Urgency": r.urgency,
                    "SKU": r.sku,
                    "Product": r.product_name,
                    "Supplier": r.supplier_name,
                    "Lead Time (d)": r.lead_time_days,
                    "Current Stock": r.current_stock,
                    "Daily Demand": r.forecast_daily_demand,
                    "Days Supply": r.days_of_supply,
                    "Safety Stock": r.safety_stock,
                    "Reorder Point": r.reorder_point,
                    "Order Qty": r.recommended_order_qty,
                    "Est. Cost ($)": r.estimated_order_cost,
                }
                for r in filtered_recs
            ]
        )
        st.dataframe(rec_df, hide_index=True, width="stretch")

        st.subheader("Mathematical Explanations by SKU")
        for r in filtered_recs[:15]:
            with st.expander(f"[{r.urgency}] {r.sku} — {r.product_name} | Recommend: {r.recommended_order_qty} units (${r.estimated_order_cost:,.2f})"):
                st.write(r.explanation)

with tab_alert:
    if not alerts:
        st.success("All inventory items are operating within healthy bounds.")
    else:
        alert_df = pd.DataFrame(
            [
                {
                    "Severity": a.severity,
                    "Alert Type": a.alert_type,
                    "Risk Score": a.risk_score,
                    "SKU": a.sku,
                    "Product": a.product_name,
                    "Category": a.category,
                    "Current Stock": a.current_stock,
                    "Min": a.min_stock_level,
                    "Reorder": a.reorder_level,
                    "Max": a.max_stock_level,
                    "Message": a.message,
                }
                for a in alerts
            ]
        )
        st.dataframe(alert_df, hide_index=True, width="stretch")

with tab_po:
    saved_df = get_saved_recommendations(limit=100)
    if saved_df.empty:
        st.info("Click 'Compute & Save Reorder Plan' above to persist purchase recommendations.")
    else:
        st.dataframe(
            saved_df[
                [
                    "id",
                    "created_at",
                    "sku",
                    "product_name",
                    "supplier",
                    "recommended_order_qty",
                    "estimated_order_cost",
                    "urgency",
                    "status",
                ]
            ],
            hide_index=True,
            width="stretch",
        )
        st.markdown("#### Update Recommendation Status")
        u1, u2, u3 = st.columns([1.5, 1.5, 1])
        with u1:
            rec_id = st.selectbox("Recommendation ID", saved_df["id"].tolist())
        with u2:
            new_st = st.selectbox("New Status", ["APPROVED", "ORDERED", "DISMISSED", "PENDING"])
        with u3:
            st.markdown("<div style='height:1.6rem;'></div>", unsafe_allow_html=True)
            if st.button("Update Status"):
                ok, msg = update_recommendation_status(int(rec_id), new_st)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
