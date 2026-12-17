# System Architecture — GROCERY INTELLIGENCE AI

## Architectural Principles

GROCERY INTELLIGENCE AI follows a **layered, separation-of-concerns architecture** so business rules, database transactions, machine learning pipelines, and UI rendering remain decoupled and independently testable:

1. **Configuration Layer (`config/`)**
   - `config/settings.py` loads environment variables via `python-dotenv` into an immutable `Settings` dataclass (`get_settings()`).
   - Zero secrets are hardcoded; database URLs, forecasting horizons, and service-level Z-scores are externally configurable.

2. **Persistence Layer (`src/database/`)**
   - `models.py` defines 8 normalized SQLAlchemy 2.x ORM models with explicit primary keys, foreign keys, check constraints, and composite indexes.
   - `connection.py` enforces `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` on every SQLite connection and provides transactional `get_session()` context managers plus `check_database_integrity()`.
   - `init_db.py` handles schema creation and table row summaries.

3. **Validation & Utility Layer (`src/validation/`, `src/utilities/`)**
   - `validators.py` centralizes single-record and tabular DataFrame validation (required columns, missing values, duplicate SKUs/transactions, numeric/date parsing, price/stock bounds).
   - `io_handler.py` manages CSV/Excel ingestion, CSV/multi-sheet XLSX exports, and online SQLite backups via `sqlite3.Connection.backup()`.
   - `logger.py`, `helpers.py`, and `ui_components.py` provide structured logging, safe division/formatting, and shared Streamlit SaaS styling.

4. **Domain & Intelligence Layers (`src/inventory/`, `src/analytics/`, `src/forecasting/`, `src/recommendations/`)**
   - `product_service.py`: Catalog search, filtering, CRUD, and deletion safeguards (blocking accidental deletion of SKUs with sales/stock history unless explicitly forced).
   - `inventory_service.py`: Stock-in, stock-out (with negative-stock guard), cycle adjustments, audit ledger queries, ledger-vs-stock discrepancy checks, and prioritized risk alerts.
   - `sales_analytics.py` & `business_intelligence.py`: Executive KPIs, daily/weekly/monthly/yearly aggregations, live POS deduction, fast/slow movers, and seasonal patterns.
   - `forecaster.py`: Leakage-free chronological training, baseline comparison, recursive multi-step forecasting, Joblib persistence (`models/`), and DB forecast history.
   - `reorder_engine.py`: Explainable Safety Stock, Dynamic Reorder Point (ROP), and perishability-bounded Wilson EOQ engine.

5. **Presentation Layer (`app.py`, `pages/`, `assets/`)**
   - `app.py` configures `st.navigation` across 7 modular Streamlit pages (`pages/dashboard.py`, `pages/forecasting.py`, `pages/recommendations.py`, `pages/products.py`, `pages/inventory.py`, `pages/sales.py`, `pages/reports.py`).
