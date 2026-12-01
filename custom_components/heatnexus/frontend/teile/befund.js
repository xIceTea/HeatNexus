/**
 * Reiter „Auswertung“: gemessene Kennwerte je Anlage, ohne Empfehlung und ohne Bedienung der Anlage.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Zahlen rechnet der
 * Server (`befund/`), hier entstehen nur Text und Bild.
 */

import { zahl } from "./automatik.js";
import { kalenderdatumText } from "./zeit.js";

const NS = "http://www.w3.org/2000/svg";
// So alt darf der Stand werden, solange der Reiter offen ist; danach lädt er neu.
const BEFUND_TAKT_MS = 5 * 60 * 1000;

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** „2026-10-01“ wird „01.10.“ */
function kurzdatum(datum) {
  return `${datum.slice(8, 10)}.${datum.slice(5, 7)}.`;
}

/** Pfad eines Kreisbogens von `von` bis `bis` Grad, im Uhrzeigersinn ab zwölf Uhr. */
function bogen(cx, cy, r, von, bis) {
  const punkt = (grad) => {
    const w = ((grad - 90) * Math.PI) / 180;
    return `${(cx + r * Math.cos(w)).toFixed(2)} ${(cy + r * Math.sin(w)).toFixed(2)}`;
  };
  return `M${punkt(von)} A${r} ${r} 0 ${bis - von > 180 ? 1 : 0} 1 ${punkt(bis)}`;
}

function ikone(symbol) {
  const el = document.createElement("ha-icon");
  el.setAttribute("icon", symbol);
  return el;
}

function svg(tag, attribute = {}, text) {
  const el = document.createElementNS(NS, tag);
  Object.entries(attribute).forEach(([name, wert]) => el.setAttribute(name, String(wert)));
  if (text !== undefined) el.textContent = text;
  return el;
}

const TITEL = {
  waermespeicher: "Wärmespeicher des Hauses",
  heizgrenze: "Heizgrenze im Betrieb",
  raeume: "Räume erreichen ihr Ziel",
  naechte: "Übergangszeit nachts",
  vorlauf: "Vorlauf erreicht sein Soll",
  laufzeit: "Starts und Laufzeit",
  starts: "Starts mit Automatik",
  energie: "Energie je Heizgradtag",
  pflege_reinigung: "Reinigung",
  pflege_hauptreinigung: "Hauptreinigung",
  pflege_wartung: "Wartung",
  pflege_asche: "Asche entleeren",
  pflege_jahresreinigung: "Jahresreinigung",
  pflege_kaminkehrer: "Kaminkehrer",
  abgas: "Abgas über Kessel seit Reinigung",
  abgasverlust: "Mehrverlust Abgas",
  brennstoff: "Brennstoff im Lager",
  arbeitszahl: "Gütegrad der Wärmepumpe seit Reinigung",
};

const HILFE_ABGAS =
  "Verglichen wird die Abgastemperatur über der Kesseltemperatur im ruhigen Modulationsbetrieb, je Leistungsstufe. Bezug sind die ersten 14 Tage nach der letzten Hauptreinigung, beim LogWIN nach der Jahresreinigung. Belag am Wärmetauscher hebt den Wert. Laut Windhager kostet jeder Millimeter Aschebelag etwa 5 % Brennstoff. Mit O2-Signal rechnet die Karte den Mehrverlust nach Siegert. Die Raumluft kommt vom Fühler Heizraum aus den Optionen, sonst gelten 20 °C.";

const HILFE_BRENNSTOFF =
  "Der Vorrat ist der Stand der letzten Befüllung minus dem Verbrauch seither. Die BioWIN zählt ihren Pelletsverbrauch selbst, der LogWIN seine Anheizvorgänge. Sonst rechnet die Karte aus der erzeugten Wärme, dem Heizwert und 90 % Wirkungsgrad. Ein Rest bei einer Lieferung oder ein später gezählter Vorrat korrigiert die Rechnung. Heizwerte nach LWF-Merkblatt 12.";

const HILFE_WAERMEPUMPE =
  "Die Arbeitszahl hängt vor allem davon ab, wie weit die Wärmepumpe die Wärme von der Luft auf den Vorlauf heben muss. Die Karte rechnet diesen Einfluss mit der Carnot-Zahl heraus. Der Gütegrad ist die erzeugte Wärme geteilt durch die Wärme, die eine ideale Maschine mit demselben Strom liefern würde. Verglichen werden je 5-K-Band der Lufttemperatur die letzten 28 Tage mit den ersten Tagen nach der letzten Verdampferreinigung. Es zählen Tage mit mindestens 4 Stunden Heizbetrieb. Abtauen bleibt in der Arbeitszahl. Warmwasser zählt nicht mit, außer wenn die Wärmepumpe nur den gesamten Strom erfasst. Laut Windhager setzen Laub und Schmutz die Lamellen des Verdampfers zu. Ab 10 % weniger Gütegrad erscheint ein Hinweis.";

const HILFE_PFLEGE =
  "Die Steuerung zählt die Betriebsstunden bis zur nächsten Pflege herunter. Sobald ein Jahr Verlauf vorliegt, beruht das Datum auf den Betriebsstunden des Vorjahrs je Kalendertag. So fällt der Sommer heraus. Sonst beruht es auf der Abnahme der letzten 14 Tage. Ein Sprung des Zählers nach oben gilt als erledigte Pflege. Nach der Meldung „Wartung“ nennt Windhager drei Monate Frist. Ohne Zähler gilt das Intervall der Bedienungsanleitung.";

const HILFE_KAMINKEHRER =
  "Vermerkt wird jeder Tag, an dem die Betriebsart beim Abruf die Kaminkehrerfunktion zeigt. Einsätze aus der Zeit vor dieser Liste erscheinen nicht. Einen Termin gibt es dafür nicht.";

// So viele Einträge zeigt eine Liste offen; ältere stehen eingeklappt darunter.
const KURZLISTE = 5;

