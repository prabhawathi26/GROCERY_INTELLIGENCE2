"""Module 9 & 10: Data Import, Export, Backups & Database Governance."""

from __future__ import annotations

import streamlit as st

from config.settings import get_settings
from src.analytics import get_sales_dataframe
from src.database import check_database_integrity, get_database_summary
from src.forecasting import get_forecast_history
from src.inventory import get_inventory_overview, list_products
from src.recommendations import get_saved_recommendations
from src.utilities.io_handler import (
    create_database_backup,
    dataframe_to_csv_bytes,
    dataframe_to_excel_bytes,
    import_inventory_dataframe,
    import_products_dataframe,
    import_sales_dataframe,
    load_tabular_file,
)
from src.utilities.ui_components import ensure_database_ready, render_page_header

if not ensure_database_ready():
    st.stop()

settings = get_settings()

render_page_header(
    "Data Import, Export & Database Management",
    "Validate and ingest CSV/Excel data, export multi-sheet workbooks, verify SQLite integrity, and create safe backups.",
    show_synthetic_notice=False,
)

tab_imp, tab_exp, tab_db = st.tabs(
    ["📤 Import CSV / Excel", "📥 Export Data & PDF Report", "🗄️ Database Health & Backup"]
)

with tab_imp:
    st.subheader("Validated Bulk Import")
    import_type = st.radio("Target Dataset", ["Products Catalog", "Inventory Snapshot", "Sales History"], horizontal=True)
    uploaded = st.file_uploader("Upload CSV or Excel (.xlsx)", type=["csv", "xlsx", "xls"])

    if uploaded is not None:
        try:
            raw_df = load_tabular_file(uploaded, uploaded.name)
            st.write(f"Previewing `{uploaded.name}` ({len(raw_df)} rows):")
            st.dataframe(raw_df.head(15), hide_index=True, width="stretch")

            if st.button("Validate & Import into Database", type="primary"):
                if import_type == "Products Catalog":
                    res, stats = import_products_dataframe(raw_df)
                elif import_type == "Inventory Snapshot":
                    res, stats = import_inventory_dataframe(raw_df)
                else:
                    res, stats = import_sales_dataframe(raw_df)

                if res.is_valid:
                    st.success(f"Import succeeded: {stats}")
                    for w in res.warnings[:10]:
                        st.warning(w)
                else:
                    st.error("Validation failed; no database records were modified.")
                    for err in res.errors:
                        st.error(err)
        except Exception as exc:
            st.error(f"Could not process file: {exc}")

with tab_exp:
    st.subheader("Export Datasets (CSV & Excel)")
    prod_df = list_products()
    inv_df = get_inventory_overview()
    sales_df = get_sales_dataframe()
    fc_df = get_forecast_history(limit=500)
    rec_df = get_saved_recommendations(limit=500)

    e1, e2, e3 = st.columns(3)
    with e1:
        st.download_button(
            "Download Products (CSV)",
            data=dataframe_to_csv_bytes(prod_df),
            file_name="grocery_products_export.csv",
            mime="text/csv",
        )
    with e2:
        st.download_button(
            "Download Inventory Snapshot (CSV)",
            data=dataframe_to_csv_bytes(inv_df),
            file_name="grocery_inventory_export.csv",
            mime="text/csv",
        )
    with e3:
        st.download_button(
            "Download Sales History (CSV)",
            data=dataframe_to_csv_bytes(sales_df),
            file_name="grocery_sales_export.csv",
            mime="text/csv",
        )

    st.markdown("#### Full Enterprise Excel Workbook")
    excel_bytes = dataframe_to_excel_bytes(
        {
            "Products": prod_df,
            "Inventory": inv_df,
            "Sales_Recent_5000": sales_df.tail(5000),
            "Forecasts": fc_df,
            "Recommendations": rec_df,
        }
    )
    st.download_button(
        "📊 Download Complete Excel Report (.xlsx)",
        data=excel_bytes,
        file_name="Grocery_Intelligence_Enterprise_Export.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

    st.divider()
    st.subheader("Executive PDF Project Report")
    pdf_path = settings.reports_dir / "GROCERY_INTELLIGENCE_AI_Project_Report.pdf"
    if pdf_path.exists():
        st.download_button(
            "📄 Download Project PDF Report",
            data=pdf_path.read_bytes(),
            file_name=pdf_path.name,
            mime="application/pdf",
        )
    else:
        st.info("PDF report has not been generated yet. Run `python scripts/generate_pdf_report.py`.")

with tab_db:
    st.subheader("Database Table Row Counts & Integrity")
    summary = get_database_summary()
    integrity = check_database_integrity()

    c_sum, c_int = st.columns(2)
    with c_sum:
        st.json(summary)
    with c_int:
        if integrity["integrity_ok"] and integrity["foreign_keys_ok"]:
            st.success("SQLite PRAGMA integrity_check = ok | Foreign-key violations = 0")
        else:
            st.error(f"Database integrity issue detected: {integrity}")

    st.divider()
    b1, b2 = st.columns(2)
    with b1:
        if st.button("💾 Create SQLite Database Backup", type="primary"):
            try:
                backup_file = create_database_backup()
                st.success(f"Backup saved to `{backup_file}`")
            except Exception as exc:
                st.error(f"Backup failed: {exc}")

    with b2:
        confirm_reseed = st.checkbox("Confirm reset & re-seed synthetic sample database", value=False)
        if st.button("🔄 Reset & Re-seed Synthetic Sample Data", disabled=not confirm_reseed):
            from scripts.generate_sample_data import seed_database_with_synthetic_data

            with st.spinner("Re-seeding synthetic dataset..."):
                res_counts = seed_database_with_synthetic_data(reset_existing=True)
            st.success(f"Re-seeded synthetic data: {res_counts}")
            st.rerun()
