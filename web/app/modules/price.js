// Module 2: fair-price check.
// Reads price.json: { "<listing_id>": { low, mid, high, comps: [listing_id...] } }
// PLACEHOLDER: the sample ranges are made up. The price owner exports real
// model output (e.g. 10th/50th/90th percentile) to data/price.json.
const verdict = (p, r) => {
  if (p == null || !r) return null;
  if (p < r.low) return { cls: "good", text: "Below fair range" };
  if (p > r.high) return { cls: "warn", text: "Above fair range" };
  return { cls: "neutral", text: "Within fair range" };
};

export default {
  id: "price",
  label: "Fair price",

  async render(el, ctx) {
    const { esc, fmtPrice } = ctx;
    const ranges = await ctx.loadJSON("price.json");
    const rows = ctx.listings
      .filter((l) => l.min_nights < 30 && ranges[l.id])
      .map((l) => ({ l, r: ranges[l.id], v: verdict(l.price, ranges[l.id]) }));
    el.innerHTML = `
      <div class="view-head"><div>
        <h1>Is this price fair?</h1>
        <p>Each short stay is compared with similar places nearby. Monthly rentals (30+ nights) are left out because their quotes are not nightly prices.</p>
      </div></div>
      <div class="table-wrap"><table>
        <thead><tr><th>Listing</th><th>Area</th><th>Quote / night</th><th>Fair range</th><th>Verdict</th></tr></thead>
        <tbody>${rows.map(({ l, r, v }) => `
          <tr data-listing="${esc(l.id)}" style="cursor:pointer">
            <td>${esc(l.name)}</td><td>${esc(l.neighbourhood)}</td><td>${fmtPrice(l.price)}</td>
            <td>${fmtPrice(r.low)}–${fmtPrice(r.high)}</td>
            <td>${v ? `<span class="badge ${v.cls}">${v.text}</span>` : "—"}</td>
          </tr>`).join("")}</tbody>
      </table></div>`;
    ctx.placeholder(el, { owner: "Price owner", note: "Ranges are sample values." });
  },

  async detail(l, ctx) {
    const { fmtPrice, esc } = ctx;
    if (l.min_nights >= 30) return `<p class="muted">Monthly rental: no nightly price check.</p>`;
    const r = (await ctx.loadJSON("price.json"))[l.id];
    if (!r || l.price == null) return `<p class="muted">Not enough data for a price check.</p>`;
    const lo = Math.min(r.low, l.price) * 0.85, hi = Math.max(r.high, l.price) * 1.1;
    const pos = (x) => `${((x - lo) / (hi - lo)) * 100}%`;
    const v = verdict(l.price, r);
    const comps = (r.comps ?? []).map((id) => ctx.byId.get(id)).filter(Boolean);
    return `
      <p><span class="badge ${v.cls}">${v.text}</span></p>
      <div class="range" aria-hidden="true">
        <div class="fair" style="left:${pos(r.low)};width:calc(${pos(r.high)} - ${pos(r.low)})"></div>
        <div class="me" style="left:${pos(l.price)}"></div>
      </div>
      <div class="range-labels"><span>Fair ${fmtPrice(r.low)}–${fmtPrice(r.high)}</span><span>This stay ${fmtPrice(l.price)}</span></div>
      ${comps.length ? `<p style="margin-top:12px">Similar stays: ${comps.map((c) =>
        `${esc(c.name)} (${fmtPrice(c.price)})`).join("; ")}</p>` : ""}`;
  },
};
