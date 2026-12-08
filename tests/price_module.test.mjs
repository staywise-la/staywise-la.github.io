import test from 'node:test';
import assert from 'node:assert/strict';

// price.js fetches the real price.json; serve a small stand-in instead.
const RANGES = {
  '111': {low: 100, mid: 150, high: 200, comps: [], good_deal: false, pct_vs_similar: -5},
  '222': {low: 50, mid: 80, high: 120, comps: [], good_deal: true, pct_vs_similar: -30},
  'mock-1': {low: 1, mid: 2, high: 3, comps: []},
};
globalThis.fetch = async () => ({ok: true, json: async () => RANGES});
const { default: price } = await import('../web/app/modules/price.js');

const ESC = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
const listing = (id, extra = {}) => ({id, name: `Stay ${id}`, neighbourhood: 'Venice', price: 140, min_nights: 2, ...extra});
const makeCtx = (lastSearch) => ({
  esc: (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]),
  fmtPrice: (n) => `$${n}`, loadJSON: async () => ({}), lastSearch,
  byId: new Map([['111', listing('111')], ['222', listing('222')], ['333', listing('333', {min_nights: 30})],
                 ['mock-1', listing('mock-1', {name: 'Made-up sample'})]]),
});
const render = async (ctx) => { const el = {innerHTML: ''}; await price.render(el, ctx); return el.innerHTML; };

test('before any search: no table and no sample listings, only example searches', async () => {
  const html = await render(makeCtx(null));
  assert.ok(html.includes('Search for a stay first'));
  assert.ok(!html.includes('<table') && !html.includes('Made-up sample'));
  assert.ok(html.includes('#search'));
});

test('after a search: only the short stays from that search, not everything seen before', async () => {
  const html = await render(makeCtx({query: 'dog <b>', ids: ['222', '333']}));
  assert.ok(html.includes('Stay 222'));
  assert.ok(!html.includes('Stay 111'), 'listings from earlier searches are not shown');
  assert.ok(!html.includes('Stay 333'), 'monthly stays are left out');
  assert.ok(!html.includes('Made-up sample'));
  assert.ok(html.includes('dog &lt;b&gt;'), 'the query is escaped');
});

test('a search with no priced short stays, or no results, explains why', async () => {
  assert.ok((await render(makeCtx({query: 'monthly', ids: ['333']}))).includes('None of the 1 listings'));
  assert.ok((await render(makeCtx({query: 'nothing', ids: []}))).includes('returned no listings'));
});
