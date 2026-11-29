// Learned cross-encoder search; no keyword fallback.
const EXAMPLES = [
  "Can my dog stay here with me?",
  "I want to park overnight without paying a parking fee.",
  "I need a kitchen with a stove to cook dinner.",
];
let lastResults = new Map();

export async function requestSearch(query, api, fetcher = fetch) {
  if (api.connected()) return api.search(query);
  // The Python demo serves the site and API together, without shared config edits.
  try {
    const response = await fetcher("/api/search", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ query, filters: {} }),
    });
    if (!response.ok) return { ok: false, reason: `http_${response.status}` };
    return await response.json();
  } catch { return { ok: false, reason: "network" }; }
}

export function validResults(response) {
  if (!response?.ok || response.model !== "minilm-cross-encoder-v6" || !Array.isArray(response.results)) return null;
  const seen = new Set();
  for (const result of response.results) {
    const listing = result.listing;
    if (typeof result.listing_id !== "string" || !listing || listing.id !== result.listing_id ||
        seen.has(listing.id) || typeof listing.name !== "string" || typeof listing.text !== "string" ||
        !Number.isFinite(result.score) || !Number.isFinite(listing.accommodates) ||
        ["bedrooms", "n_reviews", "price"].some(key => listing[key] != null && !Number.isFinite(listing[key])) ||
        (listing.rating != null && !Number.isFinite(listing.rating)) ||
        (listing.min_nights != null && !Number.isFinite(listing.min_nights)) ||
        listing.is_bookable_next_year !== true) return null;
    seen.add(listing.id);
  }
  return response.results.slice(0, 10);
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
        <p>Find relevant listing descriptions. Confirm prices, house rules and your must-haves before booking.</p>
      </div></div>
      <form class="search" role="search">
        <input name="q" type="text" autocomplete="off" maxlength="1000" value="${esc(q)}"
          placeholder="A place where I can bring my dog" aria-label="Describe your stay">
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
      results.innerHTML = `<p class="muted">Finding relevant stays…</p>`;
      let response;
      try { response = await requestSearch(query, ctx.api); }
      catch { response = { ok: false }; }
      if (token !== requestNumber) return;
      const hits = validResults(response);
      if (hits === null) {
        results.innerHTML = `<div class="empty">Learned search is not available right now. Please try again when the search service is running.</div>`;
        return;
      }
      lastResults = new Map(hits.map(hit => [hit.listing_id, hit]));
      for (const hit of hits) ctx.byId.set(hit.listing_id, hit.listing);
      results.innerHTML = `
        <div class="parsed-row">Experimental model ranking · ${hits.length} results · ${esc(response.ms)} ms</div>
        <p class="muted">These search results use real listing descriptions. Other tabs may still show sample data.
          Requirements are ranked by meaning, not applied as confirmed filters.</p>
        ${hits.length ? `<div class="grid">${hits.map(hit => ctx.listingCard(hit.listing,
          `<div class="why">${esc(hit.why)}</div>`)).join("")}</div>`
        : `<div class="empty">No results were returned. Try describing your requirements differently.</div>`}`;
    };
    el.querySelector("form").addEventListener("submit", e => { e.preventDefault(); run(input.value.trim()); });
    el.querySelectorAll(".chip").forEach(chip => chip.addEventListener("click", () => {
      input.value = chip.textContent; run(chip.textContent);
    }));
    if (q) run(q);
  },
  detail(listing, ctx) {
    const hit = lastResults.get(String(listing.id));
    if (!hit) return `<p class="muted">Search for a stay to see its model ranking.</p>`;
    return `<p>${ctx.esc(hit.why)}</p><p>${ctx.esc(listing.text)}</p>
      <p class="muted">This is the supplied listing description, not a verified explanation of the model's decision.</p>`;
  },
};
