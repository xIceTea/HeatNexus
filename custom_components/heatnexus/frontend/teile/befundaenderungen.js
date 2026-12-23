/**
 * Klappkarte „An der Anlage geändert“ im Reiter „Auswertung“: Einstellungen, die am Bediengerät oder
 * in der App geändert wurden, und Softwarewechsel, je Tag mit altem und neuem Wert.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

import { kurzdatum } from "./befundkachel.js";
import { tageszeitText } from "./zeit.js";

const TITEL = "An der Anlage geändert";
const HILFE =
  "Einstellungen der letzten 14 Tage, die am Bediengerät oder in der App geändert wurden. Die Uhrzeit kann bis zu 20 Minuten nachlaufen, Änderungen während eines Neustarts fehlen. Neue Software eines Moduls bleibt ein Jahr stehen.";
// So viele Änderungen stehen mindestens offen, immer in ganzen Tagen.
const OFFEN = 8;

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundAenderungenMixin = (Basis) =>
  class extends Basis {
    /** Die Änderungen einer Anlage; ohne Anlage alle, bei mehreren mit deren Namen. */
    _aenderungen(anlage) {
      const anlagen = anlage ? [anlage] : this._anlagen();
      const alle = anlagen.flatMap((eine) =>
        (((this._befund || {})[eine.id] || {}).aenderungen || []).map((z) => ({ ...z, anlage: anlagen.length > 1 ? eine.name || "" : "" }))
      );
      return alle.sort((a, b) => `${b.datum} ${b.zeit}`.localeCompare(`${a.datum} ${a.zeit}`));
    }

    /** Die Karte, zugeklappt mit Zahl und letztem Tag im Kopf; ohne Änderung keine. */
    _aenderungskarte(anlage) {
      const zeilen = this._aenderungen(anlage);
      if (!zeilen.length) return null;
      const karte = this._karte(this._t(TITEL), this._t(HILFE));
      let ziel = karte;
      let gezeigt = 0;
      [...new Set(zeilen.map((zeile) => zeile.datum))].forEach((datum) => {
        if (ziel === karte && gezeigt >= OFFEN) {
          ziel = knoten("details", "befund-aeltere");
          ziel.appendChild(knoten("summary", null, this._tMit("{n} ältere", { n: zeilen.length - gezeigt })));
          karte.appendChild(ziel);
        }
        const eigene = zeilen.filter((zeile) => zeile.datum === datum);
        const kopf = knoten("div", "befund-lauftag");
        kopf.appendChild(knoten("span", null, this._lauftagname(datum)));
        ziel.append(kopf, ...eigene.map((zeile) => this._aenderungszeile(zeile)));
        gezeigt += eigene.length;
      });
      const stand = this._tMit(zeilen.length === 1 ? "{n} Änderung" : "{n} Änderungen", { n: zeilen.length });
      return this._faltkarte(karte, {
        kennung: `${anlage ? anlage.id : "alle"}|aenderungen`,
        titel: TITEL,
        kopf: [this._faltText(`${stand} · ${kurzdatum(zeilen[0].datum)}`)],
      });
    }

    /** Uhrzeit, Name und Wechsel; darunter das Gerät. */
    _aenderungszeile({ zeit, name, geraet, anlage, alt, neu, art }) {
      const zeile = knoten("div", "befund-aenderung");
      const satz = (text, werte) => (art === "software" ? this._tRoh(text, werte) : this._tMit(text, werte));
      const wechsel = alt === null || alt === undefined ? satz("auf {neu}", { neu }) : satz("von {alt} auf {neu}", { alt, neu });
      zeile.append(
        knoten("span", "befund-laufbeginn", tageszeitText(zeit, this._hass, this._panelSprache())),
        knoten("span", "befund-aenderungsname", name),
        knoten("span", "befund-aenderungswert", wechsel),
        knoten("span", "befund-laufmerkmale", [anlage, geraet].filter(Boolean).join(" · "))
      );
      return zeile;
    }
  };
