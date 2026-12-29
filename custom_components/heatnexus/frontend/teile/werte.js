/**
 * Zustände lesen: Text, Zahl, Name, und ob etwas läuft.
 *
 * Kein Wissen über die Anlage, nur über `hass.states`. Deshalb eigene Datei –
 * Oberfläche und Lovelace-Karte brauchen dieselben Griffe.
 */

import { OHNE_WERT } from "../ordnung.js";
import { kalendertagText, tageszeitText } from "./zeit.js";

// Zahlenformate aus dem HA-Profil, wie Home Assistant sie auf eine Sprache abbildet; `system` nimmt den Browser.
export const ZAHLENFORMAT = { comma_decimal: "en-US", decimal_comma: "de", space_comma: "fr", none: "en-US", system: undefined };
// „Keine Formatierung“ schreibt Home Assistant wie en-US, aber ohne Tausendertrenner.
export const ohneGruppen = (hass) => (hass && hass.locale && hass.locale.number_format === "none" ? { useGrouping: false } : {});
const ZAHLEN_DOMAENEN = ["sensor", "number", "input_number", "counter"];
// Domänen, deren Zustand Home Assistant auch ohne Einheit als Zahl schreibt.
const STELLWERT_DOMAENEN = ["number", "input_number", "counter"];
const DAUER_EINHEITEN = { d: "day", h: "hour", min: "minute", s: "second", ms: "millisecond" };
// Sprachen mit Leerzeichen vor „%“, wie `blankBeforePercent` in Home Assistant.
const LEER_VOR_PROZENT = ["cs", "de", "fi", "fr", "sk", "sv"];
// Dauern formatiert `Intl` ohne Abstand („1.234h“), Home Assistant mit einem breiten; die Anzeige trennt schmal.
const mitAbstand = (text) => String(text).replace(/(\d)[ \u00a0]?(\p{L})/gu, "$1\u202f$2");
/** Ein Zahlentext mit dem Minuszeichen der Anzeige, auf null Gerundetes ohne; Eingaben und Gesendetes behalten „-“. */
export const mitMinus = (text) => String(text).replace(/^-(?=0(?:[.,]0+)?(?![\d.,]))/, "").replace(/^-(?=\d)/, "−");
/** Derselbe Text für `title` und Vorleser, mit dem gewöhnlichen „-“. */
export const mitBindestrich = (text) => String(text).replace(/−(?=\d)/g, "-");
/** Der Strich für einen fehlenden Wert. */
export const KEIN_WERT = "–";
/** Den Wert in seinen Knoten schreiben; ohne Wert steht der Strich gedämpft da. */
export function wertZeigen(knoten, text) {
  knoten.textContent = text;
  knoten.classList.toggle("ohne-wert", text === KEIN_WERT);
}
// Attribute tragen vor °C ein normales Leerzeichen, weil Vorlagen sie lesen; die Anzeige trennt schmal.
export const schmalVorGrad = (text) => String(text).replace(/(\d) °C/g, "$1\u202f°C");

/** Eine Begründung der Automatik für die Anzeige: „AT“ ausgeschrieben. Attribut und Protokoll behalten die Kurzform. */
export const begruendungstext = (text) =>
  String(text || "")
    .replace(/, AT (?=[−-]?\d)/g, ", außen ")
    .replace(/\bAT\b/g, "Außentemperatur");
