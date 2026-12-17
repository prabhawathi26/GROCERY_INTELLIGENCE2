"""Module 5: AI Demand Forecasting, Model Evaluation & Prediction History."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.forecasting import get_forecast_history, run_demand_forecast
from src.inventory import get_categories, list_products
from src.utilities.ui_components import (
    ensure_database_ready,
    render_kpi_card,
    render_page_header,
)

if not ensure_database_ready():
    st.stop()

render_page_header(
    "AI Demand Forecasting & Model Evaluation",
    "Leakage-free chronological time-series training, baseline benchmarking, model persistence, and multi-step forecasting.",
    show_synthetic_notice=True,
)

categories = [c["name"] for c in get_categories()]
products = list_products()
skus = products["sku"].tolist() if not products.empty else []

# Forecast Configuration Bar
c1, c2, c3, c4 = st.columns([1.2, 1.8, 1, 1])
with c1:
    scope = st.selectbox("Forecast Scope", ["store", "category", "product"], format_func=lambda s: {"store": "All Store Total", "category": "By Category", "product": "Individual SKU"}[s])
with c2:
    cat_choice = "All"
    sku_choice = "All"
    if scope == "category":
        cat_choice = st.selectbox("Select Category", categories)
    elif scope == "product":
        sku_choice = st.selectbox(
            "Select SKU",
            skus,
            format_func=lambda s: f"{s} — {products.loc[products['sku'] == s, 'name'].iloc[0]}",
        )
    else:
        st.text_input("Target Scope", value="All Store Aggregate Units", disabled=True)
with c3:
    horizon = st.slider("Forecast Horizon (Days)", min_value=7, max_value=60, value=30, step=1)
with c4:
    val_days = st.slider("Validation Holdout (Days)", min_value=14, max_value=45, value=30, step=1)

run_clicked = st.button("🚀 Train, Evaluate & Generate Forecast", type="primary")

if "last_forecast_result" not in st.session_state:
    st.session_state["last_forecast_result"] = None

if run_clicked or st.session_state["last_forecast_result"] is None:
    try:
        with st.spinner("Running chronological feature engineering, baseline comparison & ML evaluation..."):
            result = run_demand_forecast(
                scope=scope,
                category=cat_choice,
                sku=sku_choice,
                horizon_days=int(horizon),
                val_days=int(val_days),
                persist_results=True,
            )
            st.session_state["last_forecast_result"] = result
    except ValueError as exc:
        st.error(str(exc))
        st.stop()

res = st.session_state["last_forecast_result"]
if res is None:
    st.stop()

if res.is_synthetic_data:
    st.warning(
        "⚠️ **Synthetic Data Provenance:** This forecast was trained on historical records containing "
        "synthetic sample data (`is_synthetic=True`). Do not use synthetic-derived predictions for "
        "live commercial procurement without importing genuine store sales."
    )

for w in res.warnings:
    st.info(w)

best_row = next(c for c in res.comparisons if c.model_name == res.best_model_name)
base_row = next(c for c in res.comparisons if c.model_name == res.baseline_model_name)

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card("Selected Best Model", res.best_model_name, f"Train: {res.train_days}d | Val: {res.val_days}d", tone="good")
with k2:
    render_kpi_card("Validation MAE", f"{best_row.mae:.2f} units", f"Baseline MAE: {base_row.mae:.2f}", tone="info")
with k3:
    render_kpi_card("Validation RMSE", f"{best_row.rmse:.2f} units", f"Baseline RMSE: {base_row.rmse:.2f}", tone="info")
with k4:
    mape_str = f"{best_row.mape:.2f}%" if best_row.mape is not None else "N/A (zeros)"
    render_kpi_card("Validation MAPE", mape_str, best_row.mape_note, tone="warn" if best_row.mape is None else "good")

st.divider()

# Forecast Trajectory Visualization
st.subheader(f"Demand History, Chronological Validation & {res.horizon_days}-Day Forecast — {res.target_label}")

hist_tail = res.historical_df.tail(120)
fig = go.Figure()
fig.add_trace(
    go.Scatter(
        x=hist_tail["date"],
        y=hist_tail["demand"],
        name="Historical Actuals",
        mode="lines",
        line=dict(color="#334155", width=2),
    )
)
fig.add_trace(
    go.Scatter(
        x=res.validation_df["date"],
        y=res.validation_df["predicted_demand"],
        name=f"Validation Fit ({res.best_model_name})",
        mode="lines",
        line=dict(color="#0284C7", width=2, dash="dot"),
    )
)
fig.add_trace(
    go.Scatter(
        x=res.forecast_df["forecast_date"],
        y=res.forecast_df["upper_bound"],
        name="90% Upper Bound",
        mode="lines",
        line=dict(width=0),
        showlegend=False,
    )
)
fig.add_trace(
    go.Scatter(
        x=res.forecast_df["forecast_date"],
        y=res.forecast_df["lower_bound"],
        name="90% Prediction Interval",
        mode="lines",
        line=dict(width=0),
        fill="tonexty",
        fillcolor="rgba(16, 185, 129, 0.18)",
    )
)
fig.add_trace(
    go.Scatter(
        x=res.forecast_df["forecast_date"],
        y=res.forecast_df["predicted_demand"],
        name="ML Forecast",
        mode="lines+markers",
        line=dict(color="#059669", width=3),
    )
)
fig.update_layout(
    height=420,
    margin=dict(l=10, r=10, t=25, b=10),
    hovermode="x unified",
    yaxis_title="Daily Demand (Units)",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
)
st.plotly_chart(fig, width="stretch")

# Model Benchmarking Table & Future Forecast Table
col_cmp, col_fc = st.columns([1.2, 1])
with col_cmp:
    st.subheader("Model Benchmark (Chronological Holdout)")
    cmp_df = pd.DataFrame(
        [
            {
                "Model": c.model_name,
                "Type": "Baseline" if c.is_baseline else "ML Model",
                "MAE": c.mae,
                "RMSE": c.rmse,
                "MAPE (%)": f"{c.mape:.2f}%" if c.mape is not None else "Omitted",
                "Notes": c.mape_note,
            }
            for c in res.comparisons
        ]
    ).sort_values("RMSE")
    st.dataframe(cmp_df, hide_index=True, width="stretch")
    if res.model_artifact_path:
        st.caption(f"Saved model bundle: `{res.model_artifact_path}`")

with col_fc:
    st.subheader(f"Next {res.horizon_days}-Day Predicted Demand")
    st.dataframe(res.forecast_df, hide_index=True, width="stretch")

st.divider()
st.subheader("Persisted Prediction History (SQLite Ledger)")
hist_fc = get_forecast_history(limit=150)
if hist_fc.empty:
    st.info("No forecast runs persisted yet.")
else:
    st.dataframe(hist_fc, hide_index=True, width="stretch")
