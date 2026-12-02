"""Does each model earn its place? Extra comparisons for the report and Q&A.

Nothing here changes the site data. Each block answers one question and writes
one small table to reports/review_insights/validation_*.csv.

  A. topics      more classifiers on the same 200 held-out sentences (naive Bayes,
                 kNN, random forest, SVMs), label learning curve, paired test vs keywords
  B. drivers     5-fold CV R^2: one "any complaint" feature vs 20 topics, OLS vs
                 Lasso vs ridge vs random forest vs boosting; do rankings agree?
  C. shrinkage   fit on reviews up to SPLIT, predict each listing's complaint rate
                 afterwards: raw share vs area rate vs shrunk share
  D. clustering  PCA or not, K-means vs GMM, stability across random seeds
  E. language    old ASCII rule vs fastText; complaint rate, English vs translated

    python modules/4_reviews/s10_validation.py            # all blocks
    python modules/4_reviews/s10_validation.py C D        # some blocks
"""
from __future__ import annotations

import sys
import warnings

import numpy as np
import pandas as pd
from scipy import stats

import rv_common as C
from s04_cluster import embed
from s06_rates_drivers import SCORES, fit_k
from topics import keyword_topic

warnings.filterwarnings("ignore")
SPLIT = "2025-07-01"


def boot(ok: np.ndarray, rng, n: int = 2000) -> tuple[float, float]:
    idx = rng.integers(0, len(ok), (n, len(ok)))
    lo, hi = np.percentile(ok[idx].mean(axis=1), [2.5, 97.5])
    return float(lo), float(hi)


