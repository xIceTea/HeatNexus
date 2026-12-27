/**
 * Reihenfolge und Sichtbarkeit der Karten.
 *
 * Reine Funktionen ohne Zustand – deshalb eigene Datei und deshalb
 * prüfbar: `tests/test_anordnung.py` lädt genau dieses Modul in Node und
 * vergleicht sein Ergebnis mit der Python-Fassung in `anordnung.py`.
 * Laufen die beiden auseinander, verschiebt der Browser Karten anders als
 * der Server sie speichert.
 */

export const OHNE_WERT = ["unavailable", "unknown", "none", ""];

// Wie lange „übertragen ✓" stehen bleibt, bevor wieder der Zustand erscheint.
//
// **Muss ausgeführt werden.** Beim Schnitt in ES-Module blieben die beiden
// Zeitwerte hier ohne `export` liegen, während die Oberfläche sie weiter
// benutzte. Ergebnis: Beim ersten Aufräumen einer Rückmeldung flog ein
// `ReferenceError`, und „wird ausgeführt …" blieb für immer stehen.
export const RUECKMELDUNG_MS = 4000;

/** Wie lange ein Zahlenfeld nach der letzten Eingabe wartet, bevor es
 *  überträgt. Ohne die Pause ginge jede getippte Ziffer einzeln zur
 *  Anlage - bei "15" erst die 1, dann die 15. */
export const ZAHL_VERZOEGERUNG_MS = 2500;

// Wie lange auf die Bestätigung der Anlage gewartet wird, bevor die
// Rückmeldung aufgibt. Die Anlage wird nur alle 30 s abgefragt – drei
// Minuten reichen also für mehrere Versuche. Länger zu warten hilft nicht:
// Wird der Vorgang inzwischen an der Anlage selbst abgebrochen, bliebe
// „wird ausgeführt …" sonst minutenlang stehen, obwohl nichts mehr läuft.
export const BESTAETIGUNG_MAX_MS = 3 * 60 * 1000;

/**
 * Wie lange eine Bedienung ihrem eigenen Ergebnis glaubt, bevor wieder die
 * Anlage recht bekommt.
 *
 * Die Anlage wird alle 30 s abgefragt, und dazwischen meldet sie noch den
 * alten Stand. Ohne diese Annahme:
 *
 * * „Warmwasser laden abbrechen" liess die Taste unverändert auf „läuft"
 *   stehen – es sah aus, als sei der Druck ins Leere gegangen, also drückte
 *   man noch einmal;
 * * ein Zahlenfeld sprang nach dem Tippen auf den alten Wert zurück und zwei
 *   Sekunden später auf den neuen.
 *
 * Beides zeigt deshalb sofort, was bedient wurde, und hält daran fest, bis
 * die Anlage dasselbe meldet oder diese Zeit um ist. Etwas mehr als ein
 * Abrufabstand, damit ein knapp verpasster Durchlauf noch zählt.
 */
export const ANNAHME_MS = 45 * 1000;

/**
 * Wie lange eine Taste nach einem Druck gesperrt bleibt.
 *
 * Bewusst kürzer als die Annahme: Die Sperre soll nur verhindern, dass ein
 * zweiter Druck den ersten überholt. An die Annahme gekoppelt hielte sie auch
 * dann, wenn die Anlage den Auftrag nie übernimmt – die Annahme wird in dem
 * Fall nicht verbraucht. Ein gezieltes Nachlesen ist nach gut einer Sekunde
 * zurück.
 */
export const SPERRE_MS = 5 * 1000;

/**
 * Wann nach einer Bedienung nachgelesen wird, in Sekunden nach dem Befehl.
 *
 * Die Steuerung rechnet einen neuen Sollwert unterschiedlich schnell: mal in
 * Sekunden, mal erst nach einer Minute. Die Abstände wachsen deshalb, und
 * gelesen wird nur, solange sich noch nichts bewegt hat.
 */
export const NACHFASS_PLAN = [0, 4, 8, 12, 20, 30, 45, 60];

/**
 * Wie lange der Sollwert nach einer Betriebswahl „lädt …" zeigt, höchstens.
 * Ändert er sich früher, erscheint der neue Wert sofort.
 */
export const SOLLWERT_WARTEN_MS = 45 * 1000;

/**
 * Wie oft ein Abbruch nachgesetzt wird, den die Anlage überging.
 *
 * Wiederholt wird ausschließlich die Freigabe auf Nein – ein Zustand, kein
 * Auslöser, und damit gefahrlos wiederholbar. Die Betriebswahl bleibt außen
 * vor: Ein zusätzlicher Befehl dorthin macht den Abbruch unwirksam.
 */
export const ABBRUCH_VERSUCHE = 2;
export const ABBRUCH_PAUSE_MS = 6 * 1000;

export const REITER = [
  { schluessel: "uebersicht", titel: "Übersicht", symbol: "mdi:view-dashboard-outline" },
  { schluessel: "steuerung", titel: "Steuerung", symbol: "mdi:tune-vertical" },
  { schluessel: "automatik", titel: "Automatik", symbol: "mdi:weather-sunny-alert" },
  { schluessel: "befund", titel: "Auswertung", symbol: "mdi:clipboard-pulse-outline" },
  { schluessel: "wartung", titel: "Wartung", symbol: "mdi:wrench-outline" },
  { schluessel: "verlauf", titel: "Verlauf", symbol: "mdi:chart-line" },
  { schluessel: "zeitprogramme", titel: "Zeitprogramme", symbol: "mdi:calendar-clock" },
  { schluessel: "hilfe", titel: "Hilfe", symbol: "mdi:help-circle-outline" },
];

// Farbsätze der Oberfläche. Die Schlüssel decken sich mit `schema.FARBSAETZE`
// auf der Serverseite - was hier gewählt wird, muss dort gespeichert werden
// können. Die Werte stehen in `PALETTEN` und gelten für Oberfläche und
// Schaubild gemeinsam.

