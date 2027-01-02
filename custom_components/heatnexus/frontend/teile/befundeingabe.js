/**
 * Eingaben der Auswertung: Pflegedatum und Erledigungen, Lieferungen und gezählter Vorrat.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Eingaben schreiben in HeatNexus
 * (Datums- und Zahlentitäten, Dienste der Auswertung). An den Kessel geht nur „Zähler zurücksetzen“, nach Bestätigung
 * und über die Taste der Integration.
 */

import { zahlHuelle } from "./zahlfeld.js";
import { heuteServer } from "./zeit.js";

// Titel und Fragen je Pflege; der Schlüssel kommt vom Server (`eingabe.pflege`).
const PFLEGE_TEXTE = {
  reinigung: { titel: "Reinigung eintragen", wann: "Wann wurde gereinigt?" },
  hauptreinigung: { titel: "Hauptreinigung eintragen", wann: "Wann war die Hauptreinigung?" },
  wartung: { titel: "Wartung eintragen", wann: "Wann war die Wartung?" },
  asche: { titel: "Ascheentleerung eintragen", wann: "Wann wurde die Asche entleert?" },
  jahresreinigung: { titel: "Jahresreinigung eintragen", wann: "Wann war die Jahresreinigung?" },
  verdampfer: { titel: "Reinigung des Verdampfers eintragen", wann: "Wann wurde der Verdampfer gereinigt?" },
};
const PFLEGE_SONST = { titel: "Pflege eintragen", wann: "Wann war die letzte Pflege?" };

