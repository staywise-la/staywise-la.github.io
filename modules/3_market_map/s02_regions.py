"""Step 2: connected regions (areas that touch on the map and are alike).

Market types (step 1) ignore location, so one type is scattered over the map. For a coarse
overview we also want regions: blocks of touching areas. Two methods on the same features:

  spectral   graph of touching areas, each link weighted by feature similarity
  ward       agglomerative Ward clustering, only touching areas may merge (contiguous by design)

Outputs (reports/market_map/):
  regions_selection.csv   R = 3..12: share of feature variance explained (R^2) and silhouette, both methods
  type_pieces.csv         how many separate map pieces each market type forms
  areas.csv               gains a `region` column (ward, chosen R)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from sklearn.cluster import AgglomerativeClustering, SpectralClustering
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

import mm_common as C

R = 8                 # chosen from regions_selection.csv: at 7 the valleys and central LA are one 74-area block
RS = range(3, 13)

# Region names: the region containing the key area gets the name (checked after each run).
REGION_NAMES = {
    "Santa Monica": "Coast",
    "Hollywood": "Central LA & Westside",
    "Silver Lake": "Northeast LA",
    "Downtown": "Downtown",
    "Exposition Park": "Koreatown & South LA",
    "Bel-Air": "Luxury hills",
    "Sherman Oaks": "Valleys & foothills",
    "Alhambra": "Outer suburbs",
}


def r2(Z: np.ndarray, lab: np.ndarray) -> float:
    within = sum(((Z[lab == k] - Z[lab == k].mean(0)) ** 2).sum() for k in np.unique(lab))
    return 1 - within / ((Z - Z.mean(0)) ** 2).sum()


def pieces(lab: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Number of map pieces per label: connected components of the touching-areas graph
    after cutting every link between areas with different labels."""
    keep = lab[edges[:, 0]] == lab[edges[:, 1]]
    e = edges[keep]
    A = sparse.csr_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(lab),) * 2)
    _, comp = connected_components(A, directed=False)
    return np.array([len(np.unique(comp[lab == k])) for k in np.unique(lab)])


def fill_by_neighbours(labels: pd.Series, adj: dict[str, set[str]]) -> pd.Series:
    """Give unlabelled areas the most common label among their labelled neighbours (repeat until done)."""
    labels = labels.copy()
    while labels.isna().any():
        changed = False
        for a in labels.index[labels.isna()]:
            nb = labels.reindex(sorted(adj[a])).dropna()
            if len(nb):
                labels[a] = nb.value_counts().sort_index().idxmax()
                changed = True
        if not changed:
            break
    return labels


def main() -> pd.DataFrame:
    feats = pd.read_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    nodes = list(feats.index[feats["confidence"] == "high"])
    Z = StandardScaler().fit_transform(C.model_matrix(feats.loc[nodes]))
    geo = C.load_geo()
    adj = C.adjacency(geo)
    edges = C.area_graph(nodes, adj)
    n = len(nodes)
    A = sparse.csr_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
    A = A + A.T
    assert connected_components(A, directed=False)[0] == 1, "neighbour graph is not connected"
    print(f"{n} areas, {len(edges)} links between touching areas")

    d2 = ((Z[edges[:, 0]] - Z[edges[:, 1]]) ** 2).sum(1)
    w = np.exp(-d2 / np.median(d2))
    W = sparse.csr_matrix((w, (edges[:, 0], edges[:, 1])), shape=(n, n))
    W = W + W.T

    rows, labels = [], {}
    for r in RS:
        for method in ("spectral", "ward"):
            if method == "spectral":
                lab = SpectralClustering(r, affinity="precomputed", assign_labels="cluster_qr",
                                         random_state=C.SEED).fit_predict(W)
            else:
                lab = AgglomerativeClustering(r, linkage="ward", connectivity=A).fit_predict(Z)
            labels[(method, r)] = lab
            p = pieces(lab, edges)
            rows.append({"method": method, "regions": r, "r2": r2(Z, lab), "silhouette": silhouette_score(Z, lab),
                         "pieces": int(p.sum()), "smallest_region": int(np.bincount(lab).min())})
    sel = pd.DataFrame(rows)
    sel.to_csv(C.OUT / "regions_selection.csv", index=False, float_format="%.4f")
    print(sel.pivot(index="regions", columns="method", values=["r2", "silhouette", "pieces", "smallest_region"]).round(3))

    # For comparison: the market types (no location) at the same number of groups.
    types = feats.loc[nodes, "market_type"].to_numpy()
    tcode = pd.Categorical(types, categories=C.TYPES).codes
    tp = pieces(tcode, edges)
    pd.DataFrame({"market_type": C.TYPES, "areas": np.bincount(tcode), "map_pieces": tp}).to_csv(
        C.OUT / "type_pieces.csv", index=False)
    print(f"market types: R^2 {r2(Z, tcode):.3f}, silhouette {silhouette_score(Z, tcode):.3f}, {tp.sum()} map pieces")

    # Final regions: Ward at R. Small areas join the region of their neighbours.
    lab = labels[("ward", R)]
    region = pd.Series(np.nan, index=feats.index, dtype=object)
    names = {}
    for key, nm in REGION_NAMES.items():
        names.setdefault(lab[nodes.index(key)], nm)
    missing = set(range(R)) - set(names)
    assert not missing, f"regions without a name: {[sorted(np.array(nodes)[lab == k])[:8] for k in missing]}"
    assert len(set(names.values())) == R, f"two key areas fell in one region: {names}"
    region[nodes] = [names[k] for k in lab]
    all_adj = {a: adj.get(a, set()) for a in feats.index}
    feats["region"] = fill_by_neighbours(region, all_adj)
    for nm in names.values():
        members = feats[(feats.region == nm) & (feats.confidence == "high")].sort_values("n_listings", ascending=False)
        print(f"  {nm}: {len(members)} areas, {members.n_listings.sum()} listings; e.g. {', '.join(members.index[:6])}")
    feats.to_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    out = pd.read_csv(C.OUT / "areas.csv", index_col=0)
    out["region"] = feats["region"]
    out.to_csv(C.OUT / "areas.csv", float_format="%.4f")
    return sel


if __name__ == "__main__":
    main()
