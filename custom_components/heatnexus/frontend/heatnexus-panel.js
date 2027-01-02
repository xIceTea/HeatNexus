/**
 * HeatNexus – eigene Oberfläche für die Heizung.
 *
 * Die Aufteilung kommt fertig aus der Integration (`panel.config.daten`);
 * hier wird sie nur dargestellt und mit den aktuellen Werten aus `hass`
 * gefüllt. Es gibt keine fest verdrahteten Entitäts-IDs.
 *
 * Bewusst ohne Framework und ohne Bauschritt: Die Dateien werden so
 * ausgeliefert, wie sie hier stehen.
 *
 * **Warum Mixins.** Ein Web-Component ist *eine* Klasse; ihre Methoden lassen
 * sich nicht auf mehrere Dateien verteilen, ohne aus jeder Methode eine
 * Funktion mit durchgereichtem `this` zu machen – das hieße, jede der rund
 * neunzig Methoden und jede ihrer Aufrufstellen anzufassen. Stattdessen bringt
 * jede Datei unter `teile/` ihren Abschnitt als Mixin mit: `(Basis) => class
 * extends Basis { … }`. Die Methoden bleiben Methoden derselben Klasse, jede
 * Datei bleibt für sich lesbar, und `this._karte(…)` funktioniert überall
 * weiter. Diese Datei behält, was das Element als Ganzes ausmacht: Lebenszyklus,
 * Werte-Zugriff, Aufbau, Kopf- und Reiterleiste.
 *
 * Reihenfolge der Mixins: erst die Grundlagen (Bedienen, Bausteine, Anordnen),
 * dann die Reiter. Gleiche Namen gäbe es nur bei einem Fehler; die Datei, die
 * später kommt, gewänne.
 */

import { PANEL_STIL } from "./stil.js";
import { farbfassung, PALETTEN, paletteSchluessel } from "./ordnung.js";
import { AbrufMixin } from "./teile/abruf.js";
import { AnordnenMixin } from "./teile/anordnen.js";
import { AusfallMixin } from "./teile/ausfall.js";
import { AutomatikMixin } from "./teile/automatik.js";
import { BausteineMixin } from "./teile/bausteine.js";
import { BefundAenderungenMixin } from "./teile/befundaenderungen.js";
import { BefundMixin } from "./teile/befund.js";
import { BefundBandMixin } from "./teile/befundband.js";
import { BefundBlickMixin } from "./teile/befundblick.js";
import { BefundEingabeMixin } from "./teile/befundeingabe.js";
import { BefundFensterMixin } from "./teile/befundfenster.js";
import { BefundKachelMixin } from "./teile/befundkachel.js";
import { BefundLaeufeMixin } from "./teile/befundlaeufe.js";
import { EbeneMixin } from "./teile/ebene.js";
import { EinstellungenMixin } from "./teile/einstellungen.js";
import { EinstellungenSpeichernMixin } from "./teile/einstellungenspeichern.js";
import { EinstellungsfelderMixin } from "./teile/einstellungsfelder.js";
import { EinzelwerteMixin } from "./teile/einzelwerte.js";
import { EinzelwerteStandMixin } from "./teile/einzelwertestand.js";
import { HeizkostenMixin } from "./teile/heizkosten.js";
import { StrompreisMixin } from "./teile/strompreis.js";
import { StrompreisfelderMixin } from "./teile/strompreisfelder.js";
import { PelletpreisMixin } from "./teile/pelletpreis.js";
import { EinrichtungMixin } from "./teile/einrichtung.js";
import { VervollstaendigenMixin } from "./teile/vervollstaendigen.js";
import { ErsterStartMixin } from "./teile/ersterstart.js";
import { KreiskachelnMixin } from "./teile/kreiskacheln.js";
import { KennwerteMixin } from "./teile/kennwerte.js";
import { BedienenMixin } from "./teile/bedienen.js";
import { HilfeMixin } from "./teile/hilfe.js";
import { HilfethemenMixin } from "./teile/hilfethemen.js";
import { HybridMixin } from "./teile/hybrid.js";
import { NachladenMixin } from "./teile/nachladen.js";
import { NeuesMixin } from "./teile/neues.js";
import { SchaubildMixin } from "./teile/schaubild.js";
import { SparbestandMixin } from "./teile/sparbestand.js";
import { SteuerungMixin } from "./teile/steuerung.js";
import { SteuerungsablaufMixin } from "./teile/steuerungsablauf.js";
import { QuellenMixin } from "./teile/einstellungsquellen.js";
import { StoerspeicherMixin } from "./teile/stoerspeicher.js";
import { TagesbildMixin } from "./teile/tagesbild.js";
import { UebersichtMixin } from "./teile/uebersicht.js";
import { VerlaufMixin } from "./teile/verlauf.js";
import { WaermepumpeMixin } from "./teile/waermepumpe.js";
import { WartungMixin } from "./teile/wartung.js";
import { VorgangMixin } from "./teile/vorgang.js";
import { WischenMixin } from "./teile/wischen.js";
import { ZuTunMixin } from "./teile/zutun.js";
import { WerteMixin } from "./teile/werte.js";
import { ZeitprogrammeMixin } from "./teile/zeitprogramme.js";
import { DarstellungMixin } from "./teile/darstellung.js";
import { DarstellungsvorschauMixin } from "./teile/darstellungsvorschau.js";
import { GemeinsamMixin } from "./teile/gemeinsam.js";
import { LonMenueMixin } from "./teile/lonmenue.js";

/** Das Stylesheet wird je Seitensitzung einmal geparst und von allen Instanzen geteilt. */
const STILBOGEN = { bogen: null };

/** Wo Reiter und Anlage für die Browsersitzung liegen. */
const LAGE_SPEICHER = "heatnexus.lage";

/** So lange wartet der erste Aufbau nach den Anlagendaten höchstens auf Anordnung und Linienwahl. */
const ANORDNUNG_FRIST_MS = 250;