function element(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Der Wert eines Zahlenfelds; ein leeres Feld ist `null`, Unlesbares `NaN`. */
function feldZahl(feld) {
  const text = String(feld.value ?? "").trim();
  // Unlesbares meldet der Browser als leeren Text; es ist kein geleertes Feld.
  if (text === "") return (feld.validity || {}).badInput ? NaN : null;
  return Number(text);
}

/** Eine Menge ab 0 aus einem Zahlenfeld; leer oder ungültig ist `null`. */
function feldMenge(feld) {
  const wert = feldZahl(feld);
  return wert !== null && Number.isFinite(wert) && wert >= 0 ? wert : null;
}

export const BefundEingabeMixin = (Basis) =>
  class extends Basis {
    /** Ob sich der Tag der letzten Pflege berichtigen lässt: am Messwert, und wo „Erledigt“ den Zähler am Kessel zurücksetzt. */
    _befundNachtragbar(b) {
      const e = b.eingabe;
      return Boolean(e && e.entity) && (!this._befundAktion(b) || this._zuruecksetzbar(e));
    }

    /** Der eingetragene Tag der letzten Pflege, sonst `null`. */
    _befundPflegetag(b) {
      const stand = b.eingabe && b.eingabe.art === "datum" && this._hass && this._hass.states[b.eingabe.entity];
      return stand && /^\d{4}-\d{2}-\d{2}$/.test(stand.state) ? stand.state : null;
    }

    /** Was sich an einem Kennwert tun lässt: Vorrat anpassen oder eine Pflege abhaken; ein reiner Messwert hat nichts. */
    _befundAktion(b) {
      const e = b.eingabe;
      if (!e || !e.entity) return null;
      // Ohne bekannten Vorrat gibt es nichts anzupassen; das Fenster öffnet mit der Lieferung.
      if (e.art === "vorrat") return { text: this._t(b.grund === "vorrat" ? "Lieferung eintragen" : "Anpassen"), tun: () => this._vorratAnpassen(e.entity, b) };
      if (!b.art.startsWith("pflege_")) return null;
      return { text: this._t("Erledigt"), tun: () => (this._zuruecksetzbar(e) ? this._zaehlerZuruecksetzen(b) : this._pflegeErledigt(b)) };
    }

    /** Ob die Taste der Steuerung da ist und sich drücken lässt. */
    _zuruecksetzbar(e) {
      const stand = e.zuruecksetzen && this._hass && this._hass.states[e.zuruecksetzen];
      return Boolean(stand) && stand.state !== "unavailable";
    }

    /** Der Kessel zählt selbst: nach Bestätigung genau ein Druck auf seine Taste. Den Tag trägt HeatNexus beim Sprung des Zählers ein. */
    _zaehlerZuruecksetzen(b) {
      const e = b.eingabe;
      this._befundFenster({
        titel: this._t("Zähler zurücksetzen?"),
        ja: this._t("Zurücksetzen"),
        art: "verwerfen",
        nachher: () => this._vorgangHolen(b),
        fehltext: this._t("Die Steuerung hat die Eingabe nicht angenommen."),
        modi: [{
          frage: () => "",
          zeile: [this._befundTitel(b), () => this._naechstePflege(b)],
          felder: [],
          lesen: () => (this._zuruecksetzbar(e) ? e.zuruecksetzen : null),
          speichern: async (entity) => {
            const wahl = entity.startsWith("select.");
            // Ältere Kessel führen statt der Taste eine Auswahl Nein/Ja; „Ja“ steht an zweiter Stelle.
            const daten = wahl ? { entity_id: entity, option: this._hass.states[entity].attributes.options[1] } : { entity_id: entity };
            await this._hass.callService(wahl ? "select" : "button", wahl ? "select_option" : "press", daten, undefined, false);
          },
        }],
      });
    }

    /** „in 61 Tagen“, sonst die Frist wie auf der Kachel. */
    _naechstePflege(b) {
      const tage = b.wert === null || b.wert === undefined ? 0 : Math.round(b.wert);
      if (tage > 0) return this._tMit(tage === 1 ? "in {n} Tag" : "in {n} Tagen", { n: tage });
      return this._befundLeer(b) ? this._befundGrundKurz(b) : this._befundFrist(b);
    }

    /** Eine Pflege abhaken; zählt HeatNexus die Laufzeit, lassen sich auch die Reststunden setzen. */
    _pflegeErledigt(b) {
      const e = b.eingabe;
      const a = b.angaben || {};
      const texte = PFLEGE_TEXTE[e.pflege] || PFLEGE_SONST;
      const heute = heuteServer(this._hass);
      const feld = this._befundTagfeld(heute);
      const zusatz = () => {
        if (e.rest) return this._t(this._zaehltNeu(a, feld.value, heute) ? "Der Zähler startet dann neu." : "Die Reststunden bleiben unverändert.");
        return a.rest_h !== undefined && a.rest_h !== null ? this._t("Bitte setze auch den Zähler am Kessel zurück.") : "";
      };
      const modi = [{
        name: this._t("Erledigt"),
        frage: zusatz,
        felder: [[this._t("Datum"), feld, ""]],
        lesen: () => (this._befundTagGueltig(feld.value) ? feld.value : null),
        // Heute drückt die Taste; ohne sie und an einem früheren Tag trägt das Datum die Erledigung ein.
        speichern: (tag) => tag === heute && e.erledigt
          ? this._hass.callService("button", "press", { entity_id: e.erledigt }, undefined, false)
          : this._hass.callService("date", "set_value", { entity_id: e.entity, date: tag }, undefined, false),
      }];
      if (e.rest) modi.push(this._restModus(e.rest));
      const ohneRest = Boolean(e.rest) && (a.rest_h === undefined || a.rest_h === null);
      this._befundFenster({ titel: this._t(texte.titel), modi, aktiv: ohneRest ? 1 : 0, ja: this._t("Eintragen"), nachher: () => this._vorgangFertig(b) });
    }

    /** Ob der Rest mit diesem Tag neu beginnt: nach der letzten Reinigung und soweit die Laufzeit seither gezählt ist. */
    _zaehltNeu(a, tag, heute) {
      return tag === heute || (tag > (a.zuletzt || "") && Boolean(a.verlauf_ab) && tag >= a.verlauf_ab);
    }

    /** Die Reststunden vom Gerät; eine Erledigung bucht das nicht. */
    _restModus(entity) {
      const feld = this._befundZahlfeld();
      const stand = this._hass && this._hass.states[entity];
      if (stand && Number.isFinite(Number(stand.state)) && stand.state !== "") feld.value = String(Number(stand.state));
      return {
        name: this._t("Reststunden"),
        frage: () => this._t("Wie viele Stunden sind es noch bis zur Reinigung?"),
        felder: [[this._t("Noch"), feld, "h"]],
        lesen: () => feldMenge(feld),
        speichern: (wert) => this._hass.callService("number", "set_value", { entity_id: entity, value: wert }, undefined, false),
      };
    }

    /** `eintrag` nennt Vorlesern, wozu eine Taste gehört, die je Zeile wiederkehrt. */
    _befundTaste(text, beiKlick, eintrag = "", klasse = "befund-sprung") {
      const taste = element("button", klasse, text);
      taste.type = "button";
      if (eintrag) taste.setAttribute("aria-label", `${text}: ${eintrag}`);
      taste.addEventListener("click", (ereignis) => {
        ereignis.stopPropagation();
        beiKlick();
      });
      return taste;
    }

    /** Einen weiteren Tag eintragen oder, auf der zweiten Seite, den zuletzt eingetragenen berichtigen. */
    _befundDatum(b) {
      const e = b.eingabe;
      const bisher = this._befundPflegetag(b);
      const wann = this._t((PFLEGE_TEXTE[e.pflege] || PFLEGE_SONST).wann);
      const modus = (name, frage, speichern) => {
        const feld = this._befundTagfeld(bisher);
        return {
          name: this._t(name),
          frage: () => frage,
          felder: [[this._t("Datum"), feld, ""]],
          lesen: () => (this._befundTagGueltig(feld.value) ? feld.value : null),
          speichern,
        };
      };
      // Abgas und Gütegrad vergleichen mit den Tagen nach der Reinigung.
      const frage = b.art.startsWith("pflege_") ? wann : `${wann} ${this._t("Die Tage danach dienen als Vergleich.")}`;
      const modi = [modus("Hinzufügen", frage, (datum) =>
        this._hass.callService("date", "set_value", { entity_id: e.entity, date: datum }, undefined, false)
      )];
      // Der Verdampfer führt nur den letzten Tag, keine Liste; dort ersetzt das Datum ihn selbst.
      if (bisher && e.pflege !== "verdampfer") {
        const ersetzt = this._tMit("Der neue Tag ersetzt den {datum}.", { datum: this._kalenderdatum(bisher) });
        modi.push(modus("Ändern", ersetzt, (datum) =>
          this._hass.callService("heatnexus", "pflege_erledigung_aendern", { tag: bisher, neuer_tag: datum }, { entity_id: e.entity }, false)
        ));
      }
      this._befundFenster({ titel: this._t("Datum nachtragen"), modi });
    }

    /** Der Vorrat im Lager: eine Lieferung dazu oder der Stand, der gerade im Lager liegt; `vergessen` fragt nach ihrem Tag. */
    _vorratAnpassen(entity, b, { vergessen = false } = {}) {
      this._befundFenster({ titel: this._t(b.grund === "vorrat" ? "Lieferung eintragen" : "Vorrat anpassen"), modi: [this._lieferModus(entity, b, vergessen), this._bestandModus(entity, b), this._verbrauchModus(entity, b)].filter(Boolean), nachher: () => this._vorgangFertig(b) });
    }

    _lieferModus(entity, b, vergessen = false) {
      const { einheit = "", bestand, lieferstand = {} } = b.angaben || {};
      const menge = this._befundZahlfeld();
      const rest = this._befundZahlfeld();
      const preis = this._befundZahlfeld();
      const notiz = this._befundTextfeld(80);
      const heute = heuteServer(this._hass);
      const liefertag = this._befundTagfeld(heute);
      // An einem späteren Tag zählte die vergessene Lieferung noch einmal zum Bestand des Sensors.
      if (vergessen) Object.assign(liefertag, { value: "", max: lieferstand.fest_bis || heute });
      this._restNurHeute(rest, liefertag, heute);
      // Säcke lassen sich nur in die Lagereinheit Tonne umrechnen; bei Raummeter fehlt das Gewicht.
      const saecke = einheit === "t" ? this._saeckeFelder() : null;
      const inSaecken = () => Boolean(saecke) && saecke.modus() === "saecke";
      const mengeJetzt = () => (inSaecken() ? saecke.menge() : feldZahl(menge));
      const gueltig = () => mengeJetzt() > 0 && !Number.isNaN(feldZahl(rest)) && liefertag.value !== "";
      // Der Sensor hat diese Lieferung schon gesehen; der Vorrat bleibt.
      const schonGesehen = () => Boolean(lieferstand.fest_bis) && liefertag.value <= lieferstand.fest_bis;
      // Vor „Min“ nachgetragen, geht nichts an die Steuerung.
      const vorMin = () => Boolean(lieferstand.min_bis) && liefertag.value <= lieferstand.min_bis;
      // Wie der Server: Die Lieferung kommt zum angegebenen Rest, sonst zum Vorrat davor.
      const gebucht = () => {
        // Den Messwert vor einem früheren Liefertag kennt nur der Server.
        if (!gueltig() || schonGesehen() || (lieferstand.davor !== undefined && liefertag.value !== heute)) return null;
        const gezaehlt = feldZahl(rest);
        const davor = gezaehlt ?? Math.max(Number(lieferstand.davor ?? bestand) || 0, 0);
        // Stieg der Messwert schon, kam der Wagen früher; die Menge ist dann enthalten.
        if (gezaehlt === null && mengeJetzt() <= 2 * (lieferstand.anstieg || 0)) return davor;
        return Math.min(davor + mengeJetzt(), lieferstand.hoechstens ?? (gezaehlt === null ? lieferstand.voll : null) ?? Infinity);
      };
      const vorratDanach = () => (gueltig() && schonGesehen() ? Number(bestand) || 0 : gebucht());
      return {
        name: this._t("Geliefert"),
        frage: () => "",
        felder: [
          [this._t("Menge"), menge, einheit, "menge"],
          ...(saecke ? saecke.felder : []),
          [this._t("Liefertag"), liefertag, ""],
        ],
        mehr: [
          [this._t("Rest vor der Lieferung"), rest, einheit],
          [this._t("Preis"), preis, this._mitWaehrung("€")],
          [this._t("Lieferant oder Hersteller"), notiz, ""],
        ],
        gruppenwahl: saecke ? saecke.kopf : null,
        gruppe: "menge",
        zusatz: this._warnlevelSatz(b, gebucht, () => gueltig() && !vorMin()),
        danach: () => this._vorratText(vorratDanach(), einheit),
        lesen: () => this._lieferungLesen({ menge: mengeJetzt(), rest, preis, notiz, liefertag, heute, saecke: inSaecken() ? saecke.anzahl : null }),
        speichern: (daten) => this._lieferungSpeichern(entity, daten),
      };
    }

    /** Die Angaben einer Lieferung für den Dienst; `null` bei unvollständiger oder ungültiger Eingabe. */
    _lieferungLesen({ menge, rest, preis, notiz, liefertag, heute, saecke }) {
      const r = feldZahl(rest);
      const p = feldZahl(preis);
      const text = String(notiz.value ?? "").trim();
      if (menge === null || !Number.isFinite(menge) || menge <= 0) return null;
      if (r !== null && (!Number.isFinite(r) || r < 0)) return null;
      if (p !== null && (!Number.isFinite(p) || p < 0)) return null;
      if (!this._befundTagGueltig(liefertag.value, liefertag.max)) return null;
      const daten = r === null ? { menge } : { menge, rest: r };
      // Die Anzahl der Säcke nennt später die Lieferliste.
      if (saecke) daten.saecke = feldZahl(saecke);
      if (p !== null) daten.preis = p;
      if (text) daten.notiz = text.slice(0, 80);
      // Ohne Angabe gilt heute; nur ein anderer Liefertag geht mit.
      if (liefertag.value !== heute) daten.tag = liefertag.value;
      return daten;
    }

    _bestandModus(entity, b) {
      const { einheit = "", bestand } = b.angaben || {};
      const vorrat = this._befundZahlfeld();
      const bekannt = bestand !== null && bestand !== undefined;
      const vorgabe = bekannt ? String(Math.round(Number(bestand) * 10) / 10) : "";
      vorrat.value = vorgabe;
      // Die Vorgabe ist gerundet; unverändert gespeichert bleibt der genaue Stand.
      const lesen = () => (bekannt && vorrat.value === vorgabe ? Number(bestand) : feldMenge(vorrat));
      return {
        name: this._t("Im Lager"),
        frage: () => "",
        felder: [[this._t("Vorrat"), vorrat, einheit]],
        danach: () => this._vorratText(lesen(), einheit),
        lesen,
        speichern: (wert) => this._hass.callService("number", "set_value", { entity_id: entity, value: wert }, undefined, false),
      };
    }

    /** Eine feste Korrektur der Verbrauchsberechnung in Prozent; der Vorrat rechnet damit seit der letzten Befüllung neu. */
    _verbrauchModus(entity, b) {
      const { einheit = "", anpassung, je_tag: jeTag } = b.angaben || {};
      if (!anpassung) return null;
      const prozent = this._befundZahlfeld();
      Object.assign(prozent, { min: "-50", max: "100", step: "5", value: String(anpassung.prozent) });
      const name = this._t("Korrektur");
      const lesen = () => {
        const wert = feldZahl(prozent);
        return Number.isInteger(wert) && wert >= Number(prozent.min) && wert <= Number(prozent.max) ? wert : null;
      };
      const verbrauch = () => {
        const wert = lesen();
        if (wert === null || !Number.isFinite(jeTag)) return null;
        const menge = (jeTag / (1 + anpassung.prozent / 100)) * (1 + wert / 100);
        // Ein Tag braucht wenige Kilogramm; in Tonnen stünden nur Nullen da.
        return einheit === "t" ? `${this._befundZahl(menge * 1000)}\u202fkg` : `${this._befundZahl(menge, 2)}\u202f${einheit}`;
      };
      return {
        name: this._t("Verbrauch"),
        frage: () => "",
        zeile: [this._t("Berechneter Verbrauch je Tag"), verbrauch],
        felder: [[name, zahlHuelle(prozent, { t: (text) => this._t(text), name, einheit: "%" }), ""]],
        danach: () => {
          const wert = lesen();
          return wert === null ? null : this._vorratText(Math.max(anpassung.gebucht - anpassung.verbraucht * (1 + wert / 100), 0), einheit);
        },
        lesen,
        speichern: (wert) => this._hass.callService("heatnexus", "brennstoff_verbrauch_anpassen", { prozent: wert }, { entity_id: entity }, false),
      };
    }

    _vorratText(menge, einheit) {
      if (menge === null) return null;
      if (einheit === "t" && menge > 0 && menge < 0.1) return `${this._festeZahl(menge * 1000, 0)}\u202fkg`;
      return `${this._festeZahl(menge, Number.isInteger(menge) ? 0 : 1)}${einheit ? `\u202f${einheit}` : ""}`;
    }

    /**
     * Wo die Steuerung ein Warnlevel Lagerraum führt, nennt ein Satz den Wert, der dorthin geht; ohne neuen
     * Vorrat fehlt er. `schreibt` sagt, ob auch ohne bekannten Wert geschrieben wird.
     */
    _warnlevelSatz(b, vorratDanach, schreibt = () => false) {
      const lagerraum = (b.angaben || {}).lagerraum;
      if (!lagerraum) return null;
      const satz = element("div", "befund-warnlevel");
      satz.aktualisieren = () => {
        const vorrat = vorratDanach();
        satz.hidden = vorrat === null && !schreibt();
        if (!satz.hidden) satz.textContent = this._warnlevelText(vorrat, lagerraum.hoechst);
      };
      return satz;
    }

    /** Die Sätze zum Warnlevel für einen Vorrat: auf 0,1 t gerundet, höchstens der Höchstwert; `null` ist unbekannt. */
    _warnlevelText(vorrat, hoechst) {
      const ziel = Math.round(vorrat * 10) / 10;
      const t = this._befundZahl(Math.min(ziel, hoechst));
      const wert = vorrat === null
        ? this._t("HeatNexus stellt das Warnlevel Lagerraum der Steuerung neu ein.")
        : ziel > hoechst
        ? this._tMit("HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf {t}\u202ft, den Höchstwert.", { t })
        : this._tMit("HeatNexus stellt das Warnlevel Lagerraum der Steuerung auf {t}\u202ft.", { t });
      // Die Steuerung nimmt jedes neue Warnlevel als Befüllung.
      return `${wert} ${this._t("Der Befüllgrad Lagerraum beginnt dann wieder bei 100\u202f%.")}`;
    }

    /**
     * Der Vorrat nach einer neuen Menge, gerechnet wie der Server: Die Änderung läuft über die Stände
     * davor der späteren Lieferungen (`danach`). `null`, wenn der Vorrat bleibt.
     */
    _vorratNachMenge(b, l, menge) {
      const raum = (b.angaben || {}).lagerraum || {};
      if (!Array.isArray(l.danach) || typeof raum.gebucht !== "number") return null;
      const rund = (x) => Math.round(x * 1000) / 1000;
      let aenderung = menge - (Number(l.menge) || 0);
      for (const davor of l.danach) aenderung = Math.max(davor + aenderung, 0) - Math.max(davor, 0);
      const gebucht = Math.max(rund(raum.gebucht + aenderung), 0);
      const verbraucht = Number(raum.verbraucht) || 0;
      const vorrat = Math.max(rund(gebucht - verbraucht), 0);
      // Verglichen wird die Rechnung; `bestand` kann der Messwert eines Sensors sein.
      return vorrat === Math.max(rund(raum.gebucht - verbraucht), 0) ? null : vorrat;
    }

    /** Im Dialog „Lieferung ändern“ der Satz zum Warnlevel; nur bei der letzten Befüllung und neuem Vorrat. */
    _warnlevelNachAenderung(b, l, menge, liefertag) {
      const { grenzen = [], min_bis: minBis = "" } = (b.angaben || {}).lieferstand || {};
      if (!l.zuletzt_eingetragen && !grenzen.length) return null;
      // Über einen Sensorstand hinweg bucht der Server neu, den Wert kennt nur er; vor dem letzten „Min“ bleibt der Vorrat.
      const neuGebucht = () => {
        const [alt, neu] = [l.tag, liefertag.value];
        return neu !== "" && (alt > minBis || neu > minBis) && grenzen.some((g) => (alt <= g) !== (neu <= g));
      };
      return this._warnlevelSatz(b, () => {
        const m = feldMenge(menge);
        return m && l.zuletzt_eingetragen && !neuGebucht() ? this._vorratNachMenge(b, l, m) : null;
      }, neuGebucht);
    }

    /** Ändern oder Löschen ist auch dann gespeichert, wenn nur das Warnlevel an der Steuerung scheitert. */
    async _korrekturSpeichern(dienst, daten, entity) {
      try {
        await this._hass.callService("heatnexus", dienst, daten, { entity_id: entity }, false);
      } catch (err) {
        if (!err || err.translation_key !== "warnlevel_nicht_geschrieben") throw err;
        this._melden(this._t("Die Änderung ist gespeichert. Das Warnlevel Lagerraum ließ sich nicht an die Steuerung schreiben."));
      }
    }

    /** Die Lieferung ist auch dann gespeichert, wenn nur das Warnlevel an der Steuerung scheitert. */
    async _lieferungSpeichern(entity, daten) {
      try {
        await this._hass.callService("heatnexus", "brennstoff_geliefert", daten, { entity_id: entity }, false);
      } catch (err) {
        if (!err || err.translation_key !== "warnlevel_nicht_geschrieben") throw err;
        this._melden(this._t("Die Lieferung ist gespeichert. Das Warnlevel Lagerraum ließ sich nicht an die Steuerung schreiben."));
      }
    }

    /** Der Rest ist der Stand beim Eintragen; an einem älteren Liefertag bleibt das Feld leer und gesperrt. */
    _restNurHeute(rest, liefertag, heute) {
      const pruefen = () => {
        rest.disabled = liefertag.value !== heute;
        if (rest.disabled) rest.value = "";
        rest.placeholder = rest.disabled ? this._t("nur am Liefertag") : "";
        rest.title = rest.placeholder;
      };
      pruefen();
      liefertag.addEventListener("change", pruefen);
      liefertag.addEventListener("input", pruefen);
    }

    /** Anzahl und Gewicht der Säcke mit Umschalter; `menge()` rechnet daraus Tonnen. */
    _saeckeFelder() {
      const anzahl = this._saeckeAnzahl();
      const gewicht = this._saeckeGewicht();
      const eigenes = this._befundZahlfeld();
      let modus = "menge";
      const kopf = (umschalten) => {
        const eigenesZeigen = () => {
          const zeile = eigenes.closest(".dialog-zahl-zeile");
          if (zeile) zeile.hidden = modus !== "saecke" || gewicht.value !== "frei";
        };
        gewicht.addEventListener("change", eigenesZeigen);
        const wechsel = (ziel) => {
          modus = ziel;
          umschalten(ziel);
          eigenesZeigen();
        };
        return this._umschalter([
          [this._t("Menge"), () => wechsel("menge")],
          [this._t("Säcke"), () => wechsel("saecke")],
        ]);
      };
      const menge = () => {
        const n = feldZahl(anzahl);
        const g = gewicht.value === "frei" ? feldZahl(eigenes) : Number(gewicht.value);
        if (n === null || !Number.isInteger(n) || n <= 0) return null;
        if (g === null || !Number.isFinite(g) || g <= 0) return null;
        return Number(((n * g) / 1000).toFixed(4));
      };
      const felder = [
        [this._t("Anzahl Säcke"), anzahl, "", "saecke"],
        [this._t("Sackgewicht"), gewicht, "", "saecke"],
        [this._t("Gewicht je Sack"), eigenes, "kg", "saecke_frei"],
      ];
      return { felder, kopf, menge, anzahl, modus: () => modus };
    }

    /** Menge, Preis und Notiz einer Lieferung ändern; `lieferung` ist ihre feste Kennung. */
    _lieferungBearbeiten(b, l, lieferung) {
      const entity = (b.eingabe || {}).entity;
      if (!entity) return;
      const einheit = (b.angaben || {}).einheit || "";
      const menge = this._befundZahlfeld();
      const preis = this._befundZahlfeld();
      const notiz = this._befundTextfeld(80);
      const liefertag = this._befundTagfeld(l.tag);
      // Ein Rest gehört zum Tag, an dem er eingetragen wurde; der Liefertag bleibt dann fest.
      liefertag.disabled = l.rest !== undefined && l.rest !== null;
      menge.value = l.menge === undefined || l.menge === null ? "" : String(l.menge);
      preis.value = l.preis === undefined || l.preis === null ? "" : String(l.preis);
      notiz.value = l.notiz || "";
      this._befundFenster({
        titel: this._t("Lieferung ändern"),
        modi: [{
          frage: () => this._t("Eine neue Menge ändert auch den Vorrat, außer er wurde danach neu eingetragen."),
          felder: [
            [this._t("Menge"), menge, einheit],
            [this._t("Preis"), preis, this._mitWaehrung("€")],
            [this._t("Lieferant oder Hersteller"), notiz, ""],
            [this._t("Liefertag"), liefertag, ""],
          ],
          zusatz: this._warnlevelNachAenderung(b, l, menge, liefertag),
          lesen: () => {
            const m = feldZahl(menge);
            const p = feldZahl(preis);
            if (m === null || !Number.isFinite(m) || m <= 0) return null;
            if (p !== null && (!Number.isFinite(p) || p < 0)) return null;
            if (!this._befundTagGueltig(liefertag.value)) return null;
            // Ein geleertes Preisfeld entfernt den Preis; deshalb geht er immer mit.
            const daten = { lieferung, menge: m, preis: p, notiz: String(notiz.value ?? "").trim().slice(0, 80) };
            if (liefertag.value !== l.tag) daten.tag = liefertag.value;
            return daten;
          },
          speichern: (daten) => this._korrekturSpeichern("brennstoff_lieferung_aendern", daten, entity),
        }],
      });
    }

    async _erledigungLoeschen(b, tag) {
      const entity = (b.eingabe || {}).entity;
      if (!entity) return;
      if (!(await this._bestaetigen(this._t("Eintrag löschen?"), this._kalenderdatum(tag), null, { ja: "Löschen", art: "verwerfen" }))) return;
      try {
        await this._hass.callService("heatnexus", "pflege_erledigung_loeschen", { tag }, { entity_id: entity }, false);
        this._befundNachSchreiben();
      } catch (err) {
        console.warn("HeatNexus: Erledigung nicht gelöscht", err);
        this._melden(this._t("Die Eingabe konnte nicht gespeichert werden."));
      }
    }

    async _lieferungLoeschen(b, lieferung, l = {}) {
      const entity = (b.eingabe || {}).entity;
      if (!entity) return;
      const min = l.gemessen === "min";
      const { gemessen } = b.angaben || {};
      const vorrat = gemessen && !gemessen.veraltet
        ? "Den Vorrat bestimmt weiter der Sensor am Lager."
        : "Der Vorrat sinkt um die gelieferte Menge, außer er wurde danach neu eingetragen.";
      const saetze = [this._t(min ? "HeatNexus rechnet Vorrat und Verbrauch dann ohne diese Meldung des Sensors." : vorrat)];
      // Wo die Steuerung ein Warnlevel führt, nennt die Rückfrage den neuen Wert; nur die zuletzt eingetragene Befüllung ändert ihn.
      const lagerraum = (b.angaben || {}).lagerraum;
      if (lagerraum && (min || typeof l.ohne === "number")) {
        saetze.push(l.zuletzt_eingetragen
          ? this._warnlevelText(l.ohne, lagerraum.hoechst)
          : this._t("Das Warnlevel Lagerraum der Steuerung bleibt unverändert."));
      }
      if (!(await this._bestaetigen(this._t(min ? "Eintrag löschen?" : "Lieferung löschen?"), saetze.join("\n\n"), null, { ja: "Löschen", art: "verwerfen" }))) return;
      try {
        await this._korrekturSpeichern("brennstoff_lieferung_loeschen", { lieferung }, entity);
        this._befundNachSchreiben();
      } catch (err) {
        console.warn("HeatNexus: Lieferung nicht gelöscht", err);
        this._melden(this._t("Die Eingabe konnte nicht gespeichert werden."));
      }
    }

    _befundZahlfeld() {
      const feld = element("input", "dialog-zahl");
      feld.type = "number";
      feld.min = "0";
      feld.step = "0.01";
      feld.inputMode = "decimal";
      return feld;
    }

    /** Ein Datumsfeld bis heute, vorbelegt mit `vorgabe`. */
    _befundTagfeld(vorgabe) {
      const feld = element("input", "dialog-zahl befund-datum befund-liefertag");
      feld.type = "date";
      feld.max = heuteServer(this._hass);
      feld.value = vorgabe || feld.max;
      return feld;
    }

    _befundTagGueltig(tag, hoechstens = heuteServer(this._hass)) {
      return /^\d{4}-\d{2}-\d{2}$/.test(tag) && tag <= hoechstens;
    }

    _befundTextfeld(max) {
      const feld = element("input", "dialog-zahl befund-text");
      feld.type = "text";
      feld.maxLength = max;
      return feld;
    }

    _saeckeAnzahl() {
      const feld = element("input", "dialog-zahl befund-saecke-anzahl");
      feld.type = "number";
      feld.min = "1";
      feld.step = "1";
      feld.inputMode = "numeric";
      return feld;
    }

    /** Auswahl des Sackgewichts: zwei übliche Größen und ein eigener Wert. */
    _saeckeGewicht() {
      const feld = element("select", "dialog-zahl befund-saecke-gewicht");
      [
        ["15", this._t("15 kg")],
        ["12.5", this._t("12,5 kg")],
        ["frei", this._t("Eigenes Gewicht")],
      ].forEach(([wert, text]) => {
        const option = element("option", null, text);
        option.value = wert;
        feld.appendChild(option);
      });
      feld.value = "15";
      return feld;
    }

    /** Eine Reihe Umschalttasten; `aktiv` gilt, bis eine andere gedrückt wird. */
    _umschalter(tasten, aktiv = 0) {
      const leiste = element("div", "befund-umschalter");
      const knoepfe = tasten.map(([text, beiKlick], i) => {
        const taste = element("button", "befund-umschalt", text);
        taste.type = "button";
        taste.classList.toggle("aktiv", i === aktiv);
        taste.setAttribute("aria-pressed", String(i === aktiv));
        taste.addEventListener("click", () => {
          knoepfe.forEach((k) => {
            k.classList.toggle("aktiv", k === taste);
            k.setAttribute("aria-pressed", String(k === taste));
          });
          beiKlick();
        });
        return taste;
      });
      leiste.append(...knoepfe);
      return leiste;
    }

    /** Felder untereinander: Beschriftung, Feld, Einheit; Zeilen einer Gruppe lassen sich zusammen umschalten. */
    _befundFelder(felder) {
      const raster = element("div", "befund-felder");
      felder.forEach(([beschriftung, feld, einheit, gruppe]) => {
        // Ein `label` um „− Wert +“ gäbe den Tipp auf den Namen an die erste Taste weiter.
        const zeile = element(feld.className === "zahl-feld" ? "div" : "label", "dialog-zahl-zeile");
        if (gruppe) zeile.dataset.gruppe = gruppe;
        zeile.append(element("span", null, beschriftung), feld, element("span", null, this._t(einheit)));
        raster.appendChild(zeile);
      });
      return raster;
    }

    /** Eine Zeile mit Beschriftung links und Wert rechts, der mit jeder Eingabe neu rechnet. */
    _befundErgebnis(beschriftung, wert) {
      const zeile = element("div", "befund-danach");
      const zahl = element("b");
      zeile.append(element("span", null, beschriftung), zahl);
      zeile.aktualisieren = () => {
        zahl.textContent = wert() ?? "–";
      };
      return zeile;
    }

    /** Was ein Umschalter des Eingabefensters zeigt: Felder, weitere Angaben eingeklappt, das Ergebnis. */
    _befundModus(modus) {
      const teil = element("div", "befund-modus");
      const rechnend = [];
      let wahl = null;
      const raster = this._befundFelder(modus.felder);
      if (modus.zeile) {
        const zeile = this._befundErgebnis(...modus.zeile);
        zeile.classList.add("angabe");
        rechnend.push(zeile);
      }
      if (modus.felder.length) teil.appendChild(raster);
      if (modus.gruppe) {
        const umschalten = (gruppe) => raster.querySelectorAll(".dialog-zahl-zeile").forEach((zeile) => {
          zeile.hidden = Boolean(zeile.dataset.gruppe) && zeile.dataset.gruppe !== gruppe;
        });
        wahl = modus.gruppenwahl && modus.gruppenwahl(umschalten);
        umschalten(modus.gruppe);
      }
      // „Menge“ oder „Säcke“ steht direkt über den Feldern, die es umschaltet.
      if (wahl) teil.insertBefore(wahl, raster);
      if (modus.mehr) {
        const klappe = element("details", "befund-mehr");
        const kopf = element("summary");
        kopf.append(this._symbolKnoten("mdi:chevron-down", "pfeil"), element("span", null, this._t("Weitere Angaben")));
        klappe.append(kopf, this._befundFelder(modus.mehr));
        teil.appendChild(klappe);
      }
      if (modus.danach) rechnend.push(this._befundErgebnis(this._t("Vorrat danach"), modus.danach));
      teil.append(...rechnend);
      if (modus.zusatz) teil.appendChild(modus.zusatz);
      return { ...modus, teil, rechnend: [...rechnend, modus.zusatz].filter(Boolean) };
    }

    /** Das erste sichtbare Feld ohne gültigen Wert samt Beschriftung; nur Felder unter „Weitere Angaben“ dürfen leer sein. */
    _befundFehlfeld({ felder, mehr = [] }) {
      const gueltig = (feld, leerErlaubt) => {
        if (feld.type === "date") return this._befundTagGueltig(feld.value, feld.max);
        if (feld.type !== "number") return true;
        const wert = feldZahl(feld);
        return wert === null ? leerErlaubt : Number.isFinite(wert) && wert >= 0;
      };
      const sichtbar = felder.filter(([, feld]) => !(feld.closest(".dialog-zahl-zeile") || {}).hidden);
      const falsch = sichtbar.find(([, feld]) => !gueltig(feld, false)) || mehr.find(([, feld]) => !gueltig(feld, true));
      // Bleibt keines übrig, steht dort eine 0 oder eine gebrochene Anzahl.
      return falsch || sichtbar.find(([, feld]) => feld.type === "number" && (feldZahl(feld) === 0 || feld.step === "1")) || sichtbar[0];
    }

    /**
     * Ein Eingabefenster. Je Eintrag in `modi`: `frage`, `felder`, `lesen` (Werte oder `null` bei ungültiger
     * Eingabe) und `speichern`; mehrere bekommen einen Umschalter. Danach folgt `nachher`, und die Auswertung lädt neu.
     */
    _befundFenster({ titel, modi, aktiv = 0, ja = this._t("Speichern"), art: tastenart = "akzent", nachher = null, fehltext = this._t("Die Eingabe konnte nicht gespeichert werden.") }) {
      const schleier = element("div", "schleier");
      const dialog = element("div", "dialog befund-form");
      const frage = element("div", "dialog-text");
      const teile = modi.map((modus) => this._befundModus(modus));
      let gewaehlt = teile[aktiv];
      const fehler = element("div", "befund-leise befund-fehler");
      fehler.setAttribute("role", "alert");
      fehler.hidden = true;
      const aktualisieren = () => {
        frage.textContent = gewaehlt.frage();
        frage.hidden = !frage.textContent;
        gewaehlt.rechnend.forEach((zeile) => zeile.aktualisieren());
      };
      const waehlen = (teil) => {
        gewaehlt = teil;
        teile.forEach((anderer) => (anderer.teil.hidden = anderer !== teil));
        fehler.hidden = true;
        aktualisieren();
      };
      dialog.appendChild(element("h3", "dialog-titel", titel));
      if (teile.length > 1) dialog.appendChild(this._umschalter(teile.map((teil) => [teil.name, () => waehlen(teil)]), aktiv));
      dialog.append(frage, ...teile.map(({ teil }) => teil));
      waehlen(gewaehlt);
      ["input", "change", "click"].forEach((art) => dialog.addEventListener(art, aktualisieren));
      // Wer etwas ändert oder umschaltet, bessert nach; die Meldung kommt erst beim nächsten Speichern wieder.
      ["input", "change"].forEach((art) => dialog.addEventListener(art, () => (fehler.hidden = true)));
      dialog.querySelectorAll(".befund-umschalt").forEach((taste) => taste.addEventListener("click", () => (fehler.hidden = true)));
      const leiste = element("div", "dialog-leiste");
      const abbrechen = element("button", "dialog-taste", this._t("Abbrechen"));
      const sichern = element("button", `dialog-taste ${tastenart}`, ja);
      abbrechen.type = sichern.type = "button";
      leiste.append(abbrechen, sichern);
      dialog.append(fehler, leiste);
      schleier.appendChild(dialog);
      const erstes = gewaehlt.felder[0];
      const zu = this._dialogOeffnen(schleier, { fokus: erstes ? erstes[1] : abbrechen });
      abbrechen.addEventListener("click", zu);
      // Ein Doppelklick löst zweimal aus, bevor das Fenster zu ist; geschrieben wird einmal.
      let gesendet = false;
      sichern.addEventListener("click", async () => {
        if (gesendet) return;
        const werte = gewaehlt.lesen();
        if (werte === null) {
          const falsch = erstes ? this._befundFehlfeld(gewaehlt) : null;
          fehler.textContent = falsch ? this._tMit("„{feld}“ fehlt oder ist ungültig.", { feld: falsch[0] }) : fehltext;
          fehler.hidden = false;
          const klappe = gewaehlt.teil.querySelector(".befund-mehr");
          if (klappe && falsch && (gewaehlt.mehr || []).includes(falsch)) klappe.open = true;
          if (falsch) falsch[1].focus();
          return;
        }
        gesendet = sichern.disabled = true;
        // Ein langsamer Kessel antwortet erst nach Sekunden; so lange sagt die Taste, was geschieht.
        sichern.textContent = this._t("wird übertragen …");
        try {
          await gewaehlt.speichern(werte);
          zu();
          if (nachher) nachher();
          this._befundNachSchreiben();
        } catch (err) {
          console.warn("HeatNexus: Eingabe nicht gespeichert", err);
          gesendet = sichern.disabled = false;
          sichern.textContent = ja;
          this._melden(fehltext);
        }
      });
    }
  };
