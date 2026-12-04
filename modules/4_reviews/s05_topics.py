"""Step A3: give every negative sentence a complaint topic, and measure topic accuracy.

Labels: reports/review_insights/silver_labels.csv holds 800 random negative sentences with one topic
each: 200 random test sentences, 600 random train sentences, and 390 extra train
sentences drawn toward the rarer topics (train only, so the test set stays a
random sample). They were labelled by an AI assistant (Claude) reading
each sentence, NOT by a person, so treat the accuracy numbers as "agreement with
AI labels" until a person has checked a sample.

Five methods are scored on the same 200 held-out sentences:
  1. keyword rules (baseline, topics.py)
  2. K-means cluster  -> the cluster's most common train label
  3. GMM cluster      -> the cluster's most common train label
  4. logistic regression on sentence embeddings (bge-base, C by 5-fold CV)
  5. linear SVM on the same embeddings (C by 5-fold CV)
The site uses method 4 (it also gives a probability, used to pick example quotes).

Writes
    data/interim/reviews/neg_topics.parquet          every negative sentence + topic, p_topic
    reports/review_insights/topic_accuracy.json / topic_accuracy.csv / topic_report.csv
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import rv_common as C
from s04_cluster import CLUSTERS, embed
from topics import OTHER, TOPICS, keyword_topic

LABELS = C.OUT / "silver_labels.csv"


def boot_ci(correct: np.ndarray, rng, n: int = 2000) -> list[float]:
    idx = rng.integers(0, len(correct), (n, len(correct)))
    return [float(x) for x in np.percentile(correct[idx].mean(axis=1), [2.5, 97.5])]


def main() -> None:
    from sklearn.linear_model import LogisticRegression, LogisticRegressionCV
    from sklearn.metrics import classification_report, f1_score
    from sklearn.model_selection import GridSearchCV
    from sklearn.svm import LinearSVC

    rng = np.random.default_rng(C.SEED)
    lab = pd.read_csv(LABELS)
    assert set(lab["topic"]) <= set(TOPICS) | {OTHER}
    tr, te = lab[lab["split"] != "test"], lab[lab["split"] == "test"]
    Xtr, Xte = embed(tr["text_en"].tolist(), "bge"), embed(te["text_en"].tolist(), "bge")
    ytr, yte = tr["topic"].to_numpy(), te["topic"].to_numpy()

    preds = {"Keyword rules (baseline)": np.array([keyword_topic(t) for t in te["text_en"]])}
    cl = pd.read_parquet(CLUSTERS).set_index("text_en")
    for col, name in (("kmeans", "K-means clusters"), ("gmm", "GMM clusters")):
        ctr = cl[col].reindex(tr["text_en"]).to_numpy()
        cte = cl[col].reindex(te["text_en"]).to_numpy()
        seen = ~pd.isna(ctr)
        names = pd.Series(ytr[seen]).groupby(ctr[seen]).agg(lambda s: s.value_counts().index[0])
        preds[f"{name} (K={cl[col].nunique()})"] = np.array([names.get(c, OTHER) for c in cte])
        names.rename("majority_train_label").to_csv(C.OUT / f"cluster_names_{col}.csv", index_label="cluster")
    lr = LogisticRegressionCV(Cs=[1, 3, 10, 30, 100], cv=5, max_iter=3000, random_state=C.SEED).fit(Xtr, ytr)
    preds["Logistic regression on embeddings"] = lr.predict(Xte)
    svm = GridSearchCV(LinearSVC(), {"C": [0.3, 1, 3, 10]}, cv=5).fit(Xtr, ytr)
    preds["Linear SVM on embeddings"] = svm.predict(Xte)

    rows = []
    for name, p in preds.items():
        ok = (p == yte).astype(float)
        lo, hi = boot_ci(ok, rng)
        rows.append({"method": name, "accuracy": ok.mean(), "ci_low": lo, "ci_high": hi,
                     "macro_f1": f1_score(yte, p, average="macro", zero_division=0)})
    acc = pd.DataFrame(rows)
    acc.to_csv(C.OUT / "topic_accuracy.csv", index=False)
    print(acc.round(3).to_string(index=False))
    rep = pd.DataFrame(classification_report(yte, preds["Logistic regression on embeddings"],
                                             output_dict=True, zero_division=0)).T
    rep.to_csv(C.OUT / "topic_report.csv")

    # final model: logistic regression refit on all labels (train + test)
    final = LogisticRegression(C=float(lr.C_[0]), max_iter=3000).fit(
        np.vstack([Xtr, Xte]), np.concatenate([ytr, yte]))
    neg = pd.read_parquet(C.INTERIM / "negative_sentences.parquet")
    uniq = pd.Series(neg["text_en"].unique())
    P = final.predict_proba(embed(uniq.tolist(), "bge"))
    top = pd.DataFrame({"text_en": uniq, "topic": final.classes_[P.argmax(1)], "p_topic": P.max(1).astype("float32")})
    out = neg.merge(top, on="text_en")
    out.to_parquet(C.INTERIM / "neg_topics.parquet", index=False)
    share = out["topic"].value_counts(normalize=True)
    print(share.round(3).to_string())

    best = acc.iloc[3]
    base = acc.iloc[0]
    summary = {
        "test_sentences": int(len(te)), "train_sentences": int(len(tr)), "labels": "AI-labelled (Claude), not checked by a person",
        "baseline_accuracy": round(float(base.accuracy), 3), "baseline_ci": [round(base.ci_low, 3), round(base.ci_high, 3)],
        "model_accuracy": round(float(best.accuracy), 3), "model_ci": [round(best.ci_low, 3), round(best.ci_high, 3)],
        "model": "Logistic regression on bge-base sentence embeddings", "C": float(lr.C_[0]),
    }
    (C.OUT / "topic_accuracy.json").write_text(json.dumps({"summary": summary, "methods": rows}, indent=1))


if __name__ == "__main__":
    main()
