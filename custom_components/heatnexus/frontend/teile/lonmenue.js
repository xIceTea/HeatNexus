/**
 * Karte „LON-Bridge“ am Ende der Einstellungen. Mixin von `heatnexus-panel.js`.
 * Ohne Bridge führt sie zur Anleitung, mit Bridge zeigt sie deren Zustand und was gerade zu tun ist.
 */

import { knoten, roh } from "./einstellungsfelder.js";

const t = (text) => text;

const SEITE = "https://xicetea.github.io/HeatNexus/lon-bridge/";
const GEFUNDEN = "/config/integrations/dashboard";
const BOARDS = { bridge: t("ESP32-Board"), core2: t("M5Stack Core2") };
const FRISCH_MS = 30000;

const GUT = "gut";
const WARTET = "wartet";
const ACHTUNG = "achtung";
const STOERUNG = "stoerung";

/** Je Zustand des Senders: Farbe, Wort und was zu tun ist. Die Schlüssel nennt die Bridge. */
const SENDER = {
  on: [GUT, t("Verbunden")],
  off: [ACHTUNG, t("Sender ausgeschaltet"), t("Auf der Seite der Bridge einschalten, dann liest HeatNexus die Werte.")],
  listening: [WARTET, t("Hört noch mit"), t("Danach liest HeatNexus die Werte von selbst.")],
  silent: [ACHTUNG, t("Kein Empfang am LON-Bus"), t("Strom der Heizung und Anschluss am Bus prüfen.")],
  rate: [ACHTUNG, t("LON-Bus mit 78 kbit/s"), t("Darüber kann die Bridge keine Werte lesen.")],
  taken: [ACHTUNG, t("Nummer der Bridge ist doppelt"), t("Ein anderes Gerät am LON-Bus benutzt dieselbe Nummer.")],
  fault: [STOERUNG, t("Fehler beim Senden"), t("Bridge stromlos machen und die Verdrahtung prüfen.")],
};
const WEG = [STOERUNG, t("Nicht erreichbar"), t("Strom und WLAN der Bridge prüfen.")];
const LIEST_EIN = [WARTET, t("Wird eingelesen"), t("Die Werte erscheinen danach von selbst.")];
const KEIN_GERAET = [ACHTUNG, t("Kein Gerät gefunden"), t("Auf der Seite der Bridge „Suchen“ wählen.")];

/** Seiten und Abschnitte der Anleitung in der englischen Fassung. */
const ENGLISCH = {
  "": "",
  einstellungen: "settings",
  fehlersuche: "troubleshooting",
  "fehlersuche#installation-und-wlan": "troubleshooting#installation-and-wi-fi",
  "fehlersuche#am-lon-bus": "troubleshooting#on-the-lon-bus",
};

/** Was die Zeile einer Bridge zeigt; ohne Antwort auf `lon_stand` gilt der Zustand der Steuerung. */
function lageVon(steuerung, stand) {
  if (stand && !stand.erreichbar) return WEG;
  const sender = stand && SENDER[stand.sender];
  if (sender && stand.sender !== "on") return sender;
  if (steuerung.zustand === "liest_ein") return LIEST_EIN;
  if (stand && stand.geraete === 0) return KEIN_GERAET;
  return steuerung.zustand === "verbunden" || sender ? SENDER.on : WEG;
}

