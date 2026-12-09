/* "Drop a pin" on the shop form (Leaflet + OpenStreetMap tiles), for when the address search
   cannot give an exact spot. static/js/app.js sends the address box two events:
     'address-pin'    the search failed, or knows the street only: show the map
     'address-found'  there are suggestions to choose from: put the map away
   A tap fills the hidden latitude and longitude and marks the form as pinned, so that
   typing does not clear them. Loaded before app.js. No tiles are fetched until it is shown. */
(function () {
  'use strict';
  var box = document.querySelector('[data-address-search]');
  if (!box || !window.L) { return; }      // Leaflet did not load: the form saves as it did before
  var form = box.form, latBox = form.elements.latitude, lonBox = form.elements.longitude;
  var css = getComputedStyle(document.documentElement);
  function token(name) { return css.getPropertyValue(name).trim(); }
  var wrap, hint, map, marker;

  function unmark() {
    if (marker) { marker.remove(); marker = null; }
  }

  function mark(spot) {
    unmark();
    marker = L.circleMarker(spot, { radius: 10, color: token('--bg'), weight: 2, fillColor: token('--ink'), fillOpacity: 1 }).addTo(map);
  }

  function build() {
    wrap = document.createElement('div');
    wrap.className = 'pin-map';
    hint = document.createElement('span');
    hint.className = 'hint';
    hint.setAttribute('role', 'status');
    var view = document.createElement('div');
    view.className = 'pin-map-view';
    view.setAttribute('aria-label', 'Map for placing your shop');
    wrap.appendChild(hint);
    wrap.appendChild(view);
    box.parentNode.appendChild(wrap);
    var credit = document.body.hasAttribute('data-geoapify')      // the site uses Geoapify, whose free plan asks for this link
        ? ' \u00b7 Powered by <a href="https://www.geoapify.com/" target="_blank" rel="noopener">Geoapify</a>' : '';
    map = L.map(view, { attributionControl: false, scrollWheelZoom: false });
    L.control.attribution({ prefix: false }).addTo(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      referrerPolicy: 'origin',   // OpenStreetMap refuses tiles that arrive with no Referer; the site-wide policy sends none
      attribution: '© OpenStreetMap contributors' + credit
    }).addTo(map);
    map.on('click', function (e) {
      var spot = e.latlng.wrap();
      latBox.value = spot.lat.toFixed(6);
      lonBox.value = spot.lng.toFixed(6);
      form.dataset.pinned = 'true';
      mark(spot);
      hint.textContent = 'Pin set. Tap again to move it.';
    });
    // The form can be inside a closed sheet, where the map has no size yet.
    if (window.ResizeObserver) { new ResizeObserver(function () { map.invalidateSize(); }).observe(view); }
  }

  function show() {
    if (form.dataset.pinned) { return; }      // already placed by hand: leave it
    if (!map) { build(); }
    wrap.hidden = false;
    var spot = latBox.value ? [Number(latBox.value), Number(lonBox.value)] : null;
    map.setView(spot || box.dataset.mapCenter.split(',').map(Number), spot ? 18 : 15);
    if (spot) { mark(spot); } else { unmark(); }
    hint.textContent = spot ? 'Tap the map to place your shop exactly.' : 'Tap the map to drop a pin on your shop.';
  }

  box.addEventListener('address-pin', show);
  box.addEventListener('address-found', function () {
    delete form.dataset.pinned;
    unmark();
    if (wrap) { wrap.hidden = true; }
  });
  // New text clears an unpinned position (app.js), so its marker goes too.
  [box, form.elements.city].forEach(function (field) {
    field.addEventListener('input', function () { if (!form.dataset.pinned) { unmark(); } });
  });
  if (box.hasAttribute('data-search-down')) { show(); }
}());
