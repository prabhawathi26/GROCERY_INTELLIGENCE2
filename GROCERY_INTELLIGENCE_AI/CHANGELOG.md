# Changelog

All notable changes to **GROCERY INTELLIGENCE AI** will be documented in this file.

## [1.0.0] - 2026-12-16

### Added
- **Normalized Database Layer (`src/database/`)**: 8 SQLAlchemy ORM tables (`categories`, `suppliers`, `products`, `inventory`, `stock_movements`, `sales`, `forecasts`, `purchase_recommendations`) with SQLite `PRAGMA foreign_keys=ON`, WAL mode, and integrity checks.
- **Product & Inventory Governance (`src/inventory/`)**: Full SKU CRUD with deletion safeguards, stock-in/out/adjustment workflows, min/reorder/max thresholds, inventory valuation, ledger discrepancy checks, and prioritized stock risk alerts.
- **Sales Analytics & Business Intelligence (`src/analytics/`)**: Daily/weekly/monthly/yearly revenue & profit trends, category/product/channel scorecards, live POS sale deduction, fast/slow mover classification, and weekday/monthly seasonality analysis.
- **Leakage-Free ML Demand Forecasting (`src/forecasting/`)**: Chronological train/validation split benchmarking Ridge Regression, Random Forest, and Gradient Boosting against Seasonal Naive (Lag-7) and 7-Day Moving Average baselines with MAE, RMSE, mathematically guarded MAPE, Joblib model persistence, and SQLite forecast history.
- **Smart Reorder Optimization (`src/recommendations/`)**: Explainable Safety Stock, Reorder Point (ROP), and perishability-capped Wilson EOQ purchase recommendations with approval workflow.
- **Data Validation & IO (`src/validation/`, `src/utilities/io_handler.py`)**: Strict CSV/Excel import validation, CSV/multi-sheet XLSX exports, and online SQLite backups.
- **Enterprise Multipage Streamlit Dashboard (`app.py`, `pages/`)**: 7-page SaaS UI with custom styling (`assets/styles.css`) and explicit synthetic data provenance banners.
- **Testing & Documentation**: Automated `pytest` suite (`tests/`), technical architecture docs (`docs/`), and 29-section PDF Project Report (`scripts/generate_pdf_report.py`).