export const LonMenueMixin = (Basis) =>
  class extends Basis {
    _lonBridges() {
      return ((this._es && this._es.eintraege) || []).flatMap((eintrag) => eintrag.steuerungen.filter((steuerung) => steuerung.lon_bridge));
    }

    /** Ohne Bridge entscheidet der Schalter; mit einer ist die Karte immer offen. */
    _lonAn() {
      return this._lonBridges().length > 0 || this._einstellungen().lon_bridge === true;
    }

    _lonKarte() {
      const karte = knoten("section", "karte es-karte es-lon");
      const bridges = this._lonBridges();
      const unter = bridges.length ? [] : [knoten("div", "es-unter", this._t("Für Kessel ohne Netzwerkanschluss. Werte werden nur gelesen."))];
      const kopf = this._esZeile(knoten("div", "es-name", this._t("LON-Bridge")), unter, bridges.length ? null : this._lonSchalter());
      kopf.insertBefore(this._symbolKnoten("mdi:chip"), kopf.children[0]);
      karte.appendChild(kopf);
      if (!this._lonAn()) return karte;
      const zeilen = knoten("div", "es-lonzeilen");
      zeilen.setAttribute("aria-live", "polite");
      karte.appendChild(zeilen);
      const stellen = () => zeilen.replaceChildren(...(bridges.length ? this._lonZeilen(bridges) : this._lonEinstieg()));
      stellen();
      this._es.lonStellen = stellen;
      this._lonAbfragen();
      return karte;
    }

    _lonSchalter() {
      const an = this._lonAn();
      const schalter = knoten("button", "automatik-schalter es-schalter");
      schalter.type = "button";
      schalter.dataset.feld = "lon_bridge";
      schalter.setAttribute("role", "switch");
      schalter.setAttribute("aria-label", this._t("LON-Bridge"));
      schalter.setAttribute("aria-checked", String(an));
      schalter.classList.toggle("an", an);
      schalter.appendChild(document.createElement("i"));
      schalter.addEventListener("click", () => this._einstellungSetzen({ lon_bridge: !an }, "Die Auswahl konnte nicht gespeichert werden."));
      return schalter;
    }

    /** Noch keine Bridge gekoppelt: eine gefundene hinzufügen, sonst die Anleitung. */
    _lonEinstieg() {
      const gefunden = (this._es.lon && this._es.lon.stand.gefunden) || [];
      const zeilen = gefunden.map((name) =>
        this._lonZeile(roh("div", "es-name", name), [knoten("div", "es-unter", this._t("Im Heimnetz gefunden"))], "Hinzufügen", GEFUNDEN, true)
      );
      const schritte = knoten("div", "es-unter", this._t("Bauen, Firmware aufspielen, anschließen"));
      return [...zeilen, this._lonZeile(knoten("div", "es-name", this._t("Bridge einrichten")), [schritte], "Anleitung öffnen", this._lonHilfe(""), !zeilen.length)];
    }

    _lonZeilen(bridges) {
      const je = (this._es.lon && this._es.lon.stand.bridges) || {};
      let hilfe = "fehlersuche";
      let weg = false;
      const zeilen = bridges.flatMap((steuerung) => {
        const stand = je[steuerung.adresse];
        const lage = lageVon(steuerung, stand);
        weg ||= lage === WEG;
        if (lage[0] === ACHTUNG || lage[0] === STOERUNG) hilfe = "fehlersuche#am-lon-bus";
        return [this._lonBridgezeile(steuerung, stand, lage), ...this._lonUpdatezeilen(stand)];
      });
      const hilfen = knoten("div", "es-zeile es-lonhilfe");
      hilfen.append(this._lonVerweis(knoten("a", "", this._t("Einstellungen und Sicherung")), this._lonHilfe("einstellungen")));
      // Die Zeile einer nicht erreichbaren Bridge hat die Fehlersuche schon als Taste.
      if (!weg) hilfen.append(this._lonVerweis(knoten("a", "", this._t("Fehlersuche")), this._lonHilfe(hilfe)));
      return [...zeilen, hilfen];
    }

    _lonBridgezeile(steuerung, stand, lageJetzt) {
      const [farbe, wort, rat] = lageJetzt;
      const lage = knoten("div", "es-unter");
      lage.appendChild(knoten("span", `es-lonlage ${farbe}`, this._t(wort)));
      if (farbe === GUT && stand && stand.firmware) {
        lage.append(roh("span", "", " · "), roh("span", "es-lonwert", this._tRoh("Firmware {version}", { version: stand.firmware })));
      }
      const unter = rat ? [lage, knoten("div", "es-unter", this._t(rat))] : [lage];
      const name = roh("div", "es-name", steuerung.name);
      if (lageJetzt === WEG) return this._lonZeile(name, unter, "Fehlersuche", this._lonHilfe("fehlersuche#installation-und-wlan"));
      const { adresse } = steuerung;
      const ziel = `http://${adresse.includes(":") ? `[${adresse}]` : adresse}/`;
      return this._lonZeile(name, unter, "Öffnen", ziel, lageJetzt === SENDER.off || lageJetzt === KEIN_GERAET);
    }

    /** Die Datei für das Board der Bridge; nennt sie ihr Board nicht, stehen beide zur Wahl. */
    _lonUpdatezeilen(stand) {
      const neu = stand && stand.neu;
      if (!neu) return [];
      const boards = BOARDS[stand.board] ? [stand.board] : Object.keys(BOARDS);
      return boards.map((board) => {
        const name = boards.length > 1 ? `${this._tRoh("Firmware {version}", { version: neu })} · ${this._t(BOARDS[board])}` : this._tRoh("Firmware {version} verfügbar", { version: neu });
        const unter = knoten("div", "es-unter", this._t("Herunterladen und auf der Seite der Bridge einspielen"));
        return this._lonZeile(roh("div", "es-name", name), [unter], "Herunterladen", `${SEITE}firmware/${board}-${neu}-firmware.bin`);
      });
    }

    /** Den Stand beim Öffnen holen und wieder, wenn er beim nächsten Aufbau älter ist als `FRISCH_MS`. */
    _lonAbfragen() {
      const es = this._es;
      if (es.lon && Date.now() - es.lon.zeit < FRISCH_MS) return;
      es.lonFrage ??= this._hass
        .callWS({ type: "heatnexus/lon_stand" })
        .catch(() => ({}))
        .then((stand) => {
          es.lon = { stand, zeit: Date.now() };
          es.lonFrage = null;
        });
      es.lonFrage.then(() => this._es === es && es.lonStellen());
    }

    /** Nach dem Besuch der Bridge-Seite stimmt der angezeigte Stand oft nicht mehr. */
    _lonAuffrischen() {
      if (!this._es || !this._es.lon) return;
      this._es.lon.zeit = 0;
      this._lonAbfragen();
    }

    _lonHilfe(seite) {
      const deutsch = this._panelSprache().startsWith("de");
      return SEITE + (deutsch ? seite : `en/${ENGLISCH[seite]}`);
    }

    _lonVerweis(verweis, adresse) {
      verweis.href = adresse;
      if (!adresse.startsWith("/")) {
        verweis.target = "_blank";
        verweis.rel = "noopener noreferrer";
        return verweis;
      }
      verweis.addEventListener("click", (ereignis) => {
        if (ereignis.button || ereignis.ctrlKey || ereignis.metaKey || ereignis.shiftKey || ereignis.altKey) return;
        ereignis.preventDefault();
        this._seiteWechseln(adresse);
      });
      return verweis;
    }

    _lonZeile(name, unter, taste, adresse, wichtig = false) {
      const verweis = this._lonVerweis(knoten("a", `dialog-taste es-taste${wichtig ? " akzent" : ""}`, this._t(taste)), adresse);
      verweis.setAttribute("aria-label", `${name.textContent}: ${this._t(taste)}`);
      return this._esZeile(name, unter, verweis);
    }
  };
