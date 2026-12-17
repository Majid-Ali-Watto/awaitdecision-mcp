// Sets the theme before the first paint, so the page never flashes the wrong colours. Loaded as a blocking script
// from <head>; it is a file rather than inline so the Content-Security-Policy can forbid inline scripts.
(() => {
  const pref = localStorage.getItem('awaitdecision-theme') || 'system';
  const dark = pref === 'dark' || (pref === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
})();
