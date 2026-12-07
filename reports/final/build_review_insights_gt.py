"""Build the Review Insights slides on the team's Georgia Tech deck template.

    python reports/final/build_review_insights_gt.py "<team deck>.pptx" reports/final/StayWise_Review_Insights.pptx

The team deck is used only as the template (master, layouts, theme). Its own slides
are dropped from the output; the output holds 6 main slides and 3 backup slides.
Every number comes from reports/review_insights/. Only ISyE 6740 syllabus methods are named.
"""
from __future__ import annotations

import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt

NAVY, GOLD, OLIVE, CARD, INK, MUTED, FOOT, WHITE, LINE, SOFT = (
    "003057", "B3A369", "857437", "EEF1F5", "1F2937", "4A5563", "6B7582", "FFFFFF", "D5DBE5", "B8C2D3")
FONT = "Roboto"
rgb = RGBColor.from_string


def txt(sl, content, x, y, w, h, size=11, bold=False, color=INK, anchor="top"):
    """content: str, or list of paragraphs; a paragraph is str or list of (text, {bold,color,size})."""
    tb = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE}[anchor]
    paras = content if isinstance(content, list) else [content]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if i:
            p.space_before = Pt(3)
        for run in (para if isinstance(para, list) else [(para, {})]):
            t, o = run if isinstance(run, tuple) else (run, {})
            r = p.add_run()
            r.text = t
            r.font.name = FONT
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", bold)
            r.font.color.rgb = rgb(o.get("color", color))
    return tb


def card(sl, x, y, w, h, fill=CARD, line=None):
    s = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.adjustments[0] = 0.08
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    return s


def sub(sl, t):
    txt(sl, t, 0.4, 0.98, 9.15, 0.28, size=11, color=MUTED)


def so_what(sl, lead, rest, y=3.62, h=0.62):
    card(sl, 0.4, y, 9.15, h, NAVY)
    txt(sl, [[(lead + " ", {"bold": True, "color": GOLD}), (rest, {"color": WHITE})]], 0.55, y, 8.85, h, size=11.5, anchor="middle")


def foot(sl, t):
    txt(sl, t, 0.4, 4.32, 7.7, 0.32, size=8.5, color=FOOT)


def stat(sl, x, y, w, big, label, color=NAVY):
    txt(sl, big, x, y, w, 0.5, size=28, bold=True, color=color)
    txt(sl, label, x, y + 0.5, w, 0.5, size=10, color=MUTED)


def head(sl, t, x, y, w):
    txt(sl, t, x, y, w, 0.3, size=13, bold=True, color=NAVY)


def grid(sl, rows, x, y, col_w, row_h=0.32, head_h=None, size=10):
    """Fixed-geometry table from shapes: rows cannot grow into what sits below."""
    head_h = head_h or row_h
    w = sum(col_w)
    r0 = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(head_h))
    r0.fill.solid(); r0.fill.fore_color.rgb = rgb(NAVY); r0.line.fill.background(); r0.shadow.inherit = False
    for i in range(len(rows) - 1):
        r = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + head_h + i * row_h), Inches(w), Inches(row_h))
        r.fill.solid(); r.fill.fore_color.rgb = rgb(CARD if i % 2 else WHITE)
        r.line.color.rgb = rgb(LINE); r.line.width = Pt(0.75); r.shadow.inherit = False
    for i, row in enumerate(rows):
        cx = x
        cy = y if i == 0 else y + head_h + (i - 1) * row_h
        ch = head_h if i == 0 else row_h
        for j, c in enumerate(row):
            t, o = c if isinstance(c, tuple) else (c, {})
            base = {"bold": True, "color": WHITE} if i == 0 else {"bold": o.get("bold", False), "color": o.get("color", INK)}
            txt(sl, [[(t, base)]], cx + 0.08, cy, col_w[j] - 0.12, ch, size=size, anchor="middle")
            cx += col_w[j]