// Marke in der Kopfzeile, Weg zur Seitenleiste und Ansicht „Alle“. Die Schlüssel
// decken sich mit `KOPFSTILE`, `MENUESTILE` und `ALLESTILE` in `anordnung.py`.
export const KOPFSTILE = [
  { schluessel: "standard", titel: "Standard", hinweis: "Zeichen, Name und Hersteller", farbig: false, unterzeile: true },
  { schluessel: "schlicht", titel: "Schlicht", hinweis: "Zeichen und Name ohne Hersteller", farbig: false, unterzeile: false },
  {
    schluessel: "farbig",
    titel: "Farbig",
    hinweis: "Name in den Farben des Zeichens, Hersteller darunter",
    farbig: true,
    unterzeile: true,
  },
  {
    schluessel: "farbig_schlicht",
    titel: "Farbig schlicht",
    hinweis: "Nur der Name in den Farben des Zeichens",
    farbig: true,
    unterzeile: false,
  },
];
export const MENUESTILE = [
  { schluessel: "zeichen", titel: "Über das Zeichen", hinweis: "Ein Klick auf das Zeichen öffnet die Seitenleiste" },
  { schluessel: "taste", titel: "Eigene Menütaste", hinweis: "Eine Menütaste steht vor dem Zeichen" },
];
export const ALLESTILE = [
  { schluessel: "getrennt", titel: "Getrennt", hinweis: "Jede Anlage für sich, untereinander" },
  { schluessel: "zusammen", titel: "Zusammen", hinweis: "Gleiche Karten in einem Rahmen, ein Abschnitt je Anlage" },
];
// Wie die Seite „Einstellungen“ ihre Bereiche zeigt; die Schlüssel decken sich mit `EINSTELLUNGSANSICHTEN` in `anordnung.py`.
export const EINSTELLUNGSANSICHTEN = [
  { schluessel: "liste", titel: "Liste", symbol: "mdi:format-list-bulleted" },
  { schluessel: "seite", titel: "Eine Seite", symbol: "mdi:view-agenda-outline" },
];
// Strang im Schaubild und Größe je Anlagenteil. Die Schlüssel decken sich mit
// `STRANGSTILE` und `STRANGGROESSEN` in `anordnung.py`.
export const STRANGSTILE = [
  { schluessel: "umbrechen", titel: "Umbrechen", hinweis: "Was nicht in die Karte passt, steht in der nächsten Reihe" },
  { schluessel: "verkleinern", titel: "Verkleinern", hinweis: "Bei wenig Platz werden die Anlagenteile kleiner" },
];
export const STRANGGROESSEN = [
  { schluessel: "klein", titel: "Klein (80 px)", hinweis: "Jedes Anlagenteil ist 80 Pixel breit", pixel: 80 },
  { schluessel: "mittel", titel: "Mittel (120 px)", hinweis: "Jedes Anlagenteil ist 120 Pixel breit", pixel: 120 },
  { schluessel: "gross", titel: "Groß (160 px)", hinweis: "Jedes Anlagenteil ist 160 Pixel breit", pixel: 160 },
];
// Größe und Lage der Werte im Schaubild. Die Schlüssel decken sich mit
// `WERTEGROESSEN` und `WERTELAGEN` in `anordnung.py`. „Mittel“ ist das bisherige Maß.
export const WERTEGROESSEN = [
  { schluessel: "klein", titel: "Klein", hinweis: "Kleine Schrift für viele Anlagenteile", faktor: 1 },
  { schluessel: "mittel", titel: "Mittel", hinweis: "Die übliche Schrift", faktor: 1.25 },
  { schluessel: "gross", titel: "Groß", hinweis: "Große Schrift für einen Bildschirm in der Ferne", faktor: 1.5 },
];
export const WERTELAGEN = [
  { schluessel: "automatisch", titel: "Automatisch", hinweis: "Unter dem Bild, sobald ein Anlagenteil schmaler als 100 px steht" },
  { schluessel: "bild", titel: "Im Bild", hinweis: "Die Werte stehen immer in der Zeichnung" },
  { schluessel: "unter", titel: "Unter dem Bild", hinweis: "Die Werte stehen immer mit Namen unter der Zeichnung" },
];

export const VERBINDUNGSANZEIGEN = [
  { schluessel: "probleme", titel: "Bei Problemen", hinweis: "Nur wenn die Steuerung träge, überlastet oder gestört antwortet" },
  { schluessel: "immer", titel: "Immer", hinweis: "Auch bei stabiler Verbindung" },
];

// Wo die Plaketten für Zustand, Meldungen und Verbindung in der Übersicht stehen. Muss zu `PLAKETTEN_ORTE` in `anordnung.py` passen.
export const PLAKETTEN_ORTE = [
  { schluessel: "status", titel: "Im Systemstatus", hinweis: "Oben in der Karte „Systemstatus“" },
  { schluessel: "schaubild", titel: "Über dem Schaubild", hinweis: "Unter dem Kopf der Anlagenübersicht" },
];

export const VERBINDUNG_MS = [
  { schluessel: "an", titel: "Ein", hinweis: "Die Antwortzeit steht hinter dem Zustand" },
  { schluessel: "aus", titel: "Aus", hinweis: "Nur der Zustand" },
];

// Wo die Schaltzeiten eines Zeitprogramms stehen: als Tabelle unter dem Balken oder als Werte in ihm.
export const ZP_SCHALTZEITEN = [
  { schluessel: "tabelle", titel: "Als Liste", hinweis: "Schmaler Balken, Zeiten und Werte zum Aufklappen" },
  { schluessel: "spur", titel: "Im Balken", hinweis: "Werte im Balken; Antippen zeigt Zeit und Wert" },
];

// Ob Heizen, Warmwasser und Zirkulation eines Anlagenteils eine Karte teilen. Muss zu `ZP_KARTEN` in `anordnung.py` passen.
export const ZP_KARTEN = [
  { schluessel: "zusammen", titel: "Zusammen", hinweis: "Eine Karte je Anlagenteil" },
  { schluessel: "getrennt", titel: "Getrennt", hinweis: "Eine Karte je Heizen, Warmwasser und Zirkulation" },
];

// Wie die Balken eines Zeitprogramms die Temperatur färben. Muss zu `ZP_FARBSKALEN` in `anordnung.py` passen.
export const ZP_FARBSKALEN = [
  { schluessel: "glut", titel: "Grau bis Orange", hinweis: "Grau kühl, Orange warm" },
  { schluessel: "akzent", titel: "Akzentfarbe", hinweis: "Ein Ton, die Stärke folgt der Temperatur" },
  { schluessel: "kupfer", titel: "Blau bis Kupfer", hinweis: "Blau kühl, Kupfer warm" },
  { schluessel: "waerme", titel: "Wärmeskala", hinweis: "Von kühl nach warm" },
  { schluessel: "blaurot", titel: "Blau bis Rot", hinweis: "Blau kühl, Orange normal, Rot warm" },
  { schluessel: "eigene", titel: "Eigene Farben", hinweis: "Drei Farben selbst wählen" },
];

// Ob die Kacheln der Heizkreise und Speicher ihre Temperatur als Farbe zeigen. Muss zu `KREISFARBEN` in `anordnung.py` passen.
export const KREISFARBEN = [
  { schluessel: "neutral", titel: "Neutral", hinweis: "Alle Kacheln in ruhiger Fläche" },
  { schluessel: "temperatur", titel: "Nach Temperatur", hinweis: "Farbe der gemessenen Temperatur, in der Farbskala der Zeitprogramme" },
];

// Wie viele Temperaturen ein Puffer im Bild zeigt. Die dritte erscheint nur, wo er einen mittleren Fühler meldet.
export const PUFFERWERTE = [
  { schluessel: "zwei", titel: "Oben und unten", hinweis: "Zwei Temperaturen, dazwischen der Ladezustand" },
  { schluessel: "drei", titel: "Oben, Mitte, unten", hinweis: "Drei Temperaturen, wo der Puffer einen mittleren Fühler meldet" },
];

