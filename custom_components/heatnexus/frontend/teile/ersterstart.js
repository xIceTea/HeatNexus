/**
 * Karte „Erster Start“ über der Übersicht: Umfang der Werte und Abruf, einmal nach dem Einlesen.
 * Mixin von `heatnexus-panel.js`. Felder, Auswahl und Speicherweg sind dieselben wie auf der Seite „Einstellungen“.
 */

import { SOFORT, SPEICHERN } from "./einstellungenspeichern.js";
import { knoten, roh } from "./einstellungsfelder.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const UMFANG = "umfang";
const ABRUF = "abruf";
// Am Abruf des Touch nennt der Server die Empfehlung schon im Namen.
const EMPFOHLEN = "alltag";
const AUTOMATISCH = "automatisch";
const STANDARD = "standard";
const INDIVIDUELL = "individuell";
const FRAGE = {
  [UMFANG]: t("Welche Werte brauchst du?"),
  [ABRUF]: t("Wie oft soll HeatNexus abfragen?"),
};
// Kürzer als eine Woche steht der Neustart zu oft an, länger als 60 Tage altern die Werte unnötig.
const TAGE_ZUR_WAHL = ["60", "30", "7"];
// Ab so vielen Steuerungen klappen die Fragen je Steuerung zu.
const OFFEN_BIS = 2;
const GESPEICHERT = {
  laedt_neu: t("Gespeichert. HeatNexus lädt neu."),
  liest_neu_ein: t("Gespeichert. HeatNexus liest die Anlage neu ein."),
};
const T_GESPEICHERT = t("Einstellungen gespeichert.");