def bars(sl, names, vals, colors, x, y, w, h, title, fmt, vmax):
    cd = CategoryChartData()
    cd.categories = names
    cd.add_series("value", vals)
    ch = sl.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
    ch.font.name = FONT
    ch.font.size = Pt(8.5)
    ch.font.color.rgb = rgb(INK)
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.include_in_layout = False
    tf = ch.chart_title.text_frame
    tf.text = title
    r = tf.paragraphs[0].runs[0]
    r.font.size = Pt(10); r.font.bold = True; r.font.color.rgb = rgb(NAVY); r.font.name = FONT
    plot = ch.plots[0]
    plot.gap_width = 45
    plot.vary_by_categories = False
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(8.5)
    ca = ch.category_axis
    ca.reverse_order = True
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = rgb(LINE)
    ca.tick_labels.font.size = Pt(8.5)
    va = ch.value_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    va.maximum_scale = vmax
    for i, c in enumerate(colors):
        pt = plot.series[0].points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(c)


def arrow(sl, x, y, w=0.13, h=0.16):
    a = sl.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    a.fill.solid(); a.fill.fore_color.rgb = rgb(GOLD); a.line.fill.background(); a.shadow.inherit = False


def build(template: str, out: str) -> None:
    prs = Presentation(template)
    layout = next(l for m in prs.slide_masters for l in m.slide_layouts if l.name == "OBJECT")
    old = list(prs.slides._sldIdLst)

    def slide(title, notes):
        sl = prs.slides.add_slide(layout)
        sl.shapes.title.text = title
        for ph in list(sl.placeholders):
            if ph.placeholder_format.idx != 0:
                ph._element.getparent().remove(ph._element)
        sl.notes_slide.notes_text_frame.text = notes
        return sl

    # ------------------------------------------------------------ 1. pipeline
    s = slide("Reviews: 1.89M Reviews to Real Complaints",
              "Reviews are almost all positive: the median rating is 4.91. So I don't model whole reviews. I find the few negative sentences, sort them into 20 complaint topics, and ask two things: how often does each listing really get each complaint, and which complaints cost stars. There are six steps. Language detection is an off-the-shelf preprocessing tool. Every other step is a course method: pretrained Transformers used through transfer learning, logistic regression, PCA with K-means and mixture models, regularization with model selection, and linear regression with Lasso. Each step was compared with a simpler alternative, and I'll say where the bigger model did not help.")
    sub(s, "Research question: what do guests complain about, how often per listing, and which complaints cost stars?")
    steps = [("1. Detect", "language", "Off-the-shelf tool (preprocessing)"), ("2. Translate", "to English", "Pretrained Transformer"),
             ("3. Negative", "sentences", "Transformer + logistic regression"), ("4. Topics", "20 complaints", "PCA, K-means, mixture → logistic regression"),
             ("5. Fair rates", "per listing", "Regularization + model selection"), ("6. Drivers", "of ratings", "Linear regression, Lasso")]
    w, gap, y, h = 1.4, 0.15, 1.36, 1.14
    for i, (a, b, c) in enumerate(steps):
        x = 0.4 + i * (w + gap)
        dark = i == 5
        card(s, x, y, w, h, NAVY if dark else CARD)
        txt(s, a, x + 0.1, y + 0.1, w - 0.2, 0.26, size=12, bold=True, color=WHITE if dark else NAVY)
        txt(s, b, x + 0.1, y + 0.36, w - 0.2, 0.22, size=10, color=WHITE if dark else INK)
        txt(s, c, x + 0.1, y + 0.62, w - 0.2, 0.48, size=8.5, bold=True, color=GOLD if dark else OLIVE)
        if i < 5:
            arrow(s, x + w + 0.01, y + h / 2 - 0.08)
    stat(s, 0.4, 2.62, 2.1, "869,743", "reviews since 2024 (3.08M sentences)")
    stat(s, 2.75, 2.62, 2.1, "140,016", "negative sentences (4.6% of sentences)", OLIVE)
    stat(s, 5.1, 2.62, 2.1, "6.2%", "of reviews mention one of 20 complaint topics")
    stat(s, 7.45, 2.62, 2.1, "14,801", "listings with 10+ reviews get a complaint panel", OLIVE)
    so_what(s, "Course methods used:", "Transformers and transfer learning · logistic regression · PCA · K-means · mixture models · LDA, SVM, kNN, random forest, boosting · regularization and model selection.", 3.64, 0.62)
    foot(s, "Sep 2026 snapshot. Reviews since 2024-01-01 for 28,407 listings. Every step is compared with a simpler alternative on held-out data.")

    # ------------------------------------------------------------ 2. English + negative sentences
    s = slide("Reviews: English First, Then Negative Sentences",
              "Two preparation steps. First, language. Our old rule called a review English if 97% of its characters were ASCII, and it mislabelled 52% of the non-English reviews, because Spanish and French are mostly ASCII. So we detect the language properly and translate with a pretrained Transformer, used exactly as trained. That is transfer learning. Of 50 translations we read, 46 keep the meaning. Second, negative sentences. The judge is a pretrained Transformer sentiment classifier, because negation matters: 'could not have been cleaner' is praise. Running it on 2.5 million sentences is too slow on a laptop, so a logistic regression on word counts picks the 17% of sentences worth scoring. On held-out sentences that filter keeps 97% of the Transformer's negatives. The limit: we never measured what the Transformer itself misses, so our complaint rates are lower bounds.")
    sub(s, "Pretrained Transformers, used as trained (deep transfer learning); logistic regression decides which sentences they read")
    head(s, "Everything in English", 0.4, 1.36, 4.3)
    stat(s, 0.4, 1.7, 2.0, "6.9%", "of all reviews are not in English", OLIVE)
    stat(s, 2.6, 1.7, 2.1, "52%", "of those were called English by our old “≥ 97% ASCII” rule")
    txt(s, ["A pretrained Transformer translates 352,502 sentences from about 50 languages.",
            "Of 50 translations read, 46 keep the meaning (4 clear errors)."], 0.4, 2.78, 4.3, 0.75, size=10.5)
    head(s, "Find the negative sentences", 5.0, 1.36, 4.55)
    boxes = [("2.53M", "distinct sentences", CARD, NAVY, INK), ("17% pass", "logistic regression filter", CARD, NAVY, INK), ("140,016", "negative, judged by the Transformer", NAVY, WHITE, WHITE)]
    bw, bg = 1.4, 0.175
    for i, (a, b, fill, c1, c2) in enumerate(boxes):
        x = 5.0 + i * (bw + bg)
        card(s, x, 1.72, bw, 0.92, fill)
        txt(s, a, x + 0.1, 1.8, bw - 0.2, 0.3, size=14, bold=True, color=c1)
        txt(s, b, x + 0.1, 2.12, bw - 0.2, 0.46, size=9, color=c2)
        if i < 2:
            arrow(s, x + bw + 0.02, 2.1)
    txt(s, ["The filter keeps 97% of the Transformer’s negatives (30,000 held-out sentences).",
            "Read by hand: about 15 of 200 flagged sentences were not complaints."], 5.0, 2.78, 4.55, 0.75, size=10.5)
    so_what(s, "Limit:", "we measured what the filter loses (3%), not what the Transformer itself misses. Complaint rates are lower bounds.")
    foot(s, "Language detection is an off-the-shelf preprocessing tool. Translated quotes are labelled on the site and keep the original. Translation check read by an AI assistant, not a person.")

    # ------------------------------------------------------------ 3. topic accuracy
    s = slide("Reviews: Topic Accuracy vs Ten Alternatives",
              "This is the model the site uses: logistic regression on pretrained Transformer sentence embeddings, 20 complaint topics plus 'other'. The encoder is frozen and we train only a linear classifier on 990 labelled sentences, so it is transfer learning. We compared eleven methods on the same 200 held-out sentences. Three points. One: logistic regression on word counts loses to hand-written keyword rules, because 990 labels are too few for sparse words. Two: on pretrained embeddings, five classifiers, logistic regression, LDA, linear and kernel SVM, and k-nearest neighbours, land between 71 and 75%. The representation matters more than the classifier. K-means clusters used as a classifier get only 55%, so clustering was exploration, not the final model. Three: against keyword rules we gain 12 points, and the bootstrap interval, 4 to 19.5, excludes zero. LDA and SVM are within 3 points of ours, which is a tie on 200 sentences; logistic regression gives probabilities, which we use to pick quotes. The caveat: the labels were written by an AI assistant, not by people.")
    sub(s, "Same 200 held-out negative sentences, 21 classes (20 topics + other); trained on 990 labelled sentences")
    names = ["Kernel SVM (RBF) on embeddings", "k-nearest neighbours on embeddings", "LDA on embeddings", "Linear SVM on embeddings",
             "Logistic regression on embeddings (site)", "Logistic regression, smaller embeddings", "Keyword rules (baseline)",
             "Random forest on embeddings", "K-means clusters (K = 24)", "Logistic regression on word counts", "Always “Other”"]
    vals = [74.5, 74.5, 74.0, 73.0, 71.5, 66.5, 59.5, 56.0, 55.0, 54.0, 22.5]
    cols = [SOFT, SOFT, SOFT, SOFT, NAVY, SOFT, GOLD, SOFT, SOFT, SOFT, SOFT]
    bars(s, names, vals, cols, 0.3, 1.28, 5.75, 3.0, "Topic accuracy (%)", "0.0", 88)
    stat(s, 6.3, 1.32, 1.55, "71.5%", "site model, 95% CI 65–78")
    stat(s, 8.0, 1.32, 1.55, "59.5%", "keyword rules, 95% CI 53–66", OLIVE)
    pts = [("Paired comparison", "+12.0 points; 95% bootstrap interval [+4.0, +19.5]"),
           ("Representation", "five classifiers on embeddings reach 71–75%; word counts lose to keyword rules"),
           ("Why logistic regression", "LDA, SVM and kNN are within 3 points, a tie on 200 sentences; it gives probabilities")]
    for i, (a, b) in enumerate(pts):
        yy = 2.42 + i * 0.6
        txt(s, a, 6.3, yy, 3.25, 0.2, size=10.5, bold=True, color=NAVY)
        txt(s, b, 6.3, yy + 0.2, 3.25, 0.38, size=9.5)
    foot(s, "Labels were written by an AI assistant, not people: read accuracy as agreement with one annotator. Embeddings: pretrained Transformer encoder. Hyperparameters by 5-fold CV.")

    # ------------------------------------------------------------ 4. fair rates
    s = slide("Reviews: Fair Complaint Rates for Small Listings",
              "Almost half the listings have fewer than ten recent reviews. If one of five reviews mentions noise, is that a 20% noise problem? No. That is overfitting, and we treat it with regularization. We estimate each listing's complaint rate by least squares with a penalty, like ridge regression, except the penalty pulls toward the neighbourhood's rate instead of toward zero. The solution is y plus k times m, over n plus k. Few reviews: you get the neighbourhood rate. Many reviews: you get the listing's own rate. The penalty k is a hyperparameter, so we choose it by model selection: train on 2024, pick k on the first half of 2025, test on reviews from July 2025. On the test period the regularized rate has 61% less squared error than the raw share and is best on 17 of 20 topics. To be straight: it beats simply using the neighbourhood rate by only 4%, because complaints are rare. So the site only flags a listing when at least three reviews mention the problem.")
    sub(s, "Regularization: pull each listing’s rate toward its neighbourhood rate, with the strength chosen on validation data")
    card(s, 0.4, 1.36, 4.3, 2.14)
    txt(s, "A ridge-style estimate, per topic", 0.55, 1.45, 4.0, 0.26, size=12, bold=True, color=NAVY)
    txt(s, ["Minimize:  Σ (x − θ)²  +  k (θ − m)²", "Solution:  θ = (y + k × m) / (n + k)"], 0.55, 1.76, 4.0, 0.5, size=11, bold=True, color=NAVY)
    txt(s, "x = 1 if a review mentions the topic, else 0; n reviews, y mentions; m = neighbourhood rate. Like ridge, but the penalty pulls toward m, not zero. k is chosen on a validation period: about 75 to 300 reviews for most topics.",
        0.55, 2.3, 4.0, 0.66, size=9.5)
    card(s, 0.55, 3.0, 4.0, 0.42, WHITE, LINE)
    txt(s, [[("Example, noise: ", {"bold": True, "color": NAVY}), ("1 of 5 reviews. Raw 20%; estimate 1.3% (k = 138).", {})]], 0.65, 3.0, 3.8, 0.42, size=9.5, anchor="middle")
    head(s, "Train 2024 · choose k Jan–Jun 2025 · test from Jul 2025", 5.0, 1.36, 4.55)
    B = {"bold": True, "color": NAVY}
    grid(s, [["Estimate of a listing’s rate", "Test squared error*"], ["Raw share (y / n)", "5.57"], ["City rate", "2.29"], ["Neighbourhood rate", "2.25"],
             [("Regularized rate (ours)", B), ("2.17", B)]], 5.0, 1.72, [2.95, 1.6], row_h=0.3, size=10)
    txt(s, "* in units of 0.0001, average of 20 topics; 10,750 listings with at least 5 test-period reviews. Best on 17 of 20 topics.", 5.0, 3.28, 4.55, 0.3, size=8.5, color=FOOT)
    so_what(s, "So what:", "61% less error than raw shares, but only 4% better than the neighbourhood rate. The site flags a listing only when at least 3 reviews mention the problem.")
    foot(s, "Neighbourhood rates are smoothed toward the city rate the same way. The website uses k fitted by maximum likelihood, which is close (median 184 vs 208 reviews).")

    # ------------------------------------------------------------ 5. drivers
    s = slide("Reviews: Which Complaints Cost Stars",
              "What should a host fix first? For 14,801 listings we run a linear regression of each score on the share of reviews that mention each topic, with Lasso and 95% bootstrap intervals. The table is the result I trust most. Airbnb has six sub-scores, and each one is hit hardest by its matching topic: cleanliness by cleanliness complaints, check-in by check-in and access, communication by host complaints, location by safety and surroundings. The topic model never saw these scores, so this is an independent check that the topics are real, and it does not depend on our labels. For the overall rating, cleanliness costs the most. On the model: Lasso chose almost no penalty, so it equals ordinary least squares. Random forest and boosting are worse out of sample, so linear is enough. And one feature, the share of negative reviews, already gives R-squared 0.49, so the 0.58 flatters us. This is association, not causation.")
    sub(s, "Linear regression of each listing score on the share of its reviews that mention each topic (14,801 listings with 10+ reviews)")
    grid(s, [["Airbnb sub-score", "Strongest complaint topic", "Stars per +10 pts", "95% interval"],
             ["Cleanliness", ("Cleanliness", B), "−0.28", "[−0.30, −0.27]"], ["Check-in", ("Check-in and access", B), "−0.27", "[−0.29, −0.25]"],
             ["Communication", ("Host and communication", B), "−0.21", "[−0.23, −0.20]"], ["Location", ("Safety and surroundings", B), "−0.29", "[−0.31, −0.26]"],
             ["Accuracy", ("Not as described", B), "−0.22", "[−0.25, −0.20]"], ["Value", ("Price and fees", B), "−0.15", "[−0.18, −0.13]"]],
         0.4, 1.36, [1.5, 2.15, 1.2, 1.25], row_h=0.3, head_h=0.34, size=10)
    head(s, "Overall rating", 6.8, 1.36, 2.75)
    txt(s, ["Cleanliness  −0.16", "Small space  −0.15", "Not as described  −0.14", [("stars per +10 points of reviews", {"color": MUTED, "size": 9})]], 6.8, 1.68, 2.75, 0.85, size=10.5)
    txt(s, "Model check (5-fold CV R²)", 6.8, 2.6, 2.75, 0.22, size=10.5, bold=True, color=NAVY)
    txt(s, ["OLS = Lasso = ridge: 0.580", "Random forest 0.551 · boosting 0.563", "One feature (any negative): 0.494"], 6.8, 2.84, 2.75, 0.66, size=9.5)
    so_what(s, "So what:", "the topics line up with sub-scores they were never trained on. Lasso chose almost no penalty, so it equals least squares. Association, not cause.")
    foot(s, "Lasso with penalty by 5-fold CV; intervals from 500 bootstrap resamples of listings. Scores are all-time averages; complaints are counted from 2024.")

    # ------------------------------------------------------------ 6. live + limits
    s = slide("Reviews: What Is Live, What We Cannot Claim",
              "On the website, 14,801 listings have a complaint panel: up to three recurring complaints, each with a real English quote and the count, like 3 of 146 reviews, plus a flag when the listing is above its neighbourhood. Now the limits, and I'd rather say them than have you find them. One: the topic labels were written by an AI assistant, and the test set is 200 sentences that we used more than once, so small differences are ties. Two: each sentence gets one topic, though some mention several. Three: we never measured the sentiment model's recall against human labels. Four: the driver results are associations. Five: complaints rise from 7.3% of reviews in 2021 to 11.5% in 2026, but we only have listings that still exist, so that may be survivorship. Next steps are human labels, multi-label topics, and matching the time windows of scores and complaints.")
    sub(s, "staywise-la.github.io → Review insights tab and the listing panel")
    head(s, "Live on the site", 0.4, 1.36, 4.3)
    stat(s, 0.4, 1.68, 2.0, "14,801", "listings with a complaint panel")
    stat(s, 2.6, 1.68, 2.0, "11,180", "English quotes (776 translated)", OLIVE)
    stat(s, 0.4, 2.62, 2.0, "2,287", "listings flagged above their neighbourhood", OLIVE)
    stat(s, 2.6, 2.62, 2.0, "242", "neighbourhoods with complaint profiles")
    head(s, "What we cannot claim", 5.0, 1.36, 4.55)
    lim = [("Labels", "written by an AI assistant; 200 test sentences, used more than once"), ("One topic", "per sentence, though some mention several problems"),
           ("Recall", "of the sentiment model was never measured against human labels"), ("Causation", "driver results are associations, not causes"),
           ("Trend", "complaints rise 7.3% (2021) → 11.5% (2026), but only surviving listings are in the data")]
    for i, (a, b) in enumerate(lim):
        yy = 1.7 + i * 0.37
        txt(s, a, 5.0, yy, 0.95, 0.34, size=10, bold=True, color=OLIVE)
        txt(s, b, 5.95, yy, 3.6, 0.36, size=9.5)
    so_what(s, "Next:", "human labels for the test set · multi-label topics · measure sentiment recall · match the time window of scores and complaints.", 3.68, 0.56)
    foot(s, "A complaint is listed when at least 2 of a listing’s reviews mention it. Trend: 1.4M reviews since 2021; 2026 runs to mid-September.")

    # ------------------------------------------------------------ backup 1: translation
    s = slide("Backup: Reviews – Translation Quality",
              "Backup. The old rule called a review English at 97% ASCII characters and mislabelled 52% of non-English reviews; it also rejected 13,370 English reviews with emoji. Translation uses a pretrained Transformer as trained. To check it we embed each sentence and its translation with a multilingual Transformer encoder: median cosine similarity 0.91, and 0.9% of pairs below 0.6. Of 50 pairs read, 42 are fine, 4 have small errors and 4 are wrong. Chinese, Japanese and Korean are weakest. The example is a real error. A translated quote is shown only above the similarity threshold, labelled, with the original one tap away.")
    sub(s, "The site shows every quote in English, and dropping foreign-language reviews would bias the sample")
    stat(s, 0.4, 1.4, 2.0, "52%", "of non-English reviews were called English by the “≥ 97% ASCII” rule")
    stat(s, 2.6, 1.4, 2.0, "13,370", "English reviews the rule rejected (emoji, curly quotes)", OLIVE)
    txt(s, "An off-the-shelf language detector replaced the rule: preprocessing, not a method we study. We never quote a review it was unsure about.", 0.4, 2.6, 4.3, 0.7, size=10)
    grid(s, [["Check", "Result"], ["Sentences translated", "352,502 (about 50 languages)"], ["Similarity, source vs translation*", "median 0.91; 0.9% below 0.6"],
             ["50 random pairs read", "42 fine · 4 small errors · 4 wrong"], ["Weakest languages", "Chinese, Japanese, Korean"]], 5.0, 1.36, [2.35, 2.2], row_h=0.3, size=9.5)
    card(s, 5.0, 2.98, 4.55, 0.5)
    txt(s, [[("A real error:  ", {"bold": True, "color": NAVY}), ("“On s’y sent tout de suite bien.” → “It smells good right away.”", {})]], 5.12, 2.98, 4.3, 0.5, size=9.5, anchor="middle")
    so_what(s, "So what:", "deep transfer learning: the translation model is used as trained. Translated quotes are labelled and keep the original one tap away.")
    foot(s, "* Cosine similarity in a multilingual Transformer encoder; a translated quote is shown only when it is ≥ 0.6. Check read by an AI assistant, not a person.")

    # ------------------------------------------------------------ backup 2: clustering
    s = slide("Backup: Reviews – PCA, K-means and Mixture Models",
              "Backup. The unsupervised step. Each negative sentence becomes a 384-dimensional vector from a pretrained Transformer encoder. PCA to 50 dimensions keeps 61% of the variance and gives the same cluster quality four times faster; it did not improve the clusters. A Gaussian mixture was no better than K-means: silhouette is lower, and BIC keeps falling as K grows, so BIC never picks a K. We used K equals 24, the K-means silhouette peak, though the curve is flat from 20 to 32. 19 of 24 clusters are one readable topic, but as a classifier clusters score 55%, below keyword rules. So clustering was exploration: it confirmed the topic list and showed that complaints overlap.")
    sub(s, "Transformer sentence embeddings (384-d) → PCA to 50-d (61% of variance) → K-means and Gaussian mixture, K = 6 … 40")
    grid(s, [["Method (K = 24, 30,000 sentences)", "Silhouette", "Time"], ["K-means on raw 384-d", "0.082", "9.9 s"], ["K-means after PCA(50)", "0.081", "2.3 s"],
             ["Gaussian mixture, diagonal covariance", "0.062", "3.8 s"], ["Gaussian mixture, full covariance", "0.041", "33 s"]], 0.4, 1.36, [2.9, 0.9, 0.7], row_h=0.3, size=9.5)
    stat(s, 0.4, 2.98, 2.1, "55%", "accuracy with each cluster named by its most common label", OLIVE)
    items = [("PCA", "same quality, 4× faster; makes a full mixture feasible"), ("Mixture", "no better than K-means; BIC never picks a K"),
             ("K = 24", "silhouette peak, but flat from 20 to 32"), ("Stability", "5 random starts agree only moderately"), ("Readable", "19 of 24 clusters are one topic (parking, pests…)")]
    for i, (a, b) in enumerate(items):
        yy = 1.38 + i * 0.36
        txt(s, a, 5.2, yy, 0.9, 0.3, size=10.5, bold=True, color=NAVY)
        txt(s, b, 6.1, yy, 3.45, 0.34, size=9.5)
    card(s, 5.2, 3.22, 4.35, 0.98, NAVY)
    txt(s, [[("So what: ", {"bold": True, "color": GOLD}), ("clustering was exploration. It confirmed the topic list and showed that complaints overlap (23% of sentences have no clear cluster).", {"color": WHITE})]],
        5.35, 3.22, 4.05, 0.98, size=10.5, anchor="middle")
    foot(s, "138,045 distinct negative sentences. Silhouette in the original space (cosine). “No clear cluster” = highest mixture membership below 0.9.")

    # ------------------------------------------------------------ backup 3: drivers chart
    s = slide("Backup: Reviews – Rating Drivers, All Topics",
              "Backup. The full driver chart for the overall rating: stars lost per ten percentage points of reviews that mention each topic. Cleanliness, small space and 'not as described' cost the most; bed comfort the least. Model comparison by 5-fold cross-validation: ordinary least squares, Lasso and ridge all give R-squared 0.580, because cross-validation chose almost no penalty. Random forest gives 0.551 and boosting 0.563, so a linear model is enough, and their importance ranking agrees with ours with a rank correlation of 0.95. A single feature, the share of reviews with any negative sentence, gives 0.494.")
    sub(s, "Overall rating regressed on the share of a listing’s reviews that mention each topic (14,801 listings with 10+ reviews)")
    t = ["Cleanliness", "Small space", "Not as described", "Pests", "Smell", "Host and communication", "Price and fees", "Temperature", "Noise", "Safety and surroundings",
         "Check-in and access", "Wifi and TV", "Parking", "Kitchen and supplies", "Broken or worn", "Bathroom and water", "Bed and sleep"]
    v = [0.159, 0.153, 0.141, 0.135, 0.133, 0.128, 0.091, 0.090, 0.090, 0.085, 0.083, 0.073, 0.066, 0.064, 0.056, 0.055, 0.043]
    bars(s, t, v, [NAVY] * len(t), 0.3, 1.28, 5.4, 3.0, "Stars lost per +10 points of reviews mentioning it", "0.00", 0.19)
    head(s, "5-fold CV R², overall rating", 6.0, 1.36, 3.55)
    grid(s, [["Model", "CV R²"], ["1 feature: any negative sentence", "0.494"], ["20 topic shares, OLS", "0.580"], [("20 topic shares, Lasso", B), ("0.580", B)],
             ["20 topic shares, ridge", "0.580"], ["20 topic shares, random forest", "0.551"], ["20 topic shares, boosting", "0.563"]], 6.0, 1.7, [2.75, 0.8], row_h=0.28, size=9.5)
    txt(s, ["Lasso chose almost no penalty, so it equals OLS.", "Trees are worse and rank topics the same way (rank correlation 0.95)."], 6.0, 3.72, 3.55, 0.55, size=9.5)
    foot(s, "95% bootstrap intervals exclude zero for all 20 topics; the 3 rarest are not drawn. Association, not cause.")

    # drop the template's own slides, keep ours
    for el in old:
        prs.part.drop_rel(el.rId)
        prs.slides._sldIdLst.remove(el)
    prs.save(out)
    print("wrote", out, "slides:", len(prs.slides))


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
