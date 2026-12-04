"""Figures for the report and slides (reports/figures/reviews_*.png)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import rv_common as C
from airbnb import config

INK, ACCENT, WARM, MUTED = "#14213D", "#2A7F80", "#C4603F", "#6A7179"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": INK, "ytick.color": INK, "figure.dpi": 160})


def save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


def drivers() -> None:
    d = pd.read_csv(C.OUT / "drivers.csv")
    d = d[(d["score"] == "rating") & (d["ci_high"] < 0)].sort_values("coef", ascending=False)
    fig, ax = plt.subplots(figsize=(7.5, 0.34 * len(d) + 1.2))
    ax.barh(d["topic"], d["coef"], color=WARM, height=0.62)
    ax.errorbar(d["coef"], d["topic"], xerr=[d["coef"] - d["ci_low"], d["ci_high"] - d["coef"]],
                fmt="none", ecolor=INK, capsize=3, lw=1.2)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("Change in overall rating (stars) per +10 points of reviews mentioning it")
    ax.set_title("Which complaints cost the most stars (Lasso, 95% bootstrap CI)", loc="left", fontsize=12)
    save(fig, "reviews_drivers.png")


def selection() -> None:
    s = pd.read_csv(C.OUT / "cluster_selection.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.4))
    a.plot(s["k"], s["kmeans_silhouette"], "o-", color=ACCENT, label="K-means")
    a.plot(s["k"], s["gmm_silhouette"], "s--", color=WARM, label="GMM (diagonal)")
    a.set_xlabel("Number of clusters K"); a.set_ylabel("Silhouette (higher is better)"); a.legend(frameon=False)
    b.plot(s["k"], s["gmm_bic"] / 1e3, "s--", color=WARM)
    b.set_xlabel("Number of clusters K"); b.set_ylabel("GMM BIC, thousands (lower is better)")
    fig.suptitle("Choosing K for complaint clusters (PCA to 50 dimensions)", x=0.02, ha="left", fontsize=12)
    save(fig, "reviews_cluster_selection.png")


def accuracy() -> None:
    a = pd.read_csv(C.OUT / "topic_accuracy.csv").iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    colors = [WARM if "baseline" in m else ACCENT for m in a["method"]]
    ax.barh(a["method"], a["accuracy"], color=colors, height=0.6)
    ax.errorbar(a["accuracy"], a["method"], xerr=[a["accuracy"] - a["ci_low"], a["ci_high"] - a["accuracy"]],
                fmt="none", ecolor=INK, capsize=3, lw=1.2)
    for y, v in enumerate(a["accuracy"]):
        ax.text(0.01, y, f"{v:.1%}", va="center", color="white", fontweight="bold")
    ax.set_xlim(0, 1); ax.set_xlabel("Topic accuracy on 200 held-out sentences (AI-labelled), 95% bootstrap CI")
    save(fig, "reviews_topic_accuracy.png")


def languages() -> None:
    m = pd.read_csv(C.OUT / "language_mix.csv")
    m = m[m["lang"] != "en"].head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    ax.barh(m["language"], m["share_all"] * 100, color=ACCENT, height=0.62)
    for y, v in enumerate(m["share_all"] * 100):
        ax.text(v + 0.02, y, f"{v:.2f}%", va="center", fontsize=9)
    ax.set_xlabel("Share of all 1.89M reviews (%)")
    ax.set_title("Non-English reviews by language (fastText)", loc="left", fontsize=12)
    save(fig, "reviews_languages.png")


def shrinkage() -> None:
    lt = pd.read_parquet(C.INTERIM / "listing_topics.parquet")
    top = lt.groupby("topic")["y"].sum().idxmax()
    d = lt[(lt["topic"] == top) & (lt["n"] >= 3)].sample(4000, random_state=C.SEED)
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    sc = ax.scatter(d["share_raw"] * 100, d["share"] * 100, c=d["n"].clip(upper=200), s=9, cmap="viridis", alpha=0.7)
    lim = float(d["share_raw"].quantile(0.995) * 100)
    ax.plot([0, lim], [0, lim], color=MUTED, lw=0.8, ls=":")
    ax.set_xlim(-0.5, lim); ax.set_ylim(-0.2, lim)
    ax.set_xlabel(f"Raw share of reviews mentioning “{top}” (%)"); ax.set_ylabel("Shrunk share (%)")
    fig.colorbar(sc, label="Reviews since 2024 (capped at 200)")
    ax.set_title("Shrinkage: few reviews pull toward the area rate", loc="left", fontsize=12)
    save(fig, "reviews_shrinkage.png")


if __name__ == "__main__":
    for f in (drivers, selection, accuracy, languages, shrinkage):
        f()
