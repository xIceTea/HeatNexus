/**
 * Laufliste im Fenster „Laufzeit je Start“: die letzten Brennerläufe mit Dauer und Ursache des Endes.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Zeilen sehen aus wie die
 * Liste der Erledigungen einer Pflege.
 */

import { kalenderdatumText, tageszeitText } from "./zeit.js";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

const URSACHE = {
  hoechstlaufzeit: "Höchstlaufzeit erreicht",
  reinigungsausbrand: "Reinigungsausbrand",
  notbetrieb: "Notbetrieb",
  stoerung: "Störung",
  umstellung: "von Hand umgestellt",
};

export const BefundLaeufeMixin = (Basis) =>
  class extends Basis {
    /** „2 h 34 min“, unter einer Stunde nur Minuten. */
    _laufdauer(minuten) {
      const h = Math.floor(minuten / 60);
      return h ? `${h}\u202fh ${minuten % 60}\u202fmin` : `${minuten}\u202fmin`;
    }

    /** Was zu einem Lauf bekannt ist, in der Reihenfolge des Ablaufs. */
    _laufangaben(m) {
      const min = (wert) => this._befundZahl(wert, 0);
      return [
        m.frost ? this._t("Frostschutzstart") : null,
        m.zuendung ? this._tMit("Zündphase {n}\u202fmin", { n: min(m.zuendung) }) : null,
        m.ausbrand ? this._tMit("Ausbrand {n}\u202fmin", { n: min(m.ausbrand) }) : null,
        m.ursache ? this._t(URSACHE[m.ursache] || m.ursache) : null,
      ].filter(Boolean).join(" · ");
    }

    /** Zeilen der Tabelle zu den Läufen: übliche Dauer von Zündung und Ausbrand, Zuwachs der Zähler je Woche. */
    _befundLaufzeilen(b) {
      const a = b.angaben || {};
      if (b.art !== "laufzeit") return [];
      const min = (wert) => `${this._befundZahl(wert)}\u202fmin`;
      return [
        [a.zuendung_min, "Zündphase, Median", min],
        [a.ausbrand_min, "Ausbrand, Median", min],
        ...((b.vergleich || {}).zaehlerwochen || []).map(([name, jetzt, davor]) => [
          jetzt,
          name,
          (n) => (davor === null ? this._tMit("{n} in 7 Tagen", { n }) : this._tMit("{n} in 7 Tagen, davor {m}", { n, m: davor })),
        ]),
      ];
    }

    /** Die letzten Brennerläufe, neueste zuerst; ohne Läufe nichts. */
    _befundLaeufe(b) {
      const laeufe = (b.angaben || {}).laufliste;
      if (b.art !== "laufzeit" || !Array.isArray(laeufe) || !laeufe.length) return null;
      const block = knoten("div", "befund-erledigt");
      block.appendChild(knoten("div", "befund-leise", this._t("Letzte Brennerläufe")));
      const liste = knoten("div", "befund-erledigt-liste");
      const zeilen = laeufe.map(([datum, beginn, minuten, merkmale]) => {
        const zeile = knoten("div", "befund-erledigt-zeile");
        zeile.append(
          knoten("span", null, `${kalenderdatumText(datum, this._hass, this._panelSprache())} ${tageszeitText(beginn, this._hass, this._panelSprache())}`),
          knoten("span", "befund-leise", this._laufangaben(merkmale || {})),
          knoten("span", null, this._laufdauer(minuten))
        );
        return zeile;
      });
      this._kurzliste(liste, zeilen, "befund-erledigt-liste");
      block.appendChild(liste);
      return block;
    }
  };
