"""Step A2: embed the negative sentences and cluster them (PCA -> K-means vs GMM).

    python modules/4_reviews/s04_cluster.py            # model selection + chosen model
    python modules/4_reviews/s04_cluster.py --k 20     # force K

Writes
    data/interim/reviews/neg_embeddings.npy / neg_texts.parquet   MiniLM embeddings (cache)
    data/interim/reviews/neg_clusters.parquet                     text_en, kmeans, gmm
    reports/review_insights/cluster_selection.csv               K, inertia, BIC, silhouette
    reports/review_insights/clusters_<method>.md                top words + sentences, for naming
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

import rv_common as C

CLUSTERS = C.INTERIM / "neg_clusters.parquet"
KS = [6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 40]
N_PCA = 50


ENCODERS = {   # name -> (Hugging Face model, cache stem)
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2", "neg"),      # clustering
    "bge": ("BAAI/bge-base-en-v1.5", "neg_bge"),                      # supervised topic model
}


def embed(texts: list[str], encoder: str = "minilm") -> np.ndarray:
    """Sentence embeddings (unit length). Cached: only new sentences are embedded."""
    from sentence_transformers import SentenceTransformer

    name, stem = ENCODERS[encoder]
    emb_path, txt_path = C.INTERIM / f"{stem}_embeddings.npy", C.INTERIM / f"{stem}_texts.parquet"
    old_t = pd.read_parquet(txt_path)["text_en"].tolist() if txt_path.exists() else []
    old_e = np.load(emb_path) if emb_path.exists() else None
    pos = {t: i for i, t in enumerate(old_t)}
    new = list(dict.fromkeys(t for t in texts if t not in pos))
    if new:
        print(f"embedding {len(new):,} sentences with {name} ...", flush=True)
        model = SentenceTransformer(name, device="cpu")
        parts = []
        for i in range(0, len(new), 20_000):          # save as we go: a stopped run keeps its work
            e = model.encode(new[i:i + 20_000], batch_size=64, normalize_embeddings=True,
                             show_progress_bar=False).astype("float32")
            old_e = e if old_e is None else np.vstack([old_e, e])
            old_t += new[i:i + 20_000]
            np.save(emb_path, old_e)
            pd.DataFrame({"text_en": old_t}).to_parquet(txt_path, index=False)
            print(f"  {len(old_t):,} cached", flush=True)
        pos = {t: i for i, t in enumerate(old_t)}
    return old_e[[pos[t] for t in texts]]


def describe(texts: pd.Series, X: np.ndarray, labels: np.ndarray, weight: np.ndarray, path) -> None:
    """Top distinctive words and the most central sentences of each cluster."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=5, max_features=50_000)
    T = vec.fit_transform(texts)
    vocab = np.array(vec.get_feature_names_out())
    overall = np.asarray(T.mean(axis=0)).ravel()
    lines = []
    order = pd.Series(weight).groupby(labels).sum().sort_values(ascending=False)
    for k, w in order.items():
        m = labels == k
        diff = np.asarray(T[m].mean(axis=0)).ravel() - overall
        words = ", ".join(vocab[np.argsort(-diff)[:14]])
        centre = X[m].mean(axis=0)
        near = np.argsort(((X[m] - centre) ** 2).sum(axis=1))[:14]
        lines.append(f"## cluster {k}: {int(w):,} sentences ({w / weight.sum():.1%})\n\n**words:** {words}\n")
        lines += [f"- {t}" for t in texts[m].iloc[near]]
        lines.append("")
    path.write_text("\n".join(lines))


def main() -> None:
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.metrics import silhouette_score
    from sklearn.mixture import GaussianMixture

    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int)
    a = ap.parse_args()

    neg = pd.read_parquet(C.INTERIM / "negative_sentences.parquet", columns=["text_en"])
    counts = neg["text_en"].value_counts()
    texts = pd.Series(counts.index)
    weight = counts.to_numpy()
    E = embed(texts.tolist())
    pca = PCA(n_components=N_PCA, random_state=C.SEED).fit(E)
    X = pca.transform(E)
    print(f"{len(texts):,} distinct negative sentences; PCA {N_PCA} keeps "
          f"{pca.explained_variance_ratio_.sum():.1%} of the variance", flush=True)

    rng = np.random.default_rng(C.SEED)
    sub = rng.choice(len(X), size=min(15_000, len(X)), replace=False)       # silhouette sample
    fit = rng.choice(len(X), size=min(60_000, len(X)), replace=False)       # model-selection sample
    rows = []
    if not a.k:
        for k in KS:
            km = KMeans(k, n_init=3, random_state=C.SEED).fit(X[fit])
            gm = GaussianMixture(k, covariance_type="diag", n_init=1, random_state=C.SEED,
                                 means_init=km.cluster_centers_).fit(X[fit])
            rows.append({
                "k": k, "kmeans_inertia": km.inertia_,
                "kmeans_silhouette": silhouette_score(X[sub], km.predict(X[sub])),
                "gmm_bic": gm.bic(X[fit]), "gmm_silhouette": silhouette_score(X[sub], gm.predict(X[sub])),
            })
            print(rows[-1], flush=True)
        sel = pd.DataFrame(rows)
        sel.to_csv(C.OUT / "cluster_selection.csv", index=False)
    else:
        sel = pd.read_csv(C.OUT / "cluster_selection.csv")
    k = a.k or int(sel.loc[sel["kmeans_silhouette"].idxmax(), "k"])   # BIC keeps falling with K; see report
    print(f"K = {k}", flush=True)

    km = KMeans(k, n_init=10, random_state=C.SEED).fit(X)
    gm = GaussianMixture(k, covariance_type="diag", random_state=C.SEED, means_init=km.cluster_centers_).fit(X)
    out = pd.DataFrame({"text_en": texts, "n": weight, "kmeans": km.labels_, "gmm": gm.predict(X)})
    out.to_parquet(CLUSTERS, index=False)
    describe(texts, X, out["kmeans"].to_numpy(), weight, C.OUT / "clusters_kmeans.md")
    describe(texts, X, out["gmm"].to_numpy(), weight, C.OUT / "clusters_gmm.md")
    print("silhouette  kmeans %.3f  gmm %.3f" % (silhouette_score(X[sub], km.labels_[sub]),
                                                silhouette_score(X[sub], out["gmm"].to_numpy()[sub])))


if __name__ == "__main__":
    main()
