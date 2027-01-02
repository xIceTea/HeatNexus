/**
 * Seite „Einstellungen“ im Panel: eine Liste mit Unterseiten oder alles auf einer Seite. Mixin von `heatnexus-panel.js`.
 * Beide Ansichten zeichnen dieselben Bereiche; was darin steht, bestimmt die Feldliste des Servers.
 */

import { EINSTELLUNGSANSICHTEN } from "../ordnung.js";
import { ENTFERNT, GLEICH, SOFORT } from "./einstellungenspeichern.js";
import { istHauptwahl, knoten, roh } from "./einstellungsfelder.js";
import { EINZELWERTE } from "./einzelwertestand.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const TITEL = {
  verbindung: t("Verbindung"),
  abruf: t("Abruf"),
  werte: t("Werte"),
  quellen: t("Wärmequellen"),
  lager: t("Brennstofflager"),
  strompreis: t("Strompreis"),
  pelletpreis: t("Pelletpreis"),
  oberflaeche: t("Oberfläche"),
  erweitert: t("Erweitert"),
};
const ERWEITERT = "erweitert";
const QUELLEN = "quellen";
const LAGER = "lager";
const STROMPREIS = "strompreis";
const PELLETPREIS = "pelletpreis";
const JE_STEUERUNG = ["verbindung", "abruf", "werte", QUELLEN, LAGER, ERWEITERT];
const FUER_ALLE = [STROMPREIS, PELLETPREIS, "oberflaeche", ERWEITERT];
const ZUSTAND = {
  verbunden: t("verbunden"),
  nicht_verbunden: t("nicht verbunden"),
  liest_ein: t("wird eingelesen"),
};
const FOLGE = {
  sofort: t("Gilt sofort nach dem Speichern."),
  laedt_neu: t("HeatNexus lädt neu. Das dauert wenige Sekunden."),
  liest_neu_ein: t("HeatNexus liest die Anlage neu ein. Das dauert meist bis zu zwei Minuten, bei älteren Steuerungen auch länger."),
};
const T_ENTFERNT = t("HeatNexus entfernt dabei Entitäten. Eigene Namen und Bezüge in Automationen gehen verloren.");
const T_ENTFERNT_ZAHL = t("HeatNexus entfernt dabei {n} Entitäten. Eigene Namen und Bezüge in Automationen gehen verloren.");
const T_ENTFERNT_EINE = t("HeatNexus entfernt dabei 1 Entität. Eigene Namen und Bezüge in Automationen gehen verloren.");

const T_NEUE_WERTE = t("Neue Werte erscheinen in etwa einer Minute.");

/** Die Hauptwahl zuerst, dann die einzelnen Werte als Alternative dazu. */
const rang = (feld) => (istHauptwahl(feld) ? 0 : feld.art === EINZELWERTE ? 1 : 2);

/** Geschätzte Höhe einer Karte in Zeilen. Zugeklapptes zählt eins, damit Aufklappen keine Karte versetzt. */
function zeilenzahl(karte) {
  if (karte.classList.contains("klappkarte")) return 1;
  const wahl = karte.querySelector(".es-wahl");
  return karte.children.length + (wahl ? wahl.children.length : 0);
}

/** Karten in zwei Spalten, die Reihenfolge läuft erst links, dann rechts hinunter; schmal stehen sie untereinander. */
function spalten(bloecke) {
  if (bloecke.length < 2) return bloecke.flat();
  const zahlen = bloecke.map((block) => block.reduce((summe, teil) => summe + zeilenzahl(teil), 0));
  const summe = (von, bis) => zahlen.slice(von, bis).reduce((a, b) => a + b, 0);
  const hoehe = (links) => Math.max(summe(0, links), summe(links));
  const teilung = bloecke.slice(1).reduce((beste, _, i) => (hoehe(i + 1) < hoehe(beste) ? i + 1 : beste), 1);
  const huelle = knoten("div", "es-spalten");
  [bloecke.slice(0, teilung), bloecke.slice(teilung)].forEach((teil) => {
    const spalte = knoten("div", "es-spalte");
    spalte.append(...teil.flat());
    huelle.appendChild(spalte);
  });
  return [huelle];
}

