"""Step A1: find the negative sentences (reviews since 2024, English text_en).

A pretrained Transformer (cardiffnlp/twitter-roberta-base-sentiment-latest,
3 classes) is the judge. Running it on 2.4M distinct sentences on a laptop CPU
takes most of a day, so we use a two-stage cascade:

  1. Score a random SAMPLE of distinct sentences with the Transformer.
  2. Train TF-IDF + logistic regression to imitate it ("is this negative?").
     Pick the threshold that keeps RECALL_TARGET of the Transformer's negatives on
     held-out sentences.
  3. Run the Transformer only on sentences above that threshold.

The final label is always the Transformer's. The logistic regression only decides
which sentences are worth the Transformer's time; the share of true negatives it
lets through (the recall) is measured and reported.

Writes
    data/interim/reviews/sentiment_scores.parquet   text_en, p_neg, p_neu, p_pos (cache)
    data/interim/reviews/negative_sentences.parquet one row per negative sentence
    reports/review_insights/sentiment_cascade.json
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

import rv_common as C

MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"
SCORES = C.INTERIM / "sentiment_scores.parquet"
NEGATIVE = C.INTERIM / "negative_sentences.parquet"
RECALL_TARGET = 0.97
P_NEG = 0.5            # a sentence is negative when the Transformer gives P(negative) >= this


def load_scores() -> pd.DataFrame:
    files = sorted(C.INTERIM.glob("sentiment_scores*.parquet"))
    if not files:
        return pd.DataFrame(columns=["text_en", "p_neg", "p_neu", "p_pos"])
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).drop_duplicates("text_en")


def score(texts: list[str], tag: str, batch: int = 64, save_every: int = 20_000) -> None:
    """Transformer scores for `texts`, appended to the cache in pieces (resumable)."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    if not texts:
        return
    torch.set_num_threads(6)
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
    order = [model.config.label2id[k] for k in ("negative", "neutral", "positive")]
    texts = sorted(texts, key=len)
    t0 = time.time()
    for start in range(0, len(texts), save_every):
        piece = texts[start:start + save_every]
        probs = []
        with torch.inference_mode():
            for i in range(0, len(piece), batch):
                enc = tok(piece[i:i + batch], return_tensors="pt", padding=True, truncation=True, max_length=96)
                probs.append(torch.softmax(model(**enc).logits, -1)[:, order].numpy())
        p = np.vstack(probs).astype("float32")
        out = pd.DataFrame({"text_en": piece, "p_neg": p[:, 0], "p_neu": p[:, 1], "p_pos": p[:, 2]})
        n = len(list(C.INTERIM.glob("sentiment_scores*.parquet")))
        out.to_parquet(C.INTERIM / f"sentiment_scores_{tag}_{n:04d}.parquet", index=False)
        done = start + len(piece)
        rate = done / (time.time() - t0)
        print(f"  [{tag}] {done:>8,}/{len(texts):,}  {rate:5.0f} sent/s  about {(len(texts) - done) / rate / 60:4.0f} min left",
              flush=True)


def fit_filter(sample):
    """TF-IDF + logistic regression that imitates the Transformer on the scored sample.

    Returns (vectorizer, classifier, threshold, report). The threshold keeps
    RECALL_TARGET of the Transformer's negatives on a held-out quarter of the sample.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score
    from sklearn.model_selection import train_test_split

    sc = load_scores()
    lab = sc[sc["text_en"].isin(set(sample))]
    y = (lab["p_neg"] >= P_NEG).to_numpy()
    tr, te = train_test_split(np.arange(len(lab)), test_size=0.25, random_state=C.SEED, stratify=y)
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=3, sublinear_tf=True, max_features=300_000)
    Xtr = vec.fit_transform(lab["text_en"].iloc[tr])
    Xte = vec.transform(lab["text_en"].iloc[te])
    clf = LogisticRegression(C=4.0, max_iter=2000, class_weight="balanced").fit(Xtr, y[tr])
    pte = clf.predict_proba(Xte)[:, 1]
    thr = float(np.quantile(pte[y[te]], 1 - RECALL_TARGET))      # keeps RECALL_TARGET of held-out negatives
    report = {
        "transformer": MODEL, "sample": int(len(lab)), "negative_share_in_sample": float(y.mean()),
        "filter": "TF-IDF (1-2 grams) + logistic regression", "threshold": thr,
        "held_out_recall": float((pte[y[te]] >= thr).mean()),
        "held_out_pass_share": float((pte >= thr).mean()),
        "held_out_average_precision": float(average_precision_score(y[te], pte)),
    }
    return vec, clf, thr, report


def sample_texts():
    done = sorted(C.INTERIM.glob("sentiment_scores_sample_*.parquet"))
    return pd.concat([pd.read_parquet(f, columns=["text_en"]) for f in done])["text_en"] if done else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=120_000)
    a = ap.parse_args()
    rng = np.random.default_rng(C.SEED)

    s = pd.read_parquet(C.SENTENCES, filters=[("date", ">=", pd.Timestamp(C.SINCE))],
                        columns=["review_id", "listing_id", "date", "sent_idx", "lang", "text_orig",
                                 "text_en", "translated", "lang_sure", "mt_score"])
    s = s[s["text_en"].notna()]
    uniq = pd.Series(s["text_en"].unique())
    print(f"{len(s):,} sentences since {C.SINCE}, {len(uniq):,} distinct", flush=True)

    # 1. Transformer on a random sample (the same sample every run)
    # (drawn once; later runs, e.g. after more translations arrive, reuse the same sample)
    done = sorted(C.INTERIM.glob("sentiment_scores_sample_*.parquet"))
    if done:
        sample = pd.concat([pd.read_parquet(f, columns=["text_en"]) for f in done])["text_en"]
    else:
        sample = uniq.iloc[rng.permutation(len(uniq))[:a.sample]]
        score(sample.tolist(), "sample")

    # 2. logistic regression imitates the Transformer
    vec, clf, thr, report = fit_filter(sample)
    sc = load_scores()
    print(json.dumps(report, indent=1), flush=True)

    # 3. Transformer on everything the filter lets through
    p_all = clf.predict_proba(vec.transform(uniq))[:, 1]
    cand = uniq[p_all >= thr]
    have = set(sc["text_en"])
    todo = [t for t in cand if t not in have]
    print(f"filter passes {len(cand):,} of {len(uniq):,} distinct sentences; {len(todo):,} still to score", flush=True)
    score(todo, "cascade")

    sc = load_scores()
    neg_text = set(sc.loc[sc["p_neg"] >= P_NEG, "text_en"])
    neg = s[s["text_en"].isin(neg_text)].merge(sc[["text_en", "p_neg"]], on="text_en", how="left")
    neg.to_parquet(NEGATIVE, index=False)
    n_rev = s["review_id"].nunique()
    report.update({
        "sentences": int(len(s)), "distinct_sentences": int(len(uniq)), "transformer_calls": int(len(sc)),
        "negative_sentences": int(len(neg)), "negative_sentence_share": float(len(neg) / len(s)),
        "reviews": int(n_rev), "reviews_with_a_negative_sentence": int(neg["review_id"].nunique()),
        "share_reviews_with_a_negative_sentence": float(neg["review_id"].nunique() / n_rev),
    })
    (C.OUT / "sentiment_cascade.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
