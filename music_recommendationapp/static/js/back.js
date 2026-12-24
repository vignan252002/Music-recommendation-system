// Makes the back arrow go exactly one page back, to the page opened before this one.
// The list of opened pages starts again on a home page and after login or logout.
(function () {
  var arrow = document.querySelector('.tm-back');
  if (!arrow) return;
  var home = arrow.getAttribute('href');
  var user = arrow.dataset.user;

  function load() {
    try {
      var saved = JSON.parse(sessionStorage.getItem('tm-trail'));
      if (saved && saved.user === user && Array.isArray(saved.pages)) return saved;
    } catch (e) { /* storage is off or damaged: the arrow leads home */ }
    return { pages: [] };
  }
  function save(pages, goingBack) {
    try {
      sessionStorage.setItem('tm-trail', JSON.stringify({ user: user, pages: pages.slice(-50), goingBack: goingBack }));
    } catch (e) { /* see above */ }
  }
  function path(address) { return address.split('?')[0]; }

  // pageshow also runs when the browser's own back button brings a page back.
  window.addEventListener('pageshow', function (event) {
    var saved = load();
    var pages = arrow.hidden ? [] : saved.pages;
    var entry = performance.getEntriesByType('navigation')[0];
    var paths = pages.map(path);
    var last = paths.length - 1;
    if (saved.goingBack || event.persisted || (entry && entry.type === 'back_forward')) {
      // Going back: drop this page and everything after it. If the site sent us
      // to a different page instead, that page takes the place of the last one.
      var found = paths.lastIndexOf(location.pathname);
      pages = pages.slice(0, found > -1 ? found : Math.max(last, 0));
    } else if (paths[last] === location.pathname) {
      pages = pages.slice(0, last); // the same page again, such as a reload or a new search
    }
    arrow.href = pages.length ? pages[pages.length - 1] : home;
    save(pages.concat(location.pathname + location.search), false);
  });

  arrow.addEventListener('click', function (event) {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return; // opens in a new tab
    save(load().pages.slice(0, -1), true);
  });
})();