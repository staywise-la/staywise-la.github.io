"""Steps C and B: fair complaint rates (shrinkage) and what hurts ratings most.

C. Fair complaint rates (beta-binomial empirical Bayes)
   "1 of 5 reviews mentions noise" is not a 20% noise problem. For each topic we
   model  y_listing ~ BetaBinomial(n_listing, m_area * k, (1 - m_area) * k):
   a listing's true rate is drawn around its neighbourhood's rate m_area, and k
   (fitted by maximum likelihood, one per topic) says how tightly. The shrunk
   share is the posterior mean (y + m*k) / (n + k): few reviews -> close to the
   area, many reviews -> close to the listing's own share. A listing is flagged
   "above typical for its area" when P(true rate > area rate | data) > 0.9 and at least 3 of its reviews mention it.
   Area rates are shrunk toward the city rate the same way.

B. Drivers (Lasso + bootstrap)
   For the overall rating and each sub-score, regress the listing's score on its
   complaint shares (share of its reviews that mention each topic). Lasso picks
   the penalty by 5-fold CV; 95% intervals come from refitting on bootstrap
   resamples of listings. Coefficients are in stars per 10 percentage points.

Writes (data/interim/reviews/)  listing_topics.parquet, area_topics.parquet, listing_reviews.parquet
Writes (reports/review_insights/)  shrinkage_strength.csv, drivers.csv, drivers_fit.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, stats

import rv_common as C

SNAPSHOT = "2026-09-14"
MIN_REVIEWS_DRIVERS = 10
N_BOOT = 500
SCORES = {"rating": "review_scores_rating", "cleanliness": "review_scores_cleanliness",
          "accuracy": "review_scores_accuracy", "checkin": "review_scores_checkin",
          "communication": "review_scores_communication", "location": "review_scores_location",
          "value": "review_scores_value"}


def fit_k(y: np.ndarray, n: np.ndarray, m: np.ndarray) -> float:
    """Maximum-likelihood prior strength k of the beta-binomial (prior mean m is given)."""
    m = np.clip(m, 1e-6, 1 - 1e-6)

    def nll(log_k: float) -> float:
        k = np.exp(log_k)
        return -stats.betabinom.logpmf(y, n, m * k, (1 - m) * k).sum()

    res = optimize.minimize_scalar(nll, bounds=(np.log(0.5), np.log(5000)), method="bounded")
    return float(np.exp(res.x))


def listing_review_counts() -> pd.DataFrame:
    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(C.SINCE))],
                        columns=["review_id", "listing_id", "translated", "text_en"])
    s = s[s["text_en"].notna()]
    r = s.groupby("review_id").agg(listing_id=("listing_id", "first"), translated=("translated", "any"))
    return r.groupby("listing_id").agg(n=("translated", "size"), n_translated=("translated", "sum")).reset_index()


def main() -> None:
    rng = np.random.default_rng(C.SEED)
    listings = pd.read_parquet(C.PROCESSED / "listings", filters=[("snapshot_date", "=", SNAPSHOT)],
                               columns=["id", "neighbourhood_cleansed", *SCORES.values()])
    listings = listings.rename(columns={"id": "listing_id", "neighbourhood_cleansed": "area"})
    listings["listing_id"] = listings["listing_id"].astype("int64")
    nrev = listing_review_counts()
    nrev["listing_id"] = nrev["listing_id"].astype("int64")
    L = listings.merge(nrev, on="listing_id", how="inner")
    L.to_parquet(C.INTERIM / "listing_reviews.parquet", index=False)
    print(f"{len(L):,} listings with reviews since {C.SINCE}; {int(L.n.sum()):,} reviews", flush=True)

    neg = pd.read_parquet(C.INTERIM / "neg_topics.parquet", columns=["review_id", "listing_id", "topic"])
    neg = neg[neg["topic"] != "Other"].drop_duplicates(["review_id", "topic"])
    neg["listing_id"] = neg["listing_id"].astype("int64")
    topics = sorted(neg["topic"].unique())
    Y = (neg.groupby(["listing_id", "topic"]).size().unstack(fill_value=0)
            .reindex(index=L["listing_id"], columns=topics, fill_value=0))
    n = L["n"].to_numpy()
    area = L["area"].to_numpy()

    # ---- C. shrinkage -----------------------------------------------------
    A = pd.DataFrame(Y.to_numpy(), columns=topics).assign(area=area, n=n).groupby("area").sum()
    rows, area_rows, strength = [], [], []
    for t in topics:
        y = Y[t].to_numpy()
        city = y.sum() / n.sum()
        k_area = fit_k(A[t].to_numpy(), A["n"].to_numpy(), np.full(len(A), city))
        m_area = (A[t] + city * k_area) / (A["n"] + k_area)            # shrunk area rate
        m = m_area.reindex(area).to_numpy()
        k = fit_k(y, n, m)
        a_post, b_post = y + m * k, (n - y) + (1 - m) * k
        rows.append(pd.DataFrame({
            "listing_id": L["listing_id"].to_numpy(), "topic": t, "n": n, "y": y,
            "share_raw": y / n, "share": a_post / (a_post + b_post), "area_share": m,
            "p_above": stats.beta.sf(m, a_post, b_post),
        }))
        area_rows.append(pd.DataFrame({"area": A.index, "topic": t, "n": A["n"].to_numpy(), "y": A[t].to_numpy(),
                                       "share_raw": (A[t] / A["n"]).to_numpy(), "share": m_area.to_numpy(),
                                       "city_share": city}))
        strength.append({"topic": t, "city_share": city, "k_listing": k, "k_area": k_area,
                         "reviews_for_half_weight": k})
    LT = pd.concat(rows, ignore_index=True)
    LT["above_area"] = (LT["p_above"] > 0.9) & (LT["y"] >= 3)
    LT.to_parquet(C.INTERIM / "listing_topics.parquet", index=False)
    pd.concat(area_rows, ignore_index=True).to_parquet(C.INTERIM / "area_topics.parquet", index=False)
    st = pd.DataFrame(strength).sort_values("city_share", ascending=False)
    st.to_csv(C.OUT / "shrinkage_strength.csv", index=False)
    print(st.round(4).to_string(index=False))
    print(f"flagged above area: {int(LT.above_area.sum()):,} listing-topic pairs "
          f"in {LT.loc[LT.above_area, 'listing_id'].nunique():,} listings", flush=True)

    # ---- B. drivers ---------------------------------------------------------
    from sklearn.linear_model import Lasso, LassoCV, LinearRegression

    keep = n >= MIN_REVIEWS_DRIVERS
    X_all = (Y.to_numpy() / n[:, None] * 10)[keep]          # unit: 10 percentage points of reviews
    out, fits = [], []
    for name, col in SCORES.items():
        yv = pd.to_numeric(L.loc[keep, col], errors="coerce").to_numpy(dtype=float)
        ok = ~np.isnan(yv)
        X, yv = X_all[ok], yv[ok]
        cv = LassoCV(cv=5, random_state=C.SEED, alphas=40).fit(X, yv)
        ols = LinearRegression().fit(X, yv)
        boot = np.empty((N_BOOT, X.shape[1]))
        for b in range(N_BOOT):
            i = rng.integers(0, len(yv), len(yv))
            boot[b] = Lasso(alpha=cv.alpha_, max_iter=5000).fit(X[i], yv[i]).coef_
        lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
        for j, t in enumerate(topics):
            out.append({"score": name, "topic": t, "coef": cv.coef_[j], "ci_low": lo[j], "ci_high": hi[j],
                        "ols_coef": ols.coef_[j], "mean_share": X[:, j].mean() / 10})
        fits.append({"score": name, "listings": int(len(yv)), "alpha": cv.alpha_, "r2_lasso": cv.score(X, yv),
                     "r2_ols": ols.score(X, yv), "mean_score": yv.mean(), "sd_score": yv.std()})
        print(fits[-1], flush=True)
    D = pd.DataFrame(out)
    D.to_csv(C.OUT / "drivers.csv", index=False)
    pd.DataFrame(fits).to_csv(C.OUT / "drivers_fit.csv", index=False)
    print(D[D.score == "rating"].sort_values("coef").round(3).to_string(index=False))


if __name__ == "__main__":
    main()
