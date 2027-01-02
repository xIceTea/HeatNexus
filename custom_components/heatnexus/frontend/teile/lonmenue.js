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
  off: [ACHTUNG, t("Sender ausgeschaltet"), t("Ohne Sender kommen keine Werte. Schalte ihn auf der Seite der Bridge ein.")],
  listening: [WARTET, t("Sender startet"), t("Das dauert beim ersten Mal zehn Minuten, nach einem Neustart eine Minute. Danach kommen die Werte von selbst.")],
  silent: [ACHTUNG, t("Kein Empfang am LON-Bus"), t("Ist die Heizung eingeschaltet, prüfe den Anschluss von A, B und Masse.")],
  rate: [ACHTUNG, t("LON-Bus wird nicht unterstützt"), t("Er läuft mit 78 kbit/s. Die Bridge kann dort nur mithören und keine Werte abrufen.")],
  taken: [ACHTUNG, t("Busadresse doppelt vergeben"), t("Sind zwei Bridges angeschlossen, zieh das LON-Kabel der einen ab und schalte den Sender wieder ein. Hast du nur eine, lass ihn aus. Geräte der Heizung bleiben angeschlossen.")],
  fault: [STOERUNG, t("Fehler beim Senden"), t("Die Bridge hat den Sender abgeschaltet. Ziehe ihr Netzteil und prüfe die Verdrahtung, bevor du es wieder einsteckst.")],
  no_devices: [ACHTUNG, t("Keine Geräte gefunden"), t("Prüfe, ob die Heizung eingeschaltet ist, und wähle dann auf der Seite der Bridge „Suchen“.")],
  version: [ACHTUNG, t("Firmware passt nicht zu HeatNexus"), t("Aktualisiere die Firmware auf der Seite der Bridge und HeatNexus in Home Assistant.")],
  password: [ACHTUNG, t("Passwort abgelehnt"), t("Gib das aktuelle Passwort der Bridge ein.")],
};
const WEG = [STOERUNG, t("Nicht erreichbar"), t("Prüfe Strom und WLAN der Bridge. Ist beides in Ordnung, hilft die Fehlersuche.")];
const LIEST_EIN = [WARTET, t("Wird eingelesen"), t("Die Werte erscheinen danach von selbst.")];
const FRAGT = [WARTET, t("Wird geprüft")];
// In diesen Lagen ändert sich von selbst nichts.
const RUHIG = [SENDER.on, SENDER.rate, SENDER.version];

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
  // Eine gerade geänderte Adresse hat noch niemand gefragt.
  return lon && !lon.stand.bridges ? WEG : FRAGT;
}

