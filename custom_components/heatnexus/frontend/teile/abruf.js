/**
 * Karte „Abruf“ im Reiter „Wartung“: Profil, Werte über Modbus TCP, Alter der Werte, Zugriffsprotokoll des InfoWIN Touch, Abfragen je Gerät,
 * am Touch 2.x der Sparbestand (`sparbestand.js`).
 * Mixin von `heatnexus-panel.js`. Alle Zahlen rechnet der Server (`abruflage.py`); hier werden sie nur gezeigt.
 */

import { ohneGruppen } from "./werte.js";
import { zeitTeile, zeitzone } from "./zeit.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const MINUTE_S = 60;
const STUNDE_S = 3600;
// Bis anderthalb Stunden in Minuten, darüber in Stunden, wie die Liste in den Optionen.
const MINUTEN_BIS_S = 90 * MINUTE_S;
const SCHONGANG = "schongang";
const STANDARD = "standard";
const INDIVIDUELL = "individuell";
const PROFILE = { standard: t("Standard"), schongang: t("Schongang"), individuell: t("Individuell") };
const OHNE = "–";

const ALTER = [
  ["messwerte", t("Messwerte")],
  ["betriebswerte", t("Betriebswerte")],
  ["einstellwerte", t("Einstellwerte")],
];
const T_NACHLESEN = t("Eine Änderung am Bediengerät erscheint in Home Assistant erst mit der nächsten Abfrage. Werte, die in Home Assistant gestellt werden, liest HeatNexus sofort nach.");
const T_STROMLOS = t("Die Heizung kurz stromlos machen und den Neustart danach unter „Reparaturen“ bestätigen.");
const T_DRINGEND = t("Das Protokoll ist fast voll. Die Heizung jetzt kurz stromlos machen. Der Abruf läuft weiter.");
const T_IM_SCHONGANG = t("Im Schongang kommt der nächste Hinweis erst nach der gewählten Laufzeit.");
// Was am Touch oder im Netz zu tun ist, damit Werte über Modbus TCP kommen; Schlüssel vom Server.
const T_MODBUS = {
  server_aus: t("Über Modbus TCP braucht HeatNexus weniger Abfragen und kann die Werte im Schongang öfter abrufen. Dazu am InfoWIN Touch unter Grundeinstellungen → Modbus TCP den Server einschalten. HeatNexus erkennt das innerhalb einer Stunde."),
  server_aus_ohne_register: t("Über Modbus TCP braucht HeatNexus weniger Abfragen und kann die Werte im Schongang öfter abrufen. Dazu am InfoWIN Touch unter Grundeinstellungen → Modbus TCP den Server einschalten und danach einmal „Register-Mapping initialisieren“ wählen. HeatNexus erkennt das innerhalb einer Stunde."),
  ohne_register: t("Modbus TCP ist eingeschaltet, hat aber noch keine Register. Dazu am InfoWIN Touch unter Grundeinstellungen → Modbus TCP einmal „Register-Mapping initialisieren“ wählen. Das Touch vergibt dabei alle Register neu. Andere Geräte mit Modbus müssen danach neu eingestellt werden. HeatNexus erkennt die Register innerhalb einer Stunde."),
  port_zu: t("Modbus TCP ist am InfoWIN Touch eingeschaltet, aber Port {port} nimmt keine Verbindung an. Prüfe, ob ein Router oder eine Firewall den Port sperrt. HeatNexus erkennt einen freigegebenen Port innerhalb einer Stunde. Einen anderen Port trägst du unter „Einstellungen → Verbindung“ ein."),
  weiterleitung: t("Modbus TCP ist am InfoWIN Touch eingeschaltet. Home Assistant erreicht das Touch aber über eine Weiterleitung im Router. In den Einstellungen den Port eintragen, den der Router für Modbus TCP weiterleitet."),
};
// Derselbe Grund kurz: im Kopf der zugeklappten Karte und als Wert der Zeile.
const MODBUS_STAND = {
  server_aus: [t("Modbus aus"), t("aus")],
  server_aus_ohne_register: [t("Modbus aus"), t("aus")],
  ohne_register: [t("Modbus ohne Register"), t("ohne Register")],
  port_zu: [t("Modbus ohne Verbindung"), t("ohne Verbindung")],
  weiterleitung: [t("Modbus-Port fehlt"), t("Port fehlt")],
};
const T_AUSFALL = t("Ausfall, Abruf über HTTP");
const T_FAELLIG = t("Neustart fällig");
const T_DRINGEND_KURZ = t("Neustart dringend");

const REPARATUREN = "/config/repairs";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Wie weit ein Zähler bis zu einer Schwelle steht, als Breite in Prozent. */
const anteil = (wert, ende) => `${Math.min(100, Math.max(0, (Number(wert) / ende) * 100)).toFixed(1)}%`;

