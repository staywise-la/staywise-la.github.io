"""Step 0a: detect each review's language with fastText and split reviews into sentences.

Writes
    data/processed/review_lang.parquet        review_id, lang, lang_conf, needs_mt
    data/interim/reviews/sentences_raw.parquet review_id, listing_id, date, sent_idx,
                                              lang, text_orig, needs_mt, lang_sure
    reports/review_insights/language_mix.csv

Rules
- A review is non-English when fastText says so with confidence >= CONF, or when
  most of its letters are not Latin script.
- Inside a non-English review each sentence is checked again, so the English half
  of a two-language review is not sent to the translator.
- `lang_sure` is False for reviews fastText was unsure about. They are kept for
  counting but never shown as an example quote.
"""
from __future__ import annotations

import argparse
import urllib.request

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import rv_common as C

LID_URL = "https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin"
CONF = 0.50          # review-level confidence needed to call a review non-English
CONF_SENT = 0.70     # sentence-level confidence needed to keep a sentence as English


def load_lid():
    import fasttext

    path = C.MODELS / "lid.176.bin"
    if not path.exists():
        print(f"downloading {LID_URL} ...", flush=True)
        import certifi, shutil, ssl
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(LID_URL, context=ctx) as r, open(path, "wb") as f:
            shutil.copyfileobj(r, f)
    fasttext.FastText.eprint = lambda *a, **k: None
    return fasttext.load_model(str(path))


def predict(model, texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
    labels, probs = model.predict([t.replace("\n", " ") for t in texts], k=1)
    lang = np.array([l[0].replace("__label__", "") if l else "und" for l in labels], dtype=object)
    conf = np.array([float(p[0]) if len(p) else 0.0 for p in probs])
    return lang, np.clip(conf, 0, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk", type=int, default=200_000)
    a = ap.parse_args()

    model = load_lid()
    rv = pd.read_parquet(C.PROCESSED / "reviews.parquet",
                         columns=["review_id", "listing_id", "date", "comments_clean"])
    rv = rv[rv["comments_clean"].notna()].reset_index(drop=True)
    print(f"{len(rv):,} reviews with text", flush=True)

    schema = pa.schema([
        ("review_id", pa.int64()), ("listing_id", pa.int64()), ("date", pa.timestamp("ns")),
        ("sent_idx", pa.int16()), ("lang", pa.string()), ("text_orig", pa.string()),
        ("needs_mt", pa.bool_()), ("lang_sure", pa.bool_()),
    ])
    writer = pq.ParquetWriter(C.SENTENCES_RAW, schema, compression="zstd")
    lang_rows = []
    n_sent = 0
    for start in range(0, len(rv), a.chunk):
        part = rv.iloc[start:start + a.chunk]
        texts = part["comments_clean"].tolist()
        lang, conf = predict(model, texts)
        non_latin = np.array([C.non_latin_share(t) > 0.5 for t in texts])
        foreign = ((lang != "en") & (conf >= CONF)) | non_latin
        unsure = (lang != "en") & ~foreign          # fastText said non-English but weakly
        lang_rows.append(pd.DataFrame({
            "review_id": part["review_id"].to_numpy(), "lang": np.where(foreign | unsure, lang, "en"),
            "lang_conf": conf, "needs_mt": foreign, "lang_sure": ~unsure,
        }))

        rid, lid, dt, idx, sl, st, mt, sure = [], [], [], [], [], [], [], []
        for r, l, d, t, lg, f, u in zip(part["review_id"].to_numpy(), part["listing_id"].to_numpy(),
                                        part["date"].to_numpy(), texts, lang, foreign, unsure):
            for i, s in enumerate(C.split_sentences(t)):
                rid.append(r); lid.append(l); dt.append(d); idx.append(i)
                sl.append(lg if (f or u) else "en"); st.append(s); mt.append(bool(f)); sure.append(not u)
        sent = pd.DataFrame({"review_id": rid, "listing_id": lid, "date": dt, "sent_idx": idx,
                             "lang": sl, "text_orig": st, "needs_mt": mt, "lang_sure": sure})
        # second look at the sentences of non-English reviews
        m = sent["needs_mt"].to_numpy()
        if m.any():
            s_lang, s_conf = predict(model, sent.loc[m, "text_orig"].tolist())
            s_nonlat = np.array([C.non_latin_share(t) > 0.5 for t in sent.loc[m, "text_orig"]])
            is_en = (s_lang == "en") & (s_conf >= CONF_SENT) & ~s_nonlat
            use_own = (s_conf >= 0.5) & (s_lang != "en") & np.isin(s_lang, list(C.NLLB_CODE))
            new_lang = np.where(is_en, "en", np.where(use_own, s_lang, sent.loc[m, "lang"].to_numpy()))
            sent.loc[m, "lang"] = new_lang
            sent.loc[m, "needs_mt"] = ~is_en
        sent["sent_idx"] = sent["sent_idx"].astype("int16")
        sent["date"] = pd.to_datetime(sent["date"])
        writer.write_table(pa.Table.from_pandas(sent, schema=schema, preserve_index=False))
        n_sent += len(sent)
        print(f"  {start + len(part):>9,} reviews  {n_sent:>10,} sentences", flush=True)
    writer.close()

    rl = pd.concat(lang_rows, ignore_index=True)
    rl = rl.merge(rv[["review_id", "date"]], on="review_id")
    rl.drop(columns="date").to_parquet(C.REVIEW_LANG, index=False)

    mix = (rl.assign(period=np.where(rl["date"] >= C.SINCE, "since_2024", "before_2024"))
             .groupby(["lang", "period"]).size().unstack(fill_value=0))
    mix["all"] = mix.sum(axis=1)
    mix["share_all"] = mix["all"] / mix["all"].sum()
    mix["share_since_2024"] = mix["since_2024"] / mix["since_2024"].sum()
    mix["language"] = [C.LANG_NAME.get(k, k) for k in mix.index]
    mix = mix.sort_values("all", ascending=False)
    mix.to_csv(C.OUT / "language_mix.csv")
    print(mix.head(15).to_string())

    s = pd.read_parquet(C.SENTENCES_RAW, columns=["date", "needs_mt", "lang", "lang_sure"])
    since = s["date"] >= C.SINCE
    print(f"\nsentences: {len(s):,}; to translate: {int(s.needs_mt.sum()):,} "
          f"(since 2024: {int((s.needs_mt & since).sum()):,}, before: {int((s.needs_mt & ~since).sum()):,})")
    print(f"unsure-language sentences: {int((~s.lang_sure).sum()):,}")
    unsupported = s[s.needs_mt & ~s.lang.isin(list(C.NLLB_CODE))]["lang"].value_counts()
    print("needs_mt languages without an NLLB mapping:", unsupported.head(10).to_dict())


if __name__ == "__main__":
    main()