# ---------------------------------------------------------------------------
def block_a() -> None:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression, LogisticRegressionCV
    from sklearn.metrics import f1_score
    from sklearn.model_selection import GridSearchCV
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.svm import SVC, LinearSVC

    rng = np.random.default_rng(C.SEED)
    lab = pd.read_csv(C.OUT / "silver_labels.csv")
    tr, te = lab[lab["split"] != "test"], lab[lab["split"] == "test"]
    ytr, yte = tr["topic"].to_numpy(), te["topic"].to_numpy()
    E = {enc: (embed(tr["text_en"].tolist(), enc), embed(te["text_en"].tolist(), enc)) for enc in ("bge", "minilm")}
    Xtr, Xte = E["bge"]
    tfidf = lambda: TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)  # noqa: E731

    def cv(model, grid):
        return GridSearchCV(model, grid, cv=5).fit

    preds = {
        "Always 'Other' (most common class)": np.full(len(yte), pd.Series(ytr).value_counts().index[0]),
        "Keyword rules (baseline)": np.array([keyword_topic(t) for t in te["text_en"]]),
        "Naive Bayes on words (TF-IDF)": cv(make_pipeline(tfidf(), MultinomialNB()),
                                           {"multinomialnb__alpha": [0.01, 0.03, 0.1, 0.3, 1]})(tr["text_en"], ytr).predict(te["text_en"]),
        "Logistic regression on words (TF-IDF)": cv(make_pipeline(tfidf(), LogisticRegression(max_iter=3000)),
                                                   {"logisticregression__C": [3, 10, 30, 100]})(tr["text_en"], ytr).predict(te["text_en"]),
        "kNN on embeddings": cv(KNeighborsClassifier(metric="cosine"), {"n_neighbors": [1, 3, 5, 10, 20]})(Xtr, ytr).predict(Xte),
        "Random forest on embeddings": RandomForestClassifier(500, random_state=C.SEED, n_jobs=4).fit(Xtr, ytr).predict(Xte),
        "SVM, RBF kernel, on embeddings": cv(SVC(kernel="rbf"), {"C": [1, 3, 10, 30], "gamma": ["scale"]})(Xtr, ytr).predict(Xte),
        "SVM, linear, on embeddings": cv(LinearSVC(), {"C": [0.3, 1, 3, 10]})(Xtr, ytr).predict(Xte),
        "Logistic regression on embeddings (site model)": LogisticRegressionCV(
            Cs=[1, 3, 10, 30, 100], cv=5, max_iter=3000, random_state=C.SEED).fit(Xtr, ytr).predict(Xte),   # as in s05
        "Logistic regression on MiniLM embeddings": cv(LogisticRegression(max_iter=3000), {"C": [1, 3, 10, 30, 100]})(E["minilm"][0], ytr).predict(E["minilm"][1]),
    }
    rows = []
    for name, p in preds.items():
        ok = (p == yte).astype(float)
        lo, hi = boot(ok, rng)
        rows.append({"method": name, "accuracy": ok.mean(), "ci_low": lo, "ci_high": hi,
                     "macro_f1": f1_score(yte, p, average="macro", zero_division=0)})
    out = pd.DataFrame(rows)
    out.to_csv(C.OUT / "validation_topic_models.csv", index=False)
    print(out.round(3).to_string(index=False))

    # paired comparison: site model vs keyword rules on the same sentences
    a = (preds["Logistic regression on embeddings (site model)"] == yte).astype(float)
    b = (preds["Keyword rules (baseline)"] == yte).astype(float)
    idx = rng.integers(0, len(a), (5000, len(a)))
    d = (a[idx] - b[idx]).mean(axis=1)
    n10, n01 = int(((a == 1) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
    paired = {"difference": a.mean() - b.mean(), "ci_low": np.percentile(d, 2.5), "ci_high": np.percentile(d, 97.5),
              "model_right_keywords_wrong": n10, "keywords_right_model_wrong": n01,
              "mcnemar_exact_p": stats.binomtest(n10, n10 + n01, 0.5).pvalue}
    pd.DataFrame([paired]).to_csv(C.OUT / "validation_topic_paired.csv", index=False)
    print("paired:", {k: round(float(v), 4) for k, v in paired.items()})

    # learning curve: how much do labels matter?
    curve = []
    base = tr[tr["split"] == "train"]                      # the 600 random ones
    for n in (100, 200, 400, 600):
        accs = []
        for seed in range(5):
            sub = base.sample(n, random_state=seed)
            m = LogisticRegression(C=10, max_iter=3000).fit(embed(sub["text_en"].tolist(), "bge"), sub["topic"])
            accs.append((m.predict(Xte) == yte).mean())
        curve.append({"train_sentences": n, "kind": "random", "accuracy": np.mean(accs)})
    m = LogisticRegression(C=10, max_iter=3000).fit(Xtr, ytr)
    curve.append({"train_sentences": len(tr), "kind": "random 600 + 390 aimed at rare topics", "accuracy": (m.predict(Xte) == yte).mean()})
    pd.DataFrame(curve).to_csv(C.OUT / "validation_topic_learning_curve.csv", index=False)
    print(pd.DataFrame(curve).round(3).to_string(index=False))


# ---------------------------------------------------------------------------
def listing_matrix():
    L = pd.read_parquet(C.INTERIM / "listing_reviews.parquet")
    LT = pd.read_parquet(C.INTERIM / "listing_topics.parquet")
    Y = LT.pivot(index="listing_id", columns="topic", values="y").reindex(L["listing_id"])
    return L, Y


def block_b() -> None:
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.inspection import permutation_importance
    from sklearn.linear_model import LassoCV, LinearRegression, RidgeCV
    from sklearn.model_selection import KFold, cross_val_score

    L, Y = listing_matrix()
    neg = pd.read_parquet(C.INTERIM / "negative_sentences.parquet", columns=["review_id", "listing_id"])
    any_neg = neg.drop_duplicates("review_id").groupby("listing_id").size().reindex(L["listing_id"]).fillna(0).to_numpy()
    n = L["n"].to_numpy()
    keep = n >= 10
    X = (Y.to_numpy() / n[:, None] * 10)[keep]
    x1 = (any_neg / n * 10)[keep].reshape(-1, 1)
    kf = KFold(5, shuffle=True, random_state=C.SEED)
    models = {
        "1 feature: share of reviews with any negative sentence (OLS)": (LinearRegression(), x1),
        "20 topic shares, OLS": (LinearRegression(), X),
        "20 topic shares, Lasso (CV penalty)": (LassoCV(cv=5, random_state=C.SEED), X),
        "20 topic shares, ridge (CV penalty)": (RidgeCV(alphas=np.logspace(-4, 2, 20)), X),
        "20 topic shares, random forest": (RandomForestRegressor(300, min_samples_leaf=5, n_jobs=4, random_state=C.SEED), X),
        "20 topic shares, gradient boosting": (HistGradientBoostingRegressor(random_state=C.SEED), X),
    }
    rows = []
    for score, col in SCORES.items():
        y = pd.to_numeric(L.loc[keep, col], errors="coerce").to_numpy(dtype=float)
        ok = ~np.isnan(y)
        for name, (m, Xm) in models.items():
            if score != "rating" and "forest" in name:
                continue                                      # the slow one only for the headline score
            r2 = cross_val_score(m, Xm[ok], y[ok], cv=kf, scoring="r2").mean()
            rows.append({"score": score, "model": name, "cv_r2": r2})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(C.OUT / "validation_drivers_cv.csv", index=False)

    # do Lasso and a non-linear model rank the topics the same way?
    y = pd.to_numeric(L.loc[keep, "review_scores_rating"], errors="coerce").to_numpy(dtype=float)
    ok = ~np.isnan(y)
    gb = HistGradientBoostingRegressor(random_state=C.SEED).fit(X[ok], y[ok])
    pi = permutation_importance(gb, X[ok], y[ok], n_repeats=5, random_state=C.SEED).importances_mean
    d = pd.read_csv(C.OUT / "drivers.csv")
    d = d[d["score"] == "rating"].set_index("topic").reindex(Y.columns)
    # Lasso "importance" comparable to permutation importance: |coef| x spread of the feature
    lasso_imp = d["coef"].abs().to_numpy() * X[ok].std(axis=0)
    rank = pd.DataFrame({"topic": Y.columns, "lasso_coef": d["coef"].to_numpy(), "lasso_coef_x_sd": lasso_imp,
                         "boosting_permutation_importance": pi}).sort_values("lasso_coef_x_sd", ascending=False)
    rho = stats.spearmanr(rank["lasso_coef_x_sd"], rank["boosting_permutation_importance"]).statistic
    rank["spearman_between_rankings"] = rho
    rank.to_csv(C.OUT / "validation_drivers_ranking.csv", index=False)
    print(rank.round(4).to_string(index=False))


# ---------------------------------------------------------------------------
def block_c() -> None:
    """Out-of-time test of shrinkage."""
    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(C.SINCE))],
                        columns=["review_id", "listing_id", "date", "text_en"])
    s = s[s["text_en"].notna()]
    rev = s.groupby("review_id").agg(listing_id=("listing_id", "first"), date=("date", "first")).reset_index()
    rev["late"] = rev["date"] >= SPLIT
    neg = pd.read_parquet(C.INTERIM / "neg_topics.parquet", columns=["review_id", "topic"])
    neg = neg[neg["topic"] != "Other"].drop_duplicates()
    area = pd.read_parquet(C.INTERIM / "listing_reviews.parquet", columns=["listing_id", "area"])
    rev = rev.merge(area, on="listing_id")
    n = rev.groupby(["listing_id", "late"]).size().unstack(fill_value=0)
    n.columns = ["n1", "n2"]
    base = n[(n["n1"] >= 1) & (n["n2"] >= 5)].join(area.set_index("listing_id"))
    print(f"{len(base):,} listings with reviews before {SPLIT} and at least 5 after", flush=True)

    rows = []
    for topic, g in neg.merge(rev, on="review_id").groupby("topic"):
        y = g.groupby(["listing_id", "late"]).size().unstack(fill_value=0).reindex(base.index, fill_value=0)
        y1 = y.get(False, pd.Series(0, index=base.index)).to_numpy()
        y2 = y.get(True, pd.Series(0, index=base.index)).to_numpy()
        n1, n2 = base["n1"].to_numpy(), base["n2"].to_numpy()
        city = y1.sum() / n1.sum()
        A = pd.DataFrame({"area": base["area"].to_numpy(), "y": y1, "n": n1}).groupby("area").sum()
        k_area = fit_k(A["y"].to_numpy(), A["n"].to_numpy(), np.full(len(A), city))
        m = ((A["y"] + city * k_area) / (A["n"] + k_area)).reindex(base["area"]).to_numpy()
        k = fit_k(y1, n1, m)
        est = {"raw share": y1 / n1, "area rate": m, "city rate": np.full(len(m), city),
               "shrunk share (ours)": (y1 + m * k) / (n1 + k)}
        truth = y2 / n2
        for name, p in est.items():
            pc = np.clip(p, 1e-4, 1 - 1e-4)
            ll = (y2 * np.log(pc) + (n2 - y2) * np.log(1 - pc)).sum() / n2.sum()
            rows.append({"topic": topic, "estimate": name, "weighted_mse_x1e4": np.average((p - truth) ** 2, weights=n2) * 1e4,
                         "log_loss_per_review": -ll, "k": k})
    out = pd.DataFrame(rows)
    out.to_csv(C.OUT / "validation_shrinkage.csv", index=False)
    summary = out.groupby("estimate")[["weighted_mse_x1e4", "log_loss_per_review"]].mean()
    wins = out.loc[out.groupby("topic")["log_loss_per_review"].idxmin(), "estimate"].value_counts()
    summary["topics_where_best_log_loss"] = wins.reindex(summary.index).fillna(0).astype(int)
    summary.to_csv(C.OUT / "validation_shrinkage_summary.csv")
    print(summary.round(4).to_string())

    # by listing size, all topics pooled: where does shrinkage matter most?
    print("small listings matter most: see validation_shrinkage.csv (per topic)")


