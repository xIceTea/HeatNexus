// Reine Hilfen des Reiters „Automatik“ in Node prüfen.
// Aufruf: node automatik-test.mjs <Pfad zu teile/automatik.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const modul = await import(pathToFileURL(process.argv[2]).href);
const { zahl, kelvin, raumzeile, FELDER, ZUSTAENDE } = modul;
const tagesbild = await import(new URL("./tagesbild.js", pathToFileURL(process.argv[2])).href);
const { uhrzeit, tagesleisteSvg, tagesleisteTipp, stundenKasten, wetterSymbol, istHell, korrekturMarken, tagesleisteBereich } = tagesbild;

assert.equal(zahl(19.5), "19,5");
assert.equal(zahl(78, 0), "78");
assert.equal(zahl(null), "–");
assert.equal(zahl("x"), "–");

assert.equal(uhrzeit(16.6667), "16:40");
assert.equal(uhrzeit(7), "07:00");

const leer = tagesleisteSvg({});
assert.ok(leer.startsWith("<svg"));
assert.ok(!leer.includes("al-absenkung"));
assert.ok(tagesleisteSvg({}, 1000, null, "Day profile").includes('aria-label="Day profile"'));
// Ein Anführungszeichen in einer Übersetzung lässt das Attribut heil.
assert.ok(tagesleisteSvg({}, 1000, null, 'A "B" & <C>').includes('aria-label="A &quot;B&quot; &amp; &lt;C>"'));

const tag = {
  sonne: Array.from({ length: 25 }, (_, h) => (h > 7 && h < 19 ? 0.5 : 0)),
  absenkung_von: 7,
  absenkung_bis: 13.667,
  absenkung_ziel: 16.917,
  beginn: 7,
  jetzt: 11.33,
};
const bild = tagesleisteSvg(tag, 1000);
assert.ok(bild.includes("al-sonne"));
assert.ok(bild.includes('class="al-absenkung" x="291.7"'));
assert.ok(bild.includes("al-verlaengerung"));
assert.ok(bild.includes("al-jetzt"));
assert.ok(!/NaN|undefined/.test(bild), bild);

const namen = FELDER.map((feld) => feld.name);
assert.deepEqual(
  [...namen].sort(),
  [
    "absenkung_k",
    "anpassen",
    "beginn_art",
    "beginn_laeufe",
    "beginn_uhrzeit",
    "budget",
    "ende_laeufe",
    "fenster_k_je_h",
    "grenze_versatz",
    "halten_min",
    "hysterese",
    "lernfenster",
    "melden",
    "mindestdauer_h",
    "raum_fehlt_min",
    "rueckkehr_k",
    "ruhe_h",
    "sonne_frost_at",
    "sonne_voll_at",
    "sonnenquote",
    "sonnentag",
    "spielraum_k",
    "stark",
    "stark_k",
    "tau_h",
  ]
);
assert.equal(Object.keys(ZUSTAENDE).length, 11);

// Abweichung der Räume von ihrem Ziel, mit echtem Minuszeichen.
assert.equal(kelvin(-0.14), "−0,1\u202fK");
assert.equal(kelvin(0.5), "+0,5\u202fK");
assert.equal(kelvin(null), "–");
// Zwischen Zahl und °C ein schmales geschütztes Leerzeichen (U+202F); es trennt nicht am Zeilenende.
assert.equal(raumzeile({ name: "Bad", wert: 20.8, ziel: 21, heizt: true }), "Bad 20,8 °C → 21,0 °C · heizt");
assert.equal(raumzeile({ name: "Küche", wert: 18.9, ziel: null, heizt: null }), "Küche 18,9 °C");
assert.equal(raumzeile({ name: "Bad", wert: 20.1, ziel: null, heizt: false, aus: true }), "Bad 20,1 °C · aus");

