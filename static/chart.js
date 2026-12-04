// Bar chart tooltips: hover or tap a bar, or focus the chart and use the arrow keys.
(function () {
  var tip = document.querySelector('.chart-tip');
  if (!tip) return;
  function label(bar) { var t = bar.querySelector('title'); return t ? t.textContent : ''; }
  function show(bar) {
    var r = bar.getBoundingClientRect();
    tip.textContent = label(bar);
    tip.style.left = (r.left + r.width / 2) + 'px';
    tip.style.top = Math.max(r.top, 30) + 'px';
    tip.hidden = false;
  }
  function hide() { tip.hidden = true; }
  document.querySelectorAll('svg.chart').forEach(function (svg) {
    var bars = Array.prototype.slice.call(svg.querySelectorAll('rect.bar'));
    if (!bars.length) return;
    svg.setAttribute('tabindex', '0');
    var current = -1;
    function select(i) {
      if (current >= 0) bars[current].classList.remove('is-active');
      current = Math.max(0, Math.min(bars.length - 1, i));
      bars[current].classList.add('is-active');
      show(bars[current]);
    }
    svg.addEventListener('mousemove', function (e) {     // the nearest bar to the pointer, so thin bars are easy to hit
      var best = 0, dist = Infinity;
      bars.forEach(function (b, i) { var r = b.getBoundingClientRect(), d = Math.abs(e.clientX - (r.left + r.width / 2)); if (d < dist) { dist = d; best = i; } });
      select(best);
    });
    svg.addEventListener('mouseleave', function () { if (current >= 0) bars[current].classList.remove('is-active'); current = -1; hide(); });
    svg.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); select(current < 0 ? bars.length - 1 : current + (e.key === 'ArrowRight' ? 1 : -1)); }
      if (e.key === 'Escape') { hide(); }
    });
    svg.addEventListener('blur', hide);
  });
  window.addEventListener('scroll', hide, { passive: true });
})();
