// Client-side metric toggle. All three metrics' tables are already
// present in the page HTML (see generate.py) so a crawler sees every
// number regardless of JS -- this only controls which one is *visible*.
document.querySelectorAll('.metric-toggle').forEach(function (toggle) {
  toggle.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-metric]');
    if (!button) return;
    var metric = button.dataset.metric;
    toggle.querySelectorAll('button').forEach(function (b) {
      b.classList.toggle('active', b === button);
    });
    document.querySelectorAll('.metric-panel').forEach(function (panel) {
      panel.classList.toggle('active', panel.dataset.metric === metric);
    });
  });
});

// Client-side row filter. Every row is already server-rendered (see
// render_filter_input() in generate.py) -- this only hides non-matching
// rows by text content. Applied to every metric panel in scope at once
// (not just the currently-visible one) so the filter stays in effect when
// the metric toggle above is switched, with no need to re-run it there.
document.querySelectorAll('.table-filter').forEach(function (input) {
  var scope = document.querySelector(input.dataset.filterScope);
  if (!scope) return;
  input.addEventListener('input', function () {
    var query = input.value.trim().toLowerCase();
    scope.querySelectorAll('.metric-panel').forEach(function (panel) {
      var visible = 0;
      panel.querySelectorAll('tbody tr').forEach(function (row) {
        var match = !query || row.textContent.toLowerCase().indexOf(query) !== -1;
        row.style.display = match ? '' : 'none';
        if (match) visible++;
      });
      var notice = panel.querySelector('.filter-empty-state');
      if (notice) notice.hidden = !(query && visible === 0);
    });
  });
});

// Stale-data notice. Pages are generated from the database by a nightly
// job; if that job stops, the numbers silently age. The footer carries the
// generation date, and if it's more than 10 days old a notice goes up top
// so the page never claims fresher data than it has.
(function () {
  var note = document.querySelector('.stale-note[data-generated]');
  if (!note) return;
  var parts = note.dataset.generated.split('-').map(Number);
  var generated = new Date(parts[0], parts[1] - 1, parts[2]);
  var days = Math.floor((Date.now() - generated.getTime()) / 86400000);
  if (!(days > 10)) return;
  var banner = document.createElement('div');
  banner.className = 'stale-banner';
  banner.setAttribute('role', 'status');
  banner.textContent = 'Heads up: these numbers were last refreshed ' + days +
    ' days ago (' + note.dataset.generated + '). Prices and deals may have changed.';
  document.body.insertBefore(banner, document.body.firstChild);
})();
