// Writes photo_cases.json: inputs for the menu and receipt photo rules,
// with what the site's own code (website/photo.js) returns for each. The
// app's Dart port (food_deals/lib/walk_in/photo_rules.dart) is tested
// against the same file (food_deals/test/photo_rules_test.dart), so a
// photo is matched, checked and saved the same way on both.
//
//   node scrapers/tests/fixtures/make_photo_cases.js          # rewrite
//   node scrapers/tests/fixtures/make_photo_cases.js --check  # CI: photo.js still agrees
//
// Like make_walk_in_cases.js, outputs are small JSON "views" both
// languages can produce. A case's menu defaults to MENU below.
'use strict';

const fs = require('fs');
const path = require('path');

const DIR = __dirname;
const ROOT = path.resolve(DIR, '..', '..', '..');
require(path.join(ROOT, 'website', 'photo.js'));
const P = globalThis.EatryPhoto;
const OUT = path.join(DIR, 'photo_cases.json');
const NOW = 1797768000000; // 2026-12-20T12:00:00Z

// test_photo.py's menu: get_top_items rows, with item ids.
const MENU = [
  { item_id: '1', title: 'McChicken', price: 3.29, regular_price: 3.29, protein_g: 14, calories: 400, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '2', title: '10 Piece Chicken McNuggets', price: 5.49, regular_price: 5.49, protein_g: 23, calories: 410, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '3', title: 'Quarter Pounder with Cheese', price: 6.79, regular_price: 6.79, protein_g: 30, calories: 520, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '4', title: 'Double Quarter Pounder with Cheese', price: 8.49, regular_price: 8.49, protein_g: 48, calories: 740, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '5', title: 'McCafé Latte', price: 3.89, regular_price: 3.89, protein_g: 9, calories: 190, price_observed_at: '2026-08-01T00:00:00Z' },
];
// Two items that fold to the same tokens, and Chick-fil-A's sub-brand.
const TWINS = [
  { item_id: '11', title: 'Hash Browns', price: 2.19, regular_price: 2.19, protein_g: 2, calories: 290, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '12', title: 'Hash Brown', price: 1.79, regular_price: 1.79, protein_g: 1, calories: 140, price_observed_at: '2026-08-01T00:00:00Z' },
  { item_id: '13', title: 'Chick-fil-A® Nuggets', price: 5.65, regular_price: 5.65, protein_g: 27, calories: 250, price_observed_at: '2026-08-01T00:00:00Z' },
];

const menuOf = (a) => (a.menu === 'twins' ? TWINS : MENU);

// matchLines, then the user's taps: "Yes" confirms a fuzzy match, "No"
// drops it (here.js's data-confirm / data-reject).
function tapped(a) {
  const ms = P.matchLines(a.lines, menuOf(a), a.brand || 'mcdonald_s');
  (a.confirm || []).forEach((i) => { ms[i].confirmed = true; });
  (a.reject || []).forEach((i) => { ms[i].item = null; ms[i].method = null; });
  return ms;
}
// here.js's expectedPrice: the national price scaled to this store.
const expectedFn = (a) => (a.factor == null ? null : (it) => (it.regular_price || it.price) * a.factor);

const VIEWS = {
  fold: (a) => a.texts.map(P.fold),
  tokens: (a) => a.names.map((n) => P.matchTokens(n, a.brand)),
  unitPrice: (a) => a.lines.map(P.unitPrice),
  match: (a) => tapped(a).map((m) => [m.line.name, m.item ? m.item.title : null, m.method, m.price]),
  receipt: (a) => P.receiptCheck(a.receipt),
  priceCheck: (a) => a.pairs.map((p) => P.priceCheck(p[0], p[1])),
  photoItems: (a) => P.photoItems(tapped(a), expectedFn(a), NOW)
    .map((i) => [i.title, i.price, i.price_observed_at, !!i.from_photo]),
  submission: (a) => P.submission({
    kind: a.kind || 'menu', brandSlug: a.brand || 'mcdonald_s', matches: tapped(a),
    expected: expectedFn(a), place: a.place, area: a.area, observedOn: a.observedOn,
    receiptOk: a.receiptOk, clientId: a.clientId,
  }),
  storePrices: (a) => P.applyStorePrices(menuOf(a), a.rows)
    .map((i) => [i.title, i.price, !!i.store_price, i.store_price ? i.price_observed_at.slice(0, 10) : null]),
};

