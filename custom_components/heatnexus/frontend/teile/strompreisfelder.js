/**
 * Seite „Einstellungen“: was der Bereich „Strompreis“ über seine Felder hinaus zeigt. Mixin von `heatnexus-panel.js`.
 * Der Endpreis rechnet mit dem Entwurf, damit er schon vor dem Speichern stimmt.
 */

import { knoten, roh } from "./einstellungsfelder.js";
import { ohneGruppen } from "./werte.js";

const ART = "strompreis_art";
const FEST = "strompreis_fest";
const ENTITAET = "strompreis_entitaet";
const LIEFERT = "strompreis_liefert";
const ZUSCHLAG = "strompreis_zuschlag";
const STEUER = "strompreis_steuer";

export const StrompreisfelderMixin = (Basis) =>
  class extends Basis {
    /** Ein Feld nur zeigen, solange die anderen Felder so stehen, wie es der Server nennt. */
    _esNurBei(zeile, bedingung, felder) {
      const noetig = felder.filter(({ feld }) => feld.kennung in bedingung);
      this._esBinden(() => (zeile.hidden = noetig.some(({ feld, zugriff }) => zugriff.wert() !== bedingung[feld.kennung])));
    }

    _esPreiswert(felder, kennung) {
      const gefunden = felder.find(({ feld }) => feld.kennung === kennung);
      return gefunden ? gefunden.zugriff.wert() : null;
    }

    _esPreistext(preis) {
      const zahl = preis.toLocaleString(this._zahlSprache(), { minimumFractionDigits: 1, maximumFractionDigits: 2, ...ohneGruppen(this._hass) });
      return `${zahl}\u202fct/kWh`;
    }

    /** Hinter dem Namen des Bereichs: der gespeicherte feste Preis oder der Name der Entität. */
    _esPreiskurz(felder) {
      const wert = (kennung) => (felder.find(({ feld }) => feld.kennung === kennung) || { feld: {} }).feld.wert;
      if (wert(ART) === "fest") return wert(FEST) ? this._esPreistext(wert(FEST)) : this._t("Nicht eingetragen");
      const zustand = this._hass.states[wert(ENTITAET)];
      return (zustand && zustand.attributes.friendly_name) || wert(ENTITAET) || this._t("Nicht eingetragen");
    }

    /** Marktpreis plus Zuschlag, darauf die Steuer; `text` nennt sonst, was fehlt. */
    _esEndpreis(felder) {
      const wert = (kennung) => this._esPreiswert(felder, kennung);
      const zustand = this._hass.states[wert(ENTITAET)];
      const preis = zustand ? parseFloat(zustand.state) : NaN;
      if (!Number.isFinite(preis)) return { text: "–" };
      const { faktoren } = felder.find(({ feld }) => feld.kennung === ENTITAET).feld.stand;
      const einheit = String(zustand.attributes.unit_of_measurement || "").replace(/\s/g, "").toLowerCase();
      if (!(einheit in faktoren)) return { text: "–", hinweis: this._t("Die Entität braucht eine Einheit wie ct/kWh, €/kWh oder €/MWh.") };
      const markt = preis * faktoren[einheit];
      const ende = wert(LIEFERT) === "endpreis" ? markt : (markt + (wert(ZUSCHLAG) || 0)) * (1 + (wert(STEUER) || 0) / 100);
      return { text: this._esPreistext(ende) };
    }

    _esEndpreiszeile(felder) {
      const wert = knoten("div", "es-wert");
      const hinweis = knoten("div", "es-unter");
      const zeile = this._esZeile(knoten("div", "es-name", this._t("Endpreis jetzt")), [hinweis], wert);
      this._esBinden(() => {
        zeile.hidden = this._esPreiswert(felder, ART) !== "entitaet";
        if (zeile.hidden) return;
        const ergebnis = this._esEndpreis(felder);
        wert.textContent = ergebnis.text;
        hinweis.textContent = ergebnis.hinweis || "";
        hinweis.hidden = !ergebnis.hinweis;
      });
      return zeile;
    }

    /** Eine leere Preis-Entität des Energy Pilot mit der des Hauses füllen; gesetzt wird sie nur auf Druck. */
    _esVorschlagtaste(feld, zugriff) {
      const vorschlag = (feld.stand || {}).vorschlag;
      if (!vorschlag) return null;
      const zustand = this._hass.states[vorschlag];
      const name = (zustand && zustand.attributes.friendly_name) || vorschlag;
      const taste = roh("button", "dialog-taste es-taste", this._tRoh("{name} übernehmen", { name }));
      taste.type = "button";
      taste.addEventListener("click", () => zugriff.setzen(vorschlag));
      return taste;
    }
  };
