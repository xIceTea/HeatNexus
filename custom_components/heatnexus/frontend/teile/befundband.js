/**
 * Band oben in der Auswertung: die Kennwerte mit Hinweis, je Zeile Kachel, Ort und Kurzgrund.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Ein Tipp springt zur Kachel. Einen
 * Hinweis kann der Nutzer ausblenden; er zählt dann weder im Band noch im Kopf noch für „Im Blick“.
 */

import { HINWEISE_MAX } from "../ordnung.js";

// So viele Zeilen zeigt das Band zugeklappt; ist es genau eine mehr, stehen alle da.
const BAND_ZEILEN = 2;
// So lange leuchtet eine angesprungene Kachel auf, in Millisekunden.
const AUFLEUCHTEN_MS = 1600;

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundBandMixin = (Basis) =>
  class extends Basis {
    _befundHinweiseVersteckt() {
      return new Set(this._einstellungen().hinweise_versteckt || []);
    }

    /** Ob ein Kennwert als Hinweis zählt: mit Ergebnis, Stand „Hinweis“ und nicht ausgeblendet. */
    _befundZaehltAlsHinweis(stelle, versteckt = this._befundHinweiseVersteckt()) {
      return stelle.b.status === "hinweis" && !this._befundLeer(stelle.b) && !versteckt.has(this._befundKachelKennung(stelle));
    }

    /** Der Hinweis in wenigen Wörtern: das Urteil der Heizgrenze, der auslösende Anteil, sonst Zahl und Beisatz der Kachel. */
    _befundKurzgrund(b) {
      if (b.art === "heizgrenze") return this._befundUrteil(b);
      const anlass = b.art === "raeume" && (b.angaben || {}).anlass;
      if (anlass) return this._befundRaumanlass(anlass);
      return `${this._befundKachelwert(b)} ${this._befundBeisatz(b)}`.trim();
    }

    /** Was „Räume am Ziel“ zum Hinweis macht: zu warm im Mittel oder ein Raum zu oft daneben. */
    _befundRaumanlass(anlass) {
      const n = anlass.anteil;
      if (anlass.art === "warm") return this._tMit("{n}\u202f% der Heizstunden mehr als 1\u202fK über dem Ziel", { n });
      const zustand = this._hass && this._hass.states && this._hass.states[anlass.raum];
      const raum = (zustand && zustand.attributes.friendly_name) || anlass.raum;
      const text = anlass.art === "unter" ? "{raum}: {n}\u202f% der Heizstunden mehr als 1\u202fK unter dem Ziel" : "{raum}: {n}\u202f% der Heizstunden mehr als 2\u202fK über dem Ziel";
      return this._tMit(text, { raum, n });
    }

    /** Einen Hinweis aus- oder wieder einblenden; Einträge ohne anstehenden Hinweis fallen dabei weg. */
    _befundHinweisUmschalten(stelle, aus) {
      const kennung = this._befundKachelKennung(stelle);
      const bleiben = [...this._befundHinweiseVersteckt()].filter((k) => k !== kennung && this._befundNochHinweis(k));
      const liste = aus ? [...bleiben, kennung] : bleiben;
      this._einstellungSetzen({ hinweise_versteckt: liste.slice(-HINWEISE_MAX) }, "Die ausgeblendeten Hinweise konnten nicht gespeichert werden.");
    }

    /** Ob eine gespeicherte Kennung noch einen Hinweis trifft; ohne geladenen Kennwert bleibt sie. */
    _befundNochHinweis(kennung) {
      const teile = kennung.split("|");
      const stelle = this._befundStelle(teile[0], teile.slice(1).join("|"));
      return !stelle || (stelle.b.status === "hinweis" && !this._befundLeer(stelle.b));
    }

    /**
     * Steht ein ausgeblendeter Hinweis nicht mehr an, fällt sein Eintrag weg; kommt er wieder, erscheint
     * er wie neu. Gespeichert wird nach dem Zeichnen, weil Speichern selbst neu zeichnet.
     */
    _befundVersteckteAufraeumen() {
      const veraltet = () => [...this._befundHinweiseVersteckt()].some((k) => !this._befundNochHinweis(k));
      if (this._befundAufraeumen || !veraltet()) return;
      this._befundAufraeumen = setTimeout(() => {
        this._befundAufraeumen = null;
        if (!veraltet()) return;
        const bleiben = [...this._befundHinweiseVersteckt()].filter((k) => this._befundNochHinweis(k));
        this._einstellungSetzen({ hinweise_versteckt: bleiben }, "Die ausgeblendeten Hinweise konnten nicht gespeichert werden.");
      }, 0);
    }

    /** Das Band über den Gruppen; ohne Hinweis und ohne ausgeblendeten Hinweis gibt es keins. */
    _befundBand(gruppen) {
      this._befundVersteckteAufraeumen();
      const versteckt = this._befundHinweiseVersteckt();
      const mitHinweis = gruppen.flatMap((gruppe) => gruppe.stellen).filter((s) => s.b.status === "hinweis" && !this._befundLeer(s.b));
      const aus = mitHinweis.filter((s) => versteckt.has(this._befundKachelKennung(s)));
      // Belastbare zuerst; sonst bleibt die Folge der Gruppen und Anlagen.
      const offen = mitHinweis
        .filter((s) => !versteckt.has(this._befundKachelKennung(s)))
        .sort((x, y) => Number(x.b.stufe === "vorlaeufig") - Number(y.b.stufe === "vorlaeufig"));
      if (!offen.length && !aus.length) return null;
      const band = knoten("div", "befund-band");
      band.setAttribute("role", "region");
      band.setAttribute("aria-label", this._t("Hinweise der Auswertung"));
      const sichtbar = offen.length <= BAND_ZEILEN + 1 ? offen.length : BAND_ZEILEN;
      const zeilen = offen.map((stelle, stelleNr) => {
        const zeile = this._befundBandZeile(stelle, offen[stelleNr + 1]);
        zeile.hidden = stelleNr >= sichtbar && !this._befundBandOffen;
        return zeile;
      });
      if (zeilen.length) band.appendChild(knoten("div", "befund-band-liste")).append(...zeilen);
      const fuss = knoten("div", "befund-band-fuss");
      if (offen.length > sichtbar) fuss.appendChild(this._befundBandMehr(offen.length));
      if (aus.length) fuss.appendChild(this._befundBandAusTaste(aus.length));
      if (fuss.children.length) band.appendChild(fuss);
      if (aus.length && this._befundBandAusOffen) band.appendChild(this._befundBandAusListe(aus));
      return band;
    }

    /** Eine Zeile: Sprung zur Kachel mit Name, Ort und Kurzgrund, dahinter das Ausblenden. */
    _befundBandZeile(stelle, naechste) {
      const b = stelle.b;
      const zeile = knoten("div", "befund-band-zeile");
      const sprung = knoten("button", "befund-band-sprung");
      sprung.type = "button";
      const titel = knoten("span", "befund-band-titel");
      titel.appendChild(knoten("span", "befund-band-name", this._befundTitel(b)));
      if (b.stufe === "vorlaeufig") titel.appendChild(knoten("span", "befund-kachelstufe", this._befundStufe(b.stufe)));
      const angabe = knoten("span", "befund-band-angabe", [stelle.ort, this._befundKurzgrund(b)].filter(Boolean).join(" · "));
      angabe.dataset.roh = "";
      const text = knoten("span", "befund-band-text");
      text.append(titel, angabe);
      sprung.append(knoten("i", "befund-punkt st-hinweis"), text);
      sprung.addEventListener("click", () => this._befundZurKachel(zeile, stelle));
      const weg = knoten("button", "befund-band-weg");
      weg.type = "button";
      weg.title = this._t("Hinweis ausblenden");
      weg.setAttribute("aria-label", `${this._t("Hinweis ausblenden")}: ${this._befundTitel(b)}`);
      weg.appendChild(this._symbolKnoten("mdi:eye-off-outline"));
      weg.dataset.hinweis = this._befundKachelKennung(stelle);
      // Danach steht der Fokus am nächsten Auge; ohne weiteres an „ausgeblendet“.
      weg.addEventListener("click", () => {
        this._tastaturFokus = naechste ? `[data-hinweis="${this._befundKachelKennung(naechste)}"]` : '[data-band="aus"]';
        this._befundHinweisUmschalten(stelle, true);
      });
      zeile.append(sprung, weg);
      return zeile;
    }

    /** „Alle N Hinweise“ klappt die übrigen Zeilen auf; der Zustand hält bis zum Schließen des Panels. */
    _befundBandMehr(anzahl) {
      const taste = knoten("button", "befund-band-taste", this._befundBandOffen ? this._t("Weniger anzeigen") : this._tMit("Alle {n} Hinweise", { n: anzahl }));
      taste.type = "button";
      taste.setAttribute("aria-expanded", String(!!this._befundBandOffen));
      taste.dataset.band = "mehr";
      taste.addEventListener("click", (ereignis) => {
        this._befundBandOffen = !this._befundBandOffen;
        this._befundBandNeu(ereignis, "mehr");
      });
      return taste;
    }

    _befundBandAusTaste(anzahl) {
      const taste = knoten("button", "befund-band-taste leise");
      taste.type = "button";
      taste.setAttribute("aria-expanded", String(!!this._befundBandAusOffen));
      taste.dataset.band = "aus";
      taste.append(this._symbolKnoten(this._befundBandAusOffen ? "mdi:chevron-up" : "mdi:chevron-down"), knoten("span", null, this._tMit("{n} ausgeblendet", { n: anzahl })));
      taste.addEventListener("click", (ereignis) => {
        this._befundBandAusOffen = !this._befundBandAusOffen;
        this._befundBandNeu(ereignis, "aus");
      });
      return taste;
    }

    /** Die ausgeblendeten Hinweise, je mit „Wieder zeigen“. */
    _befundBandAusListe(aus) {
      const liste = knoten("div", "befund-band-ausliste");
      aus.forEach((stelle) => {
        const zeile = knoten("div", "befund-band-zeile aus");
        const text = knoten("span", "befund-band-text");
        const ort = knoten("span", "befund-band-angabe", stelle.ort || "");
        ort.dataset.roh = "";
        text.append(knoten("span", "befund-band-name", this._befundTitel(stelle.b)), ort);
        const zeigen = knoten("button", "befund-sprung befund-band-zeigen", this._t("Wieder zeigen"));
        zeigen.type = "button";
        // Bleibt nichts ausgeblendet, fällt „ausgeblendet“ weg; dann trägt das Auge der Zeile den Fokus.
      zeigen.addEventListener("click", () => {
        this._tastaturFokus = aus.length > 1 ? '[data-band="aus"]' : `[data-hinweis="${this._befundKachelKennung(stelle)}"]`;
        this._befundHinweisUmschalten(stelle, false);
      });
        zeile.append(text, zeigen);
        liste.appendChild(zeile);
      });
      return liste;
    }

    /** Auf- und Zuklappen baut die Seite an Ort und Stelle neu; gespeichert wird nichts. */
    _befundBandNeu(ereignis, taste) {
      this._tastaturFokus = ereignis && ereignis.detail === 0 ? `[data-band="${taste}"]` : null;
      this._gebaut = false;
      this._zeichnenAnOrt();
    }

    /** Zur Kachel des Hinweises rollen, sie fokussieren und kurz aufleuchten lassen. */
    _befundZurKachel(zeile, stelle) {
      const karte = zeile.closest(".befund-karte");
      const kennung = this._befundKennung(stelle);
      const ziel = karte && [...karte.querySelectorAll(".befund-kachel")].find((k) => k.dataset.kennwert === kennung && k.dataset.anlage === (stelle.anlageId || ""));
      if (!ziel) return;
      if (ziel.scrollIntoView) ziel.scrollIntoView({ block: "center", behavior: "smooth" });
      ziel.focus({ preventScroll: true });
      ziel.classList.add("angesprungen");
      setTimeout(() => ziel.classList.remove("angesprungen"), AUFLEUCHTEN_MS);
    }
  };
