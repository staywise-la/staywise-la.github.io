"""Step 3: do local rules shape the market? A look at the City of LA line.

The City of LA only allows stays under 30 nights in a host's registered primary home
(Home-Sharing Ordinance; the listing shows an "HSR..." number). Most cities around it
have different rules. If rules matter, the short-stay share should jump at the city line
while the housing stays the same. Areas on both sides of the line touch, so this is a
regression-discontinuity design (RD) in the distance to the line.

Outputs (reports/market_map/):
  city_line_groups.csv    short-stay and HSR shares by official group, 95% CIs
  city_line_bins.csv      binned shares by signed distance to the line (for the figure)
  city_line_rd.csv        jump at the line for the outcome and for housing covariates (balance check)
  city_line_placebo.csv   fake lines inside each side, and gaps across other borders
  official_groups.csv     agreement (ARI) between market types and official groups, permutation p
This is an association with a sharp, local design, not a proof that the rules cause the gap.
"""
from __future__ import annotations

import collections

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.metrics import adjusted_rand_score

import mm_common as C
from airbnb.evaluate import bootstrap_ci

BW = 1.0              # km on each side for the local-linear fit
DONUT = 0.15          # km: Inside Airbnb moves each listing up to 150 m, so listings this close
                      # to the line may sit on the wrong side; they are left out of the fit
BIN, REACH = 0.25, 3.0
B = 2000
OUTCOMES = {          # column -> label; "short" is the outcome, the rest should NOT jump if the housing is similar
    "short": "Short stays (under 30 nights)",
    "hsr": "Shows a City of LA registration number",
    "entire": "Entire home",
    "guests": "Guests",
    "bedrooms": "Bedrooms",
    "pool": "Pool",
    "pro": "Professional host (10+ listings)",
    "rating": "Rating",
}


def wilson(k: np.ndarray, n: np.ndarray, z: float = 1.96) -> tuple[np.ndarray, np.ndarray]:
    k, n = np.asarray(k, float), np.asarray(n, float)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def side_stats(d: np.ndarray, y: np.ndarray, area: np.ndarray, h: float) -> pd.DataFrame:
    """Per-area weighted sums for a local-linear fit with a triangular kernel."""
    ok = ~np.isnan(y)
    w = np.clip(1 - np.abs(d) / h, 0, None) * ok
    y0 = np.where(ok, y, 0.0)
    df = pd.DataFrame({"area": area, "w": w, "wd": w * d, "wdd": w * d * d, "wy": w * y0, "wdy": w * d * y0})
    return df.groupby("area").sum()


def intercept(s: np.ndarray) -> float:
    """Value at d = 0 of the weighted line, from summed [w, wd, wdd, wy, wdy]."""
    w, wd, wdd, wy, wdy = s
    det = w * wdd - wd * wd
    return (wdd * wy - wd * wdy) / det


def rd_jump(d, y, area, outside, h=BW, cutoff=0.0, donut=DONUT, seed=C.SEED, B=B):
    """Local-linear jump (outside minus inside) at `cutoff`, with a bootstrap over neighbourhoods.

    Listings within `donut` km of the cutoff are dropped and both lines are extended to the cutoff.
    """
    near = (np.abs(d - cutoff) < h) & (np.abs(d - cutoff) >= donut)
    hi = near & (d >= cutoff) if cutoff != 0 else near & outside
    lo = near & (d < cutoff) if cutoff != 0 else near & ~outside
    S = [side_stats(d[m] - cutoff, y[m], area[m], h) for m in (lo, hi)]
    est = intercept(S[1].sum().to_numpy()) - intercept(S[0].sum().to_numpy())
    rng = np.random.default_rng(seed)
    A = [s.to_numpy() for s in S]
    boots = np.empty(B)
    for b in range(B):
        boots[b] = (intercept(A[1][rng.integers(0, len(A[1]), len(A[1]))].sum(0))
                    - intercept(A[0][rng.integers(0, len(A[0]), len(A[0]))].sum(0)))
    lo_, hi_ = np.nanquantile(boots, [0.025, 0.975])
    return est, lo_, hi_, int(lo.sum()), int(hi.sum()), len(A[0]), len(A[1])


