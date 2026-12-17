"""Main Streamlit multipage application entry point for GROCERY INTELLIGENCE AI."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings
from src.database.init_db import get_database_summary, init_database, is_database_populated
from src.utilities.ui_components import apply_enterprise_theme

st.set_page_config(
    page_title="Grocery Intelligence AI",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_enterprise_theme()
init_database()
settings = get_settings()

with st.sidebar:
    st.markdown(
        """
        <div class="gi-sidebar-brand">
            <div style="font-size:1.1rem;font-weight:800;color:#0F172A;">🛒 GROCERY INTELLIGENCE AI</div>
            <div style="font-size:0.78rem;color:#64748B;">Enterprise Inventory & Demand Platform</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

pages = {
    "Intelligence & Analytics": [
        st.Page("pages/dashboard.py", title="Executive Dashboard", icon="📊", url_path="dashboard", default=True),
        st.Page("pages/forecasting.py", title="AI Demand Forecasting", icon="🤖", url_path="forecasting"),
        st.Page("pages/recommendations.py", title="Smart Reorder & Alerts", icon="🔔", url_path="recommendations"),
    ],
    "Inventory & Commercial": [
        st.Page("pages/products.py", title="Product Catalog", icon="🏷️", url_path="products"),
        st.Page("pages/inventory.py", title="Inventory Control", icon="📦", url_path="inventory"),
        st.Page("pages/sales.py", title="Sales Analytics", icon="💳", url_path="sales"),
    ],
    "Data & Governance": [
        st.Page("pages/reports.py", title="Import, Export & DB", icon="🗂️", url_path="reports"),
    ],
}

pg = st.navigation(pages)

with st.sidebar:
    st.divider()
    if is_database_populated():
        counts = get_database_summary()
        st.caption(
            f"DB Ready • {counts['products']} SKUs • {counts['sales']:,} Sales • v{settings.app_version}"
        )
    else:
        st.caption(f"DB Empty • v{settings.app_version}")

pg.run()
