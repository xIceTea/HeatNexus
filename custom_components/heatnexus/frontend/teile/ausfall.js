/**
 * Ausfall der Steuerung: seit wann eine Anlage schweigt, für alle Reiter aus einer Quelle.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Der Sensor „Anlagenzustand“ bleibt bei
 * einem Ausfall verfügbar und nennt den letzten gelungenen Abruf.
 */

import { zeitpunktText } from "./zeit.js";

const ANMELDUNG = "anmeldung";

export const AusfallMixin = (Basis) =>
  class extends Basis {
    /** `{ seit, grund }`, solange die Steuerung schweigt oder das Passwort ablehnt, `seit` als ISO-Zeitpunkt oder `null`;
        antwortet sie, `null`. */
    _ausfall(anlage) {
      const { anlagenzustand, kesselzustand } = anlage || {};
      const sensor = anlagenzustand ? this._zustand(anlagenzustand) : null;
      if (sensor && sensor.state !== "unavailable") {
        if (sensor.state !== "nicht_erreichbar") return null;
        const { zuletzt_gelesen: seit = null, grund = null } = sensor.attributes || {};
        return { seit, grund };
      }
      // Ohne den Sensor zeigt nur der Bezugswert des Kessels den Ausfall, dann ohne Zeitpunkt.
      const bezug = kesselzustand ? this._zustand(kesselzustand.bezug) : null;
      return bezug && bezug.state === "unavailable" ? { seit: null, grund: null } : null;
    }

    /** Der Ausfall an der Anlage, zu der dieser Heizkreis mit seiner Automatik gehört. */
    _ausfallAmKreis(automatik) {
      const am = (anlage) => (anlage.heizkreise || []).some((kreis) => kreis.automatik === automatik);
      return this._ausfall(this._anlagen().find(am));
    }

    /** Die Überschrift zum Ausfall; ein abgelehntes Passwort ist kein Netzausfall. */
    _ausfallTitel({ grund }, titel) {
      return this._t(grund === ANMELDUNG ? "Passwort abgelehnt" : titel);
    }

    /** Ein Satz zum Ausfall: `mit` hat den Platzhalter {zeit}, `ohne` gilt, wenn der Zeitpunkt unbekannt ist. */
    _ausfallSatz({ seit, grund }, mit, ohne) {
      if (grund === ANMELDUNG) {
        mit = "Seit {zeit} Uhr lehnt die Steuerung das Passwort ab. Zugangsdaten unter Geräte & Dienste neu eingeben.";
        ohne = "Die Steuerung lehnt das Passwort ab. Zugangsdaten unter Geräte & Dienste neu eingeben.";
      }
      if (!seit) return this._t(ohne);
      return this._tMit(mit, { zeit: zeitpunktText(seit, this._hass, undefined, this._panelSprache()) });
    }
  };