def main() -> None:
    t = C.listing_table(C.SNAP)
    feats = pd.read_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    geo = C.load_geo()
    line = C.city_line_points(geo)
    t["dist"] = C.signed_distance_km(t, line)
    inside = (t["group"] == C.CITY).to_numpy()

    # ---- 1. official groups ----
    rows = []
    big = feats[feats["n_listings"] >= C.MIN_LISTINGS]
    for g, fa in big.groupby("group"):
        tl = t[t["group"] == g]
        s = tl[tl["short"] == 1]
        lo, hi = bootstrap_ci(fa["short_stay_share_raw"].to_numpy(), seed=C.SEED)
        hl, hh = wilson(s["hsr"].sum(), len(s))
        rows.append({"group": g, "areas": len(fa), "listings": len(tl),
                     "area_mean_short_share": fa["short_stay_share_raw"].mean(), "ci_low": lo, "ci_high": hi,
                     "listing_short_share": tl["short"].mean(),
                     "hsr_share_of_short_stays": s["hsr"].mean(), "hsr_ci_low": float(hl), "hsr_ci_high": float(hh)})
    groups = pd.DataFrame(rows)
    groups.to_csv(C.OUT / "city_line_groups.csv", index=False, float_format="%.4f")
    print(groups.round(3).to_string(index=False))

    # ---- 2. binned shares near the line ----
    edges = np.arange(-REACH, REACH + 1e-9, BIN)
    near = np.abs(t["dist"]) < REACH
    tb = t[near].assign(bin=pd.cut(t.loc[near, "dist"], edges, labels=(edges[:-1] + edges[1:]) / 2))
    bins = tb.groupby("bin", observed=True).agg(n=("short", "size"), short=("short", "mean"), entire=("entire", "mean"),
                                                hsr=("hsr", "mean"), pool=("pool", "mean"), guests=("guests", "mean"))
    bins["short_ci_low"], bins["short_ci_high"] = wilson(bins["short"] * bins["n"], bins["n"])
    bins.index = bins.index.astype(float)
    bins.index.name = "km_from_line"
    bins.to_csv(C.OUT / "city_line_bins.csv", float_format="%.4f")

    # ---- 3. jump at the line + covariate balance ----
    d, area = t["dist"].to_numpy(), t["area"].to_numpy()
    rd = []
    for col, label in OUTCOMES.items():
        est, lo, hi, n0, n1, a0, a1 = rd_jump(d, t[col].to_numpy(float), area, ~inside)
        rd.append({"outcome": col, "label": label, "jump": est, "ci_low": lo, "ci_high": hi, "listings_inside": n0,
                   "listings_outside": n1, "areas_inside": a0, "areas_outside": a1, "bandwidth_km": BW, "donut_km": DONUT})
    ent = t["entire"].to_numpy() == 1
    est, lo, hi, n0, n1, a0, a1 = rd_jump(d[ent], t["short"].to_numpy(float)[ent], area[ent], ~inside[ent])
    rd.append({"outcome": "short_entire_homes", "label": "Short stays, entire homes only", "jump": est, "ci_low": lo,
               "ci_high": hi, "listings_inside": n0, "listings_outside": n1, "areas_inside": a0, "areas_outside": a1,
               "bandwidth_km": BW, "donut_km": DONUT})
    for bw, donut in ((0.5, DONUT), (2.0, DONUT), (BW, 0.0), (0.5, 0.0)):
        est, lo, hi, n0, n1, a0, a1 = rd_jump(d, t["short"].to_numpy(float), area, ~inside, h=bw, donut=donut)
        rd.append({"outcome": f"short_bw{bw}_donut{donut}", "label": f"Short stays, {bw} km bandwidth, {donut * 1000:.0f} m donut",
                   "jump": est, "ci_low": lo, "ci_high": hi, "listings_inside": n0, "listings_outside": n1,
                   "areas_inside": a0, "areas_outside": a1, "bandwidth_km": bw, "donut_km": donut})
    rd = pd.DataFrame(rd)
    rd.to_csv(C.OUT / "city_line_rd.csv", index=False, float_format="%.4f")
    print(rd[["outcome", "jump", "ci_low", "ci_high", "listings_inside", "listings_outside"]].round(3).to_string(index=False))

    # ---- 4. placebos ----
    pl = []
    for c in (-2.0, -1.5, 1.5, 2.0):      # fake lines inside the City (c < 0) or outside (c > 0)
        side = inside if c < 0 else ~inside
        est, lo, hi, *_ = rd_jump(d[side], t["short"].to_numpy(float)[side], area[side], None, cutoff=c)
        pl.append({"test": "fake line", "where": f"{abs(c)} km {'inside' if c < 0 else 'outside'} the City",
                   "estimate": est, "ci_low": lo, "ci_high": hi, "n": int(side.sum())})
    # Gaps in short-stay share between the two sides of each shared border (listings within 500 m).
    grp = {f["properties"]["neighbourhood"]: f["properties"]["neighbourhood_group"] for f in geo["features"]}
    pair_pts = collections.defaultdict(list)
    owners = collections.defaultdict(set)
    for f in geo["features"]:
        nm = f["properties"]["neighbourhood"]
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                r = [(round(x, 6), round(y, 6)) for x, y in ring]
                for a, b in zip(r[:-1], r[1:]):
                    owners[tuple(sorted((a, b)))].add(nm)
    for e, o in owners.items():
        if len(o) == 2:
            pair_pts[tuple(sorted(o))].append(np.array(e).mean(0))
    xy = np.c_[t["lon"], t["lat"]] * [C.KM_X, C.KM_Y]
    short = t["short"].to_numpy()
    gaps = []
    for (a_, b_), pts in pair_pts.items():
        sel = np.isin(area, [a_, b_])
        dd, _ = cKDTree(np.vstack(pts) * [C.KM_X, C.KM_Y]).query(xy[sel])
        sa, sb = short[sel][(dd < 0.5) & (area[sel] == a_)], short[sel][(dd < 0.5) & (area[sel] == b_)]
        if len(sa) >= 15 and len(sb) >= 15:
            ia, ib = grp[a_] == C.CITY, grp[b_] == C.CITY
            kind = "across the city line" if ia != ib else ("both inside the City" if ia else "both outside the City")
            gaps.append({"pair": f"{a_} | {b_}", "kind": kind, "gap": abs(sa.mean() - sb.mean())})
    gaps = pd.DataFrame(gaps)
    for kind, g in gaps.groupby("kind"):
        lo, hi = bootstrap_ci(g["gap"].to_numpy(), seed=C.SEED)
        pl.append({"test": "border gap", "where": kind, "estimate": g["gap"].mean(), "ci_low": lo, "ci_high": hi, "n": len(g)})
    pl = pd.DataFrame(pl)
    pl.to_csv(C.OUT / "city_line_placebo.csv", index=False, float_format="%.4f")
    print(pl.round(3).to_string(index=False))

    # ---- 5. market types vs. official groups ----
    typed = feats[feats["confidence"] == "high"]
    ari = adjusted_rand_score(typed["market_type"], typed["group"])
    rng = np.random.default_rng(C.SEED)
    g = typed["group"].to_numpy()
    perm = np.array([adjusted_rand_score(typed["market_type"], rng.permutation(g)) for _ in range(10000)])
    ct = pd.crosstab(typed["market_type"], typed["group"]).reindex(C.TYPES)
    ct.to_csv(C.OUT / "official_groups.csv")
    pd.DataFrame([{"ari": ari, "permutation_p": (1 + (perm >= ari).sum()) / (1 + len(perm)), "permutations": len(perm)}]).to_csv(
        C.OUT / "official_groups_ari.csv", index=False, float_format="%.4f")
    print(f"ARI market types vs official groups: {ari:.3f} (permutation p = {(1 + (perm >= ari).sum()) / (1 + len(perm)):.4f})")
    print(ct)


if __name__ == "__main__":
    main()
