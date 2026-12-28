/**
 * Das Anlagenschaubild als Lovelace-Karte.
 *
 * Zeichnung, Werte und Bewegung kommen aus denselben Teilen wie im Panel
 * (`teile/schaubild.js`); hier steht nur, was Home Assistant von einer Karte
 * verlangt: Konfiguration, `hass`, Größe im Raster.
 */

// Die Karten der Übersicht reisen mit: Eine Ressource reicht für das ganze Dashboard.
import "./heatnexus-kacheln.js";
import { anmelden } from "./kartenhuelle.js";
import { kartentext } from "./kartentexte.js";
import { BausteineMixin } from "./teile/bausteine.js";
import { SchaubildMixin } from "./teile/schaubild.js";
import { WerteMixin } from "./teile/werte.js";
import { STIL } from "./stil.js";
import {
  ALTE_FARBSAETZE,
  FARBSAETZE,
  HELLIGKEITEN,
  SCHAUBILD_SPEICHER,
  SCHRIFTMASSE,
  darstellungWahl,
  farbwahl,
  schriftmass,
} from "./ordnung.js";

const ELEMENT = "heatnexus-schaubild";
const ALLE = "alle";
// So lange wartet die Karte nach einem Ladefehler, bis sie noch einmal fragt.
const NEUVERSUCH_MS = 10000;
// So lange gilt eine leere Antwort als laufendes Einlesen; danach gibt es keine Anlage mehr.
const LEER_GILT_MS = 15 * 60 * 1000;

const Grundlage = SchaubildMixin(BausteineMixin(WerteMixin(HTMLElement)));

