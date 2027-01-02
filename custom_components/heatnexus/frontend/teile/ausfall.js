/**
 * Ausfall der Steuerung: seit wann eine Anlage schweigt, für alle Reiter aus einer Quelle.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Der Sensor „Anlagenzustand“ bleibt bei
 * einem Ausfall verfügbar und nennt den letzten gelungenen Abruf.
 */

import { zeitpunktText } from "./zeit.js";

const ANMELDUNG = "anmeldung";
// Nur zum Übersetzen markiert; `_t` schlägt den Text erst bei der Anzeige nach.
const t = (text) => text;
// Was die LON-Bridge als Ursache nennt: Überschrift und nächster Schritt. Seltene Ursachen erklärt der Hinweis.
const BRIDGE = {
  lon_keine_antwort: [t("LON-Bridge nicht erreichbar"), t("Prüfe, ob die LON-Bridge Strom hat und im WLAN ist.")],
  lon_sender_aus: [t("Sender der LON-Bridge ist aus"), t("Schalte ihn auf der Seite der LON-Bridge ein.")],
  lon_sender_wartet: [t("Sender startet"), t("Der Start dauert beim ersten Mal zehn Minuten, nach einem Neustart eine Minute.")],
  lon_bus_still: [t("Kein Empfang am LON-Bus"), t("Prüfe, ob die Heizung eingeschaltet ist.")],
  lon_bus_andere_rate: [t("LON-Bus wird nicht unterstützt"), t("Der LON-Bus läuft mit 78 kbit/s. Die Bridge kann dort nur mithören.")],
  lon_keine_geraete: [t("Heizung antwortet nicht"), t("Prüfe, ob die Heizung eingeschaltet ist.")],
};
const BRIDGE_SONST = [t("LON-Bridge liefert keine Werte"), t("Was zu tun ist, steht unter Einstellungen → System → Reparaturen.")];
const bridgeText = (grund) => (String(grund).startsWith("lon_") ? BRIDGE[grund] || BRIDGE_SONST : null);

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

    /** Die Namen der Module, die nicht antworten, während die Steuerung selbst erreichbar ist. */
    _stummeModule(anlage) {
      const { anlagenzustand } = anlage || {};
      const sensor = anlagenzustand ? this._zustand(anlagenzustand) : null;
      return ((sensor && sensor.attributes) || {}).stumme_module || [];
    }

    /** Der Ausfall an der Anlage, zu der dieser Heizkreis mit seiner Automatik gehört. */
    _ausfallAmKreis(automatik) {
      const am = (anlage) => (anlage.heizkreise || []).some((kreis) => kreis.automatik === automatik);
      return this._ausfall(this._anlagen().find(am));
    }

    /** Die Überschrift zum Ausfall; ein abgelehntes Passwort ist kein Netzausfall. */
    _ausfallTitel({ grund }, titel) {
      const bridge = bridgeText(grund);
      if (bridge) return this._t(bridge[0]);
      return this._t(grund === ANMELDUNG ? "Passwort abgelehnt" : titel);
    }

    /** Der Weg zur Seite der LON-Bridge; ohne Bridge keiner, und solange sie selbst schweigt, bleibt er verborgen. */
    _bridgeLink(anlage) {
      if (!anlage.bridge_seite) return null;
      const link = this._bridgeSeitenlink(anlage.bridge_seite);
      this._bindungen.push(() => {
        const { grund } = this._ausfall(anlage) || {};
        link.hidden = !bridgeText(grund) || grund === "lon_keine_antwort";
      });
      return link;
    }

    _bridgeSeitenlink(seite) {
      const link = document.createElement("a");
      link.className = "ab-link bridge-link";
      link.href = seite;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = this._t("Seite der LON-Bridge öffnen");
      return link;
    }

    /** Ein Satz zum Ausfall: `mit` hat den Platzhalter {zeit}, `ohne` gilt, wenn der Zeitpunkt unbekannt ist. */
    _ausfallSatz({ seit, grund }, mit, ohne) {
      const bridge = bridgeText(grund);
      if (bridge) {
        const rat = this._t(bridge[1]);
        return seit ? `${this._ausfallSatz({ seit }, "Seit {zeit} Uhr keine neuen Werte.", "")} ${rat}` : rat;
      }
      if (grund === ANMELDUNG) {
        mit = "Seit {zeit} Uhr lehnt die Steuerung das Passwort ab. Zugangsdaten unter Geräte & Dienste neu eingeben.";
        ohne = "Die Steuerung lehnt das Passwort ab. Zugangsdaten unter Geräte & Dienste neu eingeben.";
      }
      if (!seit) return this._t(ohne);
      const sprache = this._panelSprache();
      const { locale } = this._hass;
      // Vor dem deutschen „Uhr“ stehen immer 24 Stunden, auch wenn das Profil AM und PM vorsieht.
      const hass = String(sprache).startsWith("de") ? { ...this._hass, locale: { ...locale, time_format: "24" } } : this._hass;
      return this._tMit(mit, { zeit: zeitpunktText(seit, hass, undefined, sprache) });
    }
  };
