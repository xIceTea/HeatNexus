/**
 * Wischen am Handy: nach links zum nächsten Reiter, nach rechts zum vorigen.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

// Am Rand liegen die Gesten von Browser und Home Assistant: zurück und Seitenleiste.
const RAND_PX = 28;
const WEG_PX = 64;
const DAUER_MS = 700;

/** Ob unter dem Finger etwas liegt, das die Bewegung selbst braucht: ein Feld, ein Diagramm oder ein Bereich, der quer rollt. */
function gehoertDemZiel(ziel, flaeche) {
  for (let stelle = ziel; stelle && stelle !== flaeche; stelle = stelle.parentElement) {
    if (["INPUT", "SELECT", "TEXTAREA"].includes(stelle.tagName)) return true;
    // Diagramme von Home Assistant verbergen ihr Inneres; erkennbar ist nur ihr Platz.
    const { verlauf, karte } = stelle.dataset || {};
    if (verlauf || karte) return true;
    const stil = getComputedStyle(stelle);
    if (stil.touchAction && !["auto", "manipulation"].includes(stil.touchAction)) return true;
    if (["auto", "scroll"].includes(stil.overflowX) && stelle.scrollWidth > stelle.clientWidth + 1) return true;
  }
  return false;
}

export const WischenMixin = (Basis) =>
  class extends Basis {
    _wischenAnmelden(flaeche) {
      let start = null;
      flaeche.classList.add("wischbar");
      const passiv = { passive: true };
      flaeche.addEventListener("touchstart", (ereignis) => {
        const [finger] = ereignis.touches;
        const amRand = finger.clientX < RAND_PX || finger.clientX > window.innerWidth - RAND_PX;
        const frei = ereignis.touches.length === 1 && !amRand && !this._anordnen;
        start = frei ? { ziel: ereignis.target, x: finger.clientX, y: finger.clientY, zeit: Date.now() } : null;
      }, passiv);
      flaeche.addEventListener("touchcancel", () => (start = null), passiv);
      flaeche.addEventListener("touchend", (ereignis) => {
        if (!start) return;
        const [finger] = ereignis.changedTouches;
        const [quer, hoch] = [finger.clientX - start.x, finger.clientY - start.y];
        const gewischt = Math.abs(quer) >= WEG_PX && Math.abs(quer) > 2 * Math.abs(hoch) && Date.now() - start.zeit <= DAUER_MS;
        const { ziel } = start;
        start = null;
        // Erst hier, damit ein Tipp oder das Blättern nach unten kein Layout auslöst; ein neu gebautes Ziel zählt nicht.
        if (gewischt && ziel.isConnected && !gehoertDemZiel(ziel, flaeche)) this._reiterBlaettern(quer < 0 ? 1 : -1);
      }, passiv);
    }

    /** Den Reiter daneben öffnen; am Ende der Leiste geschieht nichts. */
    _reiterBlaettern(schritt) {
      const tasten = [...this.shadowRoot.querySelectorAll("[data-reiter]")];
      const stelle = tasten.findIndex((taste) => taste.dataset.reiter === this._reiter);
      const ziel = stelle < 0 ? null : tasten[stelle + schritt];
      if (!ziel) return;
      ziel.click();
      const ruhig = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (ruhig) return;
      this.shadowRoot.querySelectorAll(".wischflaeche").forEach((flaeche) => {
        if (flaeche.animate) flaeche.animate([{ transform: `translateX(${schritt * 32}px)`, opacity: 0.4 }, { transform: "none", opacity: 1 }], { duration: 180, easing: "ease-out" });
      });
    }
  };
