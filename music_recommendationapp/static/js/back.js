// Points the back arrow at the page opened before this one.
// The list of opened pages starts again on a home page and after login or logout.
(function () {
  var arrow = document.querySelector('.tm-back');
  if (!arrow) return;
  var home = arrow.getAttribute('href');

  function load() {
    try {
      var saved = JSON.parse(sessionStorage.getItem('tm-trail'));
      if (saved && saved.area === arrow.dataset.area && Array.isArray(saved.pages)) return saved.pages;
    } catch (e) { /* storage is off or damaged: the arrow leads home */ }
    return [];
  }
  function save(pages) {
    try {
      sessionStorage.setItem('tm-trail', JSON.stringify({ area: arrow.dataset.area, pages: pages.slice(-50) }));
    } catch (e) { /* see above */ }
  }
  function path(address) { return address.split('?')[0]; }

  // pageshow also runs when the browser's own back button brings a page back.
  window.addEventListener('pageshow', function () {
    var pages = arrow.hidden ? [] : load();
    var seen = pages.map(path).indexOf(location.pathname);
    if (seen > -1) pages = pages.slice(0, seen);
    arrow.href = pages.length ? pages[pages.length - 1] : home;
    save(pages.concat(location.pathname + location.search));
  });

  // A form that was sent is finished, so the arrow should not return to it.
  document.addEventListener('submit', function (event) {
    if (event.target.method !== 'post') return;
    setTimeout(function () {
      if (!event.defaultPrevented) save(load().filter(function (page) { return path(page) !== location.pathname; }));
    }, 0);
  });
})();