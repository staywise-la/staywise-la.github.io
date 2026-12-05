"""Step 5: files for the web app.

  web/data/market.json            {meta, areas: {"<neighbourhood>": {...}}}  (shape documented in web/README.md)
  web/data/neighbourhoods.geojson area shapes, simplified (shared borders stay shared), 4 decimals
"""
from __future__ import annotations

import collections
import json

import numpy as np
import pandas as pd

import mm_common as C
from airbnb import config

WEB_DATA = config.REPO_ROOT / "web" / "data"
TOLERANCE = 0.00025     # degrees (~25 m): invisible at the app's zoom levels

# One line per type, for travelers. Numbers come from the data at run time; these stay qualitative.
BLURB = {
    "Beach towns": "Coastal cities and neighbourhoods. Many listings have beach access, and prices run well above similar homes elsewhere in LA.",
    "Short-stay suburbs": "Cities and unincorporated areas outside the City of LA. Most listings take short stays, at prices below similar LA listings.",
    "Upscale with pools": "Hills, the west Valley, West Hollywood and Downtown: many pools (homes and apartment buildings), larger places and the highest nightly quotes.",
    "Mostly-monthly homes": "City of LA neighbourhoods where most entire homes ask for 30+ nights. Short stays are the minority.",
    "Monthly rooms & pro hosts": "Around USC, UCLA and Koreatown: many private rooms, professional hosts and 30+ night minimums.",
}


