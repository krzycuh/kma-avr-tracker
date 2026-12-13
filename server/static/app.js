// Mapa z trasa trackera: pobiera /api/positions i odswieza sie co minute.
(function () {
  "use strict";

  var REFRESH_MS = 60000;
  var statusEl = document.getElementById("status");
  var map = L.map("map").setView([52.0, 19.5], 6);   // Polska, dopoki nie ma danych
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap"
  }).addTo(map);

  var track = L.polyline([], { color: "#2563eb", weight: 3 }).addTo(map);
  var marker = null;
  var firstLoad = true;

  function formatTime(iso) {
    var d = new Date(iso);
    return isNaN(d.getTime()) ? iso : d.toLocaleString("pl-PL");
  }

  function render(positions) {
    if (positions.length === 0) {
      statusEl.textContent = "Brak zapisanych pozycji.";
      return;
    }
    var points = positions.map(function (p) { return [p.lat, p.lon]; });
    var last = positions[positions.length - 1];
    track.setLatLngs(points);
    if (marker === null) {
      marker = L.marker(points[points.length - 1]).addTo(map);
    } else {
      marker.setLatLng(points[points.length - 1]);
    }
    marker.bindPopup(formatTime(last.t));
    statusEl.textContent = "Ostatnia pozycja: " + formatTime(last.t) + " · " +
      last.lat.toFixed(6) + ", " + last.lon.toFixed(6) + " · punktów: " + positions.length;
    if (firstLoad) {
      if (points.length > 1) {
        map.fitBounds(track.getBounds(), { padding: [30, 30], maxZoom: 16 });
      } else {
        map.setView(points[0], 15);
      }
      firstLoad = false;
    }
  }

  function load() {
    fetch("/api/positions", { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) { throw new Error("HTTP " + r.status); }
        return r.json();
      })
      .then(render)
      .catch(function (e) { statusEl.textContent = "Błąd pobierania pozycji: " + e.message; });
  }

  load();
  setInterval(load, REFRESH_MS);
})();
