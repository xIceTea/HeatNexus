/**
 * Reiter „Automatik“.
 *
 * Je Heizkreis vier Karten – Kopf, Kennwerte, Tagesverlauf, Einstellungen –
 * und daneben das Protokoll. Einladung, Einrichtungsdialog und Einstellungen
 * stehen in `einrichtung.js`, der Tagesverlauf in `tagesbild.js`.
 * Die Daten kommen über `heatnexus/automatik`.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

import { BETRIEBSARTEN, HEIZKREISWAHL_MAX } from "../ordnung.js";
import { kalendertagIn, tageszeitText, tagMonatIn, uhrzeitText, vortagIn, zeitpunktText, zeitzone } from "./zeit.js";
import { begruendungstext, mitMinus } from "./werte.js";

// Wie auf dem Server: So lange darf ein Raumfühler denselben Wert zeigen, dann gilt er als veraltet.
export const VERALTET_STUNDEN = 12;
// Höchstens so oft wird nachgeladen, solange der Reiter offen ist.
export const AUTOMATIK_TAKT_MS = 60 * 1000;
// So viele Protokolleinträge stehen, bis „Alle anzeigen“ den Rest aufklappt.
const PROTOKOLL_KURZ = 8;
// Nach diesen Zuständen kehrt die Steuerung von selbst zum Programm zurück, wenn ihre Dauer abläuft.
const MIT_ABLAUF = new Set(["sonnentag", "heizpause", "heizkurve"]);

export const FELDER = [
  { name: "grenze_versatz", hilfe: "Die Automatik richtet sich nach der Heizgrenze der Steuerung (TA Heizbetrieb) und verschiebt sie um diesen Wert. Negativ schaltet früher auf nur Warmwasser. Die Ausrichtung setzt ihn; hier lässt er sich fein einstellen.", titel: "Abstand zur Heizgrenze", einheit: "K", schritt: 0.5 },
  { name: "hysterese", hilfe: "Abstand über und unter der Heizgrenze. Er verhindert, dass der Heizkreis bei Werten nahe der Grenze hin- und herschaltet.", titel: "Hysterese Saison", einheit: "K", schritt: 0.1 },
  { name: "tau_h", hilfe: "Wie träge die gedämpfte Außentemperatur dem Fühler folgt. Ein größerer Wert lässt kurze Wärme am Nachmittag weniger zählen. Richtwerte: Heizkörper 5\u202fh, gemischt 15\u202fh, Fußbodenheizung 25\u202fh.", titel: "Zeitkonstante gedämpfte AT", einheit: "h", schritt: 1 },
  { name: "mindestdauer_h", hilfe: "So lange bleibt der Heizkreis mindestens im Programm oder auf nur Warmwasser, bevor die Automatik wieder umschaltet. Ein zu kalter Raum geht immer vor.", titel: "Mindestdauer Saisonwechsel", einheit: "h", schritt: 1 },
  { name: "beginn_art", art: "auswahl", optionen: [["aufgang", "Sonnenaufgang"], ["uhrzeit", "Feste Uhrzeit"], ["aus", "Ohne Sperre"]], titel: "Frühester Beginn", hilfe: "Ab hier darf die Sonne einen Eingriff auslösen. Andere Anlässe, etwa eine milde Außentemperatur, gelten zu jeder Zeit." },
  { name: "beginn_uhrzeit", art: "zeit", titel: "Feste Uhrzeit", hilfe: "Gilt, wenn als frühester Beginn eine feste Uhrzeit gewählt ist." },
  { name: "beginn_laeufe", titel: "Beginn nach gleichen Prüfungen", einheit: "", schritt: 1, hilfe: "So viele Prüfungen in Folge, alle fünf Minuten eine, muss ein Eingriff gleich bleiben, bevor er beginnt." },
  { name: "ende_laeufe", titel: "Ende nach gleichen Prüfungen", einheit: "", schritt: 1, hilfe: "So viele Prüfungen in Folge muss das Ende eines Eingriffs gleich bleiben. Kalte Räume und Sicherheit beenden ihn sofort." },
  { name: "halten_min", titel: "Nach einem Wechsel halten", einheit: "min", schritt: 15, hilfe: "So lange bleibt ein neuer Zustand mindestens bestehen. Kalte Räume und Sicherheit gehen vor." },
  { name: "absenkung_k", hilfe: "Um so viel senkt die Automatik den Sollwert an einem Sonnentag. Die Absenkung endet an der Steuerung von selbst, spätestens zwei Stunden vor Sonnenuntergang.", titel: "Absenkung am Sonnentag", einheit: "K", schritt: 0.5 },
  { name: "rueckkehr_k", hilfe: "Fällt der Raum unter Soll minus diesen Wert, beendet die Automatik die Absenkung sofort.", titel: "Rückkehr bei Raum unter Soll minus", einheit: "K", schritt: 0.1 },
  { name: "sonne_frost_at", hilfe: "Unter dieser gedämpften Außentemperatur senkt die Automatik an einem Sonnentag nur ab, wenn das Hausmodell freigegeben ist. Bei Frost deckt die Sonne den Wärmeverlust selten.", titel: "Sonnentag ohne Hausmodell ab", einheit: "°C", schritt: 1 },
  { name: "sonne_voll_at", hilfe: "Ab dieser gedämpften Außentemperatur senkt die Automatik an einem Sonnentag um den vollen Wert ab. Darunter wird die Absenkung mit sinkender Temperatur kleiner, bis auf 0,5\u202fK an der Frostgrenze. Bei Kälte deckt die Sonne weniger vom Wärmeverlust.", titel: "Volle Absenkung am Sonnentag ab", einheit: "°C", schritt: 1 },
  { name: "raum_fehlt_min", hilfe: "Liefert weniger als die Hälfte der Räume einen Wert, trifft die Automatik keine neue Entscheidung. Nach dieser Zeit beendet sie auch eine laufende Absenkung. 0 beendet sie sofort.", titel: "Ohne Raumwerte Absenkung beenden nach", einheit: "min", schritt: 5 },
  { name: "spielraum_k", hilfe: "So weit dürfen die Räume laut Vorhersage unter ihr Ziel abkühlen, bis im Zeitprogramm die nächste Absenkung beginnt. Steht heute keine mehr an, gilt 22 Uhr. Eco erlaubt mehr, Komfort nichts.", titel: "Spielraum unter Ziel", einheit: "K", schritt: 0.1 },
  { name: "sonnenquote", hilfe: "Ab diesem Anteil Sonne gilt der Tag als Sonnentag. Die Quote kommt aus der PV-Prognose oder aus der Bewölkung der Wetterprognose.", titel: "Sonnenquote ab", einheit: "%", schritt: 5 },
  { name: "sonnentag", hilfe: "An sonnigen Tagen senkt die Automatik den Sollwert des Heizkreises ab. Mit Thermostaten in den Räumen ist der Sonnentag ab Werk aus: Die Thermostate öffnen bei abgesenktem Sollwert nur weiter.", titel: "Sonnentag absenken", art: "janein" },
  { name: "stark", hilfe: "An sehr sonnigen Tagen ab 80\u202f% Sonnenquote, wenn die Räume schon über ihrem Ziel liegen, schaltet die Automatik den Heizkreis bis Sonnenuntergang auf nur Warmwasser, statt nur den Sollwert abzusenken.", titel: "Sehr sonnig: nur Warmwasser", art: "janein" },
  { name: "stark_k", hilfe: "So weit müssen die Räume über ihrem Ziel liegen, damit ein sehr sonniger Tag auf nur Warmwasser schaltet.", titel: "Sehr sonnig: Räume über Ziel ab", einheit: "K", schritt: 0.1 },
  { name: "ruhe_h", hilfe: "So lange darf kein Thermostat Wärme angefordert haben, bevor die Automatik auf nur Warmwasser schaltet.", titel: "Räume ruhig seit", einheit: "h", schritt: 0.5 },
  { name: "budget", hilfe: "So viele Eingriffe darf die Automatik am Tag an die Steuerung schreiben. Die Rückkehr ins Programm zählt nicht mit und ist immer erlaubt.", titel: "Eingriffe je Tag höchstens", einheit: "", schritt: 1 },
  { name: "fenster_k_je_h", hilfe: "Fällt der Raum schneller als dieser Wert pro Stunde, gilt ein Fenster als offen. Die Automatik setzt ihre Entscheidungen dann 30 Minuten aus.", titel: "Fenster offen ab Sturz von", einheit: "K/h", schritt: 0.5 },
  {
    name: "anpassen",
    hilfe: "Die Automatik vergleicht jeden Tag Prognose und Messung und verschiebt die Prognose um die gelernte Abweichung. Ist der Schalter aus, gelten die rohen Prognosen für Anzeige und Entscheidung; gelernt wird trotzdem weiter.",
    titel: "Prognose an Standort anpassen",
    art: "janein",
  },
  { name: "melden", hilfe: "Im Modus „Manuell mit Empfehlung“ erscheint jede Empfehlung als Benachrichtigung in der Seitenleiste von Home Assistant. Sie verschwindet, sobald die Empfehlung übernommen, verworfen oder abgelaufen ist.", titel: "Empfehlung in der Seitenleiste melden", unter: "Gilt im Modus „Manuell mit Empfehlung“", art: "janein" },
  { name: "lernfenster", hilfe: "Über so viele Tage vergleicht die Automatik Prognose und Messung und passt die Prognose daran an. Ein kurzes Fenster reagiert schneller, ein langes schwankt weniger.", titel: "Prognose lernen über", art: "wahl", optionen: [3, 7, 14], einheit: "Tage" },
];

// Symbol je Zustand der Automatik (`automatik_zustand`), für Abzeichen und Schaubild.
export const AUTOMATIK_SYMBOLE = {
  sonnentag: "mdi:weather-sunny",
  heizpause: "mdi:pause-circle-outline",
  nur_ww: "mdi:water-boiler",
  abwesend: "mdi:home-export-outline",
  heizkurve: "mdi:chart-line-variant",
  pausiert: "mdi:timer-pause-outline",
  fenster: "mdi:window-open-variant",
  sicherheit: "mdi:shield-alert-outline",
  keine_daten: "mdi:cloud-question-outline",
  nicht_geschrieben: "mdi:alert-outline",
};

export const ZUSTAENDE = {
  programm: "Heizen nach Programm",
  sonnentag: "Sonnentag",
  nur_ww: "Nur Warmwasser",
  heizpause: "Heizpause",
  abwesend: "Abwesend",
  heizkurve: "Adaptive Heizkurve",
  pausiert: "Pausiert",
  fenster: "Fenster offen",
  keine_daten: "Keine Daten",
  sicherheit: "Sicherheit",
  aus: "Aus",
};

// Warum die Steuerung den geplanten Zustand nicht hat; {zeit} ist der nächste Versuch.
export const HINDERNISSE = {
  ohne_antwort: "Die Steuerung hat nicht geantwortet, nächster Versuch ab {zeit}.",
  abgelehnt: "Die Steuerung hat den Eingriff abgelehnt, nächster Versuch ab {zeit}.",
  budget: "Das Tagesbudget für Eingriffe ist erreicht, nächster Versuch morgen.",
  auswahl: "HeatNexus konnte die Betriebswahl nicht lesen und stellt deshalb nicht auf „Nur Warmwasser“. Bitte lade HeatNexus neu.",
};

export const PROTOKOLL_ARTEN = {
  geschrieben: "geschrieben",
  haette: "hätte geschrieben",
  empfohlen: "empfohlen",
  verworfen: "verworfen",
  abgelehnt: "abgelehnt",
  budget: "Budget erreicht",
  geprueft: "geprüft",
  eingriff: "Handeingriff",
  einstellung: "Einstellung",
};

// Was die Regel prüft; die Namen kommen vom Server, die Beschriftung von hier.
export const BEWERTUNGEN = {
  daten: "Daten",
  prognose: "Prognose",
  fenster: "Fenster",
  beginn: "Ab",
  sonne: "Sonne",
  vorrang: "Fremdwärme",
  raeume: "Räume",
  thermostate: "Thermostate",
  at_gedaempft: "Gedämpfte Außentemperatur",
  tagesmittel: "Tagesmittel",
  at_prognose: "Außentemperatur laut Prognose",
  programmwahl: "Betriebswahl",
  betriebsart: "Betriebsart",
  abwesend: "Abwesend",
  hausmodell: "Hausmodell",
  sperre: "Sperre",
  absenkgrenze: "Heizpause",
  brand: "Brennerlauf",
};

export const ERGEBNISSE = {
  schreibt: "schreibt",
  haette: "hätte geschrieben",
  empfohlen: "empfohlen",
  abgelehnt: "abgelehnt",
  zaehlt: "zählt",
  haelt: "hält",
};

export const PROFILE = [
  ["schnell", "Schnell – Heizkörper"],
  ["standard", "Standard – gemischt"],
  ["traege", "Träge – Fußboden- oder Wandheizung"],
];

export const AUSRICHTUNGEN = [
  ["eco", "Eco – früh und kräftig eingreifen"],
  ["ausgewogen", "Ausgewogen – zwischen Eco und Komfort"],
  ["komfort", "Komfort – spät und sanft eingreifen"],
];

export const HEIZFLAECHEN = [
  ["heizkoerper", "Heizkörper"],
  ["gemischt", "Gemischt"],
  ["flaeche", "Fußboden- oder Wandheizung"],
];

// Dieselbe Zuordnung wie `profile.HEIZFLAECHEN` auf dem Server.
export const PROFIL_JE_FLAECHE = { heizkoerper: "schnell", gemischt: "standard", flaeche: "traege" };

/** Zahl mit Komma; ohne Wert ein Strich. */
export function zahl(wert, stellen = 1) {
  if (wert === null || wert === undefined || Number.isNaN(Number(wert))) return "–";
  return mitMinus(Number(wert).toFixed(stellen).replace(".", ","));
}