export const EinstellungenMixin = (Basis) =>
  class extends Basis {
    // --- Öffnen, Blättern, Verlassen -----------------------------------------

    _einstellungenOffen() {
      return Boolean(this._es) && this._abrufDarf();
    }

    /** Die Seite öffnen, auf Wunsch gleich an einem Bereich: `{ eintrag, stelle, bereich }`; ohne Bereich ist die Steuerung gemeint. */
    _einstellungenOeffnen(ziel = null) {
      this._es = { ...this._esNeu(), ziel };
      this._anordnen = false;
      this._esBlaettern(ziel);
    }

    /** Das Zahnrad in Home Assistant führt mit `?config_entry=` hierher. Der Zusatz entfällt, sonst öffnete Neuladen die Seite wieder. */
    _zahnradFolgen() {
      const { pathname, search } = window.location;
      if (!new URLSearchParams(search).has("config_entry")) return;
      window.history.replaceState(window.history.state, "", pathname);
      if (this._abrufDarf() && !this._es) this._es = this._esNeu();
    }

    /** Zu einer Steuerung, einem Bereich oder zurück zur Liste; die neue Ansicht beginnt oben. */
    _esBlaettern(ziel, fokus = null) {
      this._es.ziel = ziel;
      this._es.fokus = fokus || "kopf";
      this._gebaut = false;
      this._zeichnen();
      if (!ziel || ziel.unterseite || this._esAnsicht() === "liste") this._scrollLagen().forEach(([element]) => (element.scrollTop = 0));
    }

    async _esZurueck() {
      const es = this._es;
      if (es.ziel) {
        this._esBlaettern(this._esDarueber(es.ziel), this._esZielSchluessel(es.ziel));
        return;
      }
      if (!(await this._esVerlassen())) return;
      this._tastaturFokus = `[aria-haspopup="menu"]`;
      this._zeichnen();
    }

    /** Die Seite schließen; offene Änderungen verwirft sie erst nach Rückfrage. `false` heißt: Sie bleibt offen. */
    async _esVerlassen() {
      const es = this._es;
      if (es.speichert) return false;
      if (es.entwurf.size) {
        const verwerfen = await this._bestaetigen(this._t("Änderungen verwerfen?"), this._esAnzahlText(), null, {
          ja: "Verwerfen",
          zurueck: "Weiter bearbeiten",
          art: "verwerfen",
          klasse: "es-dialog",
        });
        if (!verwerfen) return false;
      }
      this._es = null;
      // Lädt der Eintrag noch neu, holt das Panel seine Daten danach.
      if (es.wartetBis > Date.now()) {
        this._befundVerwerfen();
        this._neuesNachLaden();
      }
      this._gebaut = false;
      return true;
    }

    /** Eine Ebene höher: von der Unterseite zum Bereich, von dort zu seiner Steuerung, wenn der Eintrag mehrere hat, sonst zur Liste. */
    _esDarueber({ eintrag, stelle, bereich, unterseite }) {
      if (unterseite) return this._esAnsicht() === "liste" ? { eintrag, stelle, bereich } : null;
      const { steuerungen = [] } = (this._es.eintraege || []).find((e) => e.entry_id === eintrag) || {};
      return bereich && stelle !== null && steuerungen.length > 1 ? { eintrag, stelle, bereich: null } : null;
    }

    _esAnsicht() {
      return this._stilwahl("einstellungen_ansicht");
    }

    _esZielSchluessel({ eintrag, stelle, bereich, unterseite }) {
      return [eintrag, stelle ?? "", bereich ?? "", ...(unterseite ? [unterseite] : [])].join("|");
    }

    // --- Bereiche ------------------------------------------------------------

    /**
     * Die Bereiche in Gruppen: je Steuerung eine, dann „Für alle“. Bei einer einzigen Steuerung trägt keine Gruppe einen Namen,
     * und beide Teile von „Erweitert“ stehen zusammen.
     */
    _esGruppen() {
      const { eintraege } = this._es;
      return eintraege.flatMap((eintrag) => {
        const einzeln = eintrag.steuerungen.length < 2;
        const kopf = eintraege.length > 1 ? eintrag.titel : "";
        const alle = { stelle: null, adresse: "", felder: eintrag.alle, kurz: eintrag.kurz };
        const gruppen = eintrag.steuerungen.map((steuerung, stelle) => ({
          kopf: stelle ? "" : kopf,
          name: einzeln ? "" : steuerung.name,
          steuerung: einzeln ? null : { ziel: { eintrag: eintrag.entry_id, stelle, bereich: null }, zustand: steuerung.zustand },
          bereiche: JE_STEUERUNG.filter((bereich) => !(einzeln && bereich === ERWEITERT)).map((bereich) =>
            this._esBereich(eintrag, bereich, [{ ...steuerung, stelle }], einzeln ? "" : steuerung.name, steuerung)
          ),
        }));
        if (gruppen.length && eintrag.weitere_moeglich) gruppen.at(-1).hinzufuegen = eintrag.entry_id;
        const zuletzt = einzeln ? [alle, ...eintrag.steuerungen.map((s, stelle) => ({ ...s, stelle }))] : [alle];
        gruppen.push({
          kopf: gruppen.length ? "" : kopf,
          name: einzeln ? "" : this._t("Für alle"),
          uebersetzt: true,
          bereiche: FUER_ALLE.map((bereich) => this._esBereich(eintrag, bereich, bereich === ERWEITERT ? zuletzt : [alle], einzeln ? "" : this._t("Für alle"))),
        });
        return gruppen.map((gruppe) => ({ ...gruppe, bereiche: gruppe.bereiche.filter(({ felder, steuerung }) => felder.length || steuerung) }));
      });
    }

    /** Ein Bereich mit seinen Feldern aus einer oder mehreren Quellen; Unbekanntes steht unter „Erweitert“. */
    _esBereich(eintrag, bereich, quellen, ort, steuerung = null) {
      const gehoert = (feld) => (feld.bereich in TITEL ? feld.bereich : ERWEITERT) === bereich;
      const felder = quellen.flatMap((quelle) =>
        quelle.felder.filter(gehoert).map((feld) => ({ feld, zugriff: this._esZugriff(eintrag.entry_id, quelle.adresse, feld) }))
      );
      felder.sort((a, b) => rang(a.feld) - rang(b.feld));
      const stelle = quellen.length > 1 ? null : quellen[0].stelle;
      const kurz = quellen.map((quelle) => quelle.kurz[bereich]);
      return {
        ziel: { eintrag: eintrag.entry_id, stelle, bereich },
        bereich,
        ort,
        felder,
        steuerung: bereich === "verbindung" || (bereich === QUELLEN && steuerung.quellen) ? steuerung : null,
        kurz: bereich === ERWEITERT ? this._esAngepasst(kurz) : bereich === QUELLEN ? this._esQuellenkurz(steuerung) : bereich === LAGER ? this._esLagerkurz(felder) : bereich === STROMPREIS ? this._esPreiskurz(felder) : bereich === PELLETPREIS ? this._esPelletkurz(felder) : kurz[0] || "",
      };
    }

    _esAngepasst(zahlen) {
      const summe = zahlen.reduce((a, b) => a + (b || 0), 0);
      return summe ? this._tMit("{n} angepasst", { n: summe }) : this._t("Vorgaben");
    }

    /** Ob dem Lager ein eigener Sensor zugeordnet ist. */
    _esLagerkurz(felder) {
      return felder.some(({ feld }) => feld.art === "entitaet" && feld.wert) ? this._t("Eingerichtet") : "";
    }

    /** Der Inhalt eines Bereichs, in beiden Ansichten derselbe. */
    _esInhalt({ ziel, bereich, felder, steuerung }) {
      const zeilen = felder.map(({ feld, zugriff }) => {
        if (feld.art === EINZELWERTE) return this._ewZeile(feld, zugriff, ziel);
        const zeile = this._esFeld(feld, zugriff);
        if (feld.nur_bei) this._esNurBei(zeile, feld.nur_bei, felder);
        if (feld.kennung === "pelletpreis_einheit") this._esNurOffen(zeile, felder);
        return zeile;
      });
      if (bereich === STROMPREIS) zeilen.push(this._esEndpreiszeile(felder));
      if (bereich === PELLETPREIS) zeilen.push(this._esPelletpreiszeile(felder));
      if (bereich === QUELLEN) zeilen.push(...this._esQuellenzeilen(ziel.eintrag, steuerung));
      else if (steuerung) {
        zeilen.splice(1, 0, ...this._esSteuerungszeilen(ziel, steuerung));
        // Die letzte Steuerung bleibt; eine ganze Heizung entfernt man mit dem Eintrag.
        if (this._es.eintraege.find((e) => e.entry_id === ziel.eintrag).steuerungen.length > 1) zeilen.push(this._esEntfernenzeile(ziel.eintrag, steuerung));
      }
      return zeilen;
    }

    /** Modell, Zustand, Adresse und Zugang. */
    _esSteuerungszeilen({ eintrag, stelle }, steuerung) {
      const { modell, software, zustand, adresse, port, zugang } = steuerung;
      const stand = knoten("div", `es-wert zustand ${zustand}`, this._t(ZUSTAND[zustand] || zustand));
      const fassung = [modell, software && this._tRoh("Software {fassung}", { fassung: software })].filter(Boolean).join(", ");
      return [
        this._esZeile(knoten("div", "es-name", this._t("Verbindung zur Steuerung")), fassung ? [roh("div", "es-unter", fassung)] : [], stand),
        this._esZeile(
          knoten("div", "es-name", this._t("Adresse und Zugang")),
          [roh("div", "es-unter", `${this._tRoh("{adresse}, Port {port}", { adresse, port })}${zugang ? ` · ${zugang}` : ""}`)],
          this._esAdresstaste(eintrag, stelle, steuerung)
        ),
      ];
    }

    /** Das mitgelieferte Dashboard als Text; das Fenster dahinter hat die Taste zum Kopieren. */
    _esVorlagenkarte() {
      const karte = knoten("section", "karte es-vorlage");
      const taste = knoten("button", "dialog-taste es-taste", this._t("Vorlage öffnen"));
      taste.type = "button";
      taste.addEventListener("click", () => this._dashboardVorlageOeffnen());
      const unter = knoten("div", "es-unter", this._t("Fertiges Dashboard zum Einfügen in Home Assistant."));
      const zeile = this._esZeile(knoten("div", "es-name", this._t("Dashboard-Vorlage")), [unter], taste);
      zeile.insertBefore(this._symbolKnoten("mdi:view-dashboard-outline"), zeile.children[0]);
      karte.appendChild(zeile);
      return karte;
    }

    /** Was für die ganze Seite gilt und zuletzt steht: Sondereinstellungen, Vorlage, LON-Bridge und Version. */
    _esAbschluss() {
      const da = Boolean(this._es.eintraege);
      return [da ? this._sonderkarte() : [], da ? [this._esVorlagenkarte()] : [], da ? [this._lonKarte()] : [], this._fassungskarte()].filter((block) => block.length);
    }

    // --- Seite ---------------------------------------------------------------

    /** Eine Bindung anmelden, die bei jeder Änderung des Entwurfs läuft. */
    _esBinden(stellen) {
      this._esBindungen.push(stellen);
      stellen();
    }

    _esStellen() {
      if (this._es) (this._esBindungen || []).forEach((stellen) => stellen());
    }

    _esNeuZeichnen() {
      this._gebaut = false;
      this._zeichnenAnOrt();
    }

    _einstellungenSeite() {
      const es = this._es;
      const aktiv = this.shadowRoot.activeElement;
      if (!es.fokus && aktiv && aktiv.dataset && aktiv.dataset.feld) {
        es.fokus = aktiv.dataset.feld;
        // Eine halb getippte Entität steht noch nicht im Entwurf; ihr Text zieht mit um.
        es.getippt = aktiv.getAttribute("list") ? aktiv.value : null;
      }
      this._esBindungen = [];
      const seite = knoten("div", "es-seite");
      if (es.eintraege && es.ziel && es.ziel.unterseite && !this._ewFeld(es.ziel)) es.ziel = this._esDarueber(es.ziel);
      const unterseite = es.eintraege && es.ziel && es.ziel.unterseite ? es.ziel : null;
      const gruppen = es.eintraege ? this._esGruppen() : [];
      const bereiche = gruppen.flatMap((gruppe) => gruppe.bereiche);
      const schluessel = es.ziel && this._esZielSchluessel(es.ziel);
      const liste = this._esAnsicht() === "liste";
      const trifft = ({ ziel }) => this._esZielSchluessel(ziel) === schluessel;
      const offen = liste && schluessel ? bereiche.find(trifft) : null;
      const haus = liste && schluessel ? gruppen.find(({ steuerung }) => steuerung && trifft(steuerung)) : null;
      if (es.eintraege && !offen && !haus && !unterseite) es.ziel = null;
      const koerper = knoten("div", "es-koerper");
      koerper.append(...this._esHinweise());
      if (unterseite) koerper.append(...this._ewInhalt(unterseite));
      else if (offen) koerper.appendChild(this._esKarte(offen, false));
      else if (haus) koerper.appendChild(this._esListenkarte(haus.bereiche.map((bereich) => this._esBereichszeile(bereich))));
      else {
        koerper.classList.add("breit");
        koerper.append(...this._vorschlagskarten(), ...(liste ? spalten([...this._esListe(gruppen), ...this._esAbschluss()]) : this._esAlles(gruppen, schluessel)));
      }
      const titel = unterseite ? this._ewFeld(unterseite).name : haus ? haus.name : this._t(offen ? TITEL[offen.bereich] : "Einstellungen");
      const bereich = unterseite ? bereiche.find(({ ziel }) => ziel.eintrag === unterseite.eintrag && ziel.stelle === unterseite.stelle) : offen;
      seite.append(this._esKopf(titel, bereich ? bereich.ort : "", !offen && !haus && !unterseite), koerper, this._esSpeicherleiste());
      const { signal } = this._aufbauAbbruch;
      seite.addEventListener("keydown", (ereignis) => {
        if (ereignis.key !== "Escape" || ereignis.defaultPrevented) return;
        ereignis.preventDefault();
        this._esZurueck();
      });
      window.addEventListener("beforeunload", (ereignis) => es.entwurf.size && ereignis.preventDefault(), { signal });
      if (es.eintraege ? es.alt : !es.lesefehler) this._esLesen();
      if (es.alt) {
        this._ewFortsetzen();
        this._esPruefenPlanen();
      }
      es.alt = false;
      if (!liste && schluessel && !unterseite) es.fokus = schluessel;
      return seite;
    }

    /** Nach dem Einsetzen: Der Fokus folgt der Bedienung, sonst ginge er beim Neuaufbau verloren. */
    _einstellungenGezeigt(seite) {
      const es = this._es;
      if (es.eintraege) this._neuBeobachten(seite);
      const { fokus, getippt } = es;
      if (!fokus || (fokus !== "kopf" && !es.eintraege)) return;
      Object.assign(es, { fokus: null, getippt: null });
      const ziel = [...seite.querySelectorAll("[data-feld]")].find((element) => element.dataset.feld === fokus);
      if (!ziel) return;
      if (getippt && getippt !== ziel.value) {
        ziel.value = getippt;
        // Ein gesetzter Text meldet beim Verlassen kein `change`; ohne das bliebe er nur stehen.
        ziel.addEventListener("blur", () => ziel.dispatchEvent(new Event("change")), { once: true });
      }
      const sprung = ziel.classList.contains("es-karte");
      ziel.focus({ preventScroll: !sprung });
      if (sprung && ziel.scrollIntoView) ziel.scrollIntoView({ block: "start" });
      // Zurück von der Unterseite auf die lange Seite: Die Zeile steht wieder im Bild.
      else if (ziel.classList.contains("es-einzelwerte") && ziel.scrollIntoView) ziel.scrollIntoView({ block: "center" });
    }

    _esKopf(name, ort, umschaltbar) {
      const leiste = knoten("div", "leiste");
      const kopf = knoten("div", "es-kopf");
      const zurueck = knoten("button", "menue-taste");
      zurueck.type = "button";
      zurueck.title = this._t("Zurück");
      zurueck.setAttribute("aria-label", this._t("Zurück"));
      zurueck.appendChild(this._symbolKnoten("mdi:arrow-left"));
      zurueck.addEventListener("click", () => this._esZurueck());
      const titel = knoten("div", "es-titel");
      const h1 = roh("h1", "", name);
      h1.setAttribute("tabindex", "-1");
      h1.dataset.feld = "kopf";
      titel.append(h1, ...(ort ? [roh("div", "unterzeile", ort)] : []));
      kopf.append(zurueck, titel, ...(umschaltbar ? [this._neuLesetaste(), this._esUmschalter()] : []));
      leiste.appendChild(kopf);
      return leiste;
    }

    _esUmschalter() {
      const gruppe = knoten("div", "automatik-segment es-ansicht");
      gruppe.setAttribute("role", "group");
      gruppe.setAttribute("aria-label", this._t("Ansicht"));
      EINSTELLUNGSANSICHTEN.forEach(({ schluessel, titel, symbol }) => {
        const taste = document.createElement("button");
        taste.type = "button";
        taste.title = this._t(titel);
        taste.dataset.feld = `ansicht|${schluessel}`;
        taste.setAttribute("aria-label", this._t(titel));
        taste.setAttribute("aria-pressed", String(schluessel === this._esAnsicht()));
        taste.appendChild(this._symbolKnoten(symbol));
        taste.addEventListener("click", () => this._einstellungSetzen({ einstellungen_ansicht: schluessel }, "Die Darstellung konnte nicht gespeichert werden."));
        gruppe.appendChild(taste);
      });
      return gruppe;
    }

    /** Ein Streifen für etwas, das gerade läuft. */
    _esLaeuft(text) {
      const streifen = knoten("div", "es-streifen");
      streifen.setAttribute("role", "status");
      streifen.append(knoten("span", "es-dreher"), knoten("span", "", text));
      return streifen;
    }

    /** Ein Streifen für etwas, das nicht geladen werden konnte, mit der Taste für einen neuen Versuch. */
    _esFehlschlag(text, tun) {
      const streifen = knoten("div", "es-streifen");
      const nochmal = knoten("button", "dialog-taste", this._t("Erneut versuchen"));
      nochmal.type = "button";
      nochmal.addEventListener("click", tun);
      streifen.append(knoten("span", "", text), nochmal);
      return streifen;
    }

    /** Was gerade läuft oder fehlt: laden, neu laden, eine Steuerung ohne Antwort. */
    _esHinweise() {
      const es = this._es;
      if (es.wartetBis) return [this._esLaeuft(this._t(FOLGE[es.wartetFolge]))];
      if (es.lesefehler) {
        const nochmal = () => {
          es.lesefehler = false;
          this._esNeuZeichnen();
          this._esLesen();
        };
        return [this._esFehlschlag(this._t("Die Einstellungen konnten nicht geladen werden."), nochmal)];
      }
      if (!es.eintraege) return [this._esLaeuft(this._t("Einstellungen werden geladen …"))];
      return this._esSteuerungen().flatMap((steuerung) => {
        const { name, zustand } = steuerung;
        if (zustand === "liest_ein") return [this._esLaeuft(this._tRoh("{name} wird eingelesen.", { name }))];
        // Die Bridge nennt eine Störung, bevor die Abfrage der Werte sie bemerkt.
        if (steuerung.lon_bridge) return [this._lonStreifen(steuerung)];
        if (zustand !== "nicht_verbunden") return [];
        return [knoten("div", "es-streifen", this._tRoh("{name} antwortet nicht.", { name }))];
      });
    }

    /** Die Liste als Blöcke aus Titel und Karte: Mehrere Steuerungen stehen als je eine Zeile zusammen, ihre Bereiche eine Ebene tiefer. */
    _esListe(gruppen) {
      let karte = null;
      return gruppen.flatMap((gruppe) => {
        const { steuerung, name, bereiche, hinzufuegen } = gruppe;
        const dazu = hinzufuegen ? [this._esHinzufuegenzeile(hinzufuegen)] : [];
        if (!steuerung) return [[...this._esGruppenkopf(gruppe), this._esListenkarte([...bereiche.map((bereich) => this._esBereichszeile(bereich)), ...dazu])]];
        const felder = bereiche.flatMap((bereich) => bereich.felder);
        const zeile = this._esListenzeile(steuerung.ziel, roh("span", "", name), this._t(ZUSTAND[steuerung.zustand] || steuerung.zustand), felder);
        if (steuerung.ziel.stelle) {
          karte.append(zeile, ...dazu);
          return [];
        }
        karte = this._esListenkarte([zeile, ...dazu]);
        return [[...this._esGruppenkopf({ ...gruppe, name: this._t("Steuerungen"), uebersetzt: true }), karte]];
      });
    }

    /** Alles auf einer Seite: Jede Gruppe hat eigene Spalten unter ihrem Titel; ohne Titel gehört sie zur vorigen. */
    _esAlles(gruppen, ziel) {
      const abschnitte = [];
      gruppen.forEach((gruppe) => {
        const kopf = this._esGruppenkopf(gruppe);
        if (kopf.length || !abschnitte.length) abschnitte.push({ kopf, bloecke: [] });
        const { bloecke } = abschnitte.at(-1);
        bloecke.push(...gruppe.bereiche.map((bereich) => [this._esKarte(bereich, true, ziel)]));
        if (gruppe.hinzufuegen) bloecke.at(-1).push(this._esListenkarte([this._esHinzufuegenzeile(gruppe.hinzufuegen)]));
      });
      if (!abschnitte.length) return this._esAbschluss().flat();
      abschnitte.at(-1).bloecke.push(...this._esAbschluss());
      return abschnitte.flatMap(({ kopf, bloecke }) => [...kopf, ...spalten(bloecke)]);
    }

    _esGruppenkopf({ kopf, name, uebersetzt }) {
      const teile = [];
      if (kopf) teile.push(roh("h2", "es-eintrag", kopf));
      if (name) teile.push((uebersetzt ? knoten : roh)("h2", "es-gruppentitel", name));
      return teile;
    }

    _esListenkarte(zeilen) {
      const karte = knoten("div", "karte es-liste");
      karte.append(...zeilen);
      return karte;
    }

    _esBereichszeile({ ziel, bereich, felder, kurz }) {
      return this._esListenzeile(ziel, knoten("span", "", this._t(TITEL[bereich])), kurz, felder);
    }

    _esListenzeile(ziel, titel, kurz, felder) {
      const zeile = knoten("button", "es-listenzeile");
      zeile.type = "button";
      zeile.dataset.feld = this._esZielSchluessel(ziel);
      const name = knoten("span", "es-name");
      name.append(this._esBereichspunkt(felder), titel, this._neuBereichspunkt(felder));
      zeile.append(name, roh("span", "es-kurz", kurz), this._symbolKnoten("mdi:chevron-right"));
      zeile.addEventListener("click", () => this._esBlaettern(ziel));
      return zeile;
    }

    _esBereichspunkt(felder) {
      const punkt = this._esPunkt();
      this._esBinden(() => (punkt.hidden = !felder.some(({ zugriff }) => zugriff.geaendert() || zugriff.fehler())));
      return punkt;
    }

    /** Ein Bereich als Karte. Mit Titel steht er auf der einen Seite, „Erweitert“ dort zugeklappt. */
    _esKarte(eintrag, mitTitel, sprung = null) {
      const { ziel, bereich, felder } = eintrag;
      const schluessel = this._esZielSchluessel(ziel);
      const klappt = mitTitel && bereich === ERWEITERT;
      const karte = knoten(klappt ? "details" : "section", klappt ? "karte klappkarte es-karte" : "karte es-karte");
      if (mitTitel) {
        const titel = document.createElement("h3");
        titel.append(this._esBereichspunkt(felder), knoten("span", "", this._t(TITEL[bereich])), this._neuBereichspunkt(felder));
        const kopf = knoten(klappt ? "summary" : "div", "es-kartenkopf");
        kopf.append(titel, ...(klappt ? [this._symbolKnoten("mdi:chevron-down", "pfeil")] : []));
        karte.appendChild(kopf);
        karte.dataset.feld = schluessel;
        karte.setAttribute("tabindex", "-1");
        if (klappt) {
          if (sprung === schluessel) this._es.offen.add(schluessel);
          this._esAufklappen(karte, schluessel);
        }
      }
      karte.append(...this._esInhalt(eintrag));
      return karte;
    }

    // --- Speicherleiste ------------------------------------------------------

    _esAnzahlText() {
      const n = [...this._es.entwurf.values()].reduce((summe, offen) => summe + (offen.feld.art === EINZELWERTE ? Object.keys(this._ewWirksam(offen)).length : 1), 0);
      return n === 1 ? this._t("1 Änderung") : this._tMit("{n} Änderungen", { n });
    }

    _esFolgeText({ folge, anzahl, neuladen }) {
      if (folge === SOFORT && neuladen) return this._t(neuladen === GLEICH ? FOLGE.laedt_neu : T_NEUE_WERTE);
      if (folge !== ENTFERNT) return this._t(FOLGE[folge]);
      if (anzahl === 1) return this._t(T_ENTFERNT_EINE);
      return anzahl ? this._tMit(T_ENTFERNT_ZAHL, { n: anzahl }) : this._t(T_ENTFERNT);
    }

    /** Fehler an einzelnen Werten stehen im Wortlaut da, denn ihre Zeile ist meist nicht zu sehen. */
    _esFehlerText() {
      const { entwurf, fehler } = this._es;
      const einzeln = [...fehler].find(([schluessel]) => ((entwurf.get(schluessel) || {}).feld || {}).art === EINZELWERTE);
      return einzeln ? einzeln[1] : this._t("Eine Eingabe passt nicht.");
    }

    /** Was neue einzelne Werte am InfoWIN Touch kosten; an anderen Steuerungen leer. */
    _esKostenText() {
      const kosten = this._ewKosten();
      if (kosten === 1) return this._t("+1 Abfrage je Durchlauf");
      return kosten ? this._tMit("+{n} Abfragen je Durchlauf", { n: this._zahlText(kosten, Number.isInteger(kosten) ? 0 : kosten < 0.1 ? 2 : 1) }) : "";
    }

    /** Zahl der Änderungen, Folge und Tasten; ohne Änderung ist die Leiste nicht da. */
    _esSpeicherleiste() {
      const es = this._es;
      const fuss = knoten("div", "es-fuss");
      const leiste = knoten("div", "es-speicher");
      const text = knoten("div", "es-speichertext");
      text.setAttribute("role", "status");
      const anzahl = document.createElement("b");
      const folge = knoten("span");
      const kosten = knoten("span", "es-kosten");
      text.append(anzahl, folge, kosten);
      const tasten = knoten("div", "es-speichertasten");
      const taste = (klasse, titel, tun) => {
        const knopf = knoten("button", `dialog-taste ${klasse}`.trim(), this._t(titel));
        knopf.type = "button";
        knopf.addEventListener("click", tun);
        tasten.appendChild(knopf);
        return knopf;
      };
      const verwerfen = taste("", "Verwerfen", () => this._esVerwerfen());
      const speichern = taste("akzent", "Speichern", () => this._esSpeichern());
      leiste.append(text, tasten);
      fuss.appendChild(leiste);
      this._esBinden(() => {
        fuss.hidden = !es.entwurf.size;
        anzahl.textContent = es.entwurf.size ? this._esAnzahlText() : "";
        const fehler = es.fehler.size > 0;
        folge.textContent = es.speichert ? this._t("Wird gespeichert …") : fehler ? this._esFehlerText() : es.folge ? this._esFolgeText(es.folge) : "";
        folge.classList.toggle("gefahr", !es.speichert && (fehler || Boolean(es.folge && es.folge.folge === ENTFERNT)));
        kosten.textContent = this._esKostenText();
        verwerfen.disabled = es.speichert;
        speichern.disabled = es.speichert || fehler || Boolean(es.wartetBis);
      });
      return fuss;
    }
  };
