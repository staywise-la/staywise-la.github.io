"""Shared code for Module 3 (market map): paths, neighbourhood features, map geometry, figure style.

Every step script (s01_...s05_) imports this file. Run them in order with run_all.sh.
"""
from __future__ import annotations

import collections
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from airbnb import config
from airbnb.load import load_processed

SEED = config.RANDOM_SEED
SNAP = "2026-09-14"                                  # main snapshot
PRICED_SNAPS = ["2026-03-16", "2026-06-15", SNAP]    # Dec 2025 has no prices
MIN_LISTINGS = 30      # areas with at least this many listings define the market types
MIN_ASSIGN = 10        # areas with 10-29 listings get the nearest type, marked low confidence
CITY = "City of Los Angeles"

OUT = config.REPO_ROOT / "reports" / "market_map"    # small summary tables (committed)
INTERIM = config.INTERIM_DIR / "market_map"          # bulky intermediates (git-ignored)
WEB_IMG = config.REPO_ROOT / "web" / "report" / "img"
for _p in (OUT, INTERIM):
    _p.mkdir(parents=True, exist_ok=True)

# Features the market types are built on (all per neighbourhood, see area_features()).
FEATURES = ["price_vs_la", "short_stay_share", "entire_home_share", "pro_host_share",
            "pool_share", "beach_share", "mean_guests", "mean_rating"]
# The README's first-pass features, used raw (unscaled) by the baseline.
BASELINE_FEATURES = ["med_price_short", "short_stay_share_raw", "entire_home_share_raw", "pro_host_share_raw",
                     "pool_share_raw", "beach_share_raw", "med_guests", "med_rating", "med_occupancy"]

# Market types, in a fixed order. Colours were checked with the dataviz palette validator
# (all pairs, colour-blind and normal vision) against the site's light and dark surfaces.
TYPES = ["Beach towns", "Short-stay suburbs", "Upscale with pools", "Mostly-monthly homes", "Monthly rooms & pro hosts"]
TYPE_COLOR = dict(zip(TYPES, ["#13A3A1", "#D2643A", "#E0A526", "#5B6FB5", "#A0457A"]))
TYPE_COLOR_DARK = dict(zip(TYPES, ["#23ADAA", "#DF7752", "#8B6400", "#596CC6", "#983C75"]))
# A cluster gets a name when its centre (z-scores) matches exactly one signature.
SIGNATURES = {
    "Beach towns":               [("beach_share", ">", 1.5)],
    "Upscale with pools":        [("pool_share", ">", 0.8)],
    "Monthly rooms & pro hosts": [("pro_host_share", ">", 0.8), ("entire_home_share", "<", -0.8)],
    "Short-stay suburbs":        [("short_stay_share", ">", 0.5)],
    "Mostly-monthly homes":      [("short_stay_share", "<", -0.4), ("entire_home_share", ">", -0.3)],
}


# ---------------------------------------------------------------------------
# Listings
# ---------------------------------------------------------------------------
def _f(s: pd.Series) -> np.ndarray:
    return s.astype("Float64").to_numpy(dtype=float, na_value=np.nan)


def listing_table(snap: str) -> pd.DataFrame:
    """One row per listing with the plain numeric columns the market map needs."""
    L = load_processed("listings", snapshots=snap)
    A = load_processed("listing_attributes", snapshots=snap)[["listing_id", "pool", "beach_access"]]
    d = L.merge(A, left_on="id", right_on="listing_id", how="left", validate="one_to_one")
    assert d[["pool", "beach_access"]].notna().all().all(), "listings and listing_attributes don't match"
    room = d["room_type"].astype(str).to_numpy()
    price = _f(d["price_num"])
    price[d["price_outlier"].fillna(False).to_numpy(bool)] = np.nan
    quote = _f(d["price_quote_nights"]) if "price_quote_nights" in d else np.full(len(d), np.nan)
    quote = np.where(np.isnan(quote), _f(d["minimum_nights"]), quote)
    lic = d["license"].astype("string").str.strip().str.lower()
    return pd.DataFrame({
        "id": d["id"].astype("Int64"),
        "area": d["neighbourhood_cleansed"].astype(str).to_numpy(),
        "group": d["neighbourhood_group_cleansed"].astype(str).to_numpy(),
        "lat": _f(d["latitude"]), "lon": _f(d["longitude"]),
        "short": _f(d["is_short_stay"]),
        "room": room,
        "entire": (room == "Entire home/apt").astype(float),
        "private": (room == "Private room").astype(float),
        "pro": (_f(d["calculated_host_listings_count"]) >= 10).astype(float),
        "pool": _f(d["pool"]), "beach": _f(d["beach_access"]),
        "guests": _f(d["accommodates"]),
        "bedrooms": _f(d["bedrooms"]), "baths": _f(d["baths_num"]),
        "rating": _f(d["review_scores_rating"]),
        "occ": _f(d["estimated_occupancy_l365d"]),
        "price": price, "quote_nights": quote,
        "hsr": lic.str.startswith("hsr").fillna(False).to_numpy(bool).astype(float),
    })


