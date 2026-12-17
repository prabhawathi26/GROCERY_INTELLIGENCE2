"""Module 2: Product Catalog & SKU Management."""

from __future__ import annotations

import streamlit as st

from src.inventory import (
    create_product,
    delete_product,
    get_categories,
    get_product_by_sku,
    get_suppliers,
    list_products,
    update_product,
)
from src.utilities.ui_components import ensure_database_ready, render_page_header

if not ensure_database_ready():
    st.stop()

render_page_header(
    "Product Catalog & SKU Management",
    "Search, filter, create, update, and safely retire grocery SKUs with pricing & supplier governance.",
    show_synthetic_notice=False,
)

categories = get_categories()
suppliers = get_suppliers()
cat_names = ["All"] + [c["name"] for c in categories]
supp_names = ["All"] + [s["name"] for s in suppliers]

# Search & Filter Controls
f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
with f1:
    search_q = st.text_input("Search by SKU, Product Name, Category, or Supplier", placeholder="e.g. PROD-1001 or Avocado")
with f2:
    cat_filter = st.selectbox("Category", cat_names)
with f3:
    status_filter = st.selectbox("Status", ["All", "Active", "Seasonal", "Discontinued"])
with f4:
    supp_filter = st.selectbox("Supplier", supp_names)

products_df = list_products(
    search=search_q,
    category_name=cat_filter,
    status=status_filter,
    supplier_name=supp_filter,
)

st.caption(f"Showing **{len(products_df)}** product(s)")
if products_df.empty:
    st.info("No products match the current filter criteria.")
else:
    display_cols = [
        "sku",
        "name",
        "category",
        "supplier",
        "unit_of_measure",
        "cost_price",
        "selling_price",
        "margin_pct",
        "current_stock",
        "status",
        "data_source",
    ]
    st.dataframe(products_df[display_cols], hide_index=True, width="stretch")

st.divider()
tab_add, tab_edit, tab_del = st.tabs(["➕ Add New Product", "✏️ Edit Product", "🛡️ Delete / Retire Product"])

