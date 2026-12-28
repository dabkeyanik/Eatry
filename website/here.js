// Walk-in page (/here/): which restaurant am I in, and what should I order?
//
// Plain browser JS, no build step, like the rest of website/. Talks to the
// same Supabase project as the Flutter app with the same public anon key
// (food_deals/lib/main.dart) — every public table is behind row-level
// security and get_top_items only reads.
//
// The basket logic lives in EatryBasket (top of file) with no DOM access, so
// scrapers/tests/test_here_basket.py can run it under Node.
(function (root) {
  'use strict';

  var BREAKFAST_ENDS_MIN = 10 * 60 + 30; // 10:30 local
  // A price is stale when it is over STALE_DAYS older than its chain's
  // newest price (it didn't come back in the latest update: likely off the
  // menu), or when it is over MAX_PRICE_DAYS old outright. Relative, because
  // every price of a chain shares its source's "Updated on" date: an
  // absolute 60 days would drop whole chains whenever that source is slow.
  var STALE_DAYS = 60;
  var MAX_PRICE_DAYS = 365;
  var MAX_ITEMS = 4;
  // Breakfast is served all day here, so the daypart split doesn't apply.
  var ALL_DAY_BREAKFAST = { jack_in_the_box: true };

  var GOALS = {
    protein: {
      label: 'Protein',
      // Higher is better for every score below.
      score: function (it, price) { return it.protein_g / price; },
      show: function (it, price) { return (it.protein_g / price).toFixed(1) + ' g/$'; },
    },
    calories: {
      label: 'Calories',
      score: function (it, price) { return it.calories / price; },
      show: function (it, price) { return Math.round(it.calories / price) + ' cal/$'; },
    },
    lean: {
      label: 'Lean',
      // Lower calories per gram of protein is leaner; price only gates.
      score: function (it) { return it.protein_g / it.calories; },
      show: function (it) { return (it.calories / it.protein_g).toFixed(1) + ' cal/g'; },
    },
    leanvalue: {
      label: 'Lean/$',
      // Calories per gram of protein x dollars per gram of protein, lower is
      // better: lean protein that is also cheap. Scored as the reciprocal,
      // protein^2 / (calories x price), so higher is better like the rest.
      score: function (it, price) { return (it.protein_g * it.protein_g) / (it.calories * price); },
      show: function (it, price) {
        return ((it.calories / it.protein_g) * (price / it.protein_g)).toFixed(2);
      },
    },
  };

  function priceTime(item) {
    var t = item.price_observed_at ? new Date(item.price_observed_at).getTime() : NaN;
    return isNaN(t) ? null : t;
  }

  // The newest price date among one chain's items (ms), or null. Prices
  // seen at one store (photos) don't count: they are newer than any source
  // update and would make every national price look stale.
  function newestPrice(items) {
    var newest = null;
    items.forEach(function (it) {
      if (it.store_price) return;
      var t = priceTime(it);
      if (t !== null && (newest === null || t > newest)) newest = t;
    });
    return newest;
  }

  // `newest`: the chain's newest price (newestPrice); omitted, `now`.
  function isStale(item, now, newest) {
    var t = priceTime(item);
    if (t === null) return true;
    if ((now - t) / 86400000 > MAX_PRICE_DAYS) return true;
    var ref = newest == null ? now : newest;
    return (ref - t) / 86400000 > STALE_DAYS;
  }

  function isBreakfast(item) {
    return (item.category || '').toLowerCase() === 'breakfast';
  }

  function hasBreakfastMenu(items, brandSlug) {
    if (ALL_DAY_BREAKFAST[brandSlug]) return false;
    return items.some(isBreakfast);
  }

  function defaultDaypart(date) {
    return date.getHours() * 60 + date.getMinutes() < BREAKFAST_ENDS_MIN ? 'breakfast' : 'main';
  }

  function inDaypart(item, daypart, splitApplies) {
    if (!splitApplies) return true;
    return daypart === 'breakfast' ? isBreakfast(item) : !isBreakfast(item);
  }

  function dealId(item) {
    return item.price_is_deal && item.price_deal ? String(item.price_deal.deal_id) : null;
  }

  // What this item costs given the deals already used in the basket: a deal
  // price is good for one item, after that it's the regular menu price.
  function effectivePrice(item, usedDeals) {
    var d = dealId(item);
    if (d && usedDeals[d]) return item.regular_price || null;
    return item.price;
  }

  // Greedy, like food_deals/lib/services/basket_builder.dart, with two
  // changes so the result is an order a counter will actually ring up:
  //   1. each deal prices one item; the rest of that deal's items fall back
  //      to their regular price and are re-ranked at it;
  //   2. breakfast and the main menu are never mixed.
  // Items with a stale price (isStale) are left out entirely.
  function buildBasket(items, opts) {
    var goal = GOALS[opts.goal] || GOALS.protein;
    var now = opts.now || Date.now();
    var newest = newestPrice(items);
    var split = hasBreakfastMenu(items, opts.brandSlug);
    var pool = items.filter(function (it) {
      return it.protein_g > 0 && it.calories > 0 && it.price > 0 &&
        !isStale(it, now, newest) && inDaypart(it, opts.daypart, split);
    });
    var picked = [];
    var usedDeals = {};
    var left = opts.budget;

    while (picked.length < MAX_ITEMS) {
      var best = null;
      for (var i = 0; i < pool.length; i++) {
        var it = pool[i];
        var price = effectivePrice(it, usedDeals);
        if (!price || price > left + 1e-9) continue;
        var s = goal.score(it, price);
        if (!best || s > best.score) best = { item: it, price: price, score: s, index: i };
      }
      if (!best) break;
      var d = dealId(best.item);
      picked.push({
        item: best.item,
        price: best.price,
        isDeal: !!d && !usedDeals[d],
      });
      if (d) usedDeals[d] = true;
      left -= best.price;
      pool.splice(best.index, 1);
    }

    var total = picked.reduce(function (s, p) { return s + p.price; }, 0);
    return {
      picks: picked,
      total: Math.round(total * 100) / 100,
      protein: picked.reduce(function (s, p) { return s + p.item.protein_g; }, 0),
      calories: picked.reduce(function (s, p) { return s + p.item.calories; }, 0),
      split: split,
    };
  }

  // Which chain, if any, the user is standing in. `places` is sorted by
  // distance. Rules from planning/walk-in-page-spec.html.
  function detectPlace(places, accuracyM) {
    var near = places.filter(function (p) { return p.distance <= 250; });
    if (!places.length) return { kind: 'none' };
    if (!near.length) return { kind: 'far', options: places.slice(0, 5) };
    var first = near[0];
    var second = near[1];
    var clear = first.distance <= 120 && (!second || second.distance - first.distance >= 50);
    if (clear && (accuracyM == null || accuracyM <= 150)) return { kind: 'here', place: first };
    return { kind: 'ask', options: near.slice(0, 3) };
  }

  // SQL for Postpass (Geofabrik's read-only SQL API over OpenStreetMap):
  // every store of the tracked chains within radiusM of a point, nearest
  // first. lat/lng are coerced to numbers and the IDs come from the page's
  // own embedded list, so nothing user-typed reaches the SQL text.
  function nearbySql(lat, lng, radiusM, qids) {
    lat = Number(lat); lng = Number(lng); radiusM = Number(radiusM);
    if (!isFinite(lat) || !isFinite(lng) || !isFinite(radiusM)) throw new Error('bad coordinates');
    var ids = qids.filter(function (q) { return /^Q[0-9]+$/.test(q); }).join('|');
    var dLat = radiusM / 111320;
    var dLng = radiusM / (111320 * Math.max(Math.cos(lat * Math.PI / 180), 0.01));
    var here = 'ST_SetSRID(ST_MakePoint(' + lng + ', ' + lat + '), 4326)::geography';
    return "SELECT osm_type, osm_id, tags->>'brand:wikidata' AS qids, tags->>'name' AS name, " +
      "concat_ws(' ', tags->>'addr:housenumber', tags->>'addr:street') AS street, tags->>'addr:city' AS city, " +
      'ST_Distance(ST_PointOnSurface(geom)::geography, ' + here + ') AS distance_m, ' +
      // Airport stores charge more and usually skip national deals.
      "(SELECT a.tags->>'name' FROM postpass_polygon a WHERE a.geom && p.geom " +
      "AND a.tags->>'aeroway' = 'aerodrome' AND ST_Intersects(a.geom, ST_PointOnSurface(p.geom)) LIMIT 1) AS airport " +
      'FROM postpass_pointpolygon p WHERE geom && ST_MakeEnvelope(' +
      (lng - dLng) + ', ' + (lat - dLat) + ', ' + (lng + dLng) + ', ' + (lat + dLat) + ', 4326) ' +
      "AND tags->>'amenity' IN ('fast_food', 'restaurant', 'cafe') " +
      "AND tags->>'brand:wikidata' ~ '(^|;)\\s*(" + ids + ")\\s*(;|$)' " +
      'AND ST_DWithin(ST_PointOnSurface(geom)::geography, ' + here + ', ' + radiusM + ') ' +
      'ORDER BY distance_m';
  }

  // Postpass rows -> one place per chain (its nearest store), nearest first.
  // A "Taco Bell; KFC" combo store counts for both chains.
  function placesFromRows(rows, brands) {
    var byQid = {};
    brands.forEach(function (b) { (b.qids || []).forEach(function (q) { byQid[q] = b; }); });
    var best = {};
    rows.forEach(function (row) {
      String(row.qids || '').split(';').forEach(function (q) {
        var b = byQid[q.trim()];
        if (!b) return;
        var d = Number(row.distance_m);
        if (best[b.slug] && best[b.slug].distance <= d) return;
        var address = [row.street, row.city].filter(function (x) { return x && x.trim(); }).join(', ');
        best[b.slug] = {
          slug: b.slug, name: b.name, address: address || row.name || b.name, distance: d,
          key: row.osm_type && row.osm_id != null ? row.osm_type + ':' + row.osm_id : null,
          airport: row.airport || null,
        };
      });
    });
    return Object.keys(best).map(function (k) { return best[k]; })
      .sort(function (a, b) { return a.distance - b.distance; });
  }

  // Our prices are national typical prices. A store that charges more (airports,
  // stadiums, some cities) can be corrected from one price on its menu
  // board: `adj.factor` scales every regular price, and `adj.noDeals`
  // drops national deal prices the store doesn't honor. Corrected prices
  // count as current (`adj.at`): the user just checked the store.
  // A scaled price as a menu would print it: to the nearest dime, less a
  // cent ($3.32 -> $3.29). It's an estimate either way; this one reads
  // like one, and the page marks it with "≈".
  function menuPrice(p) {
    return Math.max(0.09, Math.round((Math.round(p * 10) / 10 - 0.01) * 100) / 100);
  }

  function adjustItems(items, adj) {
    if (!adj) return items;
    var factor = adj.factor > 0 ? adj.factor : 1;
    var scale = function (p) { return factor === 1 ? p : menuPrice(p * factor); };
    return items.map(function (it) {
      var regular = it.regular_price || it.price;
      var keepDeal = it.price_is_deal && !adj.noDeals;
      var price = keepDeal ? it.price : scale(regular);
      var copy = {};
      for (var k in it) copy[k] = it[k];
      copy.price = price;
      copy.regular_price = scale(regular);
      copy.price_estimated = factor !== 1 && !keepDeal;
      copy.price_is_deal = keepDeal;
      copy.price_deal = keepDeal ? it.price_deal : null;
      if (factor !== 1 && adj.at) copy.price_observed_at = new Date(adj.at).toISOString();
      return copy;
    });
  }

  // Factor from one observed price; null if it's not a believable menu price.
  function factorFrom(item, actualPrice) {
    var base = item && (item.regular_price || item.price);
    var actual = Number(actualPrice);
    if (!base || !isFinite(actual) || actual <= 0) return null;
    var f = actual / base;
    return f >= 0.5 && f <= 3 ? Math.round(f * 1000) / 1000 : null;
  }

  // Postpass SQL for "which city and state is this point in": the
  // administrative boundaries containing it. Level 4 is the state; 8 is a
  // city or town, 5 is New York City's.
  function areaSql(lat, lng) {
    lat = Number(lat); lng = Number(lng);
    if (!isFinite(lat) || !isFinite(lng)) throw new Error('bad coordinates');
    var pt = 'ST_SetSRID(ST_MakePoint(' + lng + ', ' + lat + '), 4326)';
    return "SELECT tags->>'admin_level' AS lvl, tags->>'name' AS name, tags->>'ISO3166-2' AS iso " +
      'FROM postpass_polygon WHERE geom && ' + pt + " AND tags->>'boundary' = 'administrative' " +
      "AND tags->>'admin_level' IN ('4', '5', '8') AND ST_Intersects(geom, " + pt + ')';
  }

  function areaFromRows(rows) {
    var state = null, stateName = null, city = null, nyc = null;
    rows.forEach(function (r) {
      if (r.lvl === '4' && /^US-[A-Z]{2}$/.test(r.iso || '')) { state = r.iso.slice(3); stateName = r.name; }
      if (r.lvl === '8' && r.name) city = r.name;
      if (r.lvl === '5' && r.name) nyc = r.name;
    });
    return state ? { city: city || nyc, state: state, stateName: stateName } : null;
  }

  function cityKey(name) {
    var key = String(name || '').toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ').trim();
    ['city of ', 'town of ', 'village of '].forEach(function (p) {
      if (key.indexOf(p) === 0) key = key.slice(p.length);
    });
    return key;
  }

  // How a chain's prices compare locally (website/price_index.py): its
  // index for the city, else the state, else nothing.
  function localLevel(index, brandSlug, area) {
    if (!index || !area || !area.state) return null;
    var city = area.city && index.cities && index.cities[area.state] &&
      index.cities[area.state][cityKey(area.city)];
    if (city && city[brandSlug]) return { factor: city[brandSlug] / 100, where: area.city };
    var st = index.states && index.states[area.state];
    if (st && st[brandSlug]) return { factor: st[brandSlug] / 100, where: area.stateName || area.state };
    return null;
  }

  // Every item at every chain near a ZIP code, ranked together by one goal.
  // Each chain's prices are scaled by its own local level (city, else
  // state; national where Drive Thru Index has none), exactly as its own
  // screen would show them, so the list compares what each store charges.
  // `places`: nearby stores ({slug, distance, ...}); the nearest per chain
  // is the one a row points to.
  function rankArea(items, opts) {
    var goal = GOALS[opts.goal] || GOALS.protein;
    var near = {};
    (opts.places || []).forEach(function (p) {
      if (!near[p.slug] || p.distance < near[p.slug].distance) near[p.slug] = p;
    });
    var bySlug = {};
    items.forEach(function (it) {
      if (near[it.brand_slug]) (bySlug[it.brand_slug] = bySlug[it.brand_slug] || []).push(it);
    });
    var levels = {};
    var split = false;
    var rows = [];
    Object.keys(bySlug).forEach(function (slug) {
      var level = localLevel(opts.index, slug, opts.area);
      levels[slug] = level;
      var menu = adjustItems(bySlug[slug], level ? { factor: level.factor } : null);
      var chainSplit = hasBreakfastMenu(menu, slug);
      split = split || chainSplit;
      menu.forEach(function (it) {
        if (!(it.protein_g > 0 && it.calories > 0 && it.price > 0)) return;
        if (!inDaypart(it, opts.daypart, chainSplit)) return;
        rows.push({ item: it, place: near[slug], score: goal.score(it, it.price) });
      });
    });
    rows.sort(function (a, b) {
      return b.score - a.score || a.place.distance - b.place.distance || a.item.title.localeCompare(b.item.title);
    });
    return {
      rows: opts.limit ? rows.slice(0, opts.limit) : rows,
      total: rows.length,
      levels: levels,
      split: split,
    };
  }

  root.EatryBasket = {
    rankArea: rankArea,
    areaSql: areaSql,
    areaFromRows: areaFromRows,
    localLevel: localLevel,
    adjustItems: adjustItems,
    factorFrom: factorFrom,
    buildBasket: buildBasket,
    detectPlace: detectPlace,
    nearbySql: nearbySql,
    placesFromRows: placesFromRows,
    defaultDaypart: defaultDaypart,
    hasBreakfastMenu: hasBreakfastMenu,
    isStale: isStale,
    menuPrice: menuPrice,
    MAX_ITEMS: MAX_ITEMS,
    newestPrice: newestPrice,
    GOALS: GOALS,
  };
})(typeof window !== 'undefined' ? window : globalThis);