// Farben der Beschriftung im Schaubild: frei gewählt, als Text gespeichert. Die Werte hier
// sind der ausgelieferte Stand. Die Schlüssel decken sich mit `anordnung.py`.
export const BESCHRIFTUNG = {
  beschriftung_grund: "#0a0e13",
  beschriftung_deckkraft: "72",
  beschriftung_schrift: "#ffffff",
};

// Vorgegebene Felder im Fenster „Darstellung“. Der erste Wert ist der ausgelieferte Stand.
export const BESCHRIFTUNG_FARBEN = {
  beschriftung_grund: [
    { farbe: "#0a0e13", titel: "Schwarz" },
    { farbe: "#1f2937", titel: "Schiefer" },
    { farbe: "#0f2a43", titel: "Nachtblau" },
    { farbe: "#123524", titel: "Dunkelgrün" },
    { farbe: "#3b1d12", titel: "Braun" },
    { farbe: "#6b7280", titel: "Grau" },
    { farbe: "#e5e7eb", titel: "Hellgrau" },
    { farbe: "#ffffff", titel: "Weiß" },
  ],
  beschriftung_schrift: [
    { farbe: "#ffffff", titel: "Weiß" },
    { farbe: "#e5e7eb", titel: "Hellgrau" },
    { farbe: "#ffd166", titel: "Gelb" },
    { farbe: "#ff9f5a", titel: "Orange" },
    { farbe: "#7dd3fc", titel: "Hellblau" },
    { farbe: "#86efac", titel: "Hellgrün" },
    { farbe: "#374151", titel: "Dunkelgrau" },
    { farbe: "#0a0e13", titel: "Schwarz" },
  ],
};

// Die Skala „Eigene Farben“ der Zeitprogramme, von kühl nach warm; jede gilt für ein Drittel der Spanne.
export const ZP_EIGENE = {
  zp_farbe_kuehl: "#4a8fd6",
  zp_farbe_normal: "#58b368",
  zp_farbe_warm: "#ec8a3c",
};

export const ZP_EIGENE_FARBEN = [
  { farbe: "#4a8fd6", titel: "Blau" },
  { farbe: "#7cc4ee", titel: "Hellblau" },
  { farbe: "#58b368", titel: "Grün" },
  { farbe: "#f0c544", titel: "Gelb" },
  { farbe: "#ec8a3c", titel: "Orange" },
  { farbe: "#d64541", titel: "Rot" },
  { farbe: "#9065c9", titel: "Violett" },
];

// Was als Farbe statt als Eintrag einer Liste gespeichert wird, mit dem ausgelieferten Stand.
export const FREIE_FARBEN = { ...BESCHRIFTUNG, ...ZP_EIGENE };

const MINDESTKONTRAST = 2;
const DECKEND_AB = 50;

function helligkeit(farbe) {
  const anteile = [1, 3, 5].map((stelle) => Number.parseInt(farbe.slice(stelle, stelle + 2), 16) / 255);
  const [rot, gruen, blau] = anteile.map((wert) => (wert <= 0.03928 ? wert / 12.92 : ((wert + 0.055) / 1.055) ** 2.4));
  return 0.2126 * rot + 0.7152 * gruen + 0.0722 * blau;
}

/** Ob sich die Schrift vom Hintergrund abhebt; ein fast durchsichtiger Hintergrund zählt nicht. */
export function beschriftungLesbar(grund, schrift, deckkraft) {
  if (Number(deckkraft) < DECKEND_AB) return true;
  const [hell, dunkel] = [helligkeit(grund), helligkeit(schrift)].sort((a, b) => b - a);
  return (hell + 0.05) / (dunkel + 0.05) >= MINDESTKONTRAST;
}

/** Ob ein Wert für eine freie Farbe taugt: `#rrggbb` oder eine Deckkraft von 0 bis 100. */
function freieFarbeGueltig(schluessel, wert) {
  const muster = schluessel === "beschriftung_deckkraft" ? /^(100|[1-9]?[0-9])$/ : /^#[0-9a-fA-F]{6}$/;
  return typeof wert === "string" && muster.test(wert);
}

// Wo der zuletzt gelesene Aufbau der Schaubild-Karte liegt. Ohne ihn steht die
// Karte beim Öffnen leer, bis die Anlagendaten über WebSocket da sind.
export const SCHAUBILD_SPEICHER = "heatnexus.schaubild";

// Unter diesem Schlüssel liegt die Linienwahl der Verlaufskarten: in den
// Nutzerdaten von Home Assistant, ohne sie im Browserspeicher.
export const LINIEN_SPEICHER = "heatnexus.verlauf_linien";

export const FARBSAETZE = [
  { schluessel: "home_assistant", titel: "Home Assistant", hinweis: "Farben des Designs von Home Assistant", fassungen: [] },
  { schluessel: "heatnexus", titel: "HeatNexus", hinweis: "Graphit oder kühles Weiß mit blauem Akzent", fassungen: ["hell", "dunkel"] },
  { schluessel: "terrakotta", titel: "Terrakotta", hinweis: "Warme Töne mit Terrakotta", fassungen: ["hell", "dunkel"] },
  { schluessel: "petrol", titel: "Petrol", hinweis: "Ruhige Töne mit Petrolgrün", fassungen: ["hell", "dunkel"] },
  { schluessel: "pflaume", titel: "Pflaume", hinweis: "Violette Töne mit Pflaume", fassungen: ["hell", "dunkel"] },
  { schluessel: "windhager", titel: "Windhager-Stil", hinweis: "Wie die Bediengeräte, roter Akzent", fassungen: ["hell", "dunkel"] },
];

export const HELLIGKEITEN = [
  { schluessel: "auto", titel: "Automatisch", hinweis: "Folgt dem Erscheinungsbild von Home Assistant" },
  { schluessel: "hell", titel: "Hell", hinweis: "Helle Flächen, dunkle Schrift" },
  { schluessel: "dunkel", titel: "Dunkel", hinweis: "Dunkle Flächen, helle Schrift" },
];

// Bis 1.15 trug ein Schlüssel Satz und Helligkeit zugleich. Muss zu
// `ALTE_FARBSAETZE` in `schema/farben.py` passen.
export const ALTE_FARBSAETZE = {
  auto: ["home_assistant", "auto"],
  dunkel: ["heatnexus", "dunkel"],
  hell: ["heatnexus", "hell"],
  terrakotta: ["terrakotta", "dunkel"],
  petrol: ["petrol", "dunkel"],
  pflaume: ["pflaume", "dunkel"],
  windhager: ["windhager", "hell"],
  windhager_dunkel: ["windhager", "dunkel"],
};