# ---------------------------------------------------------------------------
# Neighbourhood features
# ---------------------------------------------------------------------------
def eb_share(k: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Beta-binomial empirical Bayes: pull each area's share toward the LA-wide share.

    The prior strength M comes from the method of moments: between-area variance of the
    true shares = observed weighted variance minus the expected binomial noise.
    Small areas move a lot, large areas hardly at all.
    """
    k, n = np.asarray(k, float), np.asarray(n, float)
    ok = n > 0
    m = k[ok].sum() / n[ok].sum()
    p = np.where(ok, k / np.maximum(n, 1), m)
    s2 = (n[ok] * (p[ok] - m) ** 2).sum() / n[ok].sum()
    tau2 = max(s2 - m * (1 - m) * ok.sum() / n[ok].sum(), 1e-6)
    M = max(m * (1 - m) / tau2 - 1, 0.0)
    return (k + M * m) / (n + M)


def eb_mean(sum_x: np.ndarray, sum_x2: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Normal empirical Bayes for an area mean (same idea as eb_share)."""
    n = np.asarray(n, float)
    ok = n > 1
    xbar = np.where(n > 0, sum_x / np.maximum(n, 1), np.nan)
    within = (sum_x2[ok] - n[ok] * xbar[ok] ** 2).sum() / (n[ok] - 1).sum()
    mu = sum_x[n > 0].sum() / n[n > 0].sum()
    # E[n-weighted variance of area means] = between-area variance + within * (#areas / #obs)
    var_between = np.average((xbar[ok] - mu) ** 2, weights=n[ok]) - within * ok.sum() / n[ok].sum()
    k0 = within / max(var_between, 1e-9)
    return np.where(n > 0, (n * np.nan_to_num(xbar) + k0 * mu) / (n + k0), mu)


def price_effects(t: pd.DataFrame, areas: pd.Index) -> pd.DataFrame:
    """Price level of each area compared with similar listings elsewhere in LA.

    Hedonic regression on all priced listings (short and monthly):
        log(price) ~ area + room type + log(guests) + bedrooms + baths + quote length
    The quote-length terms matter: a 30-night quote is much cheaper per night than a
    1-night quote. Area effects are then shrunk toward 0 (the LA average) with normal
    empirical Bayes, so areas with few prices are not over-read.
    Returns price_vs_la (log points; exp(x)-1 is the % difference) and n_priced.
    """
    p = t[t["price"].notna() & t["area"].isin(areas)]
    if len(p) == 0:
        return pd.DataFrame({"price_vs_la": 0.0, "n_priced": 0}, index=areas)
    y = np.log(p["price"].to_numpy())
    a_idx = pd.Categorical(p["area"], categories=areas).codes
    qn = p["quote_nights"].fillna(1).to_numpy()
    ctrl = np.column_stack([
        (p["room"] == "Private room"), (p["room"] == "Shared room"), (p["room"] == "Hotel room"),
        np.log(p["guests"].fillna(2).clip(1, 16)),
        p["bedrooms"].fillna(p["bedrooms"].median()).clip(0, 6),
        p["baths"].fillna(p["baths"].median()).clip(0, 5),
        (qn >= 2) & (qn < 7), (qn >= 7) & (qn < 28), qn >= 28,
    ]).astype(float)
    X = sparse.hstack([sparse.csr_matrix((np.ones(len(p)), (np.arange(len(p)), a_idx)), shape=(len(p), len(areas))),
                       sparse.csr_matrix(ctrl)]).tocsr()
    XtX = (X.T @ X).toarray() + 1e-6 * np.eye(X.shape[1])
    beta = np.linalg.solve(XtX, X.T @ y)
    resid = y - X @ beta
    s2 = resid @ resid / max(len(y) - X.shape[1], 1)
    n = np.bincount(a_idx, minlength=len(areas)).astype(float)
    eff = beta[: len(areas)]
    has = n > 0
    eff = eff - np.average(eff[has], weights=n[has])           # 0 = average LA listing
    tau2 = max(np.average(eff[has] ** 2, weights=n[has]) - s2 * has.sum() / n[has].sum(), 1e-6)
    shrunk = np.where(has, eff * tau2 / (tau2 + s2 / np.maximum(n, 1)), 0.0)
    return pd.DataFrame({"price_vs_la": shrunk, "n_priced": n.astype(int)}, index=areas)


def area_features(t: pd.DataFrame, with_price: bool = True) -> pd.DataFrame:
    """One row per neighbourhood: model features (shrunk) plus raw descriptive columns."""
    g = t.groupby("area", sort=True)
    n = g.size()
    out = pd.DataFrame(index=n.index)
    out.index.name = "neighbourhood"
    out["group"] = g["group"].first()
    out["n_listings"] = n
    for col, name in [("short", "short_stay_share"), ("entire", "entire_home_share"), ("pro", "pro_host_share"),
                      ("pool", "pool_share"), ("beach", "beach_share"), ("private", "private_room_share")]:
        k = g[col].sum().to_numpy()
        out[name + "_raw"] = k / n.to_numpy()
        out[name] = eb_share(k, n.to_numpy())
    for col, name in [("guests", "mean_guests"), ("rating", "mean_rating")]:
        x = t[col]
        gg = t.assign(_x=x, _x2=x ** 2, _n=x.notna().astype(float)).groupby("area", sort=True)
        out[name] = eb_mean(gg["_x"].sum().to_numpy(), gg["_x2"].sum().to_numpy(), gg["_n"].sum().to_numpy())
    short_priced = t[(t["short"] == 1) & t["price"].notna()].groupby("area")["price"]
    out["med_price_short"] = short_priced.median()
    out["n_price_short"] = short_priced.size().reindex(out.index).fillna(0).astype(int)
    out["med_guests"] = g["guests"].median()
    out["med_rating"] = g["rating"].median()
    out["med_occupancy"] = g["occ"].median()
    out["hsr_share_short"] = t[t["short"] == 1].groupby("area")["hsr"].mean()
    if with_price:
        out = out.join(price_effects(t, out.index))
    return out


def model_matrix(f: pd.DataFrame, cols: list[str] = FEATURES) -> pd.DataFrame:
    return f[cols].astype(float)


def name_clusters(zc: pd.DataFrame) -> dict[int, str]:
    """Map cluster id -> market type by matching centre z-scores to SIGNATURES (fails loudly)."""
    names = {}
    for k, row in zc.iterrows():
        hits = [nm for nm, conds in SIGNATURES.items()
                if all((row[f] > v) if op == ">" else (row[f] < v) for f, op, v in conds)]
        if len(hits) > 1 and "Beach towns" in hits:        # beach access is the most specific trait
            hits = ["Beach towns"]
        assert len(hits) == 1, f"cluster {k} matches {hits}; check SIGNATURES. Centre:\n{row.round(2)}"
        names[k] = hits[0]
    assert len(set(names.values())) == len(names), f"two clusters got the same name: {names}"
    return names


def bootstrap_listings(t: pd.DataFrame, areas: pd.Index, B: int, seed: int = SEED):
    """Yield B resamples of the listings, drawn with replacement inside each area."""
    rng = np.random.default_rng(seed)
    sub = t[t["area"].isin(areas)].reset_index(drop=True)
    pos = [np.asarray(v) for v in sub.groupby("area", sort=True).indices.values()]
    for _ in range(B):
        yield sub.iloc[np.concatenate([rng.choice(p, size=len(p), replace=True) for p in pos])]


# ---------------------------------------------------------------------------
# Geometry (no GIS library needed)
# ---------------------------------------------------------------------------
KM_X = np.cos(np.radians(34.1)) * 111.32   # km per degree of longitude at LA's latitude
KM_Y = 110.57                               # km per degree of latitude


def load_geo() -> dict:
    return json.loads((config.PROCESSED_DIR / "neighbourhoods.geojson").read_text())


def exterior_rings(geom: dict) -> list[np.ndarray]:
    return [np.asarray(poly[0]) for poly in geom["coordinates"]]


def adjacency(geo: dict) -> dict[str, set[str]]:
    """Queen contiguity from shared polygon vertices (all rings, so enclaves touch the hole
    around them). Islands (Catalina) are linked to their two nearest mainland areas."""
    names = [f["properties"]["neighbourhood"] for f in geo["features"]]
    vmap = collections.defaultdict(set)
    for i, f in enumerate(geo["features"]):
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                for x, y in ring:
                    vmap[(round(x, 6), round(y, 6))].add(i)
    adj = collections.defaultdict(set)
    for s in vmap.values():
        for a, b in itertools.combinations(sorted(s), 2):
            adj[names[a]].add(names[b]); adj[names[b]].add(names[a])
    gi = {a: i for i, a in enumerate(names)}
    e = np.array([(gi[a], gi[b]) for a in adj for b in adj[a]])
    _, comp = connected_components(sparse.csr_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(names),) * 2), directed=False)
    main = np.bincount(comp).argmax()
    cent = {f["properties"]["neighbourhood"]: np.vstack(exterior_rings(f["geometry"])).mean(0) for f in geo["features"]}
    for a in [nm for nm in names if comp[gi[nm]] != main]:
        d = {b: np.linalg.norm(cent[a] - cent[b]) for b in names if comp[gi[b]] == main}
        for b in sorted(d, key=d.get)[:2]:
            adj[a].add(b); adj[b].add(a)
    return adj