export const grundsprache = (sprache) => String(sprache || "").toLowerCase().split("-")[0];
/** Nachkommastellen einer Zahl, so wie JavaScript sie schreibt; „0.5“ hat eine. */
export const stellenVon = (zahl) => (String(zahl ?? "").split(".")[1] || "").length;
// Zeichen und Hundertstel je Währung; jede andere steht mit ihrem Code und „-ct“.
const WAEHRUNGEN = { SEK: ["SEK", "öre"], NOK: ["NOK", "øre"], DKK: ["DKK", "øre"], CHF: ["CHF", "Rp."] };
// Eine Zahl in Dreiergruppen; eine Null davor oder vier Ziffern am Stück gibt es dort nicht.
const TAUSENDER = /^[1-9]\d{0,2}(?:([.,])\d{3})(?:\1\d{3})*$/;
const schreibtPunkt = (sprache) => (1.5).toLocaleString(sprache).charAt(1) === ".";
// Ein und Aus je Sprache und Geräteklasse, wörtlich aus den Übersetzungen von Home Assistant
// (`binary_sensor`, `switch`). Eine eigene Tabelle, weil „Getrennt“ im Wörterbuch „Separate“ heißt.
const SCHALTWORTE = {
  de: { running: ["In Betrieb", "Nicht in Betrieb"], problem: ["Problem", "OK"], connectivity: ["Verbunden", "Getrennt"], _: ["Ein", "Aus"] },
  en: { running: ["Running", "Not running"], problem: ["Problem", "OK"], connectivity: ["Connected", "Disconnected"], _: ["On", "Off"] },
  nl: { running: ["Actief", "Niet actief"], problem: ["Probleem", "OK"], connectivity: ["Verbonden", "Verbroken"], _: ["Aan", "Uit"] },
};

/** Ein oder Aus eines Melders oder Schalters in der Sprache, sonst nichts; andere Sprachen lesen Englisch wie im Wörterbuch. */
export function schaltwort(entity, zustand, sprache) {
  const wert = zustand && zustand.state;
  if (!/^(binary_sensor|switch)\./.test(entity) || (wert !== "on" && wert !== "off")) return null;
  const worte = SCHALTWORTE[grundsprache(sprache)] || SCHALTWORTE.en;
  const [an, aus] = worte[(zustand.attributes || {}).device_class] || worte._;
  return wert === "on" ? an : aus;
}

