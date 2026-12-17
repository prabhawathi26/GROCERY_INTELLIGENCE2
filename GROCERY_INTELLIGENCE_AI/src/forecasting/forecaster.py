"""Time-series preprocessing, leakage-free ML forecasting, baseline comparison, and persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from config.settings import get_settings
from src.analytics.sales_analytics import get_sales_dataframe
from src.database.connection import get_session
from src.database.models import Forecast, Product
from src.utilities.helpers import sanitize_filename
from src.utilities.logger import get_logger

logger = get_logger(__name__)

FEATURE_COLUMNS = [
    "t_idx",
    "day_of_week",
    "is_weekend",
    "day_of_month",
    "week_of_year",
    "month",
    "dow_sin",
    "dow_cos",
    "doy_sin",
    "doy_cos",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "roll_mean_7",
    "roll_std_7",
    "roll_mean_14",
    "roll_mean_28",
]


@dataclass
class ModelComparisonRow:
    """Validation metrics for one candidate forecasting model."""

    model_name: str
    mae: float
    rmse: float
    mape: float | None
    mape_note: str
    is_baseline: bool = False


@dataclass
class ForecastRunResult:
    """Complete outcome of a training, evaluation, and forecasting run."""

    scope: str
    target_label: str
    best_model_name: str
    baseline_model_name: str
    horizon_days: int
    train_days: int
    val_days: int
    is_synthetic_data: bool
    model_artifact_path: Path | None
    comparisons: list[ModelComparisonRow] = field(default_factory=list)
    historical_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    validation_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    forecast_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    warnings: list[str] = field(default_factory=list)


def compute_regression_metrics(
    y_true: np.ndarray | pd.Series,
    y_pred: np.ndarray | pd.Series,
) -> tuple[float, float, float | None, str]:
    """Compute MAE, RMSE, and mathematically valid MAPE.

    MAPE is returned as ``None`` when any actual value is zero (since division
    by zero makes classical MAPE undefined).
    """
    yt = np.asarray(y_true, dtype=float)
    yp = np.maximum(np.asarray(y_pred, dtype=float), 0.0)

    mae = float(mean_absolute_error(yt, yp))
    rmse = float(root_mean_squared_error(yt, yp))

    zero_count = int(np.sum(yt <= 0.0))
    if zero_count > 0:
        return (
            round(mae, 3),
            round(rmse, 3),
            None,
            f"MAPE omitted ({zero_count} zero-demand day(s) in validation window)",
        )

    mape = float(np.mean(np.abs((yt - yp) / yt)) * 100.0)
    return round(mae, 3), round(rmse, 3), round(mape, 2), "Valid (all validation actuals > 0)"


def prepare_daily_demand_series(
    sales_df: pd.DataFrame,
    scope: str = "store",
    category: str = "All",
    sku: str = "All",
) -> tuple[pd.DataFrame, bool, list[str]]:
    """Aggregate transactional sales into a continuous daily demand series.

    Handles missing calendar days cleanly (filling missing operational days with 0)
    and preserves synthetic-data provenance.
    """
    notes: list[str] = []
    if sales_df.empty:
        return pd.DataFrame(columns=["date", "demand"]), False, ["No sales data available."]

    filtered = sales_df.copy()
    if scope == "category" and category != "All":
        filtered = filtered[filtered["category"] == category]
    elif scope == "product" and sku != "All":
        filtered = filtered[filtered["sku"] == sku]

    if filtered.empty:
        return pd.DataFrame(columns=["date", "demand"]), False, ["No sales matched the selected scope."]

    is_synth = bool(filtered["is_synthetic"].any())

    daily = (
        filtered.groupby("sale_date", as_index=False)
        .agg(demand=("quantity_sold", "sum"))
        .rename(columns={"sale_date": "date"})
    )
    daily["date"] = pd.to_datetime(daily["date"])

    full_idx = pd.date_range(start=daily["date"].min(), end=daily["date"].max(), freq="D")
    missing_days = len(full_idx) - len(daily)
    if missing_days > 0:
        notes.append(f"Filled {missing_days} missing calendar day(s) with 0 demand.")

    continuous = (
        daily.set_index("date")
        .reindex(full_idx, fill_value=0.0)
        .rename_axis("date")
        .reset_index()
    )
    continuous["demand"] = continuous["demand"].astype(float)
    return continuous, is_synth, notes


def build_calendar_features(dates: pd.Series, start_date: pd.Timestamp) -> pd.DataFrame:
    """Create deterministic calendar and cyclical features for given timestamps."""
    dt = pd.to_datetime(dates)
    dow = dt.dt.day_of_week
    doy = dt.dt.day_of_year
    return pd.DataFrame(
        {
            "t_idx": (dt - start_date).dt.days.astype(float),
            "day_of_week": dow.astype(float),
            "is_weekend": (dow >= 4).astype(float),
            "day_of_month": dt.dt.day.astype(float),
            "week_of_year": dt.dt.isocalendar().week.astype(float),
            "month": dt.dt.month.astype(float),
            "dow_sin": np.sin(2 * np.pi * dow / 7.0),
            "dow_cos": np.cos(2 * np.pi * dow / 7.0),
            "doy_sin": np.sin(2 * np.pi * doy / 365.25),
            "doy_cos": np.cos(2 * np.pi * doy / 365.25),
        },
        index=dt.index,
    )


def _add_lag_and_rolling_features(series_df: pd.DataFrame, start_date: pd.Timestamp) -> pd.DataFrame:
    """Engineer strictly causal lag and rolling statistics (shifted by >= 1 day)."""
    df = series_df.sort_values("date").reset_index(drop=True).copy()
    cal = build_calendar_features(df["date"], start_date)
    for col in cal.columns:
        df[col] = cal[col].values

    shifted = df["demand"].shift(1)
    df["lag_1"] = shifted
    df["lag_7"] = df["demand"].shift(7)
    df["lag_14"] = df["demand"].shift(14)
    df["lag_28"] = df["demand"].shift(28)
    df["roll_mean_7"] = shifted.rolling(window=7, min_periods=1).mean()
    df["roll_std_7"] = shifted.rolling(window=7, min_periods=1).std().fillna(0.0)
    df["roll_mean_14"] = shifted.rolling(window=14, min_periods=1).mean()
    df["roll_mean_28"] = shifted.rolling(window=28, min_periods=1).mean()
    return df


def _recursive_forecast(
    model: Any,
    history_df: pd.DataFrame,
    horizon_days: int,
    start_date: pd.Timestamp,
    residual_std: float,
) -> pd.DataFrame:
    """Generate iterative multi-step ahead forecasts using only past & predicted values."""
    hist_dates = list(pd.to_datetime(history_df["date"]))
    hist_vals = list(history_df["demand"].astype(float))
    last_date = hist_dates[-1]

    future_rows: list[dict[str, Any]] = []
    for step in range(1, horizon_days + 1):
        target_date = last_date + pd.Timedelta(days=step)
        n = len(hist_vals)
        lag_1 = hist_vals[-1]
        lag_7 = hist_vals[-7] if n >= 7 else float(np.mean(hist_vals))
        lag_14 = hist_vals[-14] if n >= 14 else float(np.mean(hist_vals))
        lag_28 = hist_vals[-28] if n >= 28 else float(np.mean(hist_vals))

        w7 = hist_vals[-7:]
        w14 = hist_vals[-14:]
        w28 = hist_vals[-28:]

        cal = build_calendar_features(pd.Series([target_date]), start_date).iloc[0]
        feat_row = {
            "t_idx": float(cal["t_idx"]),
            "day_of_week": float(cal["day_of_week"]),
            "is_weekend": float(cal["is_weekend"]),
            "day_of_month": float(cal["day_of_month"]),
            "week_of_year": float(cal["week_of_year"]),
            "month": float(cal["month"]),
            "dow_sin": float(cal["dow_sin"]),
            "dow_cos": float(cal["dow_cos"]),
            "doy_sin": float(cal["doy_sin"]),
            "doy_cos": float(cal["doy_cos"]),
            "lag_1": lag_1,
            "lag_7": lag_7,
            "lag_14": lag_14,
            "lag_28": lag_28,
            "roll_mean_7": float(np.mean(w7)),
            "roll_std_7": float(np.std(w7, ddof=0)),
            "roll_mean_14": float(np.mean(w14)),
            "roll_mean_28": float(np.mean(w28)),
        }
        x_step = pd.DataFrame([feat_row], columns=FEATURE_COLUMNS)
        pred = max(float(model.predict(x_step)[0]), 0.0)

        # Widen uncertainty interval modestly with forecast horizon
        margin = 1.645 * residual_std * np.sqrt(1.0 + 0.04 * (step - 1))
        future_rows.append(
            {
                "forecast_date": target_date.date(),
                "predicted_demand": round(pred, 2),
                "lower_bound": round(max(pred - margin, 0.0), 2),
                "upper_bound": round(pred + margin, 2),
            }
        )
        hist_vals.append(pred)

    return pd.DataFrame(future_rows)


def _seasonal_naive_forecast(
    history_df: pd.DataFrame,
    horizon_days: int,
    residual_std: float,
) -> pd.DataFrame:
    """Fallback/baseline seasonal naive forecast repeating last 7 days."""
    hist_vals = list(history_df["demand"].astype(float))
    last_date = pd.to_datetime(history_df["date"].iloc[-1])
    rows: list[dict[str, Any]] = []
    for step in range(1, horizon_days + 1):
        target_date = last_date + pd.Timedelta(days=step)
        idx = -7 + ((step - 1) % 7)
        pred = hist_vals[idx] if abs(idx) <= len(hist_vals) else float(np.mean(hist_vals[-7:]))
        pred = max(float(pred), 0.0)
        margin = 1.645 * residual_std
        rows.append(
            {
                "forecast_date": target_date.date(),
                "predicted_demand": round(pred, 2),
                "lower_bound": round(max(pred - margin, 0.0), 2),
                "upper_bound": round(pred + margin, 2),
            }
        )
    return pd.DataFrame(rows)


def run_demand_forecast(
    scope: str = "store",
    category: str = "All",
    sku: str = "All",
    horizon_days: int = 30,
    val_days: int = 30,
    persist_results: bool = True,
    database_url: str | None = None,
) -> ForecastRunResult:
    """Train & evaluate ML models chronologically, compare against baselines, and forecast demand."""
    settings = get_settings()
    sales_df = get_sales_dataframe(database_url=database_url)
    daily_df, is_synth, prep_notes = prepare_daily_demand_series(
        sales_df, scope=scope, category=category, sku=sku
    )

    target_label = (
        "All Store Demand"
        if scope == "store"
        else (category if scope == "category" else sku)
    )

    if len(daily_df) < 45:
        raise ValueError(
            f"Insufficient historical data ({len(daily_df)} days) for reliable ML time-series "
            "validation. At least 45 continuous daily observations are required."
        )

    effective_val_days = min(val_days, max(14, len(daily_df) // 5))
    start_date = pd.Timestamp(daily_df["date"].min())
    featured = _add_lag_and_rolling_features(daily_df, start_date)

    # Drop warm-up rows where lag_28 is unavailable before splitting chronologically
    model_df = featured.dropna(subset=["lag_28"]).reset_index(drop=True)
    if len(model_df) <= effective_val_days + 10:
        effective_val_days = max(7, len(model_df) // 4)

    split_idx = len(model_df) - effective_val_days
    train_df = model_df.iloc[:split_idx].copy()
    val_df = model_df.iloc[split_idx:].copy()

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df["demand"].values
    X_val = val_df[FEATURE_COLUMNS]
    y_val = val_df["demand"].values

    # 1. Baseline models (strictly leakage-free)
    baseline_sn_preds = val_df["lag_7"].values
    sn_mae, sn_rmse, sn_mape, sn_note = compute_regression_metrics(y_val, baseline_sn_preds)

    baseline_ma_preds = val_df["roll_mean_7"].values
    ma_mae, ma_rmse, ma_mape, ma_note = compute_regression_metrics(y_val, baseline_ma_preds)

    comparisons: list[ModelComparisonRow] = [
        ModelComparisonRow(
            model_name="Baseline: Seasonal Naive (Lag-7)",
            mae=sn_mae,
            rmse=sn_rmse,
            mape=sn_mape,
            mape_note=sn_note,
            is_baseline=True,
        ),
        ModelComparisonRow(
            model_name="Baseline: 7-Day Moving Avg",
            mae=ma_mae,
            rmse=ma_rmse,
            mape=ma_mape,
            mape_note=ma_note,
            is_baseline=True,
        ),
    ]

    # 2. Candidate ML models
    candidates: dict[str, Any] = {
        "Ridge Regression": Pipeline(
            [("scaler", StandardScaler()), ("model", Ridge(alpha=10.0, random_state=42))]
        ),
        "Random Forest": RandomForestRegressor(
            n_estimators=160,
            max_depth=10,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=1,
        ),
        "Gradient Boosting": GradientBoostingRegressor(
            n_estimators=180,
            learning_rate=0.05,
            max_depth=4,
            subsample=0.85,
            random_state=42,
        ),
    }

    val_predictions: dict[str, np.ndarray] = {
        "Baseline: Seasonal Naive (Lag-7)": np.maximum(baseline_sn_preds, 0.0),
        "Baseline: 7-Day Moving Avg": np.maximum(baseline_ma_preds, 0.0),
    }

    best_ml_name = ""
    best_ml_rmse = float("inf")
    best_ml_estimator: Any = None

    for name, est in candidates.items():
        est.fit(X_train, y_train)
        preds = np.maximum(est.predict(X_val), 0.0)
        val_predictions[name] = preds
        mae, rmse, mape, note = compute_regression_metrics(y_val, preds)
        comparisons.append(
            ModelComparisonRow(
                model_name=name,
                mae=mae,
                rmse=rmse,
                mape=mape,
                mape_note=note,
                is_baseline=False,
            )
        )
        if rmse < best_ml_rmse:
            best_ml_rmse = rmse
            best_ml_name = name
            best_ml_estimator = est

    # Compare best ML model vs best baseline honestly
    best_overall = min(comparisons, key=lambda c: c.rmse)
    best_name = best_overall.model_name

    # Compute validation residual std for prediction intervals
    chosen_val_preds = val_predictions[best_name]
    residual_std = float(np.std(y_val - chosen_val_preds, ddof=1)) if len(y_val) > 1 else 1.0

    # Retrain chosen ML model on full available history before future forecasting
    artifact_path: Path | None = None
    if not best_overall.is_baseline and best_ml_estimator is not None:
        X_full = model_df[FEATURE_COLUMNS]
        y_full = model_df["demand"].values
        best_ml_estimator.fit(X_full, y_full)
        forecast_df = _recursive_forecast(
            best_ml_estimator,
            daily_df,
            horizon_days=horizon_days,
            start_date=start_date,
            residual_std=residual_std,
        )
    else:
        prep_notes.append(
            f"Baseline '{best_name}' outperformed ML candidates on validation RMSE ({best_overall.rmse}); using baseline for forecast."
        )
        forecast_df = _seasonal_naive_forecast(daily_df, horizon_days, residual_std)

    if persist_results:
        models_dir = settings.models_dir
        models_dir.mkdir(parents=True, exist_ok=True)
        safe_target = sanitize_filename(f"{scope}_{target_label}")
        artifact_path = models_dir / f"{safe_target}_forecaster.joblib"
        joblib.dump(
            {
                "scope": scope,
                "target": target_label,
                "best_model_name": best_name,
                "estimator": best_ml_estimator,
                "feature_columns": FEATURE_COLUMNS,
                "metrics": [c.__dict__ for c in comparisons],
                "is_synthetic_data": is_synth,
                "trained_at": date.today().isoformat(),
            },
            artifact_path,
        )

        # Save prediction history to database
        with get_session(database_url) as session:
            prod_id: int | None = None
            if scope == "product" and sku != "All":
                prod = session.execute(
                    select(Product).where(Product.sku == sku)
                ).scalar_one_or_none()
                prod_id = prod.id if prod else None

            sn_row = comparisons[0]
            for frow in forecast_df.to_dict(orient="records"):
                session.add(
                    Forecast(
                        product_id=prod_id,
                        scope=scope,
                        category_name=category if scope == "category" else None,
                        model_name=best_name,
                        forecast_date=frow["forecast_date"],
                        predicted_demand=float(frow["predicted_demand"]),
                        lower_bound=float(frow["lower_bound"]),
                        upper_bound=float(frow["upper_bound"]),
                        mae=best_overall.mae,
                        rmse=best_overall.rmse,
                        mape=best_overall.mape,
                        baseline_mae=sn_row.mae,
                        baseline_rmse=sn_row.rmse,
                        horizon_days=horizon_days,
                        is_synthetic_data=is_synth,
                        model_artifact_path=str(artifact_path) if artifact_path else None,
                    )
                )

    val_plot_df = pd.DataFrame(
        {
            "date": val_df["date"].values,
            "actual_demand": y_val,
            "predicted_demand": np.round(chosen_val_preds, 2),
            "baseline_seasonal_naive": np.round(baseline_sn_preds, 2),
        }
    )

    return ForecastRunResult(
        scope=scope,
        target_label=target_label,
        best_model_name=best_name,
        baseline_model_name="Baseline: Seasonal Naive (Lag-7)",
        horizon_days=horizon_days,
        train_days=len(train_df),
        val_days=len(val_df),
        is_synthetic_data=is_synth,
        model_artifact_path=artifact_path,
        comparisons=comparisons,
        historical_df=daily_df,
        validation_df=val_plot_df,
        forecast_df=forecast_df,
        warnings=prep_notes,
    )


def get_forecast_history(
    limit: int = 200,
    database_url: str | None = None,
) -> pd.DataFrame:
    """Return persisted forecast predictions and model evaluation metrics."""
    with get_session(database_url) as session:
        rows = session.execute(
            select(Forecast)
            .options(joinedload(Forecast.product))
            .order_by(Forecast.created_at.desc(), Forecast.forecast_date.asc())
            .limit(limit)
        ).scalars().all()

        records = [
            {
                "id": f.id,
                "created_at": f.created_at,
                "scope": f.scope,
                "target": (
                    f.product.sku
                    if f.product
                    else (f.category_name if f.category_name else "All Store")
                ),
                "model_name": f.model_name,
                "forecast_date": f.forecast_date,
                "predicted_demand": f.predicted_demand,
                "lower_bound": f.lower_bound,
                "upper_bound": f.upper_bound,
                "mae": f.mae,
                "rmse": f.rmse,
                "mape": f.mape,
                "baseline_rmse": f.baseline_rmse,
                "is_synthetic_data": f.is_synthetic_data,
            }
            for f in rows
        ]
        return pd.DataFrame(records)
