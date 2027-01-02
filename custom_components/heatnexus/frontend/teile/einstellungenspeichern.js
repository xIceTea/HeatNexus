/**
 * Seite „Einstellungen“: lesen, Änderungen sammeln, Folge abfragen, speichern. Mixin von `heatnexus-panel.js`.
 * Gespeichert wird nur, was vom Stand am Server abweicht; den Rest kennt der Server selbst.
 */

import { EINZELWERTE, LAEUFT } from "./einzelwertestand.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

export const LESEN = "heatnexus/einstellungen";
export const SPEICHERN = "heatnexus/einstellungen/speichern";

export const SOFORT = "sofort";
export const ENTFERNT = "entfernt_entitaeten";
// Wann der Eintrag wegen neuer Einzelwerte neu lädt: gleich, oder Home Assistant nach dem Einschalten einer Entität.
export const GLEICH = "gleich";
const SPAETER = "spaeter";
// Von der leichtesten zur schwersten Folge; bei mehreren Einträgen gilt die schwerste.
const FOLGEN = [SOFORT, "laedt_neu", "liest_neu_ein", ENTFERNT];

const PRUEFEN_NACH_MS = 400;
// Home Assistant entlädt den Eintrag erst kurz nach der Antwort.
const NEULADEN_NACH_MS = 1500;
const NACHLESEN_MS = 3000;
const NEULADEN_HOECHSTENS_MS = 60000;
const EINLESEN_HOECHSTENS_MS = 180000;

const T_UNGUELTIG = t("Dieser Wert passt nicht in das Feld.");
const FEHLER = {
  falscher_typ: T_UNGUELTIG,
  wert_ungueltig: T_UNGUELTIG,
  lagersensor_doppelt: t("Diese Entität ist schon einem Lager zugeordnet."),
  lagersensor_bestand: t("Der Bestand bei „Min“ fehlt oder ist nicht kleiner als der volle Bestand."),
  lagersensor_voll: t("Für „Max“ und für einen Sensor in Prozent fehlt der volle Bestand."),
  lagersensor_einheit: t("Die Einheit dieses Sensors passt nicht zum Brennstoff."),
  lagersensor_eigener: t("HeatNexus rechnet diesen Wert selbst. Wähle den Sensor, der im Lager misst."),
  zu_viele_werte: t("Höchstens 500 einzelne Werte sind möglich."),
  umfang_doppelt: t("Bitte ändere erst den Umfang und speichere. Danach kannst du die Bedienebenen ändern."),
};

const PANEL = "panel";
const INTEGRATIONSSEITE = "/config/integrations/integration/heatnexus";
const T_PANEL_AUS = t("HeatNexus verschwindet aus der Seitenleiste. Wieder einschalten: Einstellungen, Geräte & Dienste, HeatNexus, Zahnrad, Allgemein.");

// Offene Änderungen überdauern den Wechsel auf eine andere Seite: Home Assistant baut das Element danach neu.
const GEMERKT = { es: null };

/** Gleicher Wert; bei einer Mehrfachwahl zählt die Reihenfolge nicht. */
function gleich(feld, a, b) {
  if (feld.art !== "mehrfach") return JSON.stringify(a) === JSON.stringify(b);
  const [links, rechts] = [new Set(a || []), new Set(b || [])];
  return links.size === rechts.size && [...links].every((wert) => rechts.has(wert));
}

const schluesselVon = (eintrag, adresse, kennung) => [eintrag, adresse || "", kennung].join("|");