/** Abweichung in Kelvin mit Vorzeichen; ohne Wert ein Strich. */
export function kelvin(wert) {
  if (wert === null || wert === undefined || Number.isNaN(Number(wert))) return "–";
  const v = Math.round(Number(wert) * 10) / 10;
  return `${v > 0 ? "+" : v < 0 ? "−" : "±"}${zahl(Math.abs(v))}\u202fK`;
}

/** Temperatur mit Komma und Einheit; ohne Wert ein Strich. */
function grad(wert) {
  return wert === null || wert === undefined ? "–" : `${zahl(wert)}\u202f°C`;
}

// Betriebsarten des Heizkreises (`2/9`) außerhalb des Normalbetriebs, wie `regel.KREIS_RUHT` und `regel.SONDERBETRIEB`.
const HEIZKREIS_BETRIEB = {
  0: "Heizkreis im Standby",
  2: "Heizkreis im Absenkbetrieb",
  5: "Heizkreis im Urlaubsprogramm",
  6: "Heizkreis im Estrichprogramm",
  8: "Heizkreis im Standby, Heizgrenze erreicht",
  9: "Heizkreis im Handbetrieb",
  10: "Heizkreis im Testbetrieb",
  11: "Heizkreis im Kaminkehrerbetrieb",
  21: "Heizkreis im Standby",
};

