// One place to switch data sources and the backend.
//
// DATA_DIR: folder the app reads JSON from.
//   "../data/mock/"  made-up sample data, safe to commit (current default)
//   "../data/"       real precomputed files exported by the Python pipeline
export const DATA_DIR = "../data/mock/";

// True while DATA_DIR points at mock data. Shows the "made-up sample data" banner.
export const USE_MOCK = DATA_DIR.includes("/mock/");

// Base URL of the search backend (POST /api/search). No trailing slash.
// Empty string = no backend; features that need it show a "not connected" note.
// v30: Lambda function staywise-search-v30, deployed by .github/workflows/lambda-v30.yml.
// The first search after an idle period can take about a minute (cold start).
// To roll back to v6 (staywise-search, lambda.yml), swap the two lines below.
// search.js reads both formats, so nothing else needs to change.
export const API_BASE = "https://cuwpzybe5xsqs6nx32oie2ireu0sieve.lambda-url.us-east-2.on.aws";
// export const API_BASE = "https://fnoyrcoorpg4fj6th7ln2dcv5y0fhpof.lambda-url.us-east-2.on.aws"; // v6
