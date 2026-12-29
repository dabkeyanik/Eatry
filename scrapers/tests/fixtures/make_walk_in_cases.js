// Writes walk_in_cases.json: inputs for the walk-in rules, with what the
// site's own code (website/here.js) returns for each. The app's Dart port
// (food_deals/lib/walk_in/walk_in_rules.dart) is tested against the same
// file (food_deals/test/walk_in_rules_test.dart), so the site and the app
// can't quietly disagree.
//
//   node scrapers/tests/fixtures/make_walk_in_cases.js          # rewrite
//   node scrapers/tests/fixtures/make_walk_in_cases.js --check  # CI: here.js still agrees
//
// Outputs are "views": small JSON shapes both languages can produce, not
// the objects themselves. Items given as "@mcdonalds" are the McDonald's
// fixture; "@price_index" is the price-index fixture.
'use strict';

const fs = require('fs');
const path = require('path');

const DIR = __dirname;
const ROOT = path.resolve(DIR, '..', '..', '..');
require(path.join(ROOT, 'website', 'here.js'));
const B = globalThis.EatryBasket;
const OUT = path.join(DIR, 'walk_in_cases.json');
const NOW = 1797768000000; // 2026-12-20T12:00:00Z

const FIXTURES = {
  '@mcdonalds': JSON.parse(fs.readFileSync(path.join(DIR, 'here_mcdonalds_items.json'), 'utf8')),
  '@price_index': JSON.parse(fs.readFileSync(path.join(DIR, 'here_price_index.json'), 'utf8')),
};
const resolve = (v) => (typeof v === 'string' && FIXTURES[v] ? FIXTURES[v] : v);
const iso = (v) => (v == null ? null : new Date(v).toISOString());
const withDates = (items, date) => resolve(items).map((it) => Object.assign({}, it, { price_observed_at: date }));

// ---- views: what a case's output looks like ----
const VIEWS = {
  basket: (a) => {
    const b = B.buildBasket(resolve(a.items), Object.assign({ now: NOW }, a.opts));
    return {
      picks: b.picks.map((p) => [p.item.title, p.price, p.isDeal]),
      total: b.total, protein: b.protein, calories: b.calories, split: b.split,
    };
  },
  detect: (a) => {
    const r = B.detectPlace(a.places, a.accuracy);
    const list = r.place ? [r.place] : r.options || [];
    return { kind: r.kind, slugs: list.map((p) => p.slug) };
  },
  places: (a) => B.placesFromRows(a.rows, a.brands)
    .map((p) => [p.slug, p.distance, p.address, p.key, p.airport]),
  menuPrice: (a) => a.prices.map(B.menuPrice),
  factorFrom: (a) => B.factorFrom(
    a.title ? resolve(a.items).find((i) => i.title === a.title) : a.item, a.actual),
  adjust: (a) => {
    let adj = a.adj;
    if (adj && adj.factorFromTitle) {
      const it = resolve(a.items).find((i) => i.title === adj.factorFromTitle);
      adj = Object.assign({}, adj, { factor: B.factorFrom(it, adj.actual) });
      delete adj.factorFromTitle; delete adj.actual;
    }
    return B.adjustItems(resolve(a.items), adj)
      .filter((i) => a.titles.indexOf(i.title) >= 0)
      .map((i) => [i.title, i.price, i.regular_price, !!i.price_is_deal, !!i.price_estimated, iso(i.price_observed_at)]);
  },
  areaFromRows: (a) => B.areaFromRows(a.rows),
  localLevel: (a) => B.localLevel(resolve(a.index), a.brand, a.area),
  rankArea: (a) => {
    const r = B.rankArea(a.items, Object.assign({ index: resolve(a.opts.index) }, a.opts, { index: resolve(a.opts.index) }));
    const levels = {};
    Object.keys(r.levels).sort().forEach((k) => { levels[k] = r.levels[k] ? r.levels[k].factor : null; });
    return { rows: r.rows.map((x) => [x.item.title, x.item.price, x.place.distance]), total: r.total, split: r.split, levels };
  },
  stale: (a) => {
    const items = a.items;
    const newest = B.newestPrice(items);
    return { newest: iso(newest), stale: items.map((it) => B.isStale(it, NOW, newest)) };
  },
  goals: (a) => Object.keys(B.GOALS).map((g) => [g, B.GOALS[g].show(a.item, a.price)]),
};

