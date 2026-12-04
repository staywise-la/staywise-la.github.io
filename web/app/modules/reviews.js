// Module 4: review insights (negative sentences only).
// Reads reviews.json, built by modules/4_reviews/s07_export.py:
//   { "meta":      { n_reviews, n_translated_reviews, n_listings, since, labels_note, ... },
//     "listings":  { "<listing_id>": { n_reviews_used, n_translated,
//                      cons: [{ topic, n_mentions, share, share_raw, above_area, example,
//                               example_lang?, example_orig? }] } },
//     "areas":     { "<neighbourhood>": { "<topic>": share, ... } },
//     "area_n":    { "<neighbourhood>": n_reviews },
//     "city":      { "<topic>": share },
//     "drivers":   { "rating": [{ topic, coef, ci: [low, high] }], "cleanliness": [...], ... },
//     "languages": { "English": 0.93, "Spanish": 0.02, ... } }
// Every quote is in English. A quote that was machine-translated says so and
// keeps the original text behind a "show original" toggle.
// Never include reviewer names.

// The real file sits in web/data/. While the app still runs on mock listings
// (config.js DATA_DIR), we load the real review results directly and fall back to
// the mock file, so the tab shows real numbers either way.
import { USE_MOCK } from "../config.js";

const REAL_URL = new URL("../../data/reviews.json", import.meta.url);
let cache;
function load(ctx) {
  cache ??= (async () => {
    let real = null;
    try {
      const r = await fetch(REAL_URL);
      if (r.ok) real = await r.json();
    } catch { /* no real file: use the sample one */ }
    let mock = null;
    if (!real || !real.drivers) mock = await ctx.loadJSON("reviews.json").catch(() => null);
    return { real: real && real.drivers ? real : null, mock };
  })();
  return cache;
}

const SCORE_LABEL = {
  rating: "Overall rating", cleanliness: "Cleanliness", accuracy: "Accuracy", checkin: "Check-in",
  communication: "Communication", location: "Location", value: "Value",
};
const pct = (s) => `${(s * 100).toFixed(1)}%`;
const num = (n) => Number(n).toLocaleString("en-US");
const stars = (x) => `${x < 0 ? "−" : "+"}${Math.abs(x).toFixed(2)}`;

const STYLE = `<style>
  .rv-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px; margin-bottom: 20px; }
  .rv-card h2 { font-size: 20px; margin-bottom: 4px; }
  .rv-card > p { margin: 0 0 14px; color: var(--ink-soft); font-size: 15px; max-width: 720px; }
  .rv-head { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: flex-end; }
  .rv-head > * { min-width: 0; max-width: 100%; }
  .rv-head label { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--ink-soft); }
  .rv-head select { flex: 1; min-width: 0; max-width: 100%; font: inherit; color: var(--ink); background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px; }
  .rv-row { display: grid; grid-template-columns: 170px 1fr 150px; gap: 10px; align-items: center; font-size: 14px; padding: 4px 0; }
  .rv-row .val { text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .rv-track { position: relative; height: 14px; background: var(--bg-alt); border-radius: 7px; }
  .rv-track i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 7px; background: var(--accent); }
  .rv-track i.warm { background: var(--warm); }
  .rv-track .ci { position: absolute; top: 6px; height: 2px; background: var(--ink); }
  .rv-track .ci::before, .rv-track .ci::after { content: ""; position: absolute; top: -4px; width: 2px; height: 10px; background: var(--ink); }
  .rv-track .ci::before { left: 0; } .rv-track .ci::after { right: 0; }
  .rv-track .tick { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--ink); }
  .rv-note { font-size: 13px; color: var(--muted); margin: 12px 0 0; max-width: 760px; }
  .rv-stats { display: flex; flex-wrap: wrap; gap: 10px 28px; margin: 0 0 20px; padding: 0; list-style: none; }
  .rv-stats li { font-size: 14px; color: var(--ink-soft); }
  .rv-stats b { display: block; font: 700 22px var(--font-display); color: var(--ink); }
  @media (max-width: 560px) {
    .rv-row { grid-template-columns: 1fr auto; }
    .rv-row .rv-track { grid-column: 1 / -1; order: 3; }
  }
</style>`;