class HeatNexusSchaubildKarte extends Grundlage {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._anlagen = [];
    this._bindungen = [];
    this._gelesen = new Set();
    this._gebaut = false;
    // Bis zur ersten Antwort ist offen, ob es Anlagen gibt.
    this._beantwortet = false;
    this._leerSeit = 0;
    this._darstellung = {};
  }

  // Eigener Editor statt eines festen Schemas: Nur er kann die Anlagen zur
  // Auswahl stellen – ein Schema wird ohne `hass` gebaut und kennt sie nicht.
  static async getConfigElement() {
    const { ELEMENT: editor } = await import("./heatnexus-schaubild-editor.js");
    await customElements.whenDefined(editor);
    return document.createElement(editor);
  }

  static getStubConfig() {
    return { type: `custom:${ELEMENT}`, farbsatz: "home_assistant", helligkeit: "auto", schrift: "normal", animation: true };
  }

  // Volle Breite im Raster der Ansicht: Neben dem Bild steht die Werteliste,
  // auf halber Spur bleibt für sie nur eine Spalte übrig. Die Höhe folgt dem
  // Inhalt – sie hängt an der Zahl der Anlagenteile und der Werte daneben.
  getGridOptions() {
    return { columns: 24, rows: "auto", min_columns: 12, min_rows: 4 };
  }

  getCardSize() {
    return 6;
  }

  setConfig(config) {
    // Alte Werte bis 1.15 gelten weiter; `farbwahl` übersetzt sie.
    const bekannt = (wert) => FARBSAETZE.some((s) => s.schluessel === wert) || wert in ALTE_FARBSAETZE;
    if (config && config.farbsatz && !bekannt(config.farbsatz)) {
      throw new Error(kartentext("farbsatz", config.farbsatz));
    }
    if (config && config.helligkeit && !HELLIGKEITEN.some((h) => h.schluessel === config.helligkeit)) {
      throw new Error(kartentext("helligkeit", config.helligkeit));
    }
    if (config && config.schrift && !SCHRIFTMASSE.some((m) => m.schluessel === config.schrift)) {
      throw new Error(kartentext("schrift", config.schrift));
    }
    const vorher = JSON.stringify([
      this._config.werte,
      this._config.teile_aus,
      this._config.zeichnungen,
      this._config.mischer,
    ]);
    this._config = { schrift: "normal", animation: true, ...(config || {}) };
    this._gebaut = false;
    const jetzt = JSON.stringify([
      this._config.werte,
      this._config.teile_aus,
      this._config.zeichnungen,
      this._config.mischer,
    ]);
    if (this._hass && vorher !== jetzt) {
      this._laden = this._datenHolen();
      return;
    }
    this._zeichnen();
  }

  set hass(hass) {
    const vorher = this._hass;
    this._hass = hass;
    if (!vorher) {
      // Der Vorgang wird gemerkt, damit die Prüfung ihn abwarten kann.
      this._laden = this._datenHolen();
      return;
    }
    // Während des Einlesens antwortet der Server mit einer leeren Liste.
    const offen = this._abrufFehler || this._leereAntwort || (this._beantwortet && !this._texte);
    if (offen && Date.now() - this._abgefragt >= NEUVERSUCH_MS) this._laden = this._datenHolen();
    if (this._hassGeaendert(vorher, hass)) this._aktualisieren();
  }

  /** Die Wahlen aus „Darstellung“ in der Seitenleiste; Farbsatz und Schrift stellt der Editor. */
  _stilwahl(schluessel) {
    return darstellungWahl(this._darstellung, schluessel);
  }

  /** Der im Editor gewählte Satz gilt; das Panel fragt hier seine Anordnung. */
  _farbsatz() {
    return farbwahl(this._config.farbsatz, this._config.helligkeit).farbsatz;
  }

  /** Die im Editor gewählte Helligkeit. */
  _helligkeit() {
    return farbwahl(this._config.farbsatz, this._config.helligkeit).helligkeit;
  }

  /** Das im Editor gewählte Schriftmaß der Marken. */
  _schriftmass() {
    return schriftmass(this._config.schrift);
  }

  _zeigtPumpen() {
    return this._config.pumpen !== false;
  }

  _zeigtMischer() {
    return this._config.mischer !== false;
  }

  // Eine leere Überschrift blendet sie aus; ohne Angabe bleibt die gewohnte.
  _bildtitel() {
    const titel = this._config.titel_bild;
    return titel === undefined ? "Anlagenübersicht" : titel;
  }

  _listentitel() {
    const titel = this._config.titel_liste;
    return titel === undefined ? "Werte" : titel;
  }

  /**
   * Wo der zuletzt gelesene Aufbau dieser Karte liegt.
   *
   * Je Zuschnitt ein eigener Platz: Zwei Karten im selben Dashboard zeigen
   * unterschiedliche Anlagen und Werte.
   */
  _speicherSchluessel() {
    const zuschnitt = [
      this._config.anlage,
      this._config.werte,
      this._config.teile_aus,
      this._config.zeichnungen,
      this._config.mischer,
    ];
    return `${SCHAUBILD_SPEICHER}.${JSON.stringify(zuschnitt)}`;
  }

  /** Der zuletzt gelesene Aufbau, damit die Karte nicht leer aufgeht. */
  _ausSpeicher() {
    try {
      const roh = window.localStorage.getItem(this._speicherSchluessel());
      const anlagen = roh ? JSON.parse(roh) : null;
      return Array.isArray(anlagen) ? anlagen : null;
    } catch {
      return null;
    }
  }

  _inSpeicher(anlagen) {
    try {
      window.localStorage.setItem(this._speicherSchluessel(), JSON.stringify(anlagen));
    } catch {
      // Ein voller oder gesperrter Speicher darf die Karte nicht aufhalten.
    }
  }

  async _datenHolen() {
    // Nach einem Wechsel der Konfiguration gilt nur die Antwort auf die letzte Anfrage.
    const folge = (this._folge = (this._folge || 0) + 1);
    this._abrufFehler = false;
    this._leereAntwort = false;
    this._abgefragt = Date.now();
    // Der Aufbau von vorhin, bis der frische da ist. Die Werte darin stammen
    // ohnehin aus `hass.states`, es steht also nichts Altes in den Zeilen.
    if (!this._anlagen.length) {
      const gemerkt = this._ausSpeicher();
      if (gemerkt) {
        this._anlagen = gemerkt;
        this._gebaut = false;
        try {
          this._zeichnen();
        } catch (err) {
          // Ein Aufbau aus einer früheren Fassung darf den frischen nicht aufhalten.
          console.warn("HeatNexus: Gemerktes Schaubild nicht lesbar", err);
          this._anlagen = [];
          this._gebaut = false;
        }
      }
    }
    try {
      const anfrage = { type: "heatnexus/schaubild" };
      if (this._config.werte) anfrage.auswahl = this._config.werte;
      if (this._config.teile_aus) anfrage.teile_aus = this._config.teile_aus;
      if (this._config.zeichnungen) anfrage.zeichnungen = this._config.zeichnungen;
      if (this._config.mischer === false) anfrage.mischer = false;
      const darstellung = this._hass
        .callWS({ type: "heatnexus/anordnung" })
        .then((anordnung) => (anordnung && anordnung.einstellungen) || {})
        .catch(() => ({}));
      const anlagen = await this._hass.callWS(anfrage);
      if (folge !== this._folge) return;
      this._leereAntwort = !anlagen.length;
      // Bis zum Ende des Einlesens bleibt das gemerkte Bild stehen, ohne neu gebaut zu werden.
      const weiterLeer = this._leereAntwort && this._leerSeit > 0;
      this._leerSeit = this._leereAntwort ? this._leerSeit || Date.now() : 0;
      const gilt = !this._leereAntwort || Date.now() - this._leerSeit >= LEER_GILT_MS;
      if (weiterLeer && (!gilt || !this._anlagen.length)) return;
      if (gilt) this._anlagen = anlagen;
      this._darstellung = await darstellung;
      if (folge !== this._folge) return;
      if (!this._texte) {
        const texte = await this._hass.callWS({ type: "heatnexus/texte", mit_sprache: true }).catch(() => null);
        // Nach einem Fehlschlag fragt der nächste Abruf noch einmal.
        if (texte) {
          this._texte = texte.texte || {};
          // Wie die Nutzlast des Panels: Zahlen und Daten folgen der gemeinsamen Sprache, nicht dem Profil.
          this._daten = { sprache: texte.sprache };
        }
      }
      // Zustände eigener Entitäten in der Sprache von HeatNexus, wie im Panel.
      if (!this._zustaende) {
        this._zustaende = (await this._hass.callWS({ type: "heatnexus/zustaende" }).catch(() => null)) || null;
      }
      if (folge !== this._folge) return;
      if (gilt) this._inSpeicher(anlagen);
    } catch (err) {
      if (folge !== this._folge) return;
      console.warn("HeatNexus: Schaubild konnte nicht geladen werden", err);
      // Ein schon gezeichneter Aufbau bleibt stehen; seine Werte kommen aus `hass.states`.
      this._abrufFehler = true;
    }
    this._beantwortet = true;
    this._gebaut = false;
    this._zeichnen();
  }

  // Ohne Angabe die erste Anlage: Eine Karte, die ohne Konfiguration leer
  // bleibt, wirkt kaputt.
  _gewaehlteAnlagen() {
    if (!this._anlagen.length) return [];
    const gewuenscht = this._config.anlage;
    if (gewuenscht === ALLE) return this._anlagen;
    if (!gewuenscht) return this._anlagen.slice(0, 1);
    const treffer = this._anlagen.find((a) => a.id === gewuenscht || a.name === gewuenscht);
    return treffer ? [treffer] : [];
  }

  /** Alle Werte aller gewählten Anlagen, für die Liste daneben. */
  _wertevorrat() {
    const vorrat = new Map();
    this._gewaehlteAnlagen().forEach((anlage) => {
      (anlage.schema_teile || []).forEach((teil) => {
        teil.werte.forEach((wert) => {
          if (!wert.attribut && !vorrat.has(wert.entity)) vorrat.set(wert.entity, { ...wert, teil: teil.titel });
        });
      });
    });
    return vorrat;
  }

  _zeichnen() {
    if (!this.shadowRoot || this._gebaut) return;
    this._bindungen = [];
    this._gelesen = new Set();
    this.shadowRoot.replaceChildren();
    const stil = document.createElement("style");
    stil.textContent = STIL;
    this.shadowRoot.appendChild(stil);

    const anlagen = this._gewaehlteAnlagen();
    // Jedes Bild spricht die Sprache seiner Anlage; die Liste nur, wenn die Karte eine einzige zeigt.
    const bilder = anlagen
      .map((anlage) => this._inSprache(anlage, (sicht) => sicht._schaubild(anlage)))
      .filter(Boolean);
    if (!bilder.length && !this._zusatzwerte().length) {
      this.shadowRoot.appendChild(this._hinweis());
      this._uebersetzen(this.shadowRoot);
      this._gebaut = true;
      this._aktualisieren();
      return;
    }
    if (this._config.animation === false) {
      bilder.forEach((bild) => {
        const huelle = bild.querySelector(".schaubild");
        if (huelle) huelle.classList.add("ruhig");
      });
    }
    const einzige = anlagen.length === 1 ? anlagen[0] : null;
    const liste = this._inSprache(einzige, (sicht) => sicht._werteliste());
    const stelle = liste ? this._config.liste || "rechts" : "aus";
    const rahmen = document.createElement("div");
    rahmen.className = `karte-zweispaltig lage-${stelle}`;
    const links = document.createElement("div");
    bilder.forEach((bild) => links.appendChild(bild));
    rahmen.appendChild(links);
    if (liste) rahmen.appendChild(liste);
    this.shadowRoot.appendChild(rahmen);
    this._uebersetzen(this.shadowRoot);
    this._gebaut = true;
    this._aktualisieren();
  }

  // Ein Eintrag ist die Entität allein oder ein Satz eigener Angaben. Beides
  // steht nebeneinander in derselben Liste, damit ältere Karten weiterlaufen.
  _eintraege() {
    const vorrat = this._wertevorrat();
    return (this._config.zusatzwerte || [])
      .map((eintrag) => (typeof eintrag === "string" ? { entity: eintrag } : eintrag || {}))
      .filter(
        (eintrag) => eintrag.entity && (vorrat.has(eintrag.entity) || this._zustand(eintrag.entity))
      );
  }

  /** Was zu einem Wert bekannt ist – aus der Anlage oder aus dem Zustand. */
  _wertangaben(entity) {
    const bekannt = this._wertevorrat().get(entity);
    if (bekannt) return bekannt;
    const zustand = this._zustand(entity);
    const attribute = (zustand && zustand.attributes) || {};
    return { name: this._name(entity), teil: "", symbol: attribute.icon || null };
  }

  _zusatzwerte() {
    return this._eintraege().map((eintrag) => eintrag.entity);
  }

  /** Der Aufbau der Zeile: Vorgabe der Karte, je Eintrag überschreibbar. */
  _zeilenform(eintrag) {
    const vorgabe = this._config.zeilen || {};
    const gilt = (feld) => (eintrag[feld] !== undefined ? eintrag[feld] : vorgabe[feld]);
    return {
      aufbau: eintrag.aufbau || vorgabe.aufbau || "name_links",
      teil: eintrag.teil || vorgabe.teil || "unter_wert",
      farbe: eintrag.farbe || vorgabe.farbe || "",
      einheit: gilt("einheit") !== false,
      klick: gilt("klick") !== false,
    };
  }

  // Die Liste behauptet nichts über Rohre – hier darf frei gewählt werden,
  // quer über alle Anlagenteile.
  _werteliste() {
    const gewaehlt = this._eintraege();
    if (!gewaehlt.length) return null;
    const karte = this._karte(this._listentitel());
    const symbole = (this._config.zeilen || {}).symbol !== "aus";
    gewaehlt.forEach((eintrag) => {
      const bekannt = this._wertangaben(eintrag.entity);
      const symbol = eintrag.symbol || (symbole ? bekannt.symbol : null);
      karte.appendChild(
        this._wertzeile(
          eintrag.entity,
          eintrag.beschriftung || bekannt.teil || "",
          eintrag.name || bekannt.name,
          symbol,
          null,
          this._zeilenform(eintrag)
        )
      );
    });
    return karte;
  }

  _hinweis() {
    // Vor der ersten Antwort fehlt das Wörterbuch; dann gilt die Sprache des Nutzers.
    const vorab = !this._texte;
    const karte = this._karte(vorab ? kartentext("schaubild_titel") : "Anlagenschaubild");
    const zeile = document.createElement("div");
    zeile.className = "hinweis";
    // Ein misslungener Abruf ist etwas anderes als eine Anlage, die noch
    // nicht eingelesen ist – der Satz darf das nicht vertauschen.
    if (this._abrufFehler) {
      zeile.textContent = vorab ? kartentext("ladefehler") : this._t("Das Schaubild konnte nicht geladen werden.");
    } else if (!this._beantwortet) {
      zeile.textContent = vorab ? kartentext("laedt") : "Das Schaubild wird geladen.";
    } else {
      zeile.textContent = this._anlagen.length
        ? "Diese Anlage gibt es nicht mehr."
        : "Noch keine Anlage eingelesen.";
    }
    karte.appendChild(zeile);
    return karte;
  }

  _aktualisieren() {
    if (!this._gebaut) return;
    this._bindungen.forEach((bindung) => bindung());
  }
}

anmelden(ELEMENT, HeatNexusSchaubildKarte);

window.customCards = window.customCards || [];
if (!window.customCards.some((k) => k.type === ELEMENT)) {
  window.customCards.push({
    type: ELEMENT,
    get name() { return `HeatNexus ${kartentext("schaubild_titel")}`; },
    get description() { return kartentext("schaubild"); },
    preview: true,
    documentationURL: "https://github.com/xIceTea/HeatNexus",
  });
}

export { HeatNexusSchaubildKarte, ELEMENT, ALLE };
