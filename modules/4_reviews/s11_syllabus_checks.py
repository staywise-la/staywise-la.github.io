"""Two extra checks that use only methods from the ISyE 6740 syllabus.

  LDA    Linear Discriminant Analysis as a topic classifier, same 200 test sentences.
  RIDGE  The fair-rate estimate written as ridge-style regularization:
             rate = argmin_theta  sum_i (x_i - theta)^2 + k (theta - m)^2 = (y + k m) / (n + k)
         with the penalty k chosen per topic on a VALIDATION period (model selection),
         then tested on a later period.
             train       reviews 2024-01-01 .. 2024-12-31
             validation  reviews 2025-01-01 .. 2025-06-30   (choose k)
             test        reviews 2025-07-01 ..              (report)

Writes reports/review_insights/syllabus_lda.csv, syllabus_ridge_rates.csv, syllabus_ridge_summary.csv
"""
from __future__ import annotations

import sys
import warnings

import numpy as np
import pandas as pd

import rv_common as C
from s04_cluster import embed

warnings.filterwarnings("ignore")
VAL, TEST = "2025-01-01", "2025-07-01"
GRID = np.unique(np.round(np.logspace(0, np.log10(3000), 40)).astype(int))


def lda() -> None:
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.metrics import f1_score
    from sklearn.model_selection import GridSearchCV

    rng = np.random.default_rng(C.SEED)
    lab = pd.read_csv(C.OUT / "silver_labels.csv")
    tr, te = lab[lab["split"] != "test"], lab[lab["split"] == "test"]
    Xtr, Xte = embed(tr["text_en"].tolist(), "bge"), embed(te["text_en"].tolist(), "bge")
    # 768 features, 990 sentences: the class covariance needs regularization (shrinkage), chosen by 5-fold CV
    gs = GridSearchCV(LinearDiscriminantAnalysis(solver="lsqr"), {"shrinkage": [0.01, 0.03, 0.1, 0.3, 0.6, "auto"]}, cv=5).fit(Xtr, tr["topic"])
    ok = (gs.predict(Xte) == te["topic"].to_numpy()).astype(float)
    idx = rng.integers(0, len(ok), (2000, len(ok)))
    lo, hi = np.percentile(ok[idx].mean(axis=1), [2.5, 97.5])
    row = {"method": "Linear Discriminant Analysis on embeddings", "accuracy": ok.mean(), "ci_low": lo, "ci_high": hi,
           "macro_f1": f1_score(te["topic"], gs.predict(Xte), average="macro", zero_division=0), "shrinkage": str(gs.best_params_["shrinkage"])}
    pd.DataFrame([row]).to_csv(C.OUT / "syllabus_lda.csv", index=False)
    print(row)


def ridge() -> None:
    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(C.SINCE))], columns=["review_id", "listing_id", "date", "text_en"])
    s = s[s["text_en"].notna()]
    rev = s.groupby("review_id").agg(listing_id=("listing_id", "first"), date=("date", "first")).reset_index()
    rev["period"] = np.where(rev["date"] >= TEST, "test", np.where(rev["date"] >= VAL, "val", "train"))
    area = pd.read_parquet(C.INTERIM / "listing_reviews.parquet", columns=["listing_id", "area"])
    rev = rev.merge(area, on="listing_id")
    n = rev.groupby(["listing_id", "period"]).size().unstack(fill_value=0)
    n = n.join(area.set_index("listing_id"))
    neg = pd.read_parquet(C.INTERIM / "neg_topics.parquet", columns=["review_id", "topic"])
    neg = neg[neg["topic"] != "Other"].drop_duplicates().merge(rev, on="review_id")
    site_k = pd.read_csv(C.OUT / "shrinkage_strength.csv").set_index("topic")["k_listing"]

    def area_rate(y, nn, areas, k_area=300.0):
        A = pd.DataFrame({"a": areas, "y": y, "n": nn}).groupby("a").sum()
        city = y.sum() / nn.sum()
        return ((A["y"] + city * k_area) / (A["n"] + k_area)).reindex(areas).to_numpy(), city

    rows = []
    for topic, g in neg.groupby("topic"):
        y = g.groupby(["listing_id", "period"]).size().unstack(fill_value=0).reindex(n.index, fill_value=0)
        y = {p: y.get(p, pd.Series(0, index=n.index)).to_numpy() for p in ("train", "val", "test")}
        nn = {p: n[p].to_numpy() for p in ("train", "val", "test")}
        areas = n["area"].to_numpy()
        # 1. choose k on the validation period
        m1, _ = area_rate(y["train"], nn["train"], areas)
        use = (nn["train"] >= 1) & (nn["val"] >= 5)
        truth = y["val"][use] / nn["val"][use]
        err = [np.average(((y["train"][use] + k * m1[use]) / (nn["train"][use] + k) - truth) ** 2, weights=nn["val"][use]) for k in GRID]
        k = int(GRID[int(np.argmin(err))])
        # 2. refit on train + validation with that k, test on the later period
        y12, n12 = y["train"] + y["val"], nn["train"] + nn["val"]
        m2, city = area_rate(y12, n12, areas)
        use = (n12 >= 1) & (nn["test"] >= 5)
        truth = y["test"][use] / nn["test"][use]
        w = nn["test"][use]
        est = {"raw share": y12[use] / n12[use], "city rate": np.full(use.sum(), city), "neighbourhood rate": m2[use],
               "regularized (k from validation)": (y12[use] + k * m2[use]) / (n12[use] + k)}
        for name, p in est.items():
            rows.append({"topic": topic, "estimate": name, "test_mse_x1e4": np.average((p - truth) ** 2, weights=w) * 1e4,
                         "k_validation": k, "k_site_max_likelihood": site_k.get(topic, np.nan), "listings": int(use.sum())})
    out = pd.DataFrame(rows)
    out.to_csv(C.OUT / "syllabus_ridge_rates.csv", index=False)
    summ = out.groupby("estimate")["test_mse_x1e4"].mean().to_frame("mean_test_mse_x1e4")
    wins = out.loc[out.groupby("topic")["test_mse_x1e4"].idxmin(), "estimate"].value_counts()
    summ["topics_where_best"] = wins.reindex(summ.index).fillna(0).astype(int)
    summ.to_csv(C.OUT / "syllabus_ridge_summary.csv")
    print(summ.round(3).to_string())
    ks = out.drop_duplicates("topic")[["topic", "k_validation", "k_site_max_likelihood", "listings"]]
    print(ks.round(0).to_string(index=False))
    print("median k (validation):", ks.k_validation.median(), " median k (site):", round(ks.k_site_max_likelihood.median()))


if __name__ == "__main__":
    for b in (sys.argv[1:] or ["lda", "ridge"]):
        {"lda": lda, "ridge": ridge}[b]()
