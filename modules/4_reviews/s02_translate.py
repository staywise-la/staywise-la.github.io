"""Step 0b: translate non-English review sentences to English with NLLB-200 (local).

    python modules/4_reviews/s02_translate.py --since 2024-01-01    # pass 1 (site + models)
    python modules/4_reviews/s02_translate.py --before 2024-01-01   # pass 2 (trend chart)
    python modules/4_reviews/s02_translate.py --assemble-only

Model: facebook/nllb-200-distilled-600M, converted once to CTranslate2 (int8) so it
runs on a laptop (Apple GPU when available, else CPU):

    ct2-transformers-converter --model facebook/nllb-200-distilled-600M \
        --output_dir data/models/nllb-200-distilled-600M-ct2-int8 --quantization int8

Resumable: identical (language, sentence) pairs are translated once, in chunks of
CHUNK sentences; each chunk is one parquet file in data/interim/reviews/mt_cache/.
A stopped run picks up at the first sentence that is not in the cache.

After translating, the script rebuilds data/processed/review_sentences.parquet:
    review_id, listing_id, date, sent_idx, lang, text_orig, text_en, translated,
    lang_sure, mt_score
`text_en` is what every later step reads. A sentence that still needs translation
(pass 2 not finished) has text_en = null and is left out by later steps.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

import rv_common as C

CT2_DIR = C.MODELS / "nllb-200-distilled-600M-ct2-int8"
HF_NAME = "facebook/nllb-200-distilled-600M"
CHUNK = 10_000


def pending(since: str | None, before: str | None) -> pd.DataFrame:
    s = pd.read_parquet(C.SENTENCES_RAW, columns=["date", "lang", "text_orig", "needs_mt"])
    s = s[s["needs_mt"] & s["lang"].isin(list(C.NLLB_CODE))]
    if since:
        s = s[s["date"] >= since]
    if before:
        s = s[s["date"] < before]
    todo = s[["lang", "text_orig"]].drop_duplicates()
    done = load_cache()
    if len(done):
        todo = todo.merge(done[["lang", "text_orig"]], on=["lang", "text_orig"], how="left", indicator=True)
        todo = todo[todo["_merge"] == "left_only"].drop(columns="_merge")
    # sort by language then length: batches of similar length waste little padding
    todo = todo.assign(n=todo["text_orig"].str.len()).sort_values(["lang", "n"]).drop(columns="n")
    return todo.reset_index(drop=True)


def load_cache() -> pd.DataFrame:
    files = sorted(C.MT_CACHE.glob("part-*.parquet"))
    if not files:
        return pd.DataFrame(columns=["lang", "text_orig", "text_en"])
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).drop_duplicates(["lang", "text_orig"])


class Translator:
    def __init__(self, threads: int = 0):
        import ctranslate2
        from transformers import AutoTokenizer

        try:      # Apple GPU: about 16 sentences a second on an M3 (CPU int8: about 2)
            self.model = ctranslate2.Translator(str(CT2_DIR), device="mps", compute_type="float16")
        except Exception:
            self.model = ctranslate2.Translator(str(CT2_DIR), device="cpu", intra_threads=threads,
                                                compute_type="int8")
        self.tok = AutoTokenizer.from_pretrained(HF_NAME)

    def translate(self, texts: list[str], lang: str, beam: int = 2) -> list[str]:
        self.tok.src_lang = C.NLLB_CODE[lang]
        src = [self.tok.convert_ids_to_tokens(self.tok.encode(t, truncation=True, max_length=200)) for t in texts]
        res = self.model.translate_batch(
            src, target_prefix=[["eng_Latn"]] * len(src), beam_size=beam,
            max_batch_size=64, repetition_penalty=1.1, no_repeat_ngram_size=4,
            max_decoding_length=256,
        )
        out = []
        for r in res:
            ids = self.tok.convert_tokens_to_ids(r.hypotheses[0][1:])
            out.append(self.tok.decode(ids, skip_special_tokens=True).strip())
        return out


def run(todo: pd.DataFrame, threads: int) -> None:
    if todo.empty:
        print("nothing to translate")
        return
    tr = Translator(threads)
    existing = [int(f.stem.split("-")[1]) for f in C.MT_CACHE.glob("part-*.parquet")]
    part = max(existing, default=-1) + 1
    t0, done = time.time(), 0
    for start in range(0, len(todo), CHUNK):
        chunk = todo.iloc[start:start + CHUNK]
        outs = []
        for lang, g in chunk.groupby("lang", sort=False):
            en = tr.translate(g["text_orig"].tolist(), lang)
            outs.append(g.assign(text_en=en))
        tmp = C.MT_CACHE / f"part-{part:05d}.tmp"
        pd.concat(outs).to_parquet(tmp, index=False)
        tmp.rename(C.MT_CACHE / f"part-{part:05d}.parquet")      # only complete chunks count
        part += 1
        done += len(chunk)
        rate = done / (time.time() - t0)
        print(f"  {done:>8,}/{len(todo):,}  {rate:5.1f} sent/s  about {(len(todo) - done) / rate / 60:5.0f} min left",
              flush=True)


def assemble() -> None:
    s = pd.read_parquet(C.SENTENCES_RAW)
    cache = load_cache()
    s = s.merge(cache[["lang", "text_orig", "text_en"]], on=["lang", "text_orig"], how="left")
    can_mt = s["needs_mt"] & s["lang"].isin(list(C.NLLB_CODE))
    s["translated"] = can_mt & s["text_en"].notna()
    # English sentences pass through. Sentences in a language NLLB has no code for
    # (a few dozen, mostly detector noise) pass through too but are marked unsure.
    passthrough = ~s["needs_mt"] | (s["needs_mt"] & ~can_mt)
    s.loc[passthrough, "text_en"] = s.loc[passthrough, "text_orig"]
    s.loc[s["needs_mt"] & ~can_mt, "lang_sure"] = False
    scores = C.INTERIM / "mt_scores.parquet"
    if scores.exists():
        s = s.merge(pd.read_parquet(scores), on=["lang", "text_orig"], how="left")
    else:
        s["mt_score"] = np.nan
    s["mt_score"] = s["mt_score"].astype("float32")
    s = s.drop(columns="needs_mt")
    s.to_parquet(C.SENTENCES, index=False, compression="zstd")
    wait = int(s["text_en"].isna().sum())
    print(f"{C.SENTENCES}: {len(s):,} sentences, {int(s.translated.sum()):,} translated, {wait:,} still waiting")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    ap.add_argument("--before")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--limit", type=int, help="translate only the first N pending sentences (testing)")
    ap.add_argument("--assemble-only", action="store_true")
    a = ap.parse_args()
    if not a.assemble_only:
        todo = pending(a.since, a.before)
        print(f"{len(todo):,} distinct sentences to translate", flush=True)
        run(todo.iloc[:a.limit] if a.limit else todo, a.threads)
    assemble()


if __name__ == "__main__":
    main()