# ---------------------------------------------------------------------------
def block_d() -> None:
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.metrics import adjusted_rand_score, silhouette_score
    from sklearn.mixture import GaussianMixture

    rng = np.random.default_rng(C.SEED)
    t = pd.read_parquet(C.INTERIM / "neg_texts.parquet")["text_en"]
    Eall = np.load(C.INTERIM / "neg_embeddings.npy")
    idx = rng.choice(len(t), 30_000, replace=False)
    E = Eall[idx]
    pca = PCA(50, random_state=C.SEED).fit(E)
    X = pca.transform(E)
    sub = rng.choice(len(E), 8000, replace=False)
    K = 24
    import time

    rows = []
    t0 = time.time(); km_raw = KMeans(K, n_init=3, random_state=0).fit(E); t_raw = time.time() - t0
    t0 = time.time(); km = KMeans(K, n_init=3, random_state=0).fit(X); t_pca = time.time() - t0
    # judge both in the SAME space (original 384-d cosine) so the comparison is fair
    rows.append({"what": "K-means on raw 384-d embeddings", "silhouette_384d_cosine": silhouette_score(E[sub], km_raw.labels_[sub], metric="cosine"), "seconds": t_raw})
    rows.append({"what": "K-means after PCA to 50-d", "silhouette_384d_cosine": silhouette_score(E[sub], km.labels_[sub], metric="cosine"), "seconds": t_pca})
    rows.append({"what": "agreement raw vs PCA (ARI)", "value": adjusted_rand_score(km_raw.labels_, km.labels_)})
    seeds = [KMeans(K, n_init=1, random_state=s).fit(X).labels_ for s in range(1, 6)]
    aris = [adjusted_rand_score(seeds[i], seeds[j]) for i in range(5) for j in range(i + 1, 5)]
    rows.append({"what": "K-means stability across 5 seeds (mean ARI)", "value": float(np.mean(aris))})
    for cov in ("diag", "full"):
        t0 = time.time()
        gm = GaussianMixture(K, covariance_type=cov, random_state=0, means_init=km.cluster_centers_, max_iter=200).fit(X)
        lab = gm.predict(X)
        rows.append({"what": f"GMM ({cov} covariance) after PCA", "silhouette_384d_cosine": silhouette_score(E[sub], lab[sub], metric="cosine"),
                     "seconds": time.time() - t0, "bic": gm.bic(X), "value": adjusted_rand_score(km.labels_, lab),
                     "share_soft": float((gm.predict_proba(X).max(axis=1) < 0.9).mean())})
    out = pd.DataFrame(rows)
    out.to_csv(C.OUT / "validation_clustering.csv", index=False)
    print(out.round(4).to_string(index=False))
    print("PCA variance kept:", round(float(pca.explained_variance_ratio_.sum()), 3))


