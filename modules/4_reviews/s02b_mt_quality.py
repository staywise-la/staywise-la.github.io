"""Step 0c: translation quality score (LaBSE).

LaBSE is a multilingual sentence encoder: a sentence and a faithful translation
get nearly the same vector. mt_score = cosine(original, English translation).
Low scores flag translations that drifted from the source.

Scored: every translated NEGATIVE sentence (the only ones that can be shown as a
quote) plus a random sample of N_SAMPLE translated sentences for the report.

Writes data/interim/reviews/mt_scores.parquet  (lang, text_orig, mt_score)
       reports/review_insights/mt_quality.csv (per language: n, median, share below 0.6)
       reports/review_insights/mt_check_sample.csv (50 pairs to read by hand)
"""
from __future__ import annotations

import pandas as pd

import rv_common as C
from s02_translate import load_cache

N_SAMPLE = 5000
LOW = 0.60


def main() -> None:
    from sentence_transformers import SentenceTransformer

    cache = load_cache()
    neg = pd.read_parquet(C.INTERIM / "negative_sentences.parquet", columns=["lang", "text_orig", "translated"])
    neg = neg[neg["translated"]][["lang", "text_orig"]].drop_duplicates()
    sample = cache.sample(min(N_SAMPLE, len(cache)), random_state=C.SEED)[["lang", "text_orig"]]
    todo = pd.concat([neg.assign(src="negative"), sample.assign(src="sample")]).drop_duplicates(["lang", "text_orig"])
    todo = todo.merge(cache, on=["lang", "text_orig"])
    print(f"scoring {len(todo):,} pairs", flush=True)

    model = SentenceTransformer("sentence-transformers/LaBSE", device="cpu")
    a = model.encode(todo["text_orig"].tolist(), batch_size=64, normalize_embeddings=True)
    b = model.encode(todo["text_en"].tolist(), batch_size=64, normalize_embeddings=True)
    todo["mt_score"] = (a * b).sum(axis=1).astype("float32")
    todo[["lang", "text_orig", "mt_score"]].to_parquet(C.INTERIM / "mt_scores.parquet", index=False)

    smp = todo.merge(sample, on=["lang", "text_orig"])
    q = smp.groupby("lang")["mt_score"].agg(n="size", median="median", share_low=lambda s: (s < LOW).mean())
    q.loc["ALL"] = [len(smp), smp["mt_score"].median(), (smp["mt_score"] < LOW).mean()]
    q["language"] = [C.LANG_NAME.get(k, k) for k in q.index]
    q.sort_values("n", ascending=False).to_csv(C.OUT / "mt_quality.csv")
    print(q.sort_values("n", ascending=False).head(12).round(3).to_string())

    check = smp[smp["text_orig"].str.len().between(25, 200)].sample(50, random_state=C.SEED)
    check[["lang", "text_orig", "text_en", "mt_score"]].to_csv(C.OUT / "mt_check_sample.csv", index=False)


if __name__ == "__main__":
    main()
