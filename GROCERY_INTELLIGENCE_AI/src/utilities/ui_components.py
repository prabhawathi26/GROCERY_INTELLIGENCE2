"""Shared Streamlit UI rendering helpers for consistent enterprise look & feel."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from config.settings import get_settings
from src.database.init_db import init_database, is_database_populated


def apply_enterprise_theme() -> None:
    """Inject custom enterprise SaaS CSS into the current Streamlit page."""
    css_path: Path = get_settings().assets_dir / "styles.css"
    if css_path.exists():
        css = css_path.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def ensure_database_ready() -> bool:
    """Ensure SQLite tables exist and prompt/seed if database is empty."""
    init_database()
    if is_database_populated():
        return True

    st.warning(
        "The database is currently empty. Initialize it with the synthetic sample grocery "
        "dataset (36 SKUs, 8 categories, 365 days of sales) or import your own CSV/Excel files "
        "in the Reports & Data page."
    )
    if st.button("Initialize Synthetic Sample Dataset", type="primary"):
        from scripts.generate_sample_data import seed_database_with_synthetic_data

        with st.spinner("Generating synthetic grocery data and seeding SQLite database..."):
            summary = seed_database_with_synthetic_data(reset_existing=True)
        st.success(f"Database seeded successfully: {summary}")
        st.rerun()
    return False


def render_page_header(
    title: str,
    subtitle: str,
    show_synthetic_notice: bool = True,
) -> None:
    """Render the consistent top hero header and optional synthetic provenance banner."""
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    st.markdown(
        f"""
        <div class="gi-header">
            <h1>{safe_title}</h1>
            <p>{safe_sub}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if show_synthetic_notice:
        st.markdown(
            """
            <div class="gi-synth-banner">
                <strong>Data Provenance Notice:</strong> Preloaded sample records and forecasts derived
                from them are <strong>synthetic demonstration data</strong> generated for analytics
                testing. Imported CSV/Excel or live manual records are tagged separately.
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    tone: str = "info",
) -> None:
    """Render a crisp KPI metric card with semantic top accent border."""
    tone_cls = {
        "good": "gi-kpi-good",
        "info": "gi-kpi-info",
        "warn": "gi-kpi-warn",
        "crit": "gi-kpi-crit",
    }.get(tone, "gi-kpi-info")

    st.markdown(
        f"""
        <div class="gi-kpi-card {tone_cls}">
            <div class="gi-kpi-label">{html.escape(label)}</div>
            <div class="gi-kpi-value">{html.escape(value)}</div>
            <div class="gi-kpi-sub">{html.escape(subtext)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
