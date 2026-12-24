// Runs website/here.js's UI against a minimal fake browser and prints the
// rendered text of the store screen. Used by test_here_basket.py: it
// catches errors in the screen code that the pure-function tests can't.
//   node here_smoke.js <here.js> <items.json> <price-index.json> <scenario>
const fs = require('fs');
const [hereJs, itemsPath, indexPath, scenario] = process.argv.slice(2);
const items = JSON.parse(fs.readFileSync(itemsPath, 'utf8'))
  .map((it, i) => Object.assign({ item_id: String(i + 1) }, it));
const index = JSON.parse(fs.readFileSync(indexPath, 'utf8'));

const app = { innerHTML: '', focus() {}, addEventListener() {} };
const brands = [{ slug: 'mcdonald_s', name: "McDonald's", url_slug: 'mcdonalds', qids: ['Q38076'] }];
const store = {};
globalThis.document = {
  getElementById: (id) => (id === 'here-app' ? app : id === 'here-brands' ? { textContent: JSON.stringify(brands) } : null),
};
globalThis.window = globalThis;
globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); } };
globalThis.history = { replaceState() {} };
globalThis.location = { href: 'https://example.test/here/', pathname: '/here/', search: '' };
const json = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
globalThis.fetch = (url, opts) => {
  url = String(url);
  if (url.includes('/rest/v1/rpc/get_top_items')) {
    const b = JSON.parse(opts.body);
    return json(b.p_offset ? [] : items);
  }
  if (url.includes('/rest/v1/rpc/get_store_prices')) {
    // 'seen': two prices photographed at this store, a breakfast item and a
    // burger, so one of them is on the list whatever the time of day.
    return json(scenario === 'seen' ? [0, 6].map((i) => ({ menu_item_id: items[i].item_id, price: 1.99, observed_on: '2026-12-18', kind: 'receipt' })) : []);
  }
  if (url.includes('/rest/v1/rpc/get_price_accuracy')) return json({ n: 12, median_error: 0.043, within_10pct: 0.9 });
  if (url.endsWith('/here/price-index.json')) return json(index);
  if (url.includes('postpass')) {
    const sql = new URLSearchParams(opts.body).get('data');
    if (sql.includes("'boundary' = 'administrative'")) {
      return json({ result: [{ lvl: '8', name: 'San Diego', iso: null }, { lvl: '4', name: 'California', iso: 'US-CA' }] });
    }
    return json({ result: [{ osm_type: 'N', osm_id: 1, qids: 'Q38076', name: "McDonald's", street: '', city: null,
      distance_m: 5, airport: scenario === 'airport' ? 'San Diego International Airport' : null }] });
  }
  return Promise.reject(new Error('unexpected fetch ' + url));
};
// Node 21+ has a read-only built-in `navigator`; replace it outright.
Object.defineProperty(globalThis, 'navigator', {
  configurable: true,
  value: { geolocation: { getCurrentPosition: (ok) => ok({ coords: { latitude: 32.73, longitude: -117.19, accuracy: 10 } }) } },
});

require(require('path').join(require('path').dirname(hereJs), 'photo.js'));
require(hereJs);
setTimeout(() => {
  const text = app.innerHTML.replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'").replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ');
  process.stdout.write(text);
}, 300);
