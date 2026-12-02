"""Trend chart: share of reviews that mention each complaint topic, by year (2021-2026).

Needs translation pass 2 (reviews before 2024) for the non-English reviews of the
earlier years. Uses the same sentiment cascade and the same topic model as the
site; nothing here changes the site data.

Writes reports/review_insights/trends.csv and reports/figures/reviews_trends.png
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import rv_common as C
import s03_sentiment as S
from airbnb import config
from s04_cluster import embed

START = "2021-01-01"


def main() -> None:
    from sklearn.linear_model import LogisticRegression

    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(START))],
                        columns=["review_id", "date", "text_en"])
    waiting = int(s["text_en"].isna().sum())
    s = s[s["text_en"].notna()]
    print(f"{len(s):,} sentences since {START}; {waiting:,} not translated yet", flush=True)

    vec, clf, thr, _ = S.fit_filter(S.sample_texts())
    uniq = pd.Series(s["text_en"].unique())
    cand = uniq[clf.predict_proba(vec.transform(uniq))[:, 1] >= thr]
    have = set(S.load_scores()["text_en"])
    S.score([t for t in cand if t not in have], "trend")
    sc = S.load_scores()
    neg = s[s["text_en"].isin(set(sc.loc[sc["p_neg"] >= S.P_NEG, "text_en"]))]

    lab = pd.read_csv(C.OUT / "silver_labels.csv")
    c = json.loads((C.OUT / "topic_accuracy.json").read_text())["summary"]["C"]
    model = LogisticRegression(C=c, max_iter=3000).fit(embed(lab["text_en"].tolist(), "bge"), lab["topic"])
    texts = pd.Series(neg["text_en"].unique())
    topic = dict(zip(texts, model.predict(embed(texts.tolist(), "bge"))))
    neg = neg.assign(topic=neg["text_en"].map(topic), year=neg["date"].dt.year)
    neg = neg[neg["topic"] != "Other"].drop_duplicates(["review_id", "topic"])

    n_year = s.assign(year=s["date"].dt.year).groupby("year")["review_id"].nunique()
    t = neg.groupby(["year", "topic"]).size().rename("reviews_mentioning").reset_index()
    t["reviews"] = t["year"].map(n_year)
    t["share"] = t["reviews_mentioning"] / t["reviews"]
    se = np.sqrt(t["share"] * (1 - t["share"]) / t["reviews"])
    t["ci_low"], t["ci_high"] = t["share"] - 1.96 * se, t["share"] + 1.96 * se
    t["untranslated_sentences_left"] = waiting
    t.to_csv(C.OUT / "trends.csv", index=False)

    plot(t)


def plot(t: pd.DataFrame) -> None:
    top = t.groupby("topic")["reviews_mentioning"].sum().sort_values(ascending=False).index[:8]
    fig, ax = plt.subplots(figsize=(8.4, 4.6), dpi=160)
    colors = plt.cm.tab10(np.linspace(0, 1, 10))
    ends = []
    for i, tp in enumerate(top):
        d = t[t["topic"] == tp].sort_values("year")
        ax.plot(d["year"], d["share"] * 100, "o-", color=colors[i], lw=1.8, ms=4)
        ax.fill_between(d["year"], d["ci_low"] * 100, d["ci_high"] * 100, color=colors[i], alpha=0.12)
        ends.append([d["share"].iloc[-1] * 100, tp, colors[i], d["year"].iloc[-1]])
    ends.sort(key=lambda e: e[0])
    gap = (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.045          # keep labels from overlapping
    y_prev = -1e9
    for y, tp, col, x in ends:
        y_lab = max(y, y_prev + gap)
        ax.annotate(tp, (x, y), xytext=(x + 0.12, y_lab), textcoords="data", va="center", fontsize=8.5, color=col)
        y_prev = y_lab
    years = sorted(t["year"].unique())
    ax.set_xlim(years[0] - 0.2, years[-1] + 1.7)
    ax.set_xticks(years)
    ax.set_xticklabels([f"{y}*" if y == 2026 else str(y) for y in years])
    ax.set_ylabel("Reviews mentioning the problem (%)")
    ax.set_title("Complaint topics over time (band = 95% interval; * 2026 runs to mid-September)", loc="left", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "reviews_trends.png", facecolor="white")
    print(t.pivot(index="topic", columns="year", values="share").loc[top].mul(100).round(2).to_string())


if __name__ == "__main__":
    import sys

    if "--plot-only" in sys.argv:
        plot(pd.read_csv(C.OUT / "trends.csv"))
    else:
        main()
