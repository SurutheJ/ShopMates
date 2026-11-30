/* Deal Radar: look for nearby places on OpenStreetMap from the browser, after the page is shown.
   The free service can take half a minute, so the web server does not wait for it. The reply is
   posted to the server, which checks and saves it and sends back the new list. Details of where
   to ask are in the data attributes of #radar-search; without it there is nothing to do. */
(function () {
  'use strict';
  var note = document.getElementById('radar-search');
  var map = document.getElementById('radar-map');
  if (!note || !map || !window.fetch || !window.AbortController) { return; }
  var ask = note.dataset;
  var WAIT = 60000;                 // give up after a minute
  var REST = 10 * 60 * 1000;        // after a failure, leave the service alone for ten minutes
  var memory = 'radar-failed:' + ask.query;
  var leaving = false;              // moving to another page cancels the request: that is not a failure
  window.addEventListener('pagehide', function () { leaving = true; });

  function showFailed() {
    if (note.hasAttribute('data-have-saved')) { note.hidden = true; return; }   // older places are on screen
    note.className = 'banner';
    note.textContent = ask.failed;
  }

  function failedRecently() {
    try { return Date.now() - Number(sessionStorage.getItem(memory)) < REST; } catch (e) { return false; }
  }

  function show(html) {
    var part = document.createElement('template');
    part.innerHTML = html;                       // our server's own page, with every name escaped
    var cards = part.content.getElementById('radar-cards-new');
    var list = map.parentNode;
    while (list.lastChild !== map) { list.removeChild(list.lastChild); }
    while (cards.firstChild) { list.appendChild(cards.firstChild); }
    ['radar-few', 'radar-points'].forEach(function (id) {
      document.getElementById(id).replaceWith(part.content.getElementById(id));
    });
    note.hidden = true;
    document.dispatchEvent(new CustomEvent('radar-updated'));
  }

  if (failedRecently()) { showFailed(); return; }

  var started = Date.now(), stop = new AbortController();
  var timer = setTimeout(function () { stop.abort(); }, WAIT);
  fetch(ask.url, {
    method: 'POST',
    body: new URLSearchParams({ data: ask.query }),
    referrerPolicy: 'origin',       // the service wants to know which site is asking
    signal: stop.signal
  })
    .then(function (r) { return r.ok ? r.json() : null; })
    .catch(function () { return null; })           // too slow, too busy or unreachable
    .then(function (reply) {
      clearTimeout(timer);
      if (leaving) { return; }
      return fetch(ask.save, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json',
                   'X-CSRFToken': document.querySelector('#s-radar [name=csrfmiddlewaretoken]').value },
        body: JSON.stringify({ reply: reply, ms: Date.now() - started })
      })
        .then(function (r) { return r.ok && !r.redirected ? r.text() : Promise.reject(); })
        .then(show);
    })
    .catch(function () {
      if (leaving) { return; }
      try { sessionStorage.setItem(memory, String(Date.now())); } catch (e) { /* private window */ }
      showFailed();
    });
}());
