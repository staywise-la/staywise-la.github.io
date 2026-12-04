# Module 4: why each model, and does it earn its place?

Written for the presentation and Q&A. Every number comes from a file in `reports/review_insights/` (named in each section) and can be rebuilt with `python modules/4_reviews/s10_validation.py`.

Read this first: **three caveats that apply to everything below.**

1. **The topic labels were made by an AI assistant (Claude), not by people.** 1,190 sentences: 200 random test, 600 random train, 390 extra train aimed at rare topics. "Accuracy" means agreement with those labels.
2. **The test set is only 200 sentences and was used more than once.** Intervals are about ±6.5 points. The encoder (bge instead of MiniLM) and the extra training labels were chosen by cross-validation on the training set, but several models were then compared on the same 200 sentences. Treat small differences between the top models as ties.
3. **The driver results are associations, not causes.** Scores are all-time averages; complaints are counted from 2024.

## The pipeline in one line

Reviews → language detection (fastText) → translation (NLLB-200) → sentences → negative sentences (RoBERTa, with a logistic-regression pre-filter) → topics (logistic regression on sentence embeddings; K-means/GMM for exploration) → per-listing rates (beta-binomial shrinkage) → drivers of ratings (Lasso + bootstrap).

## Summary table

| Step | Model used | Compared with | Result | Verdict |
|---|---|---|---|---|
| Language | fastText `lid.176` | "≥97% ASCII" rule | ASCII rule calls 52% of non-English reviews English and rejects 13,370 English ones | **Needed** |
| Translation | NLLB-200 distilled 600M | no translation | 46/50 checked translations keep the meaning; adds 75,929 reviews | **Useful, imperfect** |
| Negative sentences | RoBERTa sentiment + TF-IDF logistic filter | scoring everything | filter keeps 97% of negatives while scoring 17% of sentences | **Useful; recall vs truth unmeasured** |
| Topics (site) | Logistic regression on bge embeddings | keyword rules, naive Bayes, kNN, RF, SVM, clusters | 71.5% vs 59.5% keywords (paired p = 0.004) | **Useful** |
| Topics (explore) | PCA → K-means / GMM | supervised models | 55–56%, below keyword rules | **Exploration only; not on the site** |
| Fair rates | Beta-binomial empirical Bayes | raw share, area rate | best on later reviews for all 20 topics; error 61% below raw, 4% below area rate | **Useful vs raw; small gain vs area** |
| Drivers | Lasso + bootstrap CIs | OLS, ridge, RF, boosting, one-feature model | Lasso = OLS (penalty ≈ 0); topics add 9 R² points over one feature; trees are worse | **Regression useful; the Lasso penalty itself did nothing** |

## 1. Language detection: fastText

**Why:** the team's cleaning step flags English as "at least 97% ASCII characters". That only catches other scripts. Spanish, French and German are mostly ASCII.

**Evidence** (`validation_language_rule.csv`): of 121,734 reviews fastText calls non-English, the ASCII rule labels 63,550 (52%) as English. It also rejects 13,370 reviews that are English but contain emoji or curly quotes.

**Why not something heavier:** fastText is a linear classifier on character n-grams. It labels 1.89M reviews in a few minutes on a laptop. A Transformer language detector would be slower with no clear gain on full reviews.

**Weak spot:** very short reviews ("Top!", "Super"). We require confidence ≥ 0.5 to call a review non-English, and never show a quote from a review the detector was unsure about.

## 2. Translation: NLLB-200 (pretrained Transformer, transfer learning)

**Why translate at all:** 6.9% of all reviews (8.7% of reviews since 2024) are not English. Dropping them biases the sample toward domestic guests, and the site rule is that every quote shown is English. Translated reviews complain slightly more often: 7.0% mention a complaint topic vs 6.1% of English reviews (`validation_translated_vs_english.csv`), so they are not just noise.

**Why NLLB:** one model covers all ~50 languages we see, runs locally and free, and is reproducible. It is a syllabus item (deep networks, transfer learning) used the way it is used in practice: pretrained, not trained by us.

**Evidence of quality:** LaBSE similarity between source and translation has median 0.91, and 0.9% of pairs fall below 0.6 (`mt_quality.csv`). Reading 50 random pairs: 42 fine, 4 small errors, 4 wrong (`mt_check_result.csv`, checked by the AI assistant). Chinese, Japanese and Korean score lowest (0.83–0.85).