(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  var app = document.getElementById('here-app');
  if (!app) return;

  var B = window.EatryBasket;
  var P = window.EatryPhoto;
  var SUPABASE_URL = 'https://tyaqdgclmkiucqhgwcez.supabase.co';
  var ANON_KEY = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InR5YXFkZ2NsbWtpdWNxaGd3Y2V6Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzU5Njg2OTQsImV4cCI6MjA5MTU0NDY5NH0.PiuVOp7NBjT7wcnbOo1RW-np3hZ6wWwKvPcQHd07iZ8';
  var BRANDS = JSON.parse(document.getElementById('here-brands').textContent);
  var STALE_DAYS_TEXT = 'over two months';
  var BRAND_BY_SLUG = {};
  BRANDS.forEach(function (b) { BRAND_BY_SLUG[b.slug] = b; });
  var BUDGETS = [5, 10, 15, 20];
  var PREFS_KEY = 'eatry.here.prefs';

  var prefs = load(PREFS_KEY) || {};
  var state = {
    goal: B.GOALS[prefs.goal] ? prefs.goal : 'protein',
    budget: BUDGETS.indexOf(prefs.budget) >= 0 ? prefs.budget : 10,
    daypart: B.defaultDaypart(new Date()),
    brand: null,       // slug
    place: null,       // {name, address, distance} when found by location
    items: null,
    savedAt: null,     // set when items came from this browser's cache
    area: null,        // {city, state, stateName} of the user, when known
    priceIndex: null,  // /here/price-index.json, once loaded
    screen: null,      // 'chain' or 'area': what a goal or daypart tap redraws
    near: null,        // {zip, label, places, items} after a ZIP search
    storePrices: [],   // get_store_prices rows for state.place
    photo: null,       // {kind, result, matches, check, sent} after a photo
    accuracy: null,    // get_price_accuracy(), once loaded
  };

  // A random id per phone, so two phones agreeing on a price counts as a
  // check (submit_prices) and one phone can't count twice.
  var CLIENT_KEY = 'eatry.here.client';
  var clientId = load(CLIENT_KEY);
  if (!clientId) {
    clientId = (Date.now().toString(36) + Math.random().toString(36).slice(2, 10));
    save(CLIENT_KEY, clientId);
  }

  var indexPromise = null;
  function loadPriceIndex() {
    if (!indexPromise) {
      indexPromise = fetch('/here/price-index.json').then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (j) { state.priceIndex = j; return j; })
        .catch(function () { indexPromise = null; return null; });
    }
    return indexPromise;
  }

  function findArea(lat, lng) {
    var body = new URLSearchParams({ data: B.areaSql(lat, lng), 'options[geojson]': 'false' });
    return fetch('https://postpass.geofabrik.de/api/interpreter', { method: 'POST', body: body })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (j) { return B.areaFromRows((j && j.result) || []); })
      .catch(function () { return null; });
  }

  function load(key) {
    try { return JSON.parse(localStorage.getItem(key)); } catch (e) { return null; }
  }
  function save(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* private mode */ }
  }
  var ADJUST_KEY = 'eatry.here.adjust';

  // Corrections are per store when we know the store (OSM id), else per chain.
  function storeKey() {
    return state.place && state.place.key ? 'store:' + state.place.key : 'chain:' + state.brand;
  }
  function savedAdjust() { return (load(ADJUST_KEY) || {})[storeKey()] || null; }
  function currentAdjust() {
    var saved = savedAdjust();
    if (saved) return saved;  // the user's own correction beats everything
    var local = B.localLevel(state.priceIndex, state.brand, state.area);
    var airport = state.place && state.place.airport;
    if (!local && !airport) return null;
    // Airport stores: deals off by default until the user says otherwise.
    return { factor: local ? local.factor : 1, noDeals: !!airport, auto: true, local: local };
  }
  function setAdjust(adj) {
    var all = load(ADJUST_KEY) || {};
    if (adj) all[storeKey()] = adj; else delete all[storeKey()];
    save(ADJUST_KEY, all);
  }

  function savePrefs() {
    save(PREFS_KEY, { goal: state.goal, budget: state.budget, brand: state.brand, zip: prefs.zip });
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function money(n) { return '$' + Number(n).toFixed(2); }
  // An item's price as shown: "≈" when it's a national price scaled to here.
  function itemPrice(it) { return (it.price_estimated && !it.store_price ? '\u2248' : '') + money(it.price); }
  function dist(m) {
    var ft = m * 3.28084;
    return ft < 1000 ? Math.round(ft / 10) * 10 + ' ft' : (m / 1609.34).toFixed(1) + ' mi';
  }
  function monthLabel(ts) {
    return ts ? new Date(ts).toLocaleDateString('en-US', { month: 'short', year: 'numeric' }) : 'unknown date';
  }

  function rpc(body, timeoutMs) { return call('/rest/v1/rpc/get_top_items', body, timeoutMs); }

  function call(path, body, timeoutMs) {
    var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = ctrl && setTimeout(function () { ctrl.abort(); }, timeoutMs || 12000);
    return fetch(SUPABASE_URL + path, {
      method: 'POST',
      headers: {
        apikey: ANON_KEY,
        Authorization: 'Bearer ' + ANON_KEY,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
      signal: ctrl ? ctrl.signal : undefined,
    }).then(function (r) {
      if (timer) clearTimeout(timer);
      return r.json().catch(function () { return null; }).then(function (j) {
        if (!r.ok) {
          var err = new Error((j && (j.error || j.message)) || 'HTTP ' + r.status);
          err.status = r.status;
          throw err;
        }
        return j;
      });
    });
  }

  // Prices people photographed at this store (submit_prices, accepted).
  function loadStorePrices(place, slug) {
    state.storePrices = [];
    if (!place || !place.key) return Promise.resolve([]);
    return call('/rest/v1/rpc/get_store_prices', { p_place_key: place.key, p_brand_slug: slug }, 8000)
      .then(function (rows) { state.storePrices = rows || []; return rows; })
      .catch(function () { return []; });
  }

  var accuracyPromise = null;
  function loadAccuracy() {
    if (!accuracyPromise) {
      accuracyPromise = call('/rest/v1/rpc/get_price_accuracy', {}, 8000)
        .then(function (j) { state.accuracy = j; return j; })
        .catch(function () { return null; });
    }
    return accuracyPromise;
  }

  var ALL_QIDS = [].concat.apply([], BRANDS.map(function (b) { return b.qids || []; }));

  // Stores are looked up live, only around the user, from OpenStreetMap via
  // Postpass: no store list to preload or keep fresh, and it works anywhere
  // in the US. If Postpass is down, fall back to the stores in our own
  // database (fewer chains and areas), one small get_top_items call per
  // chain.
  function findNearby(lat, lng, radiusM) {
    return postpassNearby(lat, lng, radiusM).catch(function () {
      return dbNearby(lat, lng, radiusM);
    });
  }

  function postpassNearby(lat, lng, radiusM) {
    var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = ctrl && setTimeout(function () { ctrl.abort(); }, 10000);
    var body = new URLSearchParams({ data: B.nearbySql(lat, lng, radiusM, ALL_QIDS), 'options[geojson]': 'false' });
    return fetch('https://postpass.geofabrik.de/api/interpreter', {
      method: 'POST', body: body, signal: ctrl ? ctrl.signal : undefined,
    }).then(function (r) {
      if (timer) clearTimeout(timer);
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (j) {
      if (!j || !Array.isArray(j.result)) throw new Error('unexpected response');
      return B.placesFromRows(j.result, BRANDS);
    });
  }

  function dbNearby(lat, lng, radiusM) {
    return Promise.all(BRANDS.map(function (b) {
      return rpc({
        p_metric: 'protein_per_dollar', p_top_n: 1, p_brand_slugs: [b.slug],
        p_latitude: lat, p_longitude: lng, p_radius_m: radiusM,
      }).then(function (rows) {
        var loc = rows[0] && rows[0].nearest_location;
        return loc ? { slug: b.slug, name: b.name, address: loc.address, distance: loc.distance_m } : null;
      }, function () { return null; });
    })).then(function (found) {
      return found.filter(Boolean).sort(function (a, b) { return a.distance - b.distance; });
    });
  }

  // ZIP -> approximate center. Two free services, the second as a backup.
  function geocodeZip(zip) {
    return fetch('https://api.zippopotam.us/us/' + zip).then(function (r) {
      if (r.status === 404) return null;
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json().then(function (j) {
        var p = j.places && j.places[0];
        return p ? {
          lat: Number(p.latitude), lng: Number(p.longitude), label: p['place name'] + ', ' + p['state abbreviation'],
          area: { city: p['place name'], state: p['state abbreviation'], stateName: p.state },
        } : null;
      });
    }).catch(function () {
      return fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=us&postalcode=' + zip)
        .then(function (r) { return r.json(); })
        .then(function (j) { return j[0] ? { lat: Number(j[0].lat), lng: Number(j[0].lon), label: zip } : null; });
    });
  }

  function fetchMenu(slug) {
    var items = [];
    function page(offset) {
      return rpc({ p_metric: 'protein_per_dollar', p_top_n: 50, p_offset: offset, p_brand_slugs: [slug] })
        .then(function (rows) {
          items = items.concat(rows);
          return rows.length === 50 && offset < 500 ? page(offset + 50) : items;
        });
    }
    return page(0);
  }

  // Every nearby chain's menu at once: get_top_items takes a list of brands.
  function fetchMenus(slugs) {
    var items = [];
    function page(offset) {
      return rpc({ p_metric: 'protein_per_dollar', p_top_n: 50, p_offset: offset, p_brand_slugs: slugs })
        .then(function (rows) {
          items = items.concat(rows);
          return rows.length === 50 && offset < 2000 ? page(offset + 50) : items;
        });
    }
    return page(0);
  }

  // ---------- screens ----------

  function render(html) { app.innerHTML = html; app.focus({ preventScroll: true }); }

  function loading(msg) {
    render('<div class="here-loading" role="status"><span class="here-spinner"></span>' + esc(msg) + '</div>');
  }

  function chainButtons() {
    return '<div class="here-places">' + BRANDS.map(function (b) {
      return '<button class="here-place" data-brand="' + esc(b.slug) + '"><b>' + esc(b.name) + '</b><span aria-hidden="true">›</span></button>';
    }).join('') + '</div>';
  }

  function zipForm(zip) {
    return '<form class="here-zip" data-zip-form novalidate><label for="here-zip-input">Or enter a ZIP code</label>' +
      '<div><input id="here-zip-input" name="zip" inputmode="numeric" autocomplete="postal-code" maxlength="5" ' +
      'pattern="[0-9]{5}" placeholder="47906" value="' + esc(zip || '') + '">' +
      '<button class="btn btn-ink" type="submit">Find</button></div></form>';
  }

  function chainPicker(title, note) {
    return '<div class="here-head"><p class="here-kicker">' + esc(note || 'Pick a chain') + '</p><h1>' + esc(title) + '</h1></div>' +
      '<button class="btn btn-ink here-locate" data-action="locate">Use my location</button>' +
      zipForm(prefs.zip) + chainButtons();
  }

  // `inside`: the user is plausibly standing in one of these, so picking
  // one keeps its address and distance for the "You're at" header.
  function placeList(title, kicker, places, note, inside) {
    state.lastPlaces = places;
    var rows = places.map(function (p) {
      var where = ' data-place="' + places.indexOf(p) + '"' + (inside ? ' data-inside="1"' : '');
      return '<button class="here-place" data-brand="' + esc(p.slug) + '"' + where + '><b>' + esc(p.name) +
        '</b><span class="mono">' + dist(p.distance) + '</span></button>';
    }).join('');
    return '<div class="here-head"><p class="here-kicker">' + esc(kicker) + '</p><h1>' + esc(title) + '</h1></div>' +
      '<div class="here-places">' + rows + '</div>' +
      (note ? '<p class="here-note">' + esc(note) + '</p>' : '') +
      '<button class="here-switch" data-action="locate">Check my location again</button>' +
      '<details class="here-all"><summary>Somewhere else? ZIP code or all chains</summary>' + zipForm(prefs.zip) + chainButtons() + '</details>';
  }

  function goalChips() {
    return '<div class="here-controls"><div class="chips" role="group" aria-label="Goal">' +
      Object.keys(B.GOALS).map(function (g) {
        return '<button class="chip' + (g === state.goal ? ' on' : '') + '" data-goal="' + g + '" aria-pressed="' + (g === state.goal) + '">' + B.GOALS[g].label + '</button>';
      }).join('') + '</div></div>';
  }

  function daypartChips() {
    return '<div class="chips here-daypart" role="group" aria-label="Menu">' +
      ['breakfast', 'main'].map(function (d) {
        return '<button class="chip' + (d === state.daypart ? ' on' : '') + '" data-daypart="' + d + '" aria-pressed="' + (d === state.daypart) + '">' +
          (d === 'breakfast' ? 'Breakfast' : 'Lunch &amp; dinner') + '</button>';
      }).join('') + '</div>';
  }

  function pctLabel(factor) {
    var pct = Math.round((factor - 1) * 100);
    return pct === 0 ? 'same' : (pct > 0 ? '+' : '') + pct + '%';
  }

  // Everything near a ZIP code, every chain on one list, local prices.
  function areaScreen() {
    var near = state.near;
    var goal = B.GOALS[state.goal];
    var now = Date.now();
    var ranked = B.rankArea(near.items, {
      goal: state.goal, places: near.places, index: state.priceIndex, area: state.area,
      daypart: state.daypart, limit: 25,
    });
    state.lastPlaces = near.places;
    var byBrand = {}, newestBy = {};
    near.items.forEach(function (it) { (byBrand[it.brand_slug] = byBrand[it.brand_slug] || []).push(it); });
    Object.keys(byBrand).forEach(function (slug) { newestBy[slug] = B.newestPrice(byBrand[slug]); });

    var list = ranked.rows.map(function (r) {
      var it = r.item;
      var stale = B.isStale(it, now, newestBy[it.brand_slug]);
      var tag = it.price_is_deal ? ' <span class="here-deal">deal</span>'
        : stale ? ' <span class="here-stale">price from ' + esc(monthLabel(it.price_observed_at)) + '</span>' : '';
      var chain = '<button class="here-chainlink" data-brand="' + esc(r.place.slug) + '" data-place="' +
        near.places.indexOf(r.place) + '">' + esc(r.place.name) + ' · ' + dist(r.place.distance) + '</button>';
      return '<li><span class="here-item"><b>' + esc(it.title) + '</b>' + chain + '<small>' + itemPrice(it) + ' · ' +
        Math.round(it.protein_g) + ' g · ' + Math.round(it.calories) + ' cal' + tag + '</small></span><em class="mono">' +
        goal.show(it, it.price) + '</em></li>';
    }).join('');

    var seen = {};
    var chains = near.places.filter(function (p) { return !seen[p.slug] && (seen[p.slug] = true); });
    var scaled = chains.filter(function (p) { return ranked.levels[p.slug]; }).map(function (p) {
      var level = ranked.levels[p.slug];
      return esc(p.name) + ' ' + pctLabel(level.factor) + (level.where === (state.area && state.area.city) ? '' : ' (' + esc(level.where) + ')');
    });
    var national = chains.filter(function (p) { return !ranked.levels[p.slug]; }).map(function (p) { return esc(p.name); });
    var asOf = state.priceIndex && state.priceIndex.as_of
      ? new Date(state.priceIndex.as_of + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
      : null;
    var local = scaled.length
      ? '<p class="here-local">Prices adjusted to ' + esc((state.area && (state.area.city || state.area.stateName)) || 'local') +
        ' levels vs the national typical price: ' + scaled.join(', ') + '.' +
        (national.length ? ' National prices for ' + national.join(', ') + '.' : '') +
        ' <span>Source: <a href="https://drivethruindex.com/" rel="noopener">Drive Thru Index</a>' +
        (asOf ? ', prices checked ' + esc(asOf) : '') + '. City level where it has one, else the state.</span></p>'
      : '<p class="here-note">Local price levels aren’t available here, so these are national-average prices.</p>';

    var stores = chains.map(function (p) {
      return '<button class="here-place" data-brand="' + esc(p.slug) + '" data-place="' + near.places.indexOf(p) +
        '"><b>' + esc(p.name) + '</b><span class="mono">' + dist(p.distance) + '</span></button>';
    }).join('');

    return '<div class="here-head"><p class="here-kicker">' + chains.length + ' chains within 3 miles of ' + esc(near.zip) +
      '</p><h1>Best near ' + esc(near.label) + '</h1>' +
      '<button class="here-switch" data-action="switch">Somewhere else? Change</button></div>' +
      local + goalChips() + (ranked.split ? daypartChips() : '') +
      '<h2 class="here-h2">Top ' + goal.label.toLowerCase() + ' picks nearby</h2>' +
      (list ? '<ol class="here-list">' + list + '</ol>' : '<p class="here-note">No ranked items at these chains yet.</p>') +
      '<p class="here-fine">' + ranked.total + ' items ranked across every chain we track near here. Distances are from the middle of the ZIP code. ' +
      'Tap a chain for its best order on a budget.</p>' +
      '<h2 class="here-h2">Or order at one chain</h2><div class="here-places">' + stores + '</div>';
  }

  function redraw() {
    render(state.screen === 'area' ? areaScreen() : state.screen === 'photo' ? photoScreen() : chainScreen());
  }

  function openArea() {
    var near = state.near;
    state.screen = 'area';
    if (near.items) return render(areaScreen());
    var slugs = near.places.map(function (p) { return p.slug; })
      .filter(function (s, i, all) { return all.indexOf(s) === i; });
    loading('Ranking every item near ' + near.zip + '…');
    Promise.all([fetchMenus(slugs), loadPriceIndex()]).then(function (got) {
      near.items = got[0];
      render(areaScreen());
    }, function () {
      state.screen = null;
      render(placeList('Near ' + near.label, 'Chains near ' + near.zip, near.places.slice(0, 8),
        'Couldn’t load the menus to rank them together. Pick a chain.', false));
    });
  }

  function controls() {
    var goals = Object.keys(B.GOALS).map(function (g) {
      return '<button class="chip' + (g === state.goal ? ' on' : '') + '" data-goal="' + g + '" aria-pressed="' + (g === state.goal) + '">' + B.GOALS[g].label + '</button>';
    }).join('');
    var budgets = BUDGETS.map(function (n) {
      return '<button class="chip' + (n === state.budget ? ' on' : '') + '" data-budget="' + n + '" aria-pressed="' + (n === state.budget) + '">$' + n + '</button>';
    }).join('');
    return '<div class="here-controls"><div class="chips" role="group" aria-label="Goal">' + goals +
      '</div><div class="chips" role="group" aria-label="Budget">' + budgets + '</div></div>';
  }

  function chainScreen() {
    var brand = BRAND_BY_SLUG[state.brand];
    var goal = B.GOALS[state.goal];
    var now = Date.now();
    var adj = currentAdjust();
    // Prices seen at this store beat any adjustment of national ones.
    var items = P.applyStorePrices(B.adjustItems(state.items, adj), state.storePrices);
    var seenHere = items.filter(function (it) { return it.store_price; }).length;
    var newest = B.newestPrice(items);
    var basket = B.buildBasket(items, {
      goal: state.goal, budget: state.budget, daypart: state.daypart, brandSlug: state.brand, now: now,
    });

    // "You're at" only for a store the user is standing in: one picked from
    // a ZIP code or a far-away list keeps no distance or address.
    var head = state.place && state.place.distance != null
      ? '<p class="here-kicker">You\u2019re at</p><h1>' + esc(brand.name) + '</h1><p class="here-sub">' +
        esc(state.place.address || '') + (state.place.distance != null ? ' · ' + dist(state.place.distance) + ' away' : '') + '</p>'
      : '<p class="here-kicker">Ordering at</p><h1>' + esc(brand.name) + '</h1>';
    head += state.near && state.near.items
      ? '<button class="here-switch" data-action="area">Back to everything near ' + esc(state.near.zip) + '</button>'
      : '<button class="here-switch" data-action="switch">Not here? Change</button>';

    var daypart = basket.split
      ? '<div class="chips here-daypart" role="group" aria-label="Menu">' +
        ['breakfast', 'main'].map(function (d) {
          return '<button class="chip' + (d === state.daypart ? ' on' : '') + '" data-daypart="' + d + '" aria-pressed="' + (d === state.daypart) + '">' +
            (d === 'breakfast' ? 'Breakfast' : 'Lunch &amp; dinner') + '</button>';
        }).join('') + '</div>'
      : '';

    var order;
    if (basket.picks.length) {
      var headline = state.goal === 'calories'
        ? Math.round(basket.calories).toLocaleString() + ' cal'
        : Math.round(basket.protein) + ' g protein';
      var estimated = basket.picks.some(function (p) { return p.item.price_estimated && !p.item.store_price && !p.isDeal; });
      order = '<section class="here-order" aria-label="Best order"><p class="here-order-label">Best order under $' + state.budget +
        ' for ' + goal.label.toLowerCase() + '</p><p class="here-order-big">' + headline + ' · ' + (estimated ? '\u2248' : '') + money(basket.total) + '</p>' +
        basket.picks.map(function (p) {
          var badge = p.isDeal ? ' <span class="here-deal">deal</span>' : '';
          return '<div class="here-order-row"><span>' + esc(p.item.title) + badge + '</span><span class="mono">' + (p.isDeal ? money(p.price) : itemPrice(p.item)) + '</span></div>';
        }).join('') +
        '<p class="here-order-foot">' + Math.round(basket.protein) + ' g protein · ' + Math.round(basket.calories).toLocaleString() + ' cal · up to ' + B.MAX_ITEMS + ' items, one of each, ' + (adj && adj.noDeals ? 'no deals' : 'each deal used once') + '</p></section>';
    } else if (!items.some(function (it) { return it.price > 0 && !B.isStale(it, now, newest); })) {
      // Every price for this chain is old: an "order" built on them would
      // be a guess, so say so instead of suggesting a bigger budget.
      var newest = items.map(function (it) { return it.price_observed_at || ''; }).sort().pop();
      order = '<section class="here-order here-order-empty"><p class="here-order-big">Prices out of date</p>' +
        '<p>We last checked ' + esc(brand.name) + '\u2019s prices in ' + esc(monthLabel(newest)) +
        ', so we won\u2019t build an order from them. The ranking below uses those prices.</p></section>';
    } else {
      order = '<section class="here-order here-order-empty"><p class="here-order-big">Nothing fits $' + state.budget + '</p>' +
        '<p>No item with a current price fits this budget' + (basket.split ? ' on this menu' : '') + '. Try a bigger budget.</p></section>';
    }

    var split = basket.split;
    var ranked = items
      .filter(function (it) {
        return it.protein_g > 0 && it.calories > 0 && it.price > 0 &&
          (!split || (state.daypart === 'breakfast') === ((it.category || '').toLowerCase() === 'breakfast'));
      })
      .sort(function (a, b) { return goal.score(b, b.price) - goal.score(a, a.price); })
      .slice(0, 12);
    var list = ranked.map(function (it) {
      var stale = B.isStale(it, now, newest);
      var tag = it.store_price ? '<span class="here-seen">seen here ' + esc(dayLabel(it.price_observed_at)) + '</span>'
        : it.price_is_deal ? '<span class="here-deal">deal</span>'
        : stale ? '<span class="here-stale">price from ' + esc(monthLabel(it.price_observed_at)) + '</span>' : '';
      return '<li><span class="here-item"><b>' + esc(it.title) + '</b><small>' + itemPrice(it) + ' · ' + Math.round(it.protein_g) + ' g · ' +
        Math.round(it.calories) + ' cal ' + tag + '</small></span><em class="mono">' + goal.show(it, it.price) + '</em></li>';
    }).join('');

    var saved = state.savedAt
      ? '<p class="here-note">No connection. Showing results saved ' + esc(new Date(state.savedAt).toLocaleString()) + '.</p>'
      : '';

    var notes = '';
    if (state.place && state.place.airport) {
      notes += '<p class="here-note"><b>Airport location</b> (' + esc(state.place.airport) + '). Airport stores charge more than ' +
        'these national-average prices and usually don\u2019t take national deals' +
        (adj && !adj.auto && adj.factor !== 1 ? '.' : '. Enter one price from the menu board below to correct the rest.') + '</p>';
    }
    if (adj && adj.auto && adj.local) {
      var lp = Math.round((adj.local.factor - 1) * 100);
      var asOf = state.priceIndex && state.priceIndex.as_of
        ? new Date(state.priceIndex.as_of + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
        : null;
      notes += '<p class="here-local">Prices adjusted for ' + esc(adj.local.where) + ': ' +
        (lp === 0 ? 'same as' : (lp > 0 ? '+' : '') + lp + '% vs') + ' the typical price for ' + esc(brand.name) +
        '. <span>Source: <a href="https://drivethruindex.com/" rel="noopener">Drive Thru Index</a>' +
        (asOf ? ', prices checked ' + esc(asOf) : '') + '.' + accuracyNote() + '</span></p>';
    }
    if (seenHere) {
      notes += '<p class="here-local">' + seenHere + (seenHere === 1 ? ' price' : ' prices') +
        ' here came from menu and receipt photos taken at this store, marked \u201cseen here.\u201d</p>';
    }
    if (adj && !adj.auto) {
      var pct = Math.round((adj.factor - 1) * 100);
      notes += '<p class="here-note here-adjusted">Prices adjusted to this store: ' +
        (pct === 0 ? 'same as the national price' : (pct > 0 ? '+' : '') + pct + '% vs the national price') +
        (adj.item ? ', from your ' + money(adj.actual) + ' ' + esc(adj.item) : '') +
        (adj.noDeals ? '. Deals off.' : '.') +
        ' <button class="here-switch" data-action="reset-adjust">Reset</button></p>';
    }

    var fixable = state.items.filter(function (it) { return it.price > 0; })
      .sort(function (a, b) { return a.title.localeCompare(b.title); });
    var fix = '<details class="here-fix"' + (state.place && state.place.airport && (!adj || adj.auto) ? ' open' : '') + '>' +
      '<summary>Prices here different? Fix them</summary>' +
      '<form data-fix-form novalidate><label for="here-fix-item">Pick any item on the menu board</label>' +
      '<select id="here-fix-item" name="item">' + fixable.map(function (it, i) {
        return '<option value="' + i + '"' + (adj && adj.item === it.title ? ' selected' : '') + '>' + esc(it.title) +
          ' (national price ' + money(it.regular_price || it.price) + ')</option>';
      }).join('') + '</select>' +
      '<label for="here-fix-price">What it costs here</label>' +
      '<div><input id="here-fix-price" name="price" inputmode="decimal" placeholder="8.49" value="' + (adj && adj.actual ? adj.actual : '') + '">' +
      '<button class="btn btn-ink" type="submit">Update prices</button></div>' +
      '<label class="here-check"><input type="checkbox" name="nodeals"' + (adj && adj.noDeals ? ' checked' : '') + '> This store doesn\u2019t take national deals</label>' +
      '<p class="here-fine">Every price at this store is scaled by the same amount. Saved on this phone only.</p></form></details>';
    state.fixable = fixable;

    return '<div class="here-head">' + head + '</div>' + saved + notes + controls() + daypart + order + photoButtons() + fix +
      '<h2 class="here-h2">Top ' + goal.label.toLowerCase() + ' picks here</h2><ol class="here-list">' + list + '</ol>' +
      '<p class="here-fine">' + priceFootnote(newest, adj) + '</p>';
  }

  // Where the prices on a chain screen come from, in one sentence.
  function priceFootnote(newest, adj) {
    var asOf = newest !== null
      ? new Date(newest).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : null;
    var scaled = adj && adj.auto && adj.local ? 'scaled to ' + esc(adj.local.where) + ' prices'
      : adj && !adj.auto ? 'scaled to the price you entered' : null;
    return 'Prices are typical US prices' + (asOf ? ' as of ' + esc(asOf) : '') + (scaled ? ', ' + scaled : '') +
      ', plus current deals; your store may differ. An item priced ' + STALE_DAYS_TEXT +
      ' before the rest of the menu is marked and left out of the best order.';
  }

  function dayLabel(ts) {
    return ts ? new Date(ts).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '';
  }

  function accuracyNote() {
    var a = state.accuracy;
    if (!a || !(a.n >= 5) || a.median_error == null) return '';
    return ' Checked against ' + a.n + ' prices people paid: typically within ' +
      Math.max(1, Math.round(a.median_error * 100)) + '%.';
  }

  // ---------- photos ----------

  function photoButtons() {
    return '<section class="here-photo" aria-label="Photos"><p class="here-photo-label">Prices here look off?</p>' +
      '<div class="here-photo-actions">' +
      '<label class="btn btn-ink">Read the menu board<input type="file" accept="image/*" capture="environment" data-photo="menu" hidden></label>' +
      '<label class="btn">Scan my receipt<input type="file" accept="image/*" capture="environment" data-photo="receipt" hidden></label>' +
      '</div><p class="here-fine">An AI model reads the photo, then we rank what it found with this store\u2019s real prices. ' +
      'The photo isn\u2019t kept.</p></section>';
  }

  // Phone photos are 3-12 MB; the model reads a 2000 px JPEG as well, and
  // redrawing it also drops the photo's location metadata.
  function shrink(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        var scale = Math.min(1, 2000 / Math.max(img.naturalWidth, img.naturalHeight));
        var canvas = document.createElement('canvas');
        canvas.width = Math.round(img.naturalWidth * scale);
        canvas.height = Math.round(img.naturalHeight * scale);
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        resolve(canvas.toDataURL('image/jpeg', 0.82));
      };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('Couldn\u2019t open that photo.')); };
      img.src = url;
    });
  }

  // The price we would have shown for an item here: what a photo is
  // checked against, and what get_price_accuracy compares with.
  function expectedPrice(item) {
    var one = B.adjustItems([item], currentAdjust())[0];
    return one.regular_price || one.price;
  }

  function readPhoto(kind, file) {
    var brand = BRAND_BY_SLUG[state.brand];
    loading(kind === 'menu' ? 'Reading the menu\u2026' : 'Reading the receipt\u2026');
    shrink(file).then(function (image) {
      return call('/functions/v1/read-photo', {
        kind: kind,
        image: image,
        brand_name: brand.name,
        menu_names: state.items.map(function (it) { return it.title; }),
      }, 90000);
    }).then(function (result) {
      var lines = result.items || [];
      state.photo = {
        kind: kind,
        result: result,
        matches: P.matchLines(lines, state.items, state.brand),
        check: kind === 'receipt' ? P.receiptCheck(result) : null,
        sent: null,
      };
      state.screen = 'photo';
      render(photoScreen());
    }).catch(function (err) {
      render(chainScreen());
      var note = document.createElement('p');
      note.className = 'here-note here-fix-error';
      note.textContent = (err && err.name === 'AbortError') ? 'Reading the photo took too long. Try again.'
        : (err && err.message && !/^HTTP|Failed to fetch/.test(err.message)) ? err.message
        : 'Couldn\u2019t read the photo. Check your signal and try again.';
      var head = app.querySelector('.here-head');
      if (head) head.after(note);
      // One typed price scales the whole menu, so the trip isn't wasted:
      // open that form and point to it.
      var fix = app.querySelector('details.here-fix');
      if (fix) {
        fix.open = true;
        if (!/below/.test(note.textContent)) note.textContent += ' Or type one price from the board below.';
        var input = fix.querySelector('#here-fix-price');
        if (input) input.focus({ preventScroll: true });
        fix.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    });
  }

  function photoScreen() {
    var ph = state.photo;
    var brand = BRAND_BY_SLUG[state.brand];
    var goal = B.GOALS[state.goal];
    var isMenu = ph.kind === 'menu';
    var items = P.photoItems(ph.matches, expectedPrice);
    var ranked = items.filter(function (it) { return it.protein_g > 0 && it.calories > 0; })
      .sort(function (a, b) { return goal.score(b, b.price) - goal.score(a, a.price); });

    var list = ranked.map(function (it) {
      return '<li><span class="here-item"><b>' + esc(it.title) + '</b><small>' + itemPrice(it) + ' · ' + Math.round(it.protein_g) + ' g · ' +
        Math.round(it.calories) + ' cal <span class="here-seen">from your photo</span></small></span><em class="mono">' +
        goal.show(it, it.price) + '</em></li>';
    }).join('');

    var fuzzy = '', misread = [], unknown = [];
    ph.matches.forEach(function (m, i) {
      if (!m.price) return;  // discounts, unreadable prices: nothing to rank or save
      if (m.item && m.method === 'fuzzy' && !m.confirmed) {
        fuzzy += '<div class="here-confirm"><span>Is <b>' + esc(m.line.name) + '</b> our <b>' + esc(m.item.title) + '</b>?</span>' +
          '<button class="chip" data-confirm="' + i + '">Yes</button><button class="chip" data-reject="' + i + '">No</button></div>';
      } else if (m.item && m.price && m.method !== 'ambiguous' && (m.method !== 'fuzzy' || m.confirmed) &&
                 !P.priceCheck(m.price, expectedPrice(m.item))) {
        misread.push(m);
      } else if (!m.item || m.method === 'ambiguous') {
        unknown.push(m);
      }
    });

    var check = '';
    if (!ph.result.ok) {
      check = '<p class="here-note here-fix-error">That doesn\u2019t look like a ' + (isMenu ? 'menu' : 'receipt') + '. Try another photo.</p>';
    } else if (ph.check && ph.check.ok) {
      check = '<p class="here-local">The lines add up to the ' + money(ph.check.subtotal) + ' subtotal, so the prices were read right.</p>';
    } else if (ph.check) {
      check = '<p class="here-note">The lines add up to ' + money(ph.check.sum) + ' but the subtotal says ' + money(ph.check.subtotal) +
        ', so a price may be misread. Check them before sending.</p>';
    }

    var sub = P.submission({
      kind: ph.kind, brandSlug: state.brand, place: state.place, area: state.area, matches: ph.matches,
      expected: expectedPrice, observedOn: ph.result.date, receiptOk: ph.check ? ph.check.ok : null, clientId: clientId,
    });
    var send = ph.sent
      ? '<p class="here-local">' + esc(ph.sent) + '</p>'
      : sub && !(state.place && state.place.key)
        ? '<p class="here-fine">To save these prices for other people, open this page with your location on so we know which store this is.</p>'
      : sub ? '<button class="btn btn-ink here-send" data-action="send-photo">Save ' + sub.lines.length +
          (sub.lines.length === 1 ? ' price' : ' prices') + ' for this store</button>' +
          '<p class="here-fine">Everyone who opens ' + esc(brand.name) + ' here sees them. Saved: item, price and store, nothing else.</p>'
        : '';

    var unknownList = unknown.length
      ? '<details class="here-fix"><summary>' + unknown.length + ' more ' + (unknown.length === 1 ? 'line' : 'lines') +
        ' we don\u2019t have nutrition for</summary><ul class="here-plain">' + unknown.map(function (m) {
          var cal = m.line.calories > 0 && m.price ? ' · ' + Math.round(m.line.calories) + ' cal · ' + Math.round(m.line.calories / m.price) + ' cal/$' : '';
          return '<li>' + esc(m.line.name) + (m.price ? ' · ' + money(m.price) : '') + cal + '</li>';
        }).join('') + '</ul></details>'
      : '';
    var misreadList = misread.length
      ? '<p class="here-fine">Left out, price looks misread: ' + misread.map(function (m) {
          return esc(m.item.title) + ' ' + money(m.price);
        }).join(', ') + '.</p>'
      : '';

    return '<div class="here-head"><p class="here-kicker">From your ' + (isMenu ? 'menu photo' : 'receipt') + '</p><h1>' + esc(brand.name) + '</h1>' +
      '<button class="here-switch" data-action="chain">Back to ' + esc(brand.name) + '</button></div>' +
      check + goalChips() + fuzzy +
      '<h2 class="here-h2">' + (ranked.length ? 'Ranked at these prices' : 'Nothing we could rank') + '</h2>' +
      (list ? '<ol class="here-list">' + list + '</ol>'
        : '<p class="here-note">We couldn\u2019t match any priced item in the photo to our menu. Try a closer, straighter photo.</p>') +
      misreadList + send + unknownList;
  }

  function sendPhoto() {
    var ph = state.photo;
    var sub = P.submission({
      kind: ph.kind, brandSlug: state.brand, place: state.place, area: state.area, matches: ph.matches,
      expected: expectedPrice, observedOn: ph.result.date, receiptOk: ph.check ? ph.check.ok : null, clientId: clientId,
    });
    if (!sub) return;
    var btn = app.querySelector('[data-action="send-photo"]');
    if (btn) { btn.disabled = true; btn.textContent = 'Saving\u2026'; }
    call('/rest/v1/rpc/submit_prices', { p: sub }, 15000).then(function (r) {
      ph.sent = r.accepted
        ? 'Saved ' + r.accepted + (r.accepted === 1 ? ' price' : ' prices') + ' for this store.' +
          (r.pending ? ' ' + r.pending + ' more will show once someone else sees the same price.' : '')
        : 'Thanks. These prices will show once someone else sees the same ones.';
      return loadStorePrices(state.place, state.brand);
    }).catch(function () {
      ph.sent = 'Couldn\u2019t save the prices. Try again later.';
    }).then(function () { if (state.screen === 'photo') render(photoScreen()); });
  }

  // ---------- flow ----------

  function openChain(slug, place) {
    if (!BRAND_BY_SLUG[slug]) return showPicker('Pick a chain');
    state.brand = slug;
    state.place = place || null;
    state.screen = 'chain';
    state.savedAt = null;
    savePrefs();
    var url = new URL(location.href);
    url.searchParams.set('chain', BRAND_BY_SLUG[slug].url_slug);
    history.replaceState(null, '', url);
    loading('Ranking the ' + BRAND_BY_SLUG[slug].name + ' menu…');
    state.photo = null;
    loadAccuracy();
    Promise.all([fetchMenu(slug), state.area ? loadPriceIndex() : null, loadStorePrices(state.place, slug)]).then(function (got) {
      var items = got[0];
      state.items = items;
      save('eatry.here.menu.' + slug, { at: Date.now(), items: items });
      render(chainScreen());
    }, function () {
      var cached = load('eatry.here.menu.' + slug);
      if (state.area) loadPriceIndex().then(function () { if (state.items) render(chainScreen()); });
      if (cached && cached.items) {
        state.items = cached.items;
        state.savedAt = cached.at;
        render(chainScreen());
      } else {
        render(chainPicker('Couldn\u2019t load that menu', 'No connection') +
          '<p class="here-note">Check your signal and try again.</p>');
      }
    });
  }

  function showPicker(title, note) { render(chainPicker(title, note)); }

  function locate() {
    if (!navigator.geolocation) return showPicker('Pick a chain', 'Location isn\u2019t available in this browser');
    loading('Finding where you are…');
    navigator.geolocation.getCurrentPosition(function (pos) {
      loading('Checking what\u2019s around you…');
      var lat = pos.coords.latitude, lng = pos.coords.longitude;
      Promise.all([findNearby(lat, lng, 2000), findArea(lat, lng), loadPriceIndex()]).then(function (got) {
        var places = got[0];
        if (got[1]) state.area = got[1];
        var r = B.detectPlace(places, pos.coords.accuracy);
        if (r.kind === 'here') return openChain(r.place.slug, r.place);
        if (r.kind === 'ask') {
          return render(placeList(r.options.length > 1 ? r.options.length + ' places nearby' : 'Is this it?',
            'Which one are you in?', r.options, 'Your location is fuzzy indoors. Tap the place you\u2019re in.', true));
        }
        if (r.kind === 'far') {
          return render(placeList('Nearest places', 'Nothing right here', r.options, null, false));
        }
        showPicker('Pick a chain', 'We don\u2019t have locations near you yet');
      }, function () {
        showPicker('Pick a chain', 'Couldn\u2019t check nearby places');
      });
    }, function () {
      showPicker('Pick a chain', 'Location is off');
    }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 });
  }

  function searchZip(zip) {
    if (!/^[0-9]{5}$/.test(zip)) {
      return showPicker('Pick a chain', 'A ZIP code is 5 digits');
    }
    loading('Looking around ' + zip + '…');
    geocodeZip(zip).then(function (where) {
      if (!where) return showPicker('Pick a chain', 'We couldn\u2019t find ZIP ' + zip);
      prefs.zip = zip;
      savePrefs();
      if (where.area) { state.area = where.area; loadPriceIndex(); }
      return findNearby(where.lat, where.lng, 5000).then(function (places) {
        if (!places.length) return showPicker('Pick a chain', 'No chains we track within 3 miles of ' + zip);
        state.near = { zip: zip, label: where.label, places: places, items: null };
        openArea();
      });
    }).catch(function () {
      showPicker('Pick a chain', 'Couldn\u2019t look up that ZIP code');
    });
  }

  app.addEventListener('submit', function (e) {
    if (e.target.matches('[data-fix-form]')) {
      e.preventDefault();
      var item = state.fixable[Number(e.target.item.value)];
      var actual = String(e.target.price.value || '').replace(/[$\s]/g, '');
      var noDeals = e.target.nodeals.checked;
      var factor = actual === '' ? 1 : B.factorFrom(item, actual);
      if (factor == null) {
        var bad = e.target.querySelector('.here-fix-error') || e.target.appendChild(document.createElement('p'));
        bad.className = 'here-note here-fix-error';
        bad.textContent = 'That doesn\u2019t look like this item\u2019s price. Check the number and try again.';
        return;
      }
      setAdjust({ factor: factor, noDeals: noDeals, item: actual === '' ? null : item.title,
                  actual: actual === '' ? null : Number(actual), at: Date.now() });
      return render(chainScreen());
    }
    if (!e.target.matches('[data-zip-form]')) return;
    e.preventDefault();
    searchZip(String(e.target.zip.value || '').trim());
  });

  app.addEventListener('click', function (e) {
    var el = e.target.closest('button');
    if (!el) return;
    if (el.dataset.brand) {
      var picked = el.dataset.place != null && state.lastPlaces ? state.lastPlaces[Number(el.dataset.place)] : null;
      // Far-away picks keep the store (for its price corrections) but not
      // the "You're at ... away" header.
      var place = picked ? Object.assign({}, picked, el.dataset.inside ? {} : { distance: null, address: null }) : null;
      return openChain(el.dataset.brand, place);
    }
    if (el.dataset.goal) { state.goal = el.dataset.goal; savePrefs(); return redraw(); }
    if (el.dataset.budget) { state.budget = Number(el.dataset.budget); savePrefs(); return redraw(); }
    if (el.dataset.daypart) { state.daypart = el.dataset.daypart; return redraw(); }
    if (el.dataset.action === 'area' && state.near) return openArea();
    if (el.dataset.action === 'chain' && state.items) { state.screen = 'chain'; return render(chainScreen()); }
    if (el.dataset.action === 'send-photo' && state.photo) return sendPhoto();
    if (el.dataset.confirm != null && state.photo) { state.photo.matches[Number(el.dataset.confirm)].confirmed = true; return redraw(); }
    if (el.dataset.reject != null && state.photo) {
      var m = state.photo.matches[Number(el.dataset.reject)];
      m.item = null; m.method = null;
      return redraw();
    }
    if (el.dataset.action === 'locate') return locate();
    if (el.dataset.action === 'reset-adjust') { setAdjust(null); return render(chainScreen()); }
    if (el.dataset.action === 'switch') {
      history.replaceState(null, '', location.pathname);
      return showPicker('Pick a chain', 'Where are you?');
    }
  });

  app.addEventListener('change', function (e) {
    var input = e.target;
    if (!input.matches || !input.matches('input[data-photo]') || !input.files || !input.files[0]) return;
    readPhoto(input.dataset.photo, input.files[0]);
  });

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/here/sw.js', { scope: '/here/' }).catch(function () {});
  }

  // ?chain=<url slug> opens a chain directly (QR codes, links from brand pages).
  var wanted = new URLSearchParams(location.search).get('chain');
  var bySlugParam = BRANDS.filter(function (b) { return b.url_slug === wanted || b.slug === wanted; })[0];
  if (bySlugParam) openChain(bySlugParam.slug);
  else locate();
})();