def area_graph(nodes: list[str], adj: dict[str, set[str]]) -> np.ndarray:
    """Edges between the given areas. Other areas are pass-through: two nodes that touch only
    through areas outside `nodes` are still linked, so the graph stays connected."""
    node_set, idx = set(nodes), {a: i for i, a in enumerate(nodes)}
    edges = set()
    for a in nodes:
        seen, stack = {a}, [a]
        while stack:
            for nb in adj[stack.pop()]:
                if nb in seen:
                    continue
                seen.add(nb)
                if nb in node_set:
                    edges.add(tuple(sorted((idx[a], idx[nb]))))
                else:
                    stack.append(nb)
    return np.array(sorted(edges))


def city_line_points(geo: dict, step_km: float = 0.03) -> np.ndarray:
    """Points every ~30 m along the City of LA boundary where it meets another jurisdiction
    (polygon edges shared by a City-of-LA area and a non-City area; the coast is excluded)."""
    grp = {f["properties"]["neighbourhood"]: f["properties"]["neighbourhood_group"] for f in geo["features"]}
    owners = collections.defaultdict(set)
    for f in geo["features"]:
        nm = f["properties"]["neighbourhood"]
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                r = [(round(x, 6), round(y, 6)) for x, y in ring]
                for a, b in zip(r[:-1], r[1:]):
                    owners[tuple(sorted((a, b)))].add(nm)
    pts = []
    for (a, b), o in owners.items():
        if len({grp[nm] == CITY for nm in o}) == 2:
            a, b = np.array(a), np.array(b)
            length = np.hypot((b[0] - a[0]) * KM_X, (b[1] - a[1]) * KM_Y)
            pts.append(a + (b - a) * np.linspace(0, 1, max(2, int(length / step_km) + 1))[:, None])
    return np.vstack(pts)