export const WerteMixin = (Basis) =>
  class extends Basis {
    _zustand(entity) {
      if (this._gelesen) this._gelesen.add(entity);
      return this._hass && this._hass.states ? this._hass.states[entity] : undefined;
    }

    /** Ob sich etwas geändert hat, das die Anzeige liest: gelesene Entitäten oder Umgebung. */
    _hassGeaendert(alt, neu) {
      const umgebung = ["entities", "devices", "language", "locale", "config", "user", "themes", "formatEntityState"];
      if (umgebung.some((schluessel) => alt[schluessel] !== neu[schluessel])) return true;
      if (alt.states === neu.states) return false;
      const gelesen = this._gelesen || new Set();
      for (const entitaet of gelesen) {
        if ((alt.states || {})[entitaet] !== (neu.states || {})[entitaet]) return true;
      }
      return false;
    }

    _hatWert(entity) {
      const zustand = this._zustand(entity);
      return !!zustand && !OHNE_WERT.includes(String(zustand.state).toLowerCase());
    }

    /** Der Zustand als Text der Anzeige: Minuszeichen bei Zahlen, schmaler Abstand vor der Einheit. */
    _text(entity) {
      const text = this._zustandstext(entity);
      return this._hatWert(entity) ? this._anzeigetext(this._zustand(entity), text) : text;
    }

    _anzeigetext({ state, attributes = {} }, text) {
      const einheit = attributes.unit_of_measurement;
      const schmal = einheit && text.endsWith(einheit) ? text.slice(0, -einheit.length).replace(/[ \u00a0]$/, "\u202f") + einheit : text;
      return Number.isFinite(Number(state)) ? mitMinus(schmal) : schmal;
    }

    _zustandstext(entity) {
      const zustand = this._zustand(entity);
      if (!this._hatWert(entity)) return KEIN_WERT;
      const eigen = this._eigenerZustand(entity, zustand.state);
      if (eigen) return eigen;
      const zahl = this._zahlZustand(entity, zustand) || this._datumZustand(entity, zustand) || this._zeitZustand(entity, zustand);
      if (zahl) return zahl;
      if (this._hass.formatEntityState) {
        const text = this._hass.formatEntityState(zustand);
        return zustand.attributes.device_class === "duration" ? mitAbstand(text) : text;
      }
      const einheit = zustand.attributes.unit_of_measurement;
      return einheit ? `${zustand.state}\u202f${einheit}` : zustand.state;
    }

    /**
     * Der Zustandstext einer eigenen Entität in der Sprache des Panels. `formatEntityState`
     * beschriftet in der Sprache des Nutzers und mischte sonst zwei Sprachen auf einer Seite.
     */
    _eigenerZustand(entity, wert) {
      const eintrag = this._hass.entities && this._hass.entities[entity];
      if (!eintrag || eintrag.platform !== "heatnexus") return null;
      const texte = eintrag.translation_key && this._zustaende && this._zustaende[eintrag.translation_key];
      return (texte && texte[wert]) || this._schaltzustand(entity, wert);
    }

    /**
     * Die Wetterwörter von Home Assistant in einer Sprache, so wie die laufende Fassung sie nennt.
     * Beim ersten Bedarf geholt; bis dahin `null`, danach zeichnet das Panel an Ort und Stelle neu.
     */
    _wetterworte(sprache) {
      if (!this._wetterLager) this._wetterLager = {};
      const lager = this._wetterLager;
      if (sprache in lager) return lager[sprache];
      lager[sprache] = null;
      const vorne = "component.weather.entity_component._.state.";
      this._hass
        .callWS({ type: "frontend/get_translations", language: sprache, category: "entity_component", integration: ["weather"] })
        .then((antwort) => {
          const eintraege = Object.entries((antwort && antwort.resources) || {}).filter(([schluessel]) => schluessel.startsWith(vorne));
          lager[sprache] = Object.fromEntries(eintraege.map(([schluessel, wort]) => [schluessel.slice(vorne.length), wort]));
          this._gebaut = false;
          this._zeichnenAnOrt();
        })
        .catch((err) => console.warn("HeatNexus: Wetterwörter nicht geladen", err));
      return null;
    }

    /** Ein und Aus eigener Melder und Schalter in der Sprache des Panels, nach Geräteklasse wie in Home Assistant. */
    _schaltzustand(entity, wert) {
      return schaltwort(entity, { ...this._zustand(entity), state: wert }, this._panelSprache());
    }

    /**
     * Ein Messwert im Zahlenformat des Panels, solange das HA-Profil „Sprache“ wählt und
     * Panel und Nutzer verschiedene Sprachen sprechen; sonst formatiert Home Assistant.
     */
    _zahlZustand(entity, zustand, sprache = this._panelSprache()) {
      const locale = this._hass.locale || {};
      if (locale.number_format && locale.number_format !== "language") return null;
      if (!this._fremdeSprache(sprache)) return null;
      const { state, attributes = {} } = zustand;
      const einheit = attributes.unit_of_measurement;
      const domaene = entity.split(".")[0];
      const numerisch = einheit || attributes.state_class || STELLWERT_DOMAENEN.includes(domaene);
      if (!ZAHLEN_DOMAENEN.includes(domaene) || !numerisch || !/^-?\d+(\.\d+)?$/.test(state)) return null;
      if (attributes.device_class === "monetary") return null;
      const zahl = Number(state);
      const eintrag = (this._hass.entities && this._hass.entities[entity]) || {};
      // Wie `getNumberFormatOptions` in HA: ein ganzer Schritt bei ganzem Wert zeigt keine Nachkommastelle.
      const ganz = Number.isInteger(Number(attributes.step)) && Number.isInteger(zahl);
      const stellen = eintrag.display_precision ?? (ganz ? 0 : stellenVon(state));
      const format = { minimumFractionDigits: stellen, maximumFractionDigits: stellen };
      if (attributes.device_class === "duration" && DAUER_EINHEITEN[einheit]) {
        return mitAbstand(zahl.toLocaleString(sprache, { ...format, style: "unit", unit: DAUER_EINHEITEN[einheit], unitDisplay: "narrow" }));
      }
      const text = zahl.toLocaleString(sprache, format);
      if (!einheit) return text;
      const leer = einheit === "°" || (einheit === "%" && !LEER_VOR_PROZENT.includes(grundsprache(sprache))) ? "" : "\u202f";
      return `${text}${leer}${einheit}`;
    }

    /**
     * Ein Datum (`date`) mit Monatsnamen wie bei Home Assistant, aber in der Sprache des Panels,
     * wenn sie von der des Nutzers abweicht; ein im Profil gewähltes Datumsformat ordnet die Ziffern.
     */
    _datumZustand(entity, zustand, sprache = this._panelSprache()) {
      if (!entity.startsWith("date.") || !/^\d{4}-\d{2}-\d{2}$/.test(zustand.state)) return null;
      return this._fremdeSprache(sprache) ? kalendertagText(zustand.state, this._hass, sprache) : null;
    }

    /** Eine Uhrzeit (`time`) wie bei Home Assistant, in der Sprache des Panels, wenn sie von der des Nutzers abweicht. */
    _zeitZustand(entity, zustand, sprache = this._panelSprache()) {
      if (!entity.startsWith("time.") || !/^\d{2}:\d{2}(:\d{2})?$/.test(zustand.state)) return null;
      return this._fremdeSprache(sprache) ? tageszeitText(zustand.state, this._hass, sprache) : null;
    }

    /** Ob das Panel eine andere Sprache spricht als der Nutzer in Home Assistant. */
    _fremdeSprache(sprache = this._panelSprache()) {
      const hass = this._hass || {};
      const nutzer = (hass.locale && hass.locale.language) || hass.language || sprache;
      return grundsprache(sprache) !== grundsprache(nutzer);
    }

    /** Die Sprache des Panels: die der Anlage, sonst die gemeinsame, sonst die des Nutzers. */
    _panelSprache() {
      const hass = this._hass || {};
      const gemeinsam = this._daten && this._daten.sprache;
      return this._sprache || gemeinsam || (hass.locale && hass.locale.language) || hass.language || "de";
    }

    /** Die Sprache für Zahlen: ein im HA-Profil gewähltes Zahlenformat, bei „Sprache“ die des Panels. */
    _zahlSprache(sprache) {
      const format = this._hass && this._hass.locale && this._hass.locale.number_format;
      if (format && format !== "language" && format in ZAHLENFORMAT) return ZAHLENFORMAT[format];
      return sprache || this._panelSprache();
    }

    /** Derselbe Text ohne seine Einheit, für eine Zeile, die sie nicht führt. */
    _textOhneEinheit(entity) {
      const text = this._text(entity);
      const zustand = this._zustand(entity);
      const einheit = zustand && zustand.attributes.unit_of_measurement;
      if (!einheit || !text.endsWith(einheit)) return text;
      return text.slice(0, -einheit.length).trim();
    }

    _zahl(entity) {
      const zustand = this._zustand(entity);
      if (!this._hatWert(entity)) return null;
      const wert = Number.parseFloat(zustand.state);
      return Number.isNaN(wert) ? null : wert;
    }

    /** Eine Zahl mit dem Dezimalzeichen der Anlagensprache; ohne Wert ein Strich. */
    _zahlText(wert, stellen) {
      const zahl = Number(wert);
      if (wert === null || wert === undefined || wert === "" || !Number.isFinite(zahl)) return KEIN_WERT;
      const text = mitMinus(zahl.toFixed(stellen ?? (Number.isInteger(zahl) ? 0 : 1)));
      return this._dezimalpunkt() ? text : text.replace(".", ",");
    }

    /** Ein Wert des Thermostats in der Einheit von Home Assistant, in °C wie die Kachel mit einer Nachkommastelle. */
    _gradText(wert) {
      const grad = this._gradEinheit();
      return `${this._zahlText(wert, grad === "°F" ? undefined : 1)}\u202f${grad}`;
    }

    _gradEinheit() {
      return (((this._hass && this._hass.config) || {}).unit_system || {}).temperature || "°C";
    }

    /** Eine in °C gespeicherte Temperatur in der Einheit von Home Assistant. */
    _vonCelsius(wert) {
      return this._gradEinheit() === "°F" ? wert * 1.8 + 32 : wert;
    }

    /** Ob ein Thermostat auf dieser Temperatur in °C steht; in °F meldet Home Assistant ganze Grad. */
    _stehtAuf(gemeldet, celsius) {
      const spielraum = this._gradEinheit() === "°F" ? 0.55 : 0.3;
      return Math.abs(Number(gemeldet) - this._vonCelsius(Number(celsius))) < spielraum;
    }

    /** Ein Text mit „€“ oder „ct“ in der Währung von Home Assistant. */
    _mitWaehrung(text) {
      const code = ((this._hass && this._hass.config) || {}).currency || "EUR";
      if (code === "EUR") return text;
      const waehrung = WAEHRUNGEN[code] || [code, `${code}-ct`];
      return String(text).replace(/€/g, waehrung[0]).replace(/(?<!\p{L})ct(?!\p{L})/gu, waehrung[1]);
    }

    /** Eine Zahl mit fester Zahl an Nachkommastellen im Zahlenformat des Nutzers. */
    _festeZahl(wert, stellen, hoechstens = stellen) {
      const format = { minimumFractionDigits: stellen, maximumFractionDigits: hoechstens, ...ohneGruppen(this._hass) };
      return mitMinus(wert.toLocaleString(this._zahlSprache(), format));
    }

    /**
     * Ein fertiger Text mit dem Dezimalzeichen des Zahlenformats, in beide Richtungen. Ein Punkt
     * wird nur in Texten einer Punktsprache ein Komma, und nie in Ketten wie 1.17.0 oder Adressen.
     * Dreiergruppen wie „12,345“ sind Tausender und bleiben.
     */
    _dezimal(text) {
      const tauschen = (zahl, von, nach) => (TAUSENDER.test(zahl) ? zahl : zahl.split(von).join(nach));
      if (this._dezimalpunkt()) return String(text).replace(/\d+(?:,\d+)+/g, (zahl) => tauschen(zahl, ",", "."));
      if (!schreibtPunkt(this._panelSprache())) return text;
      return String(text).replace(/(?<![\d.])\d+\.\d+(?!\.?\d)/g, (zahl) => tauschen(zahl, ".", ","));
    }

    /** Ob das Zahlenformat einen Dezimalpunkt schreibt; der Server liefert Texte wie `texte.DEZIMALPUNKT`. */
    _dezimalpunkt() {
      return schreibtPunkt(this._zahlSprache());
    }

    _name(entity) {
      const zustand = this._zustand(entity);
      return (zustand && zustand.attributes.friendly_name) || entity;
    }

    _istAn(entity) {
      const zustand = this._zustand(entity);
      return !!zustand && zustand.state === "on";
    }

    /**
     * Klick öffnet die Detailansicht über `hass-more-info`.
     *
     * Das Ereignis muss den Schattenbaum verlassen – daher `composed`.
     */
    _klickbar(element, entity) {
      if (!entity) return element;
      element.classList.add("klickbar");
      element.setAttribute("role", "button");
      element.setAttribute("tabindex", "0");
      const oeffnen = (ereignis) => {
        // Nach Tipp oder Klick gäbe Home Assistant den Fokus zurück, und sein Rahmen bliebe an der Kachel stehen.
        if (ereignis.detail) element.blur();
        this.dispatchEvent(
          new CustomEvent("hass-more-info", {
            detail: { entityId: entity },
            bubbles: true,
            composed: true,
          })
        );
      };
      element.addEventListener("click", oeffnen);
      element.addEventListener("keydown", (ereignis) => {
        if (ereignis.key === "Enter" || ereignis.key === " ") {
          ereignis.preventDefault();
          oeffnen(ereignis);
        }
      });
      return element;
    }

    /** Ob eine Pumpe fördert. Manche melden keinen Zustand, sondern ihre Drehzahl. */
    _foerdert(entity) {
      const zahl = this._zahl(entity);
      return zahl !== null ? zahl > 0 : this._istAn(entity);
    }

    /**
     * Kennwertzeile. Ohne `aufbau` wie im Muster: links Anlagenteil, rechts der
     * große Wert und darunter klein, worum es sich handelt.
     */
    _wertzeile(entity, titel, bezeichnung, symbol, ersatzUnterNull, aufbau) {
      const form = aufbau || {};
      const art = form.aufbau || "wert_rechts";
      const ort = form.teil || (art === "kompakt" ? "aus" : "unter_name");
      const zeile = document.createElement("div");
      zeile.className = art === "kompakt" ? "zeile knapp" : "zeile";
      if (symbol) {
        const knoten = this._symbolKnoten(symbol);
        // Ohne Farbe folgt das Symbol dem Text; ein Farbname wird zur Marke.
        if (form.farbe) knoten.style.color = `var(--${form.farbe}-color)`;
        zeile.appendChild(knoten);
      }
      const text = document.createElement("div");
      text.className = "text";
      const oben = document.createElement("div");
      oben.className = "titel";
      const unter = document.createElement("div");
      unter.className = "unter";

      const rechts = document.createElement("div");
      rechts.className = "rechts";
      const wert = document.createElement("div");
      wert.className = "wert";
      const unten = document.createElement("div");
      unten.className = "bezeichnung";

      // Was oben steht, dreht sich mit dem Aufbau: entweder das Anlagenteil
      // und der Datenpunkt klein am Wert, oder umgekehrt.
      let untenText = "";
      if (art === "wert_rechts") {
        oben.textContent = titel;
        untenText = bezeichnung || "";
      } else {
        oben.textContent = bezeichnung || titel;
        if (art !== "kompakt" && ort === "unter_name") unter.textContent = titel;
        if (art !== "kompakt" && ort === "unter_wert") untenText = titel;
      }
      unten.textContent = untenText;
      text.append(oben);
      if (unter.textContent) text.append(unter);
      rechts.append(wert, unten);

      zeile.append(text, rechts);
      this._bindungen.push(() => {
        // Werte, die nur über null etwas bedeuten – die Wärmeanforderung des
        // Pumpen-/Relaismoduls. Liegt keine an, steht dort ein Strich statt
        // einer Zahl. Die Zeile verschwinden zu lassen nähme das Anlagenteil
        // ganz aus der Liste.
        const zahl = ersatzUnterNull ? this._zahl(entity) : null;
        const ohneAnforderung = ersatzUnterNull && !(zahl !== null && zahl > 0);
        const gemessen = form.einheit === false ? this._textOhneEinheit(entity) : this._text(entity);
        wertZeigen(wert, ohneAnforderung ? ersatzUnterNull : gemessen);
        unten.textContent = untenText;
        // Lange Texte („Betriebsbereit") umbrechen statt zu schrumpfen.
        wert.classList.toggle("lang", wert.textContent.length > 8);
      });
      return form.klick === false ? zeile : this._klickbar(zeile, entity);
    }

    /** Ob an dieser Anlage gerade irgendeine Pumpe fördert. */
    _foerdertEtwas(anlage) {
      return (anlage.schema_pumpen || []).some((eintrag) => this._foerdert(eintrag.entity));
    }
  };