export const EinstellungenSpeichernMixin = (Basis) =>
  class extends Basis {
    /** Der Zustand der offenen Seite; `null`, solange sie zu ist. */
    get _es() {
      if (this._esStand === undefined) {
        // Ein abgebautes Element holt nichts ab; das nächste bekommt den Entwurf.
        if (this._abgebaut) return null;
        this._esStand = GEMERKT.es;
        GEMERKT.es = null;
      }
      return this._esStand;
    }

    set _es(stand) {
      this._esStand = stand;
    }

    disconnectedCallback() {
      if (super.disconnectedCallback) super.disconnectedCallback();
      const es = this._esStand;
      const offen = es && (es.entwurf.size || es.wartetBis || [...es.geprueft.values()].includes(LAEUFT));
      // Antworten auf laufende Anfragen kommen beim nächsten Element nicht an; es fragt selbst (`_ewFortsetzen`).
      if (es !== undefined) GEMERKT.es = offen ? { ...es, werte: new Map(), alt: true, speichert: false, lonFrage: null, lonStellen: new Map(), lon: es.lon && { ...es.lon, zeit: 0 } } : null;
      this._es = undefined;
      this._esLiest = false;
    }

    _esNeu() {
      return { ziel: null, eintraege: null, lesefehler: false, entwurf: new Map(), fehler: new Map(), folge: null, speichert: false, wartetBis: 0, offen: new Set(), neu: new Set(), werte: new Map(), geprueft: new Map(), suche: "", lonStellen: new Map() };
    }

    // --- Lesen ---------------------------------------------------------------

    /** Die Felder holen. Lädt ein Eintrag nach dem Speichern neu, bleibt die Seite stehen, bis er wieder antwortet. */
    async _esLesen() {
      const es = this._es;
      if (!es || this._esLiest) return;
      this._esLiest = true;
      let antwort = null;
      try {
        antwort = await this._hass.callWS({ type: LESEN });
      } catch (err) {
        console.warn("HeatNexus: Einstellungen konnten nicht geladen werden", err);
      }
      if (this._abgebaut) return;
      this._esLiest = false;
      if (this._es !== es) {
        // Die Seite wurde inzwischen geschlossen oder neu geöffnet; die neue wartet noch auf ihre Felder.
        if (this._es) this._esLesen();
        return;
      }
      const eintraege = antwort && antwort.eintraege;
      const wartet = es.wartetBis > Date.now();
      if (wartet && !this._esBereit(eintraege)) {
        this._esSpaeterLesen(NACHLESEN_MS);
        return;
      }
      const nachgeladen = es.wartetBis > 0;
      es.wartetBis = 0;
      es.wartetAuf = null;
      const geaendert = !this._inhaltGleich(eintraege, es.eintraege);
      es.lesefehler = !eintraege;
      this._neuesUebernehmen(antwort);
      if (eintraege) this._esUebernehmen(eintraege);
      if (geaendert || nachgeladen || es.lesefehler) this._esNeuZeichnen();
      if (this._esLiestEin()) this._esSpaeterLesen(NACHLESEN_MS);
      if (nachgeladen) this._esPanelAuffrischen();
      // Auch ohne Speichern: Nach dem Einlesen kennt der Server Felder, auf die eine offene Änderung wartete.
      if (nachgeladen || (eintraege && geaendert && es.entwurf.size)) this._esPruefenPlanen();
    }

    _esLiestEin() {
      return this._esSteuerungen().some(({ zustand }) => zustand === "liest_ein");
    }

    /** Namen, Erklärungen, Eco und Comfort sowie die Auswertung hängen an den Einstellungen; sie laden neu. */
    _esPanelAuffrischen() {
      this._datenHolen();
      this._befundVerwerfen();
    }

    _esSpaeterLesen(ms) {
      this._zeitgeberLoesen(this._esNachlauf);
      this._esNachlauf = this._zeitgeber(() => this._esLesen(), ms);
    }

    /** Ob jede Steuerung wieder antwortet, die das vor dem Speichern getan hat. */
    _esBereit(eintraege) {
      if (!eintraege) return false;
      const still = new Set(this._es.wartetAuf || []);
      return eintraege.every(({ entry_id: eintrag, steuerungen }) =>
        steuerungen.every((s) => s.zustand === "verbunden" || (s.zustand !== "liest_ein" && still.has(schluesselVon(eintrag, s.adresse, ""))))
      );
    }

    _esSteuerungen() {
      return ((this._es && this._es.eintraege) || []).flatMap((eintrag) => eintrag.steuerungen);
    }

    /** Den neuen Stand übernehmen; eine Änderung ohne Feld oder ohne Abweichung entfällt. */
    _esUebernehmen(eintraege) {
      const es = this._es;
      es.eintraege = eintraege;
      if (es.umzug) this._esUmziehen(es.umzug);
      if (this._neues) this._neues.kennungen.forEach((kennung) => es.neu.add(kennung));
      [...es.entwurf].forEach(([schluessel, { eintrag, adresse, feld, wert }]) => {
        const neu = this._esFelder(eintrag, adresse).find((f) => f.kennung === feld.kennung);
        // Beim Einlesen oder ohne Verbindung kennt der Server nicht jedes Feld; die Änderung wartet, bis die Steuerung verbunden ist.
        if (this._esWartet(eintrag, adresse, feld)) return;
        if (!neu || gleich(neu, neu.wert, wert)) es.entwurf.delete(schluessel);
        else es.entwurf.get(schluessel).feld = neu;
      });
      this._ewNachladen();
    }

    /** Ob ein Feld fehlt, weil seine Steuerung noch nicht verbunden ist; der Server nähme die Änderung nicht an. */
    _esWartet(eintrag, adresse, feld) {
      const { steuerungen = [] } = this._es.eintraege.find((e) => e.entry_id === eintrag) || {};
      const getrennt = steuerungen.some((s) => s.adresse === adresse && s.zustand !== "verbunden");
      return getrennt && !this._esFelder(eintrag, adresse).some((f) => f.kennung === feld.kennung);
    }

    /** Nach „Adresse ändern“ gehören die offenen Änderungen zur neuen Adresse; ihr Platz in der Liste bleibt gleich. */
    _esUmziehen({ eintrag, stelle, alt }) {
      const es = this._es;
      const { steuerungen = [] } = es.eintraege.find((e) => e.entry_id === eintrag) || {};
      const { adresse = alt } = steuerungen[stelle] || {};
      es.umzug = null;
      if (adresse === alt) return;
      es.fehler.clear();
      [...es.entwurf].forEach(([schluessel, offen]) => {
        if (offen.eintrag !== eintrag || offen.adresse !== alt) return;
        es.entwurf.delete(schluessel);
        es.entwurf.set(schluesselVon(eintrag, adresse, offen.feld.kennung), { ...offen, adresse });
      });
    }

    /** Mit der Steuerung verfallen ihre offenen Änderungen; die der anderen bleiben. */
    _esEntwurfVerwerfen(eintrag, adresse) {
      const es = this._es;
      if (!es) return;
      [...es.entwurf].forEach(([schluessel, offen]) => {
        if (offen.eintrag !== eintrag || offen.adresse !== adresse) return;
        es.entwurf.delete(schluessel);
        es.fehler.delete(schluessel);
      });
      es.folge = null;
      this._esPruefungVerfaellt();
      if (es.entwurf.size) this._esPruefenPlanen();
    }

    _esFelder(kennung, adresse) {
      const eintrag = (this._es.eintraege || []).find((e) => e.entry_id === kennung);
      if (!eintrag) return [];
      if (!adresse) return eintrag.alle;
      return (eintrag.steuerungen.find((s) => s.adresse === adresse) || { felder: [] }).felder;
    }

    // --- Entwurf -------------------------------------------------------------

    /** Lesen und Ändern eines Felds; die Bedienteile kennen nur diesen Zugriff. */
    _esZugriff(eintrag, adresse, feld) {
      const es = this._es;
      const schluessel = schluesselVon(eintrag, adresse, feld.kennung);
      return {
        schluessel,
        adresse,
        // Ein anderes Feld derselben Steuerung mit seinem gerade eingestellten Wert.
        nachbar: (kennung) => {
          const anderes = this._esFelder(eintrag, adresse).find((f) => f.kennung === kennung);
          return anderes ? { feld: anderes, wert: this._esZugriff(eintrag, adresse, anderes).wert() } : {};
        },
        wert: () => (es.entwurf.has(schluessel) ? es.entwurf.get(schluessel).wert : feld.wert),
        geaendert: () => es.entwurf.has(schluessel),
        fehler: () => es.fehler.get(schluessel) || "",
        setzen: (wert) => {
          if (gleich(feld, feld.wert, wert)) es.entwurf.delete(schluessel);
          else es.entwurf.set(schluessel, { eintrag, adresse, feld, wert });
          if (adresse) this._ewBereinigen(eintrag, adresse);
          es.fehler.clear();
          this._esPruefungVerfaellt();
          if (!es.entwurf.size) Object.assign(es, { folge: null, hinweisTage: null });
          this._esStellen();
          this._esPruefenPlanen();
        },
      };
    }

    /** Ob ein Feld gerade nicht gilt, weil andere Felder anders stehen; der Server nennt sie in `nur_bei`. */
    _esAusgeblendet(eintrag, adresse, feld) {
      const felder = this._esFelder(eintrag, adresse);
      return Object.entries(feld.nur_bei || {}).some(([kennung, soll]) => {
        const anderes = felder.find((f) => f.kennung === kennung);
        return Boolean(anderes) && this._esZugriff(eintrag, adresse, anderes).wert() !== soll;
      });
    }

    /** Je Eintrag ein Auftrag mit den geänderten Feldern; was noch auf das Einlesen wartet, bleibt im Entwurf. */
    _esAuftraege() {
      const auftraege = new Map();
      this._es.entwurf.forEach((offen) => {
        const { eintrag, adresse, feld } = offen;
        if (this._esAusgeblendet(eintrag, adresse, feld) || this._esWartet(eintrag, adresse, feld)) return;
        const wert = feld.art === EINZELWERTE ? this._ewWirksam(offen) : offen.wert;
        if (feld.art === EINZELWERTE && !Object.keys(wert).length) return;
        if (!auftraege.has(eintrag)) auftraege.set(eintrag, { type: SPEICHERN, entry_id: eintrag, alle: {}, steuerungen: {} });
        const auftrag = auftraege.get(eintrag);
        const ort = adresse ? auftrag.steuerungen[adresse] || (auftrag.steuerungen[adresse] = {}) : auftrag.alle;
        ort[feld.kennung] = wert;
      });
      return [...auftraege.values()];
    }

    _esPruefenPlanen() {
      this._zeitgeberLoesen(this._esPruefung);
      this._esPruefung = this._zeitgeber(() => this._esPruefen(), PRUEFEN_NACH_MS);
    }

    /** Eine Antwort, die noch unterwegs ist, gilt einem älteren Entwurf und zählt nicht mehr. */
    _esPruefungVerfaellt() {
      const es = this._es;
      if (es) es.lauf = (es.lauf || 0) + 1;
    }

    /** Was das Speichern auslöst. Solange die Seite auf einen Eintrag wartet, kennt der Server die Steuerung nicht; geprüft wird danach. */
    async _esPruefen() {
      const es = this._es;
      if (!es || !es.entwurf.size || es.speichert || es.wartetBis) return;
      this._esPruefungVerfaellt();
      const { lauf } = es;
      try {
        const antworten = await Promise.all(this._esAuftraege().map((auftrag) => this._hass.callWS({ ...auftrag, nur_pruefen: true })));
        if (this._es !== es || es.lauf !== lauf || !es.entwurf.size) return;
        es.folge = antworten.length ? this._esSchwerste(antworten) : null;
        es.hinweisTage = Object.assign({}, ...antworten.map((antwort) => antwort.hinweis_tage));
      } catch (err) {
        if (this._es !== es || es.lauf !== lauf) return;
        es.folge = null;
        this._esAblehnen(err, { gespeichert: false });
      }
      this._esStellen();
    }

    /** Die schwerste Folge, das späteste Neuladen und die Summe der Entitäten; eine unbekannte Anzahl bleibt unbekannt. */
    _esSchwerste(antworten) {
      const rang = Math.max(...antworten.map(({ folge }) => FOLGEN.indexOf(folge)));
      const offen = antworten.some(({ anzahl }) => anzahl === null || anzahl === undefined);
      const neuladen = [SPAETER, GLEICH].find((wann) => antworten.some((antwort) => antwort.neuladen === wann));
      return { folge: FOLGEN[rang] || SOFORT, neuladen, anzahl: offen ? null : antworten.reduce((summe, { anzahl }) => summe + anzahl, 0) };
    }

    /** Den Fehler des Servers an sein Feld hängen; ohne Feld meldet ihn beim Speichern die Leiste von Home Assistant. */
    _esAblehnen(err, { gespeichert = true } = {}) {
      if (err && this._ewAblehnen(err)) return;
      const text = FEHLER[err && err.code];
      const treffer = this._esBetroffen(err && err.message);
      if (text && treffer.length) treffer.forEach(([schluessel]) => this._es.fehler.set(schluessel, this._t(text)));
      else {
        console.warn("HeatNexus: Einstellungen abgelehnt", err);
        if (gespeichert) this._melden("Die Einstellungen konnten nicht gespeichert werden.");
      }
    }

    /** Die Änderungen, zu denen eine Ablehnung gehört: das genannte Feld, sonst die desselben Kessels in seinem Bereich. */
    _esBetroffen(kennung) {
      const entwurf = [...this._es.entwurf];
      const genannt = entwurf.filter(([, { feld }]) => feld.kennung === kennung);
      if (genannt.length) return genannt;
      const nummer = (feld) => (/_\d+$/.exec(feld) || [""])[0];
      return entwurf.filter(([, { eintrag, adresse, feld }]) => nummer(feld.kennung) === nummer(kennung || "") &&
        this._esFelder(eintrag, adresse).some((f) => f.kennung === kennung && f.bereich === feld.bereich));
    }

    _esVerwerfen() {
      this._esPruefungVerfaellt();
      this._ewPruefungenVerwerfen();
      Object.assign(this._es, { entwurf: new Map(), fehler: new Map(), folge: null, hinweisTage: null });
      this._esNeuZeichnen();
    }

    // --- Speichern -----------------------------------------------------------

    async _esSpeichern() {
      const es = this._es;
      if (es.speichert || !es.entwurf.size) return;
      const panelAus = this._esPanelAus();
      if (panelAus && !(await this._esPanelAusFragen())) return;
      if (this._es !== es || es.speichert) return;
      [...es.entwurf].forEach(([schluessel, { eintrag, adresse, feld }]) => {
        if (this._esAusgeblendet(eintrag, adresse, feld)) es.entwurf.delete(schluessel);
      });
      es.speichert = true;
      this._esPruefungVerfaellt();
      this._esStellen();
      const antworten = [];
      const wartet = [...es.entwurf.values()].some(({ eintrag, adresse, feld }) => this._esWartet(eintrag, adresse, feld));
      let meldung = wartet ? "Die Steuerung ist noch nicht verbunden. Offene Änderungen danach speichern." : undefined;
      try {
        for (const auftrag of this._esAuftraege()) {
          const antwort = await this._esSenden(auftrag);
          if (!antwort) {
            // Ohne Zustimmung blieb ein Teil offen; „gespeichert“ gälte nicht für alles.
            meldung = null;
            break;
          }
          // Nach dem Abbau liest das nächste Element den Stand selbst.
          if (this._es !== es) return;
          antworten.push(antwort);
          this._esGespeichert(auftrag);
        }
      } catch (err) {
        if (this._es !== es) return;
        this._esAblehnen(err);
        // Der Fehler steht schon da; „gespeichert“ gälte nur für einen Teil.
        meldung = null;
      }
      es.speichert = false;
      if (panelAus && !es.entwurf.size) {
        this._es = null;
        this._seiteWechseln(INTEGRATIONSSEITE);
      } else if (antworten.length) {
        const { folge } = this._esSchwerste(antworten);
        const gleichNeu = antworten.some(({ neuladen }) => neuladen === GLEICH);
        this._esAuffrischen(folge === SOFORT && gleichNeu ? "laedt_neu" : folge, meldung);
      } else {
        if (meldung) this._melden(meldung);
        this._esStellen();
      }
    }

    /** Einen Auftrag speichern. Entfallen Entitäten, fragt es erst; ohne Zustimmung speichert der Server nichts, zurück kommt `null`. */
    async _esSenden(auftrag) {
      const antwort = await this._hass.callWS(auftrag);
      if (antwort.folge !== ENTFERNT) return antwort;
      if (!(await this._esEntfernenFragen(antwort.anzahl))) return null;
      return this._hass.callWS({ ...auftrag, bestaetigt: true });
    }

    /** Gespeichertes gilt sofort als Stand; was währenddessen neu geändert wurde, bleibt offen. */
    _esGespeichert({ entry_id: eintrag, alle, steuerungen }) {
      Object.entries(steuerungen).forEach(([adresse, werte]) => this._ewGespeichert(eintrag, adresse, werte[EINZELWERTE] || {}));
      [["", alle], ...Object.entries(steuerungen)].forEach(([adresse, werte]) => {
        this._esFelder(eintrag, adresse).forEach((feld) => {
          if (!(feld.kennung in werte)) return;
          const schluessel = schluesselVon(eintrag, adresse, feld.kennung);
          const offen = this._es.entwurf.get(schluessel);
          if (offen && gleich(feld, offen.wert, werte[feld.kennung])) this._es.entwurf.delete(schluessel);
          // Einzelne Werte sind Änderungen je Adresse; gespeichert steht dort nichts.
          if (feld.art !== EINZELWERTE) feld.wert = werte[feld.kennung];
        });
        if (adresse) this._ewBereinigen(eintrag, adresse);
      });
      this._es.folge = null;
    }

    /** Nach dem Speichern neu lesen; bis der Eintrag wieder geladen ist, zeigt die Seite das Warten an. */
    _esAuffrischen(folge, meldung = "Einstellungen gespeichert.") {
      const es = this._es;
      if (meldung) this._melden(meldung);
      if (folge === SOFORT) {
        this._esPanelAuffrischen();
        this._esNeuZeichnen();
        this._esLesen();
        return;
      }
      es.wartetAuf = (es.eintraege || []).flatMap(({ entry_id: eintrag, steuerungen }) =>
        steuerungen.filter((s) => s.zustand === "nicht_verbunden").map((s) => schluesselVon(eintrag, s.adresse, ""))
      );
      es.wartetBis = Date.now() + (folge === "laedt_neu" ? NEULADEN_HOECHSTENS_MS : EINLESEN_HOECHSTENS_MS);
      es.wartetFolge = folge === "laedt_neu" ? folge : "liest_neu_ein";
      this._esNeuZeichnen();
      this._esSpaeterLesen(NEULADEN_NACH_MS);
    }

    /** Ob nach dem Speichern kein Eintrag das Panel mehr will. */
    _esPanelAus() {
      const { entwurf, eintraege } = this._es;
      if (![...entwurf.values()].some(({ feld }) => feld.kennung === PANEL)) return false;
      return eintraege.every(({ entry_id: eintrag, alle }) =>
        alle.some((feld) => feld.kennung === PANEL && !this._esZugriff(eintrag, "", feld).wert())
      );
    }

    _esPanelAusFragen() {
      return this._bestaetigen(this._t("HeatNexus-Panel ausschalten?"), this._t(T_PANEL_AUS), null, {
        ja: "Ausschalten",
        art: "verwerfen",
        klasse: "es-dialog",
      });
    }

    _esEntfernenFragen(anzahl) {
      const titel = anzahl === 1 ? this._t("1 Entität entfernen?") : anzahl ? this._tMit("{n} Entitäten entfernen?", { n: anzahl }) : this._t("Entitäten entfernen?");
      return this._bestaetigen(titel, this._t("Eigene Namen und Bezüge in Automationen gehen verloren."), null, {
        ja: "Speichern und entfernen",
        art: "verwerfen",
        klasse: "es-dialog",
      });
    }
  };
