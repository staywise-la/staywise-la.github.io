// Review Insights slides for the StayWise LA final deck (ISyE 6740).
// Colors are fixed hex so the slides keep the deck's navy/gold look when pasted in.
const pptxgen = require("pptxgenjs");

const NAVY = "003057", GOLD = "A4925A", OLIVE = "857437", CARD = "EEF1F6", INK = "1F2937",
  MUTED = "5F6B7A", WHITE = "FFFFFF", LINE = "D5DBE5", SOFT = "B8C2D3";
const FONT = "Roboto";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";            // 13.33 x 7.5 in
pres.title = "StayWise LA: Review Insights";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.52, y: 0.38, w: 12.3, h: 0.85, fontFace: FONT, fontSize: 34, bold: true, color: GOLD, align: "left", valign: "middle", margin: 0 }, text: "" } }],
});

const txt = (s, t, o) => s.addText(t, Object.assign({ isTextBox: true, fontFace: FONT, color: INK, margin: 0, valign: "top" }, o));
const sub = (s, t) => txt(s, t, { x: 0.55, y: 1.28, w: 12.2, h: 0.4, fontSize: 15, color: MUTED });
const card = (s, x, y, w, h, fill = CARD) => s.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: 0.08 });
const foot = (s, t) => txt(s, t, { x: 0.55, y: 6.62, w: 10.2, h: 0.5, fontSize: 10.5, color: MUTED });
function soWhat(s, lead, rest, y = 5.55, h = 0.85, w = 12.2) {
  card(s, 0.55, y, w, h, NAVY);
  txt(s, [{ text: lead + " ", options: { bold: true, color: "D6C58A" } }, { text: rest, options: { color: WHITE } }],
    { x: 0.8, y, w: w - 0.5, h, fontSize: 15.5, valign: "middle" });
}
function stat(s, x, y, w, big, label, color = NAVY) {
  txt(s, big, { x, y, w, h: 0.75, fontSize: 38, bold: true, color });
  txt(s, label, { x, y: y + 0.78, w, h: 0.75, fontSize: 13.5, color: INK });
}
function titled(s, x, y, w, h, head, lines, size = 13.5) {
  card(s, x, y, w, h);
  txt(s, head, { x: x + 0.22, y: y + 0.16, w: w - 0.44, h: 0.38, fontSize: 16, bold: true, color: NAVY });
  txt(s, lines.map((l, i) => ({ text: l, options: { breakLine: i < lines.length - 1, paraSpaceAfter: 5 } })),
    { x: x + 0.22, y: y + 0.6, w: w - 0.44, h: h - 0.72, fontSize: size, color: INK });
}
// Fixed-geometry table drawn from shapes: rows cannot grow and push into what sits below,
// whichever app or font renders the slide.
function table(s, rows, x, y, w, colW, opts = {}) {
  const rowH = opts.rowH || 0.4, headH = opts.headH || rowH, fs = opts.fontSize || 13;
  const total = colW.reduce((p, c) => p + c, 0), k = w / total, cw = colW.map((c) => c * k);
  s.addShape(pres.ShapeType.rect, { x, y, w, h: headH, fill: { color: NAVY }, line: { color: NAVY, width: 0 } });
  rows.slice(1).forEach((r, i) => s.addShape(pres.ShapeType.rect, { x, y: y + headH + i * rowH, w, h: rowH, fill: { color: i % 2 ? CARD : WHITE }, line: { color: LINE, width: 0.75 } }));
  rows.forEach((r, i) => {
    let cx = x;
    const cy = i === 0 ? y : y + headH + (i - 1) * rowH, ch = i === 0 ? headH : rowH;
    r.forEach((c, j) => {
      const o = typeof c === "object" ? c : { text: c };
      const base = i === 0 ? { bold: true, color: WHITE } : { color: INK, bold: j === 0 && !!opts.boldFirst };
      txt(s, o.text, Object.assign({ x: cx + 0.1, y: cy, w: cw[j] - 0.16, h: ch, fontSize: fs, valign: "middle" }, base, i === 0 ? {} : (o.options || {})));
      cx += cw[j];
    });
  });
}
const slide = (title, notes) => { const s = pres.addSlide({ masterName: "CONTENT" }); s.addText(title, { placeholder: "title" }); s.addNotes(notes); return s; };

