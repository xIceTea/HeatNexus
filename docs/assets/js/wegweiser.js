// Hell oder dunkel, „Auf dieser Seite“ mit Markierung beim Lesen und der Knopf nach oben.
(function () {
  "use strict";

  var wurzel = document.documentElement;

  // ---- Hell oder dunkel ---------------------------------------------------
  // Die Wahl liegt im Browser. Ist der Speicher gesperrt, gilt sie bis zum Neuladen.
  var tonTaste = document.querySelector(".ton");
  function tonBeschriften(ton) {
    tonTaste.setAttribute("aria-label", ton === "hell" ? tonTaste.dataset.dunkel || "Dunkle Darstellung einschalten" : tonTaste.dataset.hell || "Helle Darstellung einschalten");
  }
  if (tonTaste) {
    tonBeschriften(wurzel.dataset.theme);
    tonTaste.addEventListener("click", function () {
      var ton = wurzel.dataset.theme === "hell" ? "dunkel" : "hell";
      wurzel.dataset.theme = ton;
      tonBeschriften(ton);
      try { localStorage.setItem("heatnexus.ton", ton); } catch (e) { /* nur für diesen Besuch */ }
    });
  }

  // ---- Menü am Handy ------------------------------------------------------
  var menue = document.querySelector(".menue");
  if (menue) {
    document.addEventListener("click", function (e) {
      if (menue.open && (!menue.contains(e.target) || e.target.closest("a"))) menue.open = false;
    });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !menue.open) return;
      menue.open = false;
      menue.querySelector("summary").focus();
    });
  }

  // ---- Auf dieser Seite ---------------------------------------------------
  var kasten = document.getElementById("wegweiser");
  var koepfe = kasten ? Array.prototype.slice.call(document.querySelectorAll(".aufsatz h2[id], .aufsatz h3[id]")) : [];
  var wege = [];
  if (koepfe.length > 1) {
    var liste = document.createElement("ul");
    var ohneH2 = !document.querySelector(".aufsatz h2[id]");
    koepfe.forEach(function (kopf) {
      var punkt = document.createElement("li");
      var weg = document.createElement("a");
      if (kopf.tagName === "H3" && !ohneH2) punkt.className = "unter";
      weg.href = "#" + kopf.id;
      weg.textContent = kopf.textContent.trim();
      punkt.appendChild(weg);
      liste.appendChild(punkt);
      wege.push(weg);
    });
    kasten.appendChild(liste);
    kasten.hidden = false;
    // Breit steht die Liste offen neben dem Text, schmal klappt sie über dem Text auf.
    var breit = matchMedia("(min-width: 1241px)");
    var stellen = function () { kasten.open = breit.matches; };
    stellen();
    breit.addEventListener("change", stellen);
    liste.addEventListener("click", function (e) {
      if (!breit.matches && e.target.closest("a")) kasten.open = false;
    });
  }

  // ---- Beim Scrollen ------------------------------------------------------
  var hoch = document.querySelector(".hoch");
  var hier = -1;
  function nachziehen() {
    if (hoch) hoch.classList.toggle("sichtbar", window.scrollY > 700);
    if (!wege.length || !kasten.open) return;
    var linie = (parseFloat(getComputedStyle(wurzel).scrollPaddingTop) || 86) + 8;
    var neu = -1;
    for (var i = 0; i < koepfe.length && koepfe[i].getBoundingClientRect().top <= linie; i++) neu = i;
    if (neu === hier) return;
    if (wege[hier]) wege[hier].removeAttribute("aria-current");
    hier = neu;
    if (!wege[neu]) return;
    wege[neu].setAttribute("aria-current", "true");
    // Nur die Liste rückt nach, nicht die Seite.
    var oben = wege[neu].offsetTop;
    if (oben < kasten.scrollTop + 40 || oben > kasten.scrollTop + kasten.clientHeight - 60) kasten.scrollTop = oben - kasten.clientHeight / 2;
  }
  var wartet = false;
  function anstossen() {
    if (wartet) return;
    wartet = true;
    requestAnimationFrame(function () { wartet = false; nachziehen(); });
  }
  addEventListener("scroll", anstossen, { passive: true });
  addEventListener("resize", anstossen, { passive: true });
  nachziehen();
})();
