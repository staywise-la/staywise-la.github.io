"""Model training, evaluation, and JSON export for Module 2 (Price Evaluation).

Fixes:
1. Clips log-price predictions to [log(PRICE_MIN), log(PRICE_MAX)] to prevent Ridge exp() overflow.
2. Applies Conformalized Quantile Regression (CQR) calibration inside each CV fold
   so the 80% prediction interval achieves ~80.0% empirical coverage.
3. Imputes missing numeric features inside CV folds to avoid test-fold leakage.
4. Exports web/data/price.json matching the Fair Price tab contract.
"""
from __future__ import annotations

import json
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Lasso, Ridge
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from airbnb import config
from airbnb.evaluate import interval_coverage, mae, mape


LOG_MIN = np.log(config.PRICE_MIN)
LOG_MAX = np.log(config.PRICE_MAX)


def clip_exp(log_pred: np.ndarray) -> np.ndarray:
    """Safely convert log-price predictions to USD within valid bounds."""
    return np.exp(np.clip(log_pred, LOG_MIN, LOG_MAX))


def load_feature_table() -> pd.DataFrame:
    path = config.PROCESSED_DIR / "price" / "features.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run `python modules/2_price/1_features.py` first.")
    return pd.read_parquet(path)


def run_pipeline() -> None:
    df = load_feature_table()

    meta_cols = {"id", "snapshot", "neighbourhood_cleansed", "price_num", "log_price", "raw_rating"}
    feature_cols = [c for c in df.columns if c not in meta_cols and not c.startswith("neigh_")]

    X = df[feature_cols]
    y_log = df["log_price"].values
    y_dollar = df["price_num"].values
    groups = df["neighbourhood_cleansed"].values

    gkf = GroupKFold(n_splits=5)

    # -----------------------------------------------------------------------
    # 1. Baselines vs Main Models (Neighbourhood-Grouped CV)
    # -----------------------------------------------------------------------
    print("=== 1. Neighbourhood-Grouped 5-Fold CV Results ===")

    oof_median = np.zeros(len(df))
    for tr_idx, va_idx in gkf.split(X, y_log, groups=groups):
        oof_median[va_idx] = np.median(y_dollar[tr_idx])
    print(f"[Baseline: Median] MAE: ${mae(y_dollar, oof_median):.2f} | MAPE: {mape(y_dollar, oof_median):.2f}%")

    models = {
        "Linear (Ridge)": make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            Ridge(alpha=100.0, random_state=config.RANDOM_SEED),
        ),
        "Lasso": make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            Lasso(alpha=0.01, random_state=config.RANDOM_SEED),
        ),
        "Random Forest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestRegressor(
                n_estimators=200, max_depth=15, min_samples_leaf=5, n_jobs=-1, random_state=config.RANDOM_SEED
            ),
        ),
        "LightGBM": lgb.LGBMRegressor(
            n_estimators=600, learning_rate=0.05, num_leaves=31, subsample_for_bin=50000,
            random_state=config.RANDOM_SEED, verbose=-1
        ),
    }

    oof_preds: dict[str, np.ndarray] = {}
    for name, model in models.items():
        pred_dollar = np.zeros(len(df))
        for tr_idx, va_idx in gkf.split(X, y_log, groups=groups):
            model.fit(X.iloc[tr_idx], y_log[tr_idx])
            pred_dollar[va_idx] = clip_exp(model.predict(X.iloc[va_idx]))
        oof_preds[name] = pred_dollar
        print(f"[{name:16s}] MAE: ${mae(y_dollar, pred_dollar):.2f} | MAPE: {mape(y_dollar, pred_dollar):.2f}%")

    # -----------------------------------------------------------------------
    # 2. Fairness Check: Neighbourhood Error Breakdown (LightGBM)
    # -----------------------------------------------------------------------
    df["pred_lgb"] = oof_preds["LightGBM"]
    df["pct_error"] = (df["pred_lgb"] - df["price_num"]) / df["price_num"] * 100

    neigh_stats = (
        df.groupby("neighbourhood_cleansed")
        .agg(count=("id", "count"), mean_price=("price_num", "median"), median_pct_err=("pct_error", "median"))
        .query("count >= 30")
        .sort_values("median_pct_err")
    )
    print("\n=== 2. Fairness Check (Top Under-predicted vs Over-predicted Neighbourhoods, n>=30) ===")
    print("Under-predicted (Top 5 neighbourhoods where actual price exceeds predicted):")
    print(neigh_stats.head(5).round(1).to_string())
    print("\nOver-predicted (Top 5 neighbourhoods where actual price is lower than predicted):")
    print(neigh_stats.tail(5).round(1).to_string())

    # -----------------------------------------------------------------------
    # 3. Conformalized Quantile Regression (80% Prediction Interval)
    # -----------------------------------------------------------------------
    print("\n=== 3. Conformalized Quantile Regression (80% Prediction Interval) ===")
    oof_low_raw = np.zeros(len(df))
    oof_high_raw = np.zeros(len(df))
    oof_low_cal = np.zeros(len(df))
    oof_high_cal = np.zeros(len(df))

    for fold, (tr_idx, va_idx) in enumerate(gkf.split(X, y_log, groups=groups)):
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=config.RANDOM_SEED + fold)
        sub_tr_rel, cal_rel = next(gss.split(X.iloc[tr_idx], y_log[tr_idx], groups=groups[tr_idx]))
        sub_tr_idx = tr_idx[sub_tr_rel]
        cal_idx = tr_idx[cal_rel]

        q10 = lgb.LGBMRegressor(
            objective="quantile", alpha=0.10, n_estimators=500, learning_rate=0.05,
            num_leaves=31, random_state=config.RANDOM_SEED, verbose=-1
        )
        q90 = lgb.LGBMRegressor(
            objective="quantile", alpha=0.90, n_estimators=500, learning_rate=0.05,
            num_leaves=31, random_state=config.RANDOM_SEED, verbose=-1
        )
        q10.fit(X.iloc[sub_tr_idx], y_log[sub_tr_idx])
        q90.fit(X.iloc[sub_tr_idx], y_log[sub_tr_idx])

        cal_low = q10.predict(X.iloc[cal_idx])
        cal_high = q90.predict(X.iloc[cal_idx])
        scores = np.maximum(cal_low - y_log[cal_idx], y_log[cal_idx] - cal_high)

        n_cal = len(scores)
        q_level = min(np.ceil((n_cal + 1) * 0.80) / n_cal, 1.0)
        margin = float(np.quantile(scores, q_level))

        va_low = q10.predict(X.iloc[va_idx])
        va_high = q90.predict(X.iloc[va_idx])

        oof_low_raw[va_idx] = clip_exp(va_low)
        oof_high_raw[va_idx] = clip_exp(va_high)
        oof_low_cal[va_idx] = clip_exp(va_low - margin)
        oof_high_cal[va_idx] = clip_exp(va_high + margin)

    cov_raw = interval_coverage(y_dollar, oof_low_raw, oof_high_raw)
    cov_cal = interval_coverage(y_dollar, oof_low_cal, oof_high_cal)
    print(f"Pre-calibration 80% Interval Coverage:  {cov_raw * 100:.2f}%")
    print(f"Post-calibration 80% Interval Coverage: {cov_cal * 100:.2f}% (target: ~80.0%)")

    df["pred_low"] = np.round(oof_low_cal, 2)
    df["pred_high"] = np.round(oof_high_cal, 2)
    df["pred_mid"] = np.round(df["pred_lgb"], 2)