const HILFE = {
  waermespeicher:
    "Die Zahl ist die Zeitkonstante des Hauses nach DIN V 18599-2. In dieser Zeit verliert ein Raum ohne Heizung knapp zwei Drittel seines Abstands zur Außentemperatur. Je größer sie ist, desto länger hält das Haus die Wärme. Eine Einordnung wie leicht oder schwer erscheint erst mit belegter Skala.",
  heizgrenze:
    "Geprüft wird, ob der Heizkreis bei der eingestellten Heizgrenze (TA Heizbetrieb) heizt. Je Tag zählen das Mittel der Außentemperatur und ob der Heizkreis mindestens zwei Stunden geheizt hat. Weicht die gemessene Grenze um mehr als 2 K ab, begrenzt etwas anderes das Heizen, etwa Thermostate, ein leerer Puffer oder fremde Wärme.",
  raeume:
    "Gezählt werden Heizstunden ohne Eingriff. Thermostate drosseln, sobald ein Raum warm ist; eine zu hohe Heizkurve zeigt sich deshalb kaum. Sonne und Öfen sind nicht herausgerechnet. Laut Windhager-Anleitung hilft bei zu hoher oder zu niedriger Raumtemperatur: Auslegungstemperatur und/oder Fußpunkt korrigieren oder Behaglichkeit.",
  naechte:
    "In Nächten mit 5 bis 15 °C außen zählt der Raum am Ende der Absenkung gegen das Absenkziel. Laut Windhager-Anleitung hilft bei zu hoher oder zu niedriger Raumtemperatur nachts in der Übergangszeit: Heizgrenze Absenkbetrieb verringern bzw. erhöhen.",
  vorlauf:
    "Gezählt werden Heizstunden, in denen der Vorlauf mehr als 3 K unter seinem Soll bleibt. Mögliche Gründe: Puffer leer, Kessel nicht in Betrieb, Mischer am Anschlag, Wärme über eine Fernleitung.",
  laufzeit:
    "Die Zähler der Steuerung für Brennerstarts und Betriebsstunden. Verglichen wird nur mit dem Kessel selbst; für die Laufzeit je Start gibt es weder Norm noch Herstellerangabe.",
  starts:
    "Verglichen werden Brennerstarts je Gradtag an Heiztagen mit Eingriff der Automatik und an Heiztagen ohne. Als Eingriff zählen mindestens zwei Stunden Sonnentag, Heizpause, nur Warmwasser oder Abwesenheit. Ein Gradtag ist hier 20 °C minus Tagesmittel außen. Die Automatik greift eher an milden, sonnigen Tagen ein; der Wert zeigt deshalb einen Zusammenhang, keinen Beweis.",
  energie:
    "Erzeugte Wärme aus Kesselleistung und Nennleistung, ohne den Sockel an Tagen ohne Heizen. Die Gradtagzahl nach VDI 3807 rechnet das Wetter heraus; so lassen sich Jahre vergleichen. Sie zählt jeden Tag, dessen Mittel außen unter der Heizgrenze der Norm liegt, mit 20 °C minus Tagesmittel. Diese Grenze ist ein fester Rechenwert, in Deutschland 15 °C, in Österreich und der Schweiz 12 °C, und keine Einstellung der Anlage. Der Wert gilt für die ganze Anlage. Als Heiztag zählt auch ein Tag, an dem eine mitversorgte Anlage ohne eigenen Kessel geheizt hat.",
  pflege_reinigung: HILFE_PFLEGE,
  pflege_hauptreinigung: HILFE_PFLEGE,
  pflege_wartung: HILFE_PFLEGE,
  pflege_asche: HILFE_PFLEGE,
  pflege_jahresreinigung: HILFE_PFLEGE,
  pflege_kaminkehrer: HILFE_KAMINKEHRER,
  abgas: HILFE_ABGAS,
  abgasverlust: HILFE_ABGAS,
  brennstoff: HILFE_BRENNSTOFF,
  arbeitszahl: HILFE_WAERMEPUMPE,
};

const ABSCHNITT = { haus: "Haus", heizkreis: "Heizkreis", kessel: "Kessel", pflege: "Pflege", abgas: "Abgas", brennstoff: "Brennstoff", waermepumpe: "Wärmepumpe" };

// Kurzname je Befund für Aufzählungen in der Kopfkarte.
const KURZ = {
  waermespeicher: "Wärmespeicher",
  heizgrenze: "Heizgrenze",
  raeume: "Räume",
  naechte: "Nächte",
  vorlauf: "Vorlauf",
  laufzeit: "Laufzeit",
  starts: "Starts",
  energie: "Energie",
  pflege_reinigung: "Reinigung",
  pflege_hauptreinigung: "Hauptreinigung",
  pflege_wartung: "Wartung",
  pflege_asche: "Asche",
  pflege_jahresreinigung: "Jahresreinigung",
  pflege_kaminkehrer: "Kaminkehrer",
  abgas: "Abgas",
  abgasverlust: "Abgasverlust",
  brennstoff: "Brennstoff",
  arbeitszahl: "Gütegrad",
};

const SYMBOL = { unauffaellig: "mdi:check", hinweis: "mdi:exclamation" };

const MARKE = { unauffaellig: "unauffällig", hinweis: "Hinweis", sammelt: "sammelt", braucht_daten: "nicht eingerichtet" };