export const ErsterStartMixin = (Basis) =>
  class extends Basis {
    /** Einträge, deren Fragen offen sind. */
    _ersterStartFaellig() {
      return ((this._neues && this._neues.eintraege) || []).filter((eintrag) => eintrag.erster_start === "offen");
    }

    /** Ob eine Karte noch auf das Ende des Einlesens wartet. */
    _ersterStartWartet() {
      return ((this._neues && this._neues.eintraege) || []).some((eintrag) => ["wartet", "liest_ein"].includes(eintrag.erster_start));
    }

    /** Ob das erste Einlesen einer Anlage gerade läuft. */
    _ersterStartLiest() {
      return ((this._neues && this._neues.eintraege) || []).some((eintrag) => eintrag.erster_start === "liest_ein");
    }

    /** Ob diese Anlage gerade zum ersten Mal eingelesen wird; was fehlt, ist dann noch keine gute Nachricht. */
    _liestErstmals(anlage) {
      return Boolean(anlage && anlage.liest_ein) && this._ersterStartLiest();
    }

    /** Je Eintrag eine Karte in voller Breite, davor die Zeile zum laufenden Einlesen; beim Anordnen und in den anderen Reitern keine. */
    _ersterStartKarten() {
      if (this._reiter !== "uebersicht" || this._anordnen || !this._abrufDarf()) return [];
      this._esBindungen = [];
      const karten = this._ersterStartFaellig().map((eintrag) => this._ersterStartKarte(eintrag));
      return this._ersterStartLiest() ? [this._ersterStartLadezeile(), ...karten] : karten;
    }

    _ersterStartLadezeile() {
      const zeile = knoten("div", "es-streifen erster-start-laedt");
      zeile.append(knoten("span", "es-dreher"), knoten("span", "", this._t("HeatNexus liest die Anlage ein. Das dauert meist bis zu zwei Minuten, bei älteren Steuerungen auch länger.")));
      zeile.setAttribute("role", "status");
      const stand = zeile.appendChild(knoten("b", "es-stand"));
      this._bindungen.push(() => {
        const { einlesen } = ((this._neues && this._neues.eintraege) || []).find((eintrag) => eintrag.erster_start === "liest_ein") || {};
        stand.textContent = einlesen ? this._tMit("Gerät {n} von {gesamt}", einlesen) : "";
      });
      return zeile;
    }

    _ersterStartKarte(eintrag) {
      const karte = this._karte("Erster Start");
      karte.classList.add("erster-start");
      if (this._neues.eintraege.length > 1) karte.appendChild(roh("div", "es-unter", eintrag.titel));
      const mehrere = eintrag.steuerungen.length > 1;
      eintrag.steuerungen.forEach((steuerung) => karte.appendChild(this._ersterStartBlock(eintrag, steuerung, mehrere)));
      const tasten = knoten("div", "es-speichertasten");
      const taste = (klasse, titel, uebernehmen) => {
        const knopf = knoten("button", `dialog-taste ${klasse}`.trim(), this._t(titel));
        knopf.type = "button";
        knopf.disabled = Boolean(this._ersterStartSpeichert);
        knopf.addEventListener("click", () => this._ersterStartAbschliessen(eintrag, uebernehmen, tasten));
        tasten.appendChild(knopf);
      };
      taste("", t("Später"), false);
      taste("akzent", t("Übernehmen"), true);
      karte.appendChild(tasten);
      return karte;
    }

    /** Die Fragen einer Steuerung; ab drei Steuerungen zugeklappt mit der Wahl im Kopf. */
    _ersterStartBlock(eintrag, steuerung, mehrere) {
      const klappt = eintrag.steuerungen.length > OFFEN_BIS;
      const block = knoten(klappt ? "details" : "div", klappt ? "es-klappliste" : "erster-start-block");
      const fragen = this._ersterStartFelder(steuerung).map((feld) => ({ feld, zugriff: this._ersterStartZugriff(eintrag, steuerung, feld) }));
      if (klappt) {
        const kopf = document.createElement("summary");
        const text = knoten("span", "es-text");
        const wahl = roh("span", "es-unter");
        text.append(roh("span", "es-name", steuerung.name), wahl);
        kopf.append(text, this._symbolKnoten("mdi:chevron-down", "pfeil"));
        block.appendChild(kopf);
        this._ersterStartOffen = this._ersterStartOffen || new Set();
        const offen = this._ersterStartOffen;
        block.open = offen.has(steuerung.adresse);
        block.addEventListener("toggle", () => (block.open ? offen.add(steuerung.adresse) : offen.delete(steuerung.adresse)));
        this._esBinden(() => {
          wahl.textContent = fragen.map(({ feld, zugriff }) => (feld.auswahl.find(({ wert }) => wert === zugriff.wert()) || {}).name).join(" · ");
        });
      } else if (mehrere) block.appendChild(roh("h3", "erster-start-name", steuerung.name));
      const reihe = knoten("div", "erster-start-fragen");
      reihe.append(...fragen.map(({ feld, zugriff }) => this._esFeld(feld, zugriff)));
      block.appendChild(reihe);
      return block;
    }

    /** Umfang und Abruf, mit der Frage als Titel. */
    _ersterStartFelder({ felder }) {
      const je = Object.fromEntries(felder.map((feld) => [feld.kennung, feld]));
      const fragen = [];
      if (je[UMFANG]) fragen.push(je[UMFANG]);
      if (je[ABRUF] && je[ABRUF].stand) fragen.push(this._ersterStartAbruf(je[ABRUF]));
      return fragen.map((feld) => ({
        ...feld,
        name: this._t(FRAGE[feld.kennung]),
        auswahl: feld.auswahl.map((e) => (e.wert === EMPFOHLEN ? { ...e, name: this._tRoh("{name} (empfohlen)", { name: e.name }) } : e)),
      }));
    }

    /**
     * Die Empfehlung zuerst, am Touch die Laufzeiten zur Wahl, zuletzt der Standard; die gespeicherte Wahl bleibt immer dabei.
     * Für die Empfehlung steht genau eine Zeile: „Automatisch“ mit dem Namen seines Profils oder das fest gewählte Profil.
     */
    _ersterStartAbruf(feld) {
      const { automatisch } = feld.stand;
      const profil = feld.auswahl.find(({ wert }) => wert === automatisch);
      const empfehlung = feld.wert === automatisch ? automatisch : AUTOMATISCH;
      const mitTagen = feld.auswahl.some(({ tage }) => tage);
      const rang = ({ wert, tage }) => {
        if (wert === empfehlung) return -1;
        const stelle = wert === STANDARD ? -1 : TAGE_ZUR_WAHL.indexOf(tage);
        return stelle < 0 ? TAGE_ZUR_WAHL.length : stelle;
      };
      const zurWahl = ({ wert, tage }) => ![AUTOMATISCH, automatisch, INDIVIDUELL].includes(wert) && (wert === STANDARD || !mitTagen || TAGE_ZUR_WAHL.includes(tage));
      const benennen = (eintrag) => {
        if (eintrag.wert !== empfehlung || !profil) return eintrag;
        return { ...eintrag, name: mitTagen ? profil.name : this._tRoh("{name} (empfohlen)", { name: profil.name }) };
      };
      const auswahl = feld.auswahl
        .filter((eintrag) => [feld.wert, empfehlung].includes(eintrag.wert) || zurWahl(eintrag))
        .map(benennen)
        .sort((a, b) => rang(a) - rang(b));
      return { ...feld, auswahl };
    }

    /** Lesen und Ändern einer Antwort; gespeichert wird erst mit „Übernehmen“. */
    _ersterStartZugriff(eintrag, { adresse, felder }, feld) {
      this._ersterStartWahl = this._ersterStartWahl || new Map();
      const wahl = this._ersterStartWahl;
      const schluessel = [eintrag.entry_id, adresse, feld.kennung].join("|");
      return {
        schluessel,
        adresse,
        // Die Minuten von „Individuell“ stehen in Feldern, nach denen die Karte nicht fragt.
        nachbar: (kennung) => {
          const anderes = felder.find((f) => f.kennung === kennung);
          return anderes ? { feld: anderes, wert: anderes.wert } : {};
        },
        wert: () => (wahl.has(schluessel) ? wahl.get(schluessel) : feld.wert),
        geaendert: () => false,
        fehler: () => "",
        setzen: (wert) => {
          wahl.set(schluessel, wert);
          this._esBindungen.forEach((stellen) => stellen());
        },
      };
    }

    /** Nur geänderte Antworten gehen an den Server; ohne Änderung lädt nichts neu. */
    _ersterStartAenderungen(eintrag) {
      const steuerungen = {};
      eintrag.steuerungen.forEach((steuerung) =>
        this._ersterStartFelder(steuerung).forEach((feld) => {
          const wert = this._ersterStartZugriff(eintrag, steuerung, feld).wert();
          if (wert !== feld.wert) steuerungen[steuerung.adresse] = { ...steuerungen[steuerung.adresse], [feld.kennung]: wert };
        })
      );
      return steuerungen;
    }

    /** Beide Tasten schließen die Karte für immer; nur „Übernehmen“ speichert und gilt als gesehen. */
    async _ersterStartAbschliessen(eintrag, uebernehmen, tasten) {
      if (this._ersterStartSpeichert) return;
      const steuerungen = uebernehmen ? this._ersterStartAenderungen(eintrag) : {};
      this._ersterStartSpeichert = true;
      [...tasten.children].forEach((taste) => (taste.disabled = true));
      let antwort = null;
      try {
        antwort = await this._esSenden({ type: SPEICHERN, entry_id: eintrag.entry_id, steuerungen, erster_start_erledigt: true });
      } catch (err) {
        console.warn("HeatNexus: Erster Start konnte nicht gespeichert werden", err);
        this._melden("Die Einstellungen konnten nicht gespeichert werden.");
      }
      this._ersterStartSpeichert = false;
      if (this._abgebaut) return;
      if (antwort) {
        (this._neues.eintraege.find((e) => e.entry_id === eintrag.entry_id) || {}).erster_start = null;
        if (uebernehmen) this._neuGesehen(this._neueKennungen(this._neues.eintraege));
        if (Object.keys(steuerungen).length) this._melden(GESPEICHERT[antwort.folge] || T_GESPEICHERT);
        if (antwort.folge !== SOFORT) this._neuesNachLaden();
        this._tastaturFokus = `[aria-haspopup="menu"]`;
      }
      this._gebaut = false;
      this._zeichnenAnOrt();
    }
  };