/** Satz und Helligkeit; ein alter Farbsatz ohne Helligkeit wird übersetzt, Unbekanntes fällt auf den Standard. */
export function farbwahl(farbsatz, helligkeit) {
  let [satz, hell] = [farbsatz, helligkeit];
  if (!hell && satz in ALTE_FARBSAETZE) [satz, hell] = ALTE_FARBSAETZE[satz];
  return {
    farbsatz: FARBSAETZE.some((s) => s.schluessel === satz) ? satz : FARBSAETZE[0].schluessel,
    helligkeit: HELLIGKEITEN.some((h) => h.schluessel === hell) ? hell : HELLIGKEITEN[0].schluessel,
  };
}

/** Hell oder dunkel: „Automatisch“ folgt Home Assistant, ein Satz ohne die gewünschte Fassung nimmt seine eigene. */
export function farbfassung(farbsatz, helligkeit, dunkelModus) {
  const satz = FARBSAETZE.find((s) => s.schluessel === farbsatz) || FARBSAETZE[0];
  const automatisch = helligkeit === "auto" || !satz.fassungen.length;
  const wunsch = automatisch ? (dunkelModus === false ? "hell" : "dunkel") : helligkeit;
  return satz.fassungen.length && !satz.fassungen.includes(wunsch) ? satz.fassungen[0] : wunsch;
}

/** Die Palette der Oberfläche; „Home Assistant“ setzt keine und lässt dessen Farben stehen. */
export function paletteSchluessel(farbsatz, helligkeit, dunkelModus) {
  if (farbsatz === "home_assistant") return null;
  return `${farbsatz}_${farbfassung(farbsatz, helligkeit, dunkelModus)}`;
}

/** Die Farben des Schaubilds; zu „Home Assistant“ passt HeatNexus in derselben Fassung. */
export function schaubildSchluessel(farbsatz, helligkeit, dunkelModus) {
  const satz = farbsatz === "home_assistant" ? "heatnexus" : farbsatz;
  return `${satz}_${farbfassung(farbsatz, helligkeit, dunkelModus)}`;
}


// Die Einstellungen im Fenster „Darstellung“: Schlüssel am Server, dazu die
// erlaubten Werte. Der Browser merkt sich jede Wahl, weil der erste Aufbau
// vor den Einstellungen vom Server steht und sonst umspringen würde.
export const DARSTELLUNG = {
  farbsatz: FARBSAETZE,
  helligkeit: HELLIGKEITEN,
  kopf: KOPFSTILE,
  menue: MENUESTILE,
  alle: ALLESTILE,
  einstellungen_ansicht: EINSTELLUNGSANSICHTEN,
  strang: STRANGSTILE,
  strang_groesse: STRANGGROESSEN,
  werte_groesse: WERTEGROESSEN,
  werte_lage: WERTELAGEN,
  puffer_werte: PUFFERWERTE,
  verbindung: VERBINDUNGSANZEIGEN,
  verbindung_ms: VERBINDUNG_MS,
  plaketten: PLAKETTEN_ORTE,
  kreisfarbe: KREISFARBEN,
  zeitprogramme: ZP_SCHALTZEITEN,
  zp_karten: ZP_KARTEN,
  zp_farbskala: ZP_FARBSKALEN,
};

// Wo der Standard nicht der erste Eintrag der Liste ist.
export const DARSTELLUNG_STANDARD = { strang_groesse: "mittel", werte_groesse: "mittel", verbindung: "immer" };

// Wie viele Erzeuger sich ihre Wahl „offen“ oder „zu“ merken. Muss zu
// `ERZEUGER_MAX` in `anordnung.py` passen.
export const ERZEUGER_MAX = 64;

// Wie viele Kennwerte je Anlage in der Karte „Im Blick“ stehen und für wie viele Anlagen
// sich die Wahl merkt. Muss zu `IM_BLICK_MAX` und `IM_BLICK_ANLAGEN` in `anordnung.py` passen.
export const IM_BLICK_MAX = 24;
export const IM_BLICK_ANLAGEN = 32;
// Wie viele Tasten je Anlage der Schnellzugriff zeigt und für wie viele Anlagen sich die Wahl merkt.
// Muss zu `SCHNELLZUGRIFF_WAHL_MAX` und `SCHNELLZUGRIFF_WAHL_ANLAGEN` in `anordnung.py` passen.
export const SCHNELLZUGRIFF_WAHL_MAX = 12;
export const SCHNELLZUGRIFF_WAHL_ANLAGEN = 32;
// Wie viele Einträge je Anlage die Reihenfolge des Systemstatus kennt und für wie viele Anlagen sie sich
// merkt. Muss zu `STATUS_ORDNUNG_MAX` und `STATUS_ORDNUNG_ANLAGEN` in `anordnung.py` passen.
export const STATUS_ORDNUNG_MAX = 64;
export const STATUS_ORDNUNG_ANLAGEN = 32;
// So viele ausgeblendete Gruppen der Auswertung merkt sich die Oberfläche. Muss zu `GRUPPEN_MAX` in `anordnung.py` passen.
export const GRUPPEN_MAX = 128;
// So viele breite Kacheln der Auswertung merkt sich die Oberfläche. Muss zu `KACHELN_BREIT_MAX` in `anordnung.py` passen.
export const KACHELN_BREIT_MAX = 256;
// So viele ausgeblendete Hinweise der Auswertung merkt sich die Oberfläche. Muss zu `HINWEISE_MAX` in `anordnung.py` passen.
export const HINWEISE_MAX = 128;
// Für so viele Anlagen merkt sich die Automatik den gewählten Heizkreis. Muss zu `HEIZKREISWAHL_MAX` in `anordnung.py` passen.
export const HEIZKREISWAHL_MAX = 32;
// Einstellungen, die das Zurücksetzen eines Reiters mit dessen Anordnung löscht. Muss zu
// `MIT_DEM_REITER` in `anordnung.py` passen.
export const MIT_DEM_REITER = {
  uebersicht: ["im_blick", "schnellzugriff", "status_ordnung", "status_wahl", "status_bestand", "kreis_wahl"],
  befund: ["gruppen_versteckt", "kacheln_breit", "kacheln_schmal", "kennwerte_offen"],
};

/** Wo eine Wahl der Darstellung im Browser liegt. */
export function darstellungSpeicher(schluessel) {
  return `heatnexus.${schluessel}`;
}

/** Die im Browser gemerkte Wahl; ein gesperrter Speicher ergibt nichts. */
export function gemerkteWahl(schluessel) {
  try {
    return window.localStorage.getItem(darstellungSpeicher(schluessel)) || "";
  } catch (err) {
    return "";
  }
}

/** Eine Wahl der Darstellung aus den Einstellungen am Server, sonst aus dem Browser, sonst der Standard. */
export function darstellungWahl(einstellungen, schluessel) {
  if (schluessel === "farbsatz" || schluessel === "helligkeit") {
    const e = einstellungen || {};
    const satz = e.farbsatz || gemerkteWahl("farbsatz");
    // Ohne Satz am Server gilt die gemerkte Helligkeit, sonst gehören beide zusammen.
    const hell = e.farbsatz ? e.helligkeit : gemerkteWahl("helligkeit");
    return farbwahl(satz, hell)[schluessel];
  }
  const wert = (einstellungen || {})[schluessel] || gemerkteWahl(schluessel);
  if (schluessel in FREIE_FARBEN) return freieFarbeGueltig(schluessel, wert) ? wert : FREIE_FARBEN[schluessel];
  const stile = DARSTELLUNG[schluessel];
  if (stile.some((eintrag) => eintrag.schluessel === wert)) return wert;
  return DARSTELLUNG_STANDARD[schluessel] || stile[0].schluessel;
}

