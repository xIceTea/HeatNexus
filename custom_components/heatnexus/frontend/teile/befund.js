/**
 * Reiter „Auswertung“: gemessene Kennwerte je Anlage als Kacheln, ohne Empfehlung und ohne Bedienung der Anlage.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Zahlen rechnet der
 * Server (`befund/`), hier entstehen nur Text und Bild.
 */

import { GRUPPEN_MAX, KACHELN_BREIT_MAX } from "../ordnung.js";
import { ZUSTAENDE, zahl } from "./automatik.js";
import { NACHT_HINWEIS_K, nachtlage } from "./befundkachel.js";
import { strichAnbringen } from "./befundstrich.js";
import { kalenderdatumText, kurzdatumText } from "./zeit.js";

// Was ein Kennwert ohne Ergebnis zählt und wie weit er ist; `vergleichstage` am Wärmespeicher hat einen eigenen Satz.
const FORTSCHRITT_TEXTE = {
  tage: "Das Datum lässt sich erst nach {m} Tagen schätzen. Stand: {n} von {m}.",
  heiztage: "Dafür braucht es Heiztage. Stand: {n} von {m}.",
  sommertage: "HeatNexus braucht zuerst Tage ab 18\u202f°C außen, an denen nicht geheizt wird. Stand: {n} von {m}. Im Winter gibt es solche Tage nicht.",
  vergleichstage: "HeatNexus vergleicht die letzten vier Wochen mit früheren Tagen, an denen es draußen ähnlich warm war. Stand: {n} von {m}.",
};

// Gründe ohne Tagesziel; den kurzen Text der Kachel trägt `fortschritt.js`.
const GRUND_TEXTE = {
  tpe: "Braucht die Temperatur oben im Puffer.",
  heiztage: "Erscheint nach dem ersten Heiztag.",
  naechte: "Es zählen nur Nächte mit 5 bis 15\u202f°C außen.",
  schaltpunkte: "Erscheint, sobald der Heizkreis oft genug ein- und ausgeschaltet hat.",
  volltag: "Erscheint nach dem ersten vollen Tag mit Kesselleistung und Außentemperatur.",
  nennleistung: "Dafür fehlt die Nennleistung des Kessels. Nicht jede Steuerung meldet sie.",
  verbrauch: "Erscheint nach dem ersten Tag mit gemessenem Verbrauch.",
  messungen: "Für den Vergleich mit den letzten sieben Tagen fehlen noch Messungen.",
  sockel: "Zuletzt hat die Anlage nicht mehr Wärme erzeugt als an Tagen ohne Heizung.",
  ungenau: "Das Hausmodell weicht noch zu weit von der Messung ab. Es gilt, sobald der Fehler klein genug ist.",
};

const NS = "http://www.w3.org/2000/svg";
// So alt darf der Stand werden, solange der Reiter offen ist; danach lädt er neu.
const BEFUND_TAKT_MS = 5 * 60 * 1000;
// So oft prüft ein offenes Panel, ob der Stand zu alt ist.
const BEFUND_PRUEFEN_MS = 60 * 1000;
// Ändert sich ein Sensor der Pflege, hat der Server nach einer Quittung neu gerechnet; kurz danach lädt der Stand.
const BEFUND_NACHLADEN_MS = 1500;
// Im Sparbestand abgewählt: Die Werte fehlen, also steht statt leerer Kacheln der Weg zurück.
const T_SPARBESTAND = "Die Auswertung ist im Sparbestand abgewählt. Im Reiter „Wartung“, Karte „Abruf“, lässt sie sich wieder anwählen.";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

// Diese Kacheln sind ab Werk breit, bis der Nutzer sie schmal stellt.
const AB_WERK_BREIT = ["laufzeit"];

function svg(tag, attribute = {}, text) {
  const el = document.createElementNS(NS, tag);
  Object.entries(attribute).forEach(([name, wert]) => el.setAttribute(name, String(wert)));
  if (text !== undefined) el.textContent = text;
  return el;
}

const TITEL = {
  waermespeicher: "Wärmespeicher des Hauses",
  heizgrenze: "Gemessene Heizgrenze",
  raeume: "Räume am Ziel",
  naechte: "Nachtabsenkung",
  vorlauf: "Vorlauf unter Soll",
  laufzeit: "Brennerläufe",
  kesseltemperatur: "Höchste Kesseltemperatur",
  starts: "Wirkung der Automatik",
  energie: "Energie je Heizgradtag",
  pflege_reinigung: "Reinigung",
  pflege_hauptreinigung: "Hauptreinigung",
  pflege_wartung: "Wartung",
  pflege_asche: "Asche entleeren",
  pflege_ascheaustragung: "Ascheaustragung",
  pflege_jahresreinigung: "Jahresreinigung",
  pflege_kaminkehrer: "Kaminkehrer",
  pflege_verdampfer: "Verdampfer zuletzt gereinigt",
  abgas: "Abgastemperatur",
  abgasverlust: "Abgasverlust",
  brennstoff: "Vorrat",
  arbeitszahl: "Gütegrad gegenüber Bezug",
  wp_starts: "Starts je Stunde",
  wp_volumenstrom: "Volumenstrom unter Minimum",
  wp_eheizung: "E-Heizung in 24 Stunden",
  pufferlage: "Abstand zur Anforderung",
  strompreis: "Strompreis",
  heizkosten: "Heizkosten",
};

const HILFE_ABGAS =
  "Die Karte zeigt, ob sich am Wärmetauscher Belag bildet. Dann steigt die Abgastemperatur gegenüber den ersten 14 Tagen nach der letzten Hauptreinigung, beim LogWIN nach der Jahresreinigung. Beim LogWIN kostet jeder Millimeter Asche laut Windhager etwa 5\u202f% Brennstoff. Eine Reinigung entfernt den Belag.";

const HILFE_BRENNSTOFF =
  "Der Vorrat ist der Stand der letzten Befüllung minus dem Verbrauch seither. Stimmt er nicht mit dem Lager überein, trage den gezählten Vorrat ein. Beim LogWIN zählt jeder Anheizvorgang mit der eingestellten Füllmenge. Der LogWIN Klassik fasst 37\u202fkg Buche.";

const HILFE_LAGERSENSOR =
  "Den Vorrat misst der eigene Sensor am Lager. Bleibt drei Tage lang ein neuer Messwert aus, zieht HeatNexus vom letzten den Verbrauch ab. Passt der Vorrat nicht zum Lager, den Sensor in Home Assistant prüfen.";

const HILFE_WAERMEPUMPE =
  "Die Karte zeigt, ob die Wärmepumpe schlechter arbeitet als nach der letzten Reinigung des Verdampfers. Das Wetter ist herausgerechnet. Ab 10\u202f% Verlust erscheint ein Hinweis. Dann den Verdampfer auf Laub und Schmutz prüfen.";

const HILFE_PFLEGE =
  "Das Datum zeigt, wann die nächste Pflege voraussichtlich fällig ist. Die Steuerung zählt dafür die Betriebsstunden herunter. Nach der Meldung „Wartung“ hast du laut Windhager drei Monate Zeit. Springt der Zähler nach oben, gilt die Pflege als erledigt. Ohne Zähler gilt das Intervall der Bedienungsanleitung.";

// Statt `HILFE_PFLEGE`, solange bei eingeschaltetem `41/51` Streikbetrieb eine Reinigung fällig ist.
const HILFE_NOTBETRIEB =
  "Diese Reinigung ist fällig, und am Kessel ist der Streikbetrieb eingeschaltet. Bleibt sie liegen, taktet der Kessel im Notbetrieb. Das endet, sobald die Reinigung erledigt und am Kessel bestätigt ist.";

const HILFE_WARTUNG =
  "Die Wartung ist fällig, wenn der Zähler der Steuerung abläuft. Am Gas- und Ölkessel gelten zwölf Monate. Nach der Meldung „Wartung“ hast du laut Windhager drei Monate Zeit. Ein früheres Datum auf der Prüfplakette geht vor.";

const HILFE_ASCHEAUSTRAGUNG =
  "Der Kessel trägt die Asche nach einer festen Brennstoffmenge selbst aus, du musst nichts tun. Das Datum folgt aus dem Verbrauch der letzten 14 Tage.";

// Reinigung einer Wärmequelle nach Betriebsstunden, die HeatNexus selbst zählt.
const HILFE_LAUFZEIT =
  "HeatNexus zählt die Betriebsstunden bis zur nächsten Reinigung selbst. Trage den Rest einmal vom Gerät ein. Danach setzt „Erledigt“ ihn auf das volle Intervall. Zeiten ohne Home Assistant fehlen in der Zählung. Neuere FireWIN rechnen nach Brennstoffmenge, der Wert ist dann eine Näherung.";

const HILFE_LAUFLISTE =
  "Hier stehen die Brennerläufe mit Dauer und, soweit bekannt, dem Grund für Anforderung und Ende. An der BioWIN 2 ist ein Lauf gelb, der ohne bekannten Grund unter 60 Minuten dauerte. Bei einem Frostschutzstart begann die Zündung unter 12\u202f°C Kesseltemperatur.";

const HILFE_MINDESTTEMPERATUR =
  "Ein Hinweis erscheint auch, wenn der Kessel bei einem Brennerlauf lange nahe seiner Mindesttemperatur bleibt. Dauert das an, meldet die Steuerung „Kessel-Minimaltemperatur wird nicht erreicht“.";

const HILFE_VERDAMPFER =
  "Der Tag, an dem der Verdampfer zuletzt gereinigt wurde. Die Steuerung meldet dazu keinen Termin, deshalb trägst du ihn selbst ein. Laut Windhager setzen Laub und Schmutz die Lamellen zu. Die Auswertung vergleicht den Gütegrad der Wärmepumpe mit den ersten Tagen nach der Reinigung.";

const HILFE_KAMINKEHRER =
  "Vermerkt wird jeder Tag, an dem die Kaminkehrerfunktion lief. Frühere Einsätze kommen aus der Langzeitstatistik von Home Assistant, soweit sie dort stehen. Einen Termin gibt es dafür nicht.";

// So viele Einträge zeigt eine Liste offen; ältere stehen eingeklappt darunter.
const KURZLISTE = 5;

