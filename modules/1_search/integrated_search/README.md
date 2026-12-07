# StayWise integrated local search (v30)

The launcher now loads `serving_integrated_v30`. This release changes only the pets/kitchen query-state heads to the validation-selected, six-layer fine-tuned MiniLM checkpoint from v27. Other query heads, all document classifiers, gates, index and hard filters retain v22 behavior. The new query holdout improved from 12/24 to 17/24 (six improved, one regressed); this is a small AI-authored query test, not full-corpus accuracy. Unsupported requests still have known misses. See the local v30 report for all limitations.

Close the old launcher window before restarting. The launcher refuses to silently reuse an older server. `--bundle data/processed/search/serving_integrated_v22` runs the preserved baseline. Runtime also needs `neural_query_v25.py`, and the v30 bundle includes `query.pt` plus `query_config.json`. The downloaded DeBERTa model is experimental and is not required by this release.

The runnable search module connects natural-language query parsing, structured constraints, full eligible-corpus learned retrieval and per-condition learned evidence gates. It uses the v27 hybrid query model (v21 parking/unsupported heads retained) and v19 document models (the kitchen classifier retains its validated older baseline). It does not use BM25, amenity lists as search text, or an external LLM API.

## Run

On the original computer, double-click `Start-StayWise-ML.cmd` at the repository root. It opens the local browser app at `http://127.0.0.1:8766`. Keep the process window open while using the app. A second launch reuses the existing server.

```powershell
.venv\Scripts\python.exe -X utf8 modules\1_search\integrated_server.py
```

Required runtime files:

- `data/processed/search/serving_integrated_v30/`: manifest, model pickle, numeric retrieval arrays, physical listing catalog/groups, query checkpoint/configuration, and preserved baseline reference outputs.
- `data/models/minilm-local/`: the matching local pretrained encoder/tokenizer.
- Python dependencies already in the repository ML environment: numpy, scipy, pandas/pyarrow for export, scikit-learn, torch, sentence-transformers. Use the existing project requirements and matching model environment.

Team data/model distribution: **見團隊 Drive（群組釘選訊息）**. Do not commit data, weights or caches. This bundle is local; it has not been uploaded or deployed publicly by this change. The baseline is exported by `export_integrated_v22.py`; the accepted query update is exported by `export_integrated_v30.py`. Both refuse to overwrite completed bundles. Runtime loads exported artifacts directly. Keep `parser_v21.py`, `scoped_v19.py`, and `neural_query_v25.py` beside the integrated module. The low-level `IntegratedSearch()` default retains v22 for historical experiment reproducibility; the app passes the v30 bundle explicitly. Library callers wanting the release should likewise specify the v30 path.

## Search order and supported scope

1. Parse structured English constraints; combine explicit form fields by intersection/stricter bounds. Conflicts and unsupported numeric/location interpretations require correction.
2. Filter **all physical latest-snapshot bookable, nonempty listings**, retaining duplicate members at this stage. Missing required metadata fails the corresponding filter.
3. Select one eligible representative per duplicate-description group. If the original indexed representative fails a hard condition but a sibling passes, use that sibling. Group vectors retain the original indexed description/title; the actual selected member's text is scored by the evidence model.
4. Retrieve candidates over the entire eligible group index using dense MiniLM and learned attribute projections, including topic-centroid routes. This is full eligible-corpus retrieval, not exhaustive expensive reranking of every listing.
5. Apply all required learned evidence gates (AND). Rank accepted results by learned support, with optional learned preferences receiving a 15% ranking weight when required conditions are also present. Preferences are never mandatory filters. Display uncertain candidates separately and exclude predicted contradictions from that separate list.

Hard fields: minimum/maximum historical nightly USD quote, listed neighbourhood(s), excluded neighbourhood(s), guest capacity, minimum bedroom count, stay length and room type. Quotes have a stay-length basis: when both budget and stay length are supplied, require matching `price_quote_nights`; do not apply a monthly quote to a short visit. Dates, travel times and landmark radius search are not available. Four historical snapshots are not mixed as concurrent bookable inventory; search uses the newest snapshot and makes that visible.

Learned conditions: ordinary guest dog permission, guest-usable cooking stove, free overnight parking. Negative property requirements, paid-parking-only requests, detailed breed/size conditions, quietness, pools and other unsupported requirements are not guaranteed. Natural-language parsing can still err; show the interpreted requirements/preferences and provide explicit manual condition selection. An explicit manual override replaces semantic conditions, while hard filters remain enforced.

Historical prices are not live rates, fees or date-specific availability. The broad source-label policy permits full/fully-equipped/chef kitchen inference; source snippets are not independently verified rationales. Scores are not calibrated probabilities. Integration tests prove logical filter enforcement and frozen-score parity, **not** general retrieval accuracy.

## Local API

`GET /api/health`: readiness and catalog scope/areas.

`POST /api/search`, JSON:

```json
{
  "query": "I need to bring my dog and use a stove, in Pasadena under $350 a night.",
  "filters": {"guests": 2, "bedrooms": 1},
  "limit": 10
}
```

Optional `semantic_override` explicitly replaces text-derived amenity conditions:

```json
{"requirements": ["kitchen"], "preferences": ["pets"]}
```

Response fields include `status`, `hard_filters`, `parsed`, `counts`, `results`, `needs_verification`, `issues`, `notes`, snapshot and timing. Status may be `matches`, `no_hard_matches`, `no_confident_matches` or `needs_clarification`. Each returned row contains the actual listing's metadata and source text. `results` pass all hard filters and model gates; `needs_verification` passes hard filters but not all learned requirements. No confident candidate does not establish that the whole corpus has no suitable listing.

The service binds only to loopback, checks Host/Origin, does not enable cross-origin requests and serializes inference. It is a local demo/API, not a hosted GitHub Pages backend. Only public listing scores are cached in SQLite; user query histories are not stored. Adding a hosted backend and deployment authentication is a separate deployment task.

## Verification

```powershell
.venv\Scripts\python.exe -X utf8 modules\1_search\test_integrated_v22.py
.venv\Scripts\python.exe -X utf8 modules\1_search\verify_integrated_v22.py
node --check modules/1_search/integrated_search/web/app.js
```

The model comparison checks exported direct inference against frozen prior outputs. Actual searches assert every displayed candidate's hard constraints and every accepted required model gate. Synthetic contract tests cover price inclusivity, ranges, number words, location ambiguity, missing values, quote length, conflicts and filtering before deduplication.