// Wie groß die Marken im Schaubild stehen. Der Faktor wirkt auf die Schrift,
// nicht auf die Zeichnung – die bleibt im Maßstab der Karte.
export const SCHRIFTMASSE = [
  { schluessel: "klein", titel: "Klein", faktor: 0.85 },
  { schluessel: "normal", titel: "Normal", faktor: 1 },
  { schluessel: "gross", titel: "Groß", faktor: 1.25 },
  { schluessel: "sehr_gross", titel: "Sehr groß", faktor: 1.5 },
];

/** Der Faktor zu einem Schlüssel; unbekannte Angaben gelten als „normal". */
export function schriftmass(schluessel) {
  const treffer = SCHRIFTMASSE.find((m) => m.schluessel === schluessel);
  return treffer ? treffer.faktor : 1;
}

// Rollen, die ein Satz einzeln färben kann; was kein Satz nennt, gilt aus `stil/grund.js`.
// Von Haus aus folgen sie dem Akzent; als Schrift mit etwas Textfarbe, damit sie 4,5:1 hält.
const ROLLEN = {
  "--hn-akzent-schrift": "color-mix(in srgb, var(--hn-akzent) 70%, var(--hn-text))",
  "--hn-haupttaste": "var(--hn-akzent)",
  "--hn-haupttaste-rand": "var(--hn-akzent)",
  "--hn-haupttaste-text": "var(--hn-akzent-text)",
  "--hn-menge": "var(--hn-akzent)",
  "--hn-verwerfen": "rgba(229, 57, 53, 0.2)",
  "--hn-verwerfen-rand": "rgba(229, 57, 53, 0.5)",
  "--hn-verwerfen-text": "var(--hn-fehler-schrift)",
};

// Im Windhager-Stil heißt Rot Auswahl, Bedienbares und Laufendes; Mengen stehen neutral,
// damit kein Wert wie eine Störung aussieht.
const WINDHAGER_ROLLEN = {
  "--hn-akzent-schrift": "color-mix(in srgb, var(--hn-akzent) 70%, var(--hn-text))",
  "--hn-haupttaste-rand": "var(--hn-haupttaste)",
  "--hn-haupttaste-text": "#ffffff",
  "--hn-menge": "color-mix(in srgb, var(--hn-text) 72%, var(--hn-karte))",
  "--hn-verwerfen": "var(--hn-flaeche)",
  "--hn-verwerfen-rand": "var(--hn-linie)",
  "--hn-verwerfen-text": "var(--hn-text)",
};

// Was ein Satz in seiner Fassung an der Oberfläche setzt, „<satz>_<hell|dunkel>“.
// „Home Assistant“ steht nicht darin: Dann gelten die Vorgaben aus `stil.js`,
// die den Variablen von Home Assistant folgen.
export const PALETTEN = {
  heatnexus_dunkel: {
    "--hn-grund": "#0e1015",
    "--hn-karte": "#1e232b",
    "--hn-text": "#eceff1",
    "--hn-gedaempft": "#9aa3ad",
    "--hn-akzent": "#5b8def",
    "--hn-akzent-text": "#0e1116",
    "--hn-linie": "#262b33",
    "--hn-flaeche": "#262b33",
    "--hn-sonne": "#f5c451",
    "--hn-ww": "#5aa9e6",
    "--hn-gut": "#7bd88f",
    "--hn-at": "#4fd1b5",
    ...ROLLEN,
  },
  heatnexus_hell: {
    "--hn-grund": "#f4f5f7",
    "--hn-karte": "#ffffff",
    "--hn-text": "#1c1f24",
    "--hn-gedaempft": "#5b636f",
    "--hn-akzent": "#2e6de0",
    "--hn-akzent-text": "#ffffff",
    "--hn-linie": "#e0e3e8",
    "--hn-flaeche": "#eef1f5",
    "--hn-sonne": "#825500",
    "--hn-ww": "#1d68a8",
    "--hn-gut": "#256d29",
    "--hn-at": "#00736a",
    ...ROLLEN,
  },
  terrakotta_dunkel: {
    "--hn-grund": "#110f0e",
    "--hn-karte": "#242220",
    "--hn-text": "#ece8e4",
    "--hn-gedaempft": "#a9a097",
    "--hn-akzent": "#d98e46",
    "--hn-akzent-text": "#1a1210",
    "--hn-linie": "#2c2926",
    "--hn-flaeche": "#2c2926",
    "--hn-sonne": "#f2c14e",
    "--hn-ww": "#5aa9e6",
    "--hn-gut": "#7bd88f",
    "--hn-at": "#4fd1b5",
    ...ROLLEN,
  },
  petrol_dunkel: {
    "--hn-grund": "#0a0f12",
    "--hn-karte": "#1a2327",
    "--hn-text": "#e4ecec",
    "--hn-gedaempft": "#99a8a8",
    "--hn-akzent": "#3fa89a",
    "--hn-akzent-text": "#08120f",
    "--hn-linie": "#232e32",
    "--hn-flaeche": "#232e32",
    "--hn-sonne": "#f5c451",
    "--hn-ww": "#5aa9e6",
    "--hn-gut": "#7bd88f",
    "--hn-at": "#4fd1b5",
    ...ROLLEN,
  },
  pflaume_dunkel: {
    "--hn-grund": "#100c15",
    "--hn-karte": "#251f2e",
    "--hn-text": "#ece7f0",
    "--hn-gedaempft": "#a99fb4",
    "--hn-akzent": "#a878e0",
    "--hn-akzent-text": "#150e1c",
    "--hn-linie": "#2f273a",
    "--hn-flaeche": "#2f273a",
    "--hn-sonne": "#f5c451",
    "--hn-ww": "#5aa9e6",
    "--hn-gut": "#7bd88f",
    "--hn-at": "#4fd1b5",
    ...ROLLEN,
  },
  // Helle Fassungen: der Satz „hell“, im Ton des jeweiligen Akzents getönt.
  terrakotta_hell: {
    "--hn-grund": "#f7f3ef",
    "--hn-karte": "#ffffff",
    "--hn-text": "#2a2420",
    "--hn-gedaempft": "#685e56",
    "--hn-akzent": "#a85a24",
    "--hn-akzent-text": "#ffffff",
    "--hn-linie": "#ebe4dc",
    "--hn-flaeche": "#f2ece5",
    "--hn-sonne": "#825500",
    "--hn-ww": "#1d68a8",
    "--hn-gut": "#256d29",
    "--hn-at": "#00736a",
    ...ROLLEN,
  },
  petrol_hell: {
    "--hn-grund": "#f1f6f5",
    "--hn-karte": "#ffffff",
    "--hn-text": "#1a2624",
    "--hn-gedaempft": "#556563",
    "--hn-akzent": "#1f7a6e",
    "--hn-akzent-text": "#ffffff",
    "--hn-linie": "#dfe9e7",
    "--hn-flaeche": "#e9f1ef",
    "--hn-sonne": "#825500",
    "--hn-ww": "#1d68a8",
    "--hn-gut": "#256d29",
    "--hn-at": "#00736a",
    ...ROLLEN,
  },
  pflaume_hell: {
    "--hn-grund": "#f6f3f8",
    "--hn-karte": "#ffffff",
    "--hn-text": "#241d2b",
    "--hn-gedaempft": "#655b70",
    "--hn-akzent": "#7b4bb0",
    "--hn-akzent-text": "#ffffff",
    "--hn-linie": "#e7e1ee",
    "--hn-flaeche": "#efeaf4",
    "--hn-sonne": "#825500",
    "--hn-ww": "#1d68a8",
    "--hn-gut": "#256d29",
    "--hn-at": "#00736a",
    ...ROLLEN,
  },
  // Angelehnt an die Windhager-Bediengeräte, Akzent im Rot der Marke. Grün ist so
  // weit abgedunkelt, dass es als Schrift 4,5 : 1 auf der Karte hält.
  windhager_hell: {
    "--hn-grund": "#f2f2f2",
    "--hn-karte": "#ffffff",
    "--hn-text": "#404040",
    "--hn-gedaempft": "#5c5c5c",
    "--hn-akzent": "#c20012",
    "--hn-akzent-text": "#ffffff",
    "--hn-linie": "#e5e5e5",
    "--hn-flaeche": "#f2f2f2",
    "--hn-sonne": "#825500",
    "--hn-ww": "#0064b8",
    "--hn-gut": "#297102",
    "--hn-at": "#00736a",
    ...WINDHAGER_ROLLEN,
    "--hn-haupttaste": "#c20012",
  },
  // Die Bediengeräte kennen keine dunkle Fassung. Grundton ist neutrales Anthrazit ohne Blaustich;
  // das Rot ist als Schrift aufgehellt, die Haupttaste trägt das Rot der Marke mit weißer Schrift.
  windhager_dunkel: {
    "--hn-grund": "#151617",
    "--hn-karte": "#28292a",
    "--hn-text": "#f2f2f2",
    "--hn-gedaempft": "#b0b0b0",
    "--hn-akzent": "#ff5252",
    "--hn-akzent-text": "#151617",
    "--hn-linie": "#38393b",
    "--hn-flaeche": "#323334",
    "--hn-sonne": "#f5c451",
    "--hn-ww": "#5aa9e6",
    "--hn-gut": "#7bd88f",
    "--hn-at": "#4fd1b5",
    ...WINDHAGER_ROLLEN,
    "--hn-haupttaste": "#c8101e",
  },
};

