# Module 4: review insights — ideas and recommended plan

Ideas only, nothing built yet. Written 2026-11-30 against `main` at `827a548`.

## What we start from

- **Data:** `data/processed/reviews.parquet`, 1,890,200 reviews, 7 columns (`review_id`, `listing_id`, `reviewer_id`, `date`, `comments`, `comments_clean`, `is_english`). Sub-scores (`review_scores_*`) are in listings, joined on `listing_id = id`.
- **Language today:** `is_english` is "≥ 97% ASCII". That rule calls most Spanish, French, German, Italian and Portuguese reviews "English", and only catches scripts like Chinese, Korean, Japanese and Russian. So the current English-only filter is both leaky and lossy.
- **Website contract** (`web/README.md`): `reviews.json` = `{listings: {"<id>": {n_reviews_used, cons: [{topic, share, example}]}}, areas: {"<neighbourhood>": {"<topic>": share}}}`. The Reviews tab draws area bars; the shared listing panel shows 2–3 cons with an example quote and "Based on N reviews".
- **Site rules:** no reviewer names, label estimates honestly, files under 20 MB, LLM text says "based on N reviews".
- **Timeline:** week 5 (Nov 30–Dec 6) is report and slides; presentation Dec 7–9. Scope has to fit about one week.

## Step 0: translate every review to English (required for everything below)

1. **Detect language properly.** Run fastText `lid.176` (or `lingua`) on `comments_clean`. Store `lang` and `lang_conf`. Replace the ASCII rule. Report the language mix (share of reviews per language) on the report page; it is a nice data fact by itself.
2. **Limit scope to what we show.** Reviews since 2024-01-01, at most the 100 most recent per listing. This keeps translation to a few hundred thousand sentences.
3. **Split into sentences first, then translate sentences.** Sentence-level translation is more accurate, and the rest of the pipeline works on sentences anyway.
4. **Translator (pick one):**
   - **Recommended: NLLB-200 distilled 600M** (or MarianMT `opus-mt-<lang>-en` for the top 5 languages). Runs locally on a Mac with MPS, free, reproducible, and it is a pretrained Transformer used by transfer learning, which is a syllabus topic.
   - Alternative: Claude Haiku through the Batch API. Better on slang and mixed-language reviews, small cost, but adds an API key and a non-reproducible step.
5. **Quality check:** embed source and translation with LaBSE (a multilingual sentence encoder) and flag pairs with low cosine similarity; hand-check 50 translated sentences across languages and report the pass rate.
6. **Output:** `data/processed/review_sentences.parquet` with `review_id, listing_id, date, sent_idx, lang, text_orig, text_en, translated (bool), mt_score`. Everything downstream reads `text_en` only, so all results are English.
7. **On the site:** an example quote that was translated shows a small "Translated from Spanish" tag, with the original text on hover or tap. The listing panel line becomes "Based on 212 reviews (31 translated)".

## Ideas

Each idea lists the course method, what it adds, and where it shows up.

### A. Complaint topics (core, already in the module README)

- **Method:** pretrained Transformer sentiment model on `text_en` sentences (deep transfer learning) → MiniLM embeddings of negative sentences → PCA to ~50 dims → **K-means vs GMM**, K chosen by BIC and silhouette → name each cluster from its top sentences.
- **Baseline:** keyword rules (already listed as the baseline on the report page).
- **Supervised upgrade:** hand-label ~600 sentences (or LLM silver labels checked by hand), then train **logistic regression / SVM** on the embeddings. Compare keyword rules vs clusters vs supervised on 200 held-out hand labels: that is the "topic accuracy" number the landing page promises.
- **Site:** fills the existing Reviews tab bars and the listing panel cons. No new UI needed.

### B. What hurts ratings most (driver analysis)

- **Method:** for each sub-score (cleanliness, accuracy, check-in, communication, location, value), regress listing score on its topic shares with **linear regression + Lasso**, bootstrap 95% CIs. Optional: **random forest / boosting** with permutation importance as a non-linear check.
- **Site:** new card at the top of the Reviews tab, "Which complaints cost the most stars", a bar per topic with CI whiskers. Same chart goes on the report page.

### C. Fair complaint rates for small listings (shrinkage)