const HILFE = {
  waermespeicher:
    "Die Zahl ist die gemessene Auskühlzeit des Hauses. In dieser Zeit verliert ein Raum ohne Heizung knapp zwei Drittel seines Abstands zur Außentemperatur. Je größer sie ist, desto länger hält das Haus die Wärme.",
  heizgrenze:
    "Die Karte zeigt, bei welcher Außentemperatur der Heizkreis tatsächlich ein- und ausschaltet. Vorgesehen ist 1\u202fK unter und 1\u202fK über TA Heizbetrieb. Ein Wert erscheint, sobald der Heizkreis in der Übergangszeit mehrmals ein- und ausgeschaltet hat.",
  raeume:
    "Gezählt werden Heizstunden ohne Eingriff. Thermostate drosseln, sobald ein Raum warm ist; eine zu hohe Heizkurve zeigt sich deshalb kaum. Sonne und Öfen sind nicht herausgerechnet. Laut Windhager-Anleitung hilft bei zu hoher oder zu niedriger Raumtemperatur: Auslegungstemperatur und/oder Fußpunkt korrigieren oder Behaglichkeit.",
  naechte:
    "Die Karte zeigt, ob der Raum nachts in der Übergangszeit sein Absenkziel trifft. Ist er zu warm, verringere die Heizgrenze Absenkbetrieb. Ist er zu kalt, erhöhe sie. Ein Hinweis erscheint nur, wenn der Heizkreis in der Nacht geheizt hat.",
  vorlauf:
    "Gezählt werden Heizstunden, in denen der Vorlauf mehr als 3\u202fK unter seinem Soll bleibt. Es zählen die letzten 28 Heiztage. Mögliche Gründe: Puffer leer, Kessel nicht in Betrieb, Mischer am Anschlag, Wärme über eine Fernleitung.",
  laufzeit:
    "Die Karte zeigt, wie lange der Brenner je Start läuft, im Mittel der letzten 28 Heiztage. Eine Stunde oder mehr ist ein guter Wert. An der BioWIN 2 steht die Minimale Laufzeit ab Werk auf 60 Minuten, darunter erscheint ein Hinweis.",
  kesseltemperatur:
    "Die Kachel zeigt die höchste Kesseltemperatur, die ein Brennerlauf in den letzten 28 Heiztagen erreicht hat. An der BioWIN 2 erscheint ein Hinweis, wenn nach sieben Heiztagen kein Lauf 60\u202f°C erreicht hat. An der PuroWIN bleibt es bei der Messung.",
  starts:
    "Die Karte vergleicht die Brennerstarts in Wochen mit und ohne Eingriffe der Automatik. Ein Ergebnis erscheint, wenn der Unterschied größer ist als die übliche Schwankung. In den ersten Wochen kann es Zufall sein. Heizen Ofen, Solar oder ein zweiter Kessel mit, verfälscht das den Vergleich.",
  energie:
    "Die Karte zeigt, wie viel Wärme dieser Kessel je Gradtag erzeugt. Das Wetter ist herausgerechnet, Jahre lassen sich also vergleichen. Steigt der Wert bei gleicher Nutzung, braucht das Haus mehr Wärme. Wärme aus Wärmepumpe, Solar oder Ofen fehlt in der Zahl.",
  pflege_reinigung: HILFE_PFLEGE,
  pflege_hauptreinigung: HILFE_PFLEGE,
  pflege_wartung: HILFE_WARTUNG,
  pflege_asche: HILFE_PFLEGE,
  pflege_ascheaustragung: HILFE_ASCHEAUSTRAGUNG,
  pflege_jahresreinigung: HILFE_PFLEGE,
  pflege_kaminkehrer: HILFE_KAMINKEHRER,
  pflege_verdampfer: HILFE_VERDAMPFER,
  abgas: HILFE_ABGAS,
  abgasverlust: HILFE_ABGAS,
  brennstoff: HILFE_BRENNSTOFF,
  arbeitszahl: HILFE_WAERMEPUMPE,
  wp_starts:
    "Gezählt werden die Starts der Wärmepumpe innerhalb von 60 Minuten, aus den Startzählern der Steuerung. Die Kachel zeigt den höchsten Wert der letzten 14 Tage. Häufige Starts belasten den Verdichter. Die Kachel erscheint nur, wenn HeatNexus die Zähler ohnehin abruft.",
  wp_volumenstrom:
    "Gemessen wird, wie lange der Volumenstrom bei laufender Wärmepumpe deutlich unter dem aktuellen Mindestvolumenstrom der Steuerung liegt. Die Kachel zeigt die längste Dauer am Stück in den letzten 14 Tagen. Sie erscheint nur, wenn HeatNexus beide Werte ohnehin abruft.",
  wp_eheizung:
    "Gezählt wird, wie lange die E-Heizung in den jeweils letzten 24 Stunden gelaufen ist. Die Kachel zeigt den höchsten Wert der letzten 14 Tage. Läuft die E-Heizung lange, deckt die Wärmepumpe den Bedarf nicht allein oder arbeitet nicht richtig. Dann ihre Funktion prüfen lassen.",
  pufferlage:
    "Die Karte zeigt, unter welcher Temperatur oben der Puffer Wärme anfordert. Hat er gerade keinen Sollwert, steht dort die Schwelle, die bei einer Anforderung gilt. Der Trend zeigt, wie sich die Temperatur oben in der letzten halben Stunde geändert hat.",
};

const HILFE_BEOBACHTUNG =
  "Nur Beobachtung: gemessene Werte, keine Empfehlung. Die Auswertung ändert nichts an der Anlage. Ein Tipp auf eine Kachel zeigt die Einzelheiten. Oben stehen die Kennwerte mit Hinweis; ein Tipp führt zur Kachel. Mit dem Auge blendest du einen Hinweis für dich aus.";

// Welcher Abschnitt des Servers in welcher Gruppe steht, und wie die Gruppe heißt.
const GRUPPE = { haus: "heizkreis", heizkreis: "heizkreis", kessel: "kessel", abgas: "kessel", puffer: "puffer", waermepumpe: "waermepumpe", pflege: "pflege", brennstoff: "brennstoff", strom: "strom" };
const GRUPPENTITEL = { heizkreis: "Heizkreis", kessel: "Kessel", puffer: "Puffer", waermepumpe: "Wärmepumpe", pflege: "Pflege", brennstoff: "Brennstoff", strom: "Strom" };
// Gruppen des Reiters Auswertung; Pflege und Brennstoff stehen im Reiter Wartung.
const AUSWERTUNG = ["heizkreis", "kessel", "puffer", "waermepumpe"];
// Reiter, die Kacheln aus dem Stand der Auswertung zeigen und nach dem Laden neu entstehen.
const MIT_KACHELN = ["befund", "wartung"];
// So viele Stücke zeigt eine Spur einzeln; darüber fasst sie zusammen, und das Fenster zeigt jeden Tag als Bild.
const SPUR_STUECKE = 12;

/** Die Zeichenfläche eines Bilds in Prozent seiner `viewBox`; nur dort steht der Strich. */
function zeichenflaeche([breite, hoehe], [x0, x1, y0, y1]) {
  return { links: (x0 / breite) * 100, rechts: ((breite - x1) / breite) * 100, oben: (y0 / hoehe) * 100, unten: ((hoehe - y1) / hoehe) * 100 };
}

