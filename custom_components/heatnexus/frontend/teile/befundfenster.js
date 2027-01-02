/**
 * Fenster eines Kennwerts der Auswertung, für jeden Kennwert gleich aufgebaut: Zahl, ein Satz, ein Bild,
 * höchstens eine Haupttaste, darunter Zeilen. Eine Zeile öffnet etwas (›) oder klappt auf (⌄).
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

import { RAUMKLASSEN, raumanteile } from "./befundkachel.js";
import { heuteServer, monatText, zeitpunktText } from "./zeit.js";

// Preis und Kosten haben ein eigenes, breiteres Bild statt Zahl und Spur.
const GELD = ["strompreis", "heizkosten"];
// Raumnamen neben ihren Balken brauchen dieselbe Breite.
const BREIT = [...GELD, "raeume"];
// Je Lagereinheit, worin ein eigener Sensor messen darf; wie `EINHEITEN` in `befund/lagersensor.py`.
const SENSOREINHEITEN = { t: ["kg", "t"], Srm: ["Srm", "m³"], Rm: ["kg", "Rm"] };
const HALBJAHR_MS = 183 * 24 * 60 * 60 * 1000;

// Der kurze Satz unter der Zahl, wo der ausführliche der Hinweise zu lang ist.
const SATZ = {
  raeume: "der Heizstunden am Ziel oder darüber",
  vorlauf: "der Heizstunden mehr als 3\u202fK unter Soll",
  laufzeit: "je Start",
  kesseltemperatur: "in den letzten 28 Heiztagen",
  wp_starts: "in den letzten 14 Tagen",
  wp_volumenstrom: "in den letzten 14 Tagen",
  wp_eheizung: "in den letzten 14 Tagen",
};

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundFensterMixin = (Basis) =>
  class extends Basis {
    /** Das Fenster zu einer Kachel öffnen; es bleibt über einem Neuaufbau der Seite stehen. */
    _befundFensterOeffnen(stelle) {
      const schleier = knoten("div", "schleier hilfe-schleier");
      const dialog = knoten("div", `dialog befund-fenster hilfe-fenster${BREIT.includes(stelle.b.art) ? " breit" : ""}`);
      const kopf = knoten("div", "hilfe-fensterkopf");
      const titel = knoten("h3", "dialog-titel");
      const inhalt = knoten("div", "befund-detail");
      const schliessen = knoten("button", "hilfe-zu");
      schliessen.type = "button";
      schliessen.setAttribute("aria-label", this._t("Schließen"));
      schliessen.appendChild(this._symbolKnoten("mdi:close"));
      schliessen.addEventListener("click", () => this._befundFensterSchliessen());
      kopf.append(titel, schliessen);
      dialog.append(kopf, inhalt);
      schleier.appendChild(dialog);
      const offen = { dialog, titel, inhalt, anlageId: stelle.anlageId, kennung: this._befundKennung(stelle), ort: stelle.ort };
      this._befundFensterFuellen(offen, stelle);
      offen.zu = this._dialogOeffnen(schleier, {
        fokus: schliessen,
        beiAbbruch: () => {
          if (this._befundOffen === offen) this._befundOffen = null;
        },
      });
      this._befundOffen = offen;
    }

    _befundFensterSchliessen() {
      const offen = this._befundOffen;
      this._befundOffen = null;
      if (offen) offen.zu();
    }

    /** Nach dem Laden zeigt ein offenes Fenster den neuen Stand; fehlt sein Kennwert, schließt es. */
    _befundFensterNeu() {
      const offen = this._befundOffen;
      if (!offen) return;
      const stelle = this._befundStelle(offen.anlageId, offen.kennung);
      if (!stelle) {
        this._befundFensterSchliessen();
        return;
      }
      const oben = offen.dialog.scrollTop;
      this._befundFensterFuellen(offen, { ...stelle, ort: offen.ort });
      this._uebersetzen(offen.inhalt);
      offen.dialog.scrollTop = oben;
    }

    /** Einen Kennwert im geladenen Stand wiederfinden. */
    _befundStelle(anlageId, kennung) {
      const stand = (this._befund || {})[anlageId];
      for (const abschnitt of (stand && stand.abschnitte) || []) {
        const b = abschnitt.befunde.find((befund) => `${abschnitt.kennung}|${befund.art}` === kennung);
        if (b) return { abschnitt, b, anlageId };
      }
      return null;
    }

    _befundFensterFuellen(offen, stelle) {
      offen.titel.textContent = this._befundTitel(stelle.b);
      const klappen = () => [...offen.inhalt.querySelectorAll("details")];
      const bedienbar = () => [...offen.inhalt.querySelectorAll("button, summary, [tabindex]")];
      const stand = new Map(klappen().map((klappe) => [klappe.dataset.klappe, klappe.open]));
      const stelleFokus = bedienbar().indexOf(this.shadowRoot.activeElement);
      while (offen.inhalt.firstChild) offen.inhalt.firstChild.remove();
      offen.inhalt.append(...this._befundDetail(stelle));
      // Was aufgeklappt war, bleibt es; der Fokus bleibt an seiner Stelle.
      klappen().forEach((klappe) => (klappe.open = stand.get(klappe.dataset.klappe) ?? klappe.open));
      const fokus = stelleFokus < 0 ? null : bedienbar()[stelleFokus];
      if (fokus) fokus.focus({ preventScroll: true });
    }

    /** Alles unter dem Titel. */
    _befundDetail(stelle) {
      const b = stelle.b;
      const teile = [];
      if (stelle.ort) {
        const ort = knoten("div", "befund-leise befund-ort", stelle.ort);
        ort.dataset.roh = "";
        teile.push(ort);
      }
      if (GELD.includes(b.art)) teile.push(b.art === "strompreis" ? this._spInhalt(b) : this._hkInhalt(b));
      else teile.push(this._befundDetailkopf(b), this._befundEinBild(b), this._befundHaupttaste(b), this._befundZeilen(stelle));
      teile.push(this._befundFuss(stelle));
      return teile.filter(Boolean);
    }

    /** Große Zahl, darunter Zustandspunkt und ein kurzer Satz; ohne Ergebnis steht der Grund an ihrer Stelle. */
    _befundDetailkopf(b) {
      if (this._befundLeer(b)) {
        const ohne = knoten("div", "zp-ohne-fenster befund-ohne");
        ohne.appendChild(knoten("span", null, (b.angaben || {}).ereignis ? this._t("Noch kein Kaminkehrer-Einsatz.") : this._befundGrund(b)));
        ohne.append(...this._befundSensorhinweis(b));
        return ohne;
      }
      const kopf = knoten("div", "befund-wert");
      kopf.append(this._befundGrosseZahl(b, "zahl"), this._befundPunktsatz(b.status, this._befundSatz(b)), ...this._befundSensorhinweis(b));
      return kopf;
    }

    _befundPunktsatz(status, text) {
      const punkt = knoten("i", `befund-punkt st-${status}`);
      punkt.setAttribute("role", "img");
      punkt.setAttribute("aria-label", this._befundStandText(status));
      const satz = knoten("div", "bf-satz");
      satz.append(punkt, knoten("span", "neben", text));
      return satz;
    }

    /** Warum der eigene Sensor am Lager gerade nicht zählt; die fremde Einheit ist die Ursache und geht vor. */
    _befundSensorhinweis(b) {
      const { einheit, einheit_fremd: fremd, voll_fehlt: ohneVoll, gemessen } = b.angaben || {};
      if (fremd) {
        const [a, c] = SENSOREINHEITEN[einheit] || SENSOREINHEITEN.t;
        return [this._befundPunktsatz("hinweis", this._tMit("Einheit des Sensors passt nicht. Möglich sind %, {a} und {b}.", { a, b: c }))];
      }
      if (ohneVoll) return [this._befundPunktsatz("hinweis", this._t("Für einen Sensor in Prozent fehlt der volle Bestand. Trage ihn in den Einstellungen ein."))];
      return gemessen && gemessen.veraltet ? [this._befundPunktsatz("hinweis", this._t("Messwert veraltet, seitdem gerechnet"))] : [];
    }

    /** Wann der eigene Sensor am Lager zuletzt gemessen hat. */
    _befundGemessen(b) {
      const { gemessen } = b.angaben || {};
      return gemessen ? this._befundZeile(this._t("Gemessen"), { wert: zeitpunktText(gemessen.zeit, this._hass, new Date(), this._panelSprache()) }) : null;
    }

    /** Der Sensor meldete „Min“ ein zweites Mal, ohne dass eine Lieferung eingetragen ist. */
    _befundLieferungFehlt(b) {
      const { entity } = b.eingabe || {};
      if (!(b.angaben || {}).lieferung_fehlt || !entity) return null;
      return this._befundZeile(this._t("Lieferung nicht eingetragen?"), { wert: this._t("eintragen"), tun: () => this._vorratAnpassen(entity, b, { vergessen: true }) });
    }

    /** Der Satz unter der Zahl, kurz; Datum und Spanne stehen unter „Details“, die Zählweise in der Erklärung. */
    _befundSatz(b) {
      const a = b.angaben || {};
      if (a.ereignis) return this._t("letzter Einsatz");
      if (a.gereinigt_am) return this._t("zuletzt gereinigt");
      if (b.art === "brennstoff" && a.datum && !a.leer) return this._befundReichweite(a.datum);
      // Eine Frist ohne Datum nennt stattdessen, warum es fehlt.
      if (b.wert === null || b.wert === undefined) return this._befundGrund(b);
      const rest = Math.round(a.rest_h ?? NaN);
      if (b.art.startsWith("pflege_") && rest > 0) return this._tMit(rest === 1 ? "noch {h} Stunde" : "noch {h} Stunden", { h: this._befundZahl(rest) });
      if (b.art === "abgas" && a.ohne_reinigungsdatum) return this._t(b.wert < 0 ? "gegenüber den ersten Tagen" : "mehr als in den ersten Tagen");
      if (b.art === "laufzeit" && b.status === "hinweis" && a.anteil_kurz) {
        return this._tMit("{p}\u202f% der Läufe unter der Minimalen Laufzeit", { p: this._befundZahl(a.anteil_kurz * 100, 0) });
      }
      if (b.art === "kesseltemperatur" && a.kalt) return this._befundBeisatz(b);
      return SATZ[b.art] ? this._t(SATZ[b.art]) : this._befundBeisatz(b);
    }

    /** „reicht bis Mitte März“; ab einem halben Jahr mit Jahreszahl. */
    _befundReichweite(datum) {
      const tag = Number(datum.slice(8, 10));
      const fern = Date.parse(datum) - Date.parse(heuteServer(this._hass)) > HALBJAHR_MS;
      const monat = monatText(datum, this._hass, this._panelSprache(), fern);
      return this._tMit(tag <= 10 ? "reicht bis Anfang {monat}" : tag <= 20 ? "reicht bis Mitte {monat}" : "reicht bis Ende {monat}", { monat });
    }

    /** Ein Bild je Fenster: jeder Tag als Balken oder Punkt, sonst die Spur der Kachel mit ihrer Achse. */
    _befundEinBild(b) {
      const bild = b.art === "raeume" ? null : this._befundBildBenannt(b);
      if (bild) return bild;
      const spur = this._befundLeer(b) ? this._spurLaeufe(b) : this._befundSpur(b);
      if (!spur) return null;
      const rahmen = knoten("div", "befund-spur");
      rahmen.append(this._befundSpurKnoten(spur, { beschriftung: this._befundTitel(b) }), b.art === "raeume" ? this._befundRaumlegende(b) : this._befundAchse(spur));
      return rahmen;
    }

    /** Die Anteile der Räume unter ihrer Spur; was nicht vorkommt, fehlt. */
    _befundRaumlegende(b) {
      const anteile = raumanteile(b.angaben.je_raum);
      const legende = knoten("div", "befund-legende");
      RAUMKLASSEN.filter(([klasse]) => anteile[klasse] > 0).forEach(([klasse, text]) => {
        const eintrag = knoten("span");
        eintrag.append(knoten("i", klasse), `${this._t(text)} ${anteile[klasse]}\u202f%`);
        legende.appendChild(eintrag);
      });
      return legende;
    }

    /** Was der Kennwert von dir braucht: „Erledigt“, „Anpassen“ oder der Weg zur Automatik. */
    _befundHaupttaste(b) {
      const aktion = this._befundAktion(b);
      if (aktion) return this._vorgangAn(this._befundTaste(aktion.text, aktion.tun, "", "bf-haupt"), b);
      if (!this._befundLeer(b) || !["raeume", "automatik", "messung"].includes(b.grund)) return null;
      return this._befundTaste(this._t("Zur Automatik"), () => {
        this._befundFensterSchliessen();
        this._befundOeffneAutomatik();
      }, "", "bf-haupt");
    }

    /** Die erste Gruppe: Listen und Werte des Kennwerts, zuletzt „Details“. */
    _befundZeilen(stelle) {
      const b = stelle.b;
      const a = b.angaben || {};
      const laeufe = this._laufzeilen(b);
      const raeume = Object.keys((b.art === "raeume" && a.je_raum) || {});
      const stunden = raeume.length ? raumanteile(a.je_raum).stunden : 0;
      const hilft = this._befundWasHilft(b);
      const details = [this._befundTabelle(b), this._befundVorschau(b)].filter(Boolean);
      return this._befundReihe([
        this._befundErledigt(b),
        this._befundLetzterTag(b),
        this._befundGemessen(b),
        this._befundLieferungFehlt(b),
        this._befundLieferungen(b),
        this._befundPelletpreis(b),
        this._wartungBefuellgrad(stelle),
        laeufe.length ? this._befundKlappe("laeufe", this._t("Letzte Läufe"), String(laeufe.length), [this._befundLaeufe(b)]) : null,
        stunden ? this._befundZeile(this._t("Heizstunden"), { wert: this._tMit("{h}\u202fh", { h: this._befundZahl(stunden) }) }) : null,
        raeume.length > 1 ? this._befundKlappe("raeume", this._t("Räume"), String(raeume.length), [this._bildRaeume(a.je_raum)]) : null,
        hilft ? this._befundKlappe("hilft", this._t("Was hilft?"), "", [knoten("div", "befund-leise", hilft)]) : null,
        details.length ? this._befundKlappe("details", this._t("Details"), "", details) : null,
      ]);
    }

    /** Der Tag der letzten Pflege als Zeile, wo keine Liste ihn trägt; ein Tipp trägt ihn ein oder berichtigt ihn. */
    _befundLetzterTag(b) {
      const a = b.angaben || {};
      const pflege = b.art.startsWith("pflege_");
      if (pflege && ((a.erledigt || []).length || a.rest_kg !== undefined || a.gereinigt_am)) return null;
      const eigener = this._befundPflegetag(b);
      const tag = eigener || (pflege ? a.zuletzt : null);
      const tun = this._befundNachtragbar(b) ? () => this._befundDatum(b) : null;
      if (!tag && !tun) return null;
      return this._befundZeile(this._t(pflege ? "Zuletzt erledigt" : "Letzte Reinigung"), { wert: tag ? this._kalenderdatum(tag) : this._t("eintragen"), tun });
    }

    _befundWasHilft(b) {
      const a = b.angaben || {};
      if (b.art === "raeume" && a.zu_warm) {
        return this._t("Die Räume liegen meist mehr als 1\u202fK über dem Ziel. Der Heizkreis liefert mehr Wärme, als sie abnehmen. Laut Windhager-Anleitung hilft: Auslegungstemperatur oder Fußpunkt senken oder Behaglichkeit verringern.");
      }
      if (b.art !== "heizgrenze" || b.status !== "hinweis") return "";
      return a.ursache === "raumsoll"
        ? this._tMit("Der Heizkreis schaltet schon bei {aus}\u202f°C aus. Die Steuerung schaltet auch aus, sobald es außen 1\u202fK wärmer ist als der Raumtemperatur-Sollwert. Dieser Sollwert liegt unter TA Heizbetrieb.", { aus: this._befundZahl(a.aus) })
        : this._t("Der Heizkreis heizt bei anderen Außentemperaturen als eingestellt. Laut Windhager-Anleitung hilft: Fühlerwerte, Betriebswahl und eingestellte Heizgrenzen prüfen.");
    }

    /** Vergleichswerte, Quelle und Verlässlichkeit als Tabelle unter „Details“. */
    _befundTabelle(b) {
      const liste = knoten("div", "befund-vergleich");
      this._befundVergleichszeilen(b).forEach(([text, wert]) => liste.append(knoten("span", null, text), knoten("span", null, wert)));
      if (b.quelle) {
        const zustand = this._hass && this._hass.states[b.quelle];
        const quelle = knoten("span", "befund-quelle", (zustand && zustand.attributes.friendly_name) || this._t("Verlauf"));
        quelle.dataset.roh = "";
        liste.append(knoten("span", null, this._t("Quelle")), this._klickbar(quelle, b.quelle));
      }
      if (b.stufe && !this._befundLeer(b)) liste.append(knoten("span", null, this._t("Verlässlichkeit")), knoten("span", null, this._befundStufe(b.stufe)));
      return liste.children.length ? liste : null;
    }

    /** Die letzte Gruppe, in jedem Fenster gleich: Übersicht, Verlauf, Erklärung. */
    _befundFuss(stelle) {
      const b = stelle.b;
      const hilfe = this._befundHilfe(b);
      return this._befundReihe([
        this._imBlickTaste(stelle),
        b.entity ? this._befundZeile(this._t("Verlauf"), { entity: b.entity }) : null,
        hilfe ? this._befundZeile(this._t("Erklärung"), { tun: () => this._erklaeren(this._befundTitel(b), hilfe) }) : null,
      ]);
    }

    /** Zeilen in einer gemeinsamen Fläche; ohne Zeile nichts. */
    _befundReihe(zeilen) {
      const da = zeilen.filter(Boolean);
      if (!da.length) return null;
      const gruppe = knoten("div", "bf-gruppe");
      gruppe.append(...da);
      return gruppe;
    }

    /** Eine Zeile mit Name und Wert; mit `tun` oder `entity` ist sie eine Taste und trägt den Pfeil. */
    _befundZeile(text, { wert = "", tun = null, entity = null } = {}) {
      const taste = Boolean(tun || entity);
      const zeile = knoten(taste ? "button" : "div", "bf-zeile");
      zeile.append(knoten("span", null, text));
      if (wert) zeile.appendChild(knoten("b", null, wert));
      if (!taste) return zeile;
      zeile.type = "button";
      zeile.appendChild(this._symbolKnoten("mdi:chevron-right"));
      if (tun) zeile.addEventListener("click", tun);
      return entity ? this._klickbar(zeile, entity) : zeile;
    }

    /** Eine Zeile mit offenem Inhalt darunter, die sich zuklappen lässt; `kennung` hält ihren Stand über einen Neuaufbau. */
    _befundKlappe(kennung, text, wert, inhalt) {
      const klappe = knoten("details", "bf-klappe");
      klappe.dataset.klappe = kennung;
      klappe.open = true;
      const zeile = knoten("summary", "bf-zeile");
      zeile.append(knoten("span", null, text));
      if (wert) zeile.appendChild(knoten("b", null, wert));
      zeile.appendChild(this._symbolKnoten("mdi:chevron-down"));
      const innen = knoten("div", "bf-innen");
      innen.append(...inhalt);
      klappe.append(zeile, innen);
      return klappe;
    }
  };
