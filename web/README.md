# StayWise LA website

Static site for GitHub Pages. It has three pages:

| URL | File | For | Owner |
|---|---|---|---|
| `/` | `index.html` | First-time visitors, recruiters: what it is, why it matters | Joey |
| `/app/` | `app/` | People using the tool: 4 tabs + shared listing panel | Shell: Joey · tabs: module owners |
| `/report/` | `report/index.html` | Professor, technical readers: data, methods, evaluation | Everyone adds their section |

## Run locally

The app uses JavaScript modules, which do not load from `file://`. Start a local server from this folder:

```bash
python -m http.server 8000
# open http://localhost:8000/
```

## Folder layout

```
web/
  index.html            landing page
  assets/site.css       shared colors, nav, buttons, footer
  assets/img/           images
  app/
    index.html          app shell (tabs, panel)
    app.css
    app.js              tabs, data loading, shared panel, helpers (Joey)
    config.js           DATA_DIR and API_BASE switches
    api.js              calls to the search backend (AWS Lambda)
    modules/
      search.js         Module 1 owner
      price.js          Module 2 owner
      map.js            Module 3 owner
      reviews.js        Module 4 owner
  report/index.html
  data/
    mock/               made-up sample data (committed)
    *.json              real precomputed files from the Python pipeline
```

## Module contract

Each file in `app/modules/` default-exports one object:

```js
export default {
  id: "price",                 // URL: app/#price
  label: "Fair price",         // tab text and panel section title
  async render(el, ctx) {},    // draw the tab into el
  async detail(listing, ctx) { // optional: HTML for the shared listing panel, or null
    return "<p>...</p>";
  },
};
```

`ctx` gives you:

| Name | What it does |
|---|---|
| `ctx.listings`, `ctx.byId` | All listings, and a `Map` from id to listing |
| `ctx.lastSearch` | The latest successful search, `{query, ids}`, or `null` before the first search. Set by Search; the Fair price table lists only these listings. Not kept across reloads |
| `ctx.loadJSON(name)` | Fetches `DATA_DIR + name` once and caches it |
| `ctx.openListing(id)` | Opens the shared panel. Any element with `data-listing="<id>"` does this on click |
| `ctx.params()`, `ctx.setParam(k, v)` | Read and write URL query parameters, so views can be shared as links |
| `ctx.listingCard(listing, extraHtml)` | The standard listing card |
| `ctx.esc(text)` | Escape text before putting it in HTML. **Always use this for data** |
| `ctx.fmtPrice(n)` | `$1,234` |
| `ctx.placeholder(el, {owner, note})` | The dashed "placeholder" note. Remove the call when your module is real |
| `ctx.api` | `search()` calls the search backend (AWS Lambda). `ask()` (`/api/ask`, RAG) has no backend yet. Both return `{ok: false}` when no backend answers |

Rules: edit only your own module file and your own data file. Changes to `app.js`, `app.css` or `assets/` go through Joey.

## Data files

The app reads JSON from `config.js → DATA_DIR`. It is `../data/mock/` now; switch to `../data/` when real files exist. Listing ids are **strings**, because Airbnb ids are too large for JavaScript numbers.

| File | Made by | Shape |
|---|---|---|
| `listings.json` | Joey | `{listings: [{id, name, neighbourhood, room_type, accommodates, bedrooms, price, min_nights, rating, n_reviews, is_bookable_next_year, attrs: {...}, text}]}` |
| `price.json` | Price owner | `{"<id>": {low, mid, high, comps: ["<id>", ...], good_deal, pct_vs_similar}}`. Built by `modules/2_price/2_model.py`; `price.js` loads the real file directly even while `DATA_DIR` points at mock data |
| `market.json` | Map owner | `{meta: {types: [{name, color, color_dark, blurb, n_areas, n_listings, median_price, price_vs_la, short_stay_share, ..., examples}], la_average, evaluation, city_line: {jump, jump_ci, bins, boundary, ...}, notes}, areas: {"<neighbourhood>": {group, region, n_listings, market_type, confidence, median_price, price_vs_la, short_stay_share, entire_home_share, private_room_share, pro_host_share, pool_share, beach_share, rating, hsr_share_short}}}`. `market_type` is null below 10 listings ("not enough data"); `confidence` is `"low"` for 10–29. Built by `modules/3_market_map/s05_export.py`; `map.js` loads the real file directly even while `DATA_DIR` points at mock data |
| `neighbourhoods.geojson` | Map owner | Area shapes `{features: [{properties: {neighbourhood, group}, geometry: MultiPolygon}]}`, simplified (shared borders kept shared), 4 decimals |
| `reviews.json` | Reviews owner | `{meta, listings: {"<id>": {n_reviews_used, n_translated, cons: [{topic, n_mentions, share, share_raw, above_area, example, example_lang?, example_orig?}]}}, areas: {"<neighbourhood>": {"<topic>": share}}, area_n, city, drivers: {"<score>": [{topic, coef, ci}]}, languages}`. The real file is `web/data/reviews.json`; `reviews.js` loads it directly even while `DATA_DIR` points at mock data |

Keep each file under 20 MB. Never include reviewer names or host photos.

## Criteria

**All pages**

- First content visible within 3 seconds; works on a phone with no sideways scrolling.
- Label honestly: prices are "Sep 2026 quotes", estimates say "estimated", sample data says so.
- No reviewer names or host photos.
- If data fails to load or nothing matches, show a short explanation and a next step, never a blank area.
- Readable contrast, keyboard usable, meaning not carried by color alone.

**Landing page:** explains the product in one screen; no fake functionality (the search box only forwards to `/app/`); results show headline numbers only and link to the report.

**Search tab:** shows "Understood as" chips (hard filters and must-haves parsed from the sentence), one English message per status (matches, needs clarification, no hard matches, no confident matches), up to 10 matches with a yes/no/unclear badge per must-have, and a separate "Needs checking" list that is not counted as matches. The listing panel quotes the description text the model used. The first search after an idle period can take about a minute (cold start); a busy backend (HTTP 429) gets its own message.

**Fair price tab:** shows a range, not a single number, compared with the quote; "good deal" uses price and rating; 3–5 comparable listings; no verdict for 30+ night listings. The table lists the short stays from the latest search only; before the first search it shows example searches instead of sample listings.

**Market map tab:** colored by market type with a legend; clicking an area shows median price, room mix, short-stay share and rating; areas with too few listings say "not enough data"; findings marked as inference.

**Reviews tab:** 2–3 complaints per listing from its own reviews; complaint shares by area; LLM text states "based on N reviews".

**Report page:** each module has goal, method, baseline, metric and result; numbers have confidence intervals where possible; limits are stated.
