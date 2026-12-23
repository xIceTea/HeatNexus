/**
 * Kachel und Fenster „Brennerläufe“: die letzten Läufe als Spur und je Tag als Liste mit Dauer und Merkmalen.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Gelb steht ein Lauf nur, wo der
 * Server eine belegte Grenze mitgibt (`kurz_min`).
 */

import { menge, tagNach } from "./befundkachel.js";
import { heuteServer, kalenderdatumText, tageszeitText } from "./zeit.js";

// So viele Läufe trägt die Spur; so viele stehen im Fenster mindestens offen, immer in ganzen Tagen.
const SPUR_LAEUFE = 12;
const LAEUFE_OFFEN = 5;
// Auch ein sehr kurzer Lauf bleibt in Spur und Balken zu sehen: mindestens dieser Anteil am längsten.
const ANTEIL_MIN = 0.06;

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

// Wer die Wärme anforderte.
const ANLASS = {
  puffer: "Puffer",
  warmwasser: "Warmwasser",
  heizkreis: "Heizkreis",
  kaminkehrer: "Kaminkehrer",
  handbetrieb: "Handbetrieb",
};

export const BefundLaeufeMixin = (Basis) =>
  class extends Basis {
    /** „2 h 04 min“, unter einer Stunde nur Minuten. */
    _laufdauer(minuten) {
      const h = Math.floor(minuten / 60);
      return h ? `${h}\u202fh ${String(minuten % 60).padStart(2, "0")}\u202fmin` : `${minuten}\u202fmin`;
    }

    /** Die Läufe eines Kessels, neueste zuerst; der laufende steht vorn. Eine bekannte Ursache erklärt einen kurzen Lauf. */
    _laufzeilen(b) {
      const a = b.angaben || {};
      if (b.art !== "laufzeit") return [];
      const lauf = ([datum, beginn, minuten, merkmale], laeuft) => {
        const m = merkmale || {};
        return { datum, beginn, minuten, m, laeuft, kurz: !laeuft && !m.ursache && Boolean(a.kurz_min) && minuten < a.kurz_min };
      };
      return [...(a.laeuft ? [lauf(a.laeuft, true)] : []), ...(a.laufliste || []).map((zeile) => lauf(zeile, false))];
    }

    /** Was zu einem Lauf bekannt ist, in der Reihenfolge des Ablaufs. */
    _laufangaben(lauf, kurzMin) {
      const { m } = lauf;
      const min = (wert) => this._befundZahl(wert, 0);
      const anlass = (m.anlass || []).map((wer) => this._t(ANLASS[wer] || wer));
      return [
        lauf.kurz ? this._tMit("kürzer als {n}\u202fmin", { n: kurzMin }) : null,
        anlass.length ? this._tMit("Anforderung: {liste}", { liste: anlass.join(", ") }) : null,
        m.frost && !anlass.length ? this._t("Frostschutzstart") : null,
        m.zuendung ? this._tMit("Zündphase {n}\u202fmin", { n: min(m.zuendung) }) : null,
        m.ausbrand ? this._tMit("Ausbrand {n}\u202fmin", { n: min(m.ausbrand) }) : null,
        m.tk_max ? this._tMit("höchste Kesseltemperatur {t}\u202f°C", { t: min(m.tk_max) }) : null,
        m.kalt_min ? this._tMit("{n}\u202fmin nahe der Mindesttemperatur", { n: min(m.kalt_min) }) : null,
        m.ursache ? this._t(URSACHE[m.ursache] || m.ursache) : null,
      ].filter(Boolean);
    }

    /** Zeilen der Tabelle: Zuwachs der Blockade- und Abbruchzähler je Woche. */
    _befundLaufzeilen(b) {
      if (b.art !== "laufzeit") return [];
      return ((b.vergleich || {}).zaehlerwochen || []).map(([name, jetzt, davor]) => [
        jetzt,
        name,
        (n) => (davor === null ? this._tMit("{n} in 7 Tagen", { n }) : this._tMit("{n} in 7 Tagen, davor {m}", { n, m: davor })),
      ]);
    }

    /** Die letzten Läufe als Spur, links der älteste; die Breite ist die Dauer. */
    _spurLaeufe(b) {
      const laeufe = this._laufzeilen(b).slice(0, SPUR_LAEUFE).reverse();
      if (!laeufe.length) return null;
      const hoch = Math.max(1, ...laeufe.map((lauf) => lauf.minuten));
      const zeit = (lauf) => tageszeitText(lauf.beginn, this._hass, this._panelSprache());
      const erster = laeufe[0];
      const letzter = laeufe[laeufe.length - 1];
      const ende = (lauf) => (erster.datum === letzter.datum ? zeit(lauf) : this._kurzdatum(lauf.datum));
      return {
        stuecke: laeufe.map((lauf) => ({
          gewicht: Math.max(lauf.minuten, hoch * ANTEIL_MIN),
          ton: lauf.kurz ? "var(--bk-hinweis)" : menge(1),
          text: "",
          tipp: `${this._kurzdatum(lauf.datum)} ${zeit(lauf)}: ${this._laufdauer(lauf.minuten)}`,
        })),
        achse: [[0, ende(erster)], ...(laeufe.length > 1 ? [[50, this._t("Dauer der letzten Läufe")], [100, ende(letzter)]] : [])],
      };
    }

    /** Läufe und Minuten eines Tages, auch wenn die Liste seinen Anfang nicht mehr enthält. */
    _lauftag(b, datum, laeufe) {
      const eigene = laeufe.filter((lauf) => lauf.datum === datum);
      const tag = ((b.angaben || {}).laeufe || []).find(([d]) => d === datum);
      const fertig = eigene.filter((lauf) => !lauf.laeuft);
      const offen = eigene.filter((lauf) => lauf.laeuft);
      const minuten = (liste) => liste.reduce((summe, lauf) => summe + lauf.minuten, 0);
      return { laeufe: eigene, n: (tag ? tag[1] : fertig.length) + offen.length, minuten: (tag ? tag[2] : minuten(fertig)) + minuten(offen) };
    }

    /** Beisatz der Kachel: „je Start“, breit dazu die Zahl der Läufe seit gestern. */
    _laufbeisatz(b, breit) {
      const heute = heuteServer(this._hass);
      const laeufe = breit ? this._laufzeilen(b) : [];
      const n = laeufe.length ? [heute, tagNach(heute, -1)].reduce((summe, tag) => summe + this._lauftag(b, tag, laeufe).n, 0) : 0;
      return [this._t("je Start"), n ? this._tMit(n === 1 ? "{n} Lauf seit gestern" : "{n} Läufe seit gestern", { n }) : null].filter(Boolean).join(" · ");
    }

    /** Das Fenster mit den Ansichten „Läufe“ und „Tage“; ohne Läufe nichts, ohne Tage nur die Liste. */
    _befundLaeufe(b) {
      const laeufe = this._laufzeilen(b);
      if (!laeufe.length) return null;
      const block = knoten("div", "befund-laeufe");
      const liste = this._laufliste(b, laeufe);
      const tage = this._befundBildBenannt(b);
      if (tage) {
        const zeigen = (ansicht) => {
          this._laufansicht = ansicht;
          liste.hidden = ansicht === "tage";
          tage.hidden = ansicht !== "tage";
        };
        const ansichten = [["Läufe", "laeufe"], ["Tage", "tage"]];
        const aktiv = this._laufansicht === "tage" ? 1 : 0;
        // „Tage“ ist im Wörterbuch eine Einheit und dort klein geschrieben.
        const gross = (text) => text.charAt(0).toUpperCase() + text.slice(1);
        block.appendChild(this._umschalter(ansichten.map(([text, ansicht]) => [gross(this._t(text)), () => zeigen(ansicht)]), aktiv));
        zeigen(ansichten[aktiv][1]);
      }
      block.append(...[liste, tage].filter(Boolean));
      return block;
    }

    /** Die Läufe je Tag, neueste zuerst; ältere Tage eingeklappt. */
    _laufliste(b, laeufe) {
      const a = b.angaben || {};
      const ansicht = knoten("div", "befund-laufliste");
      const ueblich = [
        a.zuendung_min ? this._tMit("Zündphase {n}\u202fmin", { n: this._befundZahl(a.zuendung_min, 0) }) : null,
        a.ausbrand_min ? this._tMit("Ausbrand {n}\u202fmin", { n: this._befundZahl(a.ausbrand_min, 0) }) : null,
      ].filter(Boolean);
      if (ueblich.length) ansicht.appendChild(knoten("div", "befund-leise", this._tMit("Üblich: {liste}", { liste: ueblich.join(" · ") })));
      const hoch = Math.max(1, ...laeufe.map((lauf) => lauf.minuten));
      let ziel = ansicht;
      let gezeigt = 0;
      [...new Set(laeufe.map((lauf) => lauf.datum))].forEach((datum) => {
        const tag = this._lauftag(b, datum, laeufe);
        if (ziel === ansicht && gezeigt >= LAEUFE_OFFEN) {
          ziel = knoten("details", "befund-aeltere");
          ziel.appendChild(knoten("summary", null, this._tMit("{n} ältere", { n: laeufe.length - gezeigt })));
          ansicht.appendChild(ziel);
        }
        const kopf = knoten("div", "befund-lauftag");
        const summe = this._tMit(tag.n === 1 ? "{n} Lauf · {dauer}" : "{n} Läufe · {dauer}", { n: tag.n, dauer: this._laufdauer(tag.minuten) });
        kopf.append(knoten("span", null, this._lauftagname(datum)), knoten("span", null, summe));
        const software = (a.software || []).filter(([tagDerSoftware]) => tagDerSoftware === datum).map(([, fassung]) => fassung);
        if (software.length) kopf.appendChild(knoten("span", "befund-software", this._tRoh("neue Software {fassung}", { fassung: software.join(", ") })));
        ziel.append(kopf, ...tag.laeufe.map((lauf) => this._laufzeile(lauf, hoch, a.kurz_min)));
        gezeigt += tag.laeufe.length;
      });
      return ansicht;
    }

    _lauftagname(datum) {
      const heute = heuteServer(this._hass);
      if (datum === heute) return this._t("Heute");
      return datum === tagNach(heute, -1) ? this._t("Gestern") : kalenderdatumText(datum, this._hass, this._panelSprache());
    }

    /** Beginn, Balken und Dauer in einer Zeile, darunter die Merkmale. */
    _laufzeile(lauf, hoch, kurzMin) {
      const zeile = knoten("div", "befund-lauf");
      const bahn = knoten("span", "befund-laufbahn");
      const balken = knoten("i", lauf.kurz ? "kurz" : null);
      balken.style.width = `${Math.round(Math.max(lauf.minuten / hoch, ANTEIL_MIN) * 100)}%`;
      bahn.appendChild(balken);
      const dauer = this._laufdauer(lauf.minuten);
      zeile.append(
        knoten("span", "befund-laufbeginn", tageszeitText(lauf.beginn, this._hass, this._panelSprache())),
        bahn,
        knoten("span", "befund-laufdauer", lauf.laeuft ? this._tMit("läuft, {dauer}", { dauer }) : dauer)
      );
      const angaben = this._laufangaben(lauf, kurzMin);
      if (angaben.length) {
        const merkmale = knoten("span", "befund-laufmerkmale");
        merkmale.append(...angaben.map((text) => knoten("span", null, text)));
        zeile.appendChild(merkmale);
      }
      return zeile;
    }
  };
