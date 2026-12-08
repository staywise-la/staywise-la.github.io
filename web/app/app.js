// App shell: tabs, data loading, the shared listing panel and helpers for modules.
//
// Each module lives in modules/<id>.js and default-exports:
//   {
//     id: "search",                  // used in the URL: app/#search
//     label: "Search",               // tab text and panel section title
//     render(el, ctx) { ... },       // draw the tab into el (may be async)
//     detail(listing, ctx) { ... },  // optional: HTML string for the shared
//                                    // listing panel, or null to skip
//   }
// Module owners only edit their own file. Shared changes go through Joey.
import { DATA_DIR } from "./config.js";
import * as api from "./api.js";
import search from "./modules/search.js";
import price from "./modules/price.js";
import map from "./modules/map.js";
import reviews from "./modules/reviews.js";

const MODULES = [search, price, map, reviews];
const DEFAULT_TAB = MODULES[0].id;

// ---------- helpers given to every module ----------
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const fmtPrice = (n) => (n == null || Number.isNaN(n) ? "—" : `$${Math.round(n).toLocaleString("en-US")}`);

const jsonCache = new Map();
function loadJSON(name) {
  if (!jsonCache.has(name)) {
    jsonCache.set(name, fetch(DATA_DIR + name).then((r) => {
      if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
      return r.json();
    }));
  }
  return jsonCache.get(name);
}

function params() { return new URLSearchParams(location.search); }
function setParam(key, value) {
  const p = params();
  if (value == null || value === "") p.delete(key); else p.set(key, value);
  const qs = p.toString();
  history.replaceState(null, "", `${location.pathname}${qs ? "?" + qs : ""}${location.hash}`);
}

// Compact card any module can use. `extra` is trusted HTML from the module.
function listingCard(l, extra = "") {
  const stay = l.min_nights >= 30 ? `<span class="badge neutral">${l.min_nights}+ nights</span>` : "";
  return `<button class="lcard" type="button" data-listing="${esc(l.id)}">
    <h3>${esc(l.name)}</h3>
    <div class="meta">${esc(l.neighbourhood)} · ${esc(l.room_type)} · ${l.accommodates} guests${l.rating ? ` · ★ ${l.rating.toFixed(2)}` : ""}</div>
    <div class="row"><span class="price">${fmtPrice(l.price)} <small>/ night</small></span>${stay}</div>
    ${extra}
  </button>`;
}

function placeholder(el, { owner = "module owner", note = "" } = {}) {
  el.insertAdjacentHTML("afterbegin",
    `<div class="placeholder"><b>Placeholder.</b> ${esc(note)} Owner: ${esc(owner)} replaces this in <code>app/modules/</code>.</div>`);
}

// ---------- data ----------
let listings = [];
let byId = new Map();

const ctx = {
  // The latest successful search, set by search.js: { query, ids: [listing id...] }, or null
  // before the first search. Other tabs can show just these listings. Not kept across reloads.
  lastSearch: null,
  get listings() { return listings; },
  get byId() { return byId; },
  params, setParam, loadJSON, esc, fmtPrice, listingCard, placeholder, api,
  openListing: (id) => openListing(id),
};

// ---------- tabs ----------
const tabsEl = document.getElementById("tabs");
const viewEl = document.getElementById("view");

tabsEl.innerHTML = MODULES.map((m, i) =>
  `<button class="tab" role="tab" id="tab-${m.id}" aria-controls="view" data-tab="${m.id}">
     <span class="n">0${i + 1}</span>${esc(m.label)}</button>`).join("");

tabsEl.addEventListener("click", (e) => {
  const b = e.target.closest("[data-tab]");
  if (b) location.hash = b.dataset.tab;
});
tabsEl.addEventListener("keydown", (e) => {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const i = MODULES.findIndex((m) => m.id === currentTab());
  const next = MODULES[(i + (e.key === "ArrowRight" ? 1 : -1) + MODULES.length) % MODULES.length];
  location.hash = next.id;
  document.getElementById(`tab-${next.id}`).focus();
});