// Temperaturen: gemessen bis jetzt, angepasste Prognose ab jetzt, Heizgrenze.
const mitTemperatur = tagesleisteSvg(
  {
    jetzt: 12.5,
    stunden: Array.from({ length: 24 }, (_, h) => ({ stunde: h, at: 10 + h / 2, korrigiert: 9 + h / 2, roh: 10 + h / 2 })),
  },
  1000,
  17
);
assert.ok(mitTemperatur.includes("al-aussen"));
assert.ok(mitTemperatur.includes("al-prognose"));
assert.ok(mitTemperatur.includes("al-grenze"));
assert.ok(!/NaN|undefined/.test(mitTemperatur), mitTemperatur);
assert.ok(!mitTemperatur.includes("al-vorhersage"));

// Die Kurve des Hausmodells liegt in derselben Skala wie die Außenlinien und erweitert sie auf die Raumwerte.
const mitVorhersage = tagesleisteSvg(
  { jetzt: 12.5, vorhersage: [[13, 21.2], [14, 21.0], [15, 20.8]], stunden: [{ stunde: 0, at: 10 }] },
  1000,
  17
);
assert.match(mitVorhersage, /<path class="al-vorhersage" d="M541\.7 [\d.]+ L583\.3 [\d.]+ L625\.0 [\d.]+"\/>/);
assert.ok(!/NaN|undefined/.test(mitVorhersage), mitVorhersage);
const mitRaum = tagesleisteBereich({ vorhersage: [[13, 21.2]], stunden: [{ stunde: 0, at: 10 }] });
assert.equal(mitRaum.max, 22.2);
// Lücken in der Kurve beginnen eine neue Linie.
assert.ok(tagesleisteSvg({ vorhersage: [[1, 20], [2, null], [3, 20]], stunden: [] }).split("M").length >= 3);

assert.equal(wetterSymbol(10, true), "☀");
assert.equal(wetterSymbol(50, true), "⛅");
assert.equal(wetterSymbol(90, true), "☁");
assert.equal(wetterSymbol(10, false), "☾");

// Tageslicht folgt Auf- und Untergang, nicht der Einstrahlung: bedeckter Mittag bleibt hell.
const bedeckt = { aufgang: 7.2, untergang: 18.9, sonne: Array(25).fill(0) };
assert.equal(istHell(bedeckt, 14), true);
assert.equal(istHell(bedeckt, 7), false);
assert.equal(istHell(bedeckt, 20), false);
assert.equal(wetterSymbol(100, istHell(bedeckt, 14)), "☁");
// Ohne Auf- und Untergang zählt weiter die Einstrahlung.
assert.equal(istHell({ sonne: [0, 0.4] }, 1), true);
assert.equal(istHell({ sonne: [0, 0.4] }, 0), false);


// Wirkung der Prognoseanpassung: Versatz in K, Sonne in Prozent, sonst der Lernstand.
assert.deepEqual(korrekturMarken(null), []);
assert.deepEqual(
  korrekturMarken({ an: true, noetig: 7, temperatur: { versatz: null, tage: 2 }, sonne: { aktiv: true, faktor: null, tage: 1 } }),
  [
    { text: "Außen lernt noch 2/7", wirkt: false },
    { text: "Sonne lernt noch 1/7", wirkt: false },
  ]
);
assert.deepEqual(
  korrekturMarken({ an: true, noetig: 7, temperatur: { versatz: -1.4, tage: 9 }, sonne: { aktiv: true, faktor: 1.12, tage: 8 } }),
  [
    { text: "Außen −1,4\u202fK", wirkt: true },
    { text: "Sonne +12\u202f%", wirkt: true },
  ]
);
// Vor dem letzten Lerntag steht der bisherige Wert als vorläufig da und wirkt nicht.
assert.deepEqual(
  korrekturMarken({
    an: true,
    noetig: 7,
    temperatur: { versatz: null, versatz_bisher: -0.8, tage: 2 },
    sonne: { aktiv: true, faktor: null, faktor_bisher: 1.12, tage: 1 },
  }),
  [
    { text: "Außen −0,8\u202fK (vorläufig 2/7)", wirkt: false },
    { text: "Sonne +12\u202f% (vorläufig 1/7)", wirkt: false },
  ]
);
// Ausgeschaltet bleibt die Wirkung sichtbar, aber nicht als wirksam markiert.
assert.deepEqual(korrekturMarken({ an: false, noetig: 7, temperatur: { versatz: 0.5 }, sonne: { aktiv: false } }), [
  { text: "Außen +0,5\u202fK", wirkt: false },
]);