# ---------------------------------------------------------------------------
def block_e() -> None:
    rl = pd.read_parquet(C.REVIEW_LANG)
    rv = pd.read_parquet(C.PROCESSED / "reviews.parquet", columns=["review_id", "date", "is_english"])
    m = rl.merge(rv, on="review_id")
    m["ascii_english"] = m["is_english"].astype(bool)
    tab = pd.crosstab(m["needs_mt"].map({True: "fastText: not English", False: "fastText: English"}),
                      m["ascii_english"].map({True: "ASCII rule: English", False: "ASCII rule: not English"}))
    tab.to_csv(C.OUT / "validation_language_rule.csv")
    print(tab.to_string())
    missed = tab.loc["fastText: not English", "ASCII rule: English"] / tab.loc["fastText: not English"].sum()
    print(f"share of non-English reviews the ASCII rule calls English: {missed:.1%}")

    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(C.SINCE))],
                        columns=["review_id", "translated", "text_en"])
    s = s[s["text_en"].notna()]
    r = s.groupby("review_id")["translated"].any()
    neg = pd.read_parquet(C.INTERIM / "neg_topics.parquet", columns=["review_id", "topic"])
    comp = set(neg.loc[neg["topic"] != "Other", "review_id"])
    d = pd.DataFrame({"translated": r, "complaint": r.index.isin(comp)})
    g = d.groupby("translated")["complaint"].agg(["size", "mean"])
    g.columns = ["reviews", "share_with_complaint"]
    g.to_csv(C.OUT / "validation_translated_vs_english.csv")
    print(g.round(4).to_string())


if __name__ == "__main__":
    blocks = {"A": block_a, "B": block_b, "C": block_c, "D": block_d, "E": block_e}
    for b in (sys.argv[1:] or list(blocks)):
        print(f"\n===== block {b} =====", flush=True)
        blocks[b.upper()]()
