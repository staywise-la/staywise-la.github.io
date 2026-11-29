// Module 3: market map.
// Reads market.json: { "<neighbourhood>": { market_type, median_price, short_stay_share, n_listings } }
// PLACEHOLDER: shows the static dot map and a table. The map owner replaces this
// with an interactive map (e.g. Leaflet or MapLibre + data/neighbourhoods.geojson)
// coloured by cluster.
const MIN_LISTINGS = 20;   // below this, label "not enough data"

export default {
  id: "map",
  label: "Market map",

  async render(el, ctx) {
    const { esc, fmtPrice } = ctx;
    const market = await ctx.loadJSON("market.json");
    const rows = Object.entries(market).sort((a, b) => b[1].n_listings - a[1].n_listings);
    el.innerHTML = `
      <div class="view-head"><div>
        <h1>What each part of LA is like</h1>
        <p>Neighbourhoods grouped by price, kind of stay and how common short stays are.</p>
      </div></div>
      <div class="two-col">
        <figure class="card" style="margin:0;padding:14px">
          <img src="../assets/img/la-listings-dots.webp" alt="Dot map of short-stay listings across Los Angeles County, coloured by nightly price." width="705" height="676" style="width:100%;height:auto;display:block">
          <figcaption class="muted" style="font-size:13px;margin-top:6px">Static preview. Interactive cluster map coming.</figcaption>
        </figure>
        <div class="table-wrap"><table>
          <thead><tr><th>Area</th><th>Market type</th><th>Median</th><th>Short stays</th></tr></thead>
          <tbody>${rows.map(([name, m]) => `<tr>
            <td>${esc(name)}</td>
            <td>${m.n_listings < MIN_LISTINGS ? `<span class="muted">Not enough data</span>` : esc(m.market_type)}</td>
            <td>${fmtPrice(m.median_price)}</td>
            <td>${Math.round(m.short_stay_share * 100)}%</td></tr>`).join("")}</tbody>
        </table></div>
      </div>`;
    ctx.placeholder(el, { owner: "Map owner", note: "Market types are sample labels." });
  },

  async detail(l, ctx) {
    const m = (await ctx.loadJSON("market.json"))[l.neighbourhood];
    if (!m) return null;
    return `<p><b>${ctx.esc(l.neighbourhood)}</b>: ${ctx.esc(m.market_type)}. Median ${ctx.fmtPrice(m.median_price)} / night,
      ${Math.round(m.short_stay_share * 100)}% of listings are short stays.</p>`;
  },
};