def r(x, nd=3):
    """Round half up (Python's round() sends 298.5 to 298)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    v = float(np.floor(abs(float(x)) * 10 ** nd + 0.5) / 10 ** nd) * np.sign(x)
    return int(v) if nd == 0 else float(v)


# ---------------------------------------------------------------------------
# Geometry: simplify each shared border once, so neighbours still meet exactly
# ---------------------------------------------------------------------------
def douglas_peucker(pts: np.ndarray, tol: float) -> np.ndarray:
    if len(pts) <= 2:
        return pts
    a, b = pts[0], pts[-1]
    ab = b - a
    if not ab.any():
        d = np.hypot(*(pts - a).T)
    else:
        v = pts - a
        d = np.abs(ab[0] * v[:, 1] - ab[1] * v[:, 0]) / np.hypot(*ab)
    i = int(np.argmax(d))
    if d[i] <= tol:
        return np.vstack([a, b])
    return np.vstack([douglas_peucker(pts[: i + 1], tol)[:-1], douglas_peucker(pts[i:], tol)])


def simplify_geo(geo: dict, tol: float) -> dict:
    key = lambda p: (round(p[0], 7), round(p[1], 7))
    owners = collections.defaultdict(set)
    for i, f in enumerate(geo["features"]):
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                for p in ring:
                    owners[key(p)].add(i)
    out = {"type": "FeatureCollection", "features": []}
    for f in geo["features"]:
        polys = []
        for poly in f["geometry"]["coordinates"]:
            rings = []
            for ring in poly:
                pts = np.asarray(ring, float)[:, :2]
                if (pts[0] != pts[-1]).any():
                    pts = np.vstack([pts, pts[:1]])
                sets = [frozenset(owners[key(p)]) for p in pts[:-1]]
                n = len(sets)
                # a node is where the set of owning polygons changes (or 3+ polygons meet)
                nodes = [j for j in range(n) if len(sets[j]) >= 3 or sets[j] != sets[j - 1] or sets[j] != sets[(j + 1) % n]]
                if not nodes:
                    nodes = [0, n // 3, 2 * n // 3]
                keep = []
                for s, e in zip(nodes, nodes[1:] + [nodes[0] + n]):
                    chain = pts[np.arange(s, e + 1) % n]
                    keep.append(douglas_peucker(chain, tol)[:-1])
                ring_out = np.vstack(keep)
                ring_out = np.round(np.vstack([ring_out, ring_out[:1]]), 4)
                ring_out = ring_out[np.r_[True, (np.diff(ring_out, axis=0) != 0).any(1)]]
                if len(ring_out) >= 4:
                    rings.append(ring_out.tolist())
            if rings:
                polys.append(rings)
        out["features"].append({"type": "Feature",
                                "properties": {"neighbourhood": f["properties"]["neighbourhood"],
                                               "group": f["properties"]["neighbourhood_group"]},
                                "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    return out


def city_line_polylines(geo: dict) -> list[list[list[float]]]:
    """The City of LA boundary (edges shared by a City area and a non-City area), chained into polylines."""
    grp = {f["properties"]["neighbourhood"]: f["properties"]["neighbourhood_group"] == C.CITY for f in geo["features"]}
    owners = collections.defaultdict(set)
    for f in geo["features"]:
        nm = f["properties"]["neighbourhood"]
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                rr = [(round(x, 6), round(y, 6)) for x, y in np.asarray(ring)[:, :2]]
                for p, q in zip(rr[:-1], rr[1:]):
                    owners[(p, q) if p < q else (q, p)].add(nm)
    edges = [e for e, o in owners.items() if len({grp[nm] for nm in o}) == 2]
    nbr = collections.defaultdict(list)
    for p, q in edges:
        nbr[p].append(q); nbr[q].append(p)
    used, lines = set(), []
    starts = [p for p in nbr if len(nbr[p]) != 2] + list(nbr)       # open ends first, then loops
    for s0 in starts:
        for q in nbr[s0]:
            if (s0, q) in used:
                continue
            line, p = [s0], s0
            while True:
                used.add((p, q)); used.add((q, p))
                line.append(q)
                nxt = [x for x in nbr[q] if (q, x) not in used]
                if len(nbr[q]) != 2 or not nxt:
                    break
                p, q = q, nxt[0]
            pts = douglas_peucker(np.array(line), TOLERANCE)
            lines.append(np.round(pts, 4).tolist())
    return lines


def main() -> None:
    a = pd.read_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    prof = pd.read_csv(C.OUT / "type_profiles.csv", index_col=0)
    ev = pd.read_csv(C.OUT / "evaluation.csv")
    groups = pd.read_csv(C.OUT / "city_line_groups.csv").set_index("group")
    rd = pd.read_csv(C.OUT / "city_line_rd.csv").set_index("outcome")
    pl = pd.read_csv(C.OUT / "city_line_placebo.csv")
    bins = pd.read_csv(C.OUT / "city_line_bins.csv")
    ari = pd.read_csv(C.OUT / "official_groups_ari.csv").iloc[0]
    geo = C.load_geo()

    areas = {}
    for nm, x in a.iterrows():
        enough = x["n_listings"] >= C.MIN_ASSIGN
        row = {"group": x["group"], "n_listings": int(x["n_listings"]),
               "market_type": x["market_type"] if enough else None,
               "confidence": x["confidence"] if enough else None,
               "region": x.get("region")}
        if enough:
            row.update({
                "median_price": r(x["med_price_short"], 0) if x["n_price_short"] >= 5 else None,
                "n_price_short": int(x["n_price_short"]),
                "price_vs_la": r((np.exp(x["price_vs_la"]) - 1) * 100, 0),
                "short_stay_share": r(x["short_stay_share_raw"]),
                "entire_home_share": r(x["entire_home_share_raw"]),
                "private_room_share": r(x["private_room_share_raw"]),
                "pro_host_share": r(x["pro_host_share_raw"]),
                "pool_share": r(x["pool_share_raw"]),
                "beach_share": r(x["beach_share_raw"]),
                "rating": r(x["med_rating"], 2),
                "hsr_share_short": r(x["hsr_share_short"]) if x["group"] == C.CITY else None,
            })
        areas[nm] = row
    # areas on the map with no listings at all
    for f in geo["features"]:
        nm = f["properties"]["neighbourhood"]
        areas.setdefault(nm, {"group": f["properties"]["neighbourhood_group"], "n_listings": 0,
                              "market_type": None, "confidence": None, "region": None})

    def method(prefix):
        m = ev[ev["method"].str.startswith(prefix)].iloc[0]
        return {"label": m["method"], "silhouette": r(m["silhouette"]), "silhouette_ci": [r(m["sil_ci_low"]), r(m["sil_ci_high"])],
                "stability": r(m["stability_ari_mean"]), "stability_ci": [r(m["stability_ari_p025"]), r(m["stability_ari_p975"])],
                "quarter_ari": [r(m["quarter_ari_mar"]), r(m["quarter_ari_jun"])]}

    typed = a[a["confidence"] == "high"]
    t = C.listing_table(C.SNAP)
    meta = {
        "snapshot": C.SNAP, "min_listings": C.MIN_LISTINGS, "min_assign": C.MIN_ASSIGN,
        "n_areas_typed": int(len(typed)), "n_areas_low": int((a["confidence"] == "low").sum()),
        "share_listings_typed": r(typed["n_listings"].sum() / a["n_listings"].sum()),
        "types": [{
            "name": t, "color": C.TYPE_COLOR[t], "color_dark": C.TYPE_COLOR_DARK[t], "blurb": BLURB[t],
            "n_areas": int(prof.loc[t, "n_areas"]), "n_listings": int(prof.loc[t, "n_listings"]),
            "price_vs_la": r(prof.loc[t, "price_vs_la_pct"], 0), "median_price": r(prof.loc[t, "med_price_short"], 0),
            "short_stay_share": r(prof.loc[t, "short_stay_share"]), "entire_home_share": r(prof.loc[t, "entire_home_share"]),
            "pro_host_share": r(prof.loc[t, "pro_host_share"]), "pool_share": r(prof.loc[t, "pool_share"]),
            "beach_share": r(prof.loc[t, "beach_share"]), "city_of_la_share": r(prof.loc[t, "city_of_la_areas"]),
            "examples": prof.loc[t, "examples"].split("; ")[:4],
        } for t in C.TYPES],
        "la_average": {"short_stay_share": r(t["short"].mean()), "entire_home_share": r(t["entire"].mean()),
                       "private_room_share": r(t["private"].mean()), "pro_host_share": r(t["pro"].mean()),
                       "pool_share": r(t["pool"].mean()), "beach_share": r(t["beach"].mean()),
                       "median_price": r(t.loc[t["short"] == 1, "price"].median(), 0),
                       "rating": r(t["rating"].median(), 2)},
        "regions": sorted(a["region"].dropna().unique().tolist()),
        "evaluation": {"k": int(ev["k"].iloc[0]), "baseline": method("baseline"), "first_pass": method("first pass"),
                       "ours": method("ours")},
        "city_line": {
            "jump": r(rd.loc["short", "jump"]), "jump_ci": [r(rd.loc["short", "ci_low"]), r(rd.loc["short", "ci_high"])],
            "hsr_jump": r(rd.loc["hsr", "jump"]), "hsr_jump_ci": [r(rd.loc["hsr", "ci_low"]), r(rd.loc["hsr", "ci_high"])],
            "entire_jump": r(rd.loc["entire", "jump"]), "entire_jump_ci": [r(rd.loc["entire", "ci_low"]), r(rd.loc["entire", "ci_high"])],
            "bandwidth_km": float(rd.loc["short", "bandwidth_km"]), "donut_km": float(rd.loc["short", "donut_km"]),
            "fake_lines_max_abs": r(pl.loc[pl.test == "fake line", "estimate"].abs().max()),
            "short_share_city": r(groups.loc[C.CITY, "listing_short_share"]),
            "short_share_other_cities": r(groups.loc["Other Cities", "listing_short_share"]),
            "short_share_unincorporated": r(groups.loc["Unincorporated Areas", "listing_short_share"]),
            "hsr_share_city": r(groups.loc[C.CITY, "hsr_share_of_short_stays"]),
            "ari_official_groups": r(ari["ari"]), "ari_p": r(ari["permutation_p"], 4),
            "boundary": city_line_polylines(geo),
            "bins": [{"km": r(b.km_from_line, 3), "n": int(b.n), "short": r(b.short), "lo": r(b.short_ci_low), "hi": r(b.short_ci_high)}
                     for b in bins.itertuples()],
        },
        "notes": [
            "Market types use the Sep 2026 snapshot; areas with 10-29 listings get the nearest type (low confidence).",
            "Median price is the median Sep 2026 nightly quote of short stays (under 30 nights).",
            "Price vs. LA compares each area with similar listings elsewhere (same room type, size and quote length).",
            "The City of LA finding is an association from a local comparison at the city line, not proof of cause.",
        ],
    }
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "market.json").write_text(json.dumps({"meta": meta, "areas": areas}, ensure_ascii=False, separators=(",", ":")))
    g = simplify_geo(geo, TOLERANCE)
    (WEB_DATA / "neighbourhoods.geojson").write_text(json.dumps(g, separators=(",", ":")))
    n_before = sum(len(rg) for f in geo["features"] for p in f["geometry"]["coordinates"] for rg in p)
    n_after = sum(len(rg) for f in g["features"] for p in f["geometry"]["coordinates"] for rg in p)
    print(f"market.json: {len(areas)} areas, {(WEB_DATA / 'market.json').stat().st_size / 1e3:.0f} KB")
    print(f"neighbourhoods.geojson: {n_before:,} -> {n_after:,} vertices, {(WEB_DATA / 'neighbourhoods.geojson').stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