const Grundlage = KreiskachelnMixin(VervollstaendigenMixin(ErsterStartMixin(NeuesMixin(QuellenMixin(SteuerungsablaufMixin(EinstellungenMixin(LonMenueMixin(EinzelwerteMixin(PelletpreisMixin(StrompreisfelderMixin(EinstellungenSpeichernMixin(EinzelwerteStandMixin(EinstellungsfelderMixin(GemeinsamMixin(WaermepumpeMixin(HybridMixin(HilfeMixin(HilfethemenMixin(
  ZeitprogrammeMixin(
    AbrufMixin(SparbestandMixin(EbeneMixin(WartungMixin(ZuTunMixin(
      VerlaufMixin(
        BefundBandMixin(HeizkostenMixin(StrompreisMixin(BefundBlickMixin(BefundFensterMixin(BefundKachelMixin(BefundEingabeMixin(BefundLaeufeMixin(BefundAenderungenMixin(BefundMixin(AutomatikMixin(
          EinrichtungMixin(
            KennwerteMixin(
              TagesbildMixin(
                SteuerungMixin(
                  UebersichtMixin(StoerspeicherMixin(
                    SchaubildMixin(DarstellungsvorschauMixin(DarstellungMixin(AnordnenMixin(BausteineMixin(BedienenMixin(VorgangMixin(WischenMixin(NachladenMixin(AusfallMixin(WerteMixin(HTMLElement))))))))))))
                  ))
                )
              )
            )
          )
        )))))))))))
      )
    )))))
  )
))))))))))))))))));

