"""Generate publication-quality figures for Module 2 (Price Evaluation).

Saves four figures to `reports/figures/`:
1. price_model_comparison.png      - Grouped CV MAE ($) & MAPE (%) across models
2. price_fairness_by_area.png      - Top under- & over-predicted neighbourhoods
3. price_hedonic_effects.png       - Marginal dollar & % effects with 95% CIs
4. price_good_deal_validation.png  - Next-quarter review gain & price correction
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import statsmodels.api as sm
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Lasso, Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from airbnb import config
from airbnb.evaluate import mae, mape
from airbnb.load import list_snapshots, load_listings, short_stay_with_price

# Load the `build_features` function from `1_features.py` in the same directory
_feat_path = Path(__file__).resolve().parent / "1_features.py"
_spec = importlib.util.spec_from_file_location("price_features", _feat_path)
_price_features = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_price_features)
build_features = _price_features.build_features

LOG_MIN = np.log(config.PRICE_MIN)
LOG_MAX = np.log(config.PRICE_MAX)


def clip_exp(log_pred: np.ndarray) -> np.ndarray:
    return np.exp(np.clip(log_pred, LOG_MIN, LOG_MAX))


def set_paper_style() -> None:
    """Configure clean, publication-ready matplotlib/seaborn defaults."""
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.2)
    plt.rcParams.update({
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.labelweight": "bold",
        "font.family": "sans-serif",
    })


# ---------------------------------------------------------------------------
# Figure 1: Model Performance Comparison (Neighbourhood-Grouped 5-Fold CV)
# ---------------------------------------------------------------------------
def plot_model_comparison(df: pd.DataFrame, out_dir: Path) -> None:
    meta_cols = {"id", "snapshot", "neighbourhood_cleansed", "price_num", "log_price", "raw_rating"}
    feature_cols = [c for c in df.columns if c not in meta_cols and not c.startswith("neigh_")]

    X = df[feature_cols]
    y_log = df["log_price"].values
    y_dollar = df["price_num"].values
    groups = df["neighbourhood_cleansed"].values
    gkf = GroupKFold(n_splits=5)

    results = []

    # Baseline: Median
    oof_med = np.zeros(len(df))
    for tr_idx, va_idx in gkf.split(X, y_log, groups=groups):
        oof_med[va_idx] = np.median(y_dollar[tr_idx])
    results.append({"Model": "Median\nBaseline", "MAE": mae(y_dollar, oof_med), "MAPE": mape(y_dollar, oof_med)})

    models = {
        "Ridge\nRegression": make_pipeline(StandardScaler(), Ridge(alpha=100.0, random_state=config.RANDOM_SEED)),
        "Lasso\nRegression": make_pipeline(StandardScaler(), Lasso(alpha=0.01, random_state=config.RANDOM_SEED)),
        "Random\nForest": RandomForestRegressor(
            n_estimators=200, max_depth=15, min_samples_leaf=5, n_jobs=-1, random_state=config.RANDOM_SEED
        ),
        "LightGBM\n(Ours)": lgb.LGBMRegressor(
            n_estimators=600, learning_rate=0.05, num_leaves=31, random_state=config.RANDOM_SEED, verbose=-1
        ),
    }

    for name, model in models.items():
        pred = np.zeros(len(df))
        for tr_idx, va_idx in gkf.split(X, y_log, groups=groups):
            model.fit(X.iloc[tr_idx], y_log[tr_idx])
            pred[va_idx] = clip_exp(model.predict(X.iloc[va_idx]))
        results.append({"Model": name, "MAE": mae(y_dollar, pred), "MAPE": mape(y_dollar, pred)})

    res_df = pd.DataFrame(results)
    palette = ["#B0BEC5", "#90A4AE", "#78909C", "#42A5F5", "#1565C0"]

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))

    # Left: MAE ($)
    bars1 = axes[0].bar(res_df["Model"], res_df["MAE"], color=palette, width=0.58)
    axes[0].set_title("Out-of-Fold MAE ($ USD, Lower is Better)", pad=12)
    axes[0].set_ylabel("Mean Absolute Error ($)")
    axes[0].set_ylim(0, res_df["MAE"].max() * 1.18)
    for bar in bars1:
        h = bar.get_height()
        axes[0].text(bar.get_x() + bar.get_width() / 2, h + 3.5, f"${h:.1f}", ha="center", va="bottom", fontweight="bold")

    # Right: MAPE (%)
    bars2 = axes[1].bar(res_df["Model"], res_df["MAPE"], color=palette, width=0.58)
    axes[1].set_title("Out-of-Fold MAPE (%, Lower is Better)", pad=12)
    axes[1].set_ylabel("Mean Absolute Percentage Error (%)")
    axes[1].set_ylim(0, res_df["MAPE"].max() * 1.18)
    for bar in bars2:
        h = bar.get_height()
        axes[1].text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.1f}%", ha="center", va="bottom", fontweight="bold")

    fig.suptitle("Neighbourhood-Grouped 5-Fold Cross-Validation Performance", fontsize=14, fontweight="bold", y=1.03)
    plt.tight_layout()
    fig.savefig(out_dir / "price_model_comparison.png")
    plt.close(fig)
    print("[1/4] Saved: price_model_comparison.png")


# ---------------------------------------------------------------------------
# Figure 2: Regional Fairness (Under- vs Over-Predicted Neighbourhoods)
# ---------------------------------------------------------------------------
def plot_regional_fairness(pred_df: pd.DataFrame, out_dir: Path) -> None:
    pred_df = pred_df.copy()
    pred_df["pct_error"] = (pred_df["pred_mid"] - pred_df["price_num"]) / pred_df["price_num"] * 100

    neigh_stats = (
        pred_df.groupby("neighbourhood_cleansed")
        .agg(count=("id", "count"), median_err=("pct_error", "median"))
        .query("count >= 30")
        .sort_values("median_err")
    )

    extremes = pd.concat([neigh_stats.head(6), neigh_stats.tail(6)]).reset_index()
    colors = ["#E53935" if v < 0 else "#1E88E5" for v in extremes["median_err"]]

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    bars = ax.barh(extremes["neighbourhood_cleansed"], extremes["median_err"], color=colors, height=0.65)
    ax.axvline(0, color="#37474F", linewidth=1.2, linestyle="--")

    ax.set_title("Regional Prediction Bias: Top Under- vs. Over-Predicted Areas (n ≥ 30)", pad=12)
    ax.set_xlabel("Median Percentage Error: (Predicted − Actual) / Actual (%)")
    ax.set_xlim(extremes["median_err"].min() * 1.28, extremes["median_err"].max() * 1.28)

    for bar, (_, row) in zip(bars, extremes.iterrows()):
        w = bar.get_width()
        offset = -1.2 if w < 0 else 1.2
        ha = "right" if w < 0 else "left"
        ax.text(
            w + offset,
            bar.get_y() + bar.get_height() / 2,
            f"{w:+.1f}% (n={int(row['count'])})",
            va="center",
            ha=ha,
            fontsize=9.5,
            fontweight="bold",
        )

    plt.tight_layout()
    fig.savefig(out_dir / "price_fairness_by_area.png")
    plt.close(fig)
    print("[2/4] Saved: price_fairness_by_area.png")


# ---------------------------------------------------------------------------
# Figure 3: Hedonic Regression Marginal Dollar Effects (95% CI)
# ---------------------------------------------------------------------------
def plot_hedonic_effects(df: pd.DataFrame, out_dir: Path) -> None:
    base_vars = [
        "accommodates", "bedrooms", "beds", "bathrooms_num", "is_shared_bath",
        "is_superhost", "review_scores_rating", "number_of_reviews",
        "kw_pool", "kw_hot_tub", "kw_pets_allowed", "kw_gym",
        "kw_ev_charger", "kw_waterfront", "kw_beach_access", "kw_patio_balcony",
    ]
    room_cols = [c for c in df.columns if c.startswith("room_")]
    neigh_cols = [c for c in df.columns if c.startswith("neigh_")]

    X = sm.add_constant(df[base_vars + room_cols + neigh_cols].astype(float))
    y = df["log_price"].astype(float)
    ols = sm.OLS(y, X).fit(cov_type="HC3")

    median_price = df["price_num"].median()
    ci = ols.conf_int()

    label_map = {
        "bedrooms": "Extra Bedroom (+1)",
        "kw_waterfront": "Waterfront Access",
        "kw_pool": "Swimming Pool",
        "kw_hot_tub": "Hot Tub",
        "bathrooms_num": "Extra Bathroom (+1)",
        "kw_pets_allowed": "Pets Allowed",
        "is_superhost": "Superhost Status",
    }

    rows = []
    for var, label in label_map.items():
        beta = ols.params[var]
        lo, hi = ci.loc[var, 0], ci.loc[var, 1]
        dollar = median_price * (np.exp(beta) - 1)
        d_lo = median_price * (np.exp(lo) - 1)
        d_hi = median_price * (np.exp(hi) - 1)
        pct = (np.exp(beta) - 1) * 100
        rows.append({"Label": label, "Dollar": dollar, "Low": d_lo, "High": d_hi, "Pct": pct})

    hed_df = pd.DataFrame(rows).sort_values("Dollar", ascending=True)

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.axvline(0, color="#37474F", linewidth=1.2, linestyle="--")

    y_pos = np.arange(len(hed_df))
    xerr_low = hed_df["Dollar"] - hed_df["Low"]
    xerr_high = hed_df["High"] - hed_df["Dollar"]

    ax.errorbar(
        hed_df["Dollar"],
        y_pos,
        xerr=[xerr_low, xerr_high],
        fmt="o",
        color="#1565C0",
        ecolor="#64B5F6",
        elinewidth=2.5,
        capsize=4,
        markersize=8,
    )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(hed_df["Label"])
    ax.set_xlabel(f"Marginal Nightly Price Effect at Median Stay (${median_price:.0f}/night, 95% CI)")
    ax.set_title("Hedonic Regression: Nightly Dollar Value of Listing Attributes", pad=12)
    ax.set_xlim(hed_df["Low"].min() - 12, hed_df["High"].max() + 24)

    for idx, row in enumerate(hed_df.itertuples()):
        ax.text(
            row.High + 2.0,
            idx,
            f"${row.Dollar:+.1f} ({row.Pct:+.1f}%)",
            va="center",
            fontsize=9.5,
            fontweight="bold",
            color="#1A237E",
        )

    plt.tight_layout()
    fig.savefig(out_dir / "price_hedonic_effects.png")
    plt.close(fig)
    print("[3/4] Saved: price_hedonic_effects.png")


# ---------------------------------------------------------------------------
# Figure 4: Next-Quarter Validation of "Good Deal" Flags
# ---------------------------------------------------------------------------
def plot_next_quarter_validation(out_dir: Path) -> None:
    snaps = list_snapshots()
    if len(snaps) < 2:
        print("[4/4] Fewer than 2 snapshots available; skipping next-quarter validation plot.")
        return

    prev_snap, next_snap = snaps[-2], snaps[-1]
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
        oof_low[va_idx] = clip_exp(q10.predict(X.iloc[va_idx]))

    df_t["is_good_deal"] = (df_t["price_num"] < oof_low) & (df_t["raw_rating"].fillna(0) >= 4.7)

    df_next = short_stay_with_price(load_listings(next_snap))[
        ["id", "price_num", "number_of_reviews"]
    ].rename(columns={"price_num": "price_next", "number_of_reviews": "reviews_next"})

    merged = df_t[["id", "price_num", "number_of_reviews", "is_good_deal"]].merge(df_next, on="id", how="inner")
    merged["review_gain"] = (merged["reviews_next"] - merged["number_of_reviews"]).clip(lower=0)
    merged["raised_price"] = (merged["price_next"] > merged["price_num"]).astype(int) * 100

    summary = merged.groupby("is_good_deal").agg(
        mean_reviews=("review_gain", "mean"),
        se_reviews=("review_gain", lambda s: s.std() / np.sqrt(len(s))),
        pct_raised=("raised_price", "mean"),
        count=("id", "count"),
    ).reset_index()

    labels = [
        f"Regular Stays\n(n={int(summary.loc[0, 'count']):,})",
        f"Flagged 'Good Deal'\n(n={int(summary.loc[1, 'count']):,})",
    ]
    colors = ["#90A4AE", "#2E7D32"]

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.5))

    # Left: Mean New Reviews Gained
    bars1 = axes[0].bar(
        labels, summary["mean_reviews"], yerr=1.96 * summary["se_reviews"],
        color=colors, width=0.5, capsize=5, error_kw={"elinewidth": 1.5}
    )
    axes[0].set_title("Demand Proxy: New Reviews Gained", pad=12)
    axes[0].set_ylabel("Mean New Reviews (Next Quarter)")
    axes[0].set_ylim(0, summary["mean_reviews"].max() * 1.25)
    for bar in bars1:
        h = bar.get_height()
        axes[0].text(bar.get_x() + bar.get_width() / 2, h + 0.35, f"{h:.2f}", ha="center", va="bottom", fontweight="bold")

    # Right: % of Hosts Raising Price
    bars2 = axes[1].bar(labels, summary["pct_raised"], color=colors, width=0.5)
    axes[1].set_title("Price Correction: Hosts Raising Price (%)", pad=12)
    axes[1].set_ylabel("Listings with Price Increase (%)")
    axes[1].set_ylim(0, summary["pct_raised"].max() * 1.22)
    for bar in bars2:
        h = bar.get_height()
        axes[1].text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.1f}%", ha="center", va="bottom", fontweight="bold")

    fig.suptitle(f"Next-Quarter Market Validation ({prev_snap} → {next_snap})", fontsize=14, fontweight="bold", y=1.03)
    plt.tight_layout()
    fig.savefig(out_dir / "price_good_deal_validation.png")
    plt.close(fig)
    print("[4/4] Saved: price_good_deal_validation.png")


def main() -> None:
    set_paper_style()
    out_dir = config.FIGURES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    feat_path = config.PROCESSED_DIR / "price" / "features.parquet"
    pred_path = config.PROCESSED_DIR / "price" / "predictions.parquet"

    if not feat_path.exists() or not pred_path.exists():
        raise FileNotFoundError("Please run `1_features.py` and `2_model.py` first to generate the required parquet files.")

    feature_df = pd.read_parquet(feat_path)
    pred_df = pd.read_parquet(pred_path)

    plot_model_comparison(feature_df, out_dir)
    plot_regional_fairness(pred_df, out_dir)
    plot_hedonic_effects(feature_df, out_dir)
    plot_next_quarter_validation(out_dir)
    print(f"\nAll figures have been saved to {out_dir} as 300 DPI PNGs.")


if __name__ == "__main__":
    main()