// ---- the cases ----
const line = (name, price, menuName) => ({ name, menu_name: menuName || null, price });
const PHOTO_LINES = [
  line('McChicken', 3.79),
  line('Latte', 39.0),                          // misread
  line('Quarter Pounder Cheese Deluxe', 7.29),  // fuzzy
  line('McChicken', 3.89),                      // second size / duplicate
  line('Hot Fudge Sundae', 3.0),                // not on our menu
];

const CASES = [
  ['fold: marks, accents, punctuation', 'fold', { texts: ['McChicken®', 'Café Mocha', 'Jalapeño Popper Bites', 'Chick-fil-A™ Sauce', '  Big—Mac  ', 'CRÈME BRÛLÉE', null] }],
  ['tokens: sizes, connectives, plurals, noise', 'tokens', { brand: 'mcdonald_s', names: [
    'Sausage, Egg & Cheese Bagel', 'Café Mocha (Large)', 'Latte (Small)', 'McCafé Latte',
    'Chicken McNugget 10 pc', '10 Piece Chicken McNuggets', 'The Big One of the Day', 'Fries (Extra Large)',
    'Sweet Tea (Kids)', 'Glass Bottles', 'Hash Browns', 'Bus', '',
  ] }],
  ['tokens: Chick-fil-A drops its own name', 'tokens', { brand: 'chick_fil_a', names: ['Chick-fil-A® Nuggets', 'Chick-fil-A Chicken Sandwich', 'Nuggets 8 ct'] }],
  ['tokens: no brand keeps everything', 'tokens', { brand: 'wendy_s', names: ['McCafé Latte', 'Chick-fil-A® Nuggets'] }],

  ['unit price: price, unit, line total over qty', 'unitPrice', { lines: [
    { price: 3.789 }, { unit_price: 2.5, price: 9 }, { qty: 2, line_total: 7.58 }, { qty: 3, line_total: 10 },
    { qty: 0, line_total: 4.2 }, { line_total: -1 }, { price: 0 }, {},
  ] }],

  ['match: the model\u2019s menu name wins when it is ours', 'match', { lines: [line('DBL QTR PDR CHS', 8.99, 'Double Quarter Pounder with Cheese')] }],
  ['match: a menu name not on our menu is ignored', 'match', { lines: [line('Zzz', 6.0, 'Big Mac')] }],
  ['match: menu name compared folded', 'match', { lines: [line('LATTE', 4.19, 'mccafe latte')] }],
  ['match: exact tokens with plural and piece noise', 'match', { lines: [line('Chicken McNugget 10 pc', 5.99)] }],
  ['match: sub-brand label ignored', 'match', { lines: [line('Latte', 4.19)] }],
  ['match: close is fuzzy', 'match', { lines: [line('Quarter Pounder Cheese Deluxe', 7.29)] }],
  ['match: no clear winner is unmatched', 'match', { lines: [line('Quarter Pounder Cheese Bacon Deluxe', 7.0)] }],
  ['match: receipt price is per unit', 'match', { lines: [{ name: 'McChicken', menu_name: null, qty: 2, unit_price: null, line_total: 7.58 }] }],
  ['match: twins are ambiguous', 'match', { menu: 'twins', lines: [line('Hash Brown', 2.29), line('HASH BROWNS', 2.29, 'Hash Browns')] }],
  ['match: Chick-fil-A nuggets', 'match', { menu: 'twins', brand: 'chick_fil_a', lines: [line('Nuggets', 5.95), line('8 pc Nuggets', 5.95), line('Chick-fil-A Nuggets', 5.95)] }],
  ['match: empty and unreadable lines', 'match', { lines: [line('', 3), line('®', null), line('Discount', -1)] }],
  ['match: a rejected fuzzy line is unmatched', 'match', { lines: PHOTO_LINES, reject: [2] }],

  ['receipt: lines that add up', 'receipt', { receipt: { subtotal: 11.37, items: [
    { name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58 }, { name: 'B', qty: 1, unit_price: 3.79, line_total: null }] } }],
  ['receipt: a misread price breaks the sum', 'receipt', { receipt: { subtotal: 11.37, items: [
    { name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58 }, { name: 'B', qty: 1, unit_price: 8.79, line_total: 8.79 }] } }],
  ['receipt: discounts count', 'receipt', { receipt: { subtotal: 6.58, items: [
    { name: 'A', qty: 2, unit_price: 3.79, line_total: 7.58 }, { name: 'APP DEAL', qty: 1, unit_price: null, line_total: -1.0 }] } }],
  ['receipt: within five cents', 'receipt', { receipt: { subtotal: 10.0, items: [
    { name: 'A', qty: 1, unit_price: 4.98, line_total: 4.98 }, { name: 'B', qty: 3, unit_price: 1.69, line_total: null }] } }],
  ['receipt: no subtotal, no check', 'receipt', { receipt: { subtotal: null, items: [{ name: 'A', line_total: 3 }] } }],
  ['receipt: no lines, no check', 'receipt', { receipt: { subtotal: 5, items: [] } }],

  ['price check: ratios', 'priceCheck', { pairs: [[3.79, 3.29], [39, 3.89], [1.97, 3.29], [1.98, 3.3], [6.6, 3.3], [6.61, 3.3], [5, null], [5, 0], [0, 3], [null, 3], [-2, null]] }],

  ['photo items: believable matched prices only', 'photoItems', { lines: PHOTO_LINES, factor: 1 }],
  ['photo items: a fuzzy line needs a yes', 'photoItems', { lines: PHOTO_LINES, factor: 1, confirm: [2] }],
  ['photo items: no expectation keeps every price', 'photoItems', { lines: PHOTO_LINES, factor: null, confirm: [2] }],
  ['photo items: scaled expectation', 'photoItems', { lines: [line('Latte', 6.5), line('McChicken', 1.9)], factor: 1.8 }],
  ['photo items: ambiguous lines never rank', 'photoItems', { menu: 'twins', lines: [line('Hash Brown', 2.29)], factor: 1 }],

  ['submission: only good lines, with the store', 'submission', {
    lines: PHOTO_LINES, factor: 1, place: { key: 'node:42', address: '1 Main St' }, area: { state: 'IN' }, clientId: 'abc' }],
  ['submission: confirmed fuzzy line is sent', 'submission', {
    lines: PHOTO_LINES, factor: 1.1, confirm: [2], kind: 'receipt', observedOn: '2026-12-19', receiptOk: false,
    place: { key: 'way:7', address: null }, clientId: 'xyz' }],
  ['submission: no place or area', 'submission', { lines: [line('McChicken', 3.5)], factor: null, receiptOk: true }],
  ['submission: long names are cut', 'submission', { lines: [line('McChicken ' + 'x'.repeat(150), 3.5, 'McChicken')], factor: 1 }],
  ['submission: nothing to send is null', 'submission', { lines: [line('Hot Fudge Sundae', 3)], factor: 1 }],
  ['submission: ambiguous lines are not sent', 'submission', { menu: 'twins', lines: [line('Hash Brown', 2.29)], factor: 1 }],

  ['store prices replace ours', 'storePrices', { rows: [{ menu_item_id: '2', price: 6.19, observed_on: '2026-12-18', kind: 'receipt' }] }],
  ['store prices: numbers as strings, ids as numbers', 'storePrices', { rows: [{ menu_item_id: 3, price: '7.09', observed_on: '2026-11-30', kind: 'menu' }] }],
  ['store prices: rows without ids change nothing', 'storePrices', { rows: [{ menu_item_id: null, price: 9, observed_on: '2026-12-18' }] }],
  ['store prices: none', 'storePrices', { rows: [] }],
];

const cases = CASES.map(([name, view, args]) => ({ name, view, args, expect: VIEWS[view](args) }));
const text = JSON.stringify({ now: NOW, menus: { default: MENU, twins: TWINS }, cases }, null, 1) + '\n';

if (process.argv.includes('--check')) {
  const old = fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8') : '';
  if (old !== text) {
    console.error('photo_cases.json is out of date with website/photo.js: run node ' + path.relative(ROOT, __filename));
    process.exit(1);
  }
  console.log(cases.length + ' photo cases still match photo.js');
} else {
  fs.writeFileSync(OUT, text);
  console.log('wrote ' + cases.length + ' cases to ' + path.relative(ROOT, OUT));
}