// ---------------------------------------------------------------- 1. pipeline
{
  const s = slide("Reviews: 1.89M Reviews to Real Complaints",
    "Reviews are almost all positive: the median rating is 4.91. So we don't model whole reviews. We find the few negative sentences, sort them into complaint topics, and then ask two things: how often does each listing really get each complaint, and which complaints cost stars. There are six steps. Step one, language detection, is an off-the-shelf preprocessing tool. Every other step uses a method from this course: pretrained Transformers used through transfer learning, logistic regression, PCA, K-means and Gaussian mixtures, regularization with model selection, and linear regression with Lasso. For each step we compared the model with a simpler alternative. I'll show you where the model helped, and I'll also tell you where it didn't.");
  sub(s, "Research question: what do guests complain about, how often per listing, and which complaints cost stars?");
  const steps = [["1. Detect", "language", "Off-the-shelf tool (preprocessing)"], ["2. Translate", "to English", "Pretrained Transformer"], ["3. Negative", "sentences", "Transformer + logistic regression"],
    ["4. Topics", "20 complaints", "PCA, K-means, mixture model → logistic regression"], ["5. Fair rates", "per listing", "Regularization + model selection"], ["6. Drivers", "of ratings", "Linear regression, Lasso"]];
  const w = 1.88, gap = 0.184, y = 1.95, h = 1.75;
  steps.forEach((st, i) => {
    const x = 0.55 + i * (w + gap), dark = i === 5;
    card(s, x, y, w, h, dark ? NAVY : CARD);
    txt(s, st[0], { x: x + 0.14, y: y + 0.16, w: w - 0.28, h: 0.36, fontSize: 17, bold: true, color: dark ? WHITE : NAVY });
    txt(s, st[1], { x: x + 0.14, y: y + 0.52, w: w - 0.28, h: 0.32, fontSize: 14, color: dark ? WHITE : INK });
    txt(s, st[2], { x: x + 0.14, y: y + 0.92, w: w - 0.28, h: 0.78, fontSize: 11.5, color: dark ? "D6C58A" : OLIVE, bold: true });
    if (i < 5) s.addShape(pres.ShapeType.rightArrow, { x: x + w + 0.02, y: y + h / 2 - 0.1, w: gap - 0.04, h: 0.2, fill: { color: GOLD }, line: { color: GOLD, width: 0 } });
  });
  stat(s, 0.55, 4.05, 2.8, "869,743", "reviews since 2024\n(3.08M sentences)");
  stat(s, 3.65, 4.05, 2.8, "140,016", "negative sentences\n(4.6% of sentences)", OLIVE);
  stat(s, 6.75, 4.05, 2.8, "6.2%", "of reviews mention one of\n20 complaint topics");
  stat(s, 9.85, 4.05, 2.9, "14,801", "listings with 10+ reviews\nget a complaint panel", OLIVE);
  soWhat(s, "Course methods used:", "Transformers and transfer learning · logistic regression · PCA · K-means · mixture models · LDA, SVM, kNN, random forest, boosting · regularization and model selection.", 5.7, 0.85);
  foot(s, "Sep 2026 snapshot. Reviews since 2024-01-01 for 28,407 listings. Every step is compared with a simpler alternative on held-out data.");
}