with tab_add:
    with st.form("add_product_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            new_sku = st.text_input("SKU *", placeholder="PROD-9001")
            new_name = st.text_input("Product Name *", placeholder="Organic Oat Milk (1L)")
            cat_choice = st.selectbox("Category *", options=categories, format_func=lambda c: c["name"])
            supp_choice = st.selectbox("Supplier *", options=suppliers, format_func=lambda s: f"{s['name']} ({s['lead_time_days']}d lead)")
        with c2:
            uom = st.text_input("Unit of Measure", value="Unit")
            cost_price = st.number_input("Cost Price ($)", min_value=0.0, value=2.00, step=0.10)
            selling_price = st.number_input("Selling Price ($)", min_value=0.01, value=3.99, step=0.10)
            status_val = st.selectbox("Status", ["Active", "Seasonal", "Discontinued"])
        with c3:
            init_stock = st.number_input("Initial Stock", min_value=0, value=50, step=1)
            min_s = st.number_input("Min Stock Level", min_value=0, value=15, step=1)
            reord_s = st.number_input("Reorder Level", min_value=0, value=30, step=1)
            max_s = st.number_input("Max Stock Level", min_value=1, value=200, step=5)
            is_perish = st.checkbox("Perishable Item", value=False)
            shelf_days = st.number_input("Shelf Life (Days)", min_value=1, value=14, step=1) if is_perish else None

        submitted = st.form_submit_button("Create Product", type="primary")
        if submitted:
            ok, msgs, _pid = create_product(
                {
                    "sku": new_sku,
                    "name": new_name,
                    "category_id": cat_choice["id"],
                    "supplier_id": supp_choice["id"],
                    "unit_of_measure": uom,
                    "cost_price": cost_price,
                    "selling_price": selling_price,
                    "current_stock": int(init_stock),
                    "min_stock_level": int(min_s),
                    "reorder_level": int(reord_s),
                    "max_stock_level": int(max_s),
                    "is_perishable": is_perish,
                    "shelf_life_days": shelf_days,
                    "status": status_val,
                    "data_source": "manual",
                }
            )
            if ok:
                st.success(f"Product '{new_sku.strip().upper()}' created successfully.")
                for w in msgs:
                    st.warning(w)
                st.rerun()
            else:
                for err in msgs:
                    st.error(err)

with tab_edit:
    all_prods = list_products()
    if all_prods.empty:
        st.info("No products available to edit.")
    else:
        edit_sku = st.selectbox(
            "Select SKU to Edit",
            options=all_prods["sku"].tolist(),
            format_func=lambda s: f"{s} — {all_prods.loc[all_prods['sku'] == s, 'name'].iloc[0]}",
        )
        prod_detail = get_product_by_sku(edit_sku)
        if prod_detail:
            with st.form("edit_product_form"):
                ec1, ec2 = st.columns(2)
                with ec1:
                    upd_name = st.text_input("Product Name", value=prod_detail["name"])
                    cat_idx = next((i for i, c in enumerate(categories) if c["id"] == prod_detail["category_id"]), 0)
                    upd_cat = st.selectbox("Category", options=categories, index=cat_idx, format_func=lambda c: c["name"])
                    supp_idx = next((i for i, s in enumerate(suppliers) if s["id"] == prod_detail["supplier_id"]), 0)
                    upd_supp = st.selectbox("Supplier", options=suppliers, index=supp_idx, format_func=lambda s: s["name"])
                with ec2:
                    upd_cost = st.number_input("Cost Price ($)", min_value=0.0, value=float(prod_detail["cost_price"]), step=0.10)
                    upd_sell = st.number_input("Selling Price ($)", min_value=0.01, value=float(prod_detail["selling_price"]), step=0.10)
                    upd_status = st.selectbox(
                        "Status",
                        ["Active", "Seasonal", "Discontinued"],
                        index=["Active", "Seasonal", "Discontinued"].index(prod_detail["status"]),
                    )
                    upd_uom = st.text_input("Unit of Measure", value=prod_detail["unit_of_measure"])

                if st.form_submit_button("Save Changes", type="primary"):
                    ok, msgs = update_product(
                        edit_sku,
                        {
                            "name": upd_name,
                            "category_id": upd_cat["id"],
                            "supplier_id": upd_supp["id"],
                            "cost_price": upd_cost,
                            "selling_price": upd_sell,
                            "status": upd_status,
                            "unit_of_measure": upd_uom,
                        },
                    )
                    if ok:
                        st.success(f"Updated {edit_sku} successfully.")
                        for w in msgs:
                            st.warning(w)
                        st.rerun()
                    else:
                        for err in msgs:
                            st.error(err)

with tab_del:
    all_prods = list_products()
    if all_prods.empty:
        st.info("No products available.")
    else:
        del_sku = st.selectbox(
            "Select SKU to Retire or Delete",
            options=all_prods["sku"].tolist(),
            key="del_sku_select",
        )
        st.info(
            "Safeguard Policy: Products with active stock or historical sales cannot be hard-deleted "
            "by default so financial audit trails remain intact. Retire them as 'Discontinued' or "
            "explicitly check forced removal."
        )
        c_ret, c_del = st.columns(2)
        with c_ret:
            if st.button("Mark as Discontinued (Recommended)"):
                ok, msgs = update_product(del_sku, {"status": "Discontinued"})
                if ok:
                    st.success(f"{del_sku} marked as Discontinued.")
                    st.rerun()
                else:
                    st.error("; ".join(msgs))
        with c_del:
            force_confirm = st.checkbox("Force delete including linked sales & movement history", value=False)
            if st.button("Delete Product", type="secondary"):
                ok, msg = delete_product(del_sku, force=force_confirm)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.warning(msg)
