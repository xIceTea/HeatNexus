/**
 * Pelletpreis am Lager: die Gruppe im Fenster „Brennstoff reicht bis“ und der Preis im Bereich „Pelletpreis“ der
 * Einstellungen. Der rechnet mit dem Entwurf, damit er schon vor dem Speichern stimmt. Mixin von `heatnexus-panel.js`.
 */

import { knoten } from "./einstellungsfelder.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const ENTITAET = "pelletpreis_entitaet";
const EINHEIT = "pelletpreis_einheit";
const JE_TONNE = { t: 1, kg: 1000 };
const T_EINHEIT_FREMD = t("Die Entität braucht eine Einheit wie €/t oder €/kg.");
const T_EINHEIT_WAEHLEN = t("Auswählen, ob der Preis je Tonne oder je kg gilt.");
// Warum der Vergleich fehlt; die Namen kommen aus `pelletpreis.py`.
const OHNE_VERGLEICH = {
  ohne_mittel: t("Für den Vergleich mit den letzten zwölf Monaten braucht es einen Sensor mit „state_class: measurement“."),
  andere_einheit: t("Der Vergleich mit den letzten zwölf Monaten fehlt, weil die Langzeitstatistik eine andere Einheit hat als die Entität."),
  zu_kurz: t("Der Vergleich mit den letzten zwölf Monaten erscheint, sobald 90 Tage aufgezeichnet sind."),
};

export const PelletpreisMixin = (Basis) =>
  class extends Basis {
    _ppJeTonne(preis, stellen = 0) {
      return this._mitWaehrung(`${this._festeZahl(preis, 0, stellen)}\u202f€/t`);
    }

    // --- Fenster „Brennstoff reicht bis“ ---------------------------------------

    /** Höchstens vier Zeilen: heute, letzte zwölf Monate, eine Lieferung wie zuletzt, bestellen bis. */
    _befundPelletpreis(b) {
      const p = (b.angaben || {}).pelletpreis;
      if (!p) return null;
      const zeilen = [
        p.jetzt ? ["Heute", this._ppJeTonne(p.jetzt, 2), this._ppAbstand(p.lieferung)] : null,
        p.jahr
          ? [
              "Letzte zwölf Monate",
              this._mitWaehrung(this._tMit("{tief} bis {hoch}\u202f€/t", { tief: this._festeZahl(p.jahr.tief, 0), hoch: this._festeZahl(p.jahr.hoch, 0) })),
              this._tMit("im Mittel {preis}", { preis: this._ppJeTonne(p.jahr.mittel) }),
            ]
          : null,
        p.kosten
          ? ["Lieferung wie zuletzt", this._mitWaehrung(`${this._festeZahl(p.kosten.preis, 0)}\u202f€`), `${this._festeZahl(p.kosten.menge, 0, 2)}\u202ft`]
          : null,
        p.bestellen_bis ? ["Bestellen bis", this._ppBestelltag(p), ""] : null,
      ].filter(Boolean);
      if (!zeilen.length) return null;
      const liste = knoten("div", "befund-vergleich");
      zeilen.forEach(([name, wert, dazu]) => {
        const zelle = knoten("span", null, wert);
        if (dazu) zelle.appendChild(knoten("div", "befund-leise", dazu));
        liste.append(knoten("span", null, this._t(name)), zelle);
      });
      return this._befundKlappe("pelletpreis", this._t("Pelletpreis"), p.jetzt ? this._ppJeTonne(p.jetzt, 2) : "", [liste]);
    }

    _ppAbstand(lieferung) {
      if (!lieferung) return "";
      const datum = this._kalenderdatum(lieferung.tag);
      const p = Math.round(Math.abs(lieferung.abstand));
      if (!p) return this._tMit("wie bei der Lieferung vom {datum}", { datum });
      const text = lieferung.abstand > 0 ? "{p}\u202f% mehr als bei der Lieferung vom {datum}" : "{p}\u202f% weniger als bei der Lieferung vom {datum}";
      return this._tMit(text, { p, datum });
    }

    _ppBestelltag({ bestellen_bis: tag, vorbei }) {
      const datum = this._kalenderdatum(tag);
      return vorbei ? this._tMit("{datum}, vorbei", { datum }) : datum;
    }

    // --- Einstellungen -----------------------------------------------------------

    /** Entität und Einheit aus dem Entwurf; `offen` heißt, die Entität nennt kein Gewicht. */
    _esPelletquelle(felder) {
      const { feld, zugriff } = felder.find((eintrag) => eintrag.feld.kennung === ENTITAET);
      const zustand = this._hass.states[zugriff.wert()];
      if (!zustand) return null;
      const { faktoren, offen, vergleich } = feld.stand;
      const einheit = String(zustand.attributes.unit_of_measurement || "").replace(/\s/g, "").toLowerCase();
      const ohneMittel = zustand.attributes.state_class !== "measurement";
      return {
        zustand,
        faktor: faktoren[einheit],
        offen: offen.includes(einheit),
        // Den Stand der Statistik kennt der Server nur zur gespeicherten Entität.
        grund: ohneMittel ? "ohne_mittel" : zugriff.wert() === feld.wert ? vergleich : null,
      };
    }

    /** Die Wahl „je Tonne oder je kg“ steht nur da, solange die Entität sie offen lässt. */
    _esNurOffen(zeile, felder) {
      this._esBinden(() => {
        const quelle = this._esPelletquelle(felder);
        zeile.hidden = !(quelle && quelle.offen);
      });
    }

    /** Der Preis je Tonne und was ihm oder dem Vergleich fehlt. */
    _esPelletpreis(felder) {
      const quelle = this._esPelletquelle(felder);
      if (!quelle) return { text: "–", hinweis: "" };
      const faktor = quelle.offen ? JE_TONNE[this._esPreiswert(felder, EINHEIT)] : quelle.faktor;
      if (!faktor) return { text: "–", hinweis: this._mitWaehrung(this._t(quelle.offen ? T_EINHEIT_WAEHLEN : T_EINHEIT_FREMD)) };
      const preis = parseFloat(quelle.zustand.state) * faktor;
      return { text: preis > 0 ? this._ppJeTonne(preis, 2) : "–", hinweis: quelle.grund ? this._t(OHNE_VERGLEICH[quelle.grund]) : "" };
    }

    _esPelletpreiszeile(felder) {
      const wert = knoten("div", "es-wert");
      const hinweis = knoten("div", "es-unter");
      const zeile = this._esZeile(knoten("div", "es-name", this._t("Preis heute")), [hinweis], wert);
      this._esBinden(() => {
        zeile.hidden = !this._esPreiswert(felder, ENTITAET);
        if (zeile.hidden) return;
        const ergebnis = this._esPelletpreis(felder);
        wert.textContent = ergebnis.text;
        hinweis.textContent = ergebnis.hinweis;
        hinweis.hidden = !ergebnis.hinweis;
      });
      return zeile;
    }

    /** Hinter dem Namen des Bereichs: der Name der gewählten Entität. */
    _esPelletkurz(felder) {
      const gewaehlt = (felder.find(({ feld }) => feld.kennung === ENTITAET) || { feld: {} }).feld.wert;
      const zustand = this._hass.states[gewaehlt];
      return (zustand && zustand.attributes.friendly_name) || gewaehlt || this._t("Nicht eingetragen");
    }
  };
