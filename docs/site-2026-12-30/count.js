
/* What this site counts, and all of it: that this page was read to its end, about how long it was open, which link out of
   the site was followed, and which video was started. No cookie, nothing stored, no identifier, no other company. The
   numbers are added up by the day from the web server's log. A browser that asks not to be tracked sends none of it.
   In words: privacy.html. The program that adds it up is in the public repository, docs/site-2026-12-30/. */
(function () {
  if (navigator.globalPrivacyControl || navigator.doNotTrack === '1' || !/^http/.test(location.protocol)) return;
  var page = location.pathname.split('/').pop() || 'index.html', sent = {}, open = 0, since = document.hidden ? 0 : Date.now();
  function count(what, which) {
    var k = what + (which || ''); if (sent[k]) return; sent[k] = 1;
    try { fetch('assets/count.txt?what=' + what + '&page=' + encodeURIComponent(page) + (which ? '&which=' + encodeURIComponent(which) : ''),
      { keepalive: true, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' }).catch(function () {}); } catch (e) {}
  }
  function end() { if (innerHeight + scrollY >= document.documentElement.scrollHeight - 700) { removeEventListener('scroll', end); count('read'); } }
  addEventListener('scroll', end, { passive: true }); addEventListener('load', function () { setTimeout(end, 3000); });
  document.addEventListener('visibilitychange', function () { if (document.hidden) { if (since) open += Date.now() - since; since = 0; } else since = Date.now(); });
  addEventListener('pagehide', function () { var s = (open + (since ? Date.now() - since : 0)) / 1000; count('time', s < 10 ? 'under 10 s' : s < 60 ? '10 to 60 s' : s < 300 ? '1 to 5 min' : 'over 5 min'); });
  document.addEventListener('click', function (e) { var a = e.target.closest && e.target.closest('a[href^="http"]'); if (a && a.host !== location.host) count('out', (a.host + a.pathname).slice(0, 150)); });
  document.addEventListener('play', function (e) { var u = e.target.currentSrc; if (u) count('play', u.split('/').pop()); }, true);
})();