**Honest limit:** 8% clearly wrong at sentence level is not small. That is why a translated quote is only shown when its LaBSE score is ≥ 0.6, is marked "Translated from …", and keeps the original one tap away. Counts and rates are less sensitive to single bad translations than quotes are.

## 3. Negative sentences: RoBERTa sentiment, with a logistic-regression cascade

**Why sentence level:** the median rating is 4.91. Whole reviews cluster into "clean, great host, great location". The complaints sit in single sentences ("only downside was…").

**Why a Transformer and not a word list:** negation and contrast decide the meaning ("could not have been cleaner", "no noise at all"). A bag-of-words model cannot reproduce the Transformer's judgement: our TF-IDF logistic regression, trained on 120,000 Transformer labels, reaches average precision 0.74 against it (`sentiment_cascade.json`). So the simple model is not a substitute.

**Why the cascade:** the Transformer on 2.5M distinct sentences is most of a day on a laptop CPU. The logistic regression is used only as a filter with a high-recall threshold: it passes 17% of sentences and keeps 97% of the Transformer's negatives (measured on a held-out 30,000). The final label is always the Transformer's. This is the same idea as a cheap screening test before an expensive one.

**Evidence it is right:** reading the 200 random test sentences it flagged, about 15 (roughly 1 in 13) were not complaints about the stay ("Can't think of a single negative thing", "We did not want to leave"). Those land in the "Other" class and are not shown.

**Unproven:** recall against the truth. We know the filter loses about 3% of what the Transformer would flag, but we never measured how many real complaints the Transformer itself misses. Rates on the site are therefore lower bounds.

## 4. Topics, unsupervised: PCA → K-means and GMM

**What we did:** MiniLM embeddings (384-d) of 138,045 distinct negative sentences → PCA to 50 dimensions (61% of variance) → K-means and a Gaussian mixture for K = 6…40.

**Were PCA and GMM actually used? Yes, both, and here is what each bought** (`validation_clustering.csv`, 30,000-sentence sample, K = 24):

| | Silhouette (cosine, original space) | Time |
|---|---|---|
| K-means on raw 384-d | 0.0815 | 9.9 s |
| K-means after PCA(50) | 0.0813 | 2.3 s |
| GMM diagonal, after PCA | 0.062 | 3.8 s |
| GMM full covariance, after PCA | 0.041 | 33 s |

- **PCA:** same cluster quality, four times faster, and it makes a full-covariance GMM feasible at all (50×50 instead of 384×384 covariance per cluster). It did not improve the clusters.
- **GMM vs K-means:** GMM was not better. BIC prefers the full-covariance model and keeps falling as K grows, so BIC does not select K here; meanwhile silhouette gets worse. The useful thing GMM told us is that 23% of sentences have no clear cluster (top probability < 0.9 under the diagonal model): complaints overlap.
- **Choosing K:** K-means silhouette peaks at K = 24 (`cluster_selection.csv`), but the curve is flat from 20 to 32.
- **Stability:** rerunning K-means with five seeds gives a mean adjusted Rand index of 0.69. The clusters are only moderately stable.

**Is it useful? As a classifier, no.** Naming each cluster by its most common training label gives 55.0% (K-means) and 56.0% (GMM), below the 59.5% of plain keyword rules. Five of the 24 clusters are generic ("worst stay ever", "would not recommend") rather than topics.

**What it was good for:** discovery and a check on our topic list. 19 of 24 clusters are dominated by one named topic (parking, pests, hot water, check-in codes, Wi-Fi…; see `cluster_names_kmeans.csv` and `clusters_kmeans.md`), so the clusters and our topic list agree. **The site does not use the clusters.** Say this plainly if asked.

## 5. Topics, supervised: logistic regression on sentence embeddings

**All on the same 200 held-out sentences** (`validation_topic_models.csv`):

