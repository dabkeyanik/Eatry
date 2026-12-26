// Client-side metric toggle. Every metric's table is already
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
      if (panel.hasAttribute('data-sortable')) sortPanel(panel, metric);
      else panel.classList.toggle('active', panel.dataset.metric === metric);
    });
  });
});

// A data-sortable panel is one table for every metric: each row has its
// rank under each one (data-rank-<metric>) and all four values, of which
// CSS shows the panel's current metric. Re-order rows by that rank; a row
// with no rank under it (no value) is hidden.
function sortPanel(panel, metric) {
  panel.dataset.metric = metric;
  var attr = 'data-rank-' + metric;
  var body = panel.querySelector('tbody');
  var rows = Array.prototype.slice.call(body.rows);
  rows.sort(function (a, b) {
    var ra = a.hasAttribute(attr) ? Number(a.getAttribute(attr)) : Infinity;
    var rb = b.hasAttribute(attr) ? Number(b.getAttribute(attr)) : Infinity;
    return ra - rb;
  });
  rows.forEach(function (row) {
    var ranked = row.hasAttribute(attr);
    row.classList.toggle('unranked', !ranked);
    row.cells[0].textContent = ranked ? row.getAttribute(attr) : '';
    body.appendChild(row);
  });
}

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
