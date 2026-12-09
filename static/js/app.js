/* Small enhancements for the app shell. Plain JS, no dependencies.
   Without JavaScript every page still works: tabs show their first pane, sheets are not used,
   and a flash message simply stays on screen. */
(function () {
  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  // Segmented tabs: <div class="seg" data-tabs><button data-t="a">..</button></div> and panes with data-pane="a".
  document.addEventListener('click', function (e) {
    var tab = e.target.closest('[data-tabs] button');
    if (tab) {
      var screen = tab.closest('.screen') || document;
      all('button', tab.parentNode).forEach(function (b) { b.setAttribute('aria-selected', b === tab ? 'true' : 'false'); });
      all('[data-pane]', screen).forEach(function (p) { p.hidden = p.dataset.pane !== tab.dataset.t; });
      all('[data-bar]', screen).forEach(function (b) { b.hidden = b.dataset.bar.split(' ').indexOf(tab.dataset.t) < 0; });   // a pinned bar per tab
      return;
    }
    // Bottom sheets: a button with data-sheet="id" opens .sheet-backdrop#id; data-close or a tap outside closes it.
    var opener = e.target.closest('[data-sheet]');
    if (opener) {
      var sheet = document.getElementById(opener.dataset.sheet);
      if (sheet) sheet.classList.add('open');
      return;
    }
    var backdrop = e.target.closest('.sheet-backdrop');
    if (e.target.closest('[data-close]') || (backdrop && e.target === backdrop)) {
      all('.sheet-backdrop.open').forEach(function (s) { s.classList.remove('open'); });
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { all('.sheet-backdrop.open').forEach(function (s) { s.classList.remove('open'); }); }
  });

  // Every toast (coming soon, saved, errors) sits centered just above the pinned button bar, never over the buttons.
  // The bar's height differs from page to page, so measure it. With no bar on screen the CSS default applies.
  function placeToast(note) {
    var main = document.querySelector('.main');
    var bars = all('.actionbar').filter(function (b) { return b.offsetParent !== null; });
    note.style.bottom = '';
    if (!main || !bars.length) { return; }
    // The pinned bar is the lowest one on screen (a wide Inbox also has buttons inside its preview card).
    var lowest = bars.reduce(function (a, b) { return b.getBoundingClientRect().bottom > a.getBoundingClientRect().bottom ? b : a; });
    note.style.bottom = Math.round(main.getBoundingClientRect().bottom - lowest.getBoundingClientRect().top + 8) + 'px';
  }

  // "Coming soon": a control that is in the design but has no feature behind it. <button data-soon="Notifications">
  // shows a short message instead of doing nothing.
  var soonTimer;
  document.addEventListener('click', function (e) {
    var soon = e.target.closest('[data-soon]');
    if (!soon) { return; }
    e.preventDefault();
    var note = document.getElementById('soon-toast');
    if (!note) {
      note = document.createElement('div');
      note.id = 'soon-toast';
      note.className = 'toast';
      note.setAttribute('role', 'status');
      document.querySelector('.main').appendChild(note);
    }
    note.textContent = soon.dataset.soon + ' is coming soon.';
    note.hidden = false;
    placeToast(note);
    clearTimeout(soonTimer);
    soonTimer = setTimeout(function () { note.hidden = true; }, 4000);
  });

  // ?tab=chat opens the tab whose button has data-tab="chat" (used after sending a chat message).
  var wantTab = new URLSearchParams(location.search).get('tab');
  if (wantTab) {
    all('[data-tabs] [data-tab]').forEach(function (b) { if (b.dataset.tab === wantTab) { b.click(); } });
  }

  // Proposal form (new and edit): the "Is it balanced?" card follows the terms while they are typed, and its
  // reload button asks again. The server does the math (deals/fairness.py). A failure never blocks Send.
  var fair = document.querySelector('[data-fairness]');
  if (fair) {
    var fairTurn = 0, fairTimer;
    var fairPart = function (name) { return fair.querySelector('[data-fair-' + name + ']'); };
    var fillFairness = function () {
      clearTimeout(fairTimer);
      var turn = ++fairTurn;      // only the newest answer is shown
      var val = function (id) { return document.getElementById(id).value; };
      var failed = function (why) {
        if (turn !== fairTurn) { return; }
        fairPart('label').hidden = fairPart('blockers').hidden = fairPart('basis').hidden = true;
        fairPart('profits').textContent = '';
        fairPart('text').textContent = typeof why === 'string' ? why : 'Could not estimate fairness';
      };
      var body = new URLSearchParams({discount_percent: val('id_discount_percent'), cap: val('id_redemption_cap'),
                                      start_date: val('id_start_date'), end_date: val('id_end_date')});
      var csrf = document.querySelector('#deal-form [name=csrfmiddlewaretoken]').value;
      return fetch(fair.dataset.fairness, {method: 'POST', headers: {'X-CSRFToken': csrf}, body: body})
        .then(function (r) {          // a refused value comes back with the reason in plain words
          return r.json().then(function (d) { return r.ok ? d : Promise.reject(d.error); });
        })
        .then(function (d) {
          if (turn !== fairTurn) { return; }
          var label = fairPart('label'), profits = fairPart('profits'), blockers = fairPart('blockers');
          label.textContent = d.label;
          label.className = 'badge ' + (d.label === 'balanced' ? 'ok' : d.label === 'lopsided' ? 'warn' : 'bad');
          label.hidden = false;
          profits.textContent = '';
          [d.a, d.b].forEach(function (s) {
            var dt = document.createElement('dt'), dd = document.createElement('dd');
            dt.textContent = s.name; dd.textContent = '$' + s.profit;
            profits.appendChild(dt); profits.appendChild(dd);
          });
          fairPart('text').textContent = d.explanation + (d.note ? ' ' + d.note : '');
          blockers.textContent = d.blockers.join('. ');
          blockers.hidden = !d.blockers.length;
          fairPart('basis').textContent = d.basis;
          fairPart('basis').hidden = false;
          fairPart('assumed').hidden = !d.margin_assumed;
        })
        .catch(failed);
    };
    var fillSoon = function () {      // wait for a pause in typing
      clearTimeout(fairTimer);
      fairTimer = setTimeout(fillFairness, 400);
    };
    ['id_discount_percent', 'id_redemption_cap', 'id_start_date', 'id_end_date'].forEach(function (id) {
      var f = document.getElementById(id);
      if (f) {
        f.addEventListener('input', fillSoon);
        f.addEventListener('change', fillFairness);
      }
    });
    fairPart('refresh').addEventListener('click', function () {
      var button = this;
      button.classList.add('spinning');
      var seen = new Promise(function (done) { setTimeout(done, 600); });     // long enough to be noticed
      Promise.all([fillFairness(), seen]).then(function () { button.classList.remove('spinning'); });
    });
    fillFairness();
  }

  // Counter-offer: each row of the diff shows their value, struck through, and yours once you change the field.
  var diffRows = all('.diff .d');
  if (diffRows.length) {
    var shortDay = function (iso) {
      var d = new Date(iso + 'T00:00:00');
      return isNaN(d) ? iso : d.toLocaleDateString('en-US', {month: 'short', day: 'numeric'});
    };
    var paint = function (row, oldText, newText) {
      var label = row.firstElementChild.cloneNode(true);
      row.textContent = '';
      row.appendChild(label);
      row.classList.toggle('changed', oldText !== newText);
      if (oldText === newText) {
        var same = document.createElement('span'), tag = document.createElement('span');
        same.textContent = oldText; tag.textContent = 'same';
        row.appendChild(same); row.appendChild(tag);
      } else {
        var del = document.createElement('del'), ins = document.createElement('ins');
        del.textContent = oldText; ins.textContent = newText;
        row.appendChild(del); row.appendChild(ins);
      }
    };
    var refresh = function () {
      diffRows.forEach(function (row) {
        if (row.hasAttribute('data-diff-dates')) {
          var o = row.dataset.orig.split('|');
          var start = document.getElementById('id_start_date').value, end = document.getElementById('id_end_date').value;
          paint(row, shortDay(o[0]) + ' \u2013 ' + shortDay(o[1]), shortDay(start) + ' \u2013 ' + shortDay(end));
        } else {
          var f = document.getElementById(row.dataset.diff), suffix = row.dataset.suffix || '';
          paint(row, row.dataset.orig + suffix, f.value + suffix);
        }
      });
    };
    var dealFormEl = document.getElementById('deal-form');
    if (dealFormEl) { dealFormEl.addEventListener('input', refresh); refresh(); }
  }

  // Toast from Django messages: hides after 5 seconds, or on tap. Errors stay until tapped.
  var toast = document.querySelector('[data-toast]');
  if (toast) {
    placeToast(toast);
    toast.addEventListener('click', function () { toast.hidden = true; });
    if (!toast.hasAttribute('data-keep')) setTimeout(function () { toast.hidden = true; }, 5000);
  }

  // Shared by the two AI buttons: POST, read the JSON reply, report a failure in plain words.
  function postJson(url, csrf, body) {
    return fetch(url, {method: 'POST', headers: {'X-CSRFToken': csrf}, body: body})
      .then(function (r) { return r.json().then(function (d) { return {ok: r.ok, data: d}; }); });
  }

  // Loading and error states for the AI buttons: a spinner while waiting, bold red text when it failed.
  function setStatus(el, text, state) {
    el.textContent = text;
    el.classList.toggle('busy', state === 'busy');
    el.classList.toggle('failed', state === 'failed');
  }

  // My shop, Account: pick a shop (a chip or its bars) and what the chart shows.
  document.addEventListener('click', function (e) {
    var box = e.target.closest('[data-dealings]');
    if (!box) { return; }
    var metric = e.target.closest('[data-metric]'), pick = e.target.closest('[data-pick]');
    if (metric) {
      all('[data-metric]', box).forEach(function (b) { b.setAttribute('aria-pressed', b === metric ? 'true' : 'false'); });
      all('[data-chart]', box).forEach(function (c) { c.hidden = c.dataset.chart !== metric.dataset.metric; });
    } else if (pick) {
      var id = pick.dataset.pick;
      all('.chip[data-pick]', box).forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.pick === id ? 'true' : 'false'); });
      all('.bar-row', box).forEach(function (r) { r.classList.toggle('dim', id !== 'all' && r.dataset.pick !== id); });
      all('[data-partner-card]', box).forEach(function (c) {
        c.hidden = c.getAttribute('data-partner-card') !== id;
        if (!c.hidden && id !== 'all') { c.scrollIntoView({block: 'nearest', behavior: 'smooth'}); }
      });
    }
  });

  // Offline: no service worker yet, so this only says so and hides again when the connection returns.
  var offlineNote = document.getElementById('offline-note');
  if (offlineNote) {
    var showOffline = function () { offlineNote.hidden = navigator.onLine; };
    window.addEventListener('online', showOffline);
    window.addEventListener('offline', showOffline);
    showOffline();
  }

  // Address search on the shop form: type, then pick a suggestion, which fills the hidden latitude and longitude.
  // Typing in the address or city afterwards clears them, so the map pin never disagrees with the text. A pin the
  // owner dropped on the map (static/js/pin_map.js, shown when the search cannot help) is kept while they type.
  var addressBox = document.querySelector('[data-address-search]');
  if (addressBox) {
    var shopForm = addressBox.form;
    var cityBox = shopForm.elements.city, latBox = shopForm.elements.latitude, lonBox = shopForm.elements.longitude;
    var suggestions = document.createElement('ul'), searchNote = document.createElement('span');
    suggestions.className = 'suggest';
    suggestions.setAttribute('aria-label', 'Matching addresses');
    searchNote.className = 'hint';
    searchNote.setAttribute('role', 'status');
    addressBox.parentNode.insertBefore(suggestions, addressBox.nextSibling);
    addressBox.parentNode.insertBefore(searchNote, suggestions.nextSibling);
    if (latBox.value) { searchNote.textContent = 'Location set.'; }
    var searchTimer, searchTurn = 0;
    var tellMap = function (name) { addressBox.dispatchEvent(new CustomEvent(name)); };
    var clearPick = function () {
      if (!shopForm.dataset.pinned) { latBox.value = ''; lonBox.value = ''; }
    };
    // A new shop: picking a business also sets the category, until the owner chooses one.
    var categoryBox = shopForm.elements.category, categoryNote = null;
    if (addressBox.hasAttribute('data-fill-category')) {
      var firstCategory = categoryBox.value;
      categoryNote = document.createElement('span');
      categoryNote.className = 'hint';
      categoryNote.setAttribute('role', 'status');
      categoryBox.parentNode.appendChild(categoryNote);
      categoryBox.addEventListener('change', function () {
        categoryNote.textContent = '';
        categoryNote = null;
      });
    }
    // The typing search sometimes knows only the street. Then ask once for the exact house.
    var findExact = function (place, turn) {
      var streetOnly = function () {
        if (turn !== searchTurn) { return; }
        searchNote.textContent = 'Only the street was found, so your map pin may be off.';
        tellMap('address-pin');
      };
      searchNote.textContent = 'Finding the exact spot...';
      var query = new URLSearchParams({address: place.address, city: place.city, state: place.state});
      fetch(addressBox.dataset.addressExact + '?' + query)
        .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
        .then(function (d) {
          if (turn !== searchTurn) { return; }     // the owner has typed or picked something else since
          if (!d.position) { streetOnly(); return; }
          latBox.value = d.position.lat;
          lonBox.value = d.position.lon;
          searchNote.textContent = 'Location set.';
        })
        .catch(streetOnly);
    };
    var choose = function (place) {
      addressBox.value = place.address;
      if (place.city) { cityBox.value = place.city; }
      tellMap('address-found');
      latBox.value = place.lat;
      lonBox.value = place.lon;
      if (categoryNote) {
        categoryBox.value = place.category || firstCategory;
        categoryNote.textContent = place.category ? 'Category set from the map. Change it if that is wrong.' : '';
      }
      suggestions.textContent = '';
      searchNote.textContent = 'Location set.';
      searchTurn += 1;
      if (place.approximate) { findExact(place, searchTurn); }
    };
    var showMatches = function (places) {
      searchNote.textContent = places.length
        ? 'Choose your address. Data \u00a9 OpenStreetMap contributors.'
        : 'No match. Add the city, or try the street name.';
      if (places.length && document.body.hasAttribute('data-geoapify')) {      // the credit Geoapify's free plan asks for
        var link = document.createElement('a');
        link.href = 'https://www.geoapify.com/';
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = 'Geoapify';
        searchNote.appendChild(document.createTextNode(' Powered by '));
        searchNote.appendChild(link);
      }
      if (places.length) {                   // a choice is on offer, so a dropped pin gives way to it
        tellMap('address-found');
        clearPick();
      }
      places.forEach(function (place) {
        var item = document.createElement('li'), button = document.createElement('button');
        button.type = 'button';
        button.textContent = place.label;      // textContent, so map data can never run as HTML
        button.addEventListener('click', function () { choose(place); });
        item.appendChild(button);
        suggestions.appendChild(item);
      });
    };
    addressBox.addEventListener('input', function () {
      var text = addressBox.value.trim(), turn = ++searchTurn;
      clearPick();
      clearTimeout(searchTimer);
      suggestions.textContent = '';
      searchNote.textContent = '';
      if (text.length < 4) { return; }
      searchTimer = setTimeout(function () {       // wait for a pause in typing, to be fair to the free service
        searchNote.textContent = 'Searching...';
        fetch(addressBox.dataset.addressSearch + '?q=' + encodeURIComponent(text))
          .then(function (r) { return r.json().then(function (d) { return {ok: r.ok, data: d}; }); })
          .then(function (res) {
            if (turn !== searchTurn) { return; }   // the text changed while this search was running
            if (!res.ok) {
              searchNote.textContent = res.data.error;
              tellMap('address-pin');
              return;
            }
            showMatches(res.data.results);
          })
          .catch(function () {
            if (turn !== searchTurn) { return; }
            searchNote.textContent = 'Could not search. Try again.';
            tellMap('address-pin');
          });
      }, 500);
    });
    cityBox.addEventListener('input', function () {
      if (shopForm.dataset.pinned) { return; }
      clearPick();
      searchTurn += 1;
      suggestions.textContent = '';
      searchNote.textContent = 'Type in the address box to choose your address again.';
    });
  }

  // "Draft with AI" on the new-deal form.
  var draftButton = document.getElementById('ai-draft');
  if (draftButton) {
    var draftStatus = document.getElementById('ai-status');
    var dealForm = document.getElementById('deal-form');
    draftButton.addEventListener('click', function () {
      setStatus(draftStatus, 'Drafting...', 'busy');
      var csrf = dealForm.querySelector('[name=csrfmiddlewaretoken]').value;
      postJson(draftButton.dataset.url, csrf, new URLSearchParams({recipient_id: draftButton.dataset.recipient}))
        .then(function (res) {
          if (!res.ok) { setStatus(draftStatus, res.data.error || 'Could not draft.', 'failed'); return; }
          var terms = res.data.terms;
          Object.keys(terms).forEach(function (key) {
            var el = document.getElementById('id_' + key);
            if (el) { el.value = terms[key]; }
          });
          document.getElementById('id_message').value = res.data.message;
          // Filling a field from here fires no event, so ask the fairness card to look again.
          document.getElementById('id_discount_percent').dispatchEvent(new Event('change'));
          var src = (res.data.sources && res.data.sources.length) ? ' Grounded in playbook: ' + res.data.sources.join(', ') + '.' : '';
          setStatus(draftStatus, res.data.source === 'ai'
            ? 'Draft filled in.' + src + ' Review and edit before sending.'
            : 'Starting terms filled in (' + res.data.reason + '). Review before sending.');
        })
        .catch(function () { setStatus(draftStatus, 'Could not draft. Try again.', 'failed'); });
    });
  }

  // "Explain this deal" on the summary page.
  var coachButton = document.getElementById('coach-btn');
  if (coachButton) {
    var coachStatus = document.getElementById('coach-status');
    coachButton.addEventListener('click', function () {
      setStatus(coachStatus, 'Thinking...', 'busy');
      postJson(coachButton.dataset.url, coachButton.dataset.csrf)
        .then(function (res) {
          if (!res.ok) { setStatus(coachStatus, res.data.error || 'Could not explain.', 'failed'); return; }
          setStatus(coachStatus, '');
          document.getElementById('coach-text').textContent = res.data.explanation;
          document.getElementById('coach-source').textContent = res.data.source === 'ai'
            ? 'The comparison is written by the app. The suggestion is written by AI.'
            : 'Built-in explanation (' + res.data.reason + ')';
          document.getElementById('coach-out').hidden = false;
        })
        .catch(function () { setStatus(coachStatus, 'Could not explain. Try again.', 'failed'); });
    });
  }

  // Copy link: <button data-copy="https://..." data-copy-status="id">. If the browser will not let the page use the
  // clipboard (some browsers on plain http), show the link selected in <input id="..." data-copy-fallback> instead.
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-copy]');
    if (!btn) { return; }
    var status = document.getElementById(btn.dataset.copyStatus);
    var fallback = document.querySelector('[data-copy-fallback]');
    function done() { if (status) { status.textContent = 'Link copied.'; } }
    function manual() {
      if (fallback) {
        fallback.hidden = false;
        fallback.closest('.qr-page').classList.add('qr-manual');
        fallback.focus(); fallback.select();
      }
      if (status) { status.textContent = 'Press and hold the link to copy it.'; }
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(btn.dataset.copy).then(done, manual);
    } else { manual(); }
  });

  // Print button: <button data-print>.
  document.addEventListener('click', function (e) {
    if (e.target.closest('[data-print]')) { window.print(); }
  });

  // Counter card preview: shrink it to fit the screen so the page does not scroll. Printing is never shrunk (card.css).
  function fitCard() {
    var sheet = document.querySelector('.card-sheet');
    var area = sheet && sheet.closest('.scroll');
    if (!area) { return; }
    sheet.style.zoom = 1;
    var style = getComputedStyle(area);
    var room = area.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
    if (sheet.offsetHeight > room) { sheet.style.zoom = Math.max(0.5, room / sheet.offsetHeight); }
  }
  window.addEventListener('load', fitCard);
  window.addEventListener('resize', fitCard);
})();
