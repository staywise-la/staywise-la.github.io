// Module 3: market map.
// Reads two files built by modules/3_market_map/s05_export.py:
//   market.json            { meta: { types: [{ name, color, color_dark, blurb, n_areas, n_listings, median_price,
//                                               price_vs_la, short_stay_share, ... examples }],
//                                    la_average, evaluation, city_line: { jump, jump_ci, bins, boundary, ... }, notes },
//                             areas: { "<neighbourhood>": { group, region, n_listings, market_type, confidence,
//                                                           median_price, price_vs_la, short_stay_share, entire_home_share,
//                                                           private_room_share, pro_host_share, pool_share, beach_share,
//                                                           rating, hsr_share_short } } }
//   neighbourhoods.geojson area shapes (simplified)
// Areas with 30+ listings define the types; 10-29 listings get the nearest type (low confidence);
// fewer than 10 say "not enough data".
//
// The real files sit in web/data/. While the app still runs on mock listings (config.js DATA_DIR),
// we load them directly and fall back to the mock market.json, as reviews.js does.

const REAL_URL = new URL("../../data/market.json", import.meta.url);
const GEO_URL = new URL("../../data/neighbourhoods.geojson", import.meta.url);

let cache;
function load(ctx) {
  cache ??= (async () => {
    try {
      const [m, g] = await Promise.all([fetch(REAL_URL), fetch(GEO_URL)]);
      if (m.ok && g.ok) {
        const [market, geo] = await Promise.all([m.json(), g.json()]);
        if (market.meta && market.areas && geo.features) return { market, geo };
      }
    } catch { /* no real files: use the sample one */ }
    return { mock: await ctx.loadJSON("market.json").catch(() => null) };
  })();
  return cache;
}

// ---- projection: degrees -> SVG units (1 unit ~ 0.001 degree of latitude) ----
const COS = Math.cos((34 * Math.PI) / 180);
const px = (lon) => (lon + 119) * COS * 1000;
const py = (lat) => (34.9 - lat) * 1000;
const box = (lon0, lon1, lat0, lat1) => [px(lon0), py(lat1), px(lon1) - px(lon0), py(lat0) - py(lat1)];
const VIEWS = {
  core: { label: "Central LA", vb: box(-118.70, -118.02, 33.72, 34.31) },
  county: { label: "All of LA County", vb: box(-118.95, -117.64, 33.30, 34.83) },
};

