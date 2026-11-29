# Learned search: MiniLM cross-encoder v6

This implementation replaces the search tab's keyword demo with a learned
query–description ranker. It ships a CLI, a loopback-only web demo, a portable
bundle exporter, and a training entry point. There is **no keyword or cosine-only
fallback** when the learned service is unavailable.

## Model choice and scope

Among the three trained rankers compared on the same v6 challenge, the
cross-encoder had the highest support@3 and lowest contradiction@3. This PR
selects it at the project owner's request **after inspecting those results**.
It is not a new independent validation of the model choice. The earlier
validation-only selection across *all* methods chose sentence similarity.
The cross-encoder's epoch 2 checkpoint was selected using validation only.

| Method | Support@3 | Contradiction@3 | Unknown@3 |
|---|---:|---:|---:|
| Previous learned evidence ranker v5 | 33.33% | 33.33% | 33.33% |
| Logistic ranker with expanded training data | 33.33% | 38.89% | 27.78% |
| **Cross-encoder v6 (integrated here)** | **55.56%** | **11.11%** | **33.33%** |
| Frozen document similarity, comparison only | 66.67% | 16.67% | 16.67% |
| Frozen sentence similarity, comparison only | 44.44% | 33.33% | 22.22% |

These are **AI-labelled, keyword-enriched candidate-pool results**, not full
corpus retrieval accuracy. The test has 34 real listings, three intents
(dogs/free overnight parking/stove cooking), and two phrasings per intent:
68 scored pairs but only three independent intent groups. Both phrasings reuse
the same candidates. The test has already been used and must not be reused for
tuning while still being called unseen.

Using `airbnb.evaluate.bootstrap_ci` after averaging the two phrasings within
each intent gives support@3 CI [33.33%, 66.67%] and contradiction@3 CI
[0%, 33.33%] for the cross-encoder (seed 6740). With only three groups, these
intervals are descriptive and highly unstable; no significance claim is made.
Three-class macro F1 was 0.385. The model still ranks a no-pets listing in the
top three for both dog-query phrasings. Unknown means **not established by the
text**, not that the amenity is absent. Some full-kitchen/free-parking labels
involve ordinary-language inference and need human review.

## Pipeline

1. The exported catalog retains the evaluated 5,010 bookable September 2026
   listings, with duplicate description groups already collapsed by the earlier
   split preparation. It is a subset, not all 179,205 four-quarter rows.
2. A frozen MiniLM query embedding retrieves the union of top 30 document-cosine
   candidates and top 30 candidates from the learned attribute heads. The heads
   were trained using structured attributes as targets; no amenity strings enter
   the title/description embeddings. Only numeric coefficients are exported.
3. A cross-encoder jointly reads each query/description pair and predicts
   `supported`, `contradicted`, `unknown`. Sort by the supported-class score.
   No classifier score is advertised as calibrated confidence or verified fact.

The six-layer MiniLM's last two transformer layers and a new three-class head
were trained. Training comprised 233 real-text pairs (129 unique listings) and
108 explicitly synthetic training-only pairs, totalling 341. There were 14
real validation listings and 34 real test listings. Source IDs, historical hosts,
and cross-split near-text matches were excluded during experiment preparation.
Train/validation/test query wording differs, but the intent categories overlap.
No reviews, amenity lists, price/location features, annotation reasons or quotes
enter the cross-encoder. There is no LLM parser or confirmed structured filtering.

## Run locally

From the repository root, with Python 3.10+:

```sh
pip install -r requirements-core.txt
pip install -r requirements-ml.txt
pip install -e .
```

Download the two complete folders from the **team Google Drive**:

- [serving_cross_encoder_v6](https://drive.google.com/drive/folders/1Mml7FT-I-EkUNLEFC5Le0Clh9hO0GC00)
  → `data/processed/search/serving_cross_encoder_v6/` (four files).
- [minilm-local](https://drive.google.com/drive/folders/1vyFbny9OdYIH83neQVNuJjhTQnHvbKog)
  → `data/models/minilm-local/` (ten files, including `1_Pooling/config.json`).

Keep these original file names/extensions, including `.pt` and `.npz`, even if
Drive displays them as ZIP files. They are model formats, not archives to unpack.
Do not flatten the `1_Pooling` subfolder. A fresh clone plus the team's processed
listings alone is not sufficient without these two model folders.

The complete preparation, training and evaluation source chain is documented in
[REPRODUCE_MODEL.md](REPRODUCE_MODEL.md). Frozen AI-labelled inputs are also shared
off-git there; neither weights nor real annotation records are committed.

Expected layout (all ignored):

```text
data/models/minilm-local/                   # full local SentenceTransformer folder
data/processed/search/serving_cross_encoder_v6/
  manifest.json                            # hashes, class order, corpus metadata
  catalog.json                             # listing fields, IDs remain strings
  retrieval.npz                            # embeddings/prototypes/head parameters
  cross_encoder.pt                         # selected epoch 2 weights
```

```sh
python modules/1_search/run_learned_search.py --bundle data/processed/search/serving_cross_encoder_v6 --base-model data/models/minilm-local --query "Can my dog stay here with me?"
python modules/1_search/serve_learned_search.py --bundle data/processed/search/serving_cross_encoder_v6 --base-model data/models/minilm-local
```

Open **http://127.0.0.1:8765/app/#search**. The server serves only `web/`, never the
model/data directories. It binds to loopback and accepts same-origin requests.
The site's other tabs and inherited sample-data banner still use their configured
sample data; the Search results explicitly distinguish their real descriptions.
Results register their string IDs with the shared listing panel. Missing backend
or invalid response shows an unavailable message, not silently different ranking.
An empty result is not evidence that no eligible property exists.

GitHub Pages remains static: merging this PR does not deploy a Python backend.
For remote serving, a separately operated service must implement this API, and
the site's shared `API_BASE` configuration must point to it. The bundled local
server is a demonstration server, not a public deployment.

## API contract

`POST /api/search`, JSON `{"query": "Can my dog stay?", "filters": {}}` returns:

```json
{
  "ok": true,
  "model": "minilm-cross-encoder-v6",
  "results": [{
    "listing_id": "string-id",
    "listing": {"id": "string-id", "name": "...", "text": "..."},
    "score": 0.5,
    "evidence_label": "supported",
    "class_scores": {"supported": 0.5, "contradicted": 0.1, "unknown": 0.4},
    "why": "Model-ranked match; confirm the house rules."
  }],
  "parsed": {}, "ms": 750, "corpus_size": 5010
}
```

The abbreviated `listing` also carries the shared card's neighbourhood,
room_type, accommodates, bedrooms, price, min_nights, rating, n_reviews and
is_bookable_next_year fields. Scores above are illustrative, not a real result;
`evidence_label` in actual responses is the highest-scoring class.
Nonempty `filters` are rejected rather than pretended to be applied. Queries are
limited to 1,000 characters and 96 model tokens. Pairs use at most 384 tokens;
none of the v6 train/validation/test examples exceeded that limit. A future
longer serving description can be truncated, so later conditions may be missed.

## Export the original experiment

If the owner already has `processed_v3/`, `generalization_v4/`, and `contrast_v6/`
under the local processed/search folder:

```sh
python modules/1_search/export_learned_search.py --source data/processed/search --base-model data/models/minilm-local --output data/processed/search/serving_cross_encoder_v6
```

The output directory must be new. The converter reads the owner's trusted local
attribute-head pickle once, exports plain numeric parameters, loads authoritative
metadata through `airbnb.load.load_processed`, and verifies that text/bookability
still match the embedding catalog. Serving never unpickles. Bundle hashes detect
accidental mismatches, not malicious substitutions. The matching local base
encoder/tokenizer is also checked before use.

## Reproduce training

Labels are off-git, not embedded in code. Download and extract the
[frozen input archive](https://drive.google.com/file/d/1PfBWeYDk_PWR4DJX-PCr4HbFFBjNnO6l/view?usp=drivesdk)
into `data/processed/search/` for v6 `training_pairs.json` and
`validation_real_annotations.json`. Both are lists of objects
with `query`, `provided_text`, `label`, and `source_group` or `listing_id`.
Training-only synthetic records identify their `origin` explicitly. Supply host
groups where available; the entry point rejects overlapping IDs/groups/exact
text/host metadata and repeated query wording. The earlier near-text/host audit
must still be retained when preparing new datasets; this input validation alone
does not recreate it.

```sh
python modules/1_search/train_learned_search.py --train data/processed/search/contrast_v6/training_pairs.json --validation data/processed/search/contrast_v6/validation_real_annotations.json --base-model data/models/minilm-local --output data/processed/search/cross_encoder_reproduction
```

Four epochs, batches of 8, weighted three-class cross entropy, AdamW learning rates
2e-5 for encoder layers and 3e-4 for the head. Select validation support@3, then
macro F1; ties retain the earlier epoch. The default seed is
`airbnb.config.RANDOM_SEED + 6 = 6746`, preserving the frozen v6 run rather than
silently changing its seed after observing the test. No test file is read by the
training entry point. Fresh evaluation is required for any subsequent model.

Tested with torch 2.15.0, transformers 5.22.2, sentence-transformers 6.2.0,
numpy 2.5.4, pandas 3.1.1, scipy 1.18.1, scikit-learn 1.9.1, pyarrow 26.0.1,
pytest 9.2.0 on Windows CPU. Exact reproducibility also depends on those versions.

## Validation

```sh
pytest tests -q
node --test tests/search_module.test.mjs
```

Unit/contract tests require no downloaded weights or listing data. Local artifact
smoke validation returned exactly the original experiment's top ten IDs, with
maximum score difference 2.98e-8. One warm query took 753 ms on the author's CPU;
this is a smoke observation, **not** a p50/p95 latency benchmark. Browser checking
confirmed ten real results and the shared listing detail panel. The original
model's limitations remain; integration does not establish improved accuracy.
