/**
 * Eingaben der Auswertung: Pflegedatum und Erledigungen, Lieferungen und gezählter Vorrat.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Eingaben schreiben
 * nur in HeatNexus (Datums- und Zahlentitäten, Dienste der Auswertung), nie in die Anlage.
 */

import { heuteServer } from "./zeit.js";

// Wie die Pflege im Dialog heißt; der Schlüssel kommt vom Server (`eingabe.pflege`).
const PFLEGE_TITEL = {
  reinigung: "Reinigung",
  hauptreinigung: "Hauptreinigung",
  wartung: "Wartung",
  asche: "Asche entleeren",
  jahresreinigung: "Jahresreinigung",
  verdampfer: "Verdampferreinigung",
};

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

export const BefundEingabeMixin = (Basis) =>
  class extends Basis {
    /** Die Tasten unter einer Karte oder Zeile; ohne Eingabe nichts. */
    _befundEingabe(b) {
      const e = b.eingabe;
      if (!e || !e.entity) return null;
      const leiste = element("div", "befund-eingabe");
      if (e.art === "vorrat") {
        leiste.append(
          this._befundTaste(this._t("Lieferung eintragen"), () => this._befundBefuellung(e.entity, b)),
          this._befundTaste(this._t("Vorrat zählen"), () => this._befundBestand(e.entity, b))
        );
        return leiste;
      }
      const stand = this._hass && this._hass.states[e.entity];
      const zuletzt = stand && /^\d{4}-\d{2}-\d{2}$/.test(stand.state) ? stand.state : null;
      // Das bisherige Datum zeigt die Karte selbst; die Taste bringt es nur als Vorgabe mit.
      leiste.appendChild(this._befundTaste(this._t("Datum nachtragen"), () => this._befundDatum(e, zuletzt, b.art)));
      if (e.rest) leiste.appendChild(this._befundTaste(this._t("Rest eintragen"), () => this._befundRest(e.rest)));
      if (e.erledigt) leiste.appendChild(this._befundTaste(this._t(e.pflege === "verdampfer" ? "Verdampfer gereinigt" : "Reinigung erledigt"), () => this._befundErledigtDruecken(e.erledigt, b)));
      return leiste;
    }

    /** Die Betriebsstunden bis zur Reinigung, wie sie das Gerät zeigt; eine Erledigung bucht das nicht. */
    _befundRest(entity) {
      const feld = this._befundZahlfeld();
      const stand = this._hass && this._hass.states[entity];
      if (stand && Number.isFinite(Number(stand.state)) && stand.state !== "") feld.value = String(Number(stand.state));
      this._befundFenster(
        this._t("Rest eintragen"),
        this._t("Die Betriebsstunden bis zur nächsten Reinigung, wie sie das Gerät zeigt. Eine Reinigung wird dabei nicht eingetragen."),
        [[this._t("Rest"), feld, "h"]],
        () => {
          const wert = feldZahl(feld);
          return wert !== null && Number.isFinite(wert) && wert >= 0 ? wert : null;
        },
        (wert) => this._hass.callService("number", "set_value", { entity_id: entity, value: wert }, undefined, false)
      );
    }

    /** „Reinigung erledigt“ nach Rückfrage: heute als erledigt, ein gezählter Rest steht wieder auf dem Intervall. */
    async _befundErledigtDruecken(entity, b) {
      const intervall = (b.angaben || {}).intervall_h;
      const verdampfer = (b.eingabe || {}).pflege === "verdampfer";
      const frage = verdampfer
        ? this._t("Die Verdampferreinigung mit dem heutigen Tag eintragen? Der Vergleich des Gütegrads beginnt damit neu.")
        : intervall
        ? this._tMit("Die Reinigung heute als erledigt eintragen? Der Rest steht danach wieder auf {h}\u202fh.", { h: this._befundZahl(intervall) })
        : this._t("Die Reinigung heute als erledigt eintragen? Der Rest steht danach wieder auf dem Intervall.");
      if (!(await this._bestaetigen(this._t(verdampfer ? "Verdampfer gereinigt" : "Reinigung erledigt"), frage, null, { ja: "Eintragen" }))) return;
      try {
        await this._hass.callService("button", "press", { entity_id: entity }, undefined, false);
        this._befundLaden();
      } catch (err) {
        console.warn("HeatNexus: Reinigung nicht eingetragen", err);
        this._melden(this._t("Die Eingabe konnte nicht gespeichert werden."));
      }
    }

    /** `eintrag` nennt Vorlesern, wozu eine Taste gehört, die je Zeile wiederkehrt. */
    _befundTaste(text, beiKlick, eintrag = "") {
      const taste = element("button", "befund-sprung", text);
      taste.type = "button";
      if (eintrag) taste.setAttribute("aria-label", `${text}: ${eintrag}`);
      taste.addEventListener("click", (ereignis) => {
        ereignis.stopPropagation();
        beiKlick();
      });
      return taste;
    }

    _befundDatum(e, zuletzt, art) {
      const feld = element("input", "dialog-zahl befund-datum");
      feld.type = "date";
      feld.max = heuteServer(this._hass);
      feld.value = zuletzt || heuteServer(this._hass);
      this._befundFenster(
        this._t(PFLEGE_TITEL[e.pflege] || "Datum nachtragen"),
        art.startsWith("pflege_")
          ? this._t("Der Tag, an dem die Pflege zuletzt erledigt wurde.")
          : this._t("Der Tag, an dem die Reinigung zuletzt erledigt wurde. Die ersten Tage danach bilden den Bezug für den Vergleich."),
        [[this._t("Erledigt am"), feld, ""]],
        () => (/^\d{4}-\d{2}-\d{2}$/.test(feld.value) && feld.value <= heuteServer(this._hass) ? feld.value : null),
        (datum) => this._hass.callService("date", "set_value", { entity_id: e.entity, date: datum }, undefined, false)
      );
    }

    _befundBefuellung(entity, b) {
      const einheit = (b.angaben || {}).einheit || "";
      const menge = this._befundZahlfeld();
      const rest = this._befundZahlfeld();
      const preis = this._befundZahlfeld();
      const notiz = this._befundTextfeld(80);
      const heute = heuteServer(this._hass);
      const liefertag = this._befundTagfeld(heute);
      this._restNurHeute(rest, liefertag, heute);
      // Säcke lassen sich nur in die Lagereinheit Tonne umrechnen; bei Raummeter fehlt das Gewicht.
      const saecke = einheit === "t" ? this._saeckeFelder() : null;
      const mengeJetzt = () => (saecke && saecke.modus() === "saecke" ? saecke.menge() : feldZahl(menge));
      const warnlevel = this._warnlevelSatz(b, mengeJetzt, rest);
      this._befundFenster(
        this._t("Lieferung eintragen"),
        this._t("Eine Lieferung oder eine eigene Befüllung des Lagers. Mit dem Rest davor ergibt sich der tatsächliche Verbrauch. Ohne Rest gilt der gerechnete Vorrat. Einen Rest gibt es nur zu einer Lieferung von heute."),
        [
          [this._t("Menge"), menge, einheit, "menge"],
          ...(saecke ? saecke.felder : []),
          [this._t("Rest davor (optional)"), rest, einheit],
          [this._t("Preis (optional)"), preis, this._mitWaehrung("€")],
          [this._t("Lieferant oder Hersteller (optional)"), notiz, ""],
          [this._t("Liefertag"), liefertag, ""],
        ],
        () => {
          const inSaecken = saecke && saecke.modus() === "saecke";
          const m = mengeJetzt();
          const r = feldZahl(rest);
          const p = feldZahl(preis);
          const text = String(notiz.value ?? "").trim();
          if (m === null || !Number.isFinite(m) || m <= 0) return null;
          if (r !== null && (!Number.isFinite(r) || r < 0)) return null;
          if (p !== null && (!Number.isFinite(p) || p < 0)) return null;
          if (!this._befundTagGueltig(liefertag.value)) return null;
          const daten = r === null ? { menge: m } : { menge: m, rest: r };
          // Die Anzahl der Säcke nennt später die Lieferliste.
          if (inSaecken) daten.saecke = feldZahl(saecke.anzahl);
          if (p !== null) daten.preis = p;
          if (text) daten.notiz = text.slice(0, 80);
          // Ohne Angabe gilt heute; nur ein anderer Liefertag geht mit.
          if (liefertag.value !== heute) daten.tag = liefertag.value;
          return daten;
        },
        (daten) => this._lieferungSpeichern(entity, daten),
        saecke ? saecke.kopf : null,
        "menge",
        warnlevel
      );
    }

    /**
     * Wo die Steuerung ein Warnlevel Lagerraum führt, nennt ein Satz den Wert, der dorthin geht:
     * Rest (sonst der gerechnete Vorrat) plus Menge, auf 0,1 t gerundet, höchstens der Höchstwert.
     */
    _warnlevelSatz(b, mengeJetzt, rest) {
      const lagerraum = (b.angaben || {}).lagerraum;
      if (!lagerraum) return null;
      const satz = element("div", "befund-warnlevel");
      const vorrat = Math.max(Number((b.angaben || {}).bestand) || 0, 0);
      satz.aktualisieren = () => {
        const m = mengeJetzt();
        const r = feldZahl(rest);
        satz.hidden = m === null || !Number.isFinite(m) || m <= 0 || (r !== null && !Number.isFinite(r));
        if (satz.hidden) return;
        satz.textContent = this._warnlevelText((r === null ? vorrat : r) + m, lagerraum.hoechst);
      };
      satz.aktualisieren();
      return satz;
    }

    /** Die Sätze zum Warnlevel für einen Vorrat: auf 0,1 t gerundet, höchstens der Höchstwert. */
    _warnlevelText(vorrat, hoechst) {
      const ziel = Math.round(vorrat * 10) / 10;
      const t = this._befundZahl(Math.min(ziel, hoechst));
      const wert = ziel > hoechst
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
      const a = b.angaben || {};
      const raum = a.lagerraum || {};
      if (!Array.isArray(l.danach) || typeof raum.gebucht !== "number") return null;
      const rund = (x) => Math.round(x * 1000) / 1000;
      let aenderung = menge - (Number(l.menge) || 0);
      for (const davor of l.danach) aenderung = Math.max(davor + aenderung, 0) - Math.max(davor, 0);
      const gebucht = Math.max(rund(raum.gebucht + aenderung), 0);
      const vorrat = Math.max(rund(gebucht - (Number(raum.verbraucht) || 0)), 0);
      return vorrat === rund(Number(a.bestand) || 0) ? null : vorrat;
    }

    /** Im Dialog „Lieferung ändern“ der Satz zum Warnlevel; nur bei der letzten Befüllung und neuem Vorrat. */
    _warnlevelNachAenderung(b, l, menge) {
      const lagerraum = (b.angaben || {}).lagerraum;
      if (!lagerraum || !l.zuletzt_eingetragen) return null;
      const satz = element("div", "befund-warnlevel");
      satz.aktualisieren = () => {
        const m = feldZahl(menge);
        const vorrat = m === null || !Number.isFinite(m) || m <= 0 ? null : this._vorratNachMenge(b, l, m);
        satz.hidden = vorrat === null;
        if (!satz.hidden) satz.textContent = this._warnlevelText(vorrat, lagerraum.hoechst);
      };
      satz.aktualisieren();
      return satz;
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

    _befundBestand(entity, b) {
      const vorrat = this._befundZahlfeld();
      const bestand = (b.angaben || {}).bestand;
      if (bestand !== null && bestand !== undefined) vorrat.value = String(bestand);
      this._befundFenster(
        this._t("Vorrat zählen"),
        this._t("Der Vorrat, der jetzt im Lager liegt. Mit dem vorigen Stand ergibt sich der tatsächliche Verbrauch."),
        [[this._t("Vorrat"), vorrat, (b.angaben || {}).einheit || ""]],
        () => {
          const v = feldZahl(vorrat);
          return v !== null && Number.isFinite(v) && v >= 0 ? v : null;
        },
        (wert) => this._hass.callService("number", "set_value", { entity_id: entity, value: wert }, undefined, false)
      );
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
      this._befundFenster(
        this._t("Lieferung ändern"),
        this._t("Menge, Preis und Lieferant lassen sich korrigieren. Eine neue Menge ändert auch den Vorrat, sofern danach kein Rest eingetragen und kein Vorrat gezählt wurde."),
        [
          [this._t("Menge"), menge, einheit],
          [this._t("Preis (optional)"), preis, this._mitWaehrung("€")],
          [this._t("Lieferant oder Hersteller (optional)"), notiz, ""],
          [this._t("Liefertag"), liefertag, ""],
        ],
        () => {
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
        (daten) => this._korrekturSpeichern("brennstoff_lieferung_aendern", daten, entity),
        null,
        null,
        this._warnlevelNachAenderung(b, l, menge)
      );
    }

    async _erledigungLoeschen(b, tag) {
      const entity = (b.eingabe || {}).entity;
      if (!entity) return;
      const frage = this._t("Diesen Tag aus der Liste der Erledigungen löschen?");
      if (!(await this._bestaetigen(this._t("Erledigung löschen"), frage, null, { ja: "Löschen" }))) return;
      try {
        await this._hass.callService("heatnexus", "pflege_erledigung_loeschen", { tag }, { entity_id: entity }, false);
        this._befundLaden();
      } catch (err) {
        console.warn("HeatNexus: Erledigung nicht gelöscht", err);
        this._melden(this._t("Die Eingabe konnte nicht gespeichert werden."));
      }
    }

    async _lieferungLoeschen(b, lieferung, l = {}) {
      const entity = (b.eingabe || {}).entity;
      if (!entity) return;
      const saetze = [this._t("Diese Lieferung löschen? Der Vorrat sinkt um ihre Menge, sofern danach kein Rest eingetragen und kein Vorrat gezählt wurde.")];
      // Wo die Steuerung ein Warnlevel führt, nennt die Rückfrage den neuen Wert; nur die zuletzt eingetragene Befüllung ändert ihn.
      const lagerraum = (b.angaben || {}).lagerraum;
      if (lagerraum && typeof l.ohne === "number") {
        saetze.push(l.zuletzt_eingetragen
          ? this._warnlevelText(l.ohne, lagerraum.hoechst)
          : this._t("Das Warnlevel Lagerraum der Steuerung bleibt unverändert."));
      }
      if (!(await this._bestaetigen(this._t("Lieferung löschen"), saetze.join("\n\n"), null, { ja: "Löschen" }))) return;
      try {
        await this._korrekturSpeichern("brennstoff_lieferung_loeschen", { lieferung }, entity);
        this._befundLaden();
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

    _befundTagGueltig(tag) {
      return /^\d{4}-\d{2}-\d{2}$/.test(tag) && tag <= heuteServer(this._hass);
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

    /**
     * Ein Fenster mit Feldern; `lesen` gibt die Werte oder `null` bei ungültiger Eingabe,
     * `speichern` schreibt sie. Danach lädt die Auswertung neu.
     */
    _befundFenster(titel, text, felder, lesen, speichern, kopf = null, standardGruppe = null, zusatz = null) {
      const schleier = element("div", "schleier");
      const dialog = element("div", "dialog");
      dialog.append(element("h3", "dialog-titel", titel), element("div", "dialog-text", text));
      // Drei Spalten je Zeile – Beschriftung, Feld, Einheit –, damit die Felder bündig stehen.
      const raster = element("div", "befund-felder");
      felder.forEach(([beschriftung, feld, einheit, gruppe]) => {
        const zeile = element("label", "dialog-zahl-zeile");
        if (gruppe) zeile.dataset.gruppe = gruppe;
        zeile.append(element("span", null, beschriftung), feld, element("span", null, einheit));
        raster.appendChild(zeile);
      });
      // Ein Kopf schaltet zwischen Gruppen; Zeilen ohne Gruppe bleiben immer stehen.
      const umschalten = (gruppe) => {
        raster.querySelectorAll(".dialog-zahl-zeile").forEach((zeile) => {
          zeile.hidden = Boolean(zeile.dataset.gruppe) && zeile.dataset.gruppe !== gruppe;
        });
      };
      if (kopf) dialog.appendChild(kopf(umschalten));
      dialog.appendChild(raster);
      if (standardGruppe) umschalten(standardGruppe);
      const fehler = element("div", "befund-leise befund-fehler");
      fehler.hidden = true;
      const leiste = element("div", "dialog-leiste");
      // Ein Zusatz steht direkt über den Tasten und rechnet mit jeder Eingabe und jedem Umschalten neu.
      if (zusatz) {
        leiste.classList.add("mit-zusatz");
        leiste.appendChild(zusatz);
        ["input", "change", "click"].forEach((art) => dialog.addEventListener(art, () => zusatz.aktualisieren()));
      }
      const abbrechen = element("button", "dialog-taste", this._t("Abbrechen"));
      const sichern = element("button", "dialog-taste akzent", this._t("Speichern"));
      abbrechen.type = sichern.type = "button";
      leiste.append(abbrechen, sichern);
      dialog.append(fehler, leiste);
      schleier.appendChild(dialog);
      const zu = this._dialogOeffnen(schleier, { fokus: felder[0][1] });
      abbrechen.addEventListener("click", zu);
      sichern.addEventListener("click", async () => {
        const werte = lesen();
        if (werte === null) {
          fehler.textContent = this._t("Die Eingabe ist unvollständig oder ungültig.");
          fehler.hidden = false;
          return;
        }
        sichern.disabled = true;
        try {
          await speichern(werte);
          zu();
          this._befundLaden();
        } catch (err) {
          console.warn("HeatNexus: Eingabe nicht gespeichert", err);
          sichern.disabled = false;
          this._melden(this._t("Die Eingabe konnte nicht gespeichert werden."));
        }
      });
    }
  };
