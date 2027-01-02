/**
 * Karte „LON-Bridge“ am Ende der Einstellungen. Mixin von `heatnexus-panel.js`.
 * Ohne Bridge führt sie zur Anleitung, mit Bridge zeigt sie deren Zustand und was gerade zu tun ist.
 */

import { knoten, roh } from "./einstellungsfelder.js";

const t = (text) => text;

const SEITE = "https://xicetea.github.io/HeatNexus/lon-bridge/";
const GEFUNDEN = "/config/integrations/dashboard";
const FRISCH_MS = 30000;

const GUT = "gut";
const WARTET = "wartet";
const ACHTUNG = "achtung";
const STOERUNG = "stoerung";

/** Je Zustand des Senders: Farbe, Wort und was zu tun ist. Die Schlüssel nennt `heatnexus/lon_stand`. */
const SENDER = {
  on: [GUT, t("Verbunden")],
  off: [ACHTUNG, t("Sender ausgeschaltet"), t("Ohne Sender kommen keine Werte. Schalte ihn auf der Seite der Bridge ein und bleib beim ersten Mal am Kessel.")],
  listening: [WARTET, t("Sender startet"), t("Das dauert bis zu zehn Minuten. Danach liest HeatNexus die Werte von selbst.")],
  silent: [ACHTUNG, t("Kein Empfang am LON-Bus"), t("Prüfe, ob die Heizung Strom hat. Lass den Anschluss von einer Fachkraft prüfen.")],
  rate: [ACHTUNG, t("LON-Bus wird nicht unterstützt"), t("Er läuft mit 78 kbit/s. Die Bridge kann dort nur mithören und keine Werte abrufen.")],
  taken: [ACHTUNG, t("Busadresse doppelt vergeben"), t("Lass eine zweite Bridge von einer Fachkraft abklemmen und schalte danach den Sender wieder ein. Gibt es keine zweite Bridge, lass den Sender aus. Geräte der Heizung bleiben angeschlossen.")],
  fault: [STOERUNG, t("Fehler beim Senden"), t("Die Bridge hat den Sender abgeschaltet. Ziehe das Netzteil der Bridge und stecke es erst wieder ein, wenn eine Fachkraft die Verdrahtung geprüft hat.")],
  no_devices: [ACHTUNG, t("Keine Geräte gefunden"), t("Prüfe, ob die Heizung eingeschaltet ist, und wähle dann auf der Seite der Bridge „Suchen“.")],
  password: [ACHTUNG, t("Passwort abgelehnt"), t("Gib das aktuelle Passwort der Bridge ein.")],
};
const WEG = [STOERUNG, t("Nicht erreichbar"), t("Prüfe Strom und WLAN der Bridge. Ist beides in Ordnung, hilft die Fehlersuche.")];
const LIEST_EIN = [WARTET, t("Wird eingelesen"), t("Die Werte erscheinen danach von selbst.")];
const FRAGT = [WARTET, t("Wird geprüft")];
// In diesen Lagen ändert sich von selbst nichts.
const RUHIG = [SENDER.on, SENDER.rate];

/** Hier hilft die Anleitung weiter, nicht die Seite der Bridge. */
const FEHLERSUCHE = [SENDER.silent, SENDER.rate, SENDER.taken, SENDER.fault, WEG];

/** Seiten und Abschnitte der Anleitung in der englischen Fassung. */
const ENGLISCH = {
  "": "",
  einstellungen: "settings",
  "einstellungen#aktualisieren": "settings#update",
  fehlersuche: "troubleshooting",
  "fehlersuche#installation-und-wlan": "troubleshooting#installation-and-wi-fi",
  "fehlersuche#am-lon-bus": "troubleshooting#on-the-lon-bus",
  "fehlersuche#in-home-assistant": "troubleshooting#in-home-assistant",
};

