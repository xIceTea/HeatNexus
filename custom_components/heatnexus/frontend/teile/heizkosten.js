/**
 * Karte „Heizkosten“ der Auswertung: Kosten und Wärme je Erzeuger für heute, Monat und Jahr.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Gebucht und summiert wird am
 * Server; dasselbe Bild steht im Fenster der Kachel, die „Im Blick“ anheftet.
 */

import { ohneGruppen } from "./werte.js";
import { kalenderdatumText } from "./zeit.js";

const HILFE =
  "Wärme und Kosten je Erzeuger, jede kWh zum Preis ihrer Zeit. Gezählt wird ab dem Tag, an dem der Strompreis eingetragen wurde. „Geschätzt“ heißt: Der Strom ist aus Wärmemenge und COP gerechnet.";
const RAEUME = [["heute", "Heute"], ["monat", "Monat"], ["jahr", "Jahr"]];
const NAMEN = { waermepumpe: "Wärmepumpe", pellets: "Pellets", hackgut: "Hackgut", scheitholz: "Scheitholz" };

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const HeizkostenMixin = (Basis) =>
  class extends Basis {
    _hkHilfe() {
      return this._t(HILFE);
    }

    _hkZahl(wert, stellen) {
      return wert.toLocaleString(this._zahlSprache(), { minimumFractionDigits: stellen, maximumFractionDigits: stellen, ...ohneGruppen(this._hass) });
    }

    _hkEuro(wert) {
      return `${this._hkZahl(wert, 2)}\u202f€`;
    }

    /** Alles unter dem Titel; der Zeitraum bleibt beim Neuzeichnen gewählt. */
    _hkInhalt(b) {
      const a = b.angaben || {};
      const inhalt = knoten("div", "sp-inhalt");
      const kopf = knoten("div", "sp-kopf");
      const summe = knoten("b");
      const schnitt = knoten("span", "hk-schnitt");
      const liste = knoten("div", "hk-liste");
      kopf.append(summe, knoten("span", "sp-einheit", "€"), schnitt);
      const umschalter = this._hkUmschalter((raum) => {
        const stand = a.zeitraeume[raum];
        summe.textContent = this._hkZahl(stand.kosten, 2);
        schnitt.textContent = this._hkSchnitt(stand);
        liste.replaceChildren(...this._hkErzeuger(stand), ...this._hkSeit(stand));
      });
      inhalt.append(umschalter, kopf, liste);
      this._hkHinweise(a).forEach((text) => {
        const hinweis = knoten("div", "sp-hinweis");
        hinweis.appendChild(knoten("span", null, text));
        inhalt.appendChild(hinweis);
      });
      return inhalt;
    }

    /** Preis je kWh Wärme über alle Erzeuger; einer allein nennt ihn schon in seiner Zeile. */
    _hkSchnitt({ erzeuger }) {
      const mitWaerme = erzeuger.filter((e) => e.kwh > 0);
      if (mitWaerme.length < 2 || mitWaerme.some((e) => typeof e.je_kwh !== "number")) return "";
      const kwh = mitWaerme.reduce((summe, e) => summe + e.kwh, 0);
      const cent = mitWaerme.reduce((summe, e) => summe + e.kwh * e.je_kwh, 0);
      return this._tMit("Ø {preis}\u202fct/kWh", { preis: this._hkZahl(cent / kwh, 1) });
    }

    _hkUmschalter(zeigen) {
      const leiste = knoten("div", "befund-umschalter hk-umschalter");
      const waehlen = (gewaehlt) => {
        this._hkRaum = gewaehlt;
        tasten.forEach(([raum, taste]) => {
          taste.classList.toggle("aktiv", raum === gewaehlt);
          taste.setAttribute("aria-pressed", String(raum === gewaehlt));
        });
        zeigen(gewaehlt);
      };
      const tasten = RAEUME.map(([raum, name]) => {
        const taste = knoten("button", "befund-umschalt", this._t(name));
        taste.type = "button";
        taste.addEventListener("click", () => waehlen(raum));
        leiste.appendChild(taste);
        return [raum, taste];
      });
      waehlen(this._hkRaum || "heute");
      return leiste;
    }

    _hkErzeuger({ erzeuger }) {
      const groesste = Math.max(...erzeuger.map((e) => e.kosten), 0.01);
      return erzeuger.map((e) => {
        const feld = knoten("div", "hk-erzeuger");
        const zeile = knoten("div", "hk-zeile");
        zeile.append(this._hkName(e), knoten("b", null, this._hkEuro(e.kosten)));
        const spur = knoten("div", "hk-spur");
        const balken = knoten("i", e.art === "waermepumpe" ? "wp" : "pellets");
        balken.style.width = `${Math.max(0, (e.kosten / groesste) * 100)}%`;
        spur.appendChild(balken);
        feld.append(zeile, spur, knoten("small", null, this._hkWaerme(e)));
        return feld;
      });
    }

    /** Der Zähler der AeroWIN trennt Heizen und Kühlen nicht. */
    _hkName(e) {
      const name = knoten("span", null, e.name || this._t(e.kuehlt ? "Heizen und Kühlen" : NAMEN[e.art] || e.art));
      if (e.name) name.dataset.roh = "";
      return name;
    }

    _hkWaerme(e) {
      const kwh = this._hkZahl(e.kwh, e.kwh < 10 ? 1 : 0);
      const text =
        e.je_kwh === null || e.je_kwh === undefined
          ? this._tMit("{kwh}\u202fkWh Wärme", { kwh })
          : this._tMit("{kwh}\u202fkWh Wärme zu {preis}\u202fct", { kwh, preis: this._hkZahl(e.je_kwh, 1) });
      return e.geschaetzt ? `${text}, ${this._t("geschätzt")}` : text;
    }

    _hkSeit({ seit }) {
      if (!seit) return [];
      const datum = kalenderdatumText(seit, this._hass, this._panelSprache());
      return [knoten("div", "befund-leise", this._tMit("Gezählt seit {datum}", { datum }))];
    }

    _hkHinweise(a) {
      const p = a.pelletpreise;
      const texte = (a.ohne_preis || []).map((art) =>
        this._tMit("{brennstoff}: Für die Kosten fehlt der Preis. Trage ihn unter „Wartung“ bei der letzten Lieferung ein.", { brennstoff: this._t(NAMEN[art] || art) })
      );
      if (p) {
        texte.push(
          this._tMit("Die Steuerung rechnet mit {steuerung} je Tonne Pellets, die letzte Lieferung kostete {lieferung}.", {
            steuerung: this._hkEuro(p.steuerung),
            lieferung: this._hkEuro(p.lieferung),
          })
        );
      }
      return texte;
    }
  };
