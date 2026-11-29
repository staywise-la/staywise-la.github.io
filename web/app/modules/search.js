// Module 1: natural-language search.
// PLACEHOLDER: a tiny rule parser + keyword overlap, just so the shell works.
// Replace parse() and rank() with the real pipeline:
//   LLM query parsing -> hard filters, embeddings -> ranking (Option A in browser,
//   or ctx.api.search() for Option B on the Worker).
const EXAMPLES = [
  "Quiet studio with a desk in Silver Lake",
  "Pool and hot tub for 6, under $500",
  "Dog-friendly place near the beach in Venice",
];

const STOP = new Set("a an and the in on at for to of with near place stay under over less than".split(" "));

function parse(q, listings) {
  const text = q.toLowerCase();
  const f = {};
  const money = text.match(/(?:under|below|less than|<)\s*\$?\s*(\d{2,5})/);
  if (money) f.max_price = Number(money[1]);
  const guests = text.match(/(?:for|sleeps)\s*(\d{1,2})\b/);
  if (guests) f.min_guests = Number(guests[1]);
  if (/\b(pet|pets|dog|dogs|cat)\b/.test(text)) f.pets_allowed = true;
  if (/\bpool\b/.test(text)) f.pool = true;
  if (/\bhot tub|jacuzzi\b/.test(text)) f.hot_tub = true;
  const hood = [...new Set(listings.map((l) => l.neighbourhood))].find((n) => text.includes(n.toLowerCase()));
  if (hood) f.neighbourhood = hood;
  const words = text.replace(/\$?\d+/g, " ").split(/[^a-z]+/).filter((w) => w.length > 2 && !STOP.has(w));
  return { filters: f, words };
}

function rank(listings, { filters: f, words }) {
  return listings
    .filter((l) => l.is_bookable_next_year !== false)
    .filter((l) => !f.max_price || (l.price != null && l.price <= f.max_price))
    .filter((l) => !f.min_guests || l.accommodates >= f.min_guests)
    .filter((l) => !f.pets_allowed || l.attrs?.pets_allowed)
    .filter((l) => !f.pool || l.attrs?.pool)
    .filter((l) => !f.hot_tub || l.attrs?.hot_tub)
    .filter((l) => !f.neighbourhood || l.neighbourhood === f.neighbourhood)
    .map((l) => {
      const hay = `${l.name} ${l.text}`.toLowerCase();
      const hits = words.filter((w) => hay.includes(w));
      return { l, score: hits.length, hits };
    })
    .sort((a, b) => b.score - a.score || (b.l.rating ?? 0) - (a.l.rating ?? 0))
    .slice(0, 10);
}

function filterChips(f, fmtPrice) {
  const out = [];
  if (f.neighbourhood) out.push(f.neighbourhood);
  if (f.max_price) out.push(`under ${fmtPrice(f.max_price)}`);
  if (f.min_guests) out.push(`${f.min_guests}+ guests`);
  if (f.pets_allowed) out.push("pets allowed");
  if (f.pool) out.push("pool");
  if (f.hot_tub) out.push("hot tub");
  return out;
}

let lastQuery = null;

export default {
  id: "search",
  label: "Search",

  render(el, ctx) {
    const { esc } = ctx;
    const q = ctx.params().get("q") ?? "";
    el.innerHTML = `
      <div class="view-head"><div>
        <h1>Describe your stay</h1>
        <p>Say what you need in plain words. Area, budget, guests and must-haves become filters; the rest is matched by meaning.</p>
      </div></div>
      <form class="search" role="search">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
        <input name="q" type="text" autocomplete="off" value="${esc(q)}" placeholder="Pet-friendly place near Santa Monica under $250" aria-label="Describe your stay">
        <button class="btn" type="submit">Search</button>
      </form>
      <div class="chips">${EXAMPLES.map((x) => `<button class="chip" type="button">${esc(x)}</button>`).join("")}</div>
      <div id="results"></div>`;
    ctx.placeholder(el, { owner: "Search owner", note: "Ranking is a keyword match on sample data, not the real model." });

    const input = el.querySelector("input");
    const results = el.querySelector("#results");
    const run = (query) => {
      ctx.setParam("q", query);
      lastQuery = query ? parse(query, ctx.listings) : null;
      if (!query) { results.innerHTML = ""; return; }
      const t0 = performance.now();
      const hits = rank(ctx.listings, lastQuery);
      const ms = Math.round(performance.now() - t0);
      const chips = filterChips(lastQuery.filters, ctx.fmtPrice);
      results.innerHTML = `
        <div class="parsed-row">Understood as:
          ${chips.length ? chips.map((c) => `<span class="chip parsed">${esc(c)}</span>`).join("") : "<span>no hard filters</span>"}
          <span>· bookable in the next year · ${hits.length} results · ${ms} ms</span>
        </div>
        ${hits.length ? `<div class="grid">${hits.map(({ l, hits: h }) =>
          ctx.listingCard(l, h.length ? `<div class="why">Matches: ${h.map(esc).join(", ")}</div>` : "")).join("")}</div>`
        : `<div class="empty">No stays match all of these. Try a higher budget or fewer must-haves.</div>`}`;
    };
    el.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); run(input.value.trim()); });
    el.querySelectorAll(".chip:not(.parsed)").forEach((c) =>
      c.addEventListener("click", () => { input.value = c.textContent; run(c.textContent); }));
    if (q) run(q);
  },

  detail(l, ctx) {
    if (!lastQuery) return `<p class="muted">Search for something to see why this stay matches.</p>`;
    const hay = `${l.name} ${l.text}`.toLowerCase();
    const hits = lastQuery.words.filter((w) => hay.includes(w));
    return hits.length
      ? `<p>Your words found in this listing: ${hits.map(ctx.esc).join(", ")}.</p>`
      : `<p class="muted">Matched on filters only.</p>`;
  },
};