| Method | Accuracy | 95% CI | Macro-F1 |
|---|---|---|---|
| Always "Other" | 22.5% | 17–29 | 0.02 |
| Naive Bayes on words | 48.0% | 41–55 | 0.35 |
| Logistic regression on words | 54.0% | 47–61 | 0.42 |
| K-means clusters (K=24) | 55.0% | 48–62 | 0.43 |
| Random forest on embeddings | 56.0% | 49–63 | 0.43 |
| **Keyword rules (baseline)** | **59.5%** | 53–66 | 0.54 |
| Logistic regression on MiniLM embeddings | 66.5% | 60–73 | 0.55 |
| **Logistic regression on bge embeddings (site)** | **71.5%** | 65–78 | 0.61 |
| Linear SVM on embeddings | 73.0% | 67–79 | 0.66 |
| kNN on embeddings | 74.5% | 69–81 | 0.64 |
| RBF SVM on embeddings | 74.5% | 69–81 | 0.65 |

**What this shows:**

- **The representation matters more than the classifier.** Every model on word counts (naive Bayes, logistic regression) loses to hand-written keyword rules: 990 labels are too few to learn 21 topics from sparse words. On pretrained sentence embeddings, four different classifiers land at 71–75%. That is transfer learning doing the work.
- **Model vs baseline, paired:** on the same sentences the site model is right where keywords are wrong 45 times, and the reverse 21 times. Difference +12.0 points, 95% CI [+4.0, +19.5], exact McNemar p = 0.004 (`validation_topic_paired.csv`).
- **Random forest is poor here** (56%): trees split one coordinate at a time, and no single embedding coordinate carries a topic.
- **Labels matter** (`validation_topic_learning_curve.csv`): 100 → 49.8%, 200 → 59.3%, 400 → 65.2%, 600 → 66.1%, plus 390 aimed at rare topics → 71.0%. Random labels were levelling off; targeted labels for rare topics gave the last 5 points.

**Why logistic regression when SVM and kNN score 2–3 points higher?** Those gaps are 4–6 sentences out of 200, well inside the interval, so they are ties. Logistic regression gives calibrated-ish probabilities, which we use to pick the example quote for each listing, and it is the simplest of the four. If asked "why not the best one": on this test set there is no statistically best one.

**Ceiling:** each sentence gets one label, but many mention several problems ("dirty, and the AC was broken"). Some "errors" are a valid second topic.

## 6. Fair complaint rates: beta-binomial empirical Bayes

**Problem:** almost half the listings with recent reviews have fewer than 10 of them. "1 of 5 reviews mentions noise" is not a 20% noise problem.

**Model:** for each topic, mentions ~ BetaBinomial(n, m·k, (1−m)·k), where m is the neighbourhood's rate and k is fitted by maximum likelihood. The estimate is (y + m·k)/(n + k). k comes out between 66 and 220 reviews for the common topics (`shrinkage_strength.csv`): a listing needs that many reviews before its own data outweighs its neighbourhood.

**Does it work? Out-of-time test** (`validation_shrinkage_summary.csv`): fit on reviews before July 2025, predict each listing's rate in reviews after (10,750 listings with at least 5 later reviews), averaged over 20 topics:

| Estimate | Squared error (×10⁻⁴) | Log loss per review |
|---|---|---|
| Raw share | 5.57 | 0.0427 |
| City rate | 2.30 | 0.0307 |
| Area rate | 2.25 | 0.0304 |
| **Shrunk share** | **2.17** | **0.0300** |

- Shrunk beats raw by 61% in squared error and has the best log loss on **all 20 topics**.
- **Plain truth:** it beats "just use the neighbourhood rate" by only 4%. Most of the gain is from not trusting raw shares. A listing's own complaint history carries real but small extra information, because complaints are rare events.
- Consequence for the site: the "above typical for its area" flag is deliberately strict (posterior probability > 0.9 and at least 3 mentions), and the panel shows the raw count ("3 of 146 reviews") rather than a percentage.

## 7. What hurts ratings: Lasso with bootstrap intervals

**Setup:** 14,801 listings with ≥ 10 reviews since 2024; target = each review score; features = share of reviews mentioning each of 20 topics; unit = stars per 10 percentage points.

**5-fold cross-validated R², overall rating** (`validation_drivers_cv.csv`):

| Model | CV R² |
|---|---|
| One feature: share of reviews with any negative sentence | 0.494 |
| 20 topic shares, OLS | 0.580 |
| 20 topic shares, Lasso | 0.580 |
| 20 topic shares, ridge | 0.580 |
| 20 topic shares, random forest | 0.551 |
| 20 topic shares, gradient boosting | 0.563 |

