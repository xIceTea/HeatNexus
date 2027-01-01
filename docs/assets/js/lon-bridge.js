// Installationsseite der LON-Bridge: das Manifest abfragen und erst mit Firmware
// die Taste zeigen. Die Installation selbst übernehmen die ESP Web Tools.
(function () {
  "use strict";

  var karte = document.querySelector(".installation");
  if (!karte) return;
  var adresse = karte.getAttribute("data-manifest");

  function zeigen(text) {
    karte.querySelector(".installation-lage").textContent = text;
  }

  fetch(adresse, { cache: "no-cache" })
    .then(function (antwort) {
      if (antwort.status === 404) return null;
      if (!antwort.ok) throw new Error(String(antwort.status));
      return antwort.json();
    })
    .then(function (manifest) {
      if (!manifest) return zeigen(karte.getAttribute("data-fehlt"));
      return import(karte.getAttribute("data-werkzeug")).then(function () {
        var taste = karte.querySelector("esp-web-install-button");
        taste.manifest = adresse;
        taste.hidden = false;
        zeigen("Version " + manifest.version);
      });
    })
    .catch(function () {
      zeigen(karte.getAttribute("data-netz"));
    });
})();
