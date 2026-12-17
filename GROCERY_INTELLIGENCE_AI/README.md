# GROCERY INTELLIGENCE AI

**AI-Powered E-Grocery Inventory Intelligence & Sales Forecasting System**

[![Python](https://img.shields.io/badge/Python-3.11%20--%203.14-blue.svg)](#python-compatibility)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.68-FF4B4B.svg)](#application-execution)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-orange.svg)](#database-architecture)
[![Tests](https://img.shields.io/badge/Pytest-Automated%20Suite-green.svg)](#testing)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Project Overview

**GROCERY INTELLIGENCE AI** is an enterprise-grade grocery inventory analytics, sales intelligence, machine learning demand forecasting, and procurement optimization platform. Built with a clean modular architecture in Python, SQLAlchemy/SQLite, Scikit-Learn, Plotly/Seaborn, and Streamlit, it bridges historical POS transactions with forward-looking replenishment decisions.

> **Data Provenance Notice:** All preloaded sample products, inventory balances, and 365-day sales histories are **synthetic demonstration datasets** (`is_synthetic=True`, `data_source='synthetic'`). They are explicitly labeled across the database, UI banners, and PDF report and must not be mistaken for genuine commercial store records.

---

## Problem Statement & Objectives

Grocery operators face high inventory velocity, narrow margins, and perishable spoilage risk. Static reorder spreadsheets fail to capture day-of-week demand surges, supplier lead times, or forecast uncertainty.

**Key Objectives:**
1. Centralize products, suppliers, stock movements, sales, forecasts, and purchase recommendations in a normalized relational database.
2. Provide real-time executive KPIs, multi-granularity sales & profit analytics, and automated stock risk alerts.
3. Deliver **leakage-free chronological ML demand forecasting** benchmarked honestly against Seasonal Naive and Moving Average baselines.
4. Translate forecasts into **explainable reorder quantities** using Safety Stock, Reorder Point (ROP), Wilson EOQ, and shelf-life constraints.

---

## Key Features (10 Integrated Modules)

| Module | Capabilities | Code Location |
|---|---|---|
| **1. Executive Dashboard** | Total products, cost/retail valuation, revenue, profit, units sold, low/OOS/excess counts, inventory turnover, best/slow sellers, trends | `pages/dashboard.py` |
| **2. Product Management** | Add/edit/search/filter products, SKU normalization, margin tracking, safeguarded deletion | `pages/products.py`, `src/inventory/product_service.py` |
| **3. Inventory Management** | Stock-in/out/cycle adjustments, min/reorder/max levels, valuation, movement audit log, discrepancy check | `pages/inventory.py`, `src/inventory/inventory_service.py` |
| **4. Sales Analytics** | Daily/Weekly/Monthly/Yearly trends, period growth %, category/product/channel mix, weekday heatmap, live POS entry | `pages/sales.py`, `src/analytics/sales_analytics.py` |
| **5. AI Demand Forecasting** | Chronological split, causal lag/rolling features, Ridge/RF/GBR vs. baselines, MAE/RMSE/MAPE, Joblib & DB persistence | `pages/forecasting.py`, `src/forecasting/forecaster.py` |
| **6. Intelligent Stock Alerts** | Out-of-stock, Critical-low, Low-stock, and Excess-inventory risk scoring & warnings | `src/inventory/inventory_service.py` |
| **7. Smart Reorder Engine** | Lead-time demand, Safety Stock (`Z * sigma * sqrt(L)`), ROP, Wilson EOQ, shelf-life caps, PO status workflow | `pages/recommendations.py`, `src/recommendations/reorder_engine.py` |
| **8. Business Intelligence** | Fast/slow movers, days of supply, shortage threats, tied-up capital, weekday/monthly seasonality | `src/analytics/business_intelligence.py` |
| **9. Data Import & Export** | Validated CSV/Excel uploads, CSV & multi-sheet `.xlsx` exports, online SQLite backups, PDF report download | `pages/reports.py`, `src/utilities/io_handler.py` |
| **10. Database Management** | 8 normalized SQLAlchemy tables, `PRAGMA foreign_keys=ON`, WAL mode, integrity & foreign-key checks | `src/database/` |

---

## Python Compatibility

- Verified and tested on **Python 3.14.3 (64-bit Windows)** using prebuilt wheels (`pandas 3.1.2`, `numpy 2.5.5`, `scikit-learn 1.10.0`, `streamlit 1.68.0`, `sqlalchemy 2.1.10`, `plotly 7.2.0`, `matplotlib 3.11.2`, `seaborn 0.13.2`, `pytest 9.2.0`, `reportlab 5.1.3`).
- Compatible with **Python 3.11 – 3.14**.

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Navigate into extracted project folder
cd GROCERY_INTELLIGENCE_AI

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Initialize database & synthetic sample dataset (36 SKUs, 365 days)
python scripts/generate_sample_data.py

# 5. Run automated pytest verification
pytest tests -v

# 6. Launch the Streamlit application
streamlit run app.py
```

For detailed troubleshooting (including Windows Store `python.exe` stub issues), see [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md).

---

## Project Structure

```text
GROCERY_INTELLIGENCE_AI/
├── app.py                          # Main Streamlit multipage entry point
├── pages/                          # 7 modular UI pages
│   ├── dashboard.py
│   ├── products.py
│   ├── inventory.py
│   ├── sales.py
│   ├── forecasting.py
│   ├── recommendations.py
│   └── reports.py
├── src/
│   ├── database/                   # SQLAlchemy ORM models, engine, init & integrity checks
│   ├── analytics/                  # Sales aggregations, KPIs, and BI insights
│   ├── forecasting/                # Leakage-free ML demand forecasting & evaluation
│   ├── inventory/                  # Product CRUD, stock operations, alerts & audit checks
│   ├── recommendations/            # Safety stock, ROP, EOQ & explainable reorders
│   ├── validation/                 # Payload & CSV/Excel DataFrame validators
│   └── utilities/                  # Logging, helpers, IO/backup handlers, UI components
├── config/                         # Environment-driven Settings dataclass
├── data/
│   ├── sample/                     # Synthetic CSV datasets (clearly labeled)
│   └── processed/                  # Runtime SQLite database & backups
├── models/                         # Saved Joblib forecasting model bundles
├── reports/                        # Generated PDF Project Report & analytical charts
├── assets/                         # Custom SaaS CSS theme
├── scripts/                        # Synthetic data seeder & PDF report generator
├── tests/                          # Pytest suite (DB, CRUD, inventory, ML, IO, UI smoke)
├── docs/                           # Architecture, DB design, ML methodology & install docs
├── requirements.txt
├── .env.example
├── .gitignore
├── LICENSE
├── CONTRIBUTING.md
└── CHANGELOG.md
```

---

## Documentation & Reports

- **Technical Architecture**: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Database Schema Design**: [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md)
- **Forecasting & Optimization Methodology**: [docs/FORECASTING_METHODOLOGY.md](docs/FORECASTING_METHODOLOGY.md)
- **Installation & Troubleshooting**: [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md)
- **Full 29-Section Enterprise PDF Report**: `reports/GROCERY_INTELLIGENCE_AI_Project_Report.pdf` (regenerable via `python scripts/generate_pdf_report.py`)

---

## Limitations & Future Enhancements

- **Synthetic Preloaded Data**: Sample datasets simulate realistic grocery seasonality and velocity but should be replaced with genuine POS data via CSV/Excel import before commercial use.
- **Single-Node SQLite Default**: Default persistence uses SQLite WAL mode; multi-branch concurrent deployments can switch `DATABASE_URL` in `.env` to PostgreSQL.
- **Exogenous Features**: Future iterations can incorporate promotional calendars, holiday flags, weather APIs, and multi-warehouse stock transfers.
