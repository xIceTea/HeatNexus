/**
 * Namen für Vorleser: Kacheln, Tasten und Felder, die mehrfach vorkommen, nennen, wozu sie gehören.
 *
 * Aufruf: `node vorleser-namen.mjs <panel.js> <sprachen-ordner>`. Ausgabe: die Namen der bestandenen Fälle.
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, sprachen] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const { editorKnoten, zeileneditorKnoten } = await import(pathToFileURL(join(dirname(pfadPanel), "zeileneditor.js")).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
const woerterbuch = (sprache) => JSON.parse(readFileSync(join(sprachen, `${sprache}.json`), "utf-8"));

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (ist, soll, fall) => pruefen(JSON.stringify(ist) === JSON.stringify(soll), fall, ist);
const name = (knoten) => knoten && knoten.getAttribute("aria-label");
const namen = (knoten, wahl) => knoten.querySelectorAll(wahl).map(name);
const bauen = (texte) => {
  const element = new klasse();
  element._hass = { states: {}, callWS: async () => ({}), callService: async () => ({}) };
  element._anordnung = { einstellungen: {} };
  element._bindungen = [];
  element._wartend = [];
  element._aufbauAbbruch = new AbortController();
  element._zeichnen = () => {};
  element._melden = () => {};
  if (texte) element._texte = texte;
  return element;
};

// --- Kacheln der Automatik -------------------------------------------------
{
  const element = bauen();
  const kreis = {
    heizkreis: "hk",
    kennwerte: { heizgrenze: 17, hysterese: 1, at: 4.5, sonnenquote: 40, sonne_schwelle: 50, abweichung: -0.4, raum: 20.6 },
    entitaeten: { aussen: "sensor.aussen", sonnenquote: "sensor.sonne", abweichung: "sensor.raum" },
  };
  const zahl = (kachel) => name(kachel.querySelector(".zahl"));
  gleich(
    [zahl(element._kachelAussen(kreis)), zahl(element._kachelSonne(kreis)), zahl(element._kachelRaeume(kreis))].map((n) => n && n.split(":")[0]),
    ["Außentemperatur", "Sonne heute", "Räume zum Ziel"],
    "Automatik: die große Zahl nennt ihre Kachel"
  );
  gleich(zahl(element._kachelAussen({ ...kreis, kennwerte: {} })), "Außentemperatur: –", "Automatik: auch ohne Wert");
  gleich(zahl(element._kachelAussen({ ...kreis, entitaeten: {} })), null, "Automatik: ohne Entität bleibt es Text");
}

// --- Karten --------------------------------------------------------------------
{
  const element = bauen();
  const karten = ["Bad", "Büro"].map((titel) => element._heizkreisKarte({ titel, entity: `climate.${titel}` }));
  const kennungen = karten.map((karte) => karte.getAttribute("aria-labelledby"));
  gleich(
    [karten.map((karte) => karte.getAttribute("role")), karten.map((karte, nr) => karte.querySelector("h2").id === kennungen[nr]), new Set(kennungen).size],
    [["group", "group"], [true, true], 2],
    "Karten: jede ist eine Gruppe mit ihrer Überschrift"
  );
}

// --- Wartung -------------------------------------------------------------------
{
  const element = bauen();
  const zeilen = [{ entity: "sensor.stunden", titel: "Betriebsstunden", teil: "BioWIN" }];
  const koepfe = (erzeuger) => {
    const karte = element._wartung({ id: "a", erzeuger, wartung: { weitere: zeilen } }).find((k) => k.id === "weiteres").knoten;
    return karte.querySelectorAll(".status-abschnitt").map((kopf) => kopf.textContent);
  };
  gleich([koepfe([]), koepfe([{ id: "1" }, { id: "2" }])], [[], ["BioWIN"]], "Wartung: ab zwei Erzeugern nennt eine Karte den Kessel");
}

// --- Schnellzugriff ----------------------------------------------------------
{
  const element = bauen();
  const wahl = (teil) => ({ kennung: teil, entity: `select.${teil}`, titel: "Betriebswahl", anlagenteil: teil, hilfe: "Hilfe" });
  const felder = ["Puffer", "Heizkreis"].map((teil) => element._schnellzugriffKnoten(wahl(teil), true));
  gleich(felder.map((feld) => name(feld.querySelector("select"))), ["Betriebswahl · Puffer", "Betriebswahl · Heizkreis"], "Schnellzugriff: Auswahlfelder nennen ihr Anlagenteil");
  gleich(name(felder[0].querySelector(".fragezeichen")), "Erklärung zu Betriebswahl · Puffer", "Schnellzugriff: das „?“ am Auswahlfeld ebenso");
  const knoten = element._bedientaste({ entity: "button.reinigung", titel: "Reinigung erledigt", hilfe: "Hilfe" }, false);
  const taste = knoten.querySelector(".taste");
  const frage = knoten.querySelector(".fragezeichen");
  pruefen(taste && frage && !taste.contains(frage), "Schnellzugriff: das „?“ liegt neben der Taste", null);
  const ohne = element._bedientaste({ entity: "button.reinigung", titel: "Reinigung erledigt" }, true);
  pruefen(ohne.className === "taste" && ohne.style.marginTop === "10px", "Schnellzugriff: ohne Erklärung nur die Taste", ohne.className);
}

// --- Auswertung ----------------------------------------------------------------
{
  const element = bauen();
  const b = { art: "vorrat", angaben: { einheit: "t" } };
  const zeile = element._lieferzeile(b, { tag: "2026-03-12", menge: 3 }, {});
  const tag = element._kalenderdatum("2026-03-12");
  const liste = namen(zeile, "button");
  pruefen(liste[0].startsWith(`Bearbeiten: ${tag}, 3`) && liste[1].startsWith(`Löschen: ${tag}, 3`), "Lieferungen: die Tasten nennen Datum und Menge", liste);
  const pflege = { art: "pflege_reinigung", eingabe: { art: "datum" }, angaben: { erledigt: [{ tag: "2026-03-12", quelle: "taste" }] } };
  gleich(namen(element._befundErledigt(pflege), "button"), [`Löschen: ${tag}`], "Erledigungen: die Taste nennt das Datum");
}

// --- Anordnung -------------------------------------------------------------------
{
  const griffe = (texte) => {
    const element = bauen(texte);
    element._reiter = "uebersicht";
    const karte = { id: "a|status", titel: "Systemstatus", knoten: document.createElement("div") };
    return namen(element._anordner(karte, 1, false, ["a|status"], false), "button");
  };
  gleich(
    griffe(),
    ["Nach vorn", "Nach hinten", "Schmaler", "Breiter", "Ausblenden"].map((titel) => `${titel}: Systemstatus`),
    "Anordnung: die Tasten am Griff nennen ihre Karte"
  );
  ["en", "nl"].forEach((sprache) => {
    const texte = woerterbuch(sprache);
    gleich(griffe(texte)[0], `${texte["Nach vorn"]}: ${texte.Systemstatus}`, `Anordnung: ${sprache}`);
  });
}

// --- Umsortieren in einer Karte ---------------------------------------------------
{
  const element = bauen();
  element._anordnen = true;
  const anlage = {
    id: "a",
    name: "Anlage",
    status: [
      { entity: "sensor.aussen", titel: "Außentemperatur", symbol: "mdi:thermometer" },
      { entity: "sensor.abgas", titel: "Abgastemperatur", symbol: "mdi:thermometer" },
    ],
  };
  const griffe = (rahmen) => rahmen.querySelectorAll(".reiter-griff").map(name);
  const status = element._statuskarte(anlage).querySelectorAll(".schieberahmen")[0];
  gleich([name(status), status.getAttribute("role")], ["Außentemperatur", "group"], "Systemstatus: der Rahmen nennt seinen Eintrag");
  gleich(griffe(status), ["Nach oben: Außentemperatur", "Nach unten: Außentemperatur", "Entfernen: Außentemperatur"], "Systemstatus: die Pfeile ebenso");

  const mitTaste = { ...anlage, schnellzugriff: [{ kennung: "k", titel: "Betriebswahl", anlagenteil: "Puffer" }] };
  const schnell = element._schnellzugriffRahmen(mitTaste, document.createElement("div"), "k", ["k"], ["k"]);
  gleich(
    griffe(schnell),
    ["Nach vorn", "Nach hinten", "Entfernen"].map((titel) => `${titel}: Betriebswahl · Puffer`),
    "Schnellzugriff: Pfeile und „Entfernen“ nennen die Bedienung"
  );

  const stelle = { b: { art: "strompreis" }, abschnitt: { kennung: "bad" }, ort: "Bad" };
  element._imBlickStellen = () => [stelle, { ...stelle, abschnitt: { kennung: "flur" }, ort: "Flur" }];
  const kennung = element._befundKennung(stelle);
  const blick = element._imBlickEintrag(anlage, kennung, document.createElement("div"), [kennung], [kennung]);
  gleich(
    griffe(blick),
    ["Nach vorn", "Nach hinten", "Entfernen"].map((titel) => `${titel}: Strompreis · Bad`),
    "Im Blick: Pfeile und „Entfernen“ nennen den Kennwert"
  );
  const werte = element._imBlickEintrag(anlage, "wert:sensor.abgas", document.createElement("div"), ["wert:sensor.abgas"], ["wert:sensor.abgas"], { titel: "Abgastemperatur" });
  gleich(griffe(werte)[2], "Entfernen: Abgastemperatur", "Im Blick: ein Wert der Steuerung nennt ebenso seinen Namen");
}

// --- Kopfleiste und Feldtitel --------------------------------------------------------
{
  const element = bauen();
  const titel = element._automatikFeld("Profil", "", false, "Hilfe").querySelector(".automatik-feldtitel");
  gleich(name(titel), "Erklärung zu Profil", "Automatik: der Feldtitel heißt anders als sein Feld");
  const quelle = readFileSync(pfadPanel, "utf-8");
  pruefen(quelle.includes('aussen.setAttribute("aria-label", `${this._t("Außentemperatur")}: '), "Kopfleiste: die Außentemperatur nennt ihren Namen", null);
}

// --- Native Bedienelemente ----------------------------------------------------------
{
  const element = bauen();
  const schema = (farbsatz, helligkeit, dunkel) => {
    element._hass.themes = { darkMode: dunkel };
    element._farbsatz = () => farbsatz;
    element._helligkeit = () => helligkeit;
    element._paletteAnwenden();
    return element.style.colorScheme;
  };
  gleich(
    [schema("heatnexus", "hell", true), schema("heatnexus", "dunkel", false), schema("home_assistant", "auto", true)],
    ["light", "dark", ""],
    "Farbsatz: Auswahllisten folgen dem festen Satz, sonst Home Assistant"
  );
}

// --- Editoren der Zeitprogramme -----------------------------------------------------
{
  const punkte = () => [{ zeit: 360, wert: 21 }, { zeit: 1320, wert: 16 }];
  const grenzen = { schalt: false, min: 16, max: 21, bereich: { min: 5, max: 30 } };
  const zeilen = zeileneditorKnoten({ tage: ["Mo"], punkte: punkte() }, { grenzen, speichern: () => [], abbrechen: () => {} });
  const erwartet = [
    "Schaltzeit 1", "Solltemperatur ab 06:00", "Schaltzeit 2", "Solltemperatur ab 22:00",
  ];
  gleich(namen(zeilen, "input"), erwartet, "Zeileneditor: Felder nennen Nummer und Uhrzeit");
  gleich(namen(zeilen, ".zahl-taste").slice(0, 2), ["Solltemperatur ab 06:00: verringern", "Solltemperatur ab 06:00: erhöhen"], "Zeileneditor: Minus und Plus nennen die Uhrzeit");
  gleich(namen(zeilen, ".zp-ze-weg"), ["Schaltzeit entfernen: 06:00", "Schaltzeit entfernen: 22:00"], "Zeileneditor: Entfernen nennt die Uhrzeit");
  const zeit = zeilen.querySelector("input");
  zeit.value = "07:30";
  zeit.ausloesen("change");
  gleich(
    [namen(zeilen, "input")[1], name(zeilen.querySelector(".zahl-taste")), name(zeilen.querySelector(".zp-ze-weg"))],
    ["Solltemperatur ab 07:30", "Solltemperatur ab 07:30: verringern", "Schaltzeit entfernen: 07:30"],
    "Zeileneditor: eine geänderte Uhrzeit steht in den Namen"
  );
  const dialog = editorKnoten([{ tage: ["Mo"], punkte: punkte() }, { tage: ["Tu"], punkte: punkte() }], { grenzen }).knoten;
  gleich(namen(dialog, "input").slice(0, 4), erwartet, "Dialog: Felder wie im Zeileneditor");
  const bloecke = dialog.querySelectorAll(".zp-block");
  pruefen(bloecke.every((block) => block.getAttribute("role") === "group") && new Set(bloecke.map(name)).size === 2, "Dialog: jeder Block ist eine benannte Gruppe", bloecke.map(name));
  const schalt = zeileneditorKnoten({ tage: ["Mo"], punkte: [{ zeit: 360, wert: 1 }] }, { grenzen: { schalt: true }, speichern: () => [], abbrechen: () => {} });
  gleich(name(schalt.querySelector("select")), "Schaltzustand ab 06:00", "Schaltprogramm: das Auswahlfeld nennt die Uhrzeit");
  const en = woerterbuch("en");
  const englisch = zeileneditorKnoten({ tage: ["Mo"], punkte: punkte() }, { grenzen, t: (wort) => en[wort] || wort, speichern: () => [], abbrechen: () => {} });
  gleich(namen(englisch, "input").slice(0, 2), ["Switching time 1", "Set temperature from 06:00"], "Zeileneditor: auf Englisch");
}

// --- Ersatznamen der Anlagen ----------------------------------------------------------
{
  const waehler = (texte) => {
    const element = bauen(texte);
    element._anlagen = () => [{ id: "a", name: "Alle" }, { id: "b" }];
    element._anlageIndex = 0;
    const leiste = element._kopfleiste({ id: "a", name: "Alle" });
    element._uebersetzen(leiste);
    return leiste.querySelector(".waehler").querySelectorAll("button").map((taste) => taste.textContent);
  };
  gleich(waehler(), ["Alle", "Alle", "Anlage 2"], "Anlagenwahl: ohne Namen steht die Nummer");
  gleich(waehler(woerterbuch("en")), ["All", "Alle", "System 2"], "Anlagenwahl: der Ersatzname ist englisch, der eigene bleibt");
  gleich(waehler(woerterbuch("nl"))[2], "Installatie 2", "Anlagenwahl: der Ersatzname ist niederländisch");
}
{
  const trenner = (texte) => {
    const element = new klasse();
    element._texte = texte;
    element._anlageIndex = -1;
    element._reiter = "wartung";
    element.hass = { states: {}, user: {}, language: "de", locale: { language: "de" }, config: {}, callWS: async () => ({}) };
    element.panel = { config: { daten: { anlagen: [{ id: "a", name: "Testhaus" }, { id: "b" }] } } };
    element._gemeinsameFlaeche = () => null;
    element._gebaut = false;
    element._zeichnen();
    return element.shadowRoot.querySelectorAll(".anlagen-trenner").map((knoten) => knoten.textContent);
  };
  gleich(trenner({}), ["Testhaus", "Anlage"], "Überschrift je Anlage: ohne Namen „Anlage“");
  gleich(trenner(woerterbuch("nl")), ["Testhaus", "Installatie"], "Überschrift je Anlage: der Ersatzname ist übersetzt");
}

// --- Raster -----------------------------------------------------------------------------
{
  const beobachtet = [];
  globalThis.ResizeObserver = class {
    constructor(ruf) {
      this.ruf = ruf;
    }
    observe(knoten) {
      beobachtet.push([knoten, this.ruf]);
    }
    disconnect() {}
  };
  const vorher = globalThis.getComputedStyle;
  globalThis.getComputedStyle = () => ({ gridTemplateColumns: "438px 438px" });
  const element = bauen();
  element._reiter = "automatik";
  const raster = element._raster({ id: "a" }, [{ id: "x", titel: "X", knoten: document.createElement("div"), breite: 3 }], "");
  const [knoten, ruf] = beobachtet.find(([ziel]) => ziel === raster) || [];
  if (knoten) {
    knoten.clientWidth = 925;
    ruf();
  }
  gleich(raster.style["--raster-passt"], "2", "Raster: die Karte wird höchstens so breit wie die Spalten, die passen");
  delete globalThis.ResizeObserver;
  globalThis.getComputedStyle = vorher;
}

{
  const kreis = (nr) => ({ entity: `sensor.ww_${nr}`, titel: "Warmwasser", untertitel: `Heizkreis ${nr}` });
  const element = bauen();
  const anlage = { id: "a", kennwerte: [kreis(1), kreis(2)] };
  const teile = element._statusTeile(anlage, element._statusAuswahl(anlage, new Set()));
  gleich(
    teile.filter((teil) => teil.kennung.startsWith("leitwert:")).map((teil) => teil.name),
    ["Warmwasser · Heizkreis 1", "Warmwasser · Heizkreis 2"],
    "leitwerte-gleichen-titels",
  );
}

console.log(JSON.stringify(faelle));
