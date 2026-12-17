# Database Design — GROCERY INTELLIGENCE AI

## Normalized Relational Schema (8 Tables)

All tables reside in SQLite (or any SQLAlchemy-compatible RDBMS configured via `DATABASE_URL`) with `PRAGMA foreign_keys=ON` enforced on every connection.

| Table | Primary Key | Foreign Keys | Key Constraints & Indexes |
|---|---|---|---|
| `categories` | `id` | — | Unique `name`, `target_margin_pct` |
| `suppliers` | `id` | — | Unique `name`, `lead_time_days >= 1`, `0.0 <= reliability_score <= 1.0` |
| `products` | `id` | `category_id -> categories.id (RESTRICT)`, `supplier_id -> suppliers.id (RESTRICT)` | Unique `sku`, `cost_price >= 0`, `selling_price > 0`, `shelf_life_days > 0` |
| `inventory` | `id` | `product_id -> products.id (CASCADE, UNIQUE)` | 1-to-1 with `products`; `current_stock >= 0`, `min_stock_level >= 0`, `reorder_level >= 0`, `max_stock_level > 0` |
| `stock_movements` | `id` | `product_id -> products.id (CASCADE)` | `previous_stock >= 0`, `new_stock >= 0`, index `(product_id, created_at)` |
| `sales` | `id` | `product_id -> products.id (CASCADE)` | `quantity_sold > 0`, `unit_price >= 0`, `0 <= discount_pct <= 100`, `total_revenue >= 0`, index `(sale_date, product_id)`, `is_synthetic` boolean |
| `forecasts` | `id` | `product_id -> products.id (CASCADE, NULLABLE)` | `predicted_demand >= 0`, index `(scope, forecast_date)`, `is_synthetic_data` boolean |
| `purchase_recommendations` | `id` | `product_id -> products.id (CASCADE)`, `supplier_id -> suppliers.id (RESTRICT)` | `recommended_order_qty >= 0`, `urgency`, `status`, `is_synthetic_data` boolean |

## Integrity & Governance Features

- **Ledger Reconciliation (`detect_stock_discrepancies`)**: Verifies that `Inventory.current_stock` matches the sum of `StockMovement.quantity_change` for every SKU, and validates `min_stock_level <= reorder_level`.
- **Online Backups (`create_database_backup`)**: Uses SQLite's native `Connection.backup()` API so backups remain transactionally consistent even while the dashboard is open.
- **Database Integrity (`check_database_integrity`)**: Executes `PRAGMA integrity_check` and `PRAGMA foreign_key_check` on demand from the UI and test suite.
