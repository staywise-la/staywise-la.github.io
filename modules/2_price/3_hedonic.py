"""DS Extras for Module 2:
1. Hedonic Regression: Dollar value & 95% CI of pool, pets allowed, extra bedroom, etc.
2. Next-Quarter Validation: Check if "Good Deal" listings in snapshot T got more reviews
   or higher prices in snapshot T+1.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd
import statsmodels.api as sm
import lightgbm as lgb
from sklearn.model_selection import GroupKFold

from airbnb import config
from airbnb.load import list_snapshots, load_listings, short_stay_with_price

# Load the `build_features` function directly from `1_features.py` in the same directory (modules/2_price/)
_feat_path = Path(__file__).resolve().parent / "1_features.py"
_spec = importlib.util.spec_from_file_location("price_features", _feat_path)
_price_features = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_price_features)
build_features = _price_features.build_features


def run_hedonic_regression() -> None:
    print("=== 1. Hedonic Regression (Option Dollar Value & 95% CI) ===")
    df = pd.read_parquet(config.PROCESSED_DIR / "price" / "features.parquet")

    # Neighbourhood fixed effects + physical specs + key amenities
    base_vars = [
        "accommodates", "bedrooms", "beds", "bathrooms_num", "is_shared_bath",
        "is_superhost", "review_scores_rating", "number_of_reviews",
        "kw_pool", "kw_hot_tub", "kw_pets_allowed", "kw_gym",
        "kw_ev_charger", "kw_waterfront", "kw_beach_access", "kw_patio_balcony"
    ]
    room_cols = [c for c in df.columns if c.startswith("room_")]
    neigh_cols = [c for c in df.columns if c.startswith("neigh_")]

    X = sm.add_constant(df[base_vars + room_cols + neigh_cols].astype(float))
    y = df["log_price"].astype(float)

    ols = sm.OLS(y, X, missing="drop").fit(cov_type="HC3")  # Apply heteroskedasticity-consistent robust standard errors (HC3))  # Apply heteroskedasticity-consistent robust standard errors (HC3)
    median_price = df["price_num"].median()

    targets = ["bedrooms", "bathrooms_num", "kw_pool", "kw_hot_tub", "kw_pets_allowed", "kw_waterfront", "is_superhost"]
    ci = ols.conf_int()

    rows = []
    for var in targets:
        beta = ols.params[var]
        lo, hi = ci.loc[var, 0], ci.loc[var, 1]
        # In a log-linear model, % change = (exp(beta) - 1) * 100; dollar impact is evaluated at the median price
        pct = (np.exp(beta) - 1) * 100
        pct_lo, pct_hi = (np.exp(lo) - 1) * 100, (np.exp(hi) - 1) * 100
        dollar = median_price * (np.exp(beta) - 1)
        dollar_lo, dollar_hi = median_price * (np.exp(lo) - 1), median_price * (np.exp(hi) - 1)

        rows.append({
            "Feature": var,
            "Pct_Effect": f"{pct:+.1f}% ({pct_lo:+.1f}% ~ {pct_hi:+.1f}%)",
            "Dollar_at_Median": f"${dollar:+.1f} (${dollar_lo:+.1f} ~ ${dollar_hi:+.1f})",
            "p_value": round(ols.pvalues[var], 4),
        })

    res_df = pd.DataFrame(rows)
    print(f"(Baseline median listing price: ${median_price:.0f}/night)\n")
    print(res_df.to_string(index=False))


def run_next_quarter_validation() -> None:
    print("\n=== 2. Next-Quarter Validation of 'Good Deal' Flags ===")
    snaps = list_snapshots()
    if len(snaps) < 2:
        print("Fewer than 2 snapshots available; skipping next-quarter validation.")
        return

    prev_snap, next_snap = snaps[-2], snaps[-1]
    print(f"Snapshot comparison: {prev_snap} (T)  --->  {next_snap} (T+1)")

    # Build features at time T and compute Good Deal flags using the quantile model
    df_t = build_features(snapshot=prev_snap)
    meta_cols = {"id", "snapshot", "neighbourhood_cleansed", "price_num", "log_price", "raw_rating"}
    feature_cols = [c for c in df_t.columns if c not in meta_cols and not c.startswith("neigh_")]

    X = df_t[feature_cols]
    y_log = df_t["log_price"].values
    groups = df_t["neighbourhood_cleansed"].values

    gkf = GroupKFold(n_splits=5)
    oof_low = np.zeros(len(df_t))
    for tr_idx, va_idx in gkf.split(X, y_log, groups=groups):
        q10 = lgb.LGBMRegressor(
            objective="quantile", alpha=0.10, n_estimators=400, learning_rate=0.05,
            random_state=config.RANDOM_SEED, verbose=-1
        )
        q10.fit(X.iloc[tr_idx], y_log[tr_idx])
        oof_low[va_idx] = np.exp(q10.predict(X.iloc[va_idx]))

    df_t["is_good_deal"] = (df_t["price_num"] < oof_low) & (df_t["raw_rating"].fillna(0) >= 4.7)

    # Inner-join with snapshot T+1 on listing ID
    df_next = short_stay_with_price(load_listings(next_snap))[
        ["id", "price_num", "number_of_reviews"]
    ].rename(columns={"price_num": "price_next", "number_of_reviews": "reviews_next"})

    merged = df_t[["id", "price_num", "number_of_reviews", "is_good_deal"]].merge(df_next, on="id", how="inner")
    merged["review_gain"] = (merged["reviews_next"] - merged["number_of_reviews"]).clip(lower=0)
    merged["price_change_pct"] = (merged["price_next"] - merged["price_num"]) / merged["price_num"] * 100
    merged["raised_price"] = (merged["price_next"] > merged["price_num"]).astype(int)

    summary = merged.groupby("is_good_deal").agg(
        listings=("id", "count"),
        mean_new_reviews=("review_gain", "mean"),
        median_new_reviews=("review_gain", "median"),
        pct_hosts_raised_price=("raised_price", lambda s: s.mean() * 100),
        mean_price_change_pct=("price_change_pct", "mean"),
    ).round(2)

    print(summary.to_string())


if __name__ == "__main__":
    run_hedonic_regression()
    run_next_quarter_validation()