// Zustände, deren Beginn der Server als `modus_seit` kennt; bei den übrigen gehört er zum Eingriff dahinter.
const MIT_BEGINN = ["nur_ww", "sonnentag", "heizpause", "abwesend", "heizkurve"];

/** Platzhalter `{name}` füllen, ohne zu übersetzen. */
function fuellen(text, werte = {}) {
  return Object.entries(werte).reduce((satz, [k, v]) => satz.split(`{${k}}`).join(String(v)), text);
}

/** Eine Bewertung als Aussage, etwa „Sonnenfenster bis 16:16“; `t` übersetzt Vorlage und Werte, `uhr` schreibt „HH:MM“. */
export function markeAussage(b, t = fuellen, uhr = (zeit) => zeit) {
  const ja = b.erfuellt;
  switch (b.name) {
    case "daten":
      return ja ? t("Daten vollständig") : t("Daten fehlen");
    case "prognose":
      return ja ? t("Prognose liegt vor") : t("Prognose fehlt");
    case "fenster":
      return ja ? t("Fenster zu") : t("Fenster offen");
    case "beginn":
      return beginnAussage(b, t, uhr);
    case "sonne":
      if (b.wert === null || b.wert === undefined) return t("Sonnenquote fehlt");
      return t("Sonne {wert}\u202f% (ab {schwelle}\u202f%)", { wert: zahl(b.wert, 0), schwelle: zahl(b.schwelle, 0) });
    case "vorrang":
      return vorrangAussage(b, t);
    case "raeume":
      return raeumeAussage(b, t);
    case "thermostate":
      return ja ? t("Thermostate ruhig") : t("Thermostate fordern Wärme");
    case "at_gedaempft":
      return t("Gedämpfte Außentemperatur {wert} (Grenze {schwelle})", { wert: grad(b.wert), schwelle: grad(b.schwelle) });
    case "tagesmittel":
      return t("Tagesmittel {wert} (Grenze {schwelle})", { wert: grad(b.wert), schwelle: grad(b.schwelle) });
    case "at_prognose":
      return t("Außentemperatur laut Prognose {wert} (Grenze {schwelle})", { wert: grad(b.wert), schwelle: grad(b.schwelle) });
    case "programmwahl":
      if (BETRIEBSARTEN[b.wert]) return t("Betriebswahl {wahl}", { wahl: t(BETRIEBSARTEN[b.wert]) });
      return ja ? t("Betriebswahl im Programm") : t("Betriebswahl außerhalb des Programms");
    case "betriebsart":
      if (ja) return t("Heizkreis im Normalbetrieb");
      return t(HEIZKREIS_BETRIEB[b.wert] || "Heizkreis im Sonderbetrieb");
    case "abwesend":
      return ja ? t("Abwesend") : t("Anwesend");
    case "hausmodell":
      return ja ? t("Hausmodell freigegeben") : t("Hausmodell nicht freigegeben");
    case "sperre":
      return ja ? t("Heizpause frei") : t("Heizpause heute gesperrt");
    case "absenkgrenze":
      if (b.schwelle === null || b.schwelle === undefined) return t("Heizkreis schaltet für eine Heizpause nicht ab");
      return t("Außentemperatur {wert} (Heizpause über {schwelle})", { wert: grad(b.wert), schwelle: grad(b.schwelle) });
    case "brand":
      return ja ? t("Beginn frei") : t("Brennerlauf ohne Puffer");
    default:
      return t(BEWERTUNGEN[b.name] || b.name);
  }
}

/** Im Fenster sein Ende, davor sein Beginn, danach „vorbei“; `wert` ist die Uhrzeit des Laufs. */
function beginnAussage(b, t, uhr) {
  if (!b.schwelle) return b.erfuellt ? t("Im Sonnenfenster") : t("Außerhalb des Sonnenfensters");
  if (b.erfuellt) return t("Sonnenfenster bis {zeit}", { zeit: uhr(b.schwelle) });
  if (b.wert && String(b.wert) < String(b.schwelle)) return t("Sonnenfenster ab {zeit}", { zeit: uhr(b.schwelle) });
  return t("Sonnenfenster vorbei ({zeit})", { zeit: uhr(b.schwelle) });
}

/** Die Fremdwärmequelle mit Namen; ohne Namen das Wort „Fremdwärmequelle“. */
function vorrangAussage(b, t) {
  const quelle = b.quelle || t("Fremdwärmequelle");
  if (!b.erfuellt) return t("{quelle} liefert nicht", { quelle });
  if (b.wert === null || b.wert === undefined) return t("{quelle} liefert", { quelle });
  return t("{quelle} liefert seit {minuten}\u202fmin", { quelle, minuten: zahl(b.wert, 0) });
}

/** Abstand der Räume zum Ziel in Worten. */
function raeumeAussage(b, t) {
  if (b.wert === null || b.wert === undefined) return t("Räume ohne Wert");
  const v = Math.round(Number(b.wert) * 10) / 10;
  if (v === 0) return t("Räume am Ziel");
  const abstand = `${zahl(Math.abs(v))}\u202fK`;
  return v > 0 ? t("Räume {abstand} über Ziel", { abstand }) : t("Räume {abstand} unter Ziel", { abstand });
}

/**
 * Protokoll und Regellauf in einer Folge, neueste zuerst: Läufe zwischen zwei Einträgen bilden eine Gruppe.
 * `schluessel` ist die Zeit des älteren Eintrags darunter, beim ältesten Abschnitt "anfang".
 */
export function protokollMitLaeufen(protokoll = [], laeufe = []) {
  const folge = [];
  let gruppe = [];
  let j = 0;
  const abschliessen = (schluessel) => {
    if (gruppe.length) folge.push({ art: "laeufe", laeufe: gruppe, schluessel });
    gruppe = [];
  };
  for (const eintrag of protokoll) {
    const grenze = Date.parse(eintrag.zeit);
    while (j < laeufe.length && Date.parse(laeufe[j].zeit) > grenze) gruppe.push(laeufe[j++]);
    abschliessen(eintrag.zeit);
    folge.push({ art: "eintrag", eintrag });
  }
  gruppe.push(...laeufe.slice(j));
  abschliessen("anfang");
  return folge;
}

/** Ein Schalter ohne Text: Spur mit Knopf, eingeschaltet mit Haken. */
export function schalterKnopf(an, darf, klein = false) {
  const schalter = document.createElement("button");
  schalter.type = "button";
  schalter.className = `automatik-schalter${klein ? " klein" : ""}${an ? " an" : ""}`;
  schalter.setAttribute("role", "switch");
  schalter.setAttribute("aria-checked", String(!!an));
  schalter.disabled = !darf;
  schalter.appendChild(document.createElement("i"));
  return schalter;
}

/** Ob ein Wert vorliegt; null und undefined zählen nicht. */
export function vorhanden(wert) {
  return wert !== null && wert !== undefined;
}

/** Uhrzeit aus einem ISO-Zeitpunkt, in Zone und Zeitformat aus Home Assistant und der Sprache des Panels. */
export function uhrAus(iso, hass, sprache) {
  return uhrzeitText(iso, hass, sprache);
}

