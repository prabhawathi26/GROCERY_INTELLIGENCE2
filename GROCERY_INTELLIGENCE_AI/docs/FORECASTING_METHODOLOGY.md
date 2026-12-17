# Forecasting & Optimization Methodology

## 1. Time-Series Preprocessing & Leakage Prevention

1. **Continuous Calendar Alignment (`prepare_daily_demand_series`)**: Daily sales are aggregated by `sale_date` and reindexed onto an unbroken daily calendar. Missing operational days are explicitly zero-filled so lag features always correspond to exact calendar offsets (`t-1`, `t-7`, `t-14`, `t-28`).
2. **Strictly Causal Features (`_add_lag_and_rolling_features`)**:
   - Deterministic calendar features: `t_idx`, `day_of_week`, `is_weekend`, `day_of_month`, `week_of_year`, `month`, and cyclical encodings (`dow_sin`, `dow_cos`, `doy_sin`, `doy_cos`).
   - Lagged & shifted rolling features: `lag_1`, `lag_7`, `lag_14`, `lag_28`, `roll_mean_7`, `roll_std_7`, `roll_mean_14`, `roll_mean_28` (computed strictly on `demand.shift(1)` so current-day target values never leak into features).
3. **Chronological Holdout Split**: The last `val_days` (default 30 days, minimum 14 days) are held out chronologically *after* the training window. Random train/test splitting is strictly prohibited.
4. **Recursive Multi-Step Forecasting (`_recursive_forecast`)**: Future predictions for day `t+k` feed iteratively into lag and rolling windows for `t+k+1`, accompanied by 90% prediction intervals (`1.645 * residual_std * sqrt(1 + 0.04*(step-1))`).

## 2. Baseline Benchmarking & Metrics

Every ML candidate (**Ridge Regression**, **Random Forest**, **Gradient Boosting**) is benchmarked on the identical chronological validation window against two baselines:
- **Baseline 1: Seasonal Naive (Lag-7)**
- **Baseline 2: 7-Day Moving Average**

Reported metrics:
- **MAE** (Mean Absolute Error)
- **RMSE** (Root Mean Squared Error — primary model selection criterion)
- **MAPE** (Mean Absolute Percentage Error): Computed **only** when every validation actual exceeds zero (`y_true > 0`). When zero-demand days exist, MAPE is explicitly omitted and documented to avoid division-by-zero distortion.

## 3. Inventory Optimization Mathematics (`src/recommendations/reorder_engine.py`)

For each active SKU:
- **Safety Stock**: `SS = max(Z * sigma_daily * sqrt(lead_time_days), 0.5 * effective_daily_demand)` (default `Z = 1.65` for 95% service level).
- **Dynamic Reorder Point**: `ROP = (effective_daily_demand * lead_time_days) + SS`.
- **Wilson Economic Order Quantity**: `EOQ = sqrt((2 * annual_demand * ordering_cost) / (unit_cost * holding_cost_rate))`.
- **Perishability & Capacity Guards**: Recommended order quantities are bounded by `max_stock_level - current_stock` and, for perishable items, by expected consumption across `shelf_life_days - 1` (while still covering immediate lead-time shortfalls).
