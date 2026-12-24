// Menu and receipt photos (/here/): the pure part.
//
// A photo goes to the read-photo edge function, which asks a vision model
// for a list of {name, price} lines. Everything after that is here, with no
// DOM access, so scrapers/tests/test_photo.py can run it under Node:
// matching lines to our menu, checking the numbers add up, and turning the
// result into items the walk-in page can rank and prices it can submit.
//
// The matcher is a port of scrapers/foodeals/nutrition/linker.token_set
// (plus ffn.py's plural folding and noise words); test_photo.py checks the
// two agree on the same names.
(function (root) {
  'use strict';

  // linker.SUB_BRAND_TOKENS: labels a chain repeats on some names only.
  var SUB_BRAND = {
    mcdonald_s: ['mccafe'],
    chick_fil_a: ['chick', 'fil', 'a'],
  };
  var CONNECTIVES = ['and', 'the', 'a', 'an', 'of'];
  // ffn._PAGE_NOISE: "5 pc", "with" add nothing a receipt can be held to.
  var NOISE = ['with', 'piece', 'pieces', 'pc', 'pcs'];
  var SIZE_RE = /\(\s*(?:extra\s+)?(?:small|medium|large|regular|kids?|snack)\b[^)]*\)/gi;

  // A price this far from what we expect is a misread, not a price.
  var MIN_RATIO = 0.6;
  var MAX_RATIO = 2.0;
  var FUZZY_MIN = 0.6;
  var FUZZY_MARGIN = 0.15;

  function fold(text) {
    return String(text || '')
      .replace(/[®™©]/g, '')
      .toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  // linker.token_set
  function tokenSet(name, subBrand) {
    var drop = CONNECTIVES.concat(subBrand || []);
    var out = [];
    fold(String(name || '').replace(SIZE_RE, ' ')).split(' ').forEach(function (t) {
      if (t && drop.indexOf(t) < 0 && out.indexOf(t) < 0) out.push(t);
    });
    return out.sort();
  }

  function singular(t) {
    return t.length > 3 && /s$/.test(t) && !/ss$/.test(t) ? t.slice(0, -1) : t;
  }

  // What two names are compared on: ffn._tokens.
  function matchTokens(name, brandSlug) {
    var out = [];
    tokenSet(name, SUB_BRAND[brandSlug]).forEach(function (t) {
      if (NOISE.indexOf(t) >= 0) return;
      t = singular(t);
      if (out.indexOf(t) < 0) out.push(t);
    });
    return out.sort();
  }

  function jaccard(a, b) {
    if (!a.length || !b.length) return 0;
    var inter = a.filter(function (t) { return b.indexOf(t) >= 0; }).length;
    return inter / (a.length + b.length - inter);
  }

  // The price one unit of a line costs.
  function unitPrice(line) {
    var qty = line.qty > 0 ? line.qty : 1;
    if (line.unit_price > 0) return round2(line.unit_price);
    if (line.price > 0) return round2(line.price);
    if (line.line_total > 0) return round2(line.line_total / qty);
    return null;
  }

  function round2(n) { return Math.round(Number(n) * 100) / 100; }

  // Match each line to one of `menu` (get_top_items rows for the chain).
  // The model is shown our menu names and asked which one a line is
  // (`menu_name`), which handles receipt abbreviations; its answer is only
  // trusted if it is one of our names. Then the line's own name: same
  // tokens is "exact", a clear best overlap is "fuzzy" (shown, but not
  // submitted until the user confirms it), anything else is unmatched.
  function matchLines(lines, menu, brandSlug) {
    var keyed = menu.map(function (it) {
      return { item: it, key: matchTokens(it.title, brandSlug).join(' '), tokens: matchTokens(it.title, brandSlug) };
    });
    var byTitle = {};
    menu.forEach(function (it) { byTitle[fold(it.title)] = (byTitle[fold(it.title)] || []).concat([it]); });
    var byKey = {};
    keyed.forEach(function (k) { byKey[k.key] = (byKey[k.key] || []).concat([k.item]); });

    return lines.map(function (line) {
      var out = { line: line, price: unitPrice(line), item: null, method: null };
      var named = line.menu_name && byTitle[fold(line.menu_name)];
      if (named && named.length === 1) { out.item = named[0]; out.method = 'model'; return out; }

      var tokens = matchTokens(line.name, brandSlug);
      var exact = tokens.length ? byKey[tokens.join(' ')] : null;
      if (exact && exact.length === 1) { out.item = exact[0]; out.method = 'exact'; return out; }
      if (exact && exact.length > 1) { out.method = 'ambiguous'; return out; }

      var scored = keyed.map(function (k) { return { item: k.item, s: jaccard(tokens, k.tokens) }; })
        .sort(function (a, b) { return b.s - a.s; });
      var best = scored[0], next = scored[1];
      if (best && best.s >= FUZZY_MIN && (!next || best.s - next.s >= FUZZY_MARGIN)) {
        out.item = best.item; out.method = 'fuzzy';
      }
      return out;
    });
  }

  // Receipt arithmetic: the lines should add up to the subtotal. A model
  // that misread a price almost never misreads it into a consistent sum.
  function receiptCheck(receipt) {
    var lines = receipt.items || [];
    if (!(receipt.subtotal > 0) || !lines.length) return null;
    var sum = lines.reduce(function (s, l) {
      var qty = l.qty > 0 ? l.qty : 1;
      // Discounts come back as negative line totals and count here.
      var total = l.line_total ? l.line_total : (unitPrice(l) || 0) * qty;
      return s + total;
    }, 0);
    var diff = round2(sum - receipt.subtotal);
    return { ok: Math.abs(diff) <= 0.05, sum: round2(sum), subtotal: round2(receipt.subtotal), diff: diff };
  }

  // Is `price` believable for an item we expect to cost `expected` here?
  function priceCheck(price, expected) {
    if (!(price > 0)) return false;
    if (!(expected > 0)) return true;
    var r = price / expected;
    return r >= MIN_RATIO && r <= MAX_RATIO;
  }

  // Ranked-list items from matched lines: our nutrition, the photo's price,
  // dated now. `expected(item)` is the price we would have shown (national,
  // adjusted for the area); lines far from it are kept off the list.
  function photoItems(matches, expected, now) {
    var at = new Date(now || Date.now()).toISOString();
    var seen = {};
    var out = [];
    matches.forEach(function (m) {
      if (!m.item || !m.price || m.method === 'fuzzy' && !m.confirmed) return;
      if (!priceCheck(m.price, expected ? expected(m.item) : null)) return;
      if (m.item.item_id == null || seen[m.item.item_id]) return;
      seen[m.item.item_id] = true;
      var copy = {};
      for (var k in m.item) copy[k] = m.item[k];
      copy.price = m.price;
      copy.regular_price = m.price;
      copy.price_is_deal = false;
      copy.price_deal = null;
      copy.price_observed_at = at;
      copy.from_photo = true;
      out.push(copy);
    });
    return out;
  }

  // What submit_prices takes: matched, believable lines only.
  function submission(opts) {
    var lines = [];
    opts.matches.forEach(function (m) {
      if (!m.item || !m.price || m.method === 'ambiguous' || m.method === 'fuzzy' && !m.confirmed) return;
      var exp = opts.expected ? opts.expected(m.item) : null;
      if (!priceCheck(m.price, exp)) return;
      lines.push({
        menu_item_id: Number(m.item.item_id),
        raw_name: String(m.line.name || '').slice(0, 120),
        price: m.price,
        predicted_price: exp > 0 ? round2(exp) : null,
      });
    });
    if (!lines.length) return null;
    return {
      kind: opts.kind,
      brand_slug: opts.brandSlug,
      place_key: opts.place && opts.place.key || null,
      place_name: opts.place && opts.place.address || null,
      latitude: opts.place && opts.place.lat || null,
      longitude: opts.place && opts.place.lng || null,
      state_code: opts.area && opts.area.state || null,
      observed_on: opts.observedOn || null,
      receipt_ok: opts.receiptOk == null ? null : !!opts.receiptOk,
      client_id: opts.clientId || null,
      lines: lines,
    };
  }

  // Prices seen at this store (get_store_prices) replace ours for those
  // items, dated when they were seen; the rest are left as they are.
  function applyStorePrices(items, storePrices) {
    if (!storePrices || !storePrices.length) return items;
    var by = {};
    storePrices.forEach(function (p) { if (p.menu_item_id != null) by[String(p.menu_item_id)] = p; });
    return items.map(function (it) {
      var p = it.item_id != null && by[String(it.item_id)];
      if (!p) return it;
      var copy = {};
      for (var k in it) copy[k] = it[k];
      copy.price = Number(p.price);
      copy.regular_price = Number(p.price);
      copy.price_is_deal = false;
      copy.price_deal = null;
      // Local noon: a date, shown as that date in every time zone.
      copy.price_observed_at = p.observed_on + 'T12:00:00';
      copy.store_price = true;
      return copy;
    });
  }

  root.EatryPhoto = {
    fold: fold,
    tokenSet: tokenSet,
    matchTokens: matchTokens,
    unitPrice: unitPrice,
    matchLines: matchLines,
    receiptCheck: receiptCheck,
    priceCheck: priceCheck,
    photoItems: photoItems,
    submission: submission,
    applyStorePrices: applyStorePrices,
  };
})(typeof window !== 'undefined' ? window : globalThis);