// ---- the cases ----
const MCD = '@mcdonalds';
const AREA_ITEMS = [
  { brand_slug: 'wendy_s', title: 'Grilled Chicken Wrap', price: 4.0, regular_price: 4.0, protein_g: 20, calories: 300, category: 'Wraps', price_observed_at: '2026-12-01T00:00:00Z' },
  { brand_slug: 'wendy_s', title: 'Breakfast Baconator', price: 6.0, regular_price: 6.0, protein_g: 30, calories: 730, category: 'Breakfast', price_observed_at: '2026-12-01T00:00:00Z' },
  { brand_slug: 'subway', title: 'Turkey Sub', price: 4.0, regular_price: 4.0, protein_g: 20, calories: 300, category: 'Subs', price_observed_at: '2026-12-01T00:00:00Z' },
  { brand_slug: 'subway', title: 'Veggie Delite', price: 5.0, regular_price: 5.0, protein_g: 9, calories: 230, category: 'Subs', price_observed_at: '2026-12-01T00:00:00Z' },
  { brand_slug: 'kfc', title: 'Far Away Bucket', price: 1.0, regular_price: 1.0, protein_g: 50, calories: 500, category: 'Chicken', price_observed_at: '2026-12-01T00:00:00Z' },
];
const AREA_PLACES = [
  { slug: 'wendy_s', name: "Wendy's", distance: 900 },
  { slug: 'wendy_s', name: "Wendy's", distance: 300 },
  { slug: 'subway', name: 'Subway', distance: 500 },
];
const AREA_INDEX = { states: { IN: { wendy_s: 125 } }, cities: {} };
const AREA = { city: 'West Lafayette', state: 'IN', stateName: 'Indiana' };
const BRANDS3 = [
  { slug: 'taco_bell', name: 'Taco Bell', qids: ['Q752941'] },
  { slug: 'kfc', name: 'KFC', qids: ['Q524757'] },
  { slug: 'mcdonald_s', name: "McDonald's", qids: ['Q38076'] },
];

const CASES = [];
const add = (name, view, args) => CASES.push({ name, view, args });

[
  ['lunch, protein, $10', { goal: 'protein', budget: 10, daypart: 'main', brandSlug: 'mcdonald_s' }],
  ['breakfast, protein, $10', { goal: 'protein', budget: 10, daypart: 'breakfast', brandSlug: 'mcdonald_s' }],
  ['lunch, calories, $15', { goal: 'calories', budget: 15, daypart: 'main', brandSlug: 'mcdonald_s' }],
  ['lunch, lean, $5', { goal: 'lean', budget: 5, daypart: 'main', brandSlug: 'mcdonald_s' }],
  ['lunch, lean per dollar, $10', { goal: 'leanvalue', budget: 10, daypart: 'main', brandSlug: 'mcdonald_s' }],
  ['breakfast, calories, $20', { goal: 'calories', budget: 20, daypart: 'breakfast', brandSlug: 'mcdonald_s' }],
  ['a $1 budget fits nothing', { goal: 'protein', budget: 1, daypart: 'main', brandSlug: 'mcdonald_s' }],
  ['all-day breakfast chain ignores the daypart', { goal: 'protein', budget: 10, daypart: 'breakfast', brandSlug: 'jack_in_the_box' }],
].forEach(([name, opts]) => add('basket: ' + name, 'basket', { items: MCD, opts }));
add('basket: a chain priced months ago still gets an order', 'basket',
  { items: withDates(MCD, '2026-08-28T12:00:00Z'), opts: { goal: 'protein', budget: 10, daypart: 'main', brandSlug: 'mcdonald_s' } });
add('basket: prices over a year old never enter', 'basket',
  { items: withDates(MCD, '2025-11-01T12:00:00Z'), opts: { goal: 'protein', budget: 10, daypart: 'main', brandSlug: 'mcdonald_s' } });

const mcdPlace = { slug: 'mcdonald_s', distance: 40 };
add('detect: clearly in one', 'detect', { places: [mcdPlace, { slug: 'wendy_s', distance: 200 }], accuracy: 20 });
add('detect: two too close to call', 'detect', { places: [mcdPlace, { slug: 'wendy_s', distance: 70 }], accuracy: 20 });
add('detect: location too vague', 'detect', { places: [mcdPlace], accuracy: 400 });
add('detect: unknown accuracy still decides', 'detect', { places: [mcdPlace], accuracy: null });
add('detect: 130 m is near but not clearly inside', 'detect', { places: [{ slug: 'kfc', distance: 130 }], accuracy: 10 });
add('detect: nothing within 250 m', 'detect', { places: [{ slug: 'kfc', distance: 900 }, { slug: 'subway', distance: 1200 }], accuracy: 10 });
add('detect: no places', 'detect', { places: [], accuracy: 10 });

add('places: one nearest store per chain, combo stores count twice', 'places', {
  brands: BRANDS3,
  rows: [
    { qids: 'Q38076', street: '124 East State Street', city: 'West Lafayette', distance_m: 300 },
    { qids: 'Q38076', street: '1 Far Rd', city: 'X', distance_m: 900 },
    { qids: 'Q752941;Q524757', street: '', city: null, name: 'Taco Bell / KFC', distance_m: 40 },
    { qids: 'Q999', distance_m: 1 },
  ],
});
add('places: airport and store id come through', 'places', {
  brands: [{ slug: 'mcdonald_s', name: "McDonald's", qids: ['Q38076'] }],
  rows: [{ osm_type: 'N', osm_id: 42, qids: 'Q38076', street: '', city: null, name: "McDonald's", distance_m: 30, airport: 'San Diego International Airport' }],
});

add('menu price: nearest dime, less a cent', 'menuPrice', { prices: [3.32, 3.16, 1.65, 8.04, 0.04, 5, 2.988, 12.345, 4.95] });