function currentTab() {
  const h = location.hash.slice(1);
  return MODULES.some((m) => m.id === h) ? h : DEFAULT_TAB;
}

let renderToken = 0;
async function renderTab() {
  const id = currentTab();
  const mod = MODULES.find((m) => m.id === id);
  for (const b of tabsEl.querySelectorAll(".tab")) {
    const on = b.dataset.tab === id;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  }
  viewEl.setAttribute("aria-labelledby", `tab-${id}`);
  document.title = `${mod.label} · StayWise LA`;
  const token = ++renderToken;
  const el = document.createElement("div");
  try {
    await mod.render(el, ctx);
  } catch (err) {
    console.error(err);
    el.innerHTML = `<div class="empty">This tab could not load its data. Try reloading the page.<br><small>${esc(err.message)}</small></div>`;
  }
  if (token === renderToken) viewEl.replaceChildren(el);
}

// Any element with data-listing opens the panel, in any tab.
viewEl.addEventListener("click", (e) => {
  const card = e.target.closest("[data-listing]");
  if (card) openListing(card.dataset.listing);
});

// ---------- shared listing panel ----------
const panel = document.getElementById("panel");
const scrim = document.getElementById("scrim");
const panelBody = document.getElementById("panel-body");
let lastFocus = null;

async function openListing(id) {
  const l = byId.get(String(id));
  if (!l) return;
  lastFocus = document.activeElement;
  setParam("listing", l.id);
  panelBody.innerHTML = `
    <h2 id="panel-title">${esc(l.name)}</h2>
    <div class="meta">${esc(l.neighbourhood)} · ${esc(l.room_type)} · ${l.accommodates} guests · ${l.bedrooms === 0 ? "Studio" : l.bedrooms == null ? "Bedrooms unknown" : `${l.bedrooms} bedroom${l.bedrooms > 1 ? "s" : ""}`}</div>
    <div class="meta">${fmtPrice(l.price)} / night (Sep 2026 quote) · min ${l.min_nights} nights${l.rating ? ` · ★ ${l.rating.toFixed(2)} (${l.n_reviews} reviews)` : ""}</div>
    <div id="panel-sections"><p class="muted" style="margin-top:18px">Loading…</p></div>`;
  panel.hidden = false; scrim.hidden = false;
  document.body.classList.add("panel-open");
  document.getElementById("panel-close").focus();

  const parts = await Promise.all(MODULES.filter((m) => m.detail).map(async (m) => {
    try {
      const html = await m.detail(l, ctx);
      return html ? `<section class="panel-section"><h3>${esc(m.label)}</h3>${html}</section>` : "";
    } catch (err) {
      console.error(m.id, err);
      return `<section class="panel-section"><h3>${esc(m.label)}</h3><p class="muted">Not available right now.</p></section>`;
    }
  }));
  const target = document.getElementById("panel-sections");
  if (target) target.innerHTML = parts.join("") || `<p class="muted">No module details yet.</p>`;
}

function closeListing() {
  panel.hidden = true; scrim.hidden = true;
  document.body.classList.remove("panel-open");
  setParam("listing", null);
  if (lastFocus) lastFocus.focus();
}
document.getElementById("panel-close").addEventListener("click", closeListing);
scrim.addEventListener("click", closeListing);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) closeListing(); });

// ---------- start ----------
async function start() {
  try {
    const data = await loadJSON("listings.json");
    listings = data.listings ?? data;
    byId = new Map(listings.map((l) => [String(l.id), l]));   // ids are strings: Airbnb ids exceed 2^53
  } catch (err) {
    console.error(err);
    viewEl.innerHTML = `<div class="empty">Listings could not be loaded. Check that <code>${esc(DATA_DIR)}listings.json</code> exists.</div>`;
    return;
  }
  window.addEventListener("hashchange", renderTab);
  await renderTab();
  const deep = params().get("listing");
  if (deep) openListing(deep);
}
start();
