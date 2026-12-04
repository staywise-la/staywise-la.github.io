#!/bin/sh
# Rebuild everything after translation pass 1 (run from the repo root).
# Each step is resumable, so it is safe to run this again.
set -e
PY=${PY:-.venv/bin/python}
D=modules/4_reviews
$PY $D/s02_translate.py --assemble-only     # sentence table with text_en
$PY $D/s03_sentiment.py                     # negative sentences (scores only what is new)
$PY $D/s02b_mt_quality.py                   # LaBSE translation scores
$PY $D/s04_cluster.py                       # PCA -> K-means vs GMM
$PY $D/s05_topics.py                        # topic model + accuracy
$PY $D/s06_rates_drivers.py                 # shrinkage + drivers
$PY $D/s07_export.py                        # web/data/reviews.json