/** Was die Zeile einer Bridge zeigt; `lon` ist die letzte Antwort auf `lon_stand`, ohne sie gilt der Zustand der Steuerung. */
function lageVon({ adresse, zustand: bekannt }, lon) {
  const stand = lon && (lon.stand.bridges || {})[adresse];
  if (stand && !stand.erreichbar) return WEG;
  const sender = stand && SENDER[stand.sender];
  if (sender && sender !== SENDER.on) return sender;
  const zustand = (stand && stand.zustand) || bekannt;
  if (zustand === "verbunden") return SENDER.on;
  // Der Sender läuft, nur die Werte fehlen noch: Home Assistant versucht es von selbst wieder.
  if (stand || zustand === "liest_ein") return LIEST_EIN;
  return lon ? WEG : FRAGT;
}

const seiteVon = ({ adresse }) => `http://${adresse.includes(":") ? `[${adresse}]` : adresse}/`;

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
      karte.appendChild(zeilen);
      let gezeigt = null;
      const stellen = () => {
        const stand = JSON.stringify(this._es.lon ? this._es.lon.stand : null);
        if (stand === gezeigt) return;
        gezeigt = stand;
        const aktiv = this.shadowRoot.activeElement;
        const kennung = (e) => e.href || e.dataset.feld;
        const ziel = aktiv && zeilen.contains(aktiv) ? kennung(aktiv) : null;
        zeilen.replaceChildren(...(bridges.length ? this._lonZeilen(bridges) : this._lonEinstieg()));
        const wieder = ziel && [...zeilen.querySelectorAll("a, button")].find((e) => kennung(e) === ziel);
        if (wieder) wieder.focus();
      };
      stellen();
      this._es.lonStellen.set("karte", stellen);
      this._lonAbfragen();
      return karte;
    }

    /** Warum eine Bridge keine Werte liefert; leer, bis sie geantwortet hat. */
    _lonStreifen(steuerung) {
      const streifen = knoten("div", "es-streifen");
      streifen.setAttribute("role", "status");
      const stellen = () => {
        const lage = lageVon(steuerung, this._es.lon);
        streifen.hidden = [FRAGT, LIEST_EIN, SENDER.on].includes(lage);
        streifen.textContent = streifen.hidden ? "" : `${steuerung.name}: ${this._t(lage[1])}`;
      };
      stellen();
      this._es.lonStellen.set(steuerung.adresse, stellen);
      this._lonAbfragen();
      return streifen;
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
        this._lonZeile(roh("div", "es-name", name), [knoten("div", "es-unter", this._t("Im Heimnetz gefunden. Füge sie erst hinzu, wenn sie am Kessel angeschlossen ist und ihr Sender läuft. Das Passwort hat die Installation angezeigt."))], "Hinzufügen", GEFUNDEN, true)
      );
      const schritte = knoten("div", "es-unter", this._t("Bauen, Firmware aufspielen, anschließen"));
      return [...zeilen, this._lonZeile(knoten("div", "es-name", this._t("Bridge einrichten")), [schritte], "Anleitung öffnen", this._lonHilfe(""), !zeilen.length)];
    }

    _lonZeilen(bridges) {
      const je = (this._es.lon && this._es.lon.stand.bridges) || {};
      const lagen = bridges.map((steuerung) => ({ steuerung, stand: je[steuerung.adresse], lage: lageVon(steuerung, this._es.lon) }));
      const zeilen = lagen.flatMap(({ steuerung, stand, lage }) => [this._lonBridgezeile(steuerung, stand, lage), ...this._lonUpdatezeilen(stand)]);
      const hilfen = knoten("div", "es-zeile es-lonhilfe");
      hilfen.append(knoten("span", "", this._t("Anleitung:")));
      const verweis = (text, adresse) => hilfen.append(this._lonVerweis(roh("a", "", text), adresse));
      if (lagen.some(({ stand }) => stand && stand.neu)) verweis(this._t("So geht das Update"), this._lonHilfe("einstellungen#aktualisieren"));
      else verweis(this._t("Einstellungen und Sicherung"), this._lonHilfe("einstellungen"));
      if (!lagen.some(({ lage }) => FEHLERSUCHE.includes(lage))) {
        const am = (...gesucht) => lagen.some(({ lage }) => gesucht.includes(lage));
        const abschnitt = am(SENDER.off, SENDER.listening, SENDER.no_devices) ? "#am-lon-bus" : am(SENDER.password) ? "#in-home-assistant" : "";
        verweis(this._t("Fehlersuche"), this._lonHilfe(`fehlersuche${abschnitt}`));
      }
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
      if (FEHLERSUCHE.includes(lageJetzt)) {
        if (lageJetzt !== WEG) {
          const seite = this._lonVerweis(knoten("a", "es-lonseite", this._t("Seite der Bridge öffnen")), seiteVon(steuerung));
          seite.setAttribute("aria-label", `${steuerung.name}: ${seite.textContent}`);
          unter.push(seite);
        }
        const abschnitt = lageJetzt === WEG ? "installation-und-wlan" : "am-lon-bus";
        return this._lonZeile(name, unter, "Fehlersuche", this._lonHilfe(`fehlersuche#${abschnitt}`), lageJetzt !== SENDER.rate);
      }
      if (lageJetzt === SENDER.password) return this._esZeile(name, unter, this._lonPassworttaste(steuerung));
      return this._lonZeile(name, unter, "Öffnen", seiteVon(steuerung), lageJetzt === SENDER.off || lageJetzt === SENDER.no_devices);
    }

    /** Dieselbe Taste wie unter „Verbindung“, mit eigener Kennung für den Fokus. */
    _lonPassworttaste(steuerung) {
      const { entry_id: eintrag, steuerungen } = this._es.eintraege.find((e) => e.steuerungen.includes(steuerung));
      const stelle = steuerungen.indexOf(steuerung);
      const taste = this._esAdresstaste(eintrag, stelle, steuerung);
      taste.classList.add("akzent");
      taste.dataset.feld = `lon|${eintrag}|${stelle}`;
      return taste;
    }

    _lonUpdatezeilen(stand) {
      const neu = stand && stand.neu;
      if (!neu) return [];
      const name = roh("div", "es-name", this._tRoh("Firmware {version} verfügbar", { version: neu }));
      const unter = knoten("div", "es-unter", this._t("Lade die Datei herunter, öffne die Seite der Bridge und wähle die Datei dort unter „Firmware“ aus."));
      return [this._lonZeile(name, [unter], "Herunterladen", `${SEITE}firmware/heatnexus-lon-${neu}-firmware.bin`)];
    }

    /** Den Stand holen, wenn er älter ist als `FRISCH_MS`; was sich von selbst ändert, danach wieder. */
    _lonAbfragen(sofort = false) {
      const es = this._es;
      if (!sofort && es.lon && Date.now() - es.lon.zeit < FRISCH_MS) return;
      es.lonFrage ??= this._hass
        .callWS({ type: "heatnexus/lon_stand" })
        .catch(() => ({}))
        .then((stand) => {
          es.lon = { stand, zeit: Date.now() };
          es.lonFrage = null;
          if (this._es !== es) return;
          es.lonStellen.forEach((stellen) => stellen());
          this._zeitgeberLoesen(es.lonWieder);
          if (this._lonBridges().every((steuerung) => RUHIG.includes(lageVon(steuerung, es.lon)))) return;
          es.lonWieder = this._zeitgeber(() => {
            const offen = this._es === es && document.visibilityState !== "hidden" && this.shadowRoot.querySelector(".es-lon, .es-streifen");
            if (offen) this._lonAbfragen(true);
          }, FRISCH_MS);
        });
    }

    /** Nach dem Besuch der Bridge-Seite stimmt der angezeigte Stand oft nicht mehr. */
    _lonAuffrischen() {
      if (this._es && this._es.lon) this._lonAbfragen(true);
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