export const AbrufMixin = (Basis) =>
  class extends Basis {
    _abrufDarf() {
      return Boolean(this._hass && this._hass.user && this._hass.user.is_admin);
    }

    /** Karte „Abruf“; ohne Lage vom Server, etwa bei einer nicht geladenen Steuerung, keine Karte. */
    _abrufKarte(anlage) {
      const abruf = (anlage.wartung || {}).abruf;
      if (!abruf) return null;
      // Das Zugriffsprotokoll gibt es nur am InfoWIN Touch und erst, sobald es gezählt wird.
      const protokoll = abruf.touch ? abruf.protokoll : null;
      const karte = this._karte(t("Abruf"));
      karte.classList.add("ab-karte");
      karte.append(
        this._abrufProfil(abruf),
        ...this._abrufModbus(abruf),
        ...this._abrufAbstaende(abruf),
        ...this._abrufProtokoll(abruf, protokoll),
        ...this._abrufJeGeraet(abruf),
        ...this._abrufMenueansicht(abruf)
      );
      const sparbestand = this._sparbestandAbschnitt(abruf);
      if (sparbestand) karte.appendChild(sparbestand);
      // Ein fälliger Neustart öffnet die Karte, weil nur er etwas verlangt; einen Ausfall behebt HeatNexus selbst.
      return this._faltkarte(karte, {
        kennung: `${anlage.id}|abruf`,
        titel: "Abruf",
        kopf: this._abrufKopf(abruf, protokoll),
        anlass: this._abrufStufe(protokoll),
      });
    }

    /** Der Stand im Kopf: was anliegt als Abzeichen beim Namen, dazu Profil und Weg der Werte. */
    _abrufKopf(abruf, protokoll) {
      const { ausfall = false, hinweis = null, werte = 0 } = abruf.modbus || {};
      const stufe = this._abrufStufe(protokoll);
      const abzeichen = (klasse, text) => knoten("span", `abzeichen ab-abzeichen ${klasse}`, text);
      const kopf = [];
      if (stufe) kopf.push(abzeichen(stufe, this._t(stufe === "dringend" ? T_DRINGEND_KURZ : T_FAELLIG)));
      if (ausfall) kopf.push(abzeichen("faellig", this._t(T_AUSFALL)));
      const grund = ausfall ? null : MODBUS_STAND[hinweis];
      if (grund && !stufe) kopf.push(abzeichen("hinweis falt-leise", this._tMit("{n} Hinweis", { n: 1 })));
      const modbus = grund ? this._t(grund[0]) : !ausfall && werte > 0 ? this._t("Modbus aktiv") : "";
      const profil = this._t(PROFILE[abruf.profil]);
      kopf.push(this._faltText([profil, modbus].filter(Boolean).join(" · ")));
      return kopf;
    }

    /** „faellig“ ab dem ersten Hinweis, „dringend“ ab dem zweiten, sonst leer. */
    _abrufStufe(protokoll) {
      if (!protokoll || !protokoll.hinweis_erreicht) return "";
      return protokoll.dringend ? "dringend" : "faellig";
    }

    _abrufZeile(titel, wert) {
      const zeile = knoten("div", "status-zeile");
      zeile.append(knoten("span", "titel", titel), knoten("span", "wert", wert));
      return zeile;
    }

    /** Ein Weg zu einer Seite von Home Assistant; die Seite wechselt ohne Neuladen, wie HA selbst navigiert. */
    _abrufLink(text, ziel) {
      const link = knoten("a", "ab-link", text);
      link.href = ziel;
      link.addEventListener("click", (ereignis) => {
        if (ereignis.button || ereignis.ctrlKey || ereignis.metaKey || ereignis.shiftKey || ereignis.altKey) return;
        ereignis.preventDefault();
        this._seiteWechseln(ziel);
      });
      return link;
    }

    _seiteWechseln(ziel) {
      window.history.pushState(null, "", ziel);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }

    _abrufProfil(abruf) {
      const wert = abruf.laufzeit_tage ? this._tMit("Schongang, {tage} Tage", { tage: abruf.laufzeit_tage }) : this._t(PROFILE[abruf.profil]);
      const zeile = this._abrufZeile(this._t("Profil"), wert);
      const { eintrag, schritt } = abruf.optionen || {};
      // Einstellungen ändern nur Administratoren; für alle anderen bliebe der Weg ohne Ziel.
      if (eintrag && this._abrufDarf()) {
        const taste = knoten("button", "ab-link", this._t("Ändern"));
        taste.type = "button";
        taste.setAttribute("aria-label", this._t("Profil in den Einstellungen ändern"));
        // „anlage_1“ nennt die zweite Steuerung des Eintrags.
        const stelle = Number(String(schritt || "").split("_")[1]) || 0;
        taste.addEventListener("click", () => this._einstellungenOeffnen({ eintrag, stelle, bereich: "abruf" }));
        zeile.appendChild(taste);
      }
      return zeile;
    }

    /** Wie viele Werte über Modbus TCP kommen; sonst der Ausfall oder was am Touch dafür zu tun ist. */
    _abrufModbus(abruf) {
      if (!abruf.modbus) return [];
      const { ausfall, hinweis, port } = abruf.modbus;
      const grund = MODBUS_STAND[hinweis];
      const wert = ausfall ? this._t(T_AUSFALL) : grund ? this._t(grund[1]) : this._abrufZahl(abruf.modbus.werte);
      const zeile = this._abrufZeile(this._t("Werte über Modbus TCP"), wert);
      if (ausfall) zeile.classList.add("umbruch");
      if (!T_MODBUS[hinweis]) return [zeile];
      return [zeile, knoten("p", "ab-meldung hinweis", this._tMit(T_MODBUS[hinweis], { port }))];
    }

    /** Wie alt Mess-, Betriebs- und Einstellwerte höchstens werden; lesbar in Minuten oder Stunden. */
    _abrufAbstaende(abruf) {
      const alter = abruf.alter_s || {};
      const teile = [
        knoten("h3", null, this._t("Abfrageintervall")),
        ...ALTER.map(([feld, name]) => this._abrufZeile(this._t(name), this._abrufDauer(alter[feld], abruf.profil === INDIVIDUELL))),
      ];
      if (abruf.profil !== STANDARD) teile.push(knoten("p", "ab-neben", this._t(T_NACHLESEN)));
      return teile;
    }

    /** Ganze Stunden für gerechnete Abstände; `genau` zeigt eingestellte Minuten mit einer Nachkommastelle. */
    _abrufDauer(sekunden, genau = false) {
      if (typeof sekunden !== "number" || !(sekunden > 0)) return OHNE;
      if (sekunden <= MINUTEN_BIS_S) return this._tMit("{n}\u202fmin", { n: Math.max(1, Math.round(sekunden / MINUTE_S)) });
      return this._tMit("{h}\u202fh", { h: this._festeZahl(sekunden / STUNDE_S, 0, genau ? 1 : 0) });
    }

    /** Zähler, Balken bis zum dringenden Hinweis und das Datum des Hinweises; erreicht, die Meldung. */
    _abrufProtokoll(abruf, protokoll) {
      if (!protokoll) return [];
      const seit = protokoll.seit ? this._tMit("Gezählt seit {datum}", { datum: this._abrufTag(protokoll.seit) }) : this._t("Gezählt");
      const teile = [
        knoten("h3", null, this._t("Protokoll des InfoWIN Touch")),
        this._abrufZeile(seit, this._abrufAnzahl(protokoll.anfragen)),
        ...this._abrufBalken(protokoll),
      ];
      // Erreicht ist das Datum immer heute; dann sprechen Abzeichen und Meldung.
      if (!protokoll.hinweis_erreicht && protokoll.hinweis_am) {
        const am = this._kalenderdatum(protokoll.hinweis_am);
        teile.push(this._abrufZeile(this._t("Neustart-Hinweis voraussichtlich am"), am));
      }
      const meldung = this._abrufMeldung(abruf, protokoll);
      if (meldung) teile.push(meldung);
      return teile;
    }

    /** Der Kalendertag eines Zeitpunkts in der Zone der Anzeige. */
    _abrufTag(zeitpunkt) {
      const { jahr, monat, tag } = zeitTeile(zeitpunkt, zeitzone(this._hass));
      return this._kalenderdatum(`${jahr}-${monat}-${tag}`);
    }

    /** „51.100 Abfragen“; eingesetzt ohne `_tMit`, das den Tausenderpunkt sonst als Dezimalzeichen läse. */
    _abrufAnzahl(anzahl) {
      const zahl = Number(anzahl);
      const text = Number.isFinite(zahl) ? Math.round(zahl).toLocaleString(this._zahlSprache(), ohneGruppen(this._hass)) : OHNE;
      return this._t("{anzahl} Abfragen").split("{anzahl}").join(text);
    }

    _abrufBalken(protokoll) {
      const ende = Number(protokoll.dringend_ab);
      if (!(ende > 0)) return [];
      const stufe = this._abrufStufe(protokoll);
      const balken = knoten("div", `ab-balken ${stufe}`.trim());
      balken.setAttribute("role", "img");
      balken.setAttribute("aria-label", this._t("Gezählte Abfragen bis zum dringenden Hinweis"));
      const fuellung = knoten("i");
      fuellung.style.width = anteil(protokoll.anfragen, ende);
      const marke = knoten("b");
      marke.style.left = anteil(protokoll.hinweis_ab, ende);
      balken.append(fuellung, marke);
      const achse = knoten("div", "ab-achse");
      achse.setAttribute("aria-hidden", "true");
      const hinweis = knoten("span", null, this._t("Neustart-Hinweis"));
      hinweis.style.left = anteil(protokoll.hinweis_ab, ende);
      achse.append(hinweis, knoten("span", "ende", this._t("dringend")));
      return [balken, achse];
    }

    _abrufMeldung(abruf, protokoll) {
      const stufe = this._abrufStufe(protokoll);
      if (!stufe) return null;
      const saetze = [this._t(stufe === "dringend" ? T_DRINGEND : T_STROMLOS)];
      // Im Standard kommt der Hinweis nach dem Neustart bald wieder; der Satz nennt den Ausweg.
      if (abruf.profil !== SCHONGANG) saetze.push(this._t(T_IM_SCHONGANG));
      const meldung = knoten("p", `ab-meldung ${stufe}`);
      meldung.appendChild(knoten("span", null, saetze.join(" ")));
      if (this._abrufDarf()) meldung.appendChild(this._abrufLink(this._t("Zum Hinweis"), REPARATUREN));
      return meldung;
    }

    /** Abfragen je Durchlauf je Gerät, dazu die Abfragen neben den Werten und die Summe. */
    _abrufJeGeraet(abruf) {
      const tabelle = knoten("table", "tabelle ab-tabelle");
      const kopf = knoten("tr");
      kopf.append(knoten("th", null, this._t("Gerät")), knoten("th", "zahl", this._t("Abfragen")));
      const koerper = knoten("tbody");
      (abruf.je_geraet || []).forEach((zeile) => {
        const name = knoten("td", null, zeile.name || this._t("Weitere Werte"));
        if (zeile.name) name.dataset.roh = "";
        koerper.appendChild(this._abrufTabellenzeile(name, zeile.anfragen_je_durchlauf));
      });
      koerper.appendChild(this._abrufTabellenzeile(knoten("td", null, this._t("Meldungen und Störspeicher")), abruf.nebenher_je_durchlauf));
      const summe = this._abrufTabellenzeile(knoten("td", null, this._t("Summe")), abruf.anfragen_je_durchlauf);
      summe.classList.add("summe");
      koerper.appendChild(summe);
      const thead = knoten("thead");
      thead.appendChild(kopf);
      tabelle.append(thead, koerper);
      return [
        knoten("h3", null, this._t("Abfragen je Durchlauf")),
        tabelle,
        knoten("p", "ab-neben", this._t("Eine deaktivierte Entität erzeugt keine Abfrage.")),
      ];
    }

    /** Jede Öffnung der Menüansicht liest alle Menüs einmal; am Touch zählt das im Protokoll mit. */
    _abrufMenueansicht(abruf) {
      if (typeof abruf.menueansicht_heute !== "number") return [];
      return [this._abrufZeile(this._t("Öffnungen der Menüansicht heute"), this._abrufZahl(abruf.menueansicht_heute))];
    }

    _abrufTabellenzeile(name, anzahl) {
      const zeile = knoten("tr");
      zeile.append(name, knoten("td", "zahl", this._abrufZahl(anzahl)));
      return zeile;
    }

    /** Ganze Abfragen; was unter einer halben liegt, mit einer Stelle, sonst stünde dort 0. */
    _abrufZahl(wert) {
      const zahl = Number(wert);
      if (wert === null || wert === undefined || !Number.isFinite(zahl)) return OHNE;
      const stellen = zahl > 0 && Math.round(zahl) === 0 ? 1 : 0;
      return zahl.toLocaleString(this._zahlSprache(), {
        minimumFractionDigits: stellen,
        maximumFractionDigits: stellen,
        ...ohneGruppen(this._hass),
      });
    }

    // -------------------------------------------------------------------
    // Punkt am Reiter „Wartung“, solange ein Neustart fällig ist
    // -------------------------------------------------------------------
    /** Ergänzt den Haken der Ebene auf Zeit am selben Reiter; deshalb steht dieses Mixin außen. */
    _reiterHaken() {
      const haken = super._reiterHaken ? super._reiterHaken() : {};
      const vorher = haken.wartung || {};
      const schmuck = (taste) => {
        if (vorher.schmuck) vorher.schmuck(taste);
        this._abrufPunkt(taste);
      };
      return { ...haken, wartung: { ...vorher, schmuck } };
    }

    _abrufPunkt(taste) {
      const anlagen = this._alleAnlagen() ? this._anlagen() : [this._aktuelleAnlage()].filter(Boolean);
      const faellig = anlagen.some((anlage) => this._abrufStufe(((anlage.wartung || {}).abruf || {}).protokoll));
      if (!faellig) return;
      taste.classList.add("punkt");
      taste.title = this._t(T_FAELLIG);
    }
  };