// Das Band unten zeigt den Modus je Stunde; künftige Stunden sind als Plan markiert.
const band = tagesleisteSvg({
  jetzt: 12.5,
  stunden: Array.from({ length: 24 }, (_, h) => ({ stunde: h, aktion: h >= 11 && h < 20 ? "nur_ww" : "programm" })),
});
assert.ok(band.includes('class="al-m-programm"'));
assert.ok(band.includes('class="al-m-nur_ww"'));
assert.ok(band.includes('class="al-m-nur_ww al-plan"'));
assert.equal(tagesleisteBereich({}), null);
const bereich = tagesleisteBereich({ stunden: [{ stunde: 0, at: 10 }] }, 20);
assert.ok(bereich.prozent(20) < bereich.prozent(10));

// Werte unter dem Zeiger im Tagesbild: nur, was für die Stunde vorliegt.
const tagMitWerten = {
  sonne: Array.from({ length: 25 }, (_, h) => (h === 10 ? 0.5 : 0)),
  stunden: [
    { stunde: 10, at: 12.9, korrigiert: 13.8, gedaempft: 12.41, raum: 20.55, aktion: "absenkung" },
    { stunde: 20, at: null, korrigiert: 18.1, gedaempft: null, raum: null, aktion: "programm" },
  ],
};
assert.deepEqual(tagesleisteTipp(tagMitWerten, 10), [
  "10:00 · Sonnentag",
  "Außen gemessen 12,9\u202f°C",
  "Außen Prognose 13,8\u202f°C",
  "Gedämpfte Außentemperatur 12,4\u202f°C",
  "Räume 20,6\u202f°C",
  "Sonne 50\u202f%",
]);
assert.deepEqual(tagesleisteTipp(tagMitWerten, 20), ["20:00 · Programm", "Außen Prognose 18,1\u202f°C"]);
assert.deepEqual(tagesleisteTipp({}, 5), ["05:00"]);
// Skalen der Kennwerte: Lage eines Werts in Prozent, an den Rändern begrenzt.
// Kasten einer Stunde: nur Protokolleinträge von heute aus dieser Stunde.
const halbAcht = new Date();
halbAcht.setHours(7, 30, 0, 0);
const zehnNachNeun = new Date();
zehnNachNeun.setHours(9, 10, 0, 0);
const kasten = stundenKasten(
  { stunden: [{ stunde: 7, aktion: "absenkung", vorrang: true, at: 9.3, raum: 20.5 }] },
  7,
  [
    { zeit: zehnNachNeun.toISOString(), art: "geschrieben", text: "anders", werte: [] },
    { zeit: halbAcht.toISOString(), art: "geschrieben", text: "Sonnenquote 82 % – 21,0 °C bis 16:54.", werte: [] },
  ]
);
assert.equal(kasten[0], "07:00–08:00 · Sonnentag");
assert.ok(kasten.includes("07:30 Sonnenquote 82 % – 21,0 °C bis 16:54."));
assert.ok(!kasten.some((z) => z.startsWith("09:10")));
assert.ok(kasten.includes("Fremdwärmequelle lieferte"));
assert.ok(kasten.includes("Außen gemessen 9,3\u202f°C"));
assert.ok(kasten.includes("Räume 20,5\u202f°C"));
assert.equal(stundenKasten({ stunden: [] }, 23, [])[0], "23:00–24:00 · Programm");

