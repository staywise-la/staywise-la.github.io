// Integrated search v30 (Arfiace): a learned query parser, hard filters, and
// evidence checks on each listing description. No keyword fallback.
// Backend: deploy/lambda/handler_v30.py. Response fields used here:
//   { ok, version: "integrated-v30", status, message, original_messages: { issues, notes },
//     hard_filters, parsed: { requirements, preferences }, counts, elapsed_seconds,
//     results: [listing + { conditions, score, ... }], needs_verification: [same shape] }
const EXAMPLES = [
  "Somewhere in Santa Monica under $200 a night where I can bring my dog",
  "I need a kitchen with a stove to cook dinner.",
  "Free overnight parking for our car in Long Beach, please.",
];
const VERSION = "integrated-v30";
const STATUSES = new Set(["matches", "needs_clarification", "no_hard_matches", "no_confident_matches"]);
const TOPICS = { pets: "Bring a dog", kitchen: "Kitchen with a stove", parking: "Free overnight parking" };
const STATES = {
  supported: ["good", "supported by the description"],
  contradicted: ["warn", "the description says otherwise"],
  unknown: ["neutral", "not clear from the description"],
};
let lastResults = new Map();

export async function requestSearch(query, api, fetcher = fetch) {
  if (api.connected()) return api.search(query);
  // Arfiace's local server (integrated_server.py) serves the site and API together.
  try {
    const response = await fetcher("/api/search", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ query, filters: {} }),
    });
    if (!response.ok) return { ok: false, reason: `http_${response.status}` };
    return { ok: true, ...(await response.json()) };
  } catch { return { ok: false, reason: "network" }; }
}

const finiteOrNull = (v) => v == null || Number.isFinite(v);

function validListing(item) {
  return item && typeof item.id === "string" && typeof item.name === "string" && typeof item.text === "string" &&
    Number.isFinite(item.accommodates) &&
    ["bedrooms", "n_reviews", "price", "rating", "min_nights"].every(key => finiteOrNull(item[key])) &&
    item.is_bookable_next_year === true &&
    item.conditions && typeof item.conditions === "object";
}

function validList(items) {
  if (!Array.isArray(items)) return false;
  const seen = new Set();
  for (const item of items) {
    if (!validListing(item) || seen.has(item.id)) return false;
    seen.add(item.id);
  }
  return true;
}

// The v6 backend (rollback target in config.js) returns { model, results: [{ listing_id, listing, why }] }.
// Turn it into the v30 shape so switching API_BASE back is a one-line change.
function fromV6(response) {
  if (!Array.isArray(response.results)) return null;
  const results = response.results.map(r => ({ ...r.listing, id: r.listing?.id, conditions: {}, why: r.why }));
  return { ...response, version: VERSION, status: "matches", needs_verification: [],
    message: "Ranked by meaning with the earlier v6 model. Requirements are not checked as filters.",
    results: results.every(item => item.id === undefined || typeof item.id === "string") ? results : null };
}

// Returns { status, results, verify } or null when the response is not a valid v30 answer.
export function validResults(response) {
  if (response?.ok && response.model === "minilm-cross-encoder-v6") response = fromV6(response);
  if (!response?.ok || response.version !== VERSION || !STATUSES.has(response.status)) return null;
  const results = response.results ?? [], verify = response.needs_verification ?? [];
  if (!validList(results) || !validList(verify)) return null;
  return { status: response.status, results: results.slice(0, 10), verify: verify.slice(0, 10) };
}

function errorMessage(response) {
  if (response?.reason === "http_429") {
    return "The search service is busy. Please wait a few seconds and try again.";
  }
  return "Search is not available right now. Please try again in a minute.";
}

