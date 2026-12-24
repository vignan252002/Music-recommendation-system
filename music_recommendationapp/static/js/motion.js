// Cards tilt towards the pointer and the admin numbers count up. The rest of the movement is in motion.css.
(function () {
  'use strict';
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  if (matchMedia('(hover: hover)').matches) {
    document.querySelectorAll('.tm-album, .tm-cards .tm-song, .tm-tiles a').forEach(function (card) {
      card.classList.add('tm-tilt');
      card.addEventListener('pointermove', function (event) {
        var box = card.getBoundingClientRect();
        var x = (event.clientX - box.left) / box.width;
        var y = (event.clientY - box.top) / box.height;
        card.style.setProperty('--rx', ((x - .5) * 14).toFixed(1));
        card.style.setProperty('--ry', ((.5 - y) * 14).toFixed(1));
        card.style.setProperty('--mx', (x * 100).toFixed(0) + '%');
        card.style.setProperty('--my', (y * 100).toFixed(0) + '%');
      });
    });
  }

  document.querySelectorAll('.tm-counts strong').forEach(function (place) {
    var text = place.textContent;
    var total = Number(text);
    if (!Number.isInteger(total) || total < 2) return;
    var start = performance.now();
    (function step(now) {
      var part = Math.min(Math.max(now - start, 0) / 900, 1);
      place.textContent = part < 1 ? Math.round(total * (1 - Math.pow(1 - part, 3))) : text;
      if (part < 1) requestAnimationFrame(step);
    })(start);
  });
})();