export const BefundMixin = (Basis) =>
  class extends Basis {
    _befundLaden() {
      if (this._befundLaeuft) return;
      this._befundLaeuft = this._hass
        .callWS({ type: "heatnexus/befund" })
        .then((daten) => {
          this._befund = (daten && daten.anlagen) || {};
          this._befundZeit = Date.now();
        })
        .catch((err) => {
          console.warn("HeatNexus: Befund konnte nicht geladen werden", err);
          this._befund = {};
        })
        .finally(() => {
          this._befundLaeuft = null;
          if (this._reiter === "befund") {
            this._gebaut = false;
            this._zeichnen();
          } else if (this._reiter === "automatik" && !this._automatikBearbeitet && !this.shadowRoot.querySelector(".schleier")) {
            this._automatikNeuZeichnen();
          }
        });
    }

    /** Ganze Zahlen ohne Nachkommastelle, sonst wie in der Automatik. */
    _befundZahl(wert, stellen = 1) {
      return this._dezimal(Number.isInteger(Number(wert)) ? zahl(wert, 0) : zahl(wert, stellen));
    }

    /** Unter „Alle“ ein gemeinsamer Stand über alle Anlagen, wie in der Automatik. */
    _befundAlle() {
      this._hilfe = (this._anlagen()[0] || {}).hilfe || {};
      return this._raster({ id: "alle" }, this._befundReiter(null), "Für keine Anlage liegt eine Auswertung vor.");
    }

    /**
     * Die Stände aller Anlagen zu einem zusammenfassen: Zählung addiert, jeder Abschnitt mit
     * seiner Anlage. Der Verweis auf den fremden Kessel entfällt, sobald ein Kessel dabei ist.
     */
    _befundGesamt() {
      const staende = this._anlagen()
        .map((anlage) => [anlage, this._befund[anlage.id]])
        .filter(([, stand]) => stand);
      if (staende.length < 2) return staende.length ? staende[0][1] : null;
      const mitKessel = staende.some(([, stand]) => stand.abschnitte.some((a) => a.art === "kessel"));
      const lage = { befunde: 0, unauffaellig: 0, hinweise: 0, sammelt: 0, braucht_daten: 0, seit: null };
      const abschnitte = [];
      staende.forEach(([anlage, stand]) => {
        ["befunde", "unauffaellig", "hinweise", "sammelt", "braucht_daten"].forEach((k) => (lage[k] += stand.lage[k] || 0));
        if (stand.lage.seit && (!lage.seit || stand.lage.seit < lage.seit)) lage.seit = stand.lage.seit;
        stand.abschnitte.forEach((abschnitt) => {
          if (abschnitt.art === "waermeerzeuger" && mitKessel) return;
          abschnitte.push({ ...abschnitt, anlage: anlage.name || "", anlageId: anlage.id });
        });
      });
      return { lage, abschnitte };
    }

    /** „Anlage · Heizkreis · Name“; die Anlage nur, wenn mehrere zusammen stehen. */
    _befundHerkunft(abschnitt, mitArt = true) {
      return [abschnitt.anlage, mitArt ? this._t(ABSCHNITT[abschnitt.art] || "") : "", abschnitt.titel].filter(Boolean).join(" · ");
    }

    /** Karten für das Raster: zuerst die Lage, dann je Abschnitt die Befunde; ohne Anlage alle zusammen. */
    _befundReiter(anlage) {
      if (this._befund === undefined) {
        this._befundLaden();
        return [{ id: "befund", titel: "Auswertung", knoten: this._befundHinweis("Die Auswertung lädt …") }];
      }
      if (Date.now() - (this._befundZeit || 0) > BEFUND_TAKT_MS) this._befundLaden();
      const stand = anlage ? this._befund[anlage.id] : this._befundGesamt();
      if (!stand) return [];
      const karten = [{ id: "befund-lage", titel: "Auswertung", knoten: this._befundLage(stand), breite: 2 }];
      const offen = [];
      // Je Kennwert alle Stellen mit Wert, in der Reihenfolge ihres ersten Auftretens.
      const jeArt = new Map();
      stand.abschnitte.forEach((abschnitt) => {
        if (abschnitt.art === "waermeerzeuger") {
          karten.push({ id: "befund-waermeerzeuger", titel: "Wärmeerzeuger", knoten: this._befundVerweis() });
          return;
        }
        abschnitt.befunde.forEach((befund) => {
          const ohneWert = befund.wert === null || befund.wert === undefined;
          // Ein Ereignis und eine Karte mit Liste brauchen ihre eigene Karte, auch ohne Wert.
          if (ohneWert && !(befund.angaben || {}).ereignis && !this._befundMitListe(befund)) {
            offen.push({ abschnitt, b: befund });
            return;
          }
          if (!jeArt.has(befund.art)) jeArt.set(befund.art, []);
          jeArt.get(befund.art).push({ abschnitt, b: befund });
        });
      });
      jeArt.forEach((stellen, art) => {
        // Unter „Alle“ fasst eine Kachel denselben Kennwert aller Anlagen zusammen.
        const einzeln = anlage || stellen.length === 1 ? stellen : null;
        if (!einzeln) {
          karten.push({ id: `befund-art:${art}`, titel: this._t(TITEL[art] || art), knoten: this._befundSammelkarte(art, stellen) });
          return;
        }
        einzeln.forEach(({ abschnitt, b }) =>
          karten.push({
            id: `befund:${abschnitt.anlageId ? `${abschnitt.anlageId}:` : ""}${abschnitt.kennung}:${b.art}`,
            titel: this._t(TITEL[b.art] || b.art),
            knoten: this._befundKarte(abschnitt, b),
          })
        );
      });
      if (offen.length) karten.push({ id: "befund-offen", titel: "Noch ohne Ergebnis", knoten: this._befundOffen(offen), breite: 2 });
      return karten;
    }

    /**
     * Ein Kennwert mehrerer Stellen in einer Kachel: je Stelle Herkunft, Wert und Stand.
     * Die Kachel trägt den auffälligsten Stand; eine Zeile öffnet den Verlauf ihres Sensors.
     */
    _befundSammelkarte(art, stellen) {
      const karte = this._karte(this._t(TITEL[art] || art), this._t(HILFE[art] || ""));
      const status = ["hinweis", "unauffaellig", "sammelt"].find((s) => stellen.some(({ b }) => b.status === s)) || stellen[0].b.status;
      karte.classList.add("befund-karte", `befund-${status}`);
      const liste = knoten("div", "befund-liste");
      stellen.forEach(({ abschnitt, b }) => {
        const zeile = this._befundZeile(b, this._befundHerkunft(abschnitt));
        const beisatz = this._befundBeisatz(b);
        if (beisatz) zeile.appendChild(knoten("span", "befund-leise beisatz", beisatz));
        liste.appendChild(zeile);
      });
      karte.appendChild(liste);
      return karte;
    }

    /**
     * Befunde ohne Wert stehen gesammelt in einer Kachel, je Zeile mit dem Grund. Sie ist
     * eingeklappt und bleibt offen, wenn jemand sie geöffnet hat.
     */
    _befundOffen(offen) {
      const karte = this._karte(this._t("Noch ohne Ergebnis"));
      const kopf = karte.querySelector(".kartenkopf");
      if (kopf) kopf.appendChild(knoten("span", "befund-zahlmarke", String(offen.length)));
      const liste = knoten("div", "befund-offen");
      offen.forEach(({ abschnitt, b }) => {
        const zeile = knoten("div");
        zeile.append(
          knoten("span", null, `${this._t(TITEL[b.art] || b.art)} · ${this._befundHerkunft(abschnitt, false)}`),
          knoten("span", "befund-leise", this._befundGrund(b))
        );
        liste.appendChild(zeile);
        const eingabe = this._befundEingabe(b);
        if (eingabe) liste.appendChild(eingabe);
      });
      karte.appendChild(liste);
      if (offen.some(({ b }) => b.grund === "raeume" || b.grund === "automatik")) karte.appendChild(this._befundZurAutomatik());
      const klappe = this._klappbar(karte);
      klappe.open = Boolean(this._befundOffenAuf);
      klappe.addEventListener("toggle", () => (this._befundOffenAuf = klappe.open));
      return klappe;
    }

    _befundHinweis(text) {
      const karte = this._karte(this._t("Auswertung"));
      karte.appendChild(this._hinweisKnoten(this._t(text)));
      return karte;
    }

    /** Kopfkarte: Ring mit einem Teil je Befund, daneben die Zahl je Stand mit den Namen. */
    _befundLage(stand) {
      const l = stand.lage;
      const karte = this._karte(this._t("Auswertung"));
      const seit = l.seit ? l.seit.split("-").reverse().join(".") : null;
      const kopf = karte.querySelector(".kartenkopf");
      const datum = knoten("span", "befund-seit", seit ? this._tMit("Daten seit {datum}", { datum: seit }) : this._t("Sammelt seit dem Start"));
      if (kopf) kopf.appendChild(datum);
      else karte.appendChild(datum);
      const alle = stand.abschnitte.flatMap((a) => a.befunde);
      const namen = (stati) => [...new Set(alle.filter((b) => stati.includes(b.status)).map((b) => this._t(KURZ[b.art] || b.art)))].join(" · ");
      const gruppen = [
        ["gut", l.unauffaellig, "unauffällig", namen(["unauffaellig"]), "Nichts gemessen"],
        ["hinweis", l.hinweise, "Hinweise", namen(["hinweis"]), "Nichts Auffälliges gemessen"],
        ["offen", l.sammelt + l.braucht_daten, "noch ohne Ergebnis", namen(["sammelt", "braucht_daten"]), "Alle Kennwerte haben einen Wert"],
      ];
      const inhalt = knoten("div", "befund-lage");
      inhalt.appendChild(this._befundRing(alle, l.befunde));
      const liste = knoten("div", "befund-gruppen");
      gruppen.forEach(([klasse, anzahl, titel, text, leer]) => {
        const zeile = knoten("div", `befund-gruppe ${anzahl ? klasse : "null"}`);
        const rechts = knoten("div");
        rechts.append(knoten("div", "befund-gruppentitel", this._t(titel)), knoten("div", "befund-leise", text || this._t(leer)));
        zeile.append(knoten("span", "befund-anzahl", String(anzahl)), rechts);
        liste.appendChild(zeile);
      });
      inhalt.appendChild(liste);
      karte.appendChild(inhalt);
      const fuss = knoten("div", "befund-schutz");
      fuss.append(ikone("mdi:shield-check-outline"), knoten("span", null, this._t("Nur Beobachtung: gemessene Werte, keine Empfehlung. Die Auswertung ändert nichts an der Anlage.")));
      karte.appendChild(fuss);
      return karte;
    }

    /** Ein Ring aus je einem Bogen pro Befund, in der Farbe seines Stands. */
    _befundRing(befunde, anzahl) {
      const s = svg("svg", { viewBox: "0 0 120 120", class: "befund-ring" });
      const n = Math.max(1, befunde.length);
      const luecke = n > 1 ? 4 : 0;
      befunde.forEach((b, i) => {
        const von = (i * 360) / n + luecke / 2;
        const bis = ((i + 1) * 360) / n - luecke / 2;
        s.appendChild(svg("path", { d: bogen(60, 60, 48, von, bis), class: `bogen ${b.status}` }));
      });
      s.append(
        svg("text", { x: 60, y: 62, "text-anchor": "middle", class: "ring-zahl" }, String(anzahl)),
        svg("text", { x: 60, y: 82, "text-anchor": "middle", class: "ring-text" }, this._t("Kennwerte"))
      );
      return s;
    }

    /**
     * Die Befunde eines Heizkreises im Reiter Automatik: links Zahl und Stand je Befund,
     * rechts die Liste. Eine Zeile öffnet den Verlauf ihres Sensors.
     */
    _befundKompakt(kreis) {
      if (this._befund === undefined || Date.now() - (this._befundZeit || 0) > BEFUND_TAKT_MS) this._befundLaden();
      const stand = (this._befund || {})[kreis.anlage_id];
      if (!stand) return null;
      const befunde = stand.abschnitte.filter((a) => a.kennung === kreis.heizkreis).flatMap((a) => a.befunde);
      if (!befunde.length) return null;
      const kachel = knoten("div", "automatik-wert breit befund-kompakt");
      const kopf = knoten("div", "befund-kompakt-kopf");
      const seit = stand.lage.seit ? this._tMit("Daten seit {datum}", { datum: stand.lage.seit.split("-").reverse().join(".") }) : "";
      const alle = knoten("button", "befund-sprung", this._t("Alle Kennwerte"));
      alle.type = "button";
      alle.addEventListener("click", () => this._befundOeffnen());
      kopf.append(knoten("div", "titel", this._t("Auswertung")), knoten("span", "befund-leise", seit), alle);
      const inhalt = knoten("div", "befund-kompakt-inhalt");
      const liste = knoten("div", "befund-liste");
      befunde.forEach((b) => liste.appendChild(this._befundZeile(b)));
      inhalt.append(this._befundUebersicht(befunde), liste);
      kachel.append(kopf, inhalt, this._befundMerkmale());
      return kachel;
    }

    /** Große Zahl, ein Kästchen je Befund und die Zählung nach Stand. */
    _befundUebersicht(befunde) {
      const links = knoten("div", "befund-uebersicht");
      const gross = knoten("div", "befund-gross");
      gross.append(knoten("span", "zahl", String(befunde.length)), knoten("span", "befund-leise", this._t("Kennwerte")));
      const kaesten = knoten("div", "befund-kaesten");
      befunde.forEach((b) => {
        const kasten = knoten("span", `befund-kasten ${b.status}`);
        kasten.title = this._t(TITEL[b.art] || b.art);
        kasten.appendChild(ikone(SYMBOL[b.status] || "mdi:clock-outline"));
        kaesten.appendChild(kasten);
      });
      const anzahl = (stati) => befunde.filter((b) => stati.includes(b.status)).length;
      const zaehlung = knoten("div", "befund-zaehlung");
      [
        ["gut", "unauffällig", anzahl(["unauffaellig"])],
        ["hinweis", "Hinweise", anzahl(["hinweis"])],
        ["offen", "noch ohne Ergebnis", anzahl(["sammelt", "braucht_daten"])],
      ].forEach(([klasse, text, n]) => zaehlung.append(knoten("span", null, this._t(text)), knoten("span", `anzahl ${n ? klasse : "null"}`, String(n))));
      links.append(gross, kaesten, zaehlung);
      return links;
    }

    /** Eine Zeile je Befund; `name` ersetzt den Titel, etwa durch die Herkunft. */
    _befundZeile(b, name = null) {
      const zeile = knoten("button", `befund-zeile ${b.status}`);
      zeile.type = "button";
      const wert = b.wert === null || b.wert === undefined ? "–" : `${this._befundZahl(b.wert)} ${b.einheit}`.trim();
      zeile.append(
        knoten("i", "punkt"),
        knoten("span", "name", name || this._t(TITEL[b.art] || b.art)),
        knoten("span", "wert", wert),
        knoten("span", `befund-marke ${b.status}`, this._t(MARKE[b.status] || b.status))
      );
      if (b.entity) this._klickbar(zeile, b.entity);
      else zeile.addEventListener("click", () => this._befundOeffnen());
      return zeile;
    }

    /** Drei Merkmale des Befunds als Leiste. */
    _befundMerkmale() {
      const leiste = knoten("div", "befund-merkmale");
      [
        ["mdi:chart-bar", "Gemessene Werte"],
        ["mdi:cancel", "Keine Empfehlung"],
        ["mdi:lock-outline", "Ändert nichts an der Anlage"],
      ].forEach(([symbol, text]) => {
        const merkmal = knoten("span", "befund-merkmal");
        merkmal.append(ikone(symbol), knoten("span", null, this._t(text)));
        leiste.appendChild(merkmal);
      });
      return leiste;
    }

    _befundOeffnen() {
      this._reiter = "befund";
      this._gebaut = false;
      this._zeichnen();
    }

    _befundVerweis() {
      const karte = this._karte(this._t("Wärmeerzeuger"));
      karte.appendChild(
        this._hinweisKnoten(this._t("Diese Anlage hat keinen eigenen Kessel. Kessel und Energie stehen bei der Anlage, die die Wärme liefert."))
      );
      return karte;
    }

    _befundKarte(abschnitt, b) {
      const karte = this._karte(this._t(TITEL[b.art] || b.art), this._t(HILFE[b.art] || ""));
      karte.classList.add("befund-karte", `befund-${b.status}`);
      const kopf = knoten("div", "befund-kopf");
      kopf.appendChild(knoten("span", "befund-abschnitt", this._befundHerkunft(abschnitt)));
      const marke = { unauffaellig: "unauffällig", hinweis: "Hinweis", sammelt: "sammelt" }[b.status];
      if (marke) kopf.appendChild(knoten("span", `befund-marke ${b.status}`, this._t(marke)));
      karte.appendChild(kopf);
      // Ein Ereignis ist nur seine Liste von Tagen; Zahl und Verlässlichkeit sagen dort nichts.
      if ((b.angaben || {}).ereignis) {
        karte.appendChild(this._befundErledigt(b) || knoten("div", "befund-leise", this._t("Noch kein Kaminkehrer-Einsatz.")));
        return karte;
      }
      if (b.art === "heizgrenze") return this._befundPruefung(karte, b);
      if (b.wert === null || b.wert === undefined) {
        // Ohne Ergebnis steht der Grund an Stelle der Zahl; die Listen darunter bleiben bedienbar.
        karte.appendChild(knoten("div", "befund-leise", this._befundGrund(b)));
      } else {
        const wert = knoten("div", "befund-wert");
        const zahlUndEinheit = knoten("span", "befund-zahl");
        zahlUndEinheit.append(knoten("span", "zahl", this._befundZahl(b.wert)), knoten("span", "einheit", b.einheit));
        wert.append(this._klickbar(zahlUndEinheit, b.entity), knoten("span", "neben", this._befundBeisatz(b)));
        karte.appendChild(wert);
      }
      const bild = this._befundBild(b);
      if (bild) karte.appendChild(bild);
      karte.append(...[this._befundVergleich(b), this._befundVorschau(b)].filter(Boolean));
      const erledigt = this._befundErledigt(b);
      if (erledigt) karte.appendChild(erledigt);
      const lieferungen = this._befundLieferungen(b);
      if (lieferungen) karte.appendChild(lieferungen);
      if (b.art === "raeume" && (b.angaben || {}).zu_warm) karte.appendChild(knoten("div", "befund-leise", this._t("Die Räume liegen meist mehr als 0,5 K über dem Ziel. Der Heizkreis liefert mehr Wärme, als sie abnehmen. Laut Windhager-Anleitung hilft: Auslegungstemperatur oder Fußpunkt senken oder Behaglichkeit verringern.")));
      const eingabe = this._befundEingabe(b);
      if (eingabe) karte.appendChild(eingabe);
      karte.appendChild(knoten("div", "befund-fuss", this._tMit("Verlässlichkeit: {stufe}", { stufe: this._befundStufe(b.stufe) })));
      return karte;
    }

    /** Ob ein Befund eine Liste trägt, die sich bearbeiten oder lesen lässt. */
    _befundMitListe(b) {
      const a = b.angaben || {};
      return (Array.isArray(a.lieferungen) && a.lieferungen.length > 0) || (Array.isArray(a.erledigt) && a.erledigt.length > 0);
    }

    /** Die Heizgrenze als Prüfung: eingestellt gegen gemessen, ohne große Zahl. */
    _befundPruefung(karte, b) {
      const v = b.vergleich || {};
      const ab = (b.angaben || {}).abweichung;
      const zeile = knoten("div", "befund-pruefung");
      const gemessen = knoten("span", null, this._tMit("geheizt ab {wert} °C im Tagesmittel", { wert: this._befundZahl(b.wert) }));
      zeile.append(
        knoten("span", null, this._tMit("Eingestellt {wert} °C", { wert: this._befundZahl(v.eingestellt) })),
        this._klickbar(gemessen, b.entity)
      );
      karte.appendChild(zeile);
      let urteil = this._t("Ohne eingestellte Heizgrenze kein Vergleich.");
      if (ab !== undefined && ab !== null) {
        const k = this._befundZahl(Math.abs(ab));
        if (b.status === "hinweis") urteil = this._tMit(ab < 0 ? "{k} K unter der Einstellung" : "{k} K über der Einstellung", { k });
        else urteil = this._t("passt zur Einstellung");
      }
      karte.appendChild(knoten("div", "befund-leise", urteil));
      return karte;
    }

    _befundStufe(stufe) {
      return this._t({ sammelt: "sammelt", vorlaeufig: "vorläufig", belastbar: "belastbar" }[stufe] || stufe);
    }

    /** Räume und Hausmodell entstehen in der Automatik; der Knopf führt dorthin. */
    _befundZurAutomatik() {
      const taste = knoten("button", "befund-sprung", this._t("Zur Automatik"));
      taste.type = "button";
      taste.addEventListener("click", () => {
        this._reiter = "automatik";
        this._gebaut = false;
        this._zeichnen();
      });
      return taste;
    }

    _befundGrund(b) {
      if (b.grund === "raeume") return this._t("Braucht Räume. Die Räume werden in der Automatik gewählt.");
      if (b.grund === "automatik") return this._t("Das Hausmodell entsteht, sobald für diesen Heizkreis die Automatik eingerichtet ist. Der Modus „Beobachten“ genügt; geschrieben wird dann nichts.");
      if (b.grund === "kessel") return this._t("Dafür fehlen die Zähler des Kessels.");
      if (b.grund === "energie") return this._t("Braucht Kesselleistung und Nennleistung.");
      if (b.grund === "vorrat") return this._t("Dafür fehlt der Vorrat im Lager. Er lässt sich hier eintragen.");
      if (b.grund === "o2") return this._t("Braucht ein O2-Signal im Modulationsbetrieb.");
      if (b.grund === "pflege") return this._t("Die Steuerung meldet keinen Restwert.");
      if (b.grund === "zuletzt") return this._t("Dafür fehlt das Datum der letzten Pflege. Es lässt sich hier nachtragen.");
      if ((b.angaben || {}).ueber_jahr) return this._t("Fällig in mehr als einem Jahr.");
      if ((b.angaben || {}).ruht) return this._t("Der Kessel läuft kaum. Das Datum erscheint in der Heizzeit.");
      return this._t("Sammelt noch Tage.");
    }

    _befundBeisatz(b) {
      const a = b.angaben || {};
      if (b.art === "brennstoff") {
        return a.datum ? this._tMit("reicht etwa bis {datum}", { datum: kalenderdatumText(a.datum, this._hass) }) : "";
      }
      if (a.ereignis) {
        const letzte = [...(a.erledigt || [])].sort((x, y) => (x.tag < y.tag ? 1 : -1))[0];
        if (!letzte) return this._t("Noch kein Kaminkehrer-Einsatz.");
        return this._tMit("zuletzt am {datum}", { datum: kalenderdatumText(letzte.tag, this._hass) });
      }
      if (b.art.startsWith("pflege_")) {
        return a.datum ? this._tMit("fällig etwa am {datum}", { datum: kalenderdatumText(a.datum, this._hass) }) : "";
      }
      if (b.art === "laufzeit" && a.starts_tag !== null && a.starts_tag !== undefined) {
        return this._tMit("je Start · {n} Starts am Tag", { n: this._befundZahl(a.starts_tag) });
      }
      return this._t(
        {
          waermespeicher: "Zeitkonstante",
          raeume: "der Heizstunden am Ziel oder darüber",
          naechte: "am Morgen über dem Absenkziel",
          vorlauf: "der Heizstunden mehr als 3 K unter Soll",
          laufzeit: "je Start",
          starts: "Starts je Gradtag mit Automatik gegenüber ohne",
          abgas: "mehr als nach der Reinigung",
          abgasverlust: "Prozentpunkte mehr Abgasverlust",
          arbeitszahl: "Gütegrad gegenüber Bezug",
          energie: "je Heizgradtag",
        }[b.art] || ""
      );
    }

    _befundVergleich(b) {
      const v = b.vergleich || {};
      const a = b.angaben || {};
      const grad = (wert) => `${this._befundZahl(wert)} °C`;
      const zeilen = [
        [v.eingestellt, "Eingestellt an der Steuerung (TA Heizbetrieb)", grad],
        [v.rechengrenze, "Heizgrenze der Gradtagzahl (VDI 3807, fester Rechenwert)", grad],
        [v.ta_absenk, "Heizgrenze Absenkbetrieb (TA Absenkbetrieb)", grad],
        [a.sonne, "Sonne wärmt bei vollem Sonnenschein", (w) => this._tMit("+{k} K je Stunde", { k: this._befundZahl(w) })],
        [a.gesamt_h_je_start, "Seit Inbetriebnahme", (w) => this._tMit("{h} h je Start", { h: this._befundZahl(w) })],
        [a.sockel, "Sockel ohne Heizen", (w) => this._tMit("{kwh} kWh am Tag", { kwh: this._befundZahl(w) })],
        [a.gerade, "Mehr Wärme je Kelvin kälter", (w) => `${this._befundZahl(w)} kWh`],
        [a.ohne_gradtag || null, "Heiztage ohne Gradtag nach VDI 3807", (w) => String(w)],
        [b.art === "starts" ? a.mit : null, "Mit Eingriff der Automatik", (g) => this._befundGruppe(g)],
        [b.art === "starts" ? a.ohne : null, "Ohne Eingriff der Automatik", (g) => this._befundGruppe(g)],
        [a.rest_h, "Rest laut Steuerung", (w) => this._tMit("{h} h", { h: this._befundZahl(w) })],
        [a.abnahme_je_tag, "Abnahme je Tag", (w) => this._tMit("{h} h", { h: this._befundZahl(w) })],
        // Steht die Liste der Erledigungen, nennt sie den letzten Tag schon.
        [a.zuletzt && !(a.erledigt || []).length ? kalenderdatumText(a.zuletzt, this._hass) : null, "Zuletzt erledigt", (w) => w],
        [b.art === "brennstoff" ? a.bestand : null, "Vorrat im Lager", (w) => `${this._befundZahl(w, 2)} ${a.einheit || ""}`],
        [b.art === "brennstoff" ? a.je_tag : null, "Verbrauch je Tag", (w) => `${this._befundZahl(w, 3)} ${a.einheit || ""}`],
        [b.art === "brennstoff" && a.korrektur && a.korrektur !== 1 ? a.korrektur : null, "Korrektur aus Lieferungen", (w) => `× ${this._befundZahl(w, 2)}`],
        [a.gemeldet ? kalenderdatumText(a.gemeldet, this._hass) : null, "Wartung gemeldet am", (w) => w],
        [a.bezug_seit ? kalenderdatumText(a.bezug_seit, this._hass) : null, a.ohne_reinigungsdatum ? "Bezug seit (kein Reinigungsdatum)" : "Bezug seit Reinigung", (w) => w],
        [a.nachgerechnet ? true : null, "Bezug", () => this._t("aus der Langzeitstatistik nachgerechnet")],
        [a.verlust_jetzt, a.luft_geschaetzt === false ? "Abgasverlust zuletzt, Raumluft gemessen" : "Abgasverlust zuletzt, Raumluft 20 °C geschätzt", (w) => `${this._befundZahl(w)} %`],
        [a.arbeitszahl_jetzt, "Arbeitszahl der letzten 28 Tage", (w) => this._befundZahl(w, 2)],
        [a.guete_jetzt, "Gütegrad der letzten 28 Tage", (w) => `${this._befundZahl(w * 100)} %`],
        ...Object.entries(b.art === "arbeitszahl" ? a.baender || {} : {}).sort(([x], [y]) => x - y).map(([unten, [bezug, jetzt]]) => [
          jetzt,
          this._tMit("Luft {von} bis {bis} °C, Gütegrad", { von: unten, bis: Number(unten) + 5 }),
          (w) => `${this._befundZahl(bezug * 100)} % → ${this._befundZahl(w * 100)} %`,
        ]),
        [b.art === "arbeitszahl" && a.inkl_warmwasser ? true : null, "Strom", () => this._t("gesamt, mit Warmwasser")],
      ].filter(([wert]) => wert !== null && wert !== undefined);
      if (!zeilen.length) return null;
      const liste = knoten("div", "befund-vergleich");
      zeilen.forEach(([wert, text, format]) => liste.append(knoten("span", null, this._t(text)), knoten("span", null, format(wert))));
      return liste;
    }

    /** Worauf die Vorschau von Pflege und Brennstoff beruht, als leiser Satz unter der Tabelle. */
    _befundVorschau(b) {
      const a = b.angaben || {};
      if (!(b.art.startsWith("pflege_") || b.art === "brennstoff") || a.vorjahr === undefined || a.vorjahr === null) return null;
      const leise = (satz) => knoten("div", "befund-leise", satz);
      if (!a.vorjahr) return leise(this._t("Die Vorschau beruht auf den letzten 14 Tagen."));
      if (b.art === "brennstoff") return leise(this._t("Die Vorschau beruht auf dem Verbrauch des Vorjahrs."));
      return leise(this._t("Die Vorschau beruht auf den Betriebsstunden des Vorjahrs."));
    }

    /** Die Lieferungen im Lager, neueste zuerst, und die Kosten je Kalenderjahr. */
    _befundLieferungen(b) {
      const a = b.angaben || {};
      const lieferungen = a.lieferungen;
      if (b.art !== "brennstoff" || !Array.isArray(lieferungen) || !lieferungen.length) return null;
      const einheit = a.einheit || "";
      const block = knoten("div", "befund-lieferungen");
      block.appendChild(knoten("div", "befund-leise", this._t("Lieferungen")));
      const liste = knoten("div", "befund-lieferliste");
      this._kurzliste(liste, lieferungen.map((l) => this._lieferzeile(b, l, l.id)), "befund-lieferliste");
      block.appendChild(liste);
      // Jahre als Schlüssel ordnet JavaScript aufsteigend; wie die Lieferungen steht das neueste vorn.
      const kosten = Object.entries(a.kosten || {}).sort(([x], [y]) => Number(y) - Number(x));
      if (kosten.length) {
        const summe = knoten("div", "befund-vergleich");
        kosten.forEach(([jahr, k]) =>
          summe.append(
            knoten("span", null, jahr),
            knoten("span", null, this._tMit("{preis} € · {je} €/{einheit}", {
              preis: this._befundZahl(k.preis, 2),
              je: this._befundZahl(k.je_einheit, 2),
              einheit,
            }))
          )
        );
        block.append(knoten("div", "befund-leise", this._t("Kosten")), summe);
      }
      return block;
    }

    /** Eine Zeile der Lieferliste mit Tasten zum Bearbeiten und Löschen. */
    _lieferzeile(b, l, lieferung) {
      const einheit = (b.angaben || {}).einheit || "";
      const zeile = knoten("div", "befund-lieferzeile");
      // Zwei Nachkommastellen genügen; drei sähen aus wie ein Messwert.
      const text = [
        kalenderdatumText(l.tag, this._hass),
        l.saecke ? this._tMit("{n} Säcke", { n: l.saecke }) : null,
        `${this._befundZahl(l.menge, 2)} ${einheit}`.trim(),
        l.preis !== undefined && l.preis !== null ? `${this._befundZahl(l.preis, 2)} €` : null,
        l.notiz || null,
      ].filter(Boolean);
      zeile.appendChild(knoten("span", "befund-lieferangabe", text.join(" · ")));
      const tasten = knoten("span", "befund-liefertasten");
      tasten.append(
        this._befundTaste(this._t("Bearbeiten"), () => this._lieferungBearbeiten(b, l, lieferung)),
        this._befundTaste(this._t("Löschen"), () => this._lieferungLoeschen(b, lieferung))
      );
      zeile.appendChild(tasten);
      return zeile;
    }

    /** Die bisherigen Erledigungen einer Pflege, neueste zuerst, je mit ihrer Herkunft. */
    _befundErledigt(b) {
      const liste = (b.angaben || {}).erledigt;
      if (!b.art.startsWith("pflege_") || !Array.isArray(liste) || !liste.length) return null;
      // Erkannt am Zähler oder im Verlauf heißt automatisch; Taste, Datum und ein übernommener Tag von Hand.
      const automatisch = this._t("automatisch");
      const vonHand = this._t("von Hand");
      const quelle = { sprung: automatisch, statistik: automatisch, taste: vonHand, nachgetragen: vonHand, uebernommen: vonHand };
      const block = knoten("div", "befund-erledigt");
      block.appendChild(knoten("div", "befund-leise", this._t("Erledigt")));
      const eintraege = knoten("div", "befund-erledigt-liste");
      const zeilen = [...liste]
        .sort((x, y) => (x.tag < y.tag ? 1 : -1))
        .map((e) => {
          const zeile = knoten("div", "befund-erledigt-zeile");
          zeile.append(
            knoten("span", null, kalenderdatumText(e.tag, this._hass)),
            knoten("span", "befund-leise", quelle[e.quelle] || e.quelle)
          );
          // Löschen geht über das Pflegedatum; ein Ereignis wie der Kaminkehrer hat keins.
          const datum = (b.eingabe || {}).art === "datum";
          zeile.appendChild(datum ? this._befundTaste(this._t("Löschen"), () => this._erledigungLoeschen(b, e.tag)) : knoten("span"));
          return zeile;
        });
      this._kurzliste(eintraege, zeilen, "befund-erledigt-liste");
      block.appendChild(eintraege);
      return block;
    }

    /** Die neuesten Zeilen offen, die übrigen eingeklappt in derselben Anordnung. */
    _kurzliste(liste, zeilen, klasse) {
      zeilen.slice(0, KURZLISTE).forEach((zeile) => liste.appendChild(zeile));
      const aeltere = zeilen.slice(KURZLISTE);
      if (!aeltere.length) return;
      const klappe = knoten("details", "befund-aeltere");
      klappe.appendChild(knoten("summary", null, this._tMit("{n} ältere", { n: aeltere.length })));
      const innen = knoten("div", klasse);
      aeltere.forEach((zeile) => innen.appendChild(zeile));
      klappe.appendChild(innen);
      liste.appendChild(klappe);
    }

    _befundGruppe(g) {
      return this._tMit("{s} Starts je Gradtag · {n} Tage", { s: this._befundZahl(g.starts_je_gt), n: g.tage });
    }

    _befundBild(b) {
      const a = b.angaben || {};
      if (b.art === "waermespeicher" && a.nacht) return this._bildNacht(b.wert, a.nacht);
      if (b.art === "raeume" && a.je_raum) return this._bildRaeume(a.je_raum);
      if (b.art === "naechte" && (a.naechte || []).length) return this._bildPunkte(a.naechte);
      if (b.art === "vorlauf" && (a.je_tag || []).length) {
        return this._bildBalken(a.je_tag, "Stunden unter Soll je Heiztag", "warn", b.quelle, (d, n) => this._tMit("{datum}: {h} h unter Soll", { datum: kurzdatum(d), h: n }));
      }
      if (b.art === "laufzeit" && (a.je_tag || []).length) {
        return this._bildBalken(a.je_tag, "Betriebsstunden je Tag", "an", b.quelle, (d, h) => this._tMit("{datum}: {h} Betriebsstunden", { datum: kurzdatum(d), h: this._befundZahl(h) }));
      }
      if (b.art === "abgas" && (a.je_tag || []).length) {
        return this._bildBalken(a.je_tag, "Abgas über Kessel je Tag", "an", b.quelle, (d, k) => this._tMit("{datum}: {k} K", { datum: kurzdatum(d), k: this._befundZahl(k) }));
      }
      if (b.art === "arbeitszahl" && (a.je_tag || []).length) {
        return this._bildBalken(a.je_tag, "Gütegrad je Tag", "an", b.quelle, (d, g) => this._tMit("{datum}: {g} %", { datum: kurzdatum(d), g: this._befundZahl(g * 100) }));
      }
      if (b.art === "energie" && (a.punkte || []).length) return this._bildSignatur(a.punkte, b.quelle);
      return null;
    }

    /** Ein Feld für ein Bild; mit `quelle` öffnet die Beschriftung den Verlauf des Sensors dahinter. */
    _befundFeld(beschriftung, quelle = null) {
      const feld = knoten("div", "befund-feld");
      if (beschriftung) {
        const kopf = knoten("div", "befund-leise befund-feldkopf", this._t(beschriftung));
        if (quelle) kopf.prepend(ikone("mdi:chart-line"));
        feld.appendChild(this._klickbar(kopf, quelle));
      }
      feld.anzeige = knoten("div", "befund-ablesen befund-leise", this._t("Antippen zeigt den Wert."));
      return feld;
    }

    /** Antippen oder Überfahren schreibt den Wert eines Bildteils unter das Bild. */
    _befundAblesbar(feld, element, text) {
      element.classList.add("ablesbar");
      const zeigen = () => {
        feld.anzeige.textContent = text;
        feld.querySelectorAll(".gewaehlt").forEach((e) => e.classList.remove("gewaehlt"));
        element.classList.add("gewaehlt");
      };
      element.addEventListener("click", zeigen);
      element.addEventListener("mouseenter", zeigen);
    }

    /** Ein Punkt mit größerer, unsichtbarer Trefferfläche für den Finger. */
    _befundPunkt(feld, cx, cy, klasse, text, r = 4.5) {
      const g = svg("g");
      g.append(svg("circle", { cx, cy, r: 11, class: "treffer" }), svg("circle", { cx, cy, r, class: klasse }));
      this._befundAblesbar(feld, g, text);
      return g;
    }

    _befundFertig(feld, bild) {
      feld.append(bild, feld.anzeige);
      return feld;
    }

    _bildNacht(tau, nacht) {
      const feld = this._befundFeld();
      const kuehler = this._befundZahl(nacht.von - nacht.nach);
      feld.appendChild(
        knoten("div", "befund-leise", this._tMit("Ohne Heizung ab jetzt: nach {h} h {k} K kühler ({von} → {nach} °C), bei {aussen} °C außen", {
          h: nacht.stunden,
          k: kuehler,
          von: this._befundZahl(nacht.von),
          nach: this._befundZahl(nacht.nach),
          aussen: this._befundZahl(nacht.aussen),
        }))
      );
      const f = (t) => nacht.aussen + (nacht.von - nacht.aussen) * Math.exp(-t / tau);
      const unten = f(24) - 0.5;
      const oben = nacht.von + 0.5;
      const x = (t) => 20 + (t / 24) * 420;
      const y = (v) => 10 + ((oben - v) / (oben - unten)) * 80;
      const s = svg("svg", { viewBox: "0 0 460 110" });
      let pfad = "";
      for (let t = 0; t <= 24; t += 0.5) pfad += `${t ? "L" : "M"}${x(t)} ${y(f(t))}`;
      s.append(
        svg("path", { d: pfad, class: "linie" }),
        svg("circle", { cx: x(8), cy: y(f(8)), r: 5, class: "punkt" }),
        svg("text", { x: x(8) + 10, y: y(f(8)) - 8 }, `${this._befundZahl(f(8))} °C`),
        svg("text", { x: 20, y: 106 }, this._t("jetzt")),
        svg("text", { x: x(8), y: 106, "text-anchor": "middle" }, "+8 h"),
        svg("text", { x: 440, y: 106, "text-anchor": "end" }, "+24 h")
      );
      for (let t = 0; t <= 24; t += 2) {
        const zeit = t ? `+${t} h` : this._t("jetzt");
        s.appendChild(this._befundPunkt(feld, x(t), y(f(t)), "stelle", this._tMit("{zeit}: {wert} °C", { zeit, wert: this._befundZahl(f(t)) }), 3));
      }
      return this._befundFertig(feld, s);
    }

    _bildRaeume(jeRaum) {
      const feld = this._befundFeld();
      const klassen = { unter: "unter Ziel", am: "am Ziel ±0,5 K", leicht: "0,5–1 K darüber", ueber: "über 1 K darüber" };
      Object.entries(jeRaum).forEach(([kennung, w]) => {
        const zustand = this._hass.states[kennung];
        const name = (zustand && zustand.attributes.friendly_name) || kennung;
        const zeile = knoten("div", "befund-raum");
        const stapel = knoten("div", "befund-stapel");
        ["unter", "am", "leicht", "ueber"].forEach((klasse) => {
          if (!w[klasse]) return;
          const teil = knoten("span", klasse);
          teil.style.width = `${w[klasse]}%`;
          this._befundAblesbar(feld, teil, this._tMit("{raum}: {p} % {klasse}", { raum: name, p: w[klasse], klasse: this._t(klassen[klasse]) }));
          stapel.appendChild(teil);
        });
        zeile.append(knoten("span", null, name), stapel, knoten("span", "befund-leise", `${w.stunden} h`));
        feld.appendChild(zeile);
      });
      const legende = knoten("div", "befund-legende");
      Object.entries(klassen).forEach(([klasse, text]) => {
        const eintrag = knoten("span", null, this._t(text));
        eintrag.prepend(knoten("i", klasse));
        legende.appendChild(eintrag);
      });
      return this._befundFertig(feld, legende);
    }

    _bildPunkte(naechte) {
      const feld = this._befundFeld("Raum am Morgen minus Absenkziel, je Nacht");
      const s = svg("svg", { viewBox: "0 0 460 100" });
      const x = (i) => 40 + (i * 400) / Math.max(1, naechte.length - 1);
      const y = (v) => 50 - Math.max(-2.5, Math.min(2.5, v)) * 16;
      s.append(
        svg("rect", { x: 30, y: y(0.5), width: 420, height: y(-0.5) - y(0.5), class: "zone" }),
        svg("line", { x1: 30, x2: 450, y1: y(0), y2: y(0), class: "marke" }),
        svg("text", { x: 26, y: y(0) + 4, "text-anchor": "end" }, this._t("Ziel"))
      );
      naechte.forEach(([datum, wert], i) => {
        const text = this._tMit("{datum}: {wert} K", { datum: kurzdatum(datum), wert: (wert > 0 ? "+" : "") + this._befundZahl(wert) });
        s.appendChild(this._befundPunkt(feld, x(i), y(wert), Math.abs(wert) <= 0.5 ? "punkt an" : "punkt", text));
      });
      return this._befundFertig(feld, s);
    }

    /** Balken je Tag; `eintraege` sind [Datum, Wert], `text` beschreibt einen Balken. */
    _bildBalken(eintraege, beschriftung, klasse, quelle, text) {
      const feld = this._befundFeld(beschriftung, quelle);
      const s = svg("svg", { viewBox: "0 0 460 80" });
      const werte = eintraege.map(([, wert]) => wert || 0);
      const hoch = Math.max(1, ...werte);
      const breite = 420 / werte.length;
      werte.forEach((wert, i) => {
        const h = (wert / hoch) * 60;
        const g = svg("g");
        g.append(
          svg("rect", { x: 30 + i * breite, y: 4, width: breite, height: 64, class: "treffer" }),
          svg("rect", { x: 30 + i * breite + 0.5, y: 68 - h, width: Math.max(1, breite - 1), height: Math.max(wert ? 1.5 : 0, h), rx: 1.5, class: `balken ${klasse}` })
        );
        this._befundAblesbar(feld, g, text(eintraege[i][0], wert));
        s.appendChild(g);
      });
      s.append(svg("line", { x1: 30, x2: 450, y1: 68, y2: 68, class: "achse" }), svg("text", { x: 26, y: 14, "text-anchor": "end" }, this._befundZahl(hoch, 0)));
      return this._befundFertig(feld, s);
    }

    _bildSignatur(punkte, quelle) {
      const feld = this._befundFeld("Wärme je Tag gegen Außentemperatur · Wochenmittel", quelle);
      const s = svg("svg", { viewBox: "0 0 460 150" });
      const ats = punkte.map(([at]) => at);
      const lo = Math.floor(Math.min(...ats));
      const hi = Math.ceil(Math.max(...ats)) || lo + 1;
      const kwhMax = Math.max(1, ...punkte.map(([, k]) => k));
      const x = (v) => 40 + ((v - lo) / Math.max(1, hi - lo)) * 400;
      const y = (v) => 128 - (v / kwhMax) * 112;
      s.appendChild(svg("line", { x1: 40, x2: 440, y1: 128, y2: 128, class: "achse" }));
      punkte.forEach(([at, kwh]) => {
        const text = `${this._befundZahl(at)} °C: ${this._tMit("{kwh} kWh am Tag", { kwh: this._befundZahl(kwh) })}`;
        s.appendChild(this._befundPunkt(feld, x(at), y(kwh), "punkt an", text, 4));
      });
      s.append(
        svg("text", { x: 40, y: 144 }, `${lo} °C`),
        svg("text", { x: 440, y: 144, "text-anchor": "end" }, `${hi} °C`),
        svg("text", { x: 34, y: 16, "text-anchor": "end" }, `${this._befundZahl(kwhMax, 0)} kWh`)
      );
      return this._befundFertig(feld, s);
    }
  };