// ---------------------------------------------------------------- 2. language + translation
{
  const s = slide("Reviews: Everything in English First",
    "Our first cleaning rule called a review English if 97% of its characters were ASCII. That only catches other alphabets. Spanish, French and German are mostly ASCII, so the rule labelled 52% of non-English reviews as English, and it also threw away thirteen thousand English reviews that had emoji. We replaced it with an off-the-shelf language detector. That is preprocessing, not something we model. Then we translate with a pretrained Transformer. This is deep transfer learning in its simplest form: we use the model exactly as trained, with no fine-tuning. To check quality we embed each sentence and its translation with a multilingual Transformer encoder and compare them: the median cosine similarity is 0.91. Of 50 pairs we read, 46 keep the meaning. It is not perfect. The French example on the slide is a real error. So a translated quote is only shown if it passes a similarity threshold, it is labelled as translated, and the original is one tap away.");
  sub(s, "The site shows every quote in English, and dropping foreign-language reviews would bias the sample");
  txt(s, "Detect the language (preprocessing)", { x: 0.55, y: 1.85, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  stat(s, 0.55, 2.3, 2.6, "52%", "of non-English reviews were\ncalled English by our old\n“≥ 97% ASCII” rule");
  stat(s, 3.45, 2.3, 2.7, "13,370", "English reviews the rule\nrejected (emoji, curly quotes)", OLIVE);
  txt(s, "An off-the-shelf language detector replaced the rule. It is a preprocessing tool, not a method we study. We never quote a review it was unsure about.",
    { x: 0.55, y: 4.2, w: 5.6, h: 0.95, fontSize: 13.5, color: INK });
  txt(s, "Translate: a pretrained Transformer", { x: 6.6, y: 1.85, w: 6.2, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  table(s, [["Check", "Result"],
    ["Sentences translated", "352,502 (about 50 languages)"],
    ["Similarity of source and translation*", "median 0.91; 0.9% below 0.6"],
    ["50 random pairs read", "42 fine · 4 small errors · 4 wrong"],
    ["Weakest languages", "Chinese, Japanese, Korean (0.83–0.85)"]], 6.6, 2.35, 6.15, [3.2, 2.95], { fontSize: 12.5, rowH: 0.38 });
  card(s, 6.6, 4.48, 6.15, 0.82);
  txt(s, [{ text: "A real error:  ", options: { bold: true, color: NAVY } }, { text: "“On s’y sent tout de suite bien.” → “It smells good right away.”  (should be: you feel at home right away)", options: {} }],
    { x: 6.8, y: 4.48, w: 5.75, h: 0.82, fontSize: 12.5, valign: "middle" });
  soWhat(s, "So what:", "deep transfer learning: the translation model is used as trained, not fine-tuned. Translated quotes are labelled and keep the original one tap away.", 5.55, 0.8);
  foot(s, "* Cosine similarity of the two sentences in a multilingual Transformer encoder; a translated quote is shown only when it is ≥ 0.6. 63,550 of 121,734 non-English reviews were labelled English by the rule. Translation check read by an AI assistant, not a person.");
}

// ---------------------------------------------------------------- 3. sentiment cascade
{
  const s = slide("Reviews: Finding the Negative Sentences",
    "Complaints hide inside positive reviews, in single sentences like 'the only downside was the noise'. We need a model that understands negation: 'could not have been cleaner' is praise. So the judge is a pretrained Transformer sentiment classifier, used as trained. That is transfer learning again. The problem is cost: two and a half million distinct sentences is most of a day on a laptop. So we built a cascade. We scored a random 120,000 sentences with the Transformer, trained a logistic regression on word counts to imitate it, and set its threshold for high recall. The logistic regression only decides which sentences are worth the Transformer's time. It passes 17% of sentences and keeps 97% of the Transformer's negatives, measured on 30,000 held-out sentences. The final label always comes from the Transformer. Two honest points. First, logistic regression on words is not a substitute, because it cannot see word order. Second, we measured how much the filter loses, but not how many real complaints the Transformer itself misses, so our complaint rates are lower bounds.");
  sub(s, "A pretrained Transformer is the judge (transfer learning); logistic regression decides which sentences it reads");
  const bx = [["2.53M", "distinct sentences", CARD, NAVY], ["Logistic filter", "TF-IDF words, trained to\nimitate the Transformer", CARD, NAVY],
    ["17% pass", "443,329 sentences scored\nby the Transformer", CARD, NAVY], ["140,016", "negative sentences\nin 68,529 reviews", NAVY, WHITE]];
  const w = 2.75, gap = 0.4, y = 1.95, h = 1.45;
  bx.forEach((b, i) => {
    const x = 0.55 + i * (w + gap);
    card(s, x, y, w, h, b[2]);
    txt(s, b[0], { x: x + 0.18, y: y + 0.18, w: w - 0.36, h: 0.5, fontSize: 22, bold: true, color: b[3] });
    txt(s, b[1], { x: x + 0.18, y: y + 0.72, w: w - 0.36, h: 0.65, fontSize: 12.5, color: b[3] === WHITE ? WHITE : INK });
    if (i < 3) s.addShape(pres.ShapeType.rightArrow, { x: x + w + 0.06, y: y + h / 2 - 0.13, w: gap - 0.12, h: 0.26, fill: { color: GOLD }, line: { color: GOLD, width: 0 } });
  });
  titled(s, 0.55, 3.6, 3.9, 1.85, "Why a Transformer", ["Negation decides meaning: “could not have been cleaner”, “no noise at all”.", "Word counts cannot see word order, so logistic regression on words is a filter, not the judge."], 13);
  titled(s, 4.7, 3.6, 3.9, 1.85, "Why the cascade", ["Scoring everything is most of a day on a laptop CPU.", "The filter keeps 97% of the Transformer’s negatives (30,000 held-out sentences)."], 13);
  titled(s, 8.85, 3.6, 3.9, 1.85, "What we checked by reading", ["Of 200 random flagged sentences, about 15 were not complaints (“we did not want to leave”).", "They fall into “Other” and are not shown."], 13);
  soWhat(s, "Limit:", "we measured what the filter loses (3%), not what the Transformer itself misses. Complaint rates are lower bounds.", 5.68, 0.75);
  foot(s, "Pretrained 3-class sentiment Transformer, used as trained; negative = P(negative) ≥ 0.5. Logistic regression on word-count features; threshold set for 97% recall on a held-out quarter of the sample.");
}

// ---------------------------------------------------------------- 4. clustering
{
  const s = slide("Reviews: Clusters Find Topics, Cannot Classify",
    "This is the unsupervised part. We turn each negative sentence into a vector with a pretrained Transformer encoder, reduce 384 dimensions to 50 with PCA, and cluster with K-means and with a Gaussian mixture model. What did each piece buy us? PCA gave the same cluster quality four times faster, and it makes a full-covariance mixture feasible. It did not improve the clusters. The mixture model was not better than K-means: silhouette is lower, and BIC keeps falling as K grows, so BIC never picks a K. We chose K equals 24 where the K-means silhouette peaks, but the curve is flat between 20 and 32. The clusters are readable: 19 of 24 are dominated by one topic, like parking, pests or hot water. But as a classifier, clusters score 55%, below simple keyword rules. So clustering was our exploration step. It confirmed the topic list, and the mixture's soft memberships showed that complaints overlap. It is not what the website uses.");
  sub(s, "Transformer sentence embeddings (384-d) → PCA to 50-d (61% of variance) → K-means and Gaussian mixture, K = 6 … 40");
  table(s, [["Method (K = 24, 30,000 sentences)", "Silhouette", "Time"],
    ["K-means on raw 384-d", "0.082", "9.9 s"],
    ["K-means after PCA(50)", "0.081", "2.3 s"],
    ["Gaussian mixture, diagonal covariance", "0.062", "3.8 s"],
    ["Gaussian mixture, full covariance", "0.041", "33 s"]], 0.55, 1.95, 6.3, [3.9, 1.3, 1.1], { fontSize: 13, rowH: 0.42 });
  txt(s, "Silhouette measured in the original space (cosine) so rows are comparable.", { x: 0.55, y: 4.18, w: 6.3, h: 0.3, fontSize: 11, color: MUTED });
  const items = [["PCA", "same quality, 4× faster; makes a full mixture feasible"], ["Mixture", "no better than K-means; BIC never picks a K"],
    ["K = 24", "silhouette peak, but flat from 20 to 32"], ["Stability", "5 random starts agree only moderately"], ["Readable", "19 of 24 clusters are one topic (parking, pests…)"]];
  items.forEach((it, i) => {
    const y = 1.95 + i * 0.46;
    txt(s, it[0], { x: 7.2, y, w: 1.25, h: 0.4, fontSize: 14, bold: true, color: NAVY, valign: "middle" });
    txt(s, it[1], { x: 8.45, y, w: 4.3, h: 0.4, fontSize: 13, color: INK, valign: "middle" });
  });
  stat(s, 0.55, 4.72, 2.9, "55%", "topic accuracy when each\ncluster is named by its\nmost common label", OLIVE);
  stat(s, 3.75, 4.72, 3.0, "59.5%", "plain keyword rules on\nthe same 200 sentences");
  card(s, 7.2, 4.55, 5.55, 1.75, NAVY);
  txt(s, [{ text: "So what: ", options: { bold: true, color: "D6C58A" } }, { text: "clustering was exploration. It confirmed our topic list and showed that complaints overlap (23% of sentences have no clear cluster). The site uses the supervised model.", options: { color: WHITE } }],
    { x: 7.42, y: 4.55, w: 5.1, h: 1.75, fontSize: 14, valign: "middle" });
  foot(s, "138,045 distinct negative sentences. “No clear cluster” = highest mixture membership probability below 0.9 (diagonal model). Mixtures fitted after PCA.");
}

// ---------------------------------------------------------------- 5. supervised topics
{
  const s = slide("Reviews: Topic Accuracy vs Ten Alternatives",
    "This is the model the website uses: logistic regression on pretrained Transformer sentence embeddings, 21 classes, that is 20 complaint topics plus 'other'. It is transfer learning: the encoder is frozen and we train only a linear classifier on top. We tested eleven methods on the same 200 held-out sentences. Three things to notice. One: logistic regression on word counts loses to hand-written keyword rules. 990 labels are not enough to learn 21 topics from sparse words. Two: on pretrained embeddings, five different classifiers, logistic regression, LDA, linear SVM, kernel SVM and k-nearest neighbours, land between 71 and 75%. So the representation matters more than the classifier. Random forest is the exception at 56%, because trees split one coordinate at a time and no single embedding coordinate carries a topic. Three: against keyword rules, our model wins 45 sentences and loses 21, a 12-point gain whose bootstrap interval, 4 to 19.5 points, excludes zero. Why logistic regression when LDA, SVM and kNN score slightly higher? A 3-point gap on 200 sentences is 6 sentences, inside the confidence interval, so it is a tie, and logistic regression gives probabilities that we use to choose example quotes. The big caveat: the labels were written by an AI assistant, not by people.");
  sub(s, "Same 200 held-out negative sentences, 21 classes (20 topics + other); trained on 990 labelled sentences");
  const names = ["Always “Other”", "Logistic regression on word counts", "K-means clusters (K = 24)", "Random forest on embeddings", "Keyword rules (baseline)",
    "Logistic regression, smaller embeddings", "Logistic regression on embeddings (site)", "Linear SVM on embeddings", "LDA on embeddings", "k-nearest neighbours on embeddings", "Kernel SVM (RBF) on embeddings"];
  const vals = [22.5, 54.0, 55.0, 56.0, 59.5, 66.5, 71.5, 73.0, 74.0, 74.5, 74.5];
  const cols = [SOFT, SOFT, SOFT, SOFT, GOLD, SOFT, NAVY, SOFT, SOFT, SOFT, SOFT];
  s.addChart(pres.charts.BAR, [{ name: "Accuracy (%)", labels: names.slice().reverse(), values: vals.slice().reverse() }], {
    x: 0.45, y: 1.75, w: 7.5, h: 4.75, barDir: "bar", chartColors: cols.slice().reverse(), barGapWidthPct: 45,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelFontSize: 11, dataLabelColor: INK, dataLabelFontFace: FONT,
    catAxisLabelFontSize: 11.5, catAxisLabelColor: INK, catAxisLabelFontFace: FONT, valAxisHidden: true, valAxisMaxVal: 85, valAxisMinVal: 0,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "Topic accuracy (%)", titleFontSize: 13, titleColor: NAVY, titleFontFace: FONT,
  });
  stat(s, 8.35, 1.8, 2.1, "71.5%", "site model\n95% CI 65–78");
  stat(s, 10.6, 1.8, 2.2, "59.5%", "keyword rules\n95% CI 53–66", OLIVE);
  const pts = [["Paired comparison", "model right / keywords wrong on 45 sentences, the reverse on 21: +12.0 points, 95% bootstrap interval [+4.0, +19.5]"],
    ["Representation", "logistic regression on word counts loses to keyword rules; five classifiers on embeddings reach 71–75%"],
    ["Why logistic regression", "LDA, SVM and kNN are within 3 points: a tie on 200 sentences. It gives probabilities, which pick the quotes"]];
  pts.forEach((p, i) => {
    const y = 3.5 + i * 0.86;
    txt(s, p[0], { x: 8.35, y, w: 4.4, h: 0.3, fontSize: 13.5, bold: true, color: NAVY });
    txt(s, p[1], { x: 8.35, y: y + 0.29, w: 4.4, h: 0.55, fontSize: 12, color: INK });
  });
  foot(s, "Labels were written by an AI assistant, not people: read accuracy as agreement with one annotator. Intervals: bootstrap over the 200 test sentences. Embeddings: pretrained Transformer encoder (transfer learning). Hyperparameters by 5-fold CV.");
}

// ---------------------------------------------------------------- 6. shrinkage
{
  const s = slide("Reviews: Fair Complaint Rates for Small Listings",
    "Almost half the listings have fewer than ten recent reviews. If one of five reviews mentions noise, is that a 20% noise problem? No. This is an overfitting problem, and we treat it with regularization. For each topic we estimate a listing's complaint rate by least squares with a penalty, exactly like ridge regression, except the penalty pulls the estimate toward the neighbourhood's rate instead of toward zero. The solution is simple: y plus k times m, over n plus k. With few reviews you get the neighbourhood rate, with many reviews you get the listing's own rate. The penalty k is a hyperparameter, so we choose it by model selection: train on 2024, pick k on the first half of 2025, and test on reviews from July 2025. For noise, k is 138 reviews, so that one-in-five listing goes from 20% to about 1.3%. On the test period the regularized rate has 61% less squared error than the raw share and is best on 17 of 20 topics. But I want to be straight: it beats simply using the neighbourhood rate by only 4%. Complaints are rare, so a listing's own history adds little. That is why the site only flags a listing when at least three reviews mention the problem, and why the panel shows the raw count, like 3 of 146 reviews.");
  sub(s, "Regularization: pull each listing’s rate toward its neighbourhood rate, with the strength chosen on validation data");
  card(s, 0.55, 1.9, 5.75, 3.3);
  txt(s, "A ridge-style estimate, per topic", { x: 0.77, y: 2.02, w: 5.3, h: 0.36, fontSize: 16, bold: true, color: NAVY });
  txt(s, "Minimize:  Σ (x − θ)²  +  k (θ − m)²", { x: 0.77, y: 2.48, w: 5.3, h: 0.34, fontSize: 14, bold: true, color: NAVY, valign: "middle" });
  txt(s, "Solution:  θ = (y + k × m) / (n + k)", { x: 0.77, y: 2.84, w: 5.3, h: 0.34, fontSize: 14, bold: true, color: NAVY, valign: "middle" });
  txt(s, "x = 1 if a review mentions the topic, else 0, summed over the listing’s n reviews; y = mentions; m = neighbourhood rate. Like ridge, but the penalty pulls toward m, not zero. k is chosen on a validation period: about 75 to 300 reviews for most topics.",
    { x: 0.77, y: 3.28, w: 5.3, h: 0.85, fontSize: 12.5, color: INK });
  s.addShape(pres.ShapeType.roundRect, { x: 0.77, y: 4.2, w: 5.3, h: 0.82, fill: { color: WHITE }, line: { color: LINE, width: 0.75 }, rectRadius: 0.06 });
  txt(s, [{ text: "Example, noise: ", options: { bold: true, color: NAVY } }, { text: "1 of 5 reviews. Raw share 20%; estimate 1.3% (k = 138, LA rate 0.67%).", options: {} }],
    { x: 0.92, y: 4.2, w: 5.0, h: 0.82, fontSize: 12.5, valign: "middle" });
  txt(s, "Train 2024 · choose k Jan–Jun 2025 · test from Jul 2025", { x: 6.65, y: 1.9, w: 6.1, h: 0.4, fontSize: 16, bold: true, color: NAVY });
  table(s, [["Estimate of a listing’s rate", "Test squared error*"],
    ["Raw share (y / n)", "5.57"],
    ["City rate", "2.29"],
    ["Neighbourhood rate", "2.25"],
    [{ text: "Regularized rate (ours)", options: { bold: true, color: NAVY } }, { text: "2.17", options: { bold: true, color: NAVY } }]],
    6.65, 2.4, 6.1, [3.9, 2.2], { fontSize: 13, rowH: 0.42 });
  txt(s, "* in units of 0.0001, average of 20 topics. 10,750 listings with at least 5 test-period reviews. The regularized rate is best on 17 of 20 topics.", { x: 6.65, y: 4.65, w: 6.1, h: 0.55, fontSize: 11.5, color: MUTED });
  soWhat(s, "So what:", "61% less error than raw shares, but only 4% better than just using the neighbourhood rate. So the site flags a listing as “above typical for its area” only when at least 3 reviews mention the problem.", 5.42, 0.98);
  foot(s, "Neighbourhood rates are smoothed toward the city rate the same way. The website uses k fitted by maximum likelihood, which is close (median 184 vs 208 reviews). Flags: 3,632 on 2,287 listings.");
}

// ---------------------------------------------------------------- 7. drivers chart + model comparison
{
  const s = slide("Reviews: Which Complaints Cost the Most Stars",
    "Now the question hosts care about: what should I fix first? For 14,801 listings we run a linear regression of the overall rating on the share of reviews that mention each topic. The unit is stars per ten percentage points. Cleanliness costs the most, about 0.16 stars, then small space and 'not as described'. Bed comfort costs the least. Now the model question. We used Lasso with the penalty chosen by cross-validation, and the honest result is that Lasso did nothing: it chose almost no penalty and matches ordinary least squares and ridge to three decimals. With 20 features and nearly fifteen thousand listings there is nothing to regularize. We also checked random forest and gradient boosting: both are worse out of sample, so a linear model is enough, and their importance ranking agrees with ours, with a rank correlation of 0.95. One more honest point: R-squared of 0.58 sounds high, but a single feature, the share of reviews with any negative sentence, already gives 0.49. That part is nearly circular. The value of topics is on the next slide. And this is association, not causation.");
  sub(s, "Listing score regressed on the share of its reviews that mention each topic (14,801 listings with 10+ reviews)");
  const t = ["Cleanliness", "Small space", "Not as described", "Pests", "Smell", "Host and communication", "Price and fees", "Temperature", "Noise", "Safety and surroundings", "Check-in and access", "Wifi and TV", "Parking", "Kitchen and supplies", "Broken or worn", "Bathroom and water", "Bed and sleep"];
  const v = [0.159, 0.153, 0.141, 0.135, 0.133, 0.128, 0.091, 0.090, 0.090, 0.085, 0.083, 0.073, 0.066, 0.064, 0.056, 0.055, 0.043];
  s.addChart(pres.charts.BAR, [{ name: "Stars lost", labels: t.slice().reverse(), values: v.slice().reverse() }], {
    x: 0.45, y: 1.75, w: 6.9, h: 4.8, barDir: "bar", chartColors: [NAVY], barGapWidthPct: 40,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", dataLabelFontSize: 11, dataLabelColor: INK, dataLabelFontFace: FONT,
    catAxisLabelFontSize: 11.5, catAxisLabelColor: INK, catAxisLabelFontFace: FONT, valAxisHidden: true, valAxisMaxVal: 0.19, valAxisMinVal: 0,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "Overall rating: stars lost per +10 points of reviews mentioning it", titleFontSize: 12.5, titleColor: NAVY, titleFontFace: FONT,
  });
  txt(s, "Is the model right? 5-fold CV R², overall rating", { x: 7.7, y: 1.85, w: 5.1, h: 0.4, fontSize: 15, bold: true, color: NAVY });
  table(s, [["Model", "CV R²"],
    ["1 feature: share with any negative sentence", "0.494"],
    ["20 topic shares, OLS", "0.580"],
    [{ text: "20 topic shares, Lasso", options: { bold: true, color: NAVY } }, { text: "0.580", options: { bold: true, color: NAVY } }],
    ["20 topic shares, ridge", "0.580"],
    ["20 topic shares, random forest", "0.551"],
    ["20 topic shares, gradient boosting", "0.563"]], 7.7, 2.3, 5.05, [3.95, 1.1], { fontSize: 12.5, rowH: 0.37 });
  txt(s, [{ text: "Lasso did nothing: ", options: { bold: true, color: NAVY } }, { text: "CV chose almost no penalty, so it equals OLS.", options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "Linear is enough: ", options: { bold: true, color: NAVY } }, { text: "trees are worse and rank topics the same way (rank correlation 0.95).", options: { breakLine: true, paraSpaceAfter: 4 } },
    { text: "R² flatters us: ", options: { bold: true, color: NAVY } }, { text: "one feature already gives 0.49.", options: {} }],
    { x: 7.7, y: 5.08, w: 5.05, h: 1.4, fontSize: 12.5 });
  foot(s, "Lasso coefficients; 95% bootstrap intervals (500 resamples) exclude zero for all 20 topics; the 3 rarest are not drawn. Association, not cause: scores are all-time averages, complaints from 2024 on.");
}

// ---------------------------------------------------------------- 8. sub-score pattern
{
  const s = slide("Reviews: Each Sub-Score Is Hit by Its Own Topic",
    "This is the result I trust most. Airbnb gives six sub-scores: cleanliness, accuracy, check-in, communication, location, value. We ran the same regression for each one. In every case the complaint topic that hurts most is the matching one. The cleanliness score is hit hardest by cleanliness complaints. The check-in score by check-in and access. Communication by host complaints. Location by safety and surroundings. Accuracy by 'not as described'. Value by price and fees. Nobody told the topic model about the sub-scores. It only saw sentence text and labels. So this is an independent check that the topics measure something real, and it does not depend on our 200 test labels. It is also where topics clearly beat the one-feature model: for the cleanliness score, R-squared goes from 0.34 to 0.50. The limit is still that these are associations: a listing's all-time score against complaints since 2024.");
  sub(s, "Same regression for each Airbnb sub-score. The topic model never saw these scores.");
  const B = (t) => ({ text: t, options: { bold: true, color: NAVY } });
  table(s, [["Sub-score", "Strongest complaint topic", "Stars per +10 points", "95% bootstrap interval", "R²: 1 feature → 20 topics"],
    ["Cleanliness", B("Cleanliness"), "−0.28", "[−0.30, −0.27]", "0.34 → 0.50"],
    ["Check-in", B("Check-in and access"), "−0.27", "[−0.29, −0.25]", "0.30 → 0.43"],
    ["Communication", B("Host and communication"), "−0.21", "[−0.23, −0.20]", "0.35 → 0.47"],
    ["Location", B("Safety and surroundings"), "−0.29", "[−0.31, −0.26]", "0.23 → 0.32"],
    ["Accuracy", B("Not as described"), "−0.22", "[−0.25, −0.20]", "0.43 → 0.53"],
    ["Value", B("Price and fees"), "−0.15", "[−0.18, −0.13]", "0.46 → 0.53"]],
    0.55, 1.9, 12.2, [2.0, 3.2, 2.1, 2.3, 2.6], { fontSize: 14.5, rowH: 0.5, headH: 0.55 });
  soWhat(s, "So what:", "the topics line up with scores they were never trained on. This check does not depend on our AI-made test labels.", 5.68, 0.78);
  foot(s, "14,801 listings with 10+ reviews since 2024. Lasso with CV penalty; 500 bootstrap resamples of listings. Second-strongest topics also make sense: pests for cleanliness, “location and distance” for location.");
}

// ---------------------------------------------------------------- 9. site + limits
{
  const s = slide("Reviews: What Is Live, What We Cannot Claim",
    "What is on the website: a complaint panel for 14,801 listings, with up to three recurring complaints, a real English quote for each, the count like 3 of 146 reviews, and a flag when the listing is above its neighbourhood. The Reviews tab has the driver chart and complaints by area. Now the limits, and I would rather say them than have you find them. One: the topic labels were written by an AI assistant, and the test set is only 200 sentences that we used more than once, so treat small differences as ties. Two: each sentence gets one topic, but some mention several. Three: we never measured the sentiment model's recall against human labels. Four: the driver results are associations. Five: the trend chart shows complaints rising from 7.3% of reviews in 2021 to 11.5% in 2026, but we only have listings that still exist, so that could be survivorship. With more time: human labels for the test set, multi-label topics, and matching the time windows of scores and complaints.");
  sub(s, "staywise-la.github.io → Review insights tab and the listing panel");
  txt(s, "Live on the site", { x: 0.55, y: 1.85, w: 5.5, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  stat(s, 0.55, 2.3, 2.7, "14,801", "listings with a\ncomplaint panel");
  stat(s, 3.4, 2.3, 2.7, "11,180", "English quotes\n(776 translated)", OLIVE);
  stat(s, 0.55, 3.95, 2.7, "2,287", "listings flagged above\ntheir neighbourhood", OLIVE);
  stat(s, 3.4, 3.95, 2.7, "242", "neighbourhoods with\ncomplaint profiles");
  txt(s, "What we cannot claim", { x: 6.6, y: 1.85, w: 6.1, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  const lim = [["Labels", "written by an AI assistant; 200 test sentences, used more than once"], ["One topic", "per sentence, though some mention several problems"],
    ["Recall", "of the sentiment model against human labels was never measured"], ["Causation", "driver results are associations; scores are all-time, complaints from 2024"],
    ["Trend", "complaints rise 7.3% (2021) → 11.5% (2026), but only surviving listings are in the data"]];
  lim.forEach((l, i) => {
    const y = 2.35 + i * 0.6;
    txt(s, l[0], { x: 6.6, y, w: 1.35, h: 0.5, fontSize: 13.5, bold: true, color: OLIVE });
    txt(s, l[1], { x: 7.95, y, w: 4.8, h: 0.56, fontSize: 13, color: INK });
  });
  soWhat(s, "Next:", "human labels for the test set · multi-label topics · measure sentiment recall · match the time window of scores and complaints.", 5.55, 0.8);
  foot(s, "A complaint is listed when at least 2 of a listing’s reviews mention it. Trend: 1.4M reviews since 2021; 2026 runs to mid-September.");
}

pres.writeFile({ fileName: process.argv[2] || "StayWise_Review_Insights.pptx" }).then((f) => console.log("wrote", f));
