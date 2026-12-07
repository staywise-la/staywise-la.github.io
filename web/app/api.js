// Calls to the search backend (AWS Lambda, see deploy/lambda/). The site works without it.
// Never put API keys in this repo or in browser code.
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

// Integrated search v30 (deploy/lambda/handler_v30.py). The query text alone is enough:
// the backend parses area, price, guests and must-haves from it. HTTP 429 = busy.
// Response: { ok, version, status, message, original_messages, hard_filters, parsed, counts,
//             results: [listing + conditions], needs_verification: [same], elapsed_seconds }
export const search = (query, filters = {}) => post("/api/search", { query, filters });

// NOT BUILT YET: no backend serves /api/ask, so this returns { ok: false } for now.
// Planned RAG answer grounded in retrieved listings and review sentences.
// Request:  { question, listing_ids?: [string], filters?: {...} }
// Response: { answer, citations: [{ n, listing_id, review_id?, snippet }], ms }
// The answer marks sources inline as [1], [2]... matching citations[].n
export const ask = (question, opts = {}) =>
  post("/api/ask", { question, listing_ids: opts.listingIds ?? [], filters: opts.filters ?? {} });