function filterChips(f = {}, parsed = {}) {
  const money = (n) => `$${Number(n).toLocaleString("en-US")}`;
  const chips = [];
  if (f.areas?.length) chips.push(`Area: ${f.areas.join(" / ")}`);
  if (f.exclude_areas?.length) chips.push(`Not in: ${f.exclude_areas.join(" / ")}`);
  if (f.min_price != null) chips.push(`Price ${f.min_price_exclusive ? ">" : "≥"} ${money(f.min_price)}`);
  if (f.max_price != null) chips.push(`Price ${f.max_price_exclusive ? "<" : "≤"} ${money(f.max_price)}`);
  if (f.guests != null) chips.push(`${f.guests} guests`);
  if (f.bedrooms != null) chips.push(`${f.bedrooms}+ bedrooms`);
  if (f.nights != null) chips.push(`${f.nights} nights`);
  if (f.room_type) chips.push(f.room_type);
  for (const t of parsed.requirements ?? []) chips.push(`Must: ${TOPICS[t] ?? t}`);
  for (const t of parsed.preferences ?? []) chips.push(`Prefer: ${TOPICS[t] ?? t}`);
  return chips;
}

function conditionBadges(item, esc) {
  return Object.entries(item.conditions).map(([topic, c]) => {
    const [cls, text] = STATES[c.state] ?? STATES.unknown;
    const pref = c.importance === "preferred" ? " (preferred)" : "";
    return `<span class="badge ${cls}" title="${esc(TOPICS[topic] ?? topic)}: ${esc(text)}">${
      esc(TOPICS[topic] ?? topic)}${pref}: ${esc(c.state === "supported" ? "yes" : c.state === "contradicted" ? "no" : "unclear")}</span>`;
  }).join(" ");
}

function safeListingUrl(raw) {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" && u.hostname === "www.airbnb.com" && /^\/rooms\/\d+\/?$/.test(u.pathname) ? u.href : null;
  } catch { return null; }
}

