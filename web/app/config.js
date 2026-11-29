// One place to switch data sources and the backend.
//
// DATA_DIR: folder the app reads JSON from.
//   "../data/mock/"  made-up sample data, safe to commit (current default)
//   "../data/"       real precomputed files exported by the Python pipeline
export const DATA_DIR = "../data/mock/";

// True while DATA_DIR points at mock data. Shows the "made-up sample data" banner.
export const USE_MOCK = DATA_DIR.includes("/mock/");

// Base URL of the Cloudflare Worker (Option B search, and RAG answers later).
// Empty string = no backend; features that need it show a "not connected" note.
// Example: "https://staywise-api.<account>.workers.dev"
export const API_BASE = "";
