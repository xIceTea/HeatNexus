/**
 * Karte „Heizkreise und Warmwasser“ der Übersicht: Kacheln, Sollwert, Ladezeiten, Farbe, Schnellzugriff.
 *
 * Aufruf: `node kreiskacheln.mjs <panel.js> <kreiskacheln.js>`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadTeil] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const { kachelspalten, ladephase } = await import(pathToFileURL(pfadTeil).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");

const TASTE = { entity: "switch.laden", titel: "Warmwasser laden", symbol: "mdi:water-boiler", frage: "?" };
const TASTEN = ["warmwasser_laden|switch.laden", "reinigung|button.rein", "kaminkehrer|button.kk"].map((eintrag) => {
  const [art, entity] = eintrag.split("|");
  return { kennung: `t1|${art}`, entity, titel: art, vorgabe: art !== "kaminkehrer" };
});
const ANLAGE = {
  id: "a",
  name: "Anlage",
  heizkreise: [{ entity: "climate.hk", titel: "Süd" }, { entity: "climate.ohne", titel: "Nord" }],
  steuerung: { warmwasser: { ist: "sensor.ww", taste: TASTE }, warmwasser_weitere: [] },
  warmwasser: [{ entity: "sensor.ww", titel: "Ist" }, { entity: "sensor.soll", titel: "Soll-Temperatur" }],
  schnellzugriff: TASTEN,
};
const klima = (mehr = {}) => ({
  state: "heat",
  attributes: { current_temperature: 20.6, temperature: 21, min_temp: 5, max_temp: 22, target_temp_step: 0.5, ...mehr },
});

const aufbau = ({ einstellungen = {}, versteckt = [], mehr = {} } = {}) => {
  const element = new klasse();
  const aufrufe = [];
  element._hass = {
    language: "de",
    locale: { language: "de", number_format: "language" },
    states: {
      "climate.hk": klima(),
      "climate.ohne": klima({ current_temperature: null }),
      "sensor.ww": { state: "46", attributes: { unit_of_measurement: "°C" } },
      "sensor.soll": { state: "50", attributes: { unit_of_measurement: "°C" } },
      "switch.laden": { state: "off", attributes: {} },
      ...mehr,
    },
    callService: async (bereich, dienst, daten) => aufrufe.push([`${bereich}.${dienst}`, daten]),
  };
  element._daten = { anlagen: [ANLAGE] };
  element._anordnung = { einstellungen, uebersicht: { versteckt: versteckt.map((id) => element._kartenVorwahl(ANLAGE) + id) } };
  element._bindungen = [];
  element._hilfe = {};
  element._meldungen = [];
  element._melden = (satz) => element._meldungen.push(satz);
  // Zeitgeber von Hand: Die Prüfung löst sie selbst aus.
  element._uhren = new Map();
  let nummer = 0;
  element._zeitgeber = (ruf, ms, nachholen) => {
    element._uhren.set((nummer += 1), { ruf, ms, nachholen });
    return nummer;
  };
  element._zeitgeberLoesen = (kennung) => element._uhren.delete(kennung);
  element._aktualisieren = () => element._bindungen.forEach((bindung) => bindung());
  return { element, aufrufe };
};
const karten = (element) => {
  const gebaut = element._kreiskarten(ANLAGE);
  element._aktualisieren();
  return gebaut;
};
const kachelnVon = (karte) => karte.knoten.querySelectorAll(".kreiskachel");
const ablaufen = async (element) => {
  const faellig = [...element._uhren].filter(([, uhr]) => uhr.nachholen);
  for (const [kennung, uhr] of faellig) {
    element._uhren.delete(kennung);
    uhr.ruf();
  }
  for (let n = 0; n < 6; n += 1) await Promise.resolve();
};

// --- Symbole: Betriebswahl am Heizkreis, Tropfen am Warmwasser ---
{
  const { element } = aufbau({ mehr: {
    "climate.hk": klima({ preset_mode: "1" }),
    "climate.ohne": { ...klima({ preset_mode: "0" }), state: "off" },
  } });
  const kacheln = kachelnVon(karten(element)[0]);
  const symbole = () => kacheln.map((kachel) => kachel.querySelector(".kreiskachel-symbol").getAttribute("icon")).join();
  pruefen(symbole() === "mdi:numeric-1,mdi:power,mdi:water-outline", "Symbol je Betriebswahl", symbole());
  element._hass.states["climate.hk"] = klima({ preset_mode: "1", override_aktiv: true, override_restzeit_min: 90 });
  element._hass.states["climate.ohne"] = klima();
  element._aktualisieren();
  pruefen(symbole() === "mdi:timer-outline,mdi:radiator,mdi:water-outline", "Symbol für die Vorgabe auf Zeit", symbole());
}

// --- Heizkreis ohne Raumfühler: Vorlauf mit Namen ---
{
  const vorlauf = (state) => ({ state, attributes: { unit_of_measurement: "°C" } });
  const { element } = aufbau({ einstellungen: { kreisfarbe: "temperatur" }, mehr: { "sensor.vl": vorlauf("38.4") } });
  const anlage = { ...ANLAGE, heizkreise: ANLAGE.heizkreise.map((kreis) => ({ ...kreis, vorlauf: "sensor.vl" })) };
  const [mitRaum, ohneRaum] = kachelnVon(element._kreiskarten(anlage)[0]);
  const zeigt = (kachel) => [".kreiskachel-was", ".zahl", "small"].map((teil) => text(kachel.querySelector(".kreiskachel-wert").querySelector(teil))).join("|");
  element._aktualisieren();
  pruefen(zeigt(ohneRaum) === "Vorlauf|38,4|°C", "Ohne Raumfühler steht der Vorlauf mit Namen", zeigt(ohneRaum));
  pruefen(!ohneRaum.classList.contains("bunt"), "Der Vorlauf trägt keine Raumfarbe", ohneRaum.className);
  pruefen(zeigt(mitRaum) === "|20,6|°C" && mitRaum.classList.contains("bunt"), "Mit Raumfühler bleibt die Raumtemperatur", zeigt(mitRaum));
  element._hass.states["sensor.vl"] = vorlauf("unavailable");
  element._aktualisieren();
  pruefen(zeigt(ohneRaum) === "|–|", "Fehlt auch der Vorlauf, steht ein Strich", zeigt(ohneRaum));
}

// --- Karten und gespeicherte Anordnung ---
{
  const { element } = aufbau();
  const [karte, ...rest] = karten(element);
  pruefen(!rest.length && karte.id === "heizkreise" && karte.titel === "Heizkreise und Warmwasser", "Eine Karte für beides", karte.titel);
  const kacheln = kachelnVon(karte);
  pruefen(kacheln.length === 3, "Je Heizkreis und Speicher eine Kachel", kacheln.length);
  pruefen(text(kacheln[0].querySelector(".zahl")) === "20,6", "Istwert groß", text(kacheln[0].querySelector(".zahl")));
  pruefen(text(kacheln[1].querySelector(".zahl")) === "–", "Ohne Raumfühler kein Istwert", text(kacheln[1].querySelector(".zahl")));
  const zeilen = karte.knoten.querySelectorAll(".status-zeile").map((zeile) => text(zeile.querySelector(".titel")));
  pruefen(zeilen.join() === "Soll-Temperatur", "Übrige Warmwasserwerte bleiben in der Karte", zeilen);
  const klappe = (k) => k.knoten.querySelector(".kreiskachel-weitere");
  pruefen(klappe(karte).querySelectorAll(".status-zeile").length === zeilen.length && !klappe(karte).open, "Sie stehen zugeklappt unter „Weitere Werte“", zeilen);
  pruefen(text(klappe(karte).querySelector("summary")).startsWith("Weitere Werte"), "Die Klappzeile trägt ihren Namen", text(klappe(karte).querySelector("summary")));
  klappe(karte).open = true;
  klappe(karte).ausloesen("toggle");
  pruefen(klappe(karten(element)[0]).open === true, "Aufgeklappt bleibt aufgeklappt, auch nach einem Neuaufbau", null);
  const ohneSpeicher = element._kreiskarten({ ...ANLAGE, steuerung: {}, heizkreise: [] })[0];
  pruefen(!klappe(ohneSpeicher) && ohneSpeicher.knoten.querySelectorAll(".status-zeile").length === 2, "Ohne Kachel stehen die Werte offen da", null);
  for (const [versteckt, sichtbar] of [["warmwasser", "heizkreise"], ["heizkreise", "warmwasser"]]) {
    const getrennt = karten(aufbau({ versteckt: [versteckt] }).element);
    const anzahl = Object.fromEntries(getrennt.map((k) => [k.id, kachelnVon(k).length]));
    pruefen(anzahl.heizkreise === 2 && anzahl.warmwasser === 1, `Ausgeblendet „${versteckt}“: „${sichtbar}“ steht allein`, anzahl);
  }
}

// --- „Warmwasser gesperrt“ steht einmal ---
{
  const sperre = (ist) => ({ ist, wahl: "select.wahl", wahl_gesperrt: ["Standby"], art: null, art_gesperrt: [], art_offen: [] });
  const zeilen = (versteckt, ist = "sensor.ww") => {
    const { element } = aufbau({ versteckt, mehr: { "select.wahl": { state: "Standby", attributes: {} } } });
    const anlage = {
      ...ANLAGE,
      heizkreise: [{ ...ANLAGE.heizkreise[0], warmwasser_sperre: sperre(ist) }],
      steuerung: { warmwasser: { ...ANLAGE.steuerung.warmwasser, sperre: sperre("sensor.ww") } },
    };
    const gebaut = element._kreiskarten(anlage);
    element._aktualisieren();
    return gebaut.flatMap((karte) => [...kachelnVon(karte)]).map((kachel) => text(kachel.querySelector(".kreiskachel-unter")).includes("Warmwasser gesperrt")).join();
  };
  pruefen(zeilen([]) === "false,true", "Warmwasser gesperrt: nur an der Kachel des Speichers", zeilen([]));
  pruefen(zeilen(["warmwasser"]).startsWith("true"), "Warmwasser gesperrt: ohne sichtbare Kachel am Heizkreis", zeilen(["warmwasser"]));
  pruefen(zeilen([], "sensor.soll") === "true,true", "Warmwasser gesperrt: ein anderer Speicher bleibt am Heizkreis genannt", zeilen([], "sensor.soll"));
}

// --- Spalten ---
{
  for (const [anzahl, platz, spalten, rest] of [[4, 3, 2, false], [4, 4, 4, false], [3, 3, 3, false], [5, 4, 3, false], [5, 3, 3, false], [3, 2, 2, true], [7, 3, 3, true], [1, 3, 1, false], [2, 5, 2, false]]) {
    const ist = kachelspalten(anzahl, platz);
    pruefen(ist.spalten === spalten && ist.rest === rest, `Spalten: ${anzahl} Kacheln auf ${platz} Plätzen`, ist);
  }
}

// --- Aus- und Einblenden der gemeinsamen Karte, je Anlage und unter „Alle“ ---
{
  const griff = (element) => {
    const raster = element._raster(ANLAGE, element._kreiskarten(ANLAGE), "");
    const huellen = raster.querySelectorAll(".anordner");
    const tasten = huellen[0].querySelector(".anordner-griff").querySelectorAll("button");
    return { kennungen: huellen.map((h) => h.dataset.kennung), auge: tasten[tasten.length - 1] };
  };
  const { element } = aufbau();
  element._reiter = "uebersicht";
  element._anordnen = true;
  element._anordnungSetzen = (neu) => { element._anordnung = { ...element._anordnung, uebersicht: neu }; };
  const versteckt = () => (element._anordnung.uebersicht.versteckt || []).join();
  griff(element).auge.ausloesen("click");
  pruefen(versteckt() === "a|heizkreise,a|warmwasser", "Ausblenden: einmal genügt für beides", versteckt());
  const danach = griff(element);
  pruefen(danach.kennungen.join() === "a|heizkreise", "Ausgeblendet bleibt es eine Karte", danach.kennungen);
  danach.auge.ausloesen("click");
  pruefen(versteckt() === "", "Einblenden holt beides zurück", versteckt());
  element._sichtbarkeitUmschalten("alle|heizkreise", ["warmwasser"]);
  pruefen(versteckt() === "alle|heizkreise,alle|warmwasser", "Ausblenden: unter „Alle“ ebenso", versteckt());
}
{
  const { element } = aufbau();
  const nurKreise = { ...ANLAGE, id: "b", name: "Zweite", steuerung: {}, warmwasser: [] };
  const teile = (...anlagen) => anlagen.flatMap((anlage) =>
    element._kreiskarten(anlage).map((karte) => ({ ...karte, id: `${anlage.id}|${karte.id}`, basis: karte.id, anlage: anlage.name }))
  );
  const [gemischt] = element._kartenVerschmelzen(teile(nurKreise, ANLAGE));
  const kopf = text(gemischt.knoten.querySelector("h2"));
  pruefen(gemischt.titel === "Heizkreise und Warmwasser" && kopf === gemischt.titel, "Alle: Der Titel nennt auch das Warmwasser der zweiten Anlage", [gemischt.titel, kopf]);
  pruefen((gemischt.umfasst || []).join() === "warmwasser", "Alle: Ausblenden gilt für beides", gemischt.umfasst);
  const [ohne] = element._kartenVerschmelzen(teile(nurKreise, { ...nurKreise, id: "c" }));
  pruefen(ohne.titel === "Heizkreise", "Alle: ohne Warmwasser bleibt „Heizkreise“", ohne.titel);
}

// --- Sollwert ---
const stelltasten = (element, nummer = 0) => kachelnVon(karten(element)[0])[nummer].querySelector(".kachel-stell").querySelectorAll("button");
{
  const { element, aufrufe } = aufbau();
  const [runter, hoch] = stelltasten(element);
  hoch.ausloesen("click");
  hoch.ausloesen("click");
  pruefen(!aufrufe.length && element._sollGezeigt("climate.hk") === 22, "Sollwert: erst die Anzeige", element._sollGezeigt("climate.hk"));
  pruefen(hoch.disabled && !runter.disabled, "Sollwert: an der Grenze gesperrt", hoch.disabled);
  // Ein Neuaufbau, etwa nach dem Wechsel des Reiters, verliert den Wert nicht.
  element._bindungen = [];
  stelltasten(element);
  await ablaufen(element);
  await ablaufen(element);
  const soll = JSON.stringify([["climate.set_temperature", { entity_id: "climate.hk", temperature: 22 }]]);
  pruefen(JSON.stringify(aufrufe) === soll, "Sollwert: ein Schreibvorgang mit dem letzten Wert", aufrufe);
  element._hass.states["climate.hk"] = klima({ temperature: 22 });
  element._aktualisieren();
  pruefen(!element._sollEntwuerfe.size, "Sollwert: bestätigt gilt der Wert der Anlage", null);
}
{
  const { element, aufrufe } = aufbau();
  const [runter, hoch] = stelltasten(element);
  hoch.ausloesen("click");
  runter.ausloesen("click");
  await ablaufen(element);
  pruefen(!aufrufe.length, "Sollwert: hin und zurück schreibt nichts", aufrufe);
}
{
  const { element, aufrufe } = aufbau();
  let fertig;
  element._hass.callService = (dienst, art, daten) => {
    aufrufe.push(daten.temperature);
    return new Promise((loesen) => { fertig = loesen; });
  };
  const [runter] = stelltasten(element);
  runter.ausloesen("click");
  await ablaufen(element);
  runter.ausloesen("click");
  await ablaufen(element);
  pruefen(aufrufe.join() === "20.5", "Sollwert: kein zweiter Aufruf, solange der erste läuft", aufrufe);
  fertig();
  await ablaufen(element);
  pruefen(aufrufe.join() === "20.5,20", "Sollwert: danach folgt der neuere Wert", aufrufe);
}
{
  const { element } = aufbau();
  element._hass.callService = async () => { throw new Error("abgelehnt"); };
  const [runter] = stelltasten(element);
  const warnung = console.warn;
  console.warn = () => {};
  runter.ausloesen("click");
  await ablaufen(element);
  console.warn = warnung;
  pruefen(element._meldungen.length === 1 && element._sollGezeigt("climate.hk") === 21, "Sollwert: ein Fehler wird gemeldet und zurückgestellt", element._meldungen);
}
{
  const { element } = aufbau({ mehr: { "climate.hk": { ...klima(), state: "unavailable" } } });
  pruefen(stelltasten(element).every((taste) => taste.disabled), "Sollwert: nicht verfügbar sperrt die Tasten", null);
  const frei = aufbau().element;
  const kachel = frei._heizkreiskachel({ entity: "climate.hk", titel: "Süd", gesperrt: true });
  frei._aktualisieren();
  pruefen(kachel.querySelector(".kachel-stell").querySelectorAll("button").every((taste) => taste.disabled), "Sollwert: ohne Recht gesperrt", null);
}

{
  const { element, aufrufe } = aufbau({ mehr: { "climate.hk": { ...klima(), state: "off" } } });
  const tasten = stelltasten(element);
  tasten[1].ausloesen("click");
  await ablaufen(element);
  pruefen(tasten.every((taste) => taste.disabled) && !aufrufe.length, "Sollwert: ein ausgeschalteter Heizkreis bleibt aus", aufrufe);
  const [kachel] = kachelnVon(karten(element)[0]);
  const wahl = kachel.querySelector(".kachel-fuss");
  const stell = kachel.querySelector(".kachel-stell");
  pruefen(stell.hidden === true && wahl.hidden === false && text(wahl) === "Betriebswahl ändern", "Standby: „Betriebswahl ändern“ statt − und +", text(wahl));
  element._hass.states["climate.hk"] = klima();
  element._aktualisieren();
  pruefen(stell.hidden === false && wahl.hidden === true, "Eingeschaltet: wieder − und +", null);
  const wartend = aufbau();
  stelltasten(wartend.element)[1].ausloesen("click");
  wartend.element._hass.states["climate.hk"] = { ...klima(), state: "off" };
  await ablaufen(wartend.element);
  pruefen(!wartend.aufrufe.length && wartend.element._sollGezeigt("climate.hk") === 21, "Sollwert: ein wartender Wert verfällt, wenn der Kreis inzwischen aus ist", wartend.aufrufe);
}

// --- Ladezeiten ---
{
  const WOCHE = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
  const bloecke = [{ tage: WOCHE, punkte: [{ zeit: 960, wert: 55 }, { zeit: 1200, wert: 40 }] }];
  const { element } = aufbau();
  const zeile = (minute, programm = bloecke) => {
    element._bloecke = () => programm;
    element._ortszeit = () => ({ tag: "Mo", minute });
    return element._ladezeile({ ist: "sensor.ww", programm: "sensor.p" });
  };
  pruefen(ladephase(bloecke, { tag: "Mo", minute: 600 }) !== null, "Ladezeit: Programm lesbar", ladephase(bloecke, { tag: "Mo", minute: 600 }));
  pruefen(zeile(600) === "Lädt ab 16 Uhr", "Ladezeit: heute", zeile(600));
  pruefen(zeile(1000) === "Lädt bis 20 Uhr", "Ladezeit: gerade", zeile(1000));
  pruefen(zeile(1300) === "Lädt morgen ab 16 Uhr", "Ladezeit: morgen", zeile(1300));
  pruefen(zeile(600, [{ tage: WOCHE, punkte: [{ zeit: 0, wert: 50 }] }]) === "" && zeile(600, null) === "", "Ladezeit: ohne Wechsel oder Programm keine Zeile", null);
  const frueh = [{ tage: WOCHE, punkte: [{ zeit: 990, wert: 55 }, { zeit: 1200, wert: 40 }] }];
  pruefen(zeile(600, frueh) === "Lädt ab 16:30 Uhr", "Ladezeit: halbe Stunde", zeile(600, frueh));
  // Den Text für Standby liefert der Server; auf Englisch heißt er anders.
  element._hass.states["select.ww"] = { state: "Stand-by", attributes: {} };
  element._bloecke = (entity) => (entity === "sensor.p" ? bloecke : null);
  element._ortszeit = () => ({ tag: "Mo", minute: 1000 });
  const aus = element._ladezeile({ ist: "sensor.ww", programm: "sensor.p", betriebswahl: "select.ww", betriebswahl_aus: "^Stand\\-by$|^standby$" });
  pruefen(aus === "Stand-by", "Ladezeit: in Standby auch auf Englisch keine", aus);
  element._panelSprache = () => "en";
  element._hass.locale = { language: "en", time_format: "12" };
  element._texte = { "Lädt ab {zeit} Uhr": "Charges from {zeit}" };
  pruefen(/^Charges from 4:00\sPM$/.test(zeile(600)), "Ladezeit: englisch ohne „Uhr“", zeile(600));
}
{
  const { element } = aufbau();
  const ohneTaste = element._warmwasserkachel({ ist: "sensor.ww" });
  const mit = element._warmwasserkachel({ ist: "sensor.ww", taste: TASTE });
  element._aktualisieren();
  pruefen(!ohneTaste.querySelector("button"), "Warmwasser: ohne Auslöser keine Taste", null);
  const wort = () => text(mit.querySelector(".beschriftung"));
  pruefen(wort() === "Jetzt laden", "Warmwasser: Taste lädt", wort());
  element._hass.states["switch.laden"].state = "on";
  element._aktualisieren();
  pruefen(wort() === "Laden beenden", "Warmwasser: Taste beendet", wort());
}

// --- Farbe ---
{
  const ton = (einstellungen) => {
    const { element } = aufbau({ einstellungen });
    return kachelnVon(karten(element)[0]).map((kachel) => kachel.classList.contains("bunt"));
  };
  pruefen(ton({}).join() === "false,false,false", "Farbe: ab Werk neutral", ton({}));
  pruefen(ton({ kreisfarbe: "temperatur" }).join() === "true,false,true", "Farbe: nach Temperatur, ohne Istwert neutral", ton({ kreisfarbe: "temperatur" }));
}

// --- Schnellzugriff ---
{
  const arten = (element) => element._schnellzugriffKennungen(ANLAGE).map((k) => k.split("|")[1]).join();
  pruefen(arten(aufbau().element) === "reinigung,kaminkehrer", "Schnellzugriff: Laden steht an der Kachel", arten(aufbau().element));
  const verborgen = aufbau({ versteckt: ["warmwasser"] }).element;
  pruefen(arten(verborgen) === "warmwasser_laden,reinigung", "Schnellzugriff: ohne Kachel bleibt Laden", arten(verborgen));
  const eigene = aufbau({ einstellungen: { schnellzugriff: { a: ["t1|warmwasser_laden"] } } }).element;
  pruefen(arten(eigene) === "warmwasser_laden", "Schnellzugriff: die eigene Wahl bleibt", arten(eigene));
  const mitPflege = (eingabe) => {
    const { element } = aufbau();
    element._befund = {};
    element._imBlickStellen = () => [{ b: { art: "pflege_reinigung", eingabe } }];
    element._befundKennung = () => "k";
    element._imBlickKennungen = () => ["k"];
    return arten(element);
  };
  for (const taste of ["erledigt", "zuruecksetzen"]) {
    const ergebnis = mitPflege({ art: "datum", entity: "date.rein", pflege: "reinigung", [taste]: "button.rein" });
    pruefen(ergebnis === "kaminkehrer", `Schnellzugriff: Reinigung steht an der Kachel (${taste})`, ergebnis);
  }
  const nurDatum = mitPflege({ art: "datum", entity: "date.rein", pflege: "reinigung" });
  pruefen(nurDatum === "reinigung,kaminkehrer", "Schnellzugriff: Kachel nur mit Datum lässt Reinigung stehen", nurDatum);
}

console.log(JSON.stringify(faelle));
