"""Export web/data/reviews.json for the website (see web/app/modules/reviews.js).

Rules
- Only listings with at least MIN_REVIEWS reviews since 2024 get an entry.
- A complaint is listed for a listing only when at least MIN_MENTIONS of its
  reviews mention it ("recurring"), at most MAX_CONS per listing.
- Every quote is English. A translated quote carries its language and original
  text, and is only used when its translation score (LaBSE) is at least MT_MIN.
- No reviewer names: the file holds review sentences only, never reviewer fields.
"""
from __future__ import annotations

import json

import pandas as pd

import rv_common as C
from airbnb import config

MIN_REVIEWS = 10
MIN_MENTIONS = 2
MAX_CONS = 3
MT_MIN = 0.60
MIN_AREA_REVIEWS = 100


def pick_examples(neg: pd.DataFrame) -> pd.DataFrame:
    """One quote per (listing, topic): confident topic, readable length, safe translation."""
    n = neg[neg["lang_sure"] & neg["text_en"].str.len().between(25, 220)].copy()
    n = n[~(n["translated"] & ~(n["mt_score"] >= MT_MIN))]
    n["rank"] = n["p_topic"] * n["p_neg"] - 0.05 * n["translated"]      # prefer original English on ties
    n = n.sort_values("rank", ascending=False).drop_duplicates(["listing_id", "topic"])
    return n.set_index(["listing_id", "topic"])[["text_en", "text_orig", "lang", "translated"]]


def main() -> None:
    L = pd.read_parquet(C.INTERIM / "listing_reviews.parquet")
    LT = pd.read_parquet(C.INTERIM / "listing_topics.parquet")
    AT = pd.read_parquet(C.INTERIM / "area_topics.parquet")
    D = pd.read_csv(C.OUT / "drivers.csv")
    neg = pd.read_parquet(C.INTERIM / "neg_topics.parquet")
    neg = neg[neg["topic"] != "Other"]
    scores = C.INTERIM / "mt_scores.parquet"
    if scores.exists():
        neg = neg.drop(columns="mt_score", errors="ignore").merge(pd.read_parquet(scores), on=["lang", "text_orig"], how="left")
    neg["listing_id"] = neg["listing_id"].astype("int64")
    ex = pick_examples(neg)

    big = L[L["n"] >= MIN_REVIEWS].set_index("listing_id")
    cons = LT[LT["listing_id"].isin(big.index) & (LT["y"] >= MIN_MENTIONS)].sort_values("share", ascending=False)
    listings: dict[str, dict] = {str(i): {"n_reviews_used": int(r.n), "n_translated": int(r.n_translated), "cons": []}
                                 for i, r in big.iterrows()}
    for r in cons.itertuples():
        entry = listings[str(r.listing_id)]["cons"]
        if len(entry) >= MAX_CONS or (r.listing_id, r.topic) not in ex.index:
            continue
        e = ex.loc[(r.listing_id, r.topic)]
        c = {"topic": r.topic, "n_mentions": int(r.y), "share": round(float(r.share), 4),
             "share_raw": round(float(r.share_raw), 4),
             "above_area": bool(r.above_area), "example": e["text_en"]}
        if e["translated"]:
            c["example_lang"] = C.LANG_NAME.get(e["lang"], e["lang"])
            c["example_orig"] = e["text_orig"]
        entry.append(c)

    area_n = AT.groupby("area")["n"].first()
    keep_areas = area_n[area_n >= MIN_AREA_REVIEWS].index
    areas = {a: {t: round(float(s), 4) for t, s in g.sort_values("share", ascending=False)[["topic", "share"]].values}
             for a, g in AT[AT["area"].isin(keep_areas)].groupby("area")}
    city = AT.groupby("topic")["city_share"].first().sort_values(ascending=False)

    order = ["rating", "cleanliness", "accuracy", "checkin", "communication", "location", "value"]
    drivers = {s: [{"topic": r.topic, "coef": round(float(r.coef), 4),
                    "ci": [round(float(r.ci_low), 4), round(float(r.ci_high), 4)]}
                   for r in D[D["score"] == s].sort_values("coef").itertuples()
                   if r.ci_high < 0 or r.ci_low > 0]            # only effects whose interval excludes 0
               for s in order}

    mix = pd.read_csv(C.OUT / "language_mix.csv").sort_values("share_all", ascending=False)
    languages = {r.language: round(float(r.share_all), 5) for r in mix.head(12).itertuples()}
    senti = json.loads((C.OUT / "sentiment_cascade.json").read_text())
    acc_path = C.OUT / "topic_accuracy.json"
    acc = json.loads(acc_path.read_text()) if acc_path.exists() else {}

    out = {
        "meta": {
            "source": "Inside Airbnb, Los Angeles, 2026-09-14 snapshot", "since": C.SINCE,
            "n_reviews": int(L["n"].sum()), "n_translated_reviews": int(L["n_translated"].sum()),
            "n_listings": int(len(big)), "n_listings_with_cons": int(sum(bool(v["cons"]) for v in listings.values())),
            "share_reviews_with_complaint": round(float(neg["review_id"].nunique() / L["n"].sum()), 4),
            "share_reviews_with_negative_sentence": round(senti.get("share_reviews_with_a_negative_sentence", 0), 4),
            "topics": list(city.index), "topic_accuracy": acc.get("summary", {}),
            "labels_note": "Shares are estimates from an automatic classifier, not exact counts.",
        },
        "listings": listings, "areas": areas, "area_n": {a: int(area_n[a]) for a in keep_areas},
        "city": {t: round(float(s), 4) for t, s in city.items()},
        "drivers": drivers, "languages": languages,
    }
    path = config.WEB_DATA_DIR / "reviews.json"
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    n_cons = sum(len(v["cons"]) for v in listings.values())
    n_tr = sum(1 for v in listings.values() for c in v["cons"] if "example_lang" in c)
    print(f"{path}: {path.stat().st_size / 1e6:.1f} MB; {len(listings):,} listings, "
          f"{out['meta']['n_listings_with_cons']:,} with complaints, {n_cons:,} quotes ({n_tr:,} translated), {len(areas)} areas")


if __name__ == "__main__":
    main()