export const BefundMixin = (Basis) =>
  class extends Basis {
    _befundLaden() {
      if (this._befundLaeuft) return;
      const vorher = this._befund;
      let gescheitert = 0;
      // Auch ein Wurf beim Aufruf landet so im Fehlerzweig statt im Aufbau der Seite.
      this._befundLaeuft = Promise.resolve()
        .then(() => this._abrufen("heatnexus/befund"))
        .then((daten) => {
          this._befund = (daten && daten.anlagen) || {};
          this._befundZeit = Date.now();
          this._abrufGelungen("befund");
        })
        .catch((err) => {
          console.warn("HeatNexus: Befund konnte nicht geladen werden", err);
          // Der letzte Stand bleibt stehen; ohne ihn fände auch das Beobachten der Pflege nichts mehr.
          this._befund = vorher;
          gescheitert = this._nochmalSpaeter("befund", () => this._befundLaden());
        })
        .finally(() => {
          this._befundLaeuft = null;
          if (!this._abgebaut && !this._zeitgeberListe.has(this._befundTakt)) {
            this._befundTakt = this._takt(() => this._befundAltern(), BEFUND_PRUEFEN_MS);
          }
          if (this._befundUeberholt || this._befundNochmal) {
            // Nach eigenem Schreiben bleibt der gezeigte Stand stehen, bis der nächste Abruf den neuen bringt.
            this._befund = this._befundUeberholt ? undefined : vorher;
            this._befundUeberholt = this._befundNochmal = false;
            this._befundLaden();
            return;
          }
          this._vorgaengePruefen();
          this._befundFensterNeu();
          this._imBlickAlle();
          // Ein unveränderter Stand baut die Seite nicht neu, sonst spränge sie; ohne Stand zeigt nur der erste Fehlschlag etwas Neues.
          const neu = vorher ? !this._inhaltGleich(vorher, this._befund) : gescheitert <= 1;
          if (MIT_KACHELN.includes(this._reiter) && neu) {
            this._gebaut = false;
            this._zeichnen();
          } else if (this._reiter === "automatik" && !this._automatikBearbeitet && !this._befundAndererDialog()) {
            this._automatikNeuZeichnen();
          } else if (this._reiter === "hilfe") {
            this._aktualisieren();
          }
          this._hilfeZielZeigen();
        });
    }

    /** Nach eigenem Schreiben oder dem ersten Einlesen laden; ein laufender Abruf trägt noch den alten Stand, ihm folgt gleich ein zweiter. */
    _befundNachSchreiben() {
      this._befundNochmal = Boolean(this._befundLaeuft);
      this._befundLaden();
    }

    /** Den Stand holen, wenn er fehlt oder alt ist; nach einem Fehlschlag kommt der nächste Versuch von selbst. */
    _befundBrauchen() {
      if (this._versuchWartet("befund")) return;
      if (this._befund === undefined || Date.now() - (this._befundZeit || 0) > BEFUND_TAKT_MS) this._befundLaden();
    }

    /** Auf einem dauernd offenen Bildschirm den Stand erneuern: Preis und Kosten gelten nur für ihre Stunde. */
    _befundAltern() {
      if (document.visibilityState === "hidden" || this._einstellungenOffen() || this._anordnen || this._befundAndererDialog()) return;
      const gezeigt = MIT_KACHELN.includes(this._reiter) || this._reiter === "automatik" || (this._imBlickKarten || []).length;
      if (gezeigt && !this._versuchWartet("befund") && Date.now() - (this._befundZeit || 0) > BEFUND_TAKT_MS) this._befundLaden();
    }

    /** Geänderte Einstellungen machen den Stand ungültig; auch einen, der gerade unterwegs ist. */
    _befundVerwerfen() {
      this._befund = undefined;
      this._befundUeberholt = Boolean(this._befundLaeuft);
    }

    /** Den Stand nach einer Pause neu laden; ein wartender Auftrag genügt, ein abgebautes Panel braucht keinen. */
    _befundSpaeter(ms) {
      if (this._abgebaut || this._zeitgeberListe.has(this._befundNachladen)) return;
      this._befundNachladen = this._zeitgeber(() => this._befundLaden(), ms);
    }

    /** Die Sensoren der Pflege im geladenen Stand, je mit ihrer Eingabe. */
    _befundPflegeEntitaeten() {
      const abschnitte = Object.values(this._befund || {}).flatMap((stand) => stand.abschnitte || []);
      return abschnitte
        .filter((abschnitt) => abschnitt.art === "pflege")
        .flatMap((abschnitt) => abschnitt.befunde.flatMap((b) => [b.entity, (b.eingabe || {}).entity]))
        .filter(Boolean);
    }

    /**
     * Hat sich ein Sensor der Pflege geändert, lädt der Stand nach kurzer Pause neu, statt bis zum Takt zu warten.
     * Eine Lieferung lädt der eigene Dialog nach dem Speichern selbst.
     */
    _befundBeobachten(alt, neu) {
      if (!this._befund || this._zeitgeberListe.has(this._befundNachladen) || alt.states === neu.states) return;
      const zustand = (states, kennung) => ((states || {})[kennung] || {}).state;
      const geaendert = this._befundPflegeEntitaeten().some((kennung) => zustand(alt.states, kennung) !== zustand(neu.states, kennung));
      if (geaendert) this._befundSpaeter(BEFUND_NACHLADEN_MS);
    }

    /** Ob außer dem Fenster eines Kennwerts noch ein Dialog offen ist. */
    _befundAndererDialog() {
      const eigener = this._befundOffen && this._befundOffen.dialog.parentNode;
      return [...this.shadowRoot.querySelectorAll(".schleier")].some((schleier) => schleier !== eigener);
    }

    /** Ganze Zahlen ohne Nachkommastelle, sonst wie in der Automatik. */
    _befundZahl(wert, stellen = 1) {
      // 0,57 × 100 ergibt 56,99999999999999.
      const glatt = wert === null ? null : Math.round(Number(wert) * 1e6) / 1e6;
      if (glatt === null || Number.isNaN(glatt)) return zahl(null);
      return this._festeZahl(glatt, Number.isInteger(glatt) ? 0 : stellen);
    }

    /** Menge je Tag mit drei Nachkommastellen; `_dezimal` hielte sie ab 1 für Tausender. */
    _lagermenge(wert) {
      return this._zahlText(wert, Number.isInteger(Number(wert)) ? 0 : 3);
    }

    /** Tag, Monat und Jahr in der Sprache des Panels. */
    _kalenderdatum(datum) {
      return kalenderdatumText(datum, this._hass, this._panelSprache());
    }

    /** Tag und Monat in der Sprache des Panels. */
    _kurzdatum(datum) {
      return kurzdatumText(datum, this._hass, this._panelSprache());
    }

    /** Eine Pflege, deren Betriebsstunden HeatNexus selbst zählt; ohne Rest kennt nur die Eingabe sie. */
    _befundNachLaufzeit(b) {
      // Auch „Wirkung der Automatik“ führt `laufzeit`, dort als Vergleich.
      return b.art.startsWith("pflege_") && Boolean((b.angaben || {}).laufzeit || (b.eingabe || {}).rest);
    }

    _befundTitel(b) {
      return this._t(TITEL[b.art] || b.art);
    }

    _befundHilfe(b) {
      if (b.art === "strompreis") return this._spHilfe(b);
      if (b.art === "heizkosten") return this._hkHilfe();
      if (b.art === "brennstoff" && (b.angaben || {}).gemessen) return this._t(HILFE_LAGERSENSOR);
      if (this._befundNachLaufzeit(b)) return this._t(HILFE_LAUFZEIT);
      if ((b.angaben || {}).notbetrieb) return this._t(HILFE_NOTBETRIEB);
      const texte = [HILFE[b.art], ((b.angaben || {}).laufliste || []).length ? HILFE_LAUFLISTE : null];
      const einstellungen = (b.vergleich || {}).einstellungen || [];
      if (b.art === "kesseltemperatur" && einstellungen.length) texte.push(HILFE_MINDESTTEMPERATUR);
      const hilfe = texte.filter(Boolean).map((text) => this._t(text)).join(" ");
      if (!hilfe || !einstellungen.length) return hilfe;
      const liste = einstellungen.map(([name, wert, einheit]) => `${name} ${this._befundZahl(wert)}${einheit ? `\u202f${einheit}` : ""}`).join(", ");
      return `${hilfe} ${this._tMit("Eingestellt an der Steuerung: {liste}.", { liste })}`;
    }

    /** Unter „Alle“ ein gemeinsamer Stand über alle Anlagen, wie in der Automatik. */
    _befundAlle() {
      this._hilfe = (this._anlagen()[0] || {}).hilfe || {};
      return this._raster({ id: "alle" }, this._befundReiter(null), "Für keine Anlage liegt eine Auswertung vor.");
    }

    /**
     * Die Stände aller Anlagen zu einem zusammenfassen: jeder Abschnitt mit seiner Anlage, das
     * früheste „Daten seit“. Der Verweis auf den fremden Kessel entfällt, sobald ein Kessel dabei ist.
     */
    _befundGesamt() {
      const staende = this._anlagen()
        .map((anlage) => [anlage, this._befund[anlage.id]])
        .filter(([, stand]) => stand);
      if (!staende.length) return null;
      const mehrere = staende.length > 1;
      const mitKessel = staende.some(([, stand]) => stand.abschnitte.some((a) => a.art === "kessel"));
      const lage = { seit: null };
      const abschnitte = [];
      staende.forEach(([anlage, stand]) => {
        if (stand.lage.seit && (!lage.seit || stand.lage.seit < lage.seit)) lage.seit = stand.lage.seit;
        stand.abschnitte.forEach((abschnitt) => {
          if (abschnitt.art === "waermeerzeuger" && mitKessel && mehrere) return;
          abschnitte.push({ ...abschnitt, anlage: mehrere ? anlage.name || "" : "", anlageId: anlage.id, anlagenname: anlage.name || "" });
        });
      });
      return { lage, abschnitte };
    }

    /** Die Gruppen einer Anlage für einen anderen Reiter; lädt den Stand, wenn er fehlt oder alt ist. */
    _befundGruppenVon(anlage, arten) {
      this._befundBrauchen();
      const stand = this._befundStand(anlage);
      return stand ? this._befundGruppen(stand.abschnitte, arten).filter((gruppe) => gruppe.stellen.length) : [];
    }

    /** Der Stand einer Anlage mit ihrer Kennung an jedem Abschnitt. */
    _befundStand(anlage) {
      const stand = (this._befund || {})[anlage.id];
      if (!stand) return null;
      const abschnitte = stand.abschnitte.map((abschnitt) => ({ ...abschnitt, anlage: "", anlageId: anlage.id, anlagenname: anlage.name || "" }));
      return { lage: stand.lage, abschnitte };
    }

    /**
     * Die Abschnitte zu Gruppen fassen: Haus und Heizkreis eines Heizkreises, Kessel und Abgas
     * eines Kessels, sonst je Gerät. Eine Gruppe trägt Art, Namen und ihre Kennwerte.
     */
    _befundGruppen(abschnitte, arten) {
      const gruppen = [];
      const jeSchluessel = new Map();
      const abgase = new Map();
      abschnitte.filter((a) => a.art === "abgas").forEach((a) => abgase.set(a.anlageId, (abgase.get(a.anlageId) || 0) + 1));
      abschnitte.forEach((abschnitt) => {
        if (abschnitt.art === "waermeerzeuger") {
          if (arten.includes("kessel")) gruppen.push({ art: "verweis", anlage: abschnitt.anlage, stellen: [] });
          return;
        }
        const art = GRUPPE[abschnitt.art];
        if (!art || !arten.includes(art)) return;
        // Ein einzelner Abgaswächter gehört zum Kessel der Anlage; mehrere stehen je Gerät.
        const zumKessel = art === "kessel" && (abschnitt.art === "kessel" || abgase.get(abschnitt.anlageId) === 1);
        const schluessel = `${abschnitt.anlageId}|${art}|${zumKessel ? "" : abschnitt.kennung}`;
        let gruppe = jeSchluessel.get(schluessel);
        if (!gruppe) {
          gruppe = { art, kennung: schluessel, anlage: abschnitt.anlage, anlageId: abschnitt.anlageId, name: "", stellen: [] };
          jeSchluessel.set(schluessel, gruppe);
          gruppen.push(gruppe);
        }
        // Der Kesselabschnitt heißt wie die Anlage; den Namen bringt das Gerät mit.
        if (abschnitt.art !== "kessel" || abschnitt.titel !== abschnitt.anlagenname) gruppe.name = gruppe.name || abschnitt.titel;
        abschnitt.befunde.forEach((b) => gruppe.stellen.push({ abschnitt, b, anlageId: abschnitt.anlageId, gruppe: schluessel }));
      });
      gruppen.forEach((gruppe) => gruppe.stellen.forEach((stelle) => (stelle.ort = this._befundOrt(gruppe))));
      return gruppen;
    }

    /** „Anlage · Heizkreis Name“; das Wort der Art entfällt, wenn der Name es schon trägt. */
    _befundOrt(gruppe) {
      const titel = this._t(gruppe.alle ? "Alle Heizkreise" : GRUPPENTITEL[gruppe.art] || "");
      const name = gruppe.name || "";
      const teil = name.toLowerCase().includes(titel.toLowerCase()) ? name : [titel, name].filter(Boolean).join(" ");
      return [gruppe.anlage, teil].filter(Boolean).join(" · ");
    }

    /**
     * Fehlt ein Kennwert an jedem Heizkreis einer Anlage aus demselben Grund, steht er einmal in
     * der Gruppe „Alle Heizkreise“ hinter ihnen statt in jeder Gruppe. Ausgeblendete Heizkreise zählen nicht mit.
     */
    _befundGemeinsam(gruppen, versteckt = new Set()) {
      const ergebnis = [...gruppen];
      const anlagen = [...new Set(gruppen.filter((g) => g.art === "heizkreis").map((g) => g.anlageId))];
      anlagen.forEach((anlageId) => {
        const kreise = ergebnis.filter((g) => g.art === "heizkreis" && g.anlageId === anlageId && !versteckt.has(g.kennung));
        if (kreise.length < 2) return;
        const leer = (gruppe) => gruppe.stellen.filter((s) => this._befundLeer(s.b));
        const gemeinsam = leer(kreise[0]).filter((erste) =>
          kreise.every((gruppe) => leer(gruppe).some((s) => s.b.art === erste.b.art && this._befundGrundKurz(s.b) === this._befundGrundKurz(erste.b)))
        );
        if (!gemeinsam.length) return;
        const arten = new Set(gemeinsam.map((s) => s.b.art));
        const alle = { art: "heizkreis", alle: true, kennung: `${anlageId}|heizkreis|*alle`, anlage: kreise[0].anlage, anlageId, name: "", stellen: [] };
        alle.stellen = gemeinsam.map((s) => ({ ...s, ort: this._befundOrt(alle) }));
        kreise.forEach((gruppe) => (gruppe.stellen = gruppe.stellen.filter((s) => !(arten.has(s.b.art) && this._befundLeer(s.b)))));
        ergebnis.splice(ergebnis.indexOf(kreise[kreise.length - 1]) + 1, 0, alle);
      });
      return ergebnis.filter((gruppe) => gruppe.art === "verweis" || gruppe.stellen.length);
    }

    /** Karten für das Raster: eine Karte mit allen Kennwerten als Kacheln; ohne Anlage alle zusammen. */
    _befundReiter(anlage) {
      if (anlage && this._sparbestandAus(anlage).includes("befund")) {
        return [{ id: "befund", titel: "Auswertung", knoten: this._befundHinweis(T_SPARBESTAND) }];
      }
      if (this._befund === undefined) {
        this._befundBrauchen();
        return [{ id: "befund", titel: "Auswertung", knoten: this._befundHinweis(this._ladetext("befund", "Die Auswertung lädt …")) }];
      }
      this._befundBrauchen();
      const stand = anlage ? this._befundStand(anlage) : this._befundGesamt();
      if (!stand) return [];
      const gruppen = this._befundGruppen(stand.abschnitte, AUSWERTUNG);
      const preise = this._spKarten(anlage);
      if (!gruppen.length) return preise;
      return [
        ...preise,
        { id: "befund-lage", titel: "Auswertung", knoten: this._befundKarte(stand.lage, gruppen), breite: 2, voll: true },
        { id: "befund-aenderungen", titel: "An der Anlage geändert", knoten: this._aenderungskarte(anlage), breite: 2 },
      ];
    }

    _befundHinweis(text) {
      const karte = this._karte(this._t("Auswertung"));
      karte.appendChild(this._hinweisKnoten(this._t(text)));
      return karte;
    }

    /** Die Karte „Auswertung“: im Kopf „Daten seit“, darunter je Gruppe die Kacheln mit Ergebnis, zuletzt eingeklappt die übrigen. */
    _befundKarte(lage, gruppen) {
      const karte = this._karte(this._t("Auswertung"), this._t(HILFE_BEOBACHTUNG));
      karte.classList.add("befund-karte", "mit-seit");
      const kopf = karte.querySelector(".kartenkopf");
      const seit = lage.seit ? this._tMit("Daten seit {datum}", { datum: this._kalenderdatum(lage.seit) }) : this._t("Sammelt seit dem Start");
      const hilfe = kopf.querySelector(".fragezeichen");
      // Ausgeblendete Gruppen zählen nicht mit; beim Bearbeiten stehen sie blass an ihrem Platz.
      const versteckt = this._befundGruppenVersteckt();
      const alle = this._befundErgebnisZuerst(this._befundGemeinsam(gruppen, versteckt));
      const sichtbar = alle.filter((gruppe) => !versteckt.has(gruppe.kennung));
      const stellen = sichtbar.flatMap((gruppe) => gruppe.stellen);
      kopf.insertBefore(knoten("span", "befund-seit", seit), hilfe);
      const kopfzahl = this._befundKopfzahl(stellen);
      if (kopfzahl) kopf.insertBefore(kopfzahl, hilfe);
      const gezeigt = this._anordnen ? alle : sichtbar;
      if (this._anordnen) kopf.insertBefore(this._befundAlleBreit(gezeigt.flatMap((gruppe) => gruppe.stellen)), hilfe);
      const band = this._befundBand(sichtbar);
      if (band) karte.appendChild(band);
      // Beim Anordnen steht jede Kachel an ihrem Platz, sonst die ohne Ergebnis gesammelt am Ende.
      const teil = (passt) => gezeigt.map((gruppe) => ({ ...gruppe, stellen: gruppe.stellen.filter(passt) })).filter((gruppe) => gruppe.stellen.length);
      const zeigt = (s) => this._anordnen || this._befundZeigtEtwas(s.b);
      const raster = this._befundRaster([...teil(zeigt), ...gezeigt.filter((gruppe) => gruppe.art === "verweis")], versteckt);
      const ohne = teil((s) => !zeigt(s));
      if (ohne.length) {
        if (raster.children.length) karte.appendChild(raster);
        karte.appendChild(this._befundOhneErgebnis(ohne, versteckt, !stellen.some(zeigt)));
        return karte;
      }
      if (!raster.children.length) raster.appendChild(knoten("div", "befund-leise", this._t("Alle Gruppen sind ausgeblendet. Unter „Anordnung“ lassen sie sich wieder einblenden.")));
      karte.appendChild(raster);
      return karte;
    }

    /** Jede Gruppe ist ein Feld; eine mit drei oder mehr Kacheln belegt zwei Spalten. */
    _befundRaster(gruppen, versteckt) {
      const raster = knoten("div", "befund-gruppen");
      gruppen.forEach((gruppe) => {
        const feld = knoten("div", gruppe.art === "verweis" ? "befund-gruppe befund-ganz" : "befund-gruppe");
        feld.classList.toggle("versteckt", versteckt.has(gruppe.kennung));
        feld.classList.toggle("weit", gruppe.stellen.reduce((summe, stelle) => summe + (this._befundIstBreit(stelle) ? 2 : 1), 0) > 2);
        feld.append(...this._befundGruppenteile(gruppe, versteckt.has(gruppe.kennung), { breite: true }));
        raster.appendChild(feld);
      });
      return raster;
    }

    /** Ob eine Kachel mehr zeigt als den Grund des Fehlens: ein Ergebnis oder schon die ersten Brennerläufe. */
    _befundZeigtEtwas(b) {
      return !this._befundLeer(b) || Boolean(this._spurLaeufe(b));
    }

    /** Die Kennwerte ohne Ergebnis unter einer Klappzeile; ohne Wahl des Nutzers offen, solange es noch gar kein Ergebnis gibt. */
    _befundOhneErgebnis(gruppen, versteckt, offen) {
      const zahlOhne = gruppen.reduce((summe, gruppe) => summe + gruppe.stellen.length, 0);
      const liste = knoten("details", "es-klappliste befund-ohneliste");
      liste.open = this._einstellungen().kennwerte_offen ?? offen;
      const kopf = knoten("summary");
      kopf.append(
        knoten("span", null, this._tMit(zahlOhne === 1 ? "{n} Kennwert noch ohne Ergebnis" : "{n} Kennwerte noch ohne Ergebnis", { n: zahlOhne })),
        this._symbolKnoten("mdi:chevron-down", "pfeil")
      );
      kopf.addEventListener("click", () => this._befundOhneMerken(!liste.open));
      liste.append(kopf, this._befundRaster(gruppen, versteckt));
      return liste;
    }

    /** Ob die Klappzeile offen ist, je Nutzer speichern; neu gebaut wird nichts, die Zeile klappt der Browser. */
    _befundOhneMerken(offen) {
      this._anordnung = { ...this._anordnung, einstellungen: { ...this._einstellungen(), kennwerte_offen: offen } };
      this._einstellungSenden({ kennwerte_offen: offen }, "Die Einstellung konnte nicht gespeichert werden.");
    }

    /** Die Gruppen der Auswertung, die der Nutzer ausgeblendet hat. */
    _befundGruppenVersteckt() {
      return new Set(this._einstellungen().gruppen_versteckt || []);
    }

    _befundGruppeUmschalten(kennung) {
      const versteckt = this._befundGruppenVersteckt();
      if (versteckt.has(kennung)) versteckt.delete(kennung);
      else versteckt.add(kennung);
      this._einstellungSetzen({ gruppen_versteckt: [...versteckt].slice(-GRUPPEN_MAX) }, "Die ausgeblendeten Gruppen konnten nicht gespeichert werden.");
    }

    /** Kennung einer Kachel über alle Anlagen: Anlage, Anlagenteil und Art. */
    _befundKachelKennung(stelle) {
      return `${stelle.anlageId}|${this._befundKennung(stelle)}`;
    }

    /** Gruppen mit einem Ergebnis vor denen, in denen noch jeder Kennwert fehlt; sonst bleibt die Reihenfolge. */
    _befundErgebnisZuerst(gruppen) {
      const ohne = (gruppe) => gruppe.stellen.every((s) => this._befundLeer(s.b));
      return [...gruppen.filter((gruppe) => !ohne(gruppe)), ...gruppen.filter(ohne)];
    }

    /** Ob eine Kachel der Auswertung breit steht: die Wahl des Nutzers, sonst die Vorgabe ihrer Art. */
    _befundIstBreit(stelle) {
      const { kacheln_breit: breit = [], kacheln_schmal: schmal = [] } = this._einstellungen();
      const kennung = this._befundKachelKennung(stelle);
      return breit.includes(kennung) || (AB_WERK_BREIT.includes(stelle.b.art) && !schmal.includes(kennung));
    }

    /** Gespeichert wird nur, was von der Vorgabe abweicht: breite Kacheln und schmale, die ab Werk breit sind. */
    _befundBreiteSetzen(stellen, breit) {
      const einstellungen = this._einstellungen();
      const breite = new Set(einstellungen.kacheln_breit || []);
      const schmale = new Set(einstellungen.kacheln_schmal || []);
      stellen.forEach((stelle) => {
        const kennung = this._befundKachelKennung(stelle);
        breite.delete(kennung);
        schmale.delete(kennung);
        if (breit !== AB_WERK_BREIT.includes(stelle.b.art)) (breit ? breite : schmale).add(kennung);
      });
      const liste = (menge) => [...menge].slice(-KACHELN_BREIT_MAX);
      this._einstellungSetzen({ kacheln_breit: liste(breite), kacheln_schmal: liste(schmale) }, "Die Breite der Kacheln konnte nicht gespeichert werden.");
    }

    /** „Alle breiter“, solange eine Kachel schmal ist; sonst „Alle schmal“. */
    _befundAlleBreit(stellen) {
      const breit = stellen.length > 0 && stellen.every((stelle) => this._befundIstBreit(stelle));
      const taste = knoten("button", "befund-plus befund-allebreit");
      taste.type = "button";
      taste.append(this._symbolKnoten(breit ? "mdi:arrow-collapse-horizontal" : "mdi:arrow-expand-horizontal"), knoten("span", null, this._t(breit ? "Alle schmal" : "Alle breiter")));
      taste.dataset.breite = "alle";
      taste.addEventListener("click", () => {
        this._tastaturFokus = '[data-breite="alle"]';
        this._befundBreiteSetzen(stellen, !breit);
      });
      return taste;
    }

    /** In der Anordnung trägt eine Kachel an der Ecke die Taste für ihre Breite. */
    _befundBreitenhuelle(stelle, kachel, breit) {
      const huelle = knoten("div", `befund-kachelhuelle${breit ? " breit" : ""}`);
      const titel = breit ? "Schmaler" : "Breiter";
      const taste = knoten("button", "befund-weg befund-breite");
      taste.type = "button";
      taste.title = this._t(titel);
      taste.setAttribute("aria-label", `${this._t(titel)}: ${kachel.querySelector(".befund-kachelname").textContent}`);
      taste.setAttribute("aria-pressed", String(breit));
      taste.appendChild(this._symbolKnoten(breit ? "mdi:arrow-collapse-horizontal" : "mdi:arrow-expand-horizontal"));
      const kennung = this._befundKachelKennung(stelle);
      taste.dataset.breite = kennung;
      taste.addEventListener("click", () => {
        this._tastaturFokus = `[data-breite="${kennung}"]`;
        this._befundBreiteSetzen([stelle], !breit);
      });
      huelle.append(kachel, taste);
      return huelle;
    }

    /** Wie viele Kennwerte einen Hinweis tragen, ohne ausgeblendete; ohne Hinweis nichts. */
    _befundKopfzahl(stellen) {
      const versteckt = this._befundHinweiseVersteckt();
      const hinweise = stellen.filter((s) => this._befundZaehltAlsHinweis(s, versteckt)).length;
      if (!hinweise) return null;
      const marke = knoten("span", "befund-kopfzahl");
      const text = this._tMit(hinweise === 1 ? "{n} Hinweis" : "{n} Hinweise", { n: hinweise });
      marke.append(knoten("i", "befund-punkt st-hinweis"), knoten("span", null, text));
      return marke;
    }

    /** Name der Gruppe und ihre Kacheln: erst die mit Wert, dann die ohne Ergebnis; in der Auswertung mit `breite`. */
    _befundGruppenteile(gruppe, versteckt = false, { breite = false } = {}) {
      if (gruppe.art === "verweis") return [this._befundVerweis(gruppe)];
      const kacheln = knoten("div", "befund-kacheln");
      const mitWert = gruppe.stellen.filter((s) => !this._befundLeer(s.b));
      const ohne = gruppe.stellen.filter((s) => this._befundLeer(s.b));
      [...mitWert, ...ohne].forEach((stelle) => {
        const breit = breite && this._befundIstBreit(stelle);
        const kachel = this._befundKachel(stelle, null, { breit });
        kacheln.appendChild(breite && this._anordnen ? this._befundBreitenhuelle(stelle, kachel, breit) : kachel);
      });
      const name = this._befundGruppenname(gruppe);
      return [this._anordnen && gruppe.kennung ? this._befundGruppenrahmen(gruppe, name, versteckt) : name, kacheln];
    }

    /** Beim Bearbeiten steht der Name im selben Rahmen wie ein Reiter, mit dem Auge darin. */
    _befundGruppenrahmen(gruppe, name, versteckt) {
      const zeile = knoten("div", "befund-gruppenkopf");
      const rahmen = knoten("div", "befund-gruppenrahmen");
      const titel = versteckt ? "Gruppe einblenden" : "Gruppe ausblenden";
      const auge = knoten("button", "befund-gruppenauge");
      auge.type = "button";
      auge.title = this._t(titel);
      auge.setAttribute("aria-label", `${this._t(titel)}: ${name.textContent}`);
      auge.appendChild(this._symbolKnoten(versteckt ? "mdi:eye-off-outline" : "mdi:eye-outline"));
      auge.dataset.gruppe = gruppe.kennung;
      auge.addEventListener("click", () => {
        this._tastaturFokus = `[data-gruppe="${gruppe.kennung}"]`;
        this._befundGruppeUmschalten(gruppe.kennung);
      });
      rahmen.append(name, knoten("span", "trenner"), auge);
      zeile.appendChild(rahmen);
      if (versteckt) zeile.appendChild(knoten("span", "befund-leise", this._t("ausgeblendet")));
      return zeile;
    }

    /** Art und Name der Gruppe; unter „Alle“ steht die Anlage davor. */
    _befundGruppenname(gruppe) {
      const zeile = knoten("div", "befund-gruppenname");
      if (gruppe.anlage) {
        const anlage = knoten("span", "karten-anlage", gruppe.anlage);
        anlage.dataset.roh = "";
        zeile.appendChild(anlage);
      }
      const titel = this._t(gruppe.alle ? "Alle Heizkreise" : GRUPPENTITEL[gruppe.art] || "");
      const name = gruppe.name || "";
      if (!name.toLowerCase().includes(titel.toLowerCase())) zeile.appendChild(knoten("span", null, titel));
      if (name) {
        const eigen = knoten("span", "befund-eigenname", name);
        eigen.dataset.roh = "";
        zeile.appendChild(eigen);
      }
      return zeile;
    }

    /** Ohne eigenen Kessel steht an seiner Stelle eine gestrichelte Zeile mit dem Verweis. */
    _befundVerweis(gruppe) {
      const zeile = knoten("div", "zp-ohne-fenster befund-ohne befund-verweis");
      if (gruppe.anlage) {
        const anlage = knoten("span", "karten-anlage", gruppe.anlage);
        anlage.dataset.roh = "";
        zeile.appendChild(anlage);
      }
      zeile.append(
        knoten("b", null, this._t("Wärmeerzeuger")),
        knoten("span", null, this._t("Diese Anlage hat keinen eigenen Kessel. Kessel und Energie stehen bei der Anlage, die die Wärme liefert."))
      );
      return zeile;
    }

    /**
     * Die Kennwerte eines Heizkreises im Reiter Automatik: dieselben Kacheln wie in der
     * Auswertung, soweit sie ein Ergebnis haben, dazu der Sprung dorthin.
     */
    _befundKompakt(kreis) {
      this._befundBrauchen();
      const anlage = this._anlagen().find((a) => a.id === kreis.anlage_id) || { id: kreis.anlage_id, name: "" };
      const stand = this._befundStand(anlage);
      if (!stand) return null;
      const eigene = stand.abschnitte.filter((a) => a.kennung === kreis.heizkreis);
      const [gruppe] = this._befundGruppen(eigene, ["heizkreis"]);
      if (!gruppe || !gruppe.stellen.length) return null;
      const mitErgebnis = gruppe.stellen.filter((s) => this._befundZeigtEtwas(s.b));
      if (mitErgebnis.length) gruppe.stellen = mitErgebnis;
      const kachel = knoten("div", "automatik-wert breit befund-kompakt");
      const kopf = knoten("div", "befund-kompakt-kopf");
      const seit = stand.lage.seit ? this._tMit("Daten seit {datum}", { datum: this._kalenderdatum(stand.lage.seit) }) : "";
      const alle = knoten("button", "befund-sprung", this._t("Alle Kennwerte"));
      alle.type = "button";
      alle.addEventListener("click", () => this._befundOeffnen());
      kopf.append(knoten("div", "titel", this._t("Auswertung")), knoten("span", "befund-leise", seit), alle);
      kachel.append(kopf, this._befundGruppenteile(gruppe)[1]);
      return kachel;
    }

    _befundOeffnen() {
      this._reiter = "befund";
      this._gebaut = false;
      this._zeichnen();
    }

    /** Die gemessene Heizgrenze gegen die eingestellte, als kurzes Urteil. */
    _befundUrteil(b) {
      const ab = (b.angaben || {}).abweichung;
      if (ab === undefined || ab === null) return this._t("Ohne eingestellte Heizgrenze kein Vergleich.");
      if (b.status !== "hinweis") return this._t("passt zur Einstellung");
      const seite = (b.angaben || {}).seite;
      const k = (((b.angaben || {}).seiten || {})[seite]) ?? ab;
      const texte = seite === "ein"
        ? ["Einschaltpunkt {k}\u202fK unter der Einstellung", "Einschaltpunkt {k}\u202fK über der Einstellung"]
        : ["Ausschaltpunkt {k}\u202fK unter der Einstellung", "Ausschaltpunkt {k}\u202fK über der Einstellung"];
      return this._tMit(k < 0 ? texte[0] : texte[1], { k: this._befundZahl(Math.abs(k)) });
    }

    _befundStufe(stufe) {
      return this._t({ sammelt: "sammelt", vorlaeufig: "vorläufig", belastbar: "belastbar" }[stufe] || stufe);
    }

    /** Räume und Hausmodell entstehen in der Automatik. */
    _befundOeffneAutomatik() {
      this._reiter = "automatik";
      this._gebaut = false;
      this._zeichnen();
    }

    _befundGrund(b) {
      const a = b.angaben || {};
      if (b.grund === "aussen") return this._t("Laut Außenfühler war es an keinem Heiztag kalt genug für diesen Vergleich. Vermutlich misst er zu warm, etwa weil er in einem Raum oder in der Sonne hängt.");
      if (b.fortschritt) {
        const { stand: n, ziel: m, art } = b.fortschritt;
        const muster = b.art === "waermespeicher" ? "Das Hausmodell gilt erst nach {m} Vergleichstagen. Stand: {n} von {m}." : FORTSCHRITT_TEXTE[art];
        if (muster) return this._tMit(muster, { n, m });
      }
      if (GRUND_TEXTE[b.grund]) return this._t(GRUND_TEXTE[b.grund]);
      if (b.grund === "raeume") return this._t("Braucht Räume. Die Räume werden in der Automatik gewählt.");
      if (b.grund === "automatik") return this._t("Das Hausmodell entsteht, sobald für diesen Heizkreis die Automatik eingerichtet ist. Der Modus „Beobachten“ genügt; geschrieben wird dann nichts.");
      if (b.art === "starts" && b.grund === "messung") return this._t("Die Wirkung zeigt sich erst im Vergleich von Wochen. Der Schalter „Wirkung messen“ steht im Reiter Automatik unter Einstellungen › Wirkung.");
      if (b.art === "starts" && b.grund === "wochen") {
        const w = a.wochen || {};
        return this._tMit("Noch kein Ergebnis. Bisher zählen {s} Wochen, in denen die Automatik eingreift, und {h} Wochen, in denen sie nur rechnet.", { s: w.schreibt || 0, h: w.haette || 0 });
      }
      if (b.grund === "kessel") return this._t("Dafür fehlen die Zähler des Kessels.");
      if (b.grund === "energie") return this._t("Dafür fehlt die Kesselleistung.");
      if (b.grund === "vorrat") return this._t("Trage ein, wie viel Brennstoff im Lager ist. Dann siehst du, wie lange er reicht.");
      if (b.grund === "o2") return this._t("Braucht ein O2-Signal im Modulationsbetrieb.");
      if (b.grund === "pflege" && this._befundNachLaufzeit(b)) return this._t("Dafür fehlen die Betriebsstunden bis zur Reinigung. Sie lassen sich hier eintragen. Nach einer Reinigung setzt „Erledigt“ sie auf das Intervall.");
      if (b.grund === "pflege") return this._t("Die Steuerung meldet keinen Restwert.");
      if (b.grund === "zuletzt") return this._t("Dafür fehlt das Datum der letzten Pflege. Es lässt sich hier nachtragen.");
      if ((b.angaben || {}).gereinigt_am) return "";
      if (a.gesperrt) return this._t("Im Notbetrieb trägt der Kessel keine Asche aus.");
      if (a.abgestellt) return this._t("An der Steuerung ist die Wartungsmeldung ausgeschaltet (Wartung Aus/Ein).");
      if (a.quittiert) return this._t("Die Wartung ist eingetragen. Der Zähler am Kessel ist noch nicht zurückgesetzt.");
      if ((b.angaben || {}).ueber_jahr) return this._t("Fällig in mehr als einem Jahr.");
      if ((b.angaben || {}).ruht) return this._t("Der Kessel läuft kaum. Das Datum erscheint in der Heizzeit.");
      return this._t("Sammelt noch Tage.");
    }

    _befundBeisatz(b) {
      const a = b.angaben || {};
      if (b.art === "brennstoff") {
        if (a.leer) return this._t("Lager leer?");
        if (!a.datum) return "";
        const tag = (wert) => this._kalenderdatum(wert);
        if (a.frueh && a.spaet) return this._tMit("reicht etwa bis {datum} ({frueh} bis {spaet})", { datum: tag(a.datum), frueh: tag(a.frueh), spaet: tag(a.spaet) });
        if (a.frueh) return this._tMit("reicht etwa bis {datum} (frühestens {frueh})", { datum: tag(a.datum), frueh: tag(a.frueh) });
        return this._tMit("reicht etwa bis {datum}", { datum: tag(a.datum) });
      }
      if (a.ereignis) {
        const letzte = [...(a.erledigt || [])].sort((x, y) => (x.tag < y.tag ? 1 : -1))[0];
        if (!letzte) return this._t("Noch kein Kaminkehrer-Einsatz.");
        return this._tMit("zuletzt am {datum}", { datum: this._kalenderdatum(letzte.tag) });
      }
      if (b.art.startsWith("pflege_")) {
        return a.datum ? this._tMit(b.art === "pflege_ascheaustragung" ? "etwa am {datum}" : "fällig etwa am {datum}", { datum: this._kalenderdatum(a.datum) }) : "";
      }
      if (b.art === "heizgrenze") return this._befundUrteil(b);
      if (b.art === "pufferlage") {
        if (a.fall === "sollsprung") return this._t("Sollwert über die Temperatur oben gestiegen");
        return this._t(a.fall === "unter" ? "gegenüber der Schwelle" : "über der Schwelle");
      }
      if (b.art === "laufzeit" && a.starts_tag !== null && a.starts_tag !== undefined) {
        const n = this._befundZahl(a.starts_tag);
        if (a.anteil_kurz === null || a.anteil_kurz === undefined) return this._tMit("je Start · {n} Starts am Tag", { n });
        return this._tMit("je Start · {n} Starts am Tag · {p}\u202f% der Läufe unter der Minimalen Laufzeit", { n, p: this._befundZahl(a.anteil_kurz * 100, 0) });
      }
      if (b.art === "kesseltemperatur" && a.kalt) return this._tMit("zuletzt {n}\u202fmin nahe der Mindesttemperatur", { n: this._befundZahl(a.kalt[1], 0) });
      return this._t(
        {
          waermespeicher: "Zeitkonstante",
          raeume: "der Heizstunden am Ziel oder darüber",
          naechte: "am Morgen gegenüber dem Absenkziel",
          vorlauf: "der Heizstunden mehr als 3\u202fK unter Soll",
          laufzeit: "je Start",
          kesseltemperatur: "in der Modulation, in den letzten 28 Heiztagen",
          starts: "Brennerstarts je Gradtag gegenüber den Rechenwochen",
          abgas: b.wert < 0 ? "gegenüber der Zeit nach der Reinigung" : "mehr als nach der Reinigung",
          abgasverlust: b.wert < 0 ? "Prozentpunkte Abgasverlust" : "Prozentpunkte mehr Abgasverlust",
          arbeitszahl: "Gütegrad gegenüber Bezug",
          wp_starts: "höchstens, in den letzten 14 Tagen",
          wp_volumenstrom: "längste Dauer am Stück, in den letzten 14 Tagen",
          wp_eheizung: "höchstens, in den letzten 14 Tagen",
          energie: "je Heizgradtag",
        }[b.art] || ""
      );
    }

    /** Die Vergleichswerte eines Kennwerts als Zeilen aus Text und Wert. */
    _befundVergleichszeilen(b) {
      const v = b.vergleich || {};
      const a = b.angaben || {};
      const grad = (wert) => `${this._befundZahl(wert)}\u202f°C`;
      const zeilen = [
        [v.eingestellt, "Eingestellt an der Steuerung (TA Heizbetrieb)", grad],
        [b.art === "heizgrenze" ? a.ein : null, "Einschalten gemessen bei", grad],
        [b.art === "heizgrenze" ? a.aus : null, "Ausschalten gemessen bei", grad],
        [v.rechengrenze, "Heizgrenze der Gradtagzahl (VDI 3807, fester Rechenwert)", grad],
        [v.ta_absenk, "Heizgrenze Absenkbetrieb (TA Absenkbetrieb)", grad],
        [a.sonne, "Sonne wärmt bei vollem Sonnenschein", (w) => this._tMit("+{k}\u202fK je Stunde", { k: this._befundZahl(w) })],
        [a.gesamt_h_je_start, "Seit Inbetriebnahme", (w) => this._tMit("{h}\u202fh je Start", { h: this._befundZahl(w) })],
        [a.sockel, "Sockel ohne Heizen", (w) => this._tMit("{kwh}\u202fkWh am Tag", { kwh: this._befundZahl(w) })],
        [a.gerade, "Mehr Wärme je Kelvin kälter", (w) => `${this._befundZahl(w)}\u202fkWh`],
        [a.ohne_gradtag || null, "Heiztage ohne Gradtag nach VDI 3807", (w) => String(w)],
        [b.art === "kesseltemperatur" ? a.kalt : null, "Nahe der Mindesttemperatur", ([tag, n]) => this._tMit("{n}\u202fmin am {datum}", { n: this._befundZahl(n, 0), datum: this._kalenderdatum(tag) })],
        ...this._befundLaufzeilen(b),
        ...this._befundWirkungszeilen(b),
        [b.art === "pufferlage" ? a.schwelle : null, a.bei_anforderung ? "Schwelle bei einer Anforderung" : "Schwelle", grad],
        [b.art === "pufferlage" ? a.tpe : null, "Temperatur oben", grad],
        [b.art === "pufferlage" ? a.trend : null, "Trend", (w) => this._tMit("{k}\u202fK je Stunde", { k: this._befundZahl(w) })],
        [b.art === "pufferlage" ? a.minuten : null, "Bis zur Schwelle bei gleichem Trend", (w) => this._tMit("etwa {n}\u202fmin", { n: w })],
        [b.art === "pufferlage" ? a.anforderung : null, "Anforderung", (w) => this._t(w ? "läuft" : "keine")],
        [a.rest_h, a.laufzeit ? "Rest nach gezählter Laufzeit" : "Rest laut Steuerung", (w) => this._tMit("{h}\u202fh", { h: this._befundZahl(w) })],
        [a.laufzeit ? a.intervall_h : null, "Reinigung alle", (w) => this._tMit("{h}\u202fh", { h: this._befundZahl(w) })],
        [a.abnahme_je_tag, "Abnahme je Tag", (w) => this._tMit("{h}\u202fh", { h: this._befundZahl(w) })],
        [a.rest_kg, "Brennstoff bis zur Austragung", (w) => `${this._befundZahl(w)}\u202fkg`],
        [a.kg_je_tag, "Verbrauch je Tag", (w) => `${this._befundZahl(w)}\u202fkg`],
        [b.art.startsWith("pflege_") && a.datum ? this._befundBeisatz(b) : null, "Nächste Pflege", (w) => w],
        [a.zuletzt && a.rest_kg !== undefined ? this._kalenderdatum(a.zuletzt) : null, "Zuletzt ausgetragen", (w) => w],
        [b.art === "brennstoff" && a.datum && !a.leer ? this._befundBeisatz(b) : null, "Reichweite", (w) => w],
        [b.art === "laufzeit" ? a.starts_tag : null, "Starts am Tag", (w) => this._befundZahl(w)],
        [b.art === "laufzeit" ? a.anteil_kurz : null, "Läufe unter der Minimalen Laufzeit", (w) => `${this._befundZahl(w * 100, 0)}\u202f%`],
        [b.art === "brennstoff" ? a.bestand : null, "Vorrat im Lager", (w) => `${this._befundZahl(w, 2)}\u202f${a.einheit || ""}`.trim()],
        [b.art === "brennstoff" ? a.je_tag : null, "Verbrauch je Tag", (w) => `${this._lagermenge(w)}\u202f${a.einheit || ""}`.trim()],
        [b.art === "brennstoff" && a.korrektur && a.korrektur !== 1 ? a.korrektur : null, "Korrektur Verbrauch", (w) => {
          const wert = `${w > 1 ? "+" : ""}${this._befundZahl((w - 1) * 100)}\u202f%`;
          return a.korrektur_gemessen ? this._tMit("{wert}, aus Messung vom {datum}", { wert, datum: this._kalenderdatum(a.korrektur_gemessen) }) : wert;
        }],
        [a.gemeldet ? this._kalenderdatum(a.gemeldet) : null, "Wartung gemeldet am", (w) => w],
        [a.bezug_seit ? this._kalenderdatum(a.bezug_seit) : null, a.ohne_reinigungsdatum ? "Bezug seit (kein Reinigungsdatum)" : "Bezug seit Reinigung", (w) => w],
        [a.nachgerechnet ? true : null, "Bezug", () => this._t("aus der Langzeitstatistik nachgerechnet")],
        [a.verlust_jetzt, a.luft_geschaetzt === false ? "Abgasverlust zuletzt, Raumluft gemessen" : "Abgasverlust zuletzt, Raumluft 20\u202f°C geschätzt", (w) => `${this._befundZahl(w)}\u202f%`],
        // Ohne gemessenen Strom ist es ein Mittel aus COP-Werten der Anlage, keine Arbeitszahl.
        [a.arbeitszahl_jetzt, a.inkl_warmwasser ? "Arbeitszahl der letzten 28 Tage" : "Mittlerer COP der letzten 28 Tage", (w) => this._befundZahl(w, 2)],
        [a.guete_jetzt, "Gütegrad der letzten 28 Tage", (w) => `${this._befundZahl(w * 100)}\u202f%`],
        ...Object.entries(b.art === "arbeitszahl" ? a.baender || {} : {}).sort(([x], [y]) => x - y).map(([unten, [bezug, jetzt]]) => [
          jetzt,
          this._tMit("Luft {von} bis {bis}\u202f°C, Gütegrad", { von: unten, bis: Number(unten) + 5 }),
          (w) => `${this._befundZahl(bezug * 100)}\u202f% → ${this._befundZahl(w * 100)}\u202f%`,
        ]),
        [b.art === "arbeitszahl" && a.inkl_warmwasser ? true : null, "Strom", () => this._t("gesamt, mit Warmwasser")],
      ].filter(([wert]) => wert !== null && wert !== undefined);
      return zeilen.map(([wert, text, format]) => [this._t(text), format(wert)]);
    }

    /** Worauf die Vorschau von Pflege und Brennstoff beruht, als leiser Satz unter der Tabelle. */
    _befundVorschau(b) {
      const a = b.angaben || {};
      if (!(b.art.startsWith("pflege_") || b.art === "brennstoff") || a.vorjahr === undefined || a.vorjahr === null) return null;
      // Ohne Datum gibt es keine Vorschau; ein leeres Lager hat keine.
      if (!(a.datum || a.ueber_jahr) || a.leer) return null;
      const leise = (satz) => knoten("div", "befund-leise", satz);
      if (b.art === "brennstoff") {
        const satz = a.grundlage === "aussen" ? "Die Vorschau rechnet mit deinem Verbrauch je Grad Kälte und den üblichen Temperaturen der Jahreszeit."
          : a.grundlage === "jahresgang" ? "Die Vorschau rechnet mit den üblichen Temperaturen der Jahreszeit, weil ein passender Außenwert fehlt."
            : a.vorjahr ? "Die Vorschau beruht auf dem Verbrauch des Vorjahrs." : "Die Vorschau beruht auf den letzten 14 Tagen.";
        const spanne = a.frueh ? ` ${this._t("Die Spanne reicht von 5\u202f°C kälteren bis zu 3\u202f°C milderen Tagen.")}` : "";
        return leise(this._t(satz) + spanne);
      }
      const zugleich = a.zugleich ? `${this._t("Der Kessel meldet die Hauptreinigung zusammen mit „Asche entleeren“.")} ` : "";
      const grundlage = a.vorjahr ? "Die Vorschau beruht auf den Betriebsstunden des Vorjahrs." : "Die Vorschau beruht auf den letzten 14 Tagen.";
      return leise(zugleich + this._t(grundlage));
    }

    /** Die Lieferungen im Lager und die Meldungen von „Min“, neueste zuerst, und die Kosten je Kalenderjahr. */
    _befundLieferungen(b) {
      const a = b.angaben || {};
      const lieferungen = a.lieferungen;
      if (b.art !== "brennstoff" || !Array.isArray(lieferungen) || !lieferungen.length) return null;
      const einheit = a.einheit || "";
      const block = knoten("div", "befund-lieferungen");
      const liste = knoten("div", "befund-lieferliste");
      // Alle Mengen der Liste mit gleich vielen Nachkommastellen; ganze Zahlen ohne.
      const stellen = lieferungen.every((l) => Number.isInteger(Number(l.menge))) ? 0 : 2;
      this._kurzliste(liste, lieferungen.map((l) => this._lieferzeile(b, l, l.id, stellen)), "befund-lieferliste");
      block.appendChild(liste);
      // Jahre als Schlüssel ordnet JavaScript aufsteigend; wie die Lieferungen steht das neueste vorn.
      const kosten = Object.entries(a.kosten || {}).sort(([x], [y]) => Number(y) - Number(x));
      if (kosten.length) {
        const summe = knoten("div", "befund-vergleich");
        kosten.forEach(([jahr, k]) =>
          summe.append(
            knoten("span", null, jahr),
            knoten("span", null, this._mitWaehrung(this._tMit("{preis}\u202f€ · {je}\u202f€/{einheit}", {
              preis: this._befundZahl(k.preis, 2),
              je: this._befundZahl(k.je_einheit, 2),
              einheit,
            })))
          )
        );
        block.append(knoten("div", "befund-leise", this._t("Kosten")), summe);
      }
      return this._befundKlappe("lieferungen", this._t("Lieferungen"), String(lieferungen.filter((l) => l.gemessen !== "min").length), [block]);
    }

    /** Eine Zeile der Lieferliste mit Tasten zum Bearbeiten und Löschen; „Min“ lässt sich nur löschen. */
    _lieferzeile(b, l, lieferung, stellen = null) {
      const einheit = (b.angaben || {}).einheit || "";
      const zeile = knoten("div", "befund-lieferzeile");
      const min = l.gemessen === "min";
      // Zwei Nachkommastellen genügen; drei sähen aus wie ein Messwert.
      const menge = `${stellen === null || min ? this._befundZahl(min ? l.rest : l.menge, 2) : this._dezimal(zahl(l.menge, stellen))}\u202f${einheit}`.trim();
      const text = [
        this._kalenderdatum(l.tag),
        min ? this._t("„Min“ erreicht") : null,
        l.saecke ? this._tMit(l.saecke === 1 ? "{n} Sack" : "{n} Säcke", { n: l.saecke }) : null,
        menge,
        l.preis !== undefined && l.preis !== null ? this._mitWaehrung(`${this._befundZahl(l.preis, 2)}\u202f€`) : null,
        l.notiz || null,
      ].filter(Boolean);
      zeile.appendChild(knoten("span", "befund-lieferangabe", text.join(" · ")));
      const eintrag = `${this._kalenderdatum(l.tag)}, ${menge}`;
      const tasten = knoten("span", "befund-liefertasten");
      if (!min) tasten.append(this._befundTaste(this._t("Bearbeiten"), () => this._lieferungBearbeiten(b, l, lieferung), eintrag));
      tasten.append(this._befundTaste(this._t("Löschen"), () => this._lieferungLoeschen(b, lieferung, l), eintrag));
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
      const eintraege = knoten("div", "befund-erledigt-liste");
      const neueste = [...liste].sort((x, y) => (x.tag < y.tag ? 1 : -1));
      const zeilen = neueste.map((e) => {
        const zeile = knoten("div", "befund-erledigt-zeile");
        zeile.append(
          knoten("span", null, this._kalenderdatum(e.tag)),
          knoten("span", "befund-leise", quelle[e.quelle] || e.quelle)
        );
        // Löschen geht über das Pflegedatum; ein Ereignis wie der Kaminkehrer hat keins.
        const datum = (b.eingabe || {}).art === "datum";
        zeile.appendChild(datum ? this._befundTaste(this._t("Löschen"), () => this._erledigungLoeschen(b, e.tag), this._kalenderdatum(e.tag)) : knoten("span"));
        return zeile;
      });
      this._kurzliste(eintraege, zeilen, "befund-erledigt-liste");
      block.appendChild(eintraege);
      if (this._befundNachtragbar(b)) block.appendChild(this._befundTaste(this._t("Datum nachtragen"), () => this._befundDatum(b)));
      const ereignis = b.angaben.ereignis;
      return this._befundKlappe("erledigt", this._t(ereignis ? "Einsätze" : "Zuletzt erledigt"), ereignis ? String(liste.length) : this._kalenderdatum(neueste[0].tag), [block]);
    }

    /** Die neuesten Zeilen offen, die übrigen eingeklappt in derselben Anordnung. */
    _kurzliste(liste, zeilen, klasse) {
      zeilen.slice(0, KURZLISTE).forEach((zeile) => liste.appendChild(zeile));
      const aeltere = zeilen.slice(KURZLISTE);
      if (!aeltere.length) return;
      const klappe = knoten("details", "befund-aeltere");
      klappe.dataset.klappe = klasse;
      klappe.appendChild(knoten("summary", null, this._tMit("{n} ältere", { n: aeltere.length })));
      const innen = knoten("div", klasse);
      aeltere.forEach((zeile) => innen.appendChild(zeile));
      klappe.appendChild(innen);
      liste.appendChild(klappe);
    }

    /** Wirkung der Automatik: Eingriffe je Woche, Komfort je Art der Woche, Vergleich erst mit Wert. */
    _befundWirkungszeilen(b) {
      const a = b.angaben || {};
      if (b.art !== "starts") return [];
      const mitWert = b.wert !== null && b.wert !== undefined;
      const spanne = (v) => this._tMit("{u} bis {o}\u202f%", { u: this._befundZahl(v.spanne[0]), o: this._befundZahl(v.spanne[1]) });
      const laufzeit = a.laufzeit && !(a.laufzeit.spanne[0] <= 0 && a.laufzeit.spanne[1] >= 0) ? a.laufzeit : null;
      // Ältere Archive zählen keine Eingriffe; dann bleibt die Zahl weg.
      const anzahl = (zahl) => (zahl === null || zahl === undefined ? [] : [this._tMit(zahl === 1 ? "{n} Eingriff" : "{n} Eingriffe", { n: zahl })]);
      const woche = ([montag, block, stunden, zahl]) => [
        stunden,
        this._tMit(block === "haette" ? "Woche ab {datum}, nur gerechnet" : "Woche ab {datum}", { datum: this._kalenderdatum(montag) }),
        (h) => [...(Object.entries(h).map(([z, n]) => `${this._t(ZUSTAENDE[z] || z)} ${this._tMit("{h}\u202fh", { h: this._befundZahl(n) })}`)), ...anzahl(zahl)].join(" · ") || this._t("kein Eingriff"),
      ];
      const komfort = (wert) => this._tMit("{k}\u202fK·h je Woche", { k: this._befundZahl(wert) });
      return [
        ...(a.aktivitaet || []).map(woche),
        [(a.komfort || {}).schreibt, "Unter dem Raumziel, Automatik schreibt", komfort],
        [(a.komfort || {}).haette, "Unter dem Raumziel, Automatik rechnet nur", komfort],
        [mitWert && a.starts ? a.starts.schreibt : null, "Starts je Gradtag, Automatik schreibt", (w) => this._befundZahl(w, 2)],
        [mitWert && a.starts ? a.starts.haette : null, "Starts je Gradtag, Automatik rechnet nur", (w) => this._befundZahl(w, 2)],
        [mitWert && a.starts ? a.starts : null, "Spanne mit 95\u202f% Sicherheit", spanne],
        [mitWert && a.starts && a.starts.mit_pv ? true : null, "Starts je Gradtag", () => this._t("bereinigt um den Ertrag der PV-Anlage")],
        [mitWert ? laufzeit : null, "Laufzeit je Gradtag", (v) => `${this._befundZahl(v.prozent)}\u202f% (${spanne(v)})`],
      ];
    }

    /** Das Bild im Fenster, wo die Spur zusammenfasst: jeder Tag, jeder Raum, jeder Wochenpunkt. */
    _befundBild(b) {
      const a = b.angaben || {};
      const lang = (reihe) => (reihe || []).length > SPUR_STUECKE;
      if (b.art === "waermespeicher" && a.nacht && a.nacht.nach < a.nacht.von) return this._bildNacht(b.wert, a.nacht);
      if (b.art === "naechte" && lang(a.naechte)) return this._bildPunkte(a.naechte);
      if (b.art === "vorlauf" && lang(a.je_tag)) {
        return this._bildBalken(a.je_tag, "Stunden unter Soll", (d, n) => this._tMit("{datum}: {h}\u202fh unter Soll", { datum: this._kurzdatum(d), h: n }), { einheit: "h" });
      }
      if (b.art === "laufzeit" && (lang(a.je_tag) || ((a.je_tag || []).length && this._laufzeilen(b).length))) {
        return this._bildBalken(a.je_tag, "Betriebsstunden", (d, h) => this._tMit("{datum}: {h} Betriebsstunden", { datum: this._kurzdatum(d), h: this._befundZahl(h) }), { einheit: "h" });
      }
      if (b.art === "abgas" && lang(a.je_tag)) {
        return this._bildBalken(a.je_tag, a.ohne_reinigungsdatum ? "Linie: erste Tage" : "Linie: nach der Reinigung", (d, k) => this._tMit("{datum}: Abgas {wert}\u202fK wärmer als das Kesselwasser", { datum: this._kurzdatum(d), wert: this._befundZahl(k) }), { einheit: "K", bezug: a.bezug_k });
      }
      if (b.art === "arbeitszahl" && lang(a.je_tag)) {
        return this._bildBalken(a.je_tag, "Gütegrad in %", (d, g) => this._tMit("{datum}: {g}\u202f%", { datum: this._kurzdatum(d), g: this._befundZahl(g * 100) }), { einheit: "%", mal: 100 });
      }
      if (b.art === "energie" && (a.punkte || []).length) return this._bildSignatur(a.punkte);
      return null;
    }

    /** Das Bild eines Kennwerts; für Vorleser heißt es wie der Kennwert. */
    _befundBildBenannt(b) {
      const bild = this._befundBild(b);
      if (!bild) return null;
      bild.querySelectorAll(".befund-strichflaeche").forEach((flaeche) => {
        flaeche.setAttribute("aria-label", this._befundTitel(b));
      });
      return bild;
    }

    /** Ein Feld für ein Bild. */
    _befundFeld() {
      const feld = knoten("div", "befund-feld");
      feld.ziele = [];
      return feld;
    }

    /** Ein Bildteil, dessen Wert der Strich zeigt. */
    _befundAblesbar(feld, element, text) {
      element.classList.add("ablesbar");
      feld.ziele.push([element, text]);
    }

    /** Ein Punkt mit größerer, unsichtbarer Trefferfläche für den Finger. */
    _befundPunkt(feld, cx, cy, klasse, text, r = 4.5) {
      const g = svg("g");
      g.append(svg("circle", { cx, cy, r: 11, class: "treffer" }), svg("circle", { cx, cy, r, class: klasse }));
      this._befundAblesbar(feld, g, text);
      return g;
    }

    /** Das Bild in seine Fläche für den Strich; `viewBox` und Zeichenfläche begrenzen ihn. */
    _befundFertig(feld, bild, viewBox, zeichnung, achse = null) {
      const flaeche = knoten("div", "befund-bildflaeche");
      flaeche.appendChild(bild);
      strichAnbringen(flaeche, feld.ziele, { bereich: zeichenflaeche(viewBox, zeichnung) });
      feld.append(flaeche, ...(achse ? [this._befundAchse({ achse })] : []));
      return feld;
    }

    _bildNacht(tau, nacht) {
      const feld = this._befundFeld();
      const kuehler = this._befundZahl(nacht.von - nacht.nach);
      feld.appendChild(
        knoten("div", "befund-leise", this._tMit("Ohne Heizung ab jetzt: nach {h}\u202fh {k}\u202fK kühler ({von} → {nach}\u202f°C), bei {aussen}\u202f°C außen", {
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
      const x = (t) => 20 + (t / 24) * 320;
      const y = (v) => 10 + ((oben - v) / (oben - unten)) * 80;
      const s = svg("svg", { viewBox: "0 0 360 110" });
      let pfad = "";
      for (let t = 0; t <= 24; t += 0.5) pfad += `${t ? "L" : "M"}${x(t)} ${y(f(t))}`;
      s.append(
        svg("path", { d: pfad, class: "linie" }),
        svg("circle", { cx: x(8), cy: y(f(8)), r: 5, class: "punkt" }),
        svg("text", { x: x(8) + 10, y: y(f(8)) - 8 }, `${this._befundZahl(f(8))}\u202f°C`),
        svg("text", { x: 20, y: 106 }, this._t("jetzt")),
        svg("text", { x: x(8), y: 106, "text-anchor": "middle" }, this._tMit("{h}\u202fh", { h: "+8" })),
        svg("text", { x: 340, y: 106, "text-anchor": "end" }, this._tMit("{h}\u202fh", { h: "+24" }))
      );
      for (let t = 0; t <= 24; t += 2) {
        const zeit = t ? this._tMit("{h}\u202fh", { h: `+${t}` }) : this._t("jetzt");
        s.appendChild(this._befundPunkt(feld, x(t), y(f(t)), "stelle", this._tMit("{zeit}: {wert}\u202f°C", { zeit, wert: this._befundZahl(f(t)) }), 3));
      }
      return this._befundFertig(feld, s, [360, 110], [20, 340, 10, 90]);
    }

    /** Je Raum ein Balken mit eigenem Strich; die Farben erklärt die Legende unter der großen Spur. */
    _bildRaeume(jeRaum) {
      const feld = this._befundFeld();
      const klassen = { unter: "unter Ziel", am: "am Ziel ±1\u202fK", leicht: "1–2\u202fK darüber", ueber: "über 2\u202fK darüber" };
      Object.entries(jeRaum).forEach(([kennung, w]) => {
        const zustand = this._hass.states[kennung];
        const name = (zustand && zustand.attributes.friendly_name) || kennung;
        const zeile = knoten("div", "befund-raum");
        const flaeche = knoten("span", "befund-stapelflaeche");
        const stapel = knoten("span", "befund-stapel");
        const ziele = [];
        ["unter", "am", "leicht", "ueber"].forEach((klasse) => {
          if (!w[klasse]) return;
          const teil = knoten("span", `${klasse} befund-stueck ablesbar`);
          teil.appendChild(knoten("span", "befund-anteil", `${w[klasse]}\u202f%`));
          teil.style.width = `${w[klasse]}%`;
          ziele.push([teil, this._tMit("{raum}: {p}\u202f% {klasse}", { raum: name, p: w[klasse], klasse: this._t(klassen[klasse]) })]);
          stapel.appendChild(teil);
        });
        flaeche.appendChild(stapel);
        strichAnbringen(flaeche, ziele, { beschriftung: name });
        zeile.append(knoten("span", null, name), flaeche, knoten("span", "befund-leise", this._tMit("{h}\u202fh", { h: w.stunden })));
        feld.appendChild(zeile);
      });
      return feld;
    }

    _bildPunkte(naechte) {
      const feld = this._befundFeld();
      const s = svg("svg", { viewBox: "0 0 360 100" });
      const x = (i) => 40 + (i * 306) / Math.max(1, naechte.length - 1);
      const y = (v) => 50 - Math.max(-2.5, Math.min(2.5, v)) * 16;
      s.append(
        svg("rect", { x: 30, y: y(NACHT_HINWEIS_K), width: 326, height: y(-NACHT_HINWEIS_K) - y(NACHT_HINWEIS_K), class: "zone" }),
        svg("line", { x1: 30, x2: 356, y1: y(0), y2: y(0), class: "marke" }),
        svg("text", { x: 26, y: y(0) + 4, "text-anchor": "end" }, this._t("Ziel"))
      );
      naechte.forEach(([datum, wert], i) => {
        const text = this._tMit("{datum}: {wert}\u202fK", { datum: this._kurzdatum(datum), wert: (wert > 0 ? "+" : "") + this._befundZahl(wert) });
        s.appendChild(this._befundPunkt(feld, x(i), y(wert), `punkt ${nachtlage(wert)}`, text));
      });
      return this._befundFertig(feld, s, [360, 100], [30, 356, 10, 90], this._achseVonBis(naechte, "Raum am Morgen minus Absenkziel"));
    }

    /**
     * Balken je Tag; `eintraege` sind [Datum, Wert], `text` beschreibt einen Balken, `mitte` steht unter der Achse.
     * Der Höchstwert trägt `einheit`, Werte in Bruchteilen zeigt er mal `mal`; `bezug` zieht eine Linie mit seinem Wert.
     */
    _bildBalken(eintraege, mitte, text, { einheit = "", mal = 1, bezug = null } = {}) {
      const feld = this._befundFeld();
      const s = svg("svg", { viewBox: "0 0 360 112" });
      const werte = eintraege.map(([, wert]) => wert ?? null);
      const mitBezug = typeof bezug === "number";
      const hoch = Math.max(1, ...werte.map((wert) => wert || 0), mitBezug ? bezug : 0);
      const breite = 356 / werte.length;
      werte.forEach((wert, i) => {
        const g = svg("g");
        g.append(svg("rect", { x: 2 + i * breite, y: 4, width: breite, height: 104, class: "treffer" }));
        if (wert !== null) {
          const h = (wert / hoch) * 90;
          g.append(svg("rect", { x: 2 + i * breite + 0.5, y: 108 - h, width: Math.max(1, breite - 1), height: Math.max(wert ? 1.5 : 0, h), rx: 1.5, class: "balken menge" }));
        }
        const [tag] = eintraege[i];
        this._befundAblesbar(feld, g, wert === null ? this._tMit("{datum}: kein Wert", { datum: this._kurzdatum(tag) }) : text(tag, wert));
        s.appendChild(g);
      });
      s.append(svg("line", { x1: 2, x2: 358, y1: 108, y2: 108, class: "achse" }), svg("text", { x: 2, y: 12 }, `${this._befundZahl(hoch * mal, 0)}\u202f${einheit}`.trim()));
      if (mitBezug) {
        const y = 108 - (bezug / hoch) * 90;
        s.append(
          svg("line", { x1: 2, x2: 358, y1: y, y2: y, class: "marke" }),
          svg("text", { x: 358, y: 12, "text-anchor": "end", class: "bezug" }, this._tMit("Bezug {wert}\u202fK", { wert: this._befundZahl(bezug) }))
        );
      }
      return this._befundFertig(feld, s, [360, 112], [2, 358, 4, 108], this._achseVonBis(eintraege, mitte));
    }

    _bildSignatur(punkte) {
      const feld = this._befundFeld();
      const s = svg("svg", { viewBox: "0 0 360 150" });
      const ats = punkte.map(([at]) => at);
      const lo = Math.floor(Math.min(...ats));
      const hi = Math.max(lo + 1, Math.ceil(Math.max(...ats)));
      const kwhMax = Math.max(1, ...punkte.map(([, k]) => k));
      const x = (v) => 64 + ((v - lo) / Math.max(1, hi - lo)) * 286;
      const y = (v) => 128 - (v / kwhMax) * 112;
      s.appendChild(svg("line", { x1: 64, x2: 350, y1: 128, y2: 128, class: "achse" }));
      punkte.forEach(([at, kwh]) => {
        const text = `${this._befundZahl(at)}\u202f°C: ${this._tMit("{kwh}\u202fkWh am Tag", { kwh: this._befundZahl(kwh) })}`;
        s.appendChild(this._befundPunkt(feld, x(at), y(kwh), "punkt menge", text, 4));
      });
      s.append(
        svg("text", { x: 64, y: 144 }, `${lo}\u202f°C`),
        svg("text", { x: 207, y: 144, "text-anchor": "middle" }, this._t("kWh am Tag nach Außentemperatur")),
        svg("text", { x: 350, y: 144, "text-anchor": "end" }, `${hi}\u202f°C`),
        svg("text", { x: 2, y: 16 }, `${this._befundZahl(kwhMax, 0)}\u202fkWh`)
      );
      return this._befundFertig(feld, s, [360, 150], [64, 350, 16, 128]);
    }
  };
