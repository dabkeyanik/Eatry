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