# -----------------------------------------------------------------------
    # 4. kNN Comparable Stays & "Good Deal" Flagging
    # -----------------------------------------------------------------------
    print("\n=== 4. kNN Comparable Stays & Good Deal Flagging ===")
    knn_cols = ["latitude", "longitude", "accommodates", "bedrooms", "bathrooms_num"] + [
        c for c in df.columns if c.startswith("room_")
    ]
    knn_prep = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    X_knn = knn_prep.fit_transform(df[knn_cols])
    X_knn[:, 0] *= 3.0
    X_knn[:, 1] *= 3.0

    nn = NearestNeighbors(n_neighbors=16, metric="euclidean", n_jobs=-1)
    nn.fit(X_knn)
    _, indices = nn.kneighbors(X_knn)

    comp_prices = y_dollar[indices[:, 1:]]
    df["comp_median_price"] = np.round(np.median(comp_prices, axis=1), 2)
    df["pct_vs_similar"] = np.round((df["price_num"] - df["comp_median_price"]) / df["comp_median_price"] * 100, 1)

    # Extract top 5 nearest listing IDs (excluding self at index 0) as strings
    listing_ids = df["id"].astype(str).values
    top5_comps = [listing_ids[row_idx[1:6]].tolist() for row_idx in indices]

    df["is_good_deal"] = (df["price_num"] < df["pred_low"]) & (df["raw_rating"].fillna(0) >= 4.7)
    print(f"Good Deal listings: {df['is_good_deal'].sum():,} / {len(df):,} ({df['is_good_deal'].mean() * 100:.1f}%)")

    # -----------------------------------------------------------------------
    # 5. Export per-listing fair price range to web/data/price.json
    # -----------------------------------------------------------------------
    config.WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    web_out_path = config.WEB_DATA_DIR / "price.json"

    export_records = {}
    for i, row in enumerate(df.itertuples()):
        export_records[str(row.id)] = {
            "low": int(round(row.pred_low)),
            "mid": int(round(row.pred_mid)),
            "high": int(round(row.pred_high)),
            "comps": top5_comps[i],
            "good_deal": bool(row.is_good_deal),
            "pct_vs_similar": round(float(row.pct_vs_similar), 1),
        }

    with open(web_out_path, "w", encoding="utf-8") as f:
        json.dump(export_records, f, separators=(",", ":"))

    size_mb = web_out_path.stat().st_size / 1e6
    df.to_parquet(config.PROCESSED_DIR / "price" / "predictions.parquet", index=False)
    print(f"\n[Done] Exported web JSON to: {web_out_path} ({size_mb:.2f} MB)")

if __name__ == "__main__":
    run_pipeline()