export const AutomatikMixin = (Basis) =>
  class extends Basis {
    // -------------------------------------------------------------------
    // Reiter „Automatik“
    // -------------------------------------------------------------------
    _automatikReiter(anlage) {
      this._automatikHolen();
      this._automatikUhrStellen();
      const lesend = (a) => Boolean(a && a.nur_lesend);
      if (lesend(anlage)) {
        const satz = "Die Automatik ändert Einstellungen der Heizung. Über die LON-Bridge ist das nicht möglich.";
        return [{ id: "automatik", titel: "Automatik", knoten: this._hinweisKnoten(this._t(satz)), voll: true }];
      }
      const daten = this._automatik;
      if (!daten) {
        return [{ id: "automatik", titel: "Automatik", knoten: this._hinweisKnoten(this._ladetext("automatik", "Die Automatik lädt …")) }];
      }
      // Unter „Alle“ fehlen die Kreise hinter einer LON-Bridge, dort lässt sich keine Automatik einrichten.
      const alle = (daten.heizkreise || []).filter((kreis) => !lesend(this._anlagen().find((a) => a.id && a.id === kreis.anlage_id)));
      const eigene = alle.filter((kreis) => !anlage || !anlage.id || kreis.anlage_id === anlage.id);
      // Eingerichtete zuerst: Ein unbenutzter Kreis soll den benutzten nicht nach unten schieben.
      const kreise = [...(this._anlagen().length > 1 ? eigene : alle)].sort(
        (a, b) => Number(!!b.eingerichtet) - Number(!!a.eingerichtet)
      );
      // Im gemeinsamen Raster aller Anlagen sagt erst die Anlage, welcher Kreis gemeint ist.
      const mitAnlage = !anlage && this._anlagen().length > 1;
      const sichtVon = (roh) => this._sicht(this._anlagen().find((a) => a.id && a.id === roh.anlage_id));
      const benannt = kreise.map((roh) => (mitAnlage && roh.anlage ? { ...roh, name: `${roh.anlage} · ${sichtVon(roh)._t(roh.name)}` } : roh));
      // Mehrere Heizkreise stehen nicht untereinander: Chips wählen einen, nur er steht darunter.
      const ort = anlage && anlage.id ? anlage.id : "*alle";
      const gemerkt = (this._einstellungen().heizkreis_wahl || {})[ort];
      const mit = (heizkreis) => benannt.find((k) => k.heizkreis === heizkreis);
      // Ein Sprung aus der Hilfe zeigt seinen Kreis, ohne die Wahl zu ändern.
      const kreis = mit(this._automatikKreisJetzt) || mit(gemerkt) || benannt[0];
      if (!kreis) return [];
      // Unter „Alle“ steht jeder Kreis in der Sprache seiner Anlage, wie die übrigen Reiter.
      const ihre = mitAnlage && this._anlagen().find((a) => a.id && a.id === kreis.anlage_id);
      const bauen = (sicht) => sicht._automatikMitWahl(ort, benannt, kreis, daten);
      return ihre ? this._kartenInSprache(ihre, bauen) : bauen(this);
    }

    /** Die Karten des gewählten Kreises; bei mehreren Kreisen stehen die Chips oben in seinem Block. */
    _automatikMitWahl(ort, kreise, kreis, daten) {
      const karten = this._automatikKreisKarten(kreis, daten);
      if (kreise.length < 2 || !karten.length) return karten;
      const bereich = karten[0].knoten.classList.contains("automatik-bereich") ? karten[0].knoten : document.createElement("div");
      if (bereich !== karten[0].knoten) {
        bereich.className = "automatik-bereich";
        bereich.appendChild(karten[0].knoten);
      }
      const sauber = (teil) => String(teil).replace(/[^A-Za-z0-9_-]/g, "-");
      const ids = { bereich: `automatik-kreis-${sauber(ort)}`, chip: (heizkreis) => `automatik-chip-${sauber(ort)}-${sauber(heizkreis)}` };
      bereich.id = ids.bereich;
      bereich.setAttribute("role", "tabpanel");
      bereich.setAttribute("aria-labelledby", ids.chip(kreis.heizkreis));
      bereich.prepend(this._automatikKreiswahl(ort, kreise, kreis, ids));
      return [{ ...karten[0], knoten: bereich, breite: 3 }, ...karten.slice(1)];
    }

    /**
     * Die Heizkreise als Chips wie die Anlagenwahl; die Wahl gilt je Nutzer und Anlage. Die Leiste
     * bedient das Panel und spricht dessen Sprache; jeder Name steht in der Sprache seiner Anlage.
     */
    _automatikKreiswahl(ort, kreise, gewaehlt, ids) {
      const panel = this._sicht(null);
      const wahl = document.createElement("div");
      wahl.className = "waehler automatik-kreiswahl";
      wahl.setAttribute("role", "tablist");
      wahl.setAttribute("lang", panel._panelSprache());
      wahl.setAttribute("aria-label", panel._t("Heizkreis wählen"));
      kreise.forEach((kreis) => {
        const anlage = this._anlagen().find((a) => a.id && a.id === kreis.anlage_id);
        const taste = document.createElement("button");
        taste.type = "button";
        taste.id = ids.chip(kreis.heizkreis);
        taste.setAttribute("role", "tab");
        taste.setAttribute("aria-selected", String(kreis === gewaehlt));
        taste.setAttribute("aria-controls", ids.bereich);
        taste.dataset.heizkreis = kreis.heizkreis;
        taste.textContent = this._sicht(anlage)._t(kreis.name);
        if (anlage && anlage.sprache) taste.setAttribute("lang", anlage.sprache);
        // Eine offene Empfehlung eines anderen Kreises bleibt sichtbar, wie der Punkt am Reiter.
        const empfehlung = kreis.empfehlung && kreis.konfig && kreis.konfig.aktiv && kreis.konfig.modus === "empfehlen";
        if (empfehlung) {
          taste.classList.add("punkt");
          taste.title = panel._t("Empfehlung offen");
        }
        taste.addEventListener("click", (ereignis) => {
          this._tastaturFokus = ereignis.detail === 0 ? `[data-heizkreis="${kreis.heizkreis}"]` : null;
          const vomSprung = this._automatikKreisJetzt;
          this._automatikKreisJetzt = null;
          const bisher = Object.entries(this._einstellungen().heizkreis_wahl || {}).filter(([schluessel]) => schluessel !== ort);
          const neu = Object.fromEntries([...bisher, [ort, kreis.heizkreis]].slice(-HEIZKREISWAHL_MAX));
          this._einstellungSetzen({ heizkreis_wahl: neu }, "Die Wahl des Heizkreises konnte nicht gespeichert werden.");
          // Zurück zum gespeicherten Kreis ändert keine Einstellung und baut deshalb sonst nichts neu.
          if (vomSprung) this._automatikNeuZeichnen();
        });
        wahl.appendChild(taste);
      });
      this._reiterTastatur(wahl);
      return wahl;
    }

    /** Die Karten eines Heizkreises: Einladung, oder Bereich und Protokoll. */
    _automatikKreisKarten(kreis, daten) {
      const titel = kreis.name;
      if (!kreis.eingerichtet) {
        return [{ id: `automatik:${kreis.heizkreis}`, titel, knoten: this._automatikEinladung(kreis, daten) }];
      }
      return [
        { id: `automatik:${kreis.heizkreis}`, titel, knoten: this._automatikBereich(kreis, daten), breite: 3 },
        { id: `automatik-protokoll:${kreis.heizkreis}`, titel: "Protokoll", knoten: this._automatikProtokoll(kreis) },
      ];
    }

    /** Alle Anlagen in einem Raster: Die Automatik arbeitet je Heizkreis, nicht je Anlage. */
    _automatikAlle() {
      this._hilfe = (this._anlagen()[0] || {}).hilfe || {};
      return this._raster({ id: "alle" }, this._automatikReiter(null), "Keine Heizkreise gefunden.");
    }

    /**
     * Stand vom Server holen. Ein erzwungener Abruf wartet einen laufenden ab, dessen Stand
     * älter sein kann als die gerade geschriebene Änderung; `gespeichert` meldet sie danach.
     */
    async _automatikHolen(erzwingen = false, gespeichert = null) {
      // Mehrere erzwungene Abrufe stellen sich an; sonst liefen nach dem Warten zwei zugleich.
      while (this._automatikLaeuft) {
        if (!erzwingen) return;
        await this._automatikLaeuft;
      }
      if (!erzwingen && this._versuchWartet("automatik")) return;
      if (!erzwingen && this._automatikFrisch()) return;
      if (gespeichert) this._automatikGespeichert = gespeichert;
      if (erzwingen) this._automatikNeubau = true;
      this._automatikLaeuft = this._automatikLaden();
      try {
        await this._automatikLaeuft;
      } finally {
        this._automatikLaeuft = null;
      }
    }

    /** Ob der geladene Stand noch gilt; sonst holt der Reiter ihn beim Öffnen neu. */
    _automatikFrisch() {
      return Boolean(this._automatikZeit) && Date.now() - this._automatikZeit < AUTOMATIK_TAKT_MS;
    }

    async _automatikLaden() {
      try {
        this._automatik = await this._abrufen("heatnexus/automatik");
        this._abrufGelungen("automatik");
        this._automatikZeit = Date.now();
        // Der Takt stört weder Tippen noch Dialog; nach einer eigenen Änderung zeigt der Reiter immer den neuen Stand.
        const ruhig = !this._automatikBearbeitet && !this.shadowRoot.querySelector(".schleier");
        const neubau = this._automatikNeubau || ruhig;
        this._automatikNeubau = false;
        if (this._reiter === "automatik" && neubau) this._automatikNeuZeichnen();
        else this._automatikGespeichert = null;
        if (this._reiter === "hilfe") this._aktualisieren();
      } catch (err) {
        console.warn("HeatNexus: Automatik konnte nicht geladen werden", err);
        const zahl = this._nochmalSpaeter("automatik", () => this._reiter === "automatik" && this._automatikHolen());
        if (zahl === 1 && !this._automatik && this._reiter === "automatik") this._automatikNeuZeichnen();
        this._hilfeZielZeigen();
      }
    }

    /** Die Automatik neu aufbauen, ohne dass die Seite nach oben springt oder das Eingabefeld den Fokus verliert. */
    _automatikNeuZeichnen() {
      const { feld } = (this.shadowRoot.activeElement || {}).dataset || {};
      this._gebaut = false;
      this._zeichnenAnOrt();
      const ziel = feld && [...this.shadowRoot.querySelectorAll("[data-feld]")].find((e) => e.dataset.feld === feld);
      if (ziel) ziel.focus({ preventScroll: true });
    }

    _automatikUhrStellen() {
      // Der Abbau der Oberfläche beendet den Takt; nach der Rückkehr entsteht er neu.
      if (this._automatikUhr && this._zeitgeberListe.has(this._automatikUhr)) return;
      this._automatikUhr = this._takt(() => {
        if (!this.isConnected || this._reiter !== "automatik") {
          this._zeitgeberLoesen(this._automatikUhr);
          this._automatikUhr = null;
          return;
        }
        this._automatikHolen();
      }, AUTOMATIK_TAKT_MS);
    }

    /** Eine eigene Änderung senden und neu laden; `danach` läuft nur, wenn der Server sie angenommen hat. */
    async _automatikAufruf(nachricht, gespeichert = null, danach = null) {
      try {
        await this._hass.callWS(nachricht);
        if (danach) danach();
        this._automatikBearbeitet = this._automatikHatEntwurf();
        await this._automatikHolen(true, gespeichert);
        return true;
      } catch (err) {
        this._melden((err && err.message) || this._t("Die Automatik hat die Änderung nicht übernommen."));
        return false;
      }
    }

    _automatikEinstellen(kreis, aenderung, gespeichert = null, danach = null) {
      return this._automatikAufruf(
        { type: "heatnexus/automatik/einstellen", heizkreis: kreis.heizkreis, ...aenderung },
        gespeichert,
        danach
      );
    }

    /** Ein Schalter, Text vorn und Schalter dahinter; `klein` für die Leiste im Tagesverlauf. */
    _automatikSchalter(text, an, darf, klick, klein = false) {
      const schalter = schalterKnopf(an, darf, klein);
      const beschriftung = document.createElement("span");
      beschriftung.textContent = this._t(text);
      schalter.prepend(beschriftung);
      schalter.addEventListener("click", klick);
      return schalter;
    }

    // --- Karte ---------------------------------------------------------
    /** Kopfkarte, drei Kennwerte, Tagesverlauf und Einstellungen untereinander. */
    _automatikBereich(kreis, daten) {
      const bereich = document.createElement("div");
      bereich.className = "automatik-bereich";
      const darf = !!daten.darf_aendern;
      bereich.append(
        this._automatikKarte(kreis, daten),
        this._automatikKennwerte(kreis),
        this._automatikTag(kreis),
        this._automatikErweitert(kreis, daten, darf)
      );
      return bereich;
    }

    _automatikAusfall(kreis) {
      return this._ausfall(this._anlagen().find((a) => a.id && a.id === kreis.anlage_id));
    }

    /** Marke und Text im Kopf: der Ausfall vor einem nicht geschriebenen Eingriff, dieser vor dem Zustand. */
    _automatikStand(kreis) {
      const ausfall = this._automatikAusfall(kreis);
      const offen = kreis.nicht_geschrieben;
      // Läuft noch ein eigener Eingriff, zeigt die Marke ihn; was scheiterte, steht darunter.
      const zustand = (offen && offen.gilt) || kreis.zustand;
      const stand = { hinweis: "", warum: begruendungstext(kreis.begruendung) };
      if (offen) {
        const zeit = offen.ab ? uhrAus(offen.ab, this._hass, this._panelSprache()) : "";
        stand.warum = [stand.warum, this._tMit(HINDERNISSE[offen.grund] || "", { zeit })].filter(Boolean).join(" ");
      }
      if (ausfall) {
        stand.hinweis = this._ausfallSatz(
          ausfall,
          "Die Steuerung antwortet seit {zeit} Uhr nicht. Die Werte sind von diesem Zeitpunkt. Eingriffe sind erst wieder möglich, wenn sie antwortet.",
          "Die Steuerung antwortet nicht. Die Werte sind veraltet. Eingriffe sind erst wieder möglich, wenn sie antwortet."
        );
      }
      if (ausfall && kreis.konfig.aktiv) return { ...stand, art: "keine_daten", marke: this._t("Wartet auf die Steuerung") };
      if (offen && !offen.gilt) return { ...stand, art: "nicht_geschrieben", marke: this._t("Nicht geschrieben") };
      // Im Programm, aber an der Steuerung abgeschaltet: Die Marke sagt das, statt „Heizen nach Programm“.
      const aus = zustand === "programm" && !!kreis.heizkreis_aus;
      const beobachtet = kreis.konfig.modus === "beobachten" && kreis.konfig.aktiv;
      const name = this._t(aus ? "Heizkreis aus" : ZUSTAENDE[zustand] || zustand);
      const marke = beobachtet ? `${name} · ${this._t("beobachtet")}` : name;
      return { ...stand, art: aus ? "steuerung-aus" : zustand, marke };
    }

    _automatikKarte(kreis, daten) {
      const karte = this._karte(kreis.name, this._hilfe && this._hilfe.Automatik);
      karte.classList.add("automatik");
      const darf = !!daten.darf_aendern;
      const kopf = karte.querySelector(".kartenkopf");
      const marke = document.createElement("span");
      marke.className = "automatik-marke";
      const bearbeiten = document.createElement("button");
      bearbeiten.type = "button";
      bearbeiten.className = "automatik-knopf leise klein";
      bearbeiten.textContent = this._t("Einrichtung bearbeiten");
      bearbeiten.disabled = !darf;
      bearbeiten.dataset.stelle = "einrichtung";
      bearbeiten.addEventListener("click", () => this._automatikDialog(kreis));
      this._klickbar(marke, (kreis.entitaeten || {}).zustand);
      if (kopf) {
        const titel = kopf.querySelector("h2");
        kopf.insertBefore(bearbeiten, kopf.querySelector(".fragezeichen"));
        kopf.insertBefore(marke, titel ? titel.nextSibling : kopf.firstChild);
        kopf.parentElement.insertBefore(this._automatikMeta(kreis), kopf.nextSibling);
      }

      const warum = document.createElement("div");
      warum.className = "automatik-warum";
      const hinweisAusfall = document.createElement("div");
      hinweisAusfall.className = "automatik-warum";
      karte.append(hinweisAusfall, warum);
      // Beginn und Ende eines Ausfalls erscheinen sofort, nicht erst mit dem nächsten Takt des Reiters.
      let art = null;
      const zeichnen = () => {
        const stand = this._automatikStand(kreis);
        if (art) marke.classList.remove(`z-${art}`);
        art = stand.art;
        marke.classList.add(`z-${art}`);
        marke.textContent = stand.marke;
        hinweisAusfall.textContent = stand.hinweis;
        hinweisAusfall.hidden = !stand.hinweis;
        warum.textContent = stand.warum;
      };
      zeichnen();
      this._bindungen.push(zeichnen);
      const kern = this._automatikKern((kreis.kern || {}).bewertungen, (kreis.kern || {}).anstehend);
      if (kern) karte.appendChild(kern);
      karte.appendChild(this._automatikSteuerzeile(kreis, darf));
      const hinweis = this._automatikHinweis(kreis, darf);
      if (hinweis) karte.appendChild(hinweis);
      return karte;
    }

    /** Ein Segment aus Tasten: die gewählte trägt den Rand, die geltende Tönung und Punkt wie in den Zeitprogrammen.
        `gilt` liefert die geltende bei jedem Abruf neu, sonst bliebe sie während eines Ausfalls stehen. */
    _automatikSegment(titel, klasse, eintraege, gewaehlt, gilt, darf, waehlen) {
      const gruppe = document.createElement("div");
      gruppe.className = "automatik-gruppe";
      const beschriftung = document.createElement("span");
      beschriftung.className = "automatik-gruppentitel";
      beschriftung.textContent = this._t(titel);
      const segment = document.createElement("div");
      segment.className = `automatik-segment${klasse ? ` ${klasse}` : ""}`;
      eintraege.forEach(([wert, text, tipp]) => {
        const taste = document.createElement("button");
        taste.type = "button";
        const name = document.createElement("span");
        name.textContent = this._t(text);
        const punkt = document.createElement("i");
        punkt.className = "automatik-punkt-gilt";
        taste.appendChild(name);
        const markieren = () => {
          const geltend = gilt() === wert;
          taste.classList.toggle("gilt", geltend);
          taste.title = tipp ? this._t(tipp) : geltend ? this._t("gilt") : "";
          if (geltend) {
            taste.setAttribute("aria-label", this._tMit("{programm}, gilt", { programm: name.textContent }));
            taste.prepend(punkt);
          } else {
            taste.removeAttribute("aria-label");
            punkt.remove();
          }
        };
        markieren();
        this._bindungen.push(markieren);
        taste.disabled = !darf;
        taste.setAttribute("aria-pressed", String(gewaehlt === wert));
        taste.addEventListener("click", () => {
          if (gewaehlt !== wert) waehlen(wert);
        });
        segment.appendChild(taste);
      });
      // Am Handy erscheint kein `title`; das „?“ zeigt dieselben Tipps.
      const tipps = eintraege.filter(([, , tipp]) => tipp).map(([, , tipp]) => this._t(tipp));
      if (tipps.length) beschriftung.appendChild(this._fragezeichen(titel, tipps.join(". ") + "."));
      gruppe.append(beschriftung, segment);
      return gruppe;
    }

    /** Was wirkt: aus; nichts bei Sicherheitsregel, Pause, Fenster, Ausfall oder einem nicht geschriebenen
        Eingriff; sonst Beobachten in einer Rechenwoche. */
    _automatikGilt(kreis, modus, stil) {
      if (modus === "aus") return { modus, stil: null };
      const ruht = ["sicherheit", "pausiert", "fenster"].includes(kreis.zustand);
      if (ruht || kreis.nicht_geschrieben || this._automatikAusfall(kreis)) return { modus: null, stil: null };
      return { modus: kreis.messblock === "haette" ? "beobachten" : modus, stil };
    }

    _automatikSteuerzeile(kreis, darf) {
      const zeile = document.createElement("div");
      zeile.className = "automatik-zeile";
      const gewaehlt = kreis.konfig.aktiv ? kreis.konfig.modus : "aus";
      const stilGewaehlt = kreis.konfig.ausrichtung || "ausgewogen";
      const gilt = () => this._automatikGilt(kreis, gewaehlt, stilGewaehlt);
      // „Aus" ist dieselbe Auswahl wie die Modi, wie bei der Entität „Automatik-Modus".
      const modus = this._automatikSegment(
        "Modus",
        "",
        [
          ["aus", "Aus"],
          ["beobachten", "Beobachten"],
          ["empfehlen", "Manuell mit Empfehlung"],
          ["schalten", "Automatisch"],
        ],
        gewaehlt,
        () => gilt().modus,
        darf,
        (wert) =>
          this._automatikEinstellen(kreis, wert === "aus" ? { aktiv: false } : { aktiv: true, modus: wert })
      );
      // Die Ausrichtung ist die Einstellung, die man im Alltag wechselt; sie steht deshalb hier.
      const stil = this._automatikSegment(
        "Stil",
        "ausrichtung",
        [
          ["eco", "Eco", AUSRICHTUNGEN[0][1]],
          ["ausgewogen", "Ausgewogen", AUSRICHTUNGEN[1][1]],
          ["komfort", "Komfort", AUSRICHTUNGEN[2][1]],
        ],
        stilGewaehlt,
        () => gilt().stil,
        darf,
        (wert) => this._automatikEinstellen(kreis, { ausrichtung: wert })
      );
      modus.dataset.stelle = "modus";
      zeile.append(modus, stil);
      return zeile;
    }

    /** Unter dem Titel: Heizfläche, Eingriffe, frühester Beginn, Modus seit. */
    _automatikMeta(kreis) {
      const k = kreis.kennwerte || {};
      const meta = document.createElement("div");
      meta.className = "automatik-meta";
      const teil = (text) => {
        const span = document.createElement("span");
        span.textContent = text;
        meta.appendChild(span);
        return span;
      };
      const flaeche = HEIZFLAECHEN.find(([name]) => name === kreis.konfig.heizflaechen);
      const profil = PROFILE.find(([name]) => name === kreis.konfig.profil);
      teil(this._t(flaeche ? flaeche[1] : profil ? profil[1] : kreis.konfig.profil || ""));
      const entitaeten = kreis.entitaeten || {};
      this._klickbar(teil(this._tMit("{zahl} von {budget} Eingriffen heute", { zahl: k.eingriffe ?? 0, budget: k.budget ?? "–" })), entitaeten.eingriffe);
      if (k.fruehester_beginn) {
        this._klickbar(teil(this._tMit("Frühester Beginn {zeit}", { zeit: uhrAus(k.fruehester_beginn, this._hass, this._panelSprache()) })), entitaeten.naechste_entscheidung);
      }
      if (k.modus_seit && MIT_BEGINN.includes(kreis.zustand) && !kreis.nicht_geschrieben) {
        const seit = teil(this._tMit("{modus} seit {zeit}", { modus: this._t(ZUSTAENDE[kreis.zustand]), zeit: zeitpunktText(k.modus_seit, this._hass, undefined, this._panelSprache()) }));
        // Während eines Ausfalls ist offen, was an der Steuerung gilt.
        this._bindungen.push(() => (seit.hidden = !!this._automatikAusfall(kreis)));
      }
      return meta;
    }

    /** Eine offene Empfehlung: Begründung, Knöpfe zum Übernehmen und Verwerfen. */
    _automatikEmpfehlung(kreis, darf) {
      const empfehlung = kreis.empfehlung;
      if (!empfehlung || !kreis.konfig.aktiv || kreis.konfig.modus !== "empfehlen") return null;
      const hinweis = document.createElement("div");
      hinweis.className = "automatik-hinweis empfehlung";
      hinweis.setAttribute("role", "status");
      const text = document.createElement("div");
      text.className = "text";
      // Die Überschrift zeigt, dass dieser Kasten auf eine Antwort wartet; wie der Punkt am Reiter.
      const titel = document.createElement("div");
      titel.className = "empfehlung-titel";
      const wort = document.createElement("span");
      wort.textContent = this._t("Empfehlung");
      titel.append(this._symbolKnoten("mdi:lightbulb-on-outline"), wort);
      const grund = document.createElement("div");
      grund.className = "empfehlung-grund";
      grund.textContent = begruendungstext(empfehlung.begruendung);
      text.append(titel, grund);
      const kern = this._automatikKern((kreis.kern || {}).bewertungen);
      if (kern) text.appendChild(kern);
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "automatik-knopf";
      taste.disabled = !darf;
      taste.textContent = this._t("Übernehmen");
      taste.addEventListener("click", () =>
        this._automatikAufruf({ type: "heatnexus/automatik/empfehlung_uebernehmen", heizkreis: kreis.heizkreis })
      );
      const verwerfen = document.createElement("button");
      verwerfen.type = "button";
      verwerfen.className = "automatik-knopf leise";
      verwerfen.disabled = !darf;
      verwerfen.textContent = this._t("Verwerfen");
      verwerfen.addEventListener("click", () =>
        this._automatikAufruf({ type: "heatnexus/automatik/empfehlung_verwerfen", heizkreis: kreis.heizkreis })
      );
      hinweis.append(text, taste, verwerfen);
      return hinweis;
    }

    _automatikHinweis(kreis, darf) {
      const empfohlen = this._automatikEmpfehlung(kreis, darf);
      if (empfohlen) return empfohlen;
      const pausiert = kreis.zustand === "pausiert";
      const beobachtet = kreis.konfig.modus === "beobachten" && kreis.konfig.aktiv;
      if (!pausiert && !beobachtet && kreis.messblock === "haette") {
        const messung = document.createElement("div");
        messung.className = "automatik-hinweis";
        const satz = document.createElement("div");
        satz.className = "text";
        satz.textContent = this._t("Diese Woche rechnet die Automatik für die Messung nur mit und beginnt keine Eingriffe. Der Schutz bei Gefahr bleibt aktiv, und laufende Eingriffe nimmt sie weiterhin zurück.");
        messung.append(satz);
        return messung;
      }
      if (!pausiert && !beobachtet) return null;
      const hinweis = document.createElement("div");
      hinweis.className = "automatik-hinweis";
      const text = document.createElement("div");
      text.className = "text";
      const taste = document.createElement("button");
      taste.type = "button";
      taste.disabled = !darf;
      if (pausiert) {
        text.textContent = begruendungstext(kreis.begruendung);
        taste.className = "automatik-knopf";
        taste.textContent = this._t("Wieder übernehmen");
        taste.addEventListener("click", () =>
          this._automatikAufruf({ type: "heatnexus/automatik/uebernehmen", heizkreis: kreis.heizkreis })
        );
      } else {
        const tage = Math.max(0, Math.floor((Date.now() - Date.parse(kreis.beobachtet_seit)) / 86400000));
        const datum = tagMonatIn(kreis.beobachtet_seit, zeitzone(this._hass), this._hass, this._panelSprache());
        text.textContent = this._tMit("Beobachtungsmodus seit dem {datum} – vorgemerkte Eingriffe: {anzahl}. Nichts davon ging an die Steuerung.", { datum, anzahl: kreis.vorgemerkt || 0 });
        taste.className = tage >= 7 ? "automatik-knopf" : "automatik-knopf leise";
        taste.textContent = this._t("Jetzt scharf schalten");
        taste.addEventListener("click", () => this._automatikEinstellen(kreis, { modus: "schalten" }));
      }
      // Sonderbetrieb und eine fremde Vorgabe enden an der Steuerung; dort hebt die Taste nichts auf.
      const wirkt = !pausiert || !!kreis.pausiert_bis;
      hinweis.append(text, ...(wirkt ? [taste] : []));
      return hinweis;
    }

    // --- Regellauf und Kernbewertungen ---------------------------------
    /** Eine Bewertung als kleine Marke mit Aussage; unerfüllte heben sich farbig ab. */
    _bewertungMarke(b) {
      const marke = document.createElement("span");
      marke.className = `bewertung ${b.erfuellt ? "ja" : "nein"}${b.entscheidend ? " kern" : ""}`;
      marke.textContent = markeAussage(
        b,
        (text, werte = {}) => this._tMit(text, werte),
        (zeit) => tageszeitText(zeit, this._hass, this._panelSprache())
      );
      return marke;
    }

    /** Unter der Begründung: was gerade entscheidet, davor ein anstehender Wechsel mit Zählerstand. */
    _automatikKern(bewertungen = [], a = null) {
      if (!bewertungen.length && !a) return null;
      const zeile = document.createElement("div");
      zeile.className = "automatik-kern";
      if (a) {
        const text = document.createElement("span");
        text.className = "anstehend";
        text.textContent = a.halten_bis
          ? this._tMit("Hält bis {zeit}", { zeit: uhrAus(a.halten_bis, this._hass, this._panelSprache()) })
          : this._tMit("Bald: {zustand} – {n} von {noetig} Prüfungen", {
              zustand: this._t(ZUSTAENDE[a.zustand] || a.zustand),
              n: a.zaehler,
              noetig: a.noetig,
            });
        zeile.appendChild(text);
      }
      bewertungen.forEach((b) => zeile.appendChild(this._bewertungMarke(b)));
      return zeile;
    }

    /** Kopfzeile und Pille eines Laufs; ein ruhiger oder geschriebener Lauf braucht keine Pille. */
    _laufKopf(e) {
      const name = (zustand) => this._t(ZUSTAENDE[zustand] || zustand);
      if (e.ergebnis === "schreibt") return { text: this._tMit("{zustand} geschrieben", { zustand: name(e.zustand) }) };
      if (e.ergebnis === "bleibt") {
        return { text: e.zustand === "programm" ? name(e.zustand) : this._tMit("{zustand} läuft", { zustand: name(e.zustand) }) };
      }
      if (e.ergebnis === "wechselt") {
        const zurueck = e.zustand === "programm" && MIT_ABLAUF.has(e.vorher);
        return {
          text: this._tMit("{zustand} endet", { zustand: name(e.vorher) }),
          pille: zurueck
            ? this._t("Steuerung kehrt zum Programm zurück")
            : this._tMit("jetzt {zustand}, ohne Schreiben", { zustand: name(e.zustand) }),
        };
      }
      const zaehler = e.zaehler ? ` ${e.zaehler}/${e.noetig}` : "";
      return { text: `${name(e.kandidat)}${zaehler}`, pille: this._t(ERGEBNISSE[e.ergebnis] || e.ergebnis) };
    }

    /** Ein Lauf der Regel: Zeit, Kopfzeile, Pille und die Marken der Bewertungen. */
    _automatikLaufZeile(e) {
      const zeile = document.createElement("li");
      const zeit = document.createElement("span");
      zeit.className = "zeit";
      zeit.textContent = uhrAus(e.zeit, this._hass, this._panelSprache());
      const inhalt = document.createElement("div");
      inhalt.className = "inhalt";
      const kopf = this._laufKopf(e);
      const kopfzeile = document.createElement("div");
      kopfzeile.className = `lauf ${e.ergebnis}`;
      kopfzeile.textContent = kopf.text;
      inhalt.appendChild(kopfzeile);
      if (kopf.pille) {
        const art = document.createElement("span");
        art.className = `art ${e.ergebnis}`;
        art.textContent = kopf.pille;
        inhalt.appendChild(art);
      }
      // Der Server liefert je Zeile nur, was entscheidet oder gegenüber dem vorigen Lauf kippte.
      if ((e.bewertungen || []).length) {
        const marken = document.createElement("div");
        marken.className = "automatik-kern";
        e.bewertungen.forEach((b) => marken.appendChild(this._bewertungMarke(b)));
        inhalt.appendChild(marken);
      }
      zeile.append(zeit, inhalt);
      return zeile;
    }

    /** Läufe zwischen zwei Protokolleinträgen als aufklappbare Zeile; offen bleibt offen beim Nachladen. */
    _automatikLaeufe(kreis, gruppe) {
      const zeile = document.createElement("li");
      zeile.className = "automatik-laeufe";
      const bereich = document.createElement("details");
      const schluessel = `${kreis.heizkreis}|${gruppe.schluessel}`;
      this._automatikLaeufeOffen = this._automatikLaeufeOffen || new Set();
      bereich.open = this._automatikLaeufeOffen.has(schluessel);
      bereich.addEventListener("toggle", () => {
        if (bereich.open) this._automatikLaeufeOffen.add(schluessel);
        else this._automatikLaeufeOffen.delete(schluessel);
      });
      const [neuester] = gruppe.laeufe;
      const anzahl = gruppe.laeufe.length;
      const teile = [
        anzahl === 1 ? this._t("1 Prüfung") : this._tMit("{zahl} Prüfungen", { zahl: anzahl }),
        this._tMit("jetzt {zustand}", { zustand: this._t(ZUSTAENDE[neuester.zustand] || neuester.zustand) }),
      ];
      const gezaehlt = gruppe.laeufe.filter((e) => e.zaehler);
      if (gezaehlt.length) {
        const hoechster = gezaehlt.reduce((a, e) => (e.zaehler > a.zaehler ? e : a));
        teile.push(this._tMit("Zähler bis {stand}", { stand: `${hoechster.zaehler}/${hoechster.noetig}` }));
      }
      const kopf = document.createElement("summary");
      const text = document.createElement("span");
      text.textContent = teile.join(" · ");
      kopf.append(this._symbolKnoten("mdi:chevron-down", "pfeil"), text);
      const liste = document.createElement("ul");
      liste.className = "automatik-protokoll automatik-regellauf";
      gruppe.laeufe.forEach((e) => liste.appendChild(this._automatikLaufZeile(e)));
      bereich.append(kopf, liste);
      zeile.appendChild(bereich);
      return zeile;
    }

    /** „Alle anzeigen“ im Kartenkopf einer langen Liste; gibt zurück, ob gerade alle sichtbar sind. */
    _automatikAlleUmschalten(karte, menge, heizkreis, lang) {
      const alle = menge.has(heizkreis);
      const kopf = karte.querySelector(".kartenkopf");
      if (!kopf || !lang) return alle;
      const umschalten = document.createElement("button");
      umschalten.type = "button";
      umschalten.className = "automatik-verweis";
      umschalten.textContent = this._t(alle ? "Weniger anzeigen" : "Alle anzeigen");
      umschalten.setAttribute("aria-expanded", String(alle));
      umschalten.addEventListener("click", () => {
        if (alle) menge.delete(heizkreis);
        else menge.add(heizkreis);
        this._automatikNeuZeichnen();
      });
      kopf.appendChild(umschalten);
      return alle;
    }

    // --- Protokoll -----------------------------------------------------
    /** Einträge nach Tagen: Heute, Gestern, dann das Datum; dazwischen die Läufe der Regel, aufklappbar. */
    _automatikProtokoll(kreis) {
      const karte = this._karte("Protokoll");
      karte.classList.add("automatik-protokollkarte");
      const folge = protokollMitLaeufen(kreis.protokoll || [], kreis.regellauf || []);
      // Gekürzt wird nach Protokolleinträgen; Läufe darüber bleiben sichtbar.
      let ende = 0;
      for (let gezaehlt = 0; ende < folge.length && gezaehlt < PROTOKOLL_KURZ; ende += 1) {
        if (folge[ende].art === "eintrag") gezaehlt += 1;
      }
      this._automatikProtokollAlle = this._automatikProtokollAlle || new Set();
      const alle = this._automatikAlleUmschalten(karte, this._automatikProtokollAlle, kreis.heizkreis, folge.length > ende);
      if (!folge.length) karte.appendChild(this._hinweisKnoten("Noch keine Entscheidung."));
      const zone = zeitzone(this._hass);
      const namen = { [kalendertagIn(Date.now(), zone)]: "Heute", [vortagIn(Date.now(), zone)]: "Gestern" };
      let liste = null;
      let letzterTag = null;
      (alle ? folge : folge.slice(0, ende)).forEach((teil) => {
        const datum = new Date(teil.art === "eintrag" ? teil.eintrag.zeit : teil.laeufe[0].zeit);
        const tag = kalendertagIn(datum, zone);
        if (tag !== letzterTag) {
          letzterTag = tag;
          const ueberschrift = document.createElement("h4");
          ueberschrift.className = "automatik-protokolltag";
          ueberschrift.textContent = namen[tag] ? this._t(namen[tag]) : tagMonatIn(datum, zone, this._hass, this._panelSprache());
          liste = document.createElement("ul");
          liste.className = "automatik-protokoll";
          karte.append(ueberschrift, liste);
        }
        liste.appendChild(teil.art === "eintrag" ? this._automatikProtokollZeile(teil.eintrag) : this._automatikLaeufe(kreis, teil));
      });
      return karte;
    }

    _automatikProtokollZeile(eintrag) {
      const zeile = document.createElement("li");
      const zeit = document.createElement("span");
      zeit.className = "zeit";
      zeit.textContent = uhrAus(new Date(eintrag.zeit), this._hass, this._panelSprache());
      const inhalt = document.createElement("div");
      inhalt.className = "inhalt";
      const text = document.createElement("div");
      text.textContent = begruendungstext(eintrag.text);
      const art = document.createElement("span");
      art.className = `art ${eintrag.art}`;
      art.textContent = this._t(PROTOKOLL_ARTEN[eintrag.art] || eintrag.art);
      if (eintrag.nachgespielt) art.textContent += ` · ${this._t("vorberechnet")}`;
      inhalt.append(text, art);
      zeile.append(zeit, inhalt);
      return zeile;
    }
  };