function driversHtml(data, score, esc) {
  const rows = (data.drivers[score] || []).filter((d) => d.coef < 0).sort((a, b) => a.coef - b.coef);
  if (!rows.length) return `<p class="muted">No complaint topic is linked to a lower ${esc(SCORE_LABEL[score].toLowerCase())} score.</p>`;
  const max = Math.max(...rows.map((d) => Math.abs(d.ci[0]))) * 1.05;
  return rows.map((d) => {
    const w = (Math.abs(d.coef) / max) * 100;
    const lo = (Math.abs(Math.min(d.ci[1], 0)) / max) * 100;      // CI end closest to zero
    const hi = (Math.abs(d.ci[0]) / max) * 100;
    return `<div class="rv-row"><span>${esc(d.topic)}</span>
      <span class="rv-track" aria-hidden="true"><i class="warm" style="width:${w}%"></i><span class="ci" style="left:${lo}%;width:${Math.max(hi - lo, 0.5)}%"></span></span>
      <span class="val">${stars(d.coef)} ★ <span title="95% bootstrap interval">[${stars(d.ci[0])}, ${stars(d.ci[1])}]</span></span></div>`;
  }).join("");
}

function areaHtml(data, area, esc) {
  const topics = Object.entries(data.areas[area] || {}).sort((a, b) => b[1] - a[1]).slice(0, 8);
  if (!topics.length) return `<p class="muted">Not enough reviews in this area.</p>`;
  const max = Math.max(...topics.map(([t, s]) => Math.max(s, data.city?.[t] || 0))) * 1.1;
  return topics.map(([t, s]) => {
    const city = data.city?.[t];
    return `<div class="rv-row"><span>${esc(t)}</span>
      <span class="rv-track" aria-hidden="true"><i style="width:${(s / max) * 100}%"></i>${city != null ? `<span class="tick" style="left:${(city / max) * 100}%"></span>` : ""}</span>
      <span class="val">${pct(s)}${city != null ? ` · LA ${pct(city)}` : ""}</span></div>`;
  }).join("");
}

function renderReal(el, ctx, data) {
  const { esc } = ctx;
  const m = data.meta || {};
  const year = esc(String(m.since || "2024").slice(0, 4));
  const areaNames = Object.keys(data.areas).sort((a, b) => (data.area_n?.[b] || 0) - (data.area_n?.[a] || 0));
  let area = ctx.params().get("area");
  if (!data.areas[area]) area = areaNames[0];
  let score = ctx.params().get("score");
  if (!data.drivers[score]) score = "rating";
  const langs = Object.entries(data.languages || {}).filter(([k]) => k !== "English").slice(0, 8);
  const langMax = Math.max(...langs.map(([, s]) => s), 0.0001);

  el.innerHTML = `${STYLE}
    <div class="view-head"><div>
      <h1>What guests complain about</h1>
      <p>Most reviews are positive, so we read only the negative sentences and group them into complaint topics. Reviews in other languages are machine-translated to English first.</p>
    </div></div>
    <ul class="rv-stats">
      <li><b>${num(m.n_reviews)}</b>reviews since ${year}</li>
      <li><b>${pct(m.share_reviews_with_complaint || 0)}</b>mention a problem</li>
      <li><b>${num(m.n_translated_reviews)}</b>translated to English</li>
      <li><b>${num(m.n_listings)}</b>listings with 10+ reviews</li>
    </ul>
    ${USE_MOCK ? `<p class="rv-note" style="margin:-8px 0 20px"><b>These numbers are real</b>, computed from ${esc(m.source || "the review data")}. The sample-data notice above is about the listings shown in the other tabs.</p>` : ""}

    <section class="rv-card">
      <div class="rv-head">
        <div><h2>Which complaints cost the most stars</h2></div>
        <label>Score <select id="rv-score">${Object.keys(data.drivers).map((k) =>
          `<option value="${esc(k)}"${k === score ? " selected" : ""}>${esc(SCORE_LABEL[k] || k)}</option>`).join("")}</select></label>
      </div>
      <p>Estimated stars lost on the 5-star score when 10 more of every 100 reviews mention the problem.</p>
      <div id="rv-drivers">${driversHtml(data, score, esc)}</div>
      <p class="rv-note">Lasso regression across ${num(m.n_listings)} listings; black whiskers are 95% bootstrap intervals. This is an association, not proof of cause: scores are each listing's all-time average, complaints are counted from ${year} on.</p>
    </section>

    <section class="rv-card">
      <div class="rv-head">
        <div><h2>Complaints by area</h2></div>
        <label>Area <select id="rv-area">${areaNames.map((a) =>
          `<option value="${esc(a)}"${a === area ? " selected" : ""}>${esc(a)} (${num(data.area_n?.[a] || 0)} reviews)</option>`).join("")}</select></label>
      </div>
      <p>Share of reviews in the area that mention each problem. The black mark is the Los Angeles average.</p>
      <div id="rv-area-bars">${areaHtml(data, area, esc)}</div>
      <p class="rv-note">Estimated shares: areas with few reviews are pulled toward the Los Angeles average, so a handful of reviews cannot produce an extreme number.</p>
    </section>

    ${langs.length ? `<section class="rv-card">
      <h2>Reviews in other languages</h2>
      <p>${pct(1 - (data.languages.English || 0))} of all reviews are not in English. They are translated on our own machine with the NLLB-200 model, so every quote on this site is in English.</p>
      ${langs.map(([name, s]) => `<div class="rv-row"><span>${esc(name)}</span>
        <span class="rv-track" aria-hidden="true"><i style="width:${(s / langMax) * 100}%"></i></span>
        <span class="val">${(s * 100).toFixed(2)}%</span></div>`).join("")}
    </section>` : ""}
    <p class="rv-note">${esc(m.labels_note || "")} Open any listing to see its own top complaints. Methods and accuracy are on the <a href="../report/#reviews">report page</a>.</p>`;

  el.querySelector("#rv-score").addEventListener("change", (e) => {
    el.querySelector("#rv-drivers").innerHTML = driversHtml(data, e.target.value, esc);
    ctx.setParam("score", e.target.value);
  });
  el.querySelector("#rv-area").addEventListener("change", (e) => {
    el.querySelector("#rv-area-bars").innerHTML = areaHtml(data, e.target.value, esc);
    ctx.setParam("area", e.target.value);
  });
}