add('factor: implausible price refused', 'factorFrom', { item: { price: 5, regular_price: 5 }, actual: 50 });
add('factor: not a number refused', 'factorFrom', { item: { price: 5, regular_price: 5 }, actual: 'abc' });
add('factor: 30% over', 'factorFrom', { item: { price: 5, regular_price: 5 }, actual: 6.5 });
add('factor: typed as text', 'factorFrom', { item: { price: 5, regular_price: 5 }, actual: ' 6.5 ' });
add('factor: no regular price uses the price', 'factorFrom', { item: { price: 4, regular_price: null }, actual: 5 });
add('factor: from an airport Egg McMuffin', 'factorFrom', { items: MCD, title: 'Egg McMuffin', actual: 8.49 });

const SOME = ['McDouble', 'Cheeseburger', 'Egg McMuffin', 'Sausage, Egg & Cheese McGriddles'];
add('adjust: airport store, no deals', 'adjust', { items: MCD, titles: SOME, adj: { factorFromTitle: 'Egg McMuffin', actual: 8.49, noDeals: true, at: NOW } });
add('adjust: store that takes deals keeps deal prices', 'adjust', { items: MCD, titles: SOME, adj: { factor: 1.2, noDeals: false, at: 1 } });
add('adjust: no deals at national prices', 'adjust', { items: MCD, titles: SOME, adj: { factor: 1, noDeals: true } });
add('adjust: city level, no date', 'adjust', { items: MCD, titles: SOME, adj: { factor: 1.07 } });

add('area: city and state', 'areaFromRows', { rows: [{ lvl: '8', name: 'San Diego', iso: null }, { lvl: '4', name: 'California', iso: 'US-CA' }] });
add('area: New York City', 'areaFromRows', { rows: [{ lvl: '4', name: 'New York', iso: 'US-NY' }, { lvl: '5', name: 'City of New York', iso: null }] });
add('area: state only', 'areaFromRows', { rows: [{ lvl: '4', name: 'Nevada', iso: 'US-NV' }] });
add('area: outside the US', 'areaFromRows', { rows: [{ lvl: '4', name: 'Ontario', iso: 'CA-ON' }] });
add('area: nothing', 'areaFromRows', { rows: [] });

const IDX = '@price_index';
add('level: city', 'localLevel', { index: IDX, brand: 'mcdonald_s', area: { city: 'San Diego', state: 'CA' } });
add('level: "City of New York" is New York', 'localLevel', { index: IDX, brand: 'mcdonald_s', area: { city: 'City of New York', state: 'NY' } });
add('level: unknown city falls back to the state', 'localLevel', { index: IDX, brand: 'mcdonald_s', area: { city: 'Nowhere', state: 'CA', stateName: 'California' } });
add('level: chain not covered', 'localLevel', { index: IDX, brand: 'subway', area: { city: 'San Diego', state: 'CA' } });
add('level: no area', 'localLevel', { index: IDX, brand: 'mcdonald_s', area: null });

const areaOpts = (o) => Object.assign({ goal: 'protein', places: AREA_PLACES, index: AREA_INDEX, area: AREA, daypart: 'main' }, o);
add('rank area: each chain scaled by its own level', 'rankArea', { items: AREA_ITEMS, opts: areaOpts({}) });
add('rank area: breakfast hours', 'rankArea', { items: AREA_ITEMS, opts: areaOpts({ daypart: 'breakfast' }) });
add('rank area: calories, top 2', 'rankArea', { items: AREA_ITEMS, opts: areaOpts({ goal: 'calories', limit: 2 }) });
add('rank area: lean per dollar, no local levels', 'rankArea', { items: AREA_ITEMS, opts: areaOpts({ goal: 'leanvalue', index: null }) });

add('stale: relative to the chain\'s newest price, photos aside', 'stale', {
  items: [
    { price_observed_at: '2026-08-28T12:00:00Z' },
    { price_observed_at: '2026-06-01T12:00:00Z' },
    { price_observed_at: '2026-12-19T00:00:00Z', store_price: true },
    {},
  ],
});
add('stale: over a year old', 'stale', { items: [{ price_observed_at: '2025-11-01T12:00:00Z' }] });

add('goals: how each score is shown', 'goals', { item: { protein_g: 22, calories: 400 }, price: 3.99 });

// ---- write or check ----
const cases = CASES.map((c) => Object.assign({}, c, { expect: VIEWS[c.view](c.args) }));
const doc = {
  about: 'Walk-in rule cases. Expected values come from website/here.js; regenerate with make_walk_in_cases.js.',
  now: NOW,
  cases,
};
const text = JSON.stringify(doc, null, 1) + '\n';
if (process.argv.includes('--check')) {
  const have = fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8') : '';
  if (have !== text) {
    process.stderr.write('walk_in_cases.json is out of date with website/here.js: rerun make_walk_in_cases.js\n');
    process.exit(1);
  }
} else {
  fs.writeFileSync(OUT, text);
  process.stdout.write('wrote ' + cases.length + ' cases\n');
}
