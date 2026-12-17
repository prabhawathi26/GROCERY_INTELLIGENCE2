"""Tests for chronological demand forecasting, leakage prevention, metrics, and persistence."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.forecasting import (
    compute_regression_metrics,
    get_forecast_history,
    prepare_daily_demand_series,
    run_demand_forecast,
)


def test_mape_omitted_when_zero_demand_exists() -> None:
    y_true = np.array([10.0, 0.0, 15.0])
    y_pred = np.array([9.0, 1.0, 14.0])
    mae, rmse, mape, note = compute_regression_metrics(y_true, y_pred)
    assert mae > 0
    assert rmse > 0
    assert mape is None
    assert "zero-demand" in note

    y_pos = np.array([10.0, 20.0, 30.0])
    p_pos = np.array([11.0, 18.0, 33.0])
    _, _, valid_mape, _ = compute_regression_metrics(y_pos, p_pos)
    assert valid_mape is not None and valid_mape > 0


def test_missing_days_filled_during_preprocessing() -> None:
    df = pd.DataFrame(
        {
            "sale_date": pd.to_datetime(["2026-10-01", "2026-10-03"]),
            "quantity_sold": [10, 14],
            "category": ["Dairy & Eggs", "Dairy & Eggs"],
            "sku": ["PROD-2001", "PROD-2001"],
            "is_synthetic": [True, True],
        }
    )
    series, is_synth, notes = prepare_daily_demand_series(df, scope="product", sku="PROD-2001")
    assert len(series) == 3
    assert series.loc[1, "demand"] == 0.0
    assert is_synth is True
    assert any("missing calendar day" in n for n in notes)


def test_chronological_split_baseline_comparison_and_persistence(isolated_db_url: str) -> None:
    res = run_demand_forecast(
        scope="store",
        horizon_days=14,
        val_days=15,
        persist_results=True,
        database_url=isolated_db_url,
    )
    assert res.train_days > 0
    assert res.val_days >= 14
    assert len(res.forecast_df) == 14
    assert (res.forecast_df["predicted_demand"] >= 0).all()
    assert res.is_synthetic_data is True

    # Verify chronological ordering (no future leakage in validation dates)
    val_dates = pd.to_datetime(res.validation_df["date"])
    fc_dates = pd.to_datetime(res.forecast_df["forecast_date"])
    assert val_dates.is_monotonic_increasing
    assert val_dates.max() < fc_dates.min()

    # Baselines + ML models evaluated
    names = {c.model_name for c in res.comparisons}
    assert "Baseline: Seasonal Naive (Lag-7)" in names
    assert "Random Forest" in names
    assert res.model_artifact_path is not None and res.model_artifact_path.exists()

    # Persisted to SQLite forecasts table
    history = get_forecast_history(limit=50, database_url=isolated_db_url)
    assert len(history) >= 14