**What this shows:**

- **Did Lasso help? No.** Cross-validation picks a penalty of about 3×10⁻⁵, and Lasso, ridge and OLS are identical to three decimals. With 20 features and 14,801 listings there is nothing to regularize. Lasso keeps all 20 topics for the overall rating. We ran it as a check, and the check says ordinary least squares is enough. Say so.
- **Is linear enough? Yes.** Random forest and boosting are worse out of sample (0.55–0.56 vs 0.58), so there is no non-linear structure being missed. Their importance ranking agrees with the regression's (Spearman 0.95, `validation_drivers_ranking.csv`).
- **Do topics add anything over "this listing gets negative reviews"?** One feature already gives 0.49. That part is close to circular: listings with complaints have lower ratings. Topics add 9 points for the overall rating, and more for sub-scores: cleanliness 0.34 → 0.50, check-in 0.30 → 0.43, communication 0.35 → 0.47.
- **The convincing result is the pattern, not the R².** Each sub-score is hit hardest by its own topic: cleanliness by "Cleanliness" (−0.28 [−0.30, −0.27]), check-in by "Check-in and access" (−0.27), communication by "Host and communication" (−0.21), location by "Safety and surroundings" (−0.29), accuracy by "Not as described" (−0.22), value by "Price and fees" (−0.15). Nobody told the topic model about the sub-scores, so this validates the topics.
- **Per mention vs in total.** Per mention, cleanliness (−0.16), small space (−0.15) and "not as described" (−0.14) cost the most overall stars. Weighted by how common each is, cleanliness dominates and "small space" barely matters (it is rare, and its interval is wide: [−0.23, −0.08]).

**Limits to state:** association only; a host's all-time score is compared with complaints from 2024 on; topic shares carry classification error, which biases coefficients toward zero.

## Likely questions, short answers

**Why not just ask an LLM to label every sentence?**
Cost, reproducibility and the course. 140,000 negative sentences through an API is doable but not free or repeatable, and the project is meant to show syllabus methods. We did use an LLM for the 1,190 training labels and say so.

**Your labels are AI-made. Why should we trust 71.5%?**
You should read it as agreement with one careful annotator, not ground truth. Two things do not depend on the labels: the sub-score pattern in the driver analysis, and the out-of-time shrinkage test. A human spot-check of the 200 test labels is the first thing to add.

**K-means did worse than keywords. Why keep it?**
It is not on the site. It was the exploration step: it confirmed the topic list covers what guests write about, and it showed complaints overlap (low silhouette, 23% of sentences without a clear cluster), which is why we moved to a supervised model.

**Why K = 24?**
Silhouette peaks there, but it is flat between 20 and 32, and BIC never turns. There is no sharp "right" K in this data, and we say that instead of pretending.

**Why PCA before clustering?**
Speed and a feasible GMM. It did not change cluster quality (silhouette 0.0813 vs 0.0815).

**Why logistic regression and not the SVM, which scored higher?**
A 3-point gap on 200 sentences is a tie. Logistic regression gives probabilities, which choose the quotes.

**Why Lasso if it equals OLS?**
We expected correlated topic shares and wanted the data to decide. It chose almost no penalty. The intervals come from the bootstrap, not from Lasso.

**Is R² = 0.58 good?**
It is high mainly because "has complaints" predicts "lower rating". The informative part is which topics matter for which sub-score.

**Could bad translations drive the results?**
Translated reviews are 8.7% of the data and 9.8% of the reviews with a negative sentence. Rates would move little without them. Quotes are filtered by translation score and labelled.

**How do you know shrinkage is not just hiding real problems?**
On later reviews it predicts better than the raw share for every topic. And the panel still shows the raw count next to the flag.

**Complaints rise every year in your trend chart. Are stays getting worse?**
We cannot say that. The share of reviews mentioning a complaint goes from 7.3% (2021) to 11.5% (2026), but the data holds only listings that still existed in September 2026. Listings that closed, which may have had more complaints, are missing from the early years, and that alone can create an upward slope. 2026 is also a partial year. The safe statement is "among surviving listings, recent reviews complain more".

**What would you do with another month?**
Human labels for the test set, multi-label topics, measure sentiment recall on a hand-labelled sample, and match the time window of scores and complaints using review dates across the four quarterly snapshots.
