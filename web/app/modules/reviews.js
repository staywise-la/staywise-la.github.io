// Module 4: review insights (negative sentences only).
// Reads reviews.json:
//   { "listings": { "<listing_id>": { n_reviews_used, cons: [{ topic, share, example }] } },
//     "areas":    { "<neighbourhood>": { "<topic>": share, ... } } }
// PLACEHOLDER: sample complaints. Never include reviewer names.
export default {
  id: "reviews",
  label: "Review insights",

  async render(el, ctx) {
    const { esc } = ctx;
    const data = await ctx.loadJSON("reviews.json");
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
  },

  async detail(l, ctx) {
    const r = (await ctx.loadJSON("reviews.json")).listings[l.id];
    if (!r || !r.cons?.length) return `<p class="muted">No recurring complaints found.</p>`;
    return `<ul>${r.cons.map((c) =>
      `<li><b>${ctx.esc(c.topic)}</b> (${Math.round(c.share * 100)}% of reviews): “${ctx.esc(c.example)}”</li>`).join("")}</ul>
      <p class="muted" style="margin-top:8px;font-size:13px">Based on ${r.n_reviews_used} reviews.</p>`;
  },
};