const kennwerte = await import(new URL("./kennwerte.js", pathToFileURL(process.argv[2])).href);
assert.equal(kennwerte.skalaProzent(18, 6, 26), 60);
assert.equal(kennwerte.skalaProzent(40, 6, 26), 100);
assert.equal(kennwerte.skalaProzent(-3, 6, 26), 0);
assert.equal(kennwerte.skalaProzent(null, 0, 10), null);
assert.deepEqual(kennwerte.aussenBereich(18), [6, 26]);
assert.deepEqual(kennwerte.aussenBereich(null), [5, 25]);
// Schaltpunkte auf halbe und zehntel Grad stehen mit ihrer Nachkommastelle auf der Achse.
assert.equal(kennwerte.schaltpunkt(17 - 0.5), "16,5");
assert.equal(kennwerte.schaltpunkt(17 + 0.5), "17,5");
assert.equal(kennwerte.schaltpunkt(17.2 - 0.2), "17");
assert.equal(kennwerte.schaltpunkt(16), "16");
// Uhrzeiten folgen der Zeitzone und dem Zeitformat aus Home Assistant, nicht dem Browser.
const zeit = await import(new URL("./zeit.js", pathToFileURL(process.argv[2])).href);
const sieben = "2026-09-28T07:00:00+02:00";
const utc = { config: { time_zone: "UTC" }, locale: { language: "de", time_format: "language" } };
assert.equal(zeit.uhrzeitText(sieben, utc), "05:00");
assert.equal(zeit.uhrzeitText(sieben, { ...utc, config: { time_zone: "Asia/Tokyo" } }), "14:00");
assert.match(zeit.uhrzeitText(sieben, { ...utc, locale: { language: "en", time_format: "12" } }), /^05:00\s?AM$/i);
assert.equal(zeit.uhrzeitText(sieben, { ...utc, locale: { language: "en", time_format: "24" } }), "05:00");
assert.equal(zeit.uhrzeitText(sieben, { config: { time_zone: "Kein/Ort" }, locale: { language: "de" } }).length, 5);
// Ein vergangener Tastendruck: heute nur die Uhrzeit, sonst Datum mit Jahr.
assert.equal(zeit.zeitpunktText(sieben, utc, new Date("2026-09-28T20:00:00Z")), "05:00");
assert.equal(zeit.zeitpunktText(sieben, utc, new Date("2026-10-25T08:00:00Z")), "28.9.2026 05:00");
assert.equal(zeit.zeitpunktText(sieben, utc, new Date("2027-01-02T08:00:00Z")), "28.9.2026 05:00");
assert.equal(zeit.zeitzone({ ...utc, locale: { time_zone: "local" } }), undefined);
assert.equal(zeit.zeitzone(utc), "UTC");
assert.equal(zeit.uhr24("2026-09-28T23:30:00Z", "Europe/Vienna"), "01:30");
assert.equal(zeit.tagMonatIn("2026-09-28T23:30:00Z", "Europe/Vienna"), "29.9.");
assert.equal(zeit.zeitTeile("2026-09-28T23:30:00Z", "UTC").stunde, 23);
assert.equal(modul.uhrAus(sieben, utc), "05:00");
assert.equal(zeit.tagMonatIn("2026-09-28T23:30:00Z", "Europe/Vienna", undefined, "en"), "9/29");
const nachtUtc = new Date(Date.now());
nachtUtc.setUTCMinutes(15, 0, 0);
const stundeWien = zeit.zeitTeile(nachtUtc, "Europe/Vienna").stunde;
const kastenWien = stundenKasten({ stunden: [] }, stundeWien, [{ zeit: nachtUtc.toISOString(), text: "Wien" }], undefined, "Europe/Vienna");
assert.ok(kastenWien.includes(`${zeit.uhr24(nachtUtc, "Europe/Vienna")} Wien`), kastenWien.join("|"));
// Jedes Feld steht in genau einer Gruppe, sonst erscheint es nicht in den Einstellungen.
const { EINSTELLUNGSGRUPPEN } = await import(new URL("./einrichtung.js", pathToFileURL(process.argv[2])).href);
const gruppiert = EINSTELLUNGSGRUPPEN.flatMap(([, namen]) => namen);
for (const feld of FELDER) assert.equal(gruppiert.filter((n) => n === feld.name).length, 1, feld.name);
// Läufe zwischen zwei Protokolleinträgen bilden eine Gruppe; der Schlüssel ist der ältere Eintrag.
const { protokollMitLaeufen } = modul;
const p = (zeit) => ({ zeit: `2026-10-16T${zeit}:00+02:00` });
const reihe = protokollMitLaeufen([p("15:10"), p("13:55")], [p("15:20"), p("15:15"), p("14:00"), p("13:00")]);
assert.deepEqual(
  reihe.map((t) => (t.art === "eintrag" ? t.eintrag.zeit.slice(11, 16) : `${t.laeufe.length}@${t.schluessel === "anfang" ? "anfang" : t.schluessel.slice(11, 16)}`)),
  ["2@15:10", "15:10", "1@13:55", "13:55", "1@anfang"]
);
assert.deepEqual(protokollMitLaeufen([], []), []);
assert.deepEqual(protokollMitLaeufen([p("12:00")], []).map((t) => t.art), ["eintrag"]);

