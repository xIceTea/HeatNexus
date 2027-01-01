// Installationsseite der LON-Bridge: je Board das Manifest abfragen und erst mit
// Firmware die Taste zeigen. Die Installation selbst übernehmen die ESP Web Tools.
(function () {
  "use strict";

  var boards = document.querySelector(".boards");
  if (!boards) return;

  function zeigen(board, text) {
    board.querySelector(".board-lage").textContent = text;
  }

  boards.querySelectorAll(".board").forEach(function (board) {
    var adresse = board.getAttribute("data-manifest");
    fetch(adresse, { cache: "no-cache" })
      .then(function (antwort) {
        if (antwort.status === 404) return null;
        if (!antwort.ok) throw new Error(String(antwort.status));
        return antwort.json();
      })
      .then(function (manifest) {
        if (!manifest) return zeigen(board, boards.getAttribute("data-fehlt"));
        return import(boards.getAttribute("data-werkzeug")).then(function () {
          var taste = board.querySelector("esp-web-install-button");
          taste.manifest = adresse;
          taste.hidden = false;
          zeigen(board, "Version " + manifest.version);
        });
      })
      .catch(function () {
        zeigen(board, boards.getAttribute("data-netz"));
      });
  });
})();