- **Problem:** "1 of 5 reviews mentions noise = 20%" is noise, not signal.
- **Method:** beta-binomial empirical Bayes: shrink each listing's topic share toward its neighbourhood's share, with strength set by review count. Flag a listing when its shrunk share is clearly above the area's (posterior probability > 0.9).
- **Site:** listing panel badge "Noise complaints above typical for Venice"; cons show the shrunk share. Keeps the panel honest for new listings.

### D. Getting better or worse

- **Method:** per listing and topic, **logistic regression** of "sentence mentions topic" on review date (last 12 months vs before), with CI.
- **Site:** small up or down arrow next to a con, e.g. "Cleanliness: mentioned more in the last 6 months".

### E. Reviews vs the listing's own claims (ties to Search)

- **Method:** compare amenity or description claims (`listing_attributes`: quiet, parking, AC, wifi…) with review complaint topics. A "quiet" listing with high noise share gets a "reviews disagree" flag. Topic shares can also become features for the search reranker.
- **Site:** a "Reviews disagree" line in the search result card and the listing panel. Cross-module, so it needs the search owner's buy-in.

### F. Complaint map by area

- **Method:** area topic shares from A, then **K-means or spectral (graph) clustering** of neighbourhoods by complaint profile (e.g. "nightlife noise", "parking-hard hillside").
- **Site:** a "Complaints" layer on the Market map tab, and the existing `areas` block of `reviews.json`.

### G. Pros and cons summary (LLM, stretch)

- **Method:** LLM writes 3 pros and 3 cons from the listing's own `text_en` sentences, each line citing sentence ids. Hallucination check: an NLI Transformer tests whether each line is entailed by its cited sentences; report the unsupported-claim rate.
- **Site:** listing panel "In short" block with "based on N reviews", above the cons.

### H. What international guests notice (report finding)

- **Method:** topic shares by review language (only possible because of Step 0), chi-square or logistic regression with language as a factor.
- **Site:** one chart on the report page, e.g. "non-English reviewers mention transit and AC more". Good presentation slide.

## Recommended pick

**Step 0 + A + B + C**, with H as a cheap bonus because the language data is already there.

- It fills the site's existing slots (Reviews tab, listing panel, report section) without UI changes from Joey.
- It covers four syllabus areas: deep transfer learning (sentiment, translation), unsupervised learning (PCA, K-means, GMM), supervised learning with regularization (logistic regression, Lasso), and model selection (BIC, bootstrap CIs).
- It gives the two numbers the site already promises: topic accuracy vs the keyword baseline, plus a driver chart with confidence intervals.
- Skip G (LLM summaries) unless A–C are done by about Dec 3; it adds an API key and an evaluation that's slow to do well.

### Proposed `reviews.json` (backward compatible)

```json
{
  "listings": {
    "<id>": {
      "n_reviews_used": 212, "n_translated": 31,
      "cons": [{"topic": "Street noise", "share": 0.031, "share_raw": 0.04,
                "above_area": true, "example": "…", "example_lang": "es",
                "example_orig": "…"}]
    }
  },
  "areas":   {"<neighbourhood>": {"<topic>": 0.031}},
  "drivers": {"cleanliness": [{"topic": "Dirty", "coef": -0.12, "ci": [-0.15, -0.09]}]},
  "languages": {"en": 0.86, "es": 0.04, "fr": 0.03}
}
```

Only listings with at least 10 used reviews get an entry, which keeps the file well under 20 MB.

### Order of work

1. Language detection + sentence split + translation → `review_sentences.parquet` (longest compute; start first, run in background).
2. Keyword baseline + hand labels (while translation runs).
3. Sentiment, embeddings, K-means/GMM, supervised topic classifier, accuracy table.
4. Shrinkage + driver regression.
5. Export `web/data/reviews.json`, update `reviews.js` (translated tag, driver card), report section.

## Open questions for Kevin

- Translator: local NLLB (recommended, free, reproducible) or Claude Haiku batch (better quality, needs a key)?
- Is it OK to cap at 100 recent reviews per listing since 2024, or must every review ever be translated?
- The Google Drive folder needed a Google sign-in in my browser, so I worked from the repo's data docs. If the reviews there differ from `data/processed/reviews.parquet` as documented, tell me.
