"""Step 1: neighbourhood features, choice of K, baseline vs. ours, final market types.

Outputs (reports/market_map/):
  k_selection.csv     silhouette (95% CI), bootstrap stability and GMM BIC for K = 2..10
  evaluation.csv      baseline / first pass / ours at the chosen K: silhouette, stability, quarter-to-quarter ARI
  sensitivity.csv     drop-one-feature agreement with the full solution
  areas.csv           one row per neighbourhood with listings: features, market type, confidence
  type_profiles.csv   one row per market type
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_samples
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

import mm_common as C
from airbnb.evaluate import bootstrap_ci

K = 5                 # chosen from k_selection.csv (see the README and the report)
KS = range(2, 11)
B_SELECT, B_FINAL = 100, 200


def kmeans(Z: np.ndarray, k: int, n_init: int = 50) -> np.ndarray:
    return KMeans(k, n_init=n_init, random_state=C.SEED).fit_predict(Z)


def silhouette_ci(Z: np.ndarray, labels: np.ndarray) -> tuple[float, float, float]:
    s = silhouette_samples(Z, labels)
    lo, hi = bootstrap_ci(s, seed=C.SEED)
    return float(s.mean()), lo, hi


def methods(f: pd.DataFrame) -> dict[str, np.ndarray]:
    """The three feature spaces compared. Each returns the matrix K-means runs on.

    Raw medians can be missing in a bootstrap resample (e.g. an area whose few short stays
    all drop out); the raw methods fill those with the column median, as a plain pipeline would.
    """
    raw = C.model_matrix(f, C.BASELINE_FEATURES)
    raw = raw.fillna(raw.median())
    first = raw.assign(med_price_short=np.log(raw["med_price_short"]))   # the first-pass notebook logged price
    return {
        "baseline: K-means on raw features": raw.to_numpy(),
        "first pass: standardized raw features": StandardScaler().fit_transform(first),
        "ours: shrunk features + price index, standardized": StandardScaler().fit_transform(C.model_matrix(f)),
    }


def main() -> dict:
    t = C.listing_table(C.SNAP)
    feats = C.area_features(t)
    big = feats.index[feats["n_listings"] >= C.MIN_LISTINGS]
    fb = feats.loc[big]
    assert not C.model_matrix(fb, C.FEATURES + C.BASELINE_FEATURES).isna().any().any()
    print(f"{len(feats)} areas with listings; {len(big)} with >= {C.MIN_LISTINGS} ({fb.n_listings.sum() / len(t):.1%} of listings)")

    # One set of listing resamples, reused by every method and every K.
    boots = [C.area_features(tb).loc[big] for tb in C.bootstrap_listings(t, big, B_FINAL)]

    # ---- K selection (ours) ----
    Z = methods(fb)["ours: shrunk features + price index, standardized"]
    Zb = [StandardScaler().fit_transform(C.model_matrix(b)) for b in boots[:B_SELECT]]
    rows = []
    for k in KS:
        lab = kmeans(Z, k)
        s, lo, hi = silhouette_ci(Z, lab)
        ari = np.array([adjusted_rand_score(lab, kmeans(z, k, 10)) for z in Zb])
        row = {"k": k, "silhouette": s, "sil_ci_low": lo, "sil_ci_high": hi,
               "stability_ari_median": np.median(ari), "stability_ari_p05": np.quantile(ari, 0.05),
               "stability_ari_p95": np.quantile(ari, 0.95), "smallest_cluster": np.bincount(lab).min()}
        for cov in ("diag", "full"):
            gm = GaussianMixture(k, covariance_type=cov, n_init=5, reg_covar=1e-3, random_state=C.SEED).fit(Z)
            row[f"gmm_bic_{cov}"] = gm.bic(Z)
        row["ari_kmeans_vs_gmm_diag"] = adjusted_rand_score(
            lab, GaussianMixture(k, covariance_type="diag", n_init=5, reg_covar=1e-3, random_state=C.SEED).fit_predict(Z))
        rows.append(row)
        print(f"  k={k}: silhouette {s:.3f} [{lo:.3f}, {hi:.3f}], stability median ARI {row['stability_ari_median']:.2f}")
    ksel = pd.DataFrame(rows)
    ksel.to_csv(C.OUT / "k_selection.csv", index=False, float_format="%.4f")

    # ---- baseline vs. first pass vs. ours at K ----
    quarters = {s: C.area_features(C.listing_table(s)) for s in C.PRICED_SNAPS[:-1]}
    ev, full_labels = [], {}
    for name, M in methods(fb).items():
        lab = kmeans(M, K)
        full_labels[name] = lab
        Zs = StandardScaler().fit_transform(M) if name.startswith("baseline") else M   # judge separation on a common scale
        s, lo, hi = silhouette_ci(Zs, lab)
        ari = np.array([adjusted_rand_score(lab, kmeans(methods(b)[name], K, 10)) for b in boots])
        q_ari = []
        for s_, fq in quarters.items():
            common = fq.index[fq["n_listings"] >= C.MIN_LISTINGS].intersection(big)
            lab_q = kmeans(methods(fq.loc[common])[name], K)
            q_ari.append(adjusted_rand_score(pd.Series(lab, index=big)[common], lab_q))
        ev.append({"method": name, "k": K, "silhouette": s, "sil_ci_low": lo, "sil_ci_high": hi,
                   "stability_ari_mean": ari.mean(), "stability_ari_p025": np.quantile(ari, 0.025),
                   "stability_ari_p975": np.quantile(ari, 0.975), "quarter_ari_mar": q_ari[0], "quarter_ari_jun": q_ari[1],
                   "smallest_cluster": np.bincount(lab).min()})
        print(f"  {name}: silhouette {s:.3f} [{lo:.3f}, {hi:.3f}], stability {ari.mean():.2f} "
              f"[{np.quantile(ari, .025):.2f}, {np.quantile(ari, .975):.2f}], quarters {q_ari[0]:.2f} / {q_ari[1]:.2f}")
    ev = pd.DataFrame(ev)
    ev.to_csv(C.OUT / "evaluation.csv", index=False, float_format="%.4f")

    # ---- final market types ----
    lab = full_labels["ours: shrunk features + price index, standardized"]
    scaler = StandardScaler().fit(C.model_matrix(fb))
    zc = pd.DataFrame(scaler.transform(C.model_matrix(fb)), index=big, columns=C.FEATURES).groupby(lab).mean()
    names = C.name_clusters(zc)
    centres = scaler.inverse_transform(zc.to_numpy())
    feats["market_type"], feats["confidence"] = None, None
    feats.loc[big, "market_type"] = [names[k] for k in lab]
    feats.loc[big, "confidence"] = "high"
    small = feats.index[(feats["n_listings"] >= C.MIN_ASSIGN) & (feats["n_listings"] < C.MIN_LISTINGS)]
    if len(small):
        zs = scaler.transform(C.model_matrix(feats.loc[small]))
        nearest = ((zs[:, None, :] - zc.to_numpy()[None]) ** 2).sum(-1).argmin(1)
        feats.loc[small, "market_type"] = [names[zc.index[i]] for i in nearest]
        feats.loc[small, "confidence"] = "low"
    print(f"typed areas: {len(big)} high confidence, {len(small)} low confidence (10-29 listings), "
          f"{(feats.n_listings < C.MIN_ASSIGN).sum()} not enough data (< {C.MIN_ASSIGN})")

    # ---- drop-one-feature sensitivity ----
    sens = []
    for f_ in C.FEATURES:
        cols = [c for c in C.FEATURES if c != f_]
        sens.append({"dropped": f_, "ari_vs_full": adjusted_rand_score(lab, kmeans(StandardScaler().fit_transform(fb[cols]), K))})
    pd.DataFrame(sens).sort_values("ari_vs_full").to_csv(C.OUT / "sensitivity.csv", index=False, float_format="%.4f")

    # ---- tables ----
    feats.to_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    keep = ["group", "n_listings", "market_type", "confidence", "price_vs_la", "n_priced", "med_price_short", "n_price_short",
            "short_stay_share", "entire_home_share", "private_room_share", "pro_host_share", "pool_share", "beach_share",
            "mean_guests", "mean_rating", "short_stay_share_raw", "hsr_share_short"]
    feats[keep].to_csv(C.OUT / "areas.csv", float_format="%.4f")

    typed = feats[feats["confidence"] == "high"]
    prof = typed.groupby("market_type").apply(lambda g: pd.Series({
        "n_areas": len(g), "n_listings": int(g.n_listings.sum()),
        "price_vs_la_pct": (np.exp(g.price_vs_la.median()) - 1) * 100,
        "med_price_short": g.med_price_short.median(),
        **{c: g[c].median() for c in ["short_stay_share", "entire_home_share", "private_room_share", "pro_host_share",
                                       "pool_share", "beach_share", "mean_guests", "mean_rating"]},
        "city_of_la_areas": (g.group == C.CITY).mean(),
        "examples": "; ".join(g.sort_values("n_listings", ascending=False).index[:6]),
    }), include_groups=False).reindex(C.TYPES)
    prof.to_csv(C.OUT / "type_profiles.csv", float_format="%.4f")
    print(prof[["n_areas", "n_listings", "price_vs_la_pct", "short_stay_share", "pool_share", "beach_share", "pro_host_share"]].round(2))
    return {"feats": feats, "ksel": ksel, "evaluation": ev, "profiles": prof, "centres": pd.DataFrame(centres, columns=C.FEATURES, index=[names[k] for k in zc.index])}


if __name__ == "__main__":
    main()