/**
 * Ein Schaubild auf einen anderen Farbsatz umstellen.
 *
 * In **einem** Durchgang, nicht als Kette einzelner Ersetzungen: Sonst traefe
 * die naechste Regel eine gerade eingesetzte Farbe noch einmal. Die Tabelle
 * kommt vom Server (`schema.FARBABBILDUNGEN`), der dunkle Satz steht im Bild.
 */
export function farbenUmstellen(svg, abbildung) {
  if (!svg || !abbildung) return svg;
  const werte = Object.keys(abbildung);
  if (!werte.length) return svg;
  const stellen = new RegExp(werte.sort().reverse().join("|"), "g");
  return svg.replace(stellen, (treffer) => abbildung[treffer]);
}

/**
 * Ein Schaubild als `data:`-Adresse fuer ein `<img>`.
 *
 * Ohne Base64: Der Umweg ueber `btoa` verlangt eine eigene UTF-8-Behandlung,
 * und die Beschriftungen tragen Umlaute.
 */
export function schaubildAdresse(svg) {
  if (!svg) return null;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

// Wochentage, wie die Anlage sie schreibt, mit deutscher Beschriftung. Die
// Reihenfolge ist die der Woche - die Anlage liefert sie unsortiert.
export const WOCHENTAGE = [
  ["Mo", "Mo"],
  ["Tu", "Di"],
  ["We", "Mi"],
  ["Th", "Do"],
  ["Fr", "Fr"],
  ["Sa", "Sa"],
  ["Su", "So"],
];

// Betriebsarten des Heizkreises (`preset_mode` "0".."7"), deutsch wie in
// `translations/de.json`. Übersetzt wird über das Wörterbuch der Integration,
// nicht über Home Assistant: Das folgt der Sprache des Nutzers, nicht der Option.
export const BETRIEBSARTEN = {
  0: "Standby",
  1: "Heizprogramm 1",
  2: "Heizprogramm 2",
  3: "Heizprogramm 3",
  4: "Heizbetrieb",
  5: "Absenkbetrieb",
  6: "WW-Betrieb",
  7: "Handbetrieb",
};

// Mehr Schaltzeiten nimmt die Anlage je Block nicht an.
export const SCHALTPUNKTE_MAX = 6;

// Wie breit eine Karte höchstens werden darf, in Spalten. Deckt sich mit
// `anordnung.BREITE_MAX` auf der Serverseite – was hier durchgeht, muss dort
// gespeichert werden können.
export const BREITE_MAX = 4;

// Wie lange nach der letzten Änderung gewartet wird, bevor die Anordnung
// gespeichert wird. Beim Ziehen fallen mehrere Änderungen kurz hintereinander
// an; jede einzeln zu schreiben hieße, dieselbe Liste mehrfach abzulegen.
export const SPEICHERN_MS = 500;

/**
 * Zwei Reihenfolgen zusammenführen: `basis` gilt, `rest` füllt auf.
 *
 * Was in `basis` steht, behält seinen Platz. Alles, was nur in `rest` steht,
 * wird dort eingefügt, wo es nach `rest` hingehört – direkt hinter dem
 * nächsten Vorgänger, der bereits einen Platz hat. Hat es keinen, kommt es
 * nach vorn.
 */
export function reihenfolgeMischen(basis, rest) {
  const ergebnis = [...basis];
  (rest || []).forEach((kennung, stelle) => {
    if (ergebnis.includes(kennung)) return;
    let ziel = 0;
    for (let vorher = stelle - 1; vorher >= 0; vorher--) {
      const platz = ergebnis.indexOf(rest[vorher]);
      if (platz >= 0) {
        ziel = platz + 1;
        break;
      }
    }
    ergebnis.splice(ziel, 0, kennung);
  });
  return ergebnis;
}

/**
 * Die gespeicherte Reihenfolge auf die tatsächlich vorhandenen Karten anwenden.
 *
 * **Neue Anlagenteile dürfen die Anordnung nicht zerreißen.** Gespeichert ist
 * nur die Reihenfolge bekannter Kennungen; was neu dazukommt, landet an der
 * Stelle, an der es von Haus aus stünde, und nicht am Ende. Kennungen, die es
 * nicht mehr gibt, fallen still weg.
 */
export function ordnungAnwenden(standard, gespeichert) {
  const vorhanden = new Set(standard);
  return reihenfolgeMischen(
    (gespeichert || []).filter((kennung) => vorhanden.has(kennung)),
    standard
  );
}

/** Die Art einer Karte: ihre Kennung ohne Anlage davor und ohne Gerät dahinter. */
export function kartenart(kennung) {
  return kennung.slice(kennung.indexOf("|") + 1).split(":")[0];
}

/** Karten gleicher Art zusammenrücken; Arten und Karten behalten die Folge ihrer ersten Nennung. */
export function nachArtOrdnen(reihenfolge) {
  const jeArt = new Map();
  reihenfolge.forEach((kennung) => {
    const art = kartenart(kennung);
    if (!jeArt.has(art)) jeArt.set(art, []);
    jeArt.get(art).push(kennung);
  });
  return [...jeArt.values()].flat();
}

/** Einen Eintrag um einen Platz schieben; am Rand kommt dieselbe Liste zurück. */
export function schritt(liste, eintrag, richtung) {
  const stelle = liste.indexOf(eintrag);
  const ziel = stelle + richtung;
  if (stelle < 0 || ziel < 0 || ziel >= liste.length) return liste;
  const neu = [...liste];
  neu.splice(ziel, 0, neu.splice(stelle, 1)[0]);
  return neu;
}

/** Einen Eintrag vor oder hinter ein Ziel legen; fehlt das Ziel, kommt dieselbe Liste zurück. */
export function ablegen(liste, eintrag, ziel, davor) {
  const ohne = liste.filter((vorhanden) => vorhanden !== eintrag);
  const stelle = ohne.indexOf(ziel);
  if (stelle < 0) return liste;
  ohne.splice(davor ? stelle : stelle + 1, 0, eintrag);
  return ohne;
}

/** Eine nach Art geordnete Folge in ihre Gruppen zerlegen, je Art eine Liste. */
function artGruppen(reihenfolge) {
  const gruppen = [];
  let letzteArt = null;
  reihenfolge.forEach((kennung) => {
    const art = kartenart(kennung);
    if (gruppen.length && art === letzteArt) gruppen[gruppen.length - 1].push(kennung);
    else gruppen.push([kennung]);
    letzteArt = art;
  });
  return gruppen;
}

/** Eine Karte um einen Platz schieben; am Rand ihrer Gruppe wandert die ganze Gruppe. Ohne Wirkung die alte Folge. */
export function artSchritt(reihenfolge, kennung, richtung) {
  const gruppen = artGruppen(reihenfolge);
  const gruppe = gruppen.find((liste) => liste.includes(kennung));
  if (!gruppe) return reihenfolge;
  const innen = schritt(gruppe, kennung, richtung);
  const neu = innen !== gruppe ? gruppen.map((liste) => (liste === gruppe ? innen : liste)) : schritt(gruppen, gruppe, richtung);
  return neu === gruppen ? reihenfolge : neu.flat();
}

/** Eine Karte vor oder hinter eine andere legen; liegt das Ziel in einer anderen Art, wandert die ganze Gruppe. */
export function artAblegen(reihenfolge, kennung, ziel, davor) {
  const gruppen = artGruppen(reihenfolge);
  const von = gruppen.find((liste) => liste.includes(kennung));
  const nach = gruppen.find((liste) => liste.includes(ziel));
  if (!von || !nach) return reihenfolge;
  const neu =
    von === nach
      ? gruppen.map((liste) => (liste === von ? ablegen(liste, kennung, ziel, davor) : liste))
      : ablegen(gruppen, von, nach, davor);
  return neu.flat();
}

// Abstand der Karten in Pixel. Deckt sich mit `gap` in `stil/raster.js`.
export const STAPEL_LUECKE = 16;
// Um einen dieser Faktoren darf ein Stapel die höchste Karte seiner Reihe überragen; der kleinste hält die Folge am besten.
const STAPEL_UEBERHANG = [1.3, 1.6, 2];
// Lagen, die höchstens so viele Pixel höher sind als die niedrigste, gelten als gleich hoch; unter ihnen zählt die leere Fläche.
const STAPEL_SPIEL = 40;
// So viele Pixel muss eine andere Lage sparen, damit die stehende ihr weicht: eine kleine Karte, nicht eine Textzeile.
const STAPEL_WECHSEL = 120;

const zeilenHoehe = (stapel) => stapel.zeilen.reduce((summe, zeile) => summe + zeile.hoehe + STAPEL_LUECKE, -STAPEL_LUECKE);

/** Der Stapel einer Reihe, der mit der Karte am niedrigsten bleibt; `zeile` nennt eine Zeile, die noch Platz neben sich hat. */
function stapelFinden(reihe, breite, hoehe) {
  let bester = null;
  const pruefen = (stapel, zeile, ende) => {
    if (!bester || ende < bester.ende) bester = { stapel, zeile, ende };
  };
  reihe.filter((stapel) => breite <= stapel.breite).forEach((stapel) => {
    const bisher = zeilenHoehe(stapel);
    const letzte = stapel.zeilen[stapel.zeilen.length - 1];
    if (letzte.belegt + breite <= stapel.breite) pruefen(stapel, letzte, bisher - letzte.hoehe + Math.max(letzte.hoehe, hoehe));
    pruefen(stapel, null, bisher + STAPEL_LUECKE + hoehe);
  });
  return bester;
}

/** Freie Spalten einer Reihe auf ihre Stapel verteilen und jeder Karte ihre Spalte geben. */
function reiheFuellen(reihe, spalten) {
  const frei = spalten - reihe.reduce((summe, stapel) => summe + stapel.breite, 0);
  for (let nr = 0; nr < frei; nr += 1) reihe[nr % reihe.length].breite += 1;
  let links = 0;
  reihe.forEach((stapel) => {
    stapel.zeilen.forEach((zeile) => {
      zeile.karten[zeile.karten.length - 1].breite += stapel.breite - zeile.belegt;
      let spalte = links;
      zeile.karten.forEach((karte) => {
        karte.spalte = spalte;
        spalte += karte.breite;
      });
    });
    links += stapel.breite;
  });
}

/** Alle Stapel einer Reihe gleich hoch machen; den Rest nimmt eine dehnbare Karte, sonst die letzte offene. */
function reiheStrecken(reihe, jeKennung) {
  const hoechste = Math.max(...reihe.map(zeilenHoehe));
  reihe.forEach((stapel) => {
    const zeilen = stapel.zeilen.filter((zeile) => !zeile.mindest);
    const mit = (merkmal) => zeilen.filter((zeile) => zeile.karten.some(({ id }) => merkmal(jeKennung.get(id))));
    const ziel = mit((karte) => karte.dehnt)[0] || mit((karte) => !karte.zu).pop() || zeilen[zeilen.length - 1];
    ziel.hoehe += hoechste - zeilenHoehe(stapel);
  });
  return hoechste;
}

/** Karten auf Reihen aus Stapeln verteilen. Zugeklappte am Ende stehen in einer eigenen Reihe, außer sie sind `eingereiht`. */
function reihenBilden({ karten, hoeheVon }, spalten, ueberhang) {
  const reihen = [];
  let reihe = [];
  let grenze = 0;
  const abschliessen = () => {
    if (!reihe.length) return;
    reiheFuellen(reihe, spalten);
    reihen.push(reihe);
    reihe = [];
    grenze = 0;
  };
  const ersteFlache = karten.reduce((stelle, karte, nr) => (karte.zu && !karte.eingereiht ? stelle : nr + 1), 0);
  karten.forEach((vorlage, nr) => {
    if (nr === ersteFlache) abschliessen();
    const karte = { id: vorlage.id, breite: Math.min(vorlage.breite || 1, spalten) };
    const hoehe = hoeheVon(karte.id, karte.breite, spalten);
    const zeile = { karten: [karte], belegt: karte.breite, hoehe };
    const beginnen = () => {
      reihe.push({ breite: karte.breite, zeilen: [zeile] });
      grenze = Math.max(grenze, hoehe * ueberhang);
    };
    if (reihe.reduce((summe, stapel) => summe + stapel.breite, karte.breite) <= spalten) return beginnen();
    const platz = stapelFinden(reihe, karte.breite, hoehe);
    if (!platz || platz.ende > grenze) {
      abschliessen();
      return beginnen();
    }
    if (!platz.zeile) return platz.stapel.zeilen.push(zeile);
    platz.zeile.karten.push(karte);
    platz.zeile.belegt += karte.breite;
    platz.zeile.hoehe = Math.max(platz.zeile.hoehe, hoehe);
    return undefined;
  });
  abschliessen();
  return reihen;
}

/** Plätze und Höhe einer Verteilung mit den Höhen von jetzt; `reihen` behält die gerechneten Zeilenhöhen. */
function reihenLegen({ karten, hoeheVon }, reihen, spalten) {
  const jeKennung = new Map(karten.map((karte) => [karte.id, karte]));
  const plaetze = [];
  let oben = 0;
  let belegt = 0;
  reihen.forEach((reihe) => {
    reihe.flatMap((stapel) => stapel.zeilen).forEach((zeile) => {
      const eigene = zeile.karten.map(({ id, breite }) => hoeheVon(id, breite, spalten));
      zeile.karten.forEach(({ breite }, nr) => (belegt += breite * eigene[nr]));
      zeile.hoehe = Math.max(zeile.mindest || 0, ...eigene);
    });
    const hoechste = reiheStrecken(reihe, jeKennung);
    reihe.forEach((stapel) => {
      let y = oben;
      stapel.zeilen.forEach((zeile) => {
        zeile.karten.forEach(({ id, spalte, breite }) => plaetze.push({ id, spalte, breite, oben: y, hoehe: zeile.hoehe }));
        y += zeile.hoehe + STAPEL_LUECKE;
      });
    });
    oben += hoechste + STAPEL_LUECKE;
  });
  return { reihen, plaetze, hoehe: Math.max(0, oben - STAPEL_LUECKE), belegt };
}

/** Mehrere Raster mit derselben Spaltenzahl legen; `leer` ist der freie Anteil aller zusammen. */
function lageAus(gruppen, spalten, reihenVon) {
  const raster = gruppen.map((gruppe, nr) => reihenLegen(gruppe, reihenVon(gruppe, nr), spalten));
  const summe = (feld) => raster.reduce((bisher, teil) => bisher + teil[feld], 0);
  const hoehe = summe("hoehe");
  return { spalten, raster, hoehe, leer: hoehe ? 1 - summe("belegt") / (spalten * hoehe) : 0 };
}

/**
 * Karten in Reihen aus Stapeln legen: gerade Unterkante, jede Reihe so breit wie das Raster.
 * `karten` sind `{ id, breite, zu, dehnt, eingereiht }`, `breite` ist die Mindestbreite; `hoeheVon(id, breite, spalten)` nennt die Höhe.
 */
export function stapeln(karten, spalten, hoeheVon, ueberhang = STAPEL_UEBERHANG[0]) {
  const lage = lageAus([{ karten, hoeheVon }], spalten, (gruppe) => reihenBilden(gruppe, spalten, ueberhang));
  return { plaetze: lage.raster[0].plaetze, hoehe: lage.hoehe, leer: lage.leer };
}

/**
 * Die niedrigste Lage aus Spaltenzahl und Überhang, gemeinsam für alle Raster in `gruppen` (`{ karten, hoeheVon }`).
 * `fest` lässt die gewählte Spaltenzahl stehen; die Lage `bisher` weicht nur einer deutlich niedrigeren, mit `halten` keiner.
 */
export function stapelWaehlen(gruppen, spalten, { fest = false, bisher = null, halten = false } = {}) {
  const wenigste = fest ? spalten : Math.max(Math.min(spalten, 3), spalten - 3);
  const gleicheKarten = ({ karten }, nr) => {
    const alt = bisher.raster[nr].plaetze.map((platz) => platz.id);
    return alt.length === karten.length && karten.every((karte) => alt.includes(karte.id));
  };
  const steht = bisher && bisher.spalten >= wenigste && bisher.spalten <= spalten && gruppen.every(gleicheKarten)
    ? lageAus(gruppen, bisher.spalten, (_gruppe, nr) => bisher.raster[nr].reihen)
    : null;
  if (steht && halten) return steht;
  const lagen = [];
  for (let zahl = spalten; zahl >= wenigste; zahl -= 1) {
    STAPEL_UEBERHANG.forEach((ueberhang) => lagen.push(lageAus(gruppen, zahl, (gruppe) => reihenBilden(gruppe, zahl, ueberhang))));
  }
  const niedrigste = Math.min(...lagen.map((lage) => lage.hoehe));
  const beste = lagen
    .filter((lage) => lage.hoehe <= niedrigste + STAPEL_SPIEL)
    .reduce((bislang, lage) => (lage.leer < bislang.leer ? lage : bislang));
  return steht && steht.hoehe - beste.hoehe < STAPEL_WECHSEL ? steht : beste;
}

/** Eine Karte auf- oder zuklappen, ohne dass ihr Kopf wandert: Was im Stapel über ihr steht, behält seine Höhe. */
export function stapelHalten(lage, id) {
  lage.raster.flatMap(({ reihen }) => reihen.flat()).forEach(({ zeilen }) => {
    const stelle = zeilen.findIndex((zeile) => zeile.karten.some((karte) => karte.id === id));
    if (stelle >= 0) zeilen.forEach((zeile, nr) => (zeile.mindest = nr < stelle ? zeile.hoehe : 0));
  });
}
