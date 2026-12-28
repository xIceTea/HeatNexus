/**
 * Vorschau im Fenster „Darstellung“: ein Ausschnitt der Oberfläche mit Kopfzeile, Reitern, Zeitprogramm,
 * Kachel und Tasten. Mixin von `heatnexus-panel.js`; die Farben kommen vom Wirtselement, das die Wahl schon zeigt.
 */

import { menge } from "./befundkachel.js";
import { zeichenKnoten } from "../zeichen.js";
import { skala } from "../zeitprogramm.js";
import { zeitliste, tagesspur } from "../zeitprogrammseite.js";

// Ein Tag eines Heizprogramms mit Morgen, Tag und Abend; der Strich steht am Vormittag.
const BEISPIELTAG = [
  { von: 0, bis: 360, wert: 18 },
  { von: 360, bis: 480, wert: 21.5 },
  { von: 480, bis: 960, wert: 19.5 },
  { von: 960, bis: 1320, wert: 21.5 },
  { von: 1320, bis: 1440, wert: 18 },
];
const JETZT = 630;
const RAUM = 19.5;
// Laufzeit je Start in Stunden und die letzten Läufe, breiter heißt länger.
const LAUFZEIT = 2.4;
const LAUFZEIT_SPUR = [0.5, 0.7, 0.6, 0.9, 1, 0.8, 0.6, 0.7, 0.9, 0.5, 0.8, 0.7];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const DarstellungsvorschauMixin = (Basis) =>
  class extends Basis {
    /** Ob die Vorschau neben der Auswahl eingeklappt ist; gilt je Benutzer. */
    _vorschaubildZu() {
      return this._einstellungen().vorschau_zu === true;
    }

    /** Die Wahl speichern, ohne die Oberfläche neu zu bauen; das Fenster steht schon richtig. */
    _vorschaubildZuMerken(zu) {
      this._anordnung = { ...this._anordnung, einstellungen: { ...this._einstellungen(), vorschau_zu: zu } };
      this._hass.callWS({ type: "heatnexus/anordnung/einstellungen", einstellungen: { vorschau_zu: zu } }).catch((err) => {
        console.warn("HeatNexus: Einstellung konnte nicht gespeichert werden", err);
        this._melden("Die Darstellung konnte nicht gespeichert werden.");
      });
    }

    /**
     * Spalte und Streifen der Vorschau für das Fenster; `wert` liefert die Wahl im Entwurf.
     * Breit steht die Spalte rechts, schmal der Streifen oben. `zeichnen` stellt beide neu.
     */
    _vorschaubildBauen(dialog, wert) {
      const spalte = knoten("div", "dv");
      const halt = knoten("div", "dv-halt");
      const klappe = knoten("button", "dv-klappe");
      klappe.type = "button";
      klappe.appendChild(this._symbolKnoten("mdi:chevron-right"));
      const inhalt = knoten("div", "dv-inhalt");
      halt.append(klappe, inhalt);
      spalte.appendChild(halt);
      const streifen = knoten("div", "dv-streifen");
      const klappeStellen = (zu) => {
        dialog.classList.toggle("zu", zu);
        klappe.setAttribute("aria-expanded", String(!zu));
        const text = this._t(zu ? "Vorschau ausklappen" : "Vorschau einklappen");
        klappe.title = text;
        klappe.setAttribute("aria-label", text);
      };
      klappe.addEventListener("click", () => {
        const zu = !dialog.classList.contains("zu");
        klappeStellen(zu);
        this._vorschaubildZuMerken(zu);
      });
      klappeStellen(this._vorschaubildZu());
      const zeichnen = () => {
        inhalt.replaceChildren(knoten("div", "dv-kopf", this._t("Vorschau")), this._vorschaubildFlaeche(wert));
        streifen.replaceChildren(knoten("div", "dv-kopf", this._t("Vorschau")), this._vorschaubildStreifen(wert));
      };
      zeichnen();
      return { spalte, streifen, zeichnen };
    }

    /** Zeichen und Name wie in der Kopfzeile, mit der Menütaste davor, wenn sie gewählt ist. */
    _vorschaubildMarke(wert) {
      const { farbig, unterzeile } = this._kopfmerkmale(wert("kopf"));
      const block = knoten("div", ["markenblock", farbig && "farbig", !unterzeile && "kurz"].filter(Boolean).join(" "));
      if (wert("menue") === "taste") block.appendChild(this._symbolKnoten("mdi:menu"));
      block.append(zeichenKnoten(), this._wortmarke(wert("kopf")));
      return block;
    }

    /** Die Spur des Beispieltags in der gewählten Farbskala, mit Werten darin oder ohne. */
    _vorschaubildSpur(wert, beschriften) {
      const grenzen = { ...skala([], "raum"), ...this._zpFarbwahl(wert) };
      const sprache = this._sprachcode(this._panelSprache());
      return { grenzen, sprache, spur: tagesspur(BEISPIELTAG, grenzen, { t: this._t.bind(this), jetzt: JETZT, beschriften, schmal: !beschriften, sprache }) };
    }

    /** Die Fläche in der Spalte: Kopfzeile, Reiter, eine Karte mit Zeitprogramm, Kachel und Tasten. */
    _vorschaubildFlaeche(wert) {
      const flaeche = knoten("div", "dv-flaeche");
      flaeche.setAttribute("aria-hidden", "true");
      flaeche.dataset.roh = "";
      const reiter = knoten("div", "dv-reiter");
      ["Übersicht", "Steuerung", "Zeitprogramme"].forEach((titel, stelle) => {
        reiter.appendChild(knoten("span", stelle ? null : "an", this._t(titel)));
      });
      const karte = knoten("div", "karte");
      const kopf = knoten("div", "kartenkopf");
      kopf.append(knoten("h2", null, this._t("Heizkreis")), knoten("span", "fragezeichen", "?"));
      const zeile = knoten("div", "dv-zeile");
      zeile.append(knoten("span", null, this._t("Raumtemperatur")), knoten("b", null, `${this._befundZahl(RAUM)}\u202f°C`));
      const lage = knoten("div", "dv-lage");
      lage.append(knoten("i"), knoten("b", null, this._t("Heizprogramm 1")), knoten("span", null, this._t("läuft")));
      const imBalken = wert("zeitprogramme") === "spur";
      const { grenzen, sprache, spur } = this._vorschaubildSpur(wert, imBalken);
      karte.append(kopf, zeile, lage, spur);
      if (!imBalken) karte.appendChild(this._schaltzeitenListe(zeitliste(BEISPIELTAG, grenzen, { t: this._t.bind(this), sprache })));
      const unten = knoten("div", "dv-unten");
      unten.append(this._vorschaubildKachel(), this._vorschaubildTasten());
      flaeche.append(this._vorschaubildMarke(wert), reiter, karte, unten);
      return flaeche;
    }

    /** Eine Kachel der Auswertung mit Zustandspunkt und Spur in der Mengenfarbe. */
    _vorschaubildKachel() {
      const kachel = knoten("div", "befund-kachel");
      const kopf = knoten("span", "befund-kachelkopf");
      kopf.append(knoten("span", "befund-kachelname", this._t("Brennerläufe")), knoten("i", "befund-punkt st-unauffaellig"));
      const zeile = knoten("span", "befund-kachelzeile");
      zeile.append(knoten("span", "befund-kachelzahl", this._tMit("{h}\u202fh", { h: this._befundZahl(LAUFZEIT) })), knoten("span", "befund-kachelstufe", this._t("je Start")));
      const rahmen = knoten("span", "zp-rahmen schmal befund-klein");
      const bahn = knoten("span", "zp-spur");
      LAUFZEIT_SPUR.forEach((anteil) => {
        const stueck = knoten("i", "zp-stueck");
        stueck.style.setProperty("--zp-ton", menge(1));
        stueck.style.flex = `${anteil} 1 0px`;
        bahn.appendChild(stueck);
      });
      rahmen.appendChild(bahn);
      kachel.append(kopf, zeile, rahmen);
      return kachel;
    }

    /** Haupttaste und gewöhnliche Taste; nur zum Ansehen, sie nehmen keinen Klick an. */
    _vorschaubildTasten(nurHaupttaste = false) {
      const tasten = knoten("div", "dv-tasten");
      tasten.appendChild(knoten("span", "zp-taste zp-aktivieren", this._t("Aktivieren")));
      if (!nurHaupttaste) tasten.appendChild(knoten("span", "zp-taste", this._t("Bearbeiten")));
      return tasten;
    }

    /** Der Streifen am Handy: Zeichen und Name, Raumtemperatur, Haupttaste und die Spur darunter. */
    _vorschaubildStreifen(wert) {
      const flaeche = knoten("div", "dv-flaeche");
      flaeche.setAttribute("aria-hidden", "true");
      flaeche.dataset.roh = "";
      const zeile = knoten("div", "dv-streifenzeile");
      zeile.append(this._vorschaubildMarke(wert), knoten("span", "dv-wert", `${this._befundZahl(RAUM)}\u202f°C`), this._vorschaubildTasten(true));
      flaeche.append(zeile, this._vorschaubildSpur(wert, false).spur);
      return flaeche;
    }
  };
