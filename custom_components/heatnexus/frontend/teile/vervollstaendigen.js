/**
 * Karte „HeatNexus vervollständigen“ oben auf der Seite „Einstellungen“. Mixin von `heatnexus-panel.js`.
 * Welche Punkte zur Anlage passen und welche eingerichtet sind, nennt der Server je Eintrag.
 */

import { knoten, roh } from "./einstellungsfelder.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const IGNORIEREN = "heatnexus/einstellungen/ignorieren";
// Wohin „Einrichten“ führt: zu einem Bereich der Einstellungen oder in einen Reiter.
const PUNKTE = {
  quellen: { titel: t("Weitere Wärmequellen"), symbol: "mdi:fireplace", stelle: 0, bereich: "quellen" },
  strompreis: { titel: t("Strompreis"), symbol: "mdi:transmission-tower", stelle: null, bereich: "strompreis" },
  automatik: { titel: t("Automatik"), symbol: "mdi:home-thermometer-outline", reiter: "automatik" },
  brennstoff: { titel: t("Erste Brennstofflieferung"), symbol: "mdi:truck-delivery-outline", reiter: "wartung" },
  aussentemperatur: { titel: t("Außentemperatur"), symbol: "mdi:thermometer", stelle: null, bereich: "oberflaeche" },
};

export const VervollstaendigenMixin = (Basis) =>
  class extends Basis {
    /** Je Eintrag eine Karte, solange einer ihrer Punkte offen ist. */
    _vorschlagskarten() {
      return (this._es.eintraege || []).filter((eintrag) => this._vorschlaege(eintrag).some((p) => !p.eingerichtet)).map((eintrag) => this._vorschlagskarte(eintrag));
    }

    /** Ein Punkt, dessen Reiter der Benutzer ausgeblendet hat, führte ins Leere. */
    _vorschlaege({ vorschlaege = [] }) {
      const versteckt = this._reiterVersteckt();
      return vorschlaege.filter(({ punkt }) => PUNKTE[punkt] && !versteckt.has(PUNKTE[punkt].reiter));
    }

    _vorschlagskarte(eintrag) {
      const punkte = this._vorschlaege(eintrag);
      const offen = punkte.filter((p) => !p.eingerichtet);
      const fertig = punkte.length - offen.length;
      const karte = knoten("section", "karte vorschlaege");
      const kopf = knoten("div", "vorschlaege-kopf");
      const titel = knoten("h3", "", this._t("HeatNexus vervollständigen"));
      kopf.append(titel, knoten("span", "es-unter", offen.length === 1 ? this._t("1 Vorschlag") : this._tMit("{n} Vorschläge", { n: offen.length })));
      const balken = knoten("div", "vorschlaege-balken");
      balken.setAttribute("role", "progressbar");
      balken.setAttribute("aria-label", this._t("HeatNexus vervollständigen"));
      balken.setAttribute("aria-valuemin", "0");
      balken.setAttribute("aria-valuemax", String(punkte.length));
      balken.setAttribute("aria-valuenow", String(fertig));
      const fuellung = knoten("i");
      fuellung.style.width = `${(fertig / punkte.length) * 100}%`;
      balken.appendChild(fuellung);
      const liste = knoten("ul", "vorschlaege-liste");
      liste.append(...punkte.map((punkt) => this._vorschlagszeile(eintrag, punkt)));
      const fuss = knoten("div", "vorschlaege-fuss");
      fuss.appendChild(this._ignoriertaste(eintrag, offen, t("Alle ignorieren")));
      karte.append(kopf, ...(this._es.eintraege.length > 1 ? [roh("div", "es-unter", eintrag.titel)] : []), balken, liste, fuss);
      return karte;
    }

    _vorschlagszeile(eintrag, punkt) {
      const { titel, symbol } = PUNKTE[punkt.punkt];
      const name = this._t(titel);
      const zeile = knoten("li", "vorschlag");
      zeile.append(this._symbolKnoten(symbol), knoten("span", "es-name", name));
      if (punkt.eingerichtet) {
        const stand = knoten("span", "vorschlag-fertig");
        stand.append(this._symbolKnoten("mdi:check"), knoten("span", "", this._t("Eingerichtet")));
        zeile.appendChild(stand);
        return zeile;
      }
      const einrichten = knoten("button", "dialog-taste es-taste", this._t("Einrichten"));
      einrichten.type = "button";
      einrichten.dataset.feld = `vorschlag|${eintrag.entry_id}|${punkt.punkt}`;
      einrichten.setAttribute("aria-label", this._tRoh("{name} einrichten", { name }));
      einrichten.addEventListener("click", () => this._vorschlagEinrichten(eintrag, punkt));
      const ignorieren = this._ignoriertaste(eintrag, [punkt], t("Ignorieren"));
      ignorieren.setAttribute("aria-label", this._tRoh("{name} ignorieren", { name }));
      zeile.append(einrichten, ignorieren);
      return zeile;
    }

    _ignoriertaste(eintrag, punkte, titel) {
      const taste = knoten("button", "vorschlag-leise", this._t(titel));
      taste.type = "button";
      taste.addEventListener("click", () => this._vorschlaegeIgnorieren(eintrag, punkte.map(({ punkt }) => punkt)));
      return taste;
    }

    async _vorschlagEinrichten(eintrag, { punkt, anlage }) {
      const { stelle, bereich, reiter } = PUNKTE[punkt];
      if (bereich) {
        this._esBlaettern({ eintrag: eintrag.entry_id, stelle, bereich });
        return;
      }
      if (!(await this._esVerlassen())) return;
      const index = this._anlagen().findIndex(({ id }) => id === anlage);
      if (index >= 0 && this._anlagen().length > 1) this._anlageIndex = index;
      this._reiter = reiter;
      if (reiter === "wartung") this._befund = undefined;
      this._tastaturFokus = `[data-reiter="${reiter}"]`;
      this._zeichnen();
    }

    /** Der Server merkt sich die Punkte je Benutzer; der Fokus geht zum nächsten offenen Punkt. */
    async _vorschlaegeIgnorieren(eintrag, punkte) {
      const es = this._es;
      try {
        await this._hass.callWS({ type: IGNORIEREN, entry_id: eintrag.entry_id, punkte });
      } catch (err) {
        console.warn("HeatNexus: Vorschlag konnte nicht ignoriert werden", err);
        this._melden("Der Vorschlag konnte nicht ausgeblendet werden.");
        return;
      }
      eintrag.vorschlaege = eintrag.vorschlaege.filter(({ punkt }) => !punkte.includes(punkt));
      if (this._es !== es || this._abgebaut) return;
      const naechster = this._vorschlaege(eintrag).find((p) => !p.eingerichtet);
      es.fokus = naechster ? `vorschlag|${eintrag.entry_id}|${naechster.punkt}` : "kopf";
      this._esNeuZeichnen();
    }
  };