def signed_distance_km(t: pd.DataFrame, line_pts: np.ndarray) -> np.ndarray:
    """Distance from each listing to the City of LA line: negative inside the City, positive outside."""
    d, _ = cKDTree(line_pts * [KM_X, KM_Y]).query(np.c_[t["lon"], t["lat"]] * [KM_X, KM_Y])
    return np.where(t["group"].to_numpy() == CITY, -d, d)


# ---------------------------------------------------------------------------
# Figure style (matches web/assets/site.css and the review-insights figures)
# ---------------------------------------------------------------------------
INK, INK_SOFT, MUTED, LINE = "#14213D", "#4A5568", "#6A7179", "#E2DED5"
ACCENT, WARM, BG_ALT = "#2A7F80", "#C4603F", "#EFEBE2"


def use_style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": INK, "ytick.color": INK, "axes.titlelocation": "left", "axes.titlesize": 12,
        "axes.grid": False, "grid.color": LINE, "grid.linewidth": 0.8,
        "legend.frameon": False, "figure.dpi": 160, "savefig.facecolor": "white",
    })
    return plt


def save(fig, name: str, web: bool = False) -> None:
    """Save to reports/figures/ (and web/report/img/ for figures the report page shows)."""
    fig.savefig(config.FIGURES_DIR / name, bbox_inches="tight", facecolor="white")
    if web:
        WEB_IMG.mkdir(parents=True, exist_ok=True)
        fig.savefig(WEB_IMG / name, bbox_inches="tight", facecolor="white")
    print("wrote", name)