export default {
  id: "search", label: "Search",
  render(el, ctx) {
    const { esc } = ctx;
    const q = ctx.params().get("q") ?? "";
    let requestNumber = 0;
    lastResults = new Map();
    el.innerHTML = `
      <div class="view-head"><div><h1>Describe your stay</h1>
        <p>Write what you need in plain English: area, budget, guests, and whether you need to bring a dog,
          cook, or park overnight for free. Confirm prices and house rules before booking.</p>
      </div></div>
      <form class="search" role="search">
        <input name="q" type="text" autocomplete="off" maxlength="1000" value="${esc(q)}"
          placeholder="A place in Pasadena under $250 where I can bring my dog" aria-label="Describe your stay">
        <button class="btn" type="submit">Search</button>
      </form>
      <div class="chips">${EXAMPLES.map(x => `<button class="chip" type="button">${esc(x)}</button>`).join("")}</div>
      <div id="results" aria-live="polite"></div>`;
    const input = el.querySelector("input");
    const results = el.querySelector("#results");
    const run = async (query) => {
      const token = ++requestNumber;
      ctx.setParam("q", query); lastResults = new Map();
      if (!query) { results.innerHTML = ""; return; }
      results.innerHTML = `<p class="muted">Searching… The first search after a quiet period can take up to a minute while the model loads.</p>`;
      let response;
      try { response = await requestSearch(query, ctx.api); }
      catch { response = { ok: false }; }
      if (token !== requestNumber) return;
      const valid = validResults(response);
      if (valid === null) {
        results.innerHTML = `<div class="empty">${esc(errorMessage(response))}</div>`;
        return;
      }
      const { status, results: hits, verify } = valid;
      for (const item of hits) lastResults.set(item.id, { item, matched: true });
      for (const item of verify) lastResults.set(item.id, { item, matched: false });
      for (const item of [...hits, ...verify]) ctx.byId.set(item.id, item);
      ctx.lastSearch = { query, ids: [...hits, ...verify].map(item => item.id) };
      const chips = filterChips(response.hard_filters, response.parsed);
      const c = response.counts;
      const funnel = c ? `${c.after_hard_filters.toLocaleString("en-US")} listings pass the hard filters →
        ${c.eligible_groups.toLocaleString("en-US")} after merging duplicates →
        ${c.candidates.toLocaleString("en-US")} checked by the model → ${c.accepted.toLocaleString("en-US")} accepted` : "";
      const time = Number.isFinite(response.elapsed_seconds) ? ` · ${response.elapsed_seconds.toFixed(1)} s` : "";
      const original = [...(response.original_messages?.issues ?? []), ...(response.original_messages?.notes ?? [])];
      const card = (item) => ctx.listingCard(item, `<div class="why">${conditionBadges(item, esc)}</div>`);
      results.innerHTML = `
        <div class="parsed-row">Understood as:
          ${chips.length ? chips.map(x => `<span class="chip parsed">${esc(x)}</span>`).join("")
            : `<span class="muted">no conditions recognised</span>`}</div>
        <p class="${status === "matches" ? "muted" : "empty"}">${esc(response.message)}</p>
        ${funnel ? `<p class="muted" style="font-size:13px">${funnel}${time}</p>` : ""}
        ${hits.length ? `<h2 style="margin-top:18px">Matches · ${hits.length}</h2>
          <div class="grid">${hits.map(card).join("")}</div>` : ""}
        ${verify.length ? `<h2 style="margin-top:24px">Needs checking · ${verify.length}</h2>
          <p class="muted">These meet your hard filters, but their descriptions do not clearly support every must-have.
            They are not counted as matches.</p>
          <div class="grid">${verify.map(card).join("")}</div>` : ""}
        <p class="muted" style="font-size:13px;margin-top:18px">Prices are past quotes from the September 2026 snapshot and may be
          for a different number of nights. They are not live prices.</p>
        ${original.length ? `<details style="font-size:13px"><summary class="muted" style="cursor:pointer">Original model messages (Chinese)</summary>
          <ul>${original.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}`;
    };
    el.querySelector("form").addEventListener("submit", e => { e.preventDefault(); run(input.value.trim()); });
    el.querySelectorAll(".chip").forEach(chip => chip.addEventListener("click", () => {
      input.value = chip.textContent; run(chip.textContent);
    }));
    if (q) run(q);
  },
  detail(listing, ctx) {
    const { esc } = ctx;
    const hit = lastResults.get(String(listing.id));
    if (!hit) return `<p class="muted">Search for a stay to see what the model found in its description.</p>`;
    const { item, matched } = hit;
    const rows = Object.entries(item.conditions).map(([topic, c]) => {
      const [cls, text] = STATES[c.state] ?? STATES.unknown;
      const spans = (c.source_spans ?? []).slice(0, 2).map(s => `“${esc(s)}”`).join(" ");
      return `<li style="margin-bottom:8px"><span class="badge ${cls}">${esc(TOPICS[topic] ?? topic)}</span>
        ${esc(text)}${c.importance === "preferred" ? " (preferred)" : ""}${spans ? `<br><span class="muted">${spans}</span>` : ""}</li>`;
    }).join("");
    const quote = item.price_quote_nights
      ? `Price quote based on a ${item.price_quote_nights}-night stay${item.price_quote_checkin_date ? ` from ${esc(String(item.price_quote_checkin_date).slice(0, 10))}` : ""}.`
      : "";
    const url = safeListingUrl(item.listing_url);
    return `<p>${matched ? "Counted as a match." : "Needs checking: not counted as a match."}</p>
      ${rows ? `<ul style="list-style:none;padding:0">${rows}</ul>` : ""}
      <p class="muted" style="font-size:13px">Quoted text comes from the listing description. It is the model's evidence, not a host confirmation.
        ${quote}</p>
      <details style="font-size:13px"><summary class="muted" style="cursor:pointer">Full description</summary>${esc(listing.text)}</details>
      ${url ? `<p style="margin-top:8px"><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">View on Airbnb ↗</a></p>` : ""}`;
  },
};