function renderMock(el, ctx, data) {
  const { esc } = ctx;
  const areas = Object.entries(data.areas);
  el.innerHTML = `
    <div class="view-head"><div>
      <h1>What guests complain about</h1>
      <p>Most reviews are positive, so we look only at the negative sentences. Shares are the percentage of reviews in an area that mention each problem.</p>
    </div></div>
    <div class="grid">${areas.map(([name, topics]) => `
      <div class="card">
        <h3 style="font-size:18px;margin-bottom:12px">${esc(name)}</h3>
        <div class="bars">${Object.entries(topics).sort((a, b) => b[1] - a[1]).map(([t, s]) => `
          <div class="bar"><span>${esc(t)}</span><span class="track"><i style="width:${Math.min(100, s * 100 * 5)}%"></i></span><span>${(s * 100).toFixed(1)}%</span></div>`).join("")}
        </div>
      </div>`).join("")}
    </div>`;
  ctx.placeholder(el, { owner: "Reviews owner", note: "Complaint shares are sample values." });
}

export default {
  id: "reviews",
  label: "Review insights",

  async render(el, ctx) {
    const { real, mock } = await load(ctx);
    if (real) return renderReal(el, ctx, real);
    if (mock) return renderMock(el, ctx, mock);
    el.innerHTML = `<div class="empty">Review insights could not be loaded. Reload the page, or see the <a href="../report/#reviews">report</a> for the results.</div>`;
  },

  async detail(l, ctx) {
    const { esc } = ctx;
    const { real, mock } = await load(ctx);
    const isReal = Boolean(real?.listings?.[l.id]);
    const r = real?.listings?.[l.id] || mock?.listings?.[l.id];
    if (!r) return `<p class="muted">Not enough recent reviews to summarize (we need at least 10 since 2024).</p>`;
    const based = `Based on ${num(r.n_reviews_used)} reviews${isReal ? " since 2024" : ""}${
      r.n_translated ? ` (${num(r.n_translated)} translated)` : ""}.`;
    if (!r.cons?.length) return `<p class="muted">No recurring complaints found.</p>
      <p class="muted" style="margin-top:8px;font-size:13px">${based}</p>`;
    return `<ul>${r.cons.map((c) => {
      const count = c.n_mentions
        ? `${num(c.n_mentions)} of ${num(r.n_reviews_used)} reviews`
        : `${Math.round(c.share * 100)}% of reviews`;
      const badge = c.above_area
        ? ` <span style="font-size:12px;font-weight:600;color:var(--warm);border:1px solid var(--warm);border-radius:999px;padding:1px 8px;white-space:nowrap">Above typical for ${esc(l.neighbourhood || "its area")}</span>`
        : "";
      const tag = c.example_lang
        ? ` <span class="muted" style="font-size:13px">Translated from ${esc(c.example_lang)}.</span>
           <details style="font-size:13px"><summary class="muted" style="cursor:pointer">Show original</summary>${esc(c.example_orig || "")}</details>`
        : "";
      return `<li style="margin-bottom:10px"><b>${esc(c.topic)}</b> <span class="muted">· ${count}</span>${badge}${
        c.example ? `<br>“${esc(c.example)}”` : ""}${tag}</li>`;
    }).join("")}</ul>
      <p class="muted" style="margin-top:8px;font-size:13px">${based}${isReal ? " A complaint is listed when at least 2 reviews mention it. “Above typical” compares the listing with its area after allowing for how few reviews it has." : ""}</p>`;
  },
};