// Marken sagen in Worten, was gilt; kein Haken, kein Kreuz.
const { markeAussage } = modul;
const aussage = (b) => markeAussage({ erfuellt: true, ...b });
assert.equal(aussage({ name: "beginn", wert: "11:21", schwelle: "16:16" }), "Sonnenfenster bis 16:16");
assert.equal(aussage({ name: "beginn", erfuellt: false, wert: "05:01", schwelle: "07:31" }), "Sonnenfenster ab 07:31");
assert.equal(aussage({ name: "beginn", erfuellt: false, wert: "16:21", schwelle: "16:16" }), "Sonnenfenster vorbei (16:16)");
assert.equal(aussage({ name: "vorrang", wert: 9.6, quelle: "Solaranlage" }), "Solaranlage liefert seit 10\u202fmin");
assert.equal(aussage({ name: "vorrang", erfuellt: false, wert: 70.1 }), "Fremdwärmequelle liefert nicht");
assert.equal(aussage({ name: "raeume", wert: 0.2 }), "Räume 0,2\u202fK über Ziel");
assert.equal(aussage({ name: "raeume", erfuellt: false, wert: -1 }), "Räume 1,0\u202fK unter Ziel");
assert.equal(aussage({ name: "raeume", wert: -0.04 }), "Räume am Ziel");
assert.equal(aussage({ name: "thermostate", erfuellt: false }), "Thermostate fordern Wärme");
assert.equal(aussage({ name: "tagesmittel", wert: 12.4, schwelle: 15 }), "Tagesmittel 12,4 °C (Grenze 15,0 °C)");
assert.equal(aussage({ name: "sonne", erfuellt: false, wert: 36.9, schwelle: 40 }), "Sonne 37\u202f% (ab 40\u202f%)");
assert.equal(aussage({ name: "programmwahl", wert: 1 }), "Betriebswahl Heizprogramm 1");
assert.equal(aussage({ name: "programmwahl", erfuellt: false, wert: 0 }), "Betriebswahl Standby");
assert.equal(aussage({ name: "programmwahl", wert: 99 }), "Betriebswahl im Programm");
assert.equal(aussage({ name: "betriebsart", wert: 4 }), "Heizkreis im Normalbetrieb");
assert.equal(aussage({ name: "betriebsart", erfuellt: false, wert: 2 }), "Heizkreis im Absenkbetrieb");
assert.equal(aussage({ name: "betriebsart", erfuellt: false, wert: 5 }), "Heizkreis im Urlaubsprogramm");
assert.equal(aussage({ name: "betriebsart", erfuellt: false, wert: 11 }), "Heizkreis im Kaminkehrerbetrieb");
assert.equal(aussage({ name: "betriebsart", erfuellt: false, wert: 42 }), "Heizkreis im Sonderbetrieb");
assert.equal(aussage({ name: "brand", erfuellt: false }), "Brennerlauf ohne Puffer");
assert.ok(!/[✓✗]/.test(aussage({ name: "unbekannt" })));
console.log("ok");
