// Service worker for /here/ only (registered with scope /here/).
//
// Network first for everything it handles, falling back to the last copy
// it saw, so the walk-in page still opens with no signal inside a store.
// Menu data isn't cached here: here.js keeps the last menu per chain in
// localStorage and labels it with when it was saved.
var CACHE = 'eatry-here-v3';
var SHELL = ['/here/', '/here.js', '/photo.js', '/styles.css', '/deals.js',
             '/fonts/DMSans-Variable.woff2', '/fonts/JetBrainsMono-Variable.woff2'];

self.addEventListener('install', function (event) {
  event.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(SHELL); }));
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; })
      .map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  event.respondWith(fetch(req).then(function (res) {
    if (res.ok) {
      var copy = res.clone();
      caches.open(CACHE).then(function (c) {
        // Store /here/?chain=x under /here/ so any chain opens offline.
        c.put(new URL(req.url).pathname === '/here/' ? '/here/' : req, copy);
      });
    }
    return res;
  }).catch(function () {
    var path = new URL(req.url).pathname;
    // Scripts and CSS are linked as /here.js?v=<hash>: offline, any cached
    // copy of the file will do.
    return caches.match(path === '/here/' ? '/here/' : req, { ignoreSearch: path !== '/here/' });
  }));
});