class HeatNexusPanel extends Grundlage {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._gebaut = false;
    this._daten = null;
    // Ob die Aufteilung schon selbst geholt wurde. Danach gilt sie und nicht
    // mehr der Abzug aus der Panel-Anmeldung.
    this._eigeneDaten = false;
    this._zeitgeberListe = new Map();
    this._gelesen = new Set();
    this._bindungen = [];
    this._verlaufskarten = [];
    // „Alle" ist der Standard: Wer zwei Anlagen hat, will beide sehen, nicht
    // die erste. Bei nur einer Anlage gibt es die Wahl gar nicht.
    this._anlageIndex = -1;
    this._reiter = "uebersicht";
    this._lageHolen();
    // Laufende Bedienvorgänge: Anzeige -> wann begonnen, wann bestätigt.
    this._wartend = [];
    // Sollwerte, die nach einer Betriebswahl noch nachgerechnet werden.
    this._sollwertWartet = {};
    // Selbst gewählte Anordnung je Reiter; leer heißt: Standard.
    this._anordnung = {};
    this._anordnen = false;
    this._speicherAuftrag = null;
    // Welche Karte gerade gezogen wird; null, solange niemand zieht.
    this._gezogen = null;
    // Betriebswahl je Kreis, wie sie **vor** einer Warmwasserladung stand.
    // Beim Abbrechen wird genau die wiederhergestellt.
    this._wahlVorLadung = {};
    this._unterwegs = new Set();
  }

  /**
   * Die Aufteilung aus der Panel-Anmeldung.
   *
   * Sie ist ein Abzug aus dem Augenblick der Anmeldung und wird auch nach
   * einem Verbindungsabriss wieder zugestellt. Selbst geholte Daten sind
   * jünger und dürfen davon nicht überschrieben werden.
   */
  set panel(panel) {
    const daten = panel && panel.config ? panel.config.daten : null;
    if (this._eigeneDaten) {
      this._datenHolen();
      return;
    }
    if (daten !== this._daten) {
      this._daten = daten;
      this._gebaut = false;
    }
    this._zeichnen();
  }

  /** Reiter und Anlage von vorher: Home Assistant baut das Element nach jedem Seitenwechsel neu. */
  _lageHolen() {
    try {
      const lage = JSON.parse(window.sessionStorage.getItem(LAGE_SPEICHER) || "null");
      if (lage && typeof lage.reiter === "string") this._reiter = lage.reiter;
      if (lage && Number.isInteger(lage.anlage)) this._anlageIndex = lage.anlage;
    } catch (err) {
      // Ohne Sitzungsspeicher beginnt die Oberfläche in der Übersicht.
    }
  }

  _lageMerken() {
    try {
      window.sessionStorage.setItem(LAGE_SPEICHER, JSON.stringify({ reiter: this._reiter, anlage: this._anlageIndex }));
    } catch (err) {
      // Ohne Sitzungsspeicher gilt die Lage nur bis zum nächsten Seitenwechsel.
    }
  }

  connectedCallback() {
    if (!this._abgebaut) return;
    // Nach dem Abbau sind Hörer und Zeitgeber weg; die Oberfläche entsteht neu.
    this._abgebaut = false;
    this._gebaut = false;
    this._einmalAngehoben = false;
    this._zeichnen();
    this._versucheFortsetzen(["daten", "anordnung"]);
    this._neuesFortsetzen();
  }

  disconnectedCallback() {
    this._abgebaut = true;
    this._reiterWechsel(null);
    // Teile mit eigenem Abbau, etwa die offene Service- und Werksebene.
    if (super.disconnectedCallback) super.disconnectedCallback();
    this._anordnungSchreiben();
    this._dialogeSchliessen();
    const nachholen = [...this._zeitgeberListe.values()].filter((auftrag) => auftrag.nachholen);
    this._zeitgeberListe.forEach((auftrag) => auftrag.loesen());
    this._zeitgeberListe.clear();
    nachholen.forEach((auftrag) => auftrag.nachholen());
    if (this._bildGeplant) cancelAnimationFrame(this._bildGeplant);
    this._bildGeplant = 0;
    if (this._aufbauAbbruch) this._aufbauAbbruch.abort();
  }

  /** Eine einmalige Verzögerung, die der Abbau der Oberfläche beendet; mit `nachholen` läuft sie dann sofort. */
  _zeitgeber(ruf, ms, nachholen = false) {
    const kennung = setTimeout(() => {
      this._zeitgeberListe.delete(kennung);
      ruf();
    }, ms);
    this._zeitgeberListe.set(kennung, { loesen: () => clearTimeout(kennung), nachholen: nachholen ? ruf : null });
    return kennung;
  }

  /** Was auf seine Pause wartet, sofort ausführen; verdeckt kann die Seite jederzeit enden. */
  _nachholen() {
    [...this._zeitgeberListe].forEach(([kennung, auftrag]) => {
      if (!auftrag.nachholen) return;
      this._zeitgeberLoesen(kennung);
      auftrag.nachholen();
    });
  }

  /** Ein wiederkehrender Takt, den der Abbau der Oberfläche beendet. */
  _takt(ruf, ms) {
    const kennung = setInterval(ruf, ms);
    this._zeitgeberListe.set(kennung, { loesen: () => clearInterval(kennung) });
    return kennung;
  }

  _zeitgeberLoesen(kennung) {
    const auftrag = this._zeitgeberListe.get(kennung);
    if (auftrag) auftrag.loesen();
    this._zeitgeberListe.delete(kennung);
  }

  set hass(hass) {
    const vorher = this._hass;
    const erster = !vorher;
    this._hass = hass;
    // Die Aufteilung aus `panel.config` stammt aus dem Augenblick der
    // Einrichtung – da war die Anlage erst zur Hälfte eingelesen. Deshalb
    // wird sie beim Öffnen einmal frisch geholt.
    if (erster) {
      this._zahnradFolgen();
      this._datenHolen();
      this._wahlGeholt = Promise.allSettled([this._anordnungHolen(), this._linienHolen()]);
      this._neuesHolen();
    }
    if (!erster) this._befundBeobachten(vorher, hass);
    if (!erster && hass.connected && vorher.connected === false) this._versucheVorziehen();
    if (!erster && this._gebaut && !this._hassGeaendert(vorher, hass)) return;
    this._zeichnenPlanen();
  }

  /** Mehrere Zustandsmeldungen kurz hintereinander ergeben einen Durchlauf je Bild. */
  _zeichnenPlanen() {
    if (!this._gebaut) {
      this._zeichnen();
      return;
    }
    if (this._bildGeplant) return;
    this._bildGeplant = requestAnimationFrame(() => {
      this._bildGeplant = 0;
      this._zeichnen();
    });
  }

  /** Gleicher Inhalt, auch bei neuem Objekt: Nur Änderungen lösen einen Neuaufbau aus. */
  _inhaltGleich(a, b) {
    try {
      return JSON.stringify(a) === JSON.stringify(b);
    } catch (err) {
      return false;
    }
  }

  /** Zustandstexte eigener Entitäten in der Sprache des Panels; eine Anlage mit eigener Sprache bringt ihre mit. */
  get _zustaende() {
    return (this._daten && this._daten.zustaende) || null;
  }

  async _datenHolen() {
    try {
      const daten = await this._abrufen("heatnexus/panel_daten");
      this._abrufGelungen("daten");
      if (!daten || !daten.anlagen || !daten.anlagen.length) return;
      if (!this._eigeneDaten) await this._wahlAbwarten();
      const geaendert = !this._inhaltGleich(daten, this._daten);
      this._eigeneDaten = true;
      this._daten = daten;
      this._texte = daten.texte || {};
      if (!geaendert && this._gebaut) return;
      this._gebaut = false;
      this._zeichnen();
    } catch (err) {
      // Ohne frische Daten bleibt der Stand aus der Panel-Konfiguration.
      console.warn("HeatNexus: Aufteilung konnte nicht geladen werden", err);
      this._nochmalSpaeter("daten", () => this._datenHolen());
      this._ausfallMelden("daten", "Die Anlagendaten konnten nicht geladen werden.");
    }
  }

  /** Der erste Aufbau nimmt die Wahl des Nutzers gleich mit; kommt sie nicht rechtzeitig, folgt sie nach. */
  _wahlAbwarten() {
    return new Promise((weiter) => {
      const uhr = this._zeitgeber(weiter, ANORDNUNG_FRIST_MS, true);
      Promise.resolve(this._wahlGeholt).then(() => {
        this._zeitgeberLoesen(uhr);
        weiter();
      });
    });
  }

  /** Die eigene Anordnung holen; ohne sie gilt die Standardanordnung. */
  async _anordnungHolen() {
    if (this._anordnungFehlt === undefined) this._anordnungFehlt = true;
    try {
      const neu = (await this._abrufen("heatnexus/anordnung")) || {};
      this._abrufGelungen("anordnung");
      this._anordnungFehlt = false;
      const geaendert = !this._inhaltGleich(neu, this._anordnung);
      this._anordnung = neu;
      this._einstellungenMerken();
      if (!geaendert && this._gebaut) return;
      this._gebaut = false;
      this._zeichnen();
    } catch (err) {
      console.warn("HeatNexus: Anordnung konnte nicht geladen werden", err);
      this._nochmalSpaeter("anordnung", () => this._anordnungHolen());
      this._ausfallMelden("anordnung", "Die eigene Anordnung konnte nicht geladen werden.");
    }
  }

  set narrow(_narrow) {
    /* Die Aufteilung regelt CSS; die Menütaste steht immer da. */
  }

  // -------------------------------------------------------------------
  // Werte
  // -------------------------------------------------------------------
  // Ob eine Störung ansteht, sagt der Ja/Nein-Sensor. Das Attribut des
  // Klartextsensors bleibt als Rückfall, bis ein alter Erkennungsstand den
  // neuen Sensor nachgezogen hat.
  _stoerungAktiv(eintrag) {
    const melder = eintrag.melder && this._zustand(eintrag.melder);
    if (melder) return melder.state === "on";
    const zustand = this._zustand(eintrag.entity);
    return !!zustand && zustand.attributes.stoerung_aktiv === true;
  }

  /** Ob jede Meldung dieser Gerätezeile als anliegender Eintrag im Störspeicher steht. */
  _stoerungImSpeicher(eintrag, anlage) {
    const eintraege = this._stoerspeicherEintraege(anlage.stoerspeicher).filter((e) => e.aktiv);
    const zustand = this._zustand(eintrag.entity);
    const meldungen = (zustand && zustand.attributes.meldungen) || [];
    // Code und Kennbuchstabe; fehlt der Buchstabe auf einer Seite, zählt der Code allein.
    const gedeckt = (m) =>
      eintraege.some(
        (e) => String(e.code) === String(m.code) && (!e.symbol || !m.symbol || e.symbol === m.symbol)
      );
    return meldungen.length > 0 && meldungen.every(gedeckt);
  }

  /**
   * „ok“, „unbekannt“, „liest“, „info“, „fehler“ oder „alarm“: die schwerste anliegende Meldungsart. Im Störspeicher
   * zählt der Kennbuchstabe; eine Gerätemeldung ohne Eintrag zählt als Fehler, ein Alarm als Alarm.
   * Ohne Störspeicher bleibt eine Info eine Info.
   */
  _stoerungsstufe(anlage) {
    const arten = this._stoerspeicherEintraege(anlage.stoerspeicher)
      .filter((e) => e.aktiv)
      .map((e) => ({ A: "alarm", I: "info" })[e.symbol] || "fehler");
    for (const s of anlage.stoerungen || []) {
      if (!this._stoerungAktiv(s) || this._stoerungImSpeicher(s, anlage)) continue;
      const zustand = this._zustand(s.entity);
      const meldungen = (zustand && zustand.attributes.meldungen) || [];
      const nurInfo = !anlage.stoerspeicher && meldungen.length > 0 && meldungen.every((m) => m.symbol === "I");
      arten.push(meldungen.some((m) => m.kind === "Alarm") ? "alarm" : nurInfo ? "info" : "fehler");
    }
    const ruhe = this._ohneMeldungsstand(anlage) ? "unbekannt" : "ok";
    return ["alarm", "fehler", "info"].find((art) => arten.includes(art)) || (this._liestErstmals(anlage) ? "liest" : ruhe);
  }

  /** Ob keine Gerätezeile gerade einen Stand liefert, etwa bei getrennter Steuerung. */
  _ohneMeldungsstand(anlage) {
    const melder = (anlage.stoerungen || []).map((s) => (s.melder && this._zustand(s.melder)) || this._zustand(s.entity)).filter(Boolean);
    return melder.length > 0 && melder.every((zustand) => zustand.state === "unavailable");
  }

  // -------------------------------------------------------------------
  // Aufbau
  // -------------------------------------------------------------------
  _zeichnen() {
    // Eine späte Antwort baut ein verlassenes Panel nicht neu auf; das übernimmt `connectedCallback`.
    if (!this._hass || !this._daten || this._abgebaut) return;
    const neu = !this._gebaut;
    if (neu) {
      // Programmwahl und Aufgeklapptes sind nur eine Ansicht; wer die Zeitprogramme verlässt, findet wieder das laufende.
      if (this._reiter !== "zeitprogramme") this._zpWahl = this._zpAuf = null;
      if (this._reiter !== "automatik") this._automatikKreisJetzt = null;
      this._aufbauen();
      this._uebersetzen(this.shadowRoot);
      this._gebaut = true;
    }
    this._aktualisieren();
    // Erst mit eingetragenen Werten haben die Karten ihre Höhe.
    if (neu) this._stapelBeginnen();
    if (neu) this._hilfeZielZeigen();
    // Erst jetzt tragen die neuen Elemente Übersetzung und Werte, an denen die Suche sie erkennt.
    const wiederfinden = this._wiederfinden;
    this._wiederfinden = null;
    if (wiederfinden) wiederfinden()?.focus({ preventScroll: true });
  }

  _anlagen() {
    return (this._daten && this._daten.anlagen) || [];
  }

  _alleAnlagen() {
    return this._anlageIndex < 0 && this._anlagen().length > 1;
  }

  _aktuelleAnlage() {
    const anlagen = this._anlagen();
    if (this._anlageIndex < 0) return anlagen[0];
    return anlagen[Math.min(this._anlageIndex, anlagen.length - 1)];
  }

  /** Den gewählten Farbsatz am Wirtselement setzen; `auto` räumt ihn ab. */
  _paletteAnwenden() {
    const wahl = [this._farbsatz(), this._helligkeit(), this._dunkelModus()];
    const palette = PALETTEN[paletteSchluessel(...wahl)] || {};
    // Was der Satz nicht nennt, gilt wieder aus `stil/grund.js`, auch eine Rolle einer früheren Fassung.
    [...this.style]
      .filter((name) => name.startsWith("--hn-") && !(name in palette))
      .forEach((name) => this.style.removeProperty(name));
    Object.entries(palette).forEach(([name, wert]) => this.style.setProperty(name, wert));
    // Haken und Datumsfelder zeichnet der Browser, sonst nach dem Erscheinungsbild des Systems.
    this.style.setProperty("color-scheme", farbfassung(...wahl) === "dunkel" ? "dark" : "light");
  }

  /**
   * Das Stylesheet geteilt einsetzen; die Liste enthält Knoten, die vor den Inhalt gehören.
   * Ohne `adoptedStyleSheets` bleibt der Rückfall auf ein `<style>`-Element.
   */
  _stilEinsetzen() {
    const wurzel = this.shadowRoot;
    if (typeof CSSStyleSheet === "function" && "adoptedStyleSheets" in wurzel) {
      try {
        if (!STILBOGEN.bogen) {
          STILBOGEN.bogen = new CSSStyleSheet();
          STILBOGEN.bogen.replaceSync(PANEL_STIL);
        }
        wurzel.adoptedStyleSheets = [STILBOGEN.bogen];
        return [];
      } catch (err) {
        console.warn("HeatNexus: Geteiltes Stylesheet nicht möglich", err);
      }
    }
    const stil = document.createElement("style");
    stil.textContent = PANEL_STIL;
    return [stil];
  }

  /** Ersetzt die Oberfläche, lässt aber offene Fenster stehen: Wer gerade eines ausfüllt, verliert es nicht. */
  _flaecheErsetzen(...knoten) {
    const wurzel = this.shadowRoot;
    [...wurzel.children]
      .filter((kind) => !(kind.classList && kind.classList.contains("schleier")))
      .forEach((kind) => kind.remove());
    const fenster = wurzel.children[0];
    knoten.forEach((kind) => wurzel.insertBefore(kind, fenster || null));
  }

  _aufbauen() {
    // Hörer an Knoten, die den Neuaufbau überleben, hängen an diesem Signal.
    if (this._aufbauAbbruch) this._aufbauAbbruch.abort();
    this._aufbauAbbruch = new AbortController();
    this._gelesen = new Set();
    this._bindungen = [];
    // Die Karten „Im Blick“ dieses Aufbaus; nach dem Laden der Auswertung füllen sie sich neu.
    this._imBlickKarten = [];
    // Die Raster der Übersicht; ihre Karten werden nach dem Einhängen gestapelt.
    this._stapelRaster = [];
    this._verlaufskarten = [];
    // Ein geschriebener, noch nicht bestätigter Wert bleibt offen, auch wenn seine Anzeige verschwindet.
    this._wartend = this._wartend.filter((vorgang) => vorgang.kennung);
    // Eine gemerkte Anlage, die es nicht mehr gibt, fällt auf „Alle“ zurück.
    if (this._anlageIndex >= this._anlagen().length) this._anlageIndex = -1;
    const anlage = this._aktuelleAnlage();
    const stil = this._stilEinsetzen();
    this._paletteAnwenden();
    if (this._einstellungenOffen()) {
      this._reiterWechsel(null);
      const seite = this._einstellungenSeite();
      this._nachUnterbrechungNeuZeichnen();
      this._flaecheErsetzen(...stil, seite);
      this._einstellungenGezeigt(seite);
      return;
    }
    if (!anlage) {
      this._flaecheErsetzen(...stil);
      this._reiterWechsel(null);
      return;
    }

    const inhalt = document.createElement("div");
    // Marke, Anlagenwahl und Reiter zusammen in einen klebenden Kasten: Wer
    // in der Wartung nach unten blättert, kommt sonst nur über den Weg nach
    // oben zurück in die Übersicht.
    const leiste = document.createElement("div");
    leiste.className = "leiste";
    leiste.append(this._kopfleiste(anlage), this._reiterleiste());
    // Beim Anordnen steht die Leiste mit im Kasten, damit Spalten und „Fertig“ beim Blättern erreichbar bleiben.
    if (this._anordnen) leiste.appendChild(this._anordnenLeiste());
    inhalt.append(leiste, ...this._ersterStartKarten());
    const flaechen = [];
    // Ein Reiter mit eigener Fläche gehört zu einem Gerät, nicht zu „Alle“.
    const gewaehlt = this._reiterGewaehlt;
    const eigene = gewaehlt && gewaehlt.flaeche ? gewaehlt.flaeche() : null;
    const gemeinsam = !eigene && this._alleAnlagen() && this._gemeinsameFlaeche();
    if (eigene) {
      flaechen.push(eigene);
      inhalt.appendChild(eigene);
    } else if (gemeinsam) {
      flaechen.push(gemeinsam);
      inhalt.appendChild(gemeinsam);
    } else if (this._alleAnlagen()) {
      this._anlagen().forEach((eintrag) => {
        const ueberschrift = document.createElement("div");
        ueberschrift.className = "anlagen-trenner";
        ueberschrift.textContent = eintrag.name || this._t("Anlage");
        if (eintrag.name) ueberschrift.dataset.roh = "";
        const flaeche = this._anlagenInhalt(eintrag);
        flaechen.push(flaeche);
        inhalt.append(ueberschrift, flaeche);
      });
    } else {
      flaechen.push(this._anlagenInhalt(anlage));
      inhalt.appendChild(flaechen[0]);
    }
    this._reiterFlaechen(inhalt, flaechen);
    flaechen.forEach((flaeche) => flaeche.classList.add("wischflaeche"));
    this._wischenAnmelden(inhalt);
    this._nachUnterbrechungNeuZeichnen();
    const alteLeiste = this.shadowRoot.querySelector(".reiter");
    const vorher = (alteLeiste && alteLeiste.scrollLeft) || 0;
    // Wer mit der Tastatur bedient, steht nach dem Neuaufbau wieder an derselben Stelle.
    const aktiv = this.shadowRoot.activeElement;
    const tastatur = aktiv && !aktiv.closest(".schleier") && aktiv.matches && aktiv.matches(":focus-visible");
    const wiederfinden = tastatur ? this._fokusStelle(aktiv) : null;
    this._flaecheErsetzen(...stil, inhalt);
    this._reiterZeigen(inhalt, vorher);
    if (this._tastaturFokus) {
      const taste = inhalt.querySelector(this._tastaturFokus);
      this._tastaturFokus = null;
      if (taste) taste.focus();
    } else this._wiederfinden = wiederfinden;
    this._verlaufKarteLaden();
    this._lageMerken();
    this._reiterWechsel(gewaehlt);
  }

  /** Meldet einem Reiter mit Haken `sichtbar`, wann seine Fläche erscheint und wann sie verschwindet. */
  _reiterWechsel(reiter) {
    const vorher = this._reiterGezeigt || null;
    if ((vorher && vorher.schluessel) === (reiter && reiter.schluessel)) return;
    this._reiterGezeigt = reiter || null;
    if (vorher && vorher.sichtbar) vorher.sichtbar(false);
    if (reiter && reiter.sichtbar) reiter.sichtbar(true);
  }

  /**
   * Hebt die Fläche nach dem ersten Aufbau, nach einem Dialog und nach der Rückkehr der App für zwei Bilder auf eine eigene Ebene.
   * Mobile Browser zeichnen verdeckte und klebende Bereiche sonst erst beim Scrollen wieder.
   */
  _nachUnterbrechungNeuZeichnen() {
    const anheben = () => {
      if (!this.isConnected || this.shadowRoot.querySelector(".schleier")) return;
      this.style.setProperty("transform", "translateZ(0)");
      requestAnimationFrame(() => requestAnimationFrame(() => this.style.removeProperty("transform")));
    };
    const optionen = { signal: this._aufbauAbbruch.signal };
    window.addEventListener("dialog-closed", anheben, optionen);
    window.addEventListener("pageshow", anheben, optionen);
    document.addEventListener(
      "visibilitychange",
      () => {
        if (document.visibilityState !== "visible") return this._nachholen();
        anheben();
        this._lonAuffrischen();
      },
      optionen
    );
    // Nach der Rückkehr von einer anderen Seite entsteht ein neues Element, ohne dass ein Ereignis folgt.
    if (!this._einmalAngehoben) {
      requestAnimationFrame(() => {
        if (!this.isConnected) return;
        this._einmalAngehoben = true;
        anheben();
      });
    }
  }

  /** Kopfleiste mit Menütaste, Marke und Anlagenwahl. */
  _kopfleiste(anlage) {
    const leiste = document.createElement("div");
    leiste.className = "kopfleiste";

    // Auf schmalen Bildschirmen verdeckt das Panel die Seitenleiste; über
    // das Zeichen oder die Menütaste davor kommt sie zurück.
    leiste.append(...this._kopfanfang());

    const abstand = document.createElement("div");
    abstand.className = "abstand";
    leiste.appendChild(abstand);

    // Die Außentemperatur gilt für die ganze Anlage – an der Anlage selbst
    // steht sie deshalb in der Kopfzeile und nicht bei einem Anlagenteil.
    //
    // Unter „Alle" gibt es keine einzelne Anlage, deren Fühler gälte; dort
    // zählt die in den Optionen gewählte Entität. Steht keine da, nimmt die
    // Kopfzeile den Wert der ersten Anlage.
    if (this._alleAnlagen() && this._daten && this._daten.aussentemperatur) {
      anlage = { ...anlage, aussentemperatur: this._daten.aussentemperatur };
    }
    if (anlage.aussentemperatur) {
      const aussen = document.createElement("div");
      aussen.className = "aussen";
      aussen.appendChild(this._symbolKnoten("mdi:thermometer"));
      const wert = document.createElement("span");
      aussen.appendChild(wert);
      leiste.appendChild(this._klickbar(aussen, anlage.aussentemperatur));
      this._bindungen.push(() => {
        wert.textContent = this._text(anlage.aussentemperatur);
        aussen.setAttribute("aria-label", `${this._t("Außentemperatur")}: ${wert.textContent}`);
      });
    }

    const anlagen = this._anlagen();
    if (anlagen.length > 1) {
      const waehler = document.createElement("div");
      waehler.className = "waehler";
      waehler.setAttribute("role", "tablist");
      // "Alle" stellt die Anlagen untereinander - mit Ueberschrift je Anlage,
      // damit man beim Scrollen sieht, wo die naechste anfaengt.
      const eintraege = [{ name: "Alle", index: -1 }].concat(
        anlagen.map((a, index) => ({ name: a.name || this._tMit("Anlage {nummer}", { nummer: index + 1 }), index }))
      );
      eintraege.forEach(({ name, index }) => {
        const taste = document.createElement("button");
        taste.type = "button";
        taste.setAttribute("role", "tab");
        taste.setAttribute("aria-selected", String(index === this._anlageIndex));
        taste.dataset.anlage = String(index);
        taste.textContent = name;
        if (index >= 0 && anlagen[index].name) taste.dataset.roh = "";
        taste.addEventListener("click", (ereignis) => {
          this._tastaturFokus = ereignis.detail === 0 ? `[data-anlage="${index}"]` : null;
          this._anlageIndex = index;
          this._gebaut = false;
          this._zeichnen();
        });
        waehler.appendChild(taste);
      });
      this._reiterTastatur(waehler);
      leiste.appendChild(waehler);
    }

    // Die Werkzeuge stehen ganz außen: Sie gehören nicht zum Ablesen, sondern
    // zum Einrichten. Zwischen Außentemperatur und Anlagenwahl stünden sie
    // mitten in den Angaben, die man ständig liest.
    leiste.appendChild(this._werkzeugmenue());

    return leiste;
  }

  /**
   * Die Werkzeuge der Oberfläche hinter einem Knopf.
   *
   * Einzelne Symbole nebeneinander wachsen mit jedem weiteren Werkzeug in die
   * Kopfzeile hinein; ein Menü bleibt gleich breit.
   */
  _werkzeugmenue() {
    const huelle = document.createElement("div");
    huelle.className = "werkzeuge";

    const taste = document.createElement("button");
    taste.className = "menue-taste";
    taste.type = "button";
    taste.title = this._t("Werkzeuge");
    taste.setAttribute("aria-haspopup", "menu");
    taste.setAttribute("aria-expanded", "false");
    taste.appendChild(this._symbolKnoten("mdi:dots-vertical"));
    this._neuesAmMenue(taste);

    const liste = document.createElement("div");
    liste.className = "werkzeugliste";
    liste.setAttribute("role", "menu");
    liste.hidden = true;

    const zu = () => {
      liste.hidden = true;
      taste.setAttribute("aria-expanded", "false");
    };
    const eintrag = (titel, symbol, ruf) => {
      const punkt = document.createElement("button");
      punkt.type = "button";
      punkt.setAttribute("role", "menuitem");
      punkt.setAttribute("tabindex", "-1");
      punkt.appendChild(this._symbolKnoten(symbol));
      const text = document.createElement("span");
      text.textContent = this._t(titel);
      punkt.appendChild(text);
      punkt.addEventListener("click", () => {
        zu();
        // Der Punkt verschwindet mit dem Menü; ein Fenster gibt den Fokus so an die Menütaste zurück.
        taste.focus();
        ruf();
      });
      liste.appendChild(punkt);
      return punkt;
    };

    eintrag(
      this._anordnen ? "Anordnung beenden" : "Anordnung",
      this._anordnen ? "mdi:check" : "mdi:view-dashboard-edit-outline",
      () => this._anordnenUmschalten()
    );
    eintrag("Darstellung", "mdi:palette-outline", () => this._darstellungOeffnen());
    // Lesen und Speichern lehnt der Server ohne Administratorrechte ab.
    if (this._abrufDarf()) this._neuesAmEintrag(eintrag("Einstellungen", "mdi:cog", () => this._einstellungenOeffnen()));

    const punkte = () => [...liste.children];
    const auf = (fokusPunkt) => {
      liste.hidden = false;
      taste.setAttribute("aria-expanded", "true");
      if (fokusPunkt) {
        const alle = punkte();
        (fokusPunkt === "letzter" ? alle[alle.length - 1] : alle[0]).focus();
      }
    };
    taste.addEventListener("click", (ereignis) => {
      ereignis.stopPropagation();
      if (liste.hidden) auf(ereignis.detail === 0 ? "erster" : null);
      else zu();
    });
    huelle.addEventListener("keydown", (ereignis) => {
      const alle = punkte();
      const stelle = alle.indexOf(ereignis.target);
      if (ereignis.key === "Escape" && !liste.hidden) {
        ereignis.preventDefault();
        zu();
        taste.focus();
      } else if (ereignis.target === taste && ["ArrowDown", "ArrowUp"].includes(ereignis.key)) {
        ereignis.preventDefault();
        auf(ereignis.key === "ArrowUp" ? "letzter" : "erster");
      } else if (stelle >= 0) {
        if (ereignis.key === "Tab") {
          zu();
          return;
        }
        const ziel = this._pfeilZiel(alle, stelle, ereignis.key, false);
        if (!ziel) return;
        ereignis.preventDefault();
        ziel.focus();
      }
    });
    // Ein Klick daneben schließt. Gehorcht wird dem Schattenbaum, nicht dem
    // Dokument: Von dort aus zeigt jedes Ereignis auf das Wirtselement.
    this.shadowRoot.addEventListener(
      "click",
      (ereignis) => {
        const pfad = ereignis.composedPath ? ereignis.composedPath() : [];
        if (!liste.hidden && !pfad.includes(huelle)) zu();
      },
      { signal: this._aufbauAbbruch.signal }
    );

    huelle.append(taste, liste);
    return huelle;
  }

  _reiterleiste() {
    const leiste = document.createElement("div");
    leiste.className = "reiter";
    leiste.setAttribute("role", "tablist");
    const versteckt = this._reiterVersteckt();
    const haken = this._reiterHaken();
    const folge = this._reiterFolge().map((reiter) => ({ ...reiter, ...haken[reiter.schluessel] }));
    const sichtbar = folge.filter((reiter) => !versteckt.has(reiter.schluessel));
    // Zeitweise Reiter stehen hinter ihrem Nachbarn `nach`; beim Bearbeiten gibt es keine.
    this._reiterZusatz().forEach((reiter) => {
      const stelle = sichtbar.findIndex((eintrag) => eintrag.schluessel === reiter.nach);
      sichtbar.splice(stelle < 0 ? sichtbar.length : stelle + 1, 0, reiter);
    });
    // Ein ausgeblendeter Reiter bleibt nur beim Bearbeiten erreichbar.
    if (!this._anordnen && !sichtbar.some((reiter) => reiter.schluessel === this._reiter) && sichtbar.length) {
      this._reiter = sichtbar[0].schluessel;
    }
    const gezeigt = this._anordnen ? folge : sichtbar;
    this._reiterGewaehlt = gezeigt.find((reiter) => reiter.schluessel === this._reiter) || null;
    if (this._anordnen) leiste.classList.add("bearbeiten");
    gezeigt.forEach((reiter, stelle, alle) => {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.dataset.reiter = reiter.schluessel;
      if (versteckt.has(reiter.schluessel)) taste.classList.add("versteckt");
      taste.setAttribute("role", "tab");
      taste.id = `reiter-${reiter.schluessel}`;
      taste.setAttribute("aria-selected", String(reiter.schluessel === this._reiter));
      taste.appendChild(this._symbolKnoten(reiter.symbol));
      const beschriftung = document.createElement("span");
      beschriftung.textContent = this._t(reiter.titel);
      taste.appendChild(beschriftung);
      if (reiter.schmuck) reiter.schmuck(taste);
      taste.addEventListener("click", (ereignis) => {
        if (reiter.schluessel === this._reiter && this._nachOben()) return;
        this._tastaturFokus = ereignis.detail === 0 ? `[data-reiter="${reiter.schluessel}"]` : null;
        this._reiter = reiter.schluessel;
        this._hilfeSuchtexte = null;
        if (reiter.schluessel === "befund") this._befund = undefined;
        this._gebaut = false;
        this._zeichnen();
      });
      if (!this._anordnen) {
        leiste.appendChild(taste);
        return;
      }
      // Beim Bearbeiten stehen Name, Pfeile und Auge eines Reiters in einem Rahmen, wie am Griff einer Karte.
      const rahmen = document.createElement("div");
      rahmen.className = "rahmen";
      rahmen.classList.toggle("an", reiter.schluessel === this._reiter);
      rahmen.classList.toggle("versteckt", versteckt.has(reiter.schluessel));
      const rand = { erster: stelle === 0, letzter: stelle === alle.length - 1 };
      rahmen.dataset.kennung = `reiter-${reiter.schluessel}`;
      rahmen.append(taste, ...this._reiterGriffe(reiter, versteckt.has(reiter.schluessel), rand));
      leiste.appendChild(rahmen);
    });
    this._reiterTastatur(leiste);
    return leiste;
  }

  /**
   * Am Telefon passen nicht alle Reiter in die Leiste. Der Neuaufbau behält ihre Position;
   * nur ein verdeckter gewählter Reiter rückt so weit nach, dass er ganz zu sehen ist.
   */
  _reiterZeigen(inhalt, vorher, nochmal = true) {
    const leiste = inhalt.querySelector(".reiter");
    if (!leiste) return;
    leiste.scrollLeft = vorher;
    // Die klebende Leiste verdeckt sonst, was die Tabulatortaste nach oben ins Bild holt.
    inhalt.style.setProperty("--hn-leiste", `${leiste.parentElement.offsetHeight || 0}px`);
    // Beim ersten Aufbau haben Tasten und Symbole oft noch keine Breite; ein Bild später stimmt sie.
    if (nochmal) requestAnimationFrame(() => this.isConnected && this._reiterZeigen(inhalt, leiste.scrollLeft, false));
    const taste = leiste.querySelector('[aria-selected="true"]');
    if (!taste || !(leiste.scrollWidth > leiste.clientWidth) || !taste.getBoundingClientRect) return;
    const rand = leiste.getBoundingClientRect();
    const knopf = taste.getBoundingClientRect();
    if (knopf.left < rand.left) leiste.scrollLeft -= rand.left - knopf.left;
    else if (knopf.right > rand.right) leiste.scrollLeft += knopf.right - rand.right;
  }

  /**
   * Tastaturmuster für Reiter: nur der gewählte Reiter ist Tabulatorziel,
   * Pfeile, Pos1 und Ende bewegen den Fokus, Eingabe wählt.
   */
  _reiterTastatur(leiste) {
    const reiter = [...leiste.querySelectorAll('[role="tab"]')];
    reiter.forEach((taste) => {
      taste.setAttribute("tabindex", taste.getAttribute("aria-selected") === "true" ? "0" : "-1");
    });
    leiste.addEventListener("keydown", (ereignis) => {
      const stelle = reiter.indexOf(ereignis.target);
      if (stelle < 0) return;
      const ziel = this._pfeilZiel(reiter, stelle, ereignis.key, true);
      if (!ziel) return;
      ereignis.preventDefault();
      ziel.focus();
    });
  }

  /** Das Ziel einer Pfeiltaste in einer Reihe von Bedienelementen; null bei anderen Tasten. */
  _pfeilZiel(elemente, stelle, taste, waagerecht) {
    const zurueck = waagerecht ? "ArrowLeft" : "ArrowUp";
    const vor = waagerecht ? "ArrowRight" : "ArrowDown";
    if (taste === "Home") return elemente[0];
    if (taste === "End") return elemente[elemente.length - 1];
    if (taste === vor) return elemente[(stelle + 1) % elemente.length];
    if (taste === zurueck) return elemente[(stelle - 1 + elemente.length) % elemente.length];
    return null;
  }

  /** Verbindet die Reiter mit den Flächen, die sie zeigen (`tabpanel`). */
  _reiterFlaechen(inhalt, flaechen) {
    const ids = flaechen.map((flaeche, nr) => {
      flaeche.id = `reiterflaeche-${nr}`;
      flaeche.setAttribute("role", "tabpanel");
      flaeche.setAttribute("aria-labelledby", `reiter-${this._reiter}`);
      return flaeche.id;
    });
    inhalt.querySelectorAll('[role="tab"]').forEach((taste) => taste.setAttribute("aria-controls", ids.join(" ")));
  }

  /** Beim Bearbeiten: Reiter nach links, nach rechts, aus- oder einblenden; am Rand ist der Pfeil gesperrt. */
  _reiterGriffe(reiter, verborgen, { erster = false, letzter = false } = {}) {
    const tasten = [
      ["vor", "mdi:chevron-left", "Nach links", erster, () => this._reiterVerschieben(reiter.schluessel, -1)],
      ["nach", "mdi:chevron-right", "Nach rechts", letzter, () => this._reiterVerschieben(reiter.schluessel, 1)],
      ["auge", verborgen ? "mdi:eye-off-outline" : "mdi:eye-outline", verborgen ? "Einblenden" : "Ausblenden", false, () => this._reiterAusblenden(reiter.schluessel)],
    ].map(([art, symbol, titel, gesperrt, aktion]) => {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "reiter-griff";
      taste.title = this._t(titel);
      taste.setAttribute("aria-label", `${this._t(titel)}: ${this._t(reiter.titel)}`);
      taste.disabled = gesperrt;
      taste.appendChild(this._symbolKnoten(symbol));
      taste.dataset.griff = art;
      taste.addEventListener("click", (ereignis) => {
        aktion();
        if (ereignis.detail === 0) this._griffFokus(`reiter-${reiter.schluessel}`, art);
      });
      return taste;
    });
    const trenner = document.createElement("span");
    trenner.className = "trenner";
    tasten.splice(2, 0, trenner);
    return tasten;
  }

  /** Der Inhalt einer Anlage in ihrer Sprache. */
  _anlagenInhalt(anlage) {
    return this._inSprache(anlage, (sicht) => sicht._inhalt(anlage));
  }

  _inhalt(anlage) {
    const { karten, leer } = this._reiterKarten(anlage);
    return this._raster(anlage, karten, leer);
  }

  /** Die Karten des offenen Reiters für eine Anlage, dazu der Text, falls keine da ist. */
  _reiterKarten(anlage) {
    // Die Karten holen ihre Erklärung über den Titel.
    this._hilfe = anlage.hilfe || {};
    // Hinter einer LON-Bridge zeigen die Karten Werte, wo sonst Regler stehen.
    this._nurLesend = anlage.nur_lesend === true;
    this._korrekturStellbar = anlage.korrektur_stellbar === true;
    const reiter = {
      steuerung: [() => this._steuerung(anlage), "Keine bedienbaren Werte gefunden."],
      automatik: [() => this._automatikReiter(anlage), "Keine Heizkreise gefunden."],
      befund: [() => this._befundReiter(anlage), "Für diese Anlage liegt noch keine Auswertung vor."],
      wartung: [() => this._wartung(anlage), "Keine Wartungswerte gefunden."],
      verlauf: [() => this._verlaufReiter(anlage), "Keine Werte für einen Verlauf gefunden."],
      zeitprogramme: [
        () => this._zeitprogrammeReiter(anlage),
        this._programmeUngelesen(anlage) ? "Die Zeitprogramme wurden noch nicht gelesen." : "Diese Anlage meldet keine Zeitprogramme.",
      ],
      hilfe: [() => this._hilfeReiter(anlage), "Keine Erklärungen gefunden."],
    }[this._reiter] || [() => this._uebersicht(anlage), "Keine Werte gefunden."];
    const leer = this._ausfall(anlage) ? "Die Steuerung antwortet nicht." : reiter[1];
    return { karten: reiter[0](), leer };
  }

  // -------------------------------------------------------------------
  /** Ob eine Automatik eine Empfehlung offen hat; gelesen am Sensor „Empfehlung“, nicht an der Automatik. */
  _empfehlungOffen() {
    const hass = this._hass;
    if (!hass || !hass.entities) return false;
    if (this._empfehlungQuelle !== hass.entities) {
      this._empfehlungQuelle = hass.entities;
      this._empfehlungSensoren = Object.values(hass.entities)
        .filter((e) => e.platform === "heatnexus" && e.translation_key === "automatik_empfehlung")
        .map((e) => e.entity_id);
    }
    return this._empfehlungSensoren.some((id) => {
      const zustand = (this._zustand(id) || {}).state;
      return Boolean(zustand) && !["keine", "unknown", "unavailable"].includes(zustand);
    });
  }

  /** Der Punkt am Reiter „Automatik“, solange eine Empfehlung auf Antwort wartet. */
  _reiterPunkt(taste) {
    const offen = this._empfehlungOffen();
    taste.classList.toggle("punkt", offen);
    if (offen) taste.title = this._t("Empfehlung offen");
    else taste.removeAttribute("title");
  }

  /**
   * Haken der festen Reiter je Schlüssel, wie sie auch zeitweise Reiter tragen:
   * `schmuck(taste)` beim Bau der Taste, `flaeche()` statt der Karten, `sichtbar(an)` beim Wechsel.
   */
  _reiterHaken() {
    const haken = super._reiterHaken ? super._reiterHaken() : {};
    const punkt = (taste) => {
      this._reiterPunkt(taste);
      this._bindungen.push(() => this._reiterPunkt(taste));
    };
    return { ...haken, automatik: { schmuck: punkt } };
  }

  _aktualisieren() {
    this._bindungen.forEach((binden) => binden());
    this._pruefeWartende();
    (this._verlaufskarten || []).forEach((karte) => {
      karte.hass = this._kartenHass(karte);
    });
  }
}