/** Ob sich an der Lage von selbst nichts ändert; eine ausgebliebene oder halbe Antwort zählt nicht dazu. */
const istRuhig = (steuerung, lon) => {
  const stand = (lon.stand.bridges || {})[steuerung.adresse];
  return Boolean(stand && stand.sender) && RUHIG.includes(lageVon(steuerung, lon));
};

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
        // Speichern ersetzt die Angaben der Steuerungen auch ohne Neuaufbau.
        const aktuelle = this._lonBridges();
        const aktiv = this.shadowRoot.activeElement;
        const ziel = aktiv && zeilen.contains(aktiv) ? aktiv.dataset.feld : null;
        zeilen.replaceChildren(...(aktuelle.length ? this._lonZeilen(aktuelle) : this._lonEinstieg()));
        gezeigt = stand;
        const wieder = ziel && [...zeilen.querySelectorAll("[data-feld]")].find((e) => e.dataset.feld === ziel);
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
        const text = streifen.hidden ? "" : `${steuerung.name}: ${this._t(lage[1])}`;
        // Auch gleicher Text, neu gesetzt, würde noch einmal vorgelesen.
        if (streifen.textContent !== text) streifen.textContent = text;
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
        this._lonZeile(roh("div", "es-name", name), [knoten("div", "es-unter", this._t("Im Heimnetz gefunden. Füge sie erst hinzu, wenn sie am Kessel angeschlossen ist und ihr Sender läuft. Das Passwort hat die Installation angezeigt."))], "Hinzufügen", GEFUNDEN, name, true)
      );
      const schritte = knoten("div", "es-unter", this._t("Bauen, Firmware aufspielen, anschließen"));
      return [...zeilen, this._lonZeile(knoten("div", "es-name", this._t("Bridge einrichten")), [schritte], "Anleitung öffnen", this._lonHilfe(""), "einrichten", !zeilen.length)];
    }

    _lonZeilen(bridges) {
      const je = (this._es.lon && this._es.lon.stand.bridges) || {};
      const lagen = bridges.map((steuerung) => ({ steuerung, stand: je[steuerung.adresse], lage: lageVon(steuerung, this._es.lon) }));
      const zeilen = lagen.flatMap(({ steuerung, stand, lage }) => [this._lonBridgezeile(steuerung, stand, lage), ...this._lonUpdatezeilen(steuerung, stand)]);
      const hilfen = knoten("div", "es-zeile es-lonhilfe");
      hilfen.append(knoten("span", "", this._t("Anleitung:")));
      const verweis = (feld, text, adresse) => hilfen.append(this._lonVerweis(roh("a", "", text), adresse, feld));
      if (lagen.some(({ stand }) => stand && stand.neu)) verweis("hilfe", this._t("So geht das Update"), this._lonHilfe("einstellungen#aktualisieren"));
      else verweis("hilfe", this._t("Einstellungen und Sicherung"), this._lonHilfe("einstellungen"));
      if (!lagen.some(({ lage }) => FEHLERSUCHE.includes(lage))) {
        const am = (...gesucht) => lagen.some(({ lage }) => gesucht.includes(lage));
        const abschnitt = am(SENDER.off, SENDER.listening, SENDER.no_devices) ? "#am-lon-bus" : am(SENDER.password) ? "#in-home-assistant" : "";
        verweis("fehlersuche", this._t("Fehlersuche"), this._lonHilfe(`fehlersuche${abschnitt}`));
      }
      return [...zeilen, hilfen];
    }

    /** Zwei gleich benannte Bridges unterscheidet nur ihre Adresse. */
    _lonName({ name, adresse }) {
      return this._lonBridges().filter((bridge) => bridge.name === name).length > 1 ? `${name} (${adresse})` : name;
    }

    _lonBridgezeile(steuerung, stand, lageJetzt) {
      const [farbe, wort, rat] = lageJetzt;
      const lage = knoten("div", "es-unter");
      lage.appendChild(knoten("span", `es-lonlage ${farbe}`, this._t(wort)));
      if (farbe === GUT && stand && stand.firmware) {
        lage.append(roh("span", "", " · "), roh("span", "es-lonwert", this._tRoh("Firmware {version}", { version: stand.firmware })));
      }
      const unter = rat ? [lage, knoten("div", "es-unter", this._t(rat))] : [lage];
      const bezeichnung = this._lonName(steuerung);
      const name = roh("div", "es-name", bezeichnung);
      if (FEHLERSUCHE.includes(lageJetzt)) {
        if (lageJetzt === WEG) {
          // Nach einem Wechsel des Routers hat die Bridge oft nur eine neue Adresse.
          unter.push(this._lonAdresstaste(steuerung, "es-lonseite", "adresse"));
        } else {
          const seite = this._lonVerweis(knoten("a", "es-lonseite", this._t("Seite der Bridge öffnen")), seiteVon(steuerung), `${steuerung.adresse}|seite`);
          seite.setAttribute("aria-label", `${bezeichnung}: ${seite.textContent}`);
          unter.push(seite);
        }
        const abschnitt = lageJetzt === WEG ? "installation-und-wlan" : "am-lon-bus";
        return this._lonZeile(name, unter, "Fehlersuche", this._lonHilfe(`fehlersuche#${abschnitt}`), steuerung.adresse, lageJetzt !== SENDER.rate);
      }
      if (lageJetzt === SENDER.password) return this._esZeile(name, unter, this._lonAdresstaste(steuerung, "dialog-taste es-taste akzent"));
      if (lageJetzt === SENDER.on) unter.push(this._lonAdresstaste(steuerung, "es-lonseite", "adresse"));
      return this._lonZeile(name, unter, "Öffnen", seiteVon(steuerung), steuerung.adresse, lageJetzt === SENDER.off || lageJetzt === SENDER.no_devices);
    }

    /** Dieselbe Taste wie unter „Verbindung“, mit eigenem Aussehen und der Kennung der Zeile für den Fokus. */
    _lonAdresstaste(steuerung, aussehen, feld = "") {
      const { entry_id: eintrag, steuerungen } = this._es.eintraege.find((e) => e.steuerungen.includes(steuerung));
      const stelle = steuerungen.indexOf(steuerung);
      const taste = this._esAdresstaste(eintrag, stelle, steuerung);
      taste.className = aussehen;
      taste.dataset.feld = `lon|${steuerung.adresse}${feld && `|${feld}`}`;
      return taste;
    }

    _lonUpdatezeilen({ adresse }, stand) {
      const neu = stand && stand.neu;
      if (!neu) return [];
      const name = roh("div", "es-name", this._tRoh("Firmware {version} verfügbar", { version: neu }));
      const unter = knoten("div", "es-unter", this._t("Lade die Datei herunter, öffne die Seite der Bridge und wähle die Datei dort unter „Firmware“ aus."));
      return [this._lonZeile(name, [unter], "Herunterladen", `${SEITE}firmware/heatnexus-lon-${neu}-firmware.bin`, `${adresse}|update`)];
    }

    /** Den Stand holen, wenn er älter ist als `FRISCH_MS`; was sich von selbst ändert, danach wieder. */
    _lonAbfragen(sofort = false) {
      const es = this._es;
      const bekannt = es.lon && this._lonBridges().every(({ adresse }) => adresse in (es.lon.stand.bridges || {}));
      if (!sofort && bekannt && Date.now() - es.lon.zeit < FRISCH_MS) return;
      es.lonFrage ??= this._hass
        .callWS({ type: "heatnexus/lon_stand" })
        .catch(() => ({}))
        .then((stand) => {
          es.lon = { stand, zeit: Date.now() };
          es.lonFrage = null;
          if (this._es !== es) return;
          es.lonStellen.forEach((stellen) => stellen());
          this._zeitgeberLoesen(es.lonWieder);
          const bridges = this._lonBridges();
          // Ohne Bridge wartet die offene Karte darauf, dass sich eine meldet.
          if (bridges.length && bridges.every((steuerung) => istRuhig(steuerung, es.lon))) return;
          es.lonWieder = this._zeitgeber(() => {
            const zuSehen = [".es-lon", ".es-streifen"].some((wahl) => this.shadowRoot.querySelector(wahl));
            if (this._es === es && document.visibilityState !== "hidden" && zuSehen) this._lonAbfragen(true);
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

    /** `feld` ist die Kennung, über die der Fokus einen Neuaufbau übersteht. */
    _lonVerweis(verweis, adresse, feld) {
      verweis.dataset.feld = `lon|${feld}`;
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

    _lonZeile(name, unter, taste, adresse, feld, wichtig = false) {
      const verweis = this._lonVerweis(knoten("a", `dialog-taste es-taste${wichtig ? " akzent" : ""}`, this._t(taste)), adresse, feld);
      verweis.setAttribute("aria-label", `${name.textContent}: ${this._t(taste)}`);
      return this._esZeile(name, unter, verweis);
    }
  };
