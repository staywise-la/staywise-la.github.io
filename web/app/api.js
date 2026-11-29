// Calls to the optional backend (Cloudflare Worker). The site works without it.
// Keep API keys in the Worker, never in this repo or in browser code.
import { API_BASE } from "./config.js";

export const connected = () => Boolean(API_BASE);

async function post(path, body) {
  if (!API_BASE) return { ok: false, reason: "not_connected" };
  try {
    const r = await fetch(API_BASE + path, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) return { ok: false, reason: `http_${r.status}` };
    return { ok: true, ...(await r.json()) };
  } catch (err) {
    return { ok: false, reason: "network", error: String(err) };
  }
}

// Option B search: server-side embedding + Vectorize.
// Response: { results: [{ listing_id, score, why }], parsed: { ... }, ms }
export const search = (query, filters = {}) => post("/api/search", { query, filters });

// RAG answer grounded in retrieved listings and review sentences.
// Request:  { question, listing_ids?: [string], filters?: {...} }
// Response: { answer, citations: [{ n, listing_id, review_id?, snippet }], ms }
// The answer marks sources inline as [1], [2]... matching citations[].n
export const ask = (question, opts = {}) =>
  post("/api/ask", { question, listing_ids: opts.listingIds ?? [], filters: opts.filters ?? {} });
