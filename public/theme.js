// Applies the saved or system theme before the first paint. Loaded synchronously from index.html.
(function () {
  var colors = { paper: '#f7f6f1', midnight: '#0d1211', sepia: '#f3ebdc' };
  var t = null;
  try {
    t = localStorage.getItem('seedhi-theme');
  } catch (e) {
    t = null;
  }
  if (!colors[t])
    t = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'midnight' : 'paper';
  document.documentElement.setAttribute('data-theme', t);
  var meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', colors[t]);
})();