/*
 * Der Name des Anzeigeelements trägt die Fassungsnummer.
 *
 * Ein Element lässt sich im Browser nur einmal je Seitensitzung anmelden. Mit
 * festem Namen übersprang eine neu geladene Fassung die Anmeldung, und die
 * alte Klasse zeichnete weiter – sichtbar wurde die Änderung erst nach
 * Strg+Umschalt+R. Die Fassung steht schon im Pfad dieser Datei
 * (`/heatnexus-frontend/<fassung>/heatnexus-panel.js`), von dort kommt sie.
 *
 * Passt der Pfad nicht zum Muster, bleibt es beim bisherigen Namen; dann ist
 * das Verhalten wie vorher, aber nichts kaputt. Die Integration bildet
 * denselben Namen in `const.panel_element`.
 */
const FASSUNG = (import.meta.url.match(/\/heatnexus-frontend\/([^/]+)\//) || [])[1];
const ELEMENT = FASSUNG ? `heatnexus-panel-${FASSUNG}` : "heatnexus-panel";
if (!customElements.get(ELEMENT)) {
  customElements.define(ELEMENT, HeatNexusPanel);
}

// Eine Seite von vor der Einrichtung kennt das Kartenmodul nicht; Lovelace lädt es dort nie nach.
// Ist es hier definiert, baut das Dashboard seine Fehlerkarten über `whenDefined` selbst neu.
if (!customElements.get("heatnexus-schaubild")) {
  import("./heatnexus-schaubild-karte.js").catch((err) =>
    console.warn("HeatNexus: Kartenmodul konnte nicht geladen werden", err)
  );
}
