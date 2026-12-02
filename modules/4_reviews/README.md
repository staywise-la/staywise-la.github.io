# Module 4: Review insights

**Goal:** show users the real downsides of a listing without reading 100 mostly positive reviews, and show hosts what to fix first.

**Owner:** Kevin

The plan and the options we did not build are in [IDEAS.md](IDEAS.md). Why each model was chosen, whether it helped, and likely Q&A are in [MODEL_RATIONALE.md](MODEL_RATIONALE.md). Results are on the report page (`web/report/#reviews`) and in the Reviews tab of the app.

## What is built

| Step | Script | Method | Output |
|---|---|---|---|
| 0a | `s01_language_sentences.py` | fastText language detection, sentence split | `data/processed/review_lang.parquet`, `data/interim/reviews/sentences_raw.parquet` |
| 0b | `s02_translate.py` | NLLB-200 (distilled 600M) through CTranslate2, resumable in 10k chunks | `data/processed/review_sentences.parquet` (`text_en` is what every later step reads) |
| 0c | `s02b_mt_quality.py` | LaBSE similarity between original and translation | `mt_score`, quality tables |
| A1 | `s03_sentiment.py` | RoBERTa sentiment model, with a TF-IDF logistic regression filter so it only scores likely negatives | `negative_sentences.parquet` |
| A2 | `s04_cluster.py` | MiniLM embeddings → PCA(50) → K-means vs GMM, K by silhouette and BIC | cluster tables |
| A3 | `s05_topics.py` | keyword rules vs clusters vs logistic regression / SVM on embeddings | `neg_topics.parquet`, accuracy table |
| C, B | `s06_rates_drivers.py` | beta-binomial shrinkage; Lasso with bootstrap intervals | listing and area rates, `drivers.csv` |
| export | `s07_export.py` | | `web/data/reviews.json` |
| figures | `s08_figures.py` | | `reports/figures/reviews_*.png` |
| trends | `s09_trends.py` | same models on reviews since 2021 | `reports/figures/reviews_trends.png` |
| checks | `s10_validation.py` | each model against simpler and stronger alternatives | `reports/review_insights/validation_*.csv` |

Small result tables and the labelled sentences are in `reports/review_insights/`.

## Results (2026-09-14 snapshot, reviews since 2024)

- 869,743 reviews, 3.08M sentences; 6.9% of all reviews are not English and are translated.
- 4.6% of sentences are negative; 6.2% of reviews mention one of the 20 complaint topics.
- Topic accuracy on 200 held-out sentences: keyword rules 59.5%, K-means clusters 55.0%, logistic regression on embeddings **71.5%** [65.0%, 77.5%].
- Each sub-score is hit hardest by its own topic (cleanliness by "Cleanliness", check-in by "Check-in and access", and so on). For the overall rating: cleanliness, small space and "not as described" cost the most.
- Trend: the share of reviews mentioning a complaint topic rises from 7.3% (2021) to 11.5% (2026, to mid-September). Caveat: only listings still alive in September 2026 are in the data.
- 14,801 listings with 10+ reviews are on the site; 5,835 have at least one recurring complaint; 2,287 are flagged above their area on some topic.

## How to run

```bash
pip install -r requirements-ml.txt
python -m airbnb.clean                                   # data/processed/
python modules/4_reviews/s01_language_sentences.py       # about 10 minutes
ct2-transformers-converter --model facebook/nllb-200-distilled-600M \
    --output_dir data/models/nllb-200-distilled-600M-ct2-int8 --quantization int8
python modules/4_reviews/s02_translate.py --since 2024-01-01    # about 3 hours on an M3 laptop
sh modules/4_reviews/run_all.sh                          # everything else, about 2 hours the first time
python modules/4_reviews/s02_translate.py --before 2024-01-01   # older reviews, only for trends
```

Every step caches its work, so a stopped run continues where it left off.

## Caveats

- **Labels are AI-made.** The 1,190 labelled sentences (`reports/review_insights/silver_labels.csv`) were labelled by an AI assistant, not a person. Spot-check them before quoting the accuracy as human-level truth.
- One topic per sentence, although some sentences mention several problems.
- Listing scores are all-time averages; complaints are counted from 2024. Driver results are associations, not causes.
- Machine translation errs, more often for Chinese, Japanese and Korean. A translated quote is only shown when its LaBSE score is at least 0.6, and the site marks it as translated.

## Reminders

- Do not show reviewer names on the website.
- Quotes may only come from the listing's own reviews; never add facts.
