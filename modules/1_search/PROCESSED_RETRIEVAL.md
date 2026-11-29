# Retrieval experiment using the 2026-11-24 processed build

Run from the repository root in the existing environment:

```powershell
.venv/Scripts/python modules/1_search/processed_retrieval.py prepare
.venv/Scripts/python modules/1_search/processed_retrieval.py encode
.venv/Scripts/python modules/1_search/processed_retrieval.py train
.venv/Scripts/python modules/1_search/processed_retrieval.py evaluate
.venv/Scripts/python modules/1_search/processed_retrieval.py search --query "Our terrier is coming along, so he needs to be welcome too."
```

Requires pandas, pyarrow, numpy, scipy, scikit-learn, sentence-transformers and
the existing local MiniLM model at `data/models/minilm-local`. No API key is
needed. Shared tables are read through `airbnb.load.load_processed`. The module
sets the default DATA_DIR to the repository's data folder; an explicit environment
override is honored. Download the entire team's processed build before preparing.

All artifacts go to `data/processed/search/processed_v3/` and must not be committed.
`model.pkl` contains the trained classifiers and fitted text vectorizer; only load
the trusted locally produced file. The existing desktop search remains unchanged.
The new command demonstrates search on the held-out 5,010-listing evaluation
corpus, not the entire current LA inventory. This count is build-specific.

## What is learned

Thirty L2 logistic regressions learn to predict **listed** amenities from the
title and description. One model uses frozen, locally encoded MiniLM features;
the other uses learned unigram/bigram TF-IDF features. The encoder is not fine-tuned
in this experiment. Fitting a classifier is supervised machine learning; this
is not an end-to-end trained query/document dual encoder.

Only training-row attributes are training targets. There are no amenity-list
features, IDs, location, prices or rating features. A query's MiniLM embedding
produces soft weights over 30 fixed natural-language attribute descriptions.
Those weights score the predicted attributes of each candidate. An optional
rank blend with direct MiniLM similarity is selected using June validation
nDCG@10. Neither query ground-truth intent nor test-row attributes enter scoring.

False means **unlisted**, not confirmed absent. Training and metrics are weakly
supervised proxies for agreement with host declarations, not verified truth.
The model's ability to distinguish explicit positive and negative statements
must be tested separately; bag-of-words bigrams do not guarantee negation handling.

## Evaluation safeguards and limits

- Form connected components across all four quarters, joining identical listing
  IDs and exact cleaned descriptions. Hash components into 70/15/15 train/val/test.
  Quarter-local `desc_dup_group` integers are not treated as globally unique IDs.
- Train on available December/March rows, one latest row per training ID.
  Validate on June and evaluate on September with disjoint components.
- Keep only bookable listings. For generic template descriptions use title only.
  Each exact-description group has one deterministic representative answer;
  its own attributes are scored, without taking an optimistic union across units.
- Full cleaned title/description is encoded in overlapping token chunks and
  averaged. All methods rank the same deduplicated candidates, without oracle
  area/price/amenity filters. Reviews are not inputs in this controlled experiment.
- Compare BM25 (retaining no/not), pretrained MiniLM, both supervised models and
  the validation-selected blend. Include random expected precision, per-intent
  results, query-intent mapping and a deliberately wrong-query diagnostic.
- Queries are assistant-authored: 12 intents, two validation and three test
  phrasings each. Bootstrap intervals resample the 12 intent families, not the
  36 paraphrases as independent humans. This is a small controlled benchmark.
- Queries request positive amenities. Exclusions, compound requirements,
  price/area parsing and subjective quietness are not covered. The soft intent
  representation is limited to the 30 predefined attributes.
- The new protocol differs from the older June 300-query oracle-filtered
  experiment. Percentages from the two protocols cannot be compared directly.
- Splits do not guarantee unseen hosts or property brands. Near-duplicate
  descriptions with small wording changes can remain; exact duplicate checks
  do not establish generalization to new operators or genuinely novel language.

The test split belongs only to this experiment: earlier experiments may have
seen these raw listings. Models here start from the original pretrained MiniLM,
not those earlier trained checkpoints. Do not tune on this test report and then
continue to call it an untouched test.

## Review data provenance

The connector could download the listings, attributes, calendars and metadata,
but rejected the 528 MB reviews file due to its 256 MiB limit. Public download
also failed. Reviews were rebuilt from the already downloaded September raw
file with the exact `clean.py` blob named in the team's processing record.
The rebuilt 1,890,200-row report matches the shared build report exactly; this
does not claim the Parquet bytes are identical across library versions.

## Outputs

- `protocol.json`, `data_audit.json`: input/split decisions and counts.
- `selection.json`: validation-only model selection.
- `evaluation.json`: metrics, uncertainty, baselines and diagnostics.
- `*_run.json`, `examples.json`: reproducible rankings and readable examples.
- `train.parquet`, `validation.parquet`, `test.parquet`: exact experiment rows.
- `model.pkl`, `*_embeddings.npy`: learned models and encoded features.

Source changes stay on the search branch. Review the file list before any
commit; never include data or model artifacts in a GitHub PR.