const pct = (s) => (s == null ? "—" : `${Math.round(s * 100)}%`);
const signed = (v) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(Math.round(v))}%`);
const num = (n) => Number(n).toLocaleString("en-US");

function styleFor(types) {
  const light = types.map((t, i) => `--mm-c${i}: ${t.color};`).join(" ");
  const dark = types.map((t, i) => `--mm-c${i}: ${t.color_dark};`).join(" ");
  return `<style>
  .mm { ${light} }
  :root[data-theme="dark"] .mm { ${dark} }
  @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .mm { ${dark} } }
  ${types.map((_, i) => `.mm .t${i} { fill: var(--mm-c${i}); } .mm .sw.t${i} { background: var(--mm-c${i}); }`).join("\n  ")}
  .mm-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px; margin-bottom: 20px; }
  .mm-card h2 { font-size: 20px; margin-bottom: 4px; }
  .mm-card > p { margin: 0 0 14px; color: var(--ink-soft); font-size: 15px; max-width: 760px; }
  .mm-stats { display: flex; flex-wrap: wrap; gap: 10px 28px; margin: 0 0 20px; padding: 0; list-style: none; }
  .mm-stats li { font-size: 14px; color: var(--ink-soft); }
  .mm-stats b { display: block; font: 700 22px var(--font-display); color: var(--ink); }
  .mm-main { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 20px; align-items: start; }
  @media (max-width: 900px) { .mm-main { grid-template-columns: minmax(0, 1fr); } }
  .mm-tools { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
  .mm-tools .seg { display: inline-flex; border: 1px solid var(--line); border-radius: 999px; overflow: hidden; }
  .mm-tools .seg button { border: 0; background: var(--surface); color: var(--ink-soft); font: 14px var(--font-text); padding: 6px 12px; cursor: pointer; }
  .mm-tools .seg button[aria-pressed="true"] { background: var(--accent-soft); color: var(--ink); font-weight: 600; }
  .mm-tools label { display: inline-flex; gap: 6px; align-items: center; font-size: 14px; color: var(--ink-soft); margin-left: auto; }
  .mm-mapwrap { position: relative; aspect-ratio: 0.96; background: var(--bg); border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
  .mm-mapwrap svg { width: 100%; height: 100%; display: block; touch-action: manipulation; }
  .mm path.area { stroke: var(--surface); stroke-width: 0.7; vector-effect: non-scaling-stroke; cursor: pointer; transition: opacity .15s; }
  .mm path.area.low { fill-opacity: .5; }
  .mm path.area.nodata { fill: url(#mm-hatch); }
  .mm path.area.dim { opacity: .16; }
  .mm .cityline { fill: none; stroke: var(--ink); stroke-width: 1.4; vector-effect: non-scaling-stroke; pointer-events: none; }
  .mm .outline { fill: none; stroke: var(--ink); vector-effect: non-scaling-stroke; pointer-events: none; }
  .mm .outline.sel { stroke-width: 2.6; } .mm .outline.hov { stroke-width: 1.6; }
  .mm-tip { position: absolute; pointer-events: none; background: var(--surface); color: var(--ink); border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); padding: 6px 10px; font-size: 13px; line-height: 1.35; max-width: 240px; display: none; z-index: 2; }
  .mm-tip b { display: block; font-size: 14px; }
  .mm-legend { display: flex; flex-wrap: wrap; gap: 6px 8px; margin-top: 12px; }
  .mm-legend button { display: inline-flex; align-items: center; gap: 7px; border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 999px; padding: 5px 11px 5px 8px; font: 13.5px var(--font-text); cursor: pointer; }
  .mm-legend button[aria-pressed="true"] { border-color: var(--ink); box-shadow: inset 0 0 0 1px var(--ink); }
  .mm-legend button small { color: var(--muted); }
  .mm-key { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; font-size: 13px; color: var(--muted); }
  .mm-key span { display: inline-flex; align-items: center; gap: 6px; }
  .mm .sw { display: inline-block; width: 12px; height: 12px; border-radius: 3px; flex: none; }
  .mm .sw.faded { background: var(--mm-c3); opacity: .5; }
  .mm .sw.hatch { background: repeating-linear-gradient(45deg, var(--bg-alt) 0 3px, var(--line) 3px 4.5px); border: 1px solid var(--line); }
  .mm .sw.line { height: 2px; border-radius: 1px; background: var(--ink); width: 16px; }
  .mm-pick { display: flex; gap: 8px; align-items: center; font-size: 14px; color: var(--ink-soft); margin-bottom: 14px; }
  .mm-pick select { flex: 1; min-width: 0; font: inherit; color: var(--ink); background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 7px 8px; }
  .mm-detail .eyebrow { margin: 0; font-size: 13px; color: var(--muted); }
  .mm-detail h3 { font: 700 24px var(--font-display); margin: 2px 0 8px; color: var(--ink); }
  .mm-type { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 0 0 6px; font-weight: 600; }
  .mm-badge { font-size: 12px; font-weight: 500; color: var(--ink-soft); background: var(--bg-alt); border-radius: 999px; padding: 2px 8px; }
  .mm-detail .blurb { margin: 0 0 14px; color: var(--ink-soft); font-size: 14.5px; }
  .mm-detail .mm-stats { margin-bottom: 14px; gap: 8px 22px; }
  .mm-detail .mm-stats b { font-size: 19px; }
  .mm-row { display: grid; grid-template-columns: 128px 1fr 44px; gap: 10px; align-items: center; font-size: 14px; padding: 3px 0; }
  .mm-row .val { text-align: right; color: var(--ink); font-variant-numeric: tabular-nums; }
  .mm-track { position: relative; height: 10px; background: var(--bg-alt); border-radius: 5px; }
  .mm-track i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 5px; background: var(--accent); }
  .mm-track .avg { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--ink); border-radius: 1px; }
  .mm-note { font-size: 13px; color: var(--muted); margin: 10px 0 0; max-width: 760px; }
  .mm-types { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
  .mm-type-card { border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; background: var(--surface); }
  .mm-type-card h3 { display: flex; align-items: center; gap: 8px; font-size: 16px; margin: 0 0 6px; font-family: var(--font-text); }
  .mm-type-card p { margin: 0 0 10px; font-size: 14px; color: var(--ink-soft); }
  .mm-type-card dl { display: grid; grid-template-columns: 1fr auto; gap: 2px 10px; margin: 0 0 10px; font-size: 13.5px; }
  .mm-type-card dt { color: var(--muted); } .mm-type-card dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
  .mm-ex { display: flex; flex-wrap: wrap; gap: 6px; }
  .mm-ex button { border: 1px solid var(--line); background: var(--bg); color: var(--ink); border-radius: 999px; padding: 3px 10px; font: 13px var(--font-text); cursor: pointer; }
  .mm-ex button:hover, .mm-legend button:hover { border-color: var(--accent); }
  .mm-tag { display: inline-block; font-size: 12px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--warm); background: var(--warm-soft); border-radius: 999px; padding: 2px 9px; margin-left: 8px; vertical-align: 3px; }
  .mm-rd { width: 100%; max-width: 640px; height: auto; display: block; margin: 4px 0 6px; }
  .mm-rd text { fill: var(--muted); font: 12px var(--font-text); }
  .mm-rd .axis { stroke: var(--line); } .mm-rd .zero { stroke: var(--ink); stroke-width: 1.5; }
  .mm-rd .donut { fill: var(--bg-alt); } .mm-rd .ci { stroke: var(--accent); stroke-width: 1.5; }
  .mm-rd circle { fill: var(--accent); stroke: var(--surface); stroke-width: 2; }
  .mm-rd .lab { fill: var(--ink-soft); font-size: 12.5px; }
  .mm details summary { cursor: pointer; font-weight: 600; color: var(--ink); }
  .mm table button { border: 0; background: none; color: var(--accent); font: inherit; padding: 0; cursor: pointer; text-align: left; }
  .mm table td.num { text-align: right; font-variant-numeric: tabular-nums; }
  @media (max-width: 560px) { .mm-row { grid-template-columns: 104px 1fr 40px; } .mm-tools label { margin-left: 0; } }
</style>`;
}

function buildPaths(geo) {
  const out = [];
  for (const f of geo.features) {
    let d = "", x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, area = 0;
    for (const poly of f.geometry.coordinates) {
      poly.forEach((ring, k) => {
        let s = "";
        ring.forEach(([lon, lat], i) => {
          const x = px(lon), y = py(lat);
          if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
          s += `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`;
          if (k === 0 && i) { const [plon, plat] = ring[i - 1]; area += (px(plon) * y - x * py(plat)); }
        });
        d += s + "Z";
      });
    }
    out.push({ name: f.properties.neighbourhood, d, bbox: [x0, y0, x1, y1], area: Math.abs(area) });
  }
  return out.sort((a, b) => b.area - a.area);     // big areas first, so enclaves sit on top
}

function rdChart(cl, esc) {
  const W = 620, H = 220, L = 46, R = 12, T = 14, B = 34;
  const x = (km) => L + ((km + 3) / 6) * (W - L - R);
  const y = (s) => T + (1 - s) * (H - T - B);
  const ticksY = [0, 0.25, 0.5, 0.75, 1].map((s) =>
    `<line class="axis" x1="${L}" x2="${W - R}" y1="${y(s)}" y2="${y(s)}"/><text x="${L - 8}" y="${y(s) + 4}" text-anchor="end">${s * 100}%</text>`).join("");
  const ticksX = [-3, -2, -1, 0, 1, 2, 3].map((k) => `<text x="${x(k)}" y="${H - 14}" text-anchor="middle">${k > 0 ? "+" : ""}${k} km</text>`).join("");
  const pts = cl.bins.map((b) => {
    const where = b.km < 0 ? `${Math.abs(b.km).toFixed(2)} km inside the City` : `${b.km.toFixed(2)} km outside`;
    return `<line class="ci" x1="${x(b.km)}" x2="${x(b.km)}" y1="${y(b.lo)}" y2="${y(b.hi)}"/>
      <circle cx="${x(b.km)}" cy="${y(b.short)}" r="5"><title>${esc(where)}: ${pct(b.short)} short stays (${num(b.n)} listings)</title></circle>`;
  }).join("");
  const dn = cl.donut_km;
  return `<svg class="mm-rd" viewBox="0 0 ${W} ${H}" role="img" aria-label="Share of listings that are short stays by distance to the City of LA line: about ${pct(cl.short_share_city)} inside and ${pct(cl.short_share_other_cities)} or more outside, with a jump at the line.">
    ${ticksY}<rect class="donut" x="${x(-dn)}" y="${T}" width="${x(dn) - x(-dn)}" height="${H - T - B}"/>
    <line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${T}" y2="${H - B}"/>${ticksX}
    <text class="lab" x="${x(-1.5)}" y="${y(0.62)}" text-anchor="middle">Inside the City of LA</text>
    <text class="lab" x="${x(1.5)}" y="${y(0.45)}" text-anchor="middle">Other cities &amp; county areas</text>
    ${pts}</svg>`;
}

function renderReal(el, ctx, { market, geo }) {
  const { esc, fmtPrice } = ctx;
  const { meta, areas } = market;
  const types = meta.types;
  const tIndex = Object.fromEntries(types.map((t, i) => [t.name, i]));
  const avg = meta.la_average;
  const cl = meta.city_line;
  const ev = meta.evaluation;
  const paths = buildPaths(geo);
  const byName = Object.fromEntries(paths.map((p) => [p.name, p]));
  const names = Object.keys(areas).filter((n) => byName[n]).sort((a, b) => a.localeCompare(b));

  let selected = ctx.params().get("area");
  if (!areas[selected]) selected = "Santa Monica";
  let view = "core", focus = null;

  const cls = (n) => {
    const a = areas[n];
    if (!a.market_type) return "area nodata";
    return `area t${tIndex[a.market_type]}${a.confidence === "low" ? " low" : ""}`;
  };
  const cityLine = cl.boundary.map((line) => "M" + line.map(([lon, lat]) => `${px(lon).toFixed(1)} ${py(lat).toFixed(1)}`).join("L")).join("");
  const typedListings = types.reduce((s, t) => s + t.n_listings, 0);

  el.innerHTML = `${styleFor(types)}<div class="mm">
    <div class="view-head"><div>
      <h1>What each part of LA is like</h1>
      <p>Neighbourhoods grouped into five market types by price, kind of stay, hosts, pools and beach access. Based on ${num(Object.values(areas).reduce((s, a) => s + a.n_listings, 0))} listings in the ${esc(meta.snapshot.slice(0, 7))} snapshot.</p>
    </div></div>
    <ul class="mm-stats">
      <li><b>5</b>market types</li>
      <li><b>${meta.n_areas_typed}</b>areas with 30+ listings (${pct(meta.share_listings_typed)} of listings)</li>
      <li><b>${ev.ours.stability.toFixed(2)}</b>stability when listings are resampled (ARI, 1 = identical)</li>
      <li><b>${pct(cl.short_share_city)} vs. ${pct(cl.short_share_other_cities)}</b>short stays: City of LA vs. other cities</li>
    </ul>
    <div class="mm-main">
      <section class="mm-card" aria-label="Map">
        <div class="mm-tools">
          <div class="seg" role="group" aria-label="Map extent">${Object.entries(VIEWS).map(([k, v]) =>
            `<button type="button" data-view="${k}" aria-pressed="${k === view}">${esc(v.label)}</button>`).join("")}</div>
          <label><input type="checkbox" id="mm-line" checked> City of LA boundary</label>
        </div>
        <div class="mm-mapwrap">
          <svg id="mm-svg" viewBox="${VIEWS[view].vb.join(" ")}" preserveAspectRatio="xMidYMid meet" role="img"
               aria-label="Map of LA neighbourhoods coloured by market type. Use the area list next to the map to explore by keyboard.">
            <defs><pattern id="mm-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="8" height="8" style="fill: var(--bg-alt)"/><line x1="0" y1="0" x2="0" y2="8" style="stroke: var(--line); stroke-width: 3"/></pattern></defs>
            <g id="mm-areas">${paths.map((p) => `<path class="${cls(p.name)}" data-name="${esc(p.name)}" d="${p.d}"/>`).join("")}</g>
            <path class="cityline" id="mm-cityline" d="${cityLine}"/>
            <path class="outline hov" id="mm-hov" d=""/><path class="outline sel" id="mm-sel" d=""/>
          </svg>
          <div class="mm-tip" id="mm-tip" role="status" aria-live="polite"></div>
        </div>
        <div class="mm-legend" role="group" aria-label="Highlight a market type">${types.map((t, i) =>
          `<button type="button" data-type="${esc(t.name)}" aria-pressed="false"><i class="sw t${i}"></i>${esc(t.name)} <small>${t.n_areas}</small></button>`).join("")}</div>
        <div class="mm-key">
          <span><i class="sw faded"></i>Faded: 10–29 listings, nearest type</span>
          <span><i class="sw hatch"></i>Fewer than 10 listings: not enough data</span>
          <span><i class="sw line"></i>City of LA boundary</span>
        </div>
      </section>
      <section class="mm-card mm-detail" aria-live="polite">
        <label class="mm-pick">Area <select id="mm-area">${names.map((n) =>
          `<option value="${esc(n)}"${n === selected ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
        <div id="mm-detail"></div>
      </section>
    </div>

    <section class="mm-card">
      <h2>The five market types</h2>
      <p>Each type is a group of neighbourhoods with similar listings. Numbers are medians across the type's areas; prices are Sep 2026 nightly quotes for short stays.</p>
      <div class="mm-types">${types.map((t, i) => `<article class="mm-type-card">
        <h3><i class="sw t${i}"></i>${esc(t.name)}</h3>
        <p>${esc(t.blurb)}</p>
        <dl><dt>Areas · listings</dt><dd>${t.n_areas} · ${num(t.n_listings)}</dd>
          <dt>Median short-stay quote</dt><dd>${fmtPrice(t.median_price)}</dd>
          <dt>Vs. similar LA listings</dt><dd>${signed(t.price_vs_la)}</dd>
          <dt>Short stays</dt><dd>${pct(t.short_stay_share)}</dd>
          <dt>Pool · beach access</dt><dd>${pct(t.pool_share)} · ${pct(t.beach_share)}</dd>
          <dt>Professional hosts</dt><dd>${pct(t.pro_host_share)}</dd></dl>
        <div class="mm-ex">${t.examples.map((x) => `<button type="button" data-area="${esc(x)}">${esc(x)}</button>`).join("")}</div>
      </article>`).join("")}</div>
      <p class="mm-note">How reliable: re-running on resampled listings gives the same types (ARI ${ev.ours.stability.toFixed(2)}, 95% range ${ev.ours.stability_ci[0].toFixed(2)}–${ev.ours.stability_ci[1].toFixed(2)}; K-means on raw features: ${ev.baseline.stability.toFixed(2)}), and the Mar and Jun 2026 snapshots give nearly the same map (ARI ${ev.ours.quarter_ari[0].toFixed(2)} and ${ev.ours.quarter_ari[1].toFixed(2)}). Types are a summary: neighbourhoods form a continuum, so areas near the edge of a type can look like the next one.</p>
    </section>

    <section class="mm-card">
      <h2>Why the map splits at the City of LA line <span class="mm-tag">Inference</span></h2>
      <p>Inside the City of LA, ${pct(cl.short_share_city)} of listings take short stays (under 30 nights); in other cities it is ${pct(cl.short_share_other_cities)}, and in unincorporated county areas ${pct(cl.short_share_unincorporated)}. Comparing listings just either side of the line, the short-stay share jumps by <b>${Math.round(cl.jump * 100)} points</b> [${Math.round(cl.jump_ci[0] * 100)}, ${Math.round(cl.jump_ci[1] * 100)}], while the share of entire homes barely moves (${Math.round(cl.entire_jump * 100)} points [${Math.round(cl.entire_jump_ci[0] * 100)}, ${Math.round(cl.entire_jump_ci[1] * 100)}]). Fake lines drawn 1.5–2 km away show no jump.</p>
      ${rdChart(cl, esc)}
      <p class="mm-note">Each dot is a 250 m band of listings (95% intervals); the shaded strip is left out because listing locations are moved by up to 150 m. ${pct(cl.hsr_share_city)} of City of LA short stays show a City home-sharing registration number, which the City requires for stays under 30 nights. This fits the idea that the City's rules push hosts toward monthly rentals, but it is an association, not proof.</p>
    </section>

    <section class="mm-card">
      <details><summary>All areas as a table</summary>
        <div class="table-wrap" style="margin-top:12px"><table>
          <thead><tr><th>Area</th><th>Market type</th><th class="num">Listings</th><th class="num">Median quote</th><th class="num">Short stays</th><th>Region</th></tr></thead>
          <tbody>${Object.entries(areas).filter(([, a]) => a.n_listings > 0).sort((a, b) => b[1].n_listings - a[1].n_listings).map(([n, a]) => `<tr>
            <td><button type="button" data-area="${esc(n)}">${esc(n)}</button></td>
            <td>${a.market_type ? esc(a.market_type) + (a.confidence === "low" ? ' <span class="muted">(low confidence)</span>' : "") : '<span class="muted">Not enough data</span>'}</td>
            <td class="num">${num(a.n_listings)}</td><td class="num">${a.median_price ? fmtPrice(a.median_price) : "—"}</td>
            <td class="num">${pct(a.short_stay_share)}</td><td>${esc(a.region || "—")}</td></tr>`).join("")}</tbody>
        </table></div>
      </details>
      <p class="mm-note">${meta.notes.map(esc).join(" ")} Types cover ${num(typedListings)} listings in ${meta.n_areas_typed} areas, plus ${meta.n_areas_low} smaller areas marked low confidence.</p>
    </section>
  </div>`;

  const svg = el.querySelector("#mm-svg");
  const tip = el.querySelector("#mm-tip");
  const hov = el.querySelector("#mm-hov");
  const sel = el.querySelector("#mm-sel");
  const detailEl = el.querySelector("#mm-detail");
  const select = el.querySelector("#mm-area");

  function bar(label, v, a) {
    if (v == null) return "";
    return `<div class="mm-row"><span>${label}</span>
      <span class="mm-track" title="LA average ${pct(a)}"><i style="width:${(v * 100).toFixed(1)}%"></i><b class="avg" style="left:calc(${(a * 100).toFixed(1)}% - 1px)"></b></span>
      <span class="val">${pct(v)}</span></div>`;
  }

  function detailHtml(n) {
    const a = areas[n];
    const where = [a.group, a.region].filter(Boolean).map(esc).join(" · ");
    if (!a.market_type) {
      return `<p class="eyebrow">${where}</p><h3>${esc(n)}</h3>
        <p class="blurb">${a.n_listings ? `Not enough data: only ${a.n_listings} listing${a.n_listings === 1 ? "" : "s"} in Sep 2026. An area needs at least ${meta.min_assign} to be described.` : "No listings here in Sep 2026."}</p>`;
    }
    const t = types[tIndex[a.market_type]];
    return `<p class="eyebrow">${where}</p><h3>${esc(n)}</h3>
      <p class="mm-type"><i class="sw t${tIndex[a.market_type]}"></i>${esc(a.market_type)}${a.confidence === "low"
        ? `<span class="mm-badge">Low confidence: ${a.n_listings} listings, nearest type</span>` : ""}</p>
      <p class="blurb">${esc(t.blurb)}</p>
      <ul class="mm-stats">
        <li><b>${num(a.n_listings)}</b>listings</li>
        <li><b>${a.median_price ? fmtPrice(a.median_price) : "—"}</b>median short-stay quote${a.median_price ? "" : " (too few)"}</li>
        <li><b>${signed(a.price_vs_la)}</b>vs. similar LA listings</li>
        <li><b>${a.rating ? a.rating.toFixed(2) : "—"}</b>median rating</li>
      </ul>
      ${bar("Short stays", a.short_stay_share, avg.short_stay_share)}
      ${bar("Entire homes", a.entire_home_share, avg.entire_home_share)}
      ${bar("Private rooms", a.private_room_share, avg.private_room_share)}
      ${bar("Pro hosts (10+)", a.pro_host_share, avg.pro_host_share)}
      ${bar("Pool", a.pool_share, avg.pool_share)}
      ${bar("Beach access", a.beach_share, avg.beach_share)}
      <p class="mm-note">Dark tick = LA average. "Vs. similar LA listings" compares listings of the same room type, size and stay length.${a.hsr_share_short != null && a.short_stay_share > 0
        ? ` ${pct(a.hsr_share_short)} of short stays here show a City of LA registration number.` : ""}</p>`;
  }

  function setView(v) {
    view = v;
    svg.setAttribute("viewBox", VIEWS[v].vb.join(" "));
    for (const b of el.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", String(b.dataset.view === v));
  }

  function select_(n, { scroll = false } = {}) {
    if (!areas[n]) return;
    selected = n;
    sel.setAttribute("d", byName[n]?.d || "");
    detailEl.innerHTML = detailHtml(n);
    select.value = n;
    ctx.setParam("area", n);
    const [x0, y0, x1, y1] = byName[n]?.bbox || [];
    const [vx, vy, vw, vh] = VIEWS.core.vb;
    if (view === "core" && (x1 < vx || x0 > vx + vw || y1 < vy || y0 > vy + vh)) setView("county");
    if (scroll) svg.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function setFocus(type) {
    focus = focus === type ? null : type;
    for (const b of el.querySelectorAll("[data-type]")) b.setAttribute("aria-pressed", String(b.dataset.type === focus));
    for (const p of svg.querySelectorAll("path.area")) {
      p.classList.toggle("dim", focus != null && areas[p.dataset.name]?.market_type !== focus);
    }
  }

  svg.addEventListener("pointermove", (e) => {
    const n = e.target.dataset?.name;
    if (!n) { hov.setAttribute("d", ""); tip.style.display = "none"; return; }
    const a = areas[n];
    hov.setAttribute("d", byName[n].d);
    tip.innerHTML = `<b>${esc(n)}</b>${a.market_type ? esc(a.market_type) + (a.confidence === "low" ? " (low confidence)" : "") : "Not enough data"} · ${num(a.n_listings)} listings`;
    const r = svg.parentElement.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    tip.style.display = "block";
    tip.style.left = `${Math.min(x + 14, r.width - tip.offsetWidth - 6)}px`;
    tip.style.top = `${y + 16 + tip.offsetHeight > r.height ? y - tip.offsetHeight - 10 : y + 16}px`;
  });
  svg.addEventListener("pointerleave", () => { hov.setAttribute("d", ""); tip.style.display = "none"; });
  svg.addEventListener("click", (e) => { const n = e.target.dataset?.name; if (n) select_(n); });
  select.addEventListener("change", () => select_(select.value));
  el.querySelector("#mm-line").addEventListener("change", (e) => {
    el.querySelector("#mm-cityline").style.display = e.target.checked ? "" : "none";
  });
  el.addEventListener("click", (e) => {
    const v = e.target.closest("[data-view]"); if (v) return setView(v.dataset.view);
    const t = e.target.closest("[data-type]"); if (t) return setFocus(t.dataset.type);
    const a = e.target.closest("button[data-area]"); if (a) return select_(a.dataset.area, { scroll: true });
  });
  select_(selected);
}

// Sample data only (no exported files yet): a plain table.
function renderMock(el, ctx, market) {
  const { esc, fmtPrice } = ctx;
  const rows = Object.entries(market || {}).sort((a, b) => b[1].n_listings - a[1].n_listings);
  el.innerHTML = `
    <div class="view-head"><div>
      <h1>What each part of LA is like</h1>
      <p>Neighbourhoods grouped by price, kind of stay and how common short stays are. Sample data: the exported map files were not found.</p>
    </div></div>
    <div class="table-wrap"><table>
      <thead><tr><th>Area</th><th>Market type</th><th>Median</th><th>Short stays</th></tr></thead>
      <tbody>${rows.map(([name, m]) => `<tr><td>${esc(name)}</td>
        <td>${m.n_listings < 10 ? `<span class="muted">Not enough data</span>` : esc(m.market_type)}</td>
        <td>${fmtPrice(m.median_price)}</td><td>${pct(m.short_stay_share)}</td></tr>`).join("")}</tbody>
    </table></div>`;
}

export default {
  id: "map",
  label: "Market map",

  async render(el, ctx) {
    const data = await load(ctx);
    if (data.market) return renderReal(el, ctx, data);
    return renderMock(el, ctx, data.mock);
  },

  async detail(l, ctx) {
    const data = await load(ctx);
    const { esc, fmtPrice } = ctx;
    if (data.market) {
      const a = data.market.areas[l.neighbourhood];
      if (!a) return null;
      if (!a.market_type) return `<p><b>${esc(l.neighbourhood)}</b>: not enough listings to describe this area.</p>`;
      return `<p><b>${esc(l.neighbourhood)}</b> is a <b>${esc(a.market_type)}</b> area${a.confidence === "low" ? " (low confidence)" : ""}.
        ${a.median_price ? `Median short-stay quote ${fmtPrice(a.median_price)} / night (Sep 2026); ` : ""}${pct(a.short_stay_share)} of listings take short stays.</p>`;
    }
    const m = data.mock?.[l.neighbourhood];
    if (!m) return null;
    return `<p><b>${esc(l.neighbourhood)}</b>: ${esc(m.market_type)}. Median ${fmtPrice(m.median_price)} / night,
      ${pct(m.short_stay_share)} of listings are short stays.</p>`;
  },
};
