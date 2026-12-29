/**
 * Rechnungen und Schreibweisen des Panels gegen Werte, die hier von Hand feststehen.
 *
 * Aufruf: `node rechnung-anzeige.mjs <panel.js> <fall>`; ein falsches Ergebnis bricht mit Beleg ab.
 */

import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, fall] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const { markeAussage, zahl } = await import(new URL("./teile/automatik.js", pathToFileURL(pfadPanel)).href);
const { raumanteile } = await import(new URL("./teile/befundkachel.js", pathToFileURL(pfadPanel)).href);
const { anzeige } = await import(new URL("./heatnexus-kacheln.js", pathToFileURL(pfadPanel)).href);
const { tageszeitText, uhrzeitText } = await import(new URL("./teile/zeit.js", pathToFileURL(pfadPanel)).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
const text = (knoten) => String((knoten && knoten.textContent) || "");

function panel({ sprache = "de", format = "language", zeit = "language", grad = "°C", states = {} } = {}) {
  const element = new klasse();
  element._hass = {
    language: sprache,
    config: { time_zone: "Europe/Vienna", unit_system: { temperature: grad } },
    locale: { language: sprache, number_format: format, time_format: zeit, date_format: "language", time_zone: "server" },
    states,
  };
  element._daten = { sprache, anlagen: [] };
  element._bindungen = [];
  element._hilfe = {};
  element._aktualisieren = () => element._bindungen.forEach((bindung) => bindung());
  return element;
}

const FAELLE = {
  /** 12345 kWh sind in jedem Zahlenformat zwölftausend und nicht zwölf. */
  tausender() {
    const zeile = (wahl, kwh) => panel(wahl)._hkWaerme({ kwh, je_kwh: 9.5 });
    const soll = [
      [{ sprache: "de" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "nl" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "en" }, "12,345\u202fkWh Wärme zu 9.5\u202fct"],
      [{ sprache: "de", format: "comma_decimal" }, "12,345\u202fkWh Wärme zu 9.5\u202fct"],
      [{ sprache: "en", format: "decimal_comma" }, "12.345\u202fkWh Wärme zu 9,5\u202fct"],
      [{ sprache: "en", format: "none" }, "12345\u202fkWh Wärme zu 9.5\u202fct"],
    ];
    soll.forEach(([wahl, erwartet]) => assert.equal(zeile(wahl, 12345), erwartet, JSON.stringify(wahl)));
    assert.match(zeile({ sprache: "en" }, 1234567), /^1,234,567\u202f/);
    // Ein Dezimalkomma mit drei Stellen bleibt eines, solange keine Tausender davorstehen können.
    assert.equal(panel({ sprache: "en" })._dezimal("0,125 kg, 21,5 °C"), "0.125 kg, 21.5 °C");
    assert.equal(panel({ sprache: "en" })._dezimal("1234,567 kWh"), "1234.567 kWh");
  },

  /** Was auf null gerundet ist, trägt kein Minus; eine echte negative Zahl behält es. */
  minus_null() {
    const element = panel({
      states: {
        "sensor.aussen": { state: "-0.0", attributes: { unit_of_measurement: "°C" } },
        "sensor.kalt": { state: "-0.5", attributes: { unit_of_measurement: "°C" } },
      },
    });
    assert.equal(element._festeZahl(-0.04, 1), "0,0");
    assert.equal(element._spCent(-0.04), "0,0\u202fct");
    assert.equal(element._zahlText(-0.04), "0,0");
    assert.equal(zahl(-0.4, 0), "0");
    assert.equal(element._text("sensor.aussen"), "0.0\u202f°C");
    assert.equal(element._text("sensor.kalt"), "−0.5\u202f°C");
    assert.equal(element._festeZahl(-0.05, 2), "−0,05");
    assert.equal(element._festeZahl(-0.25, 1), "−0,3");
    assert.equal(element._festeZahl(-1000, 0), "−1.000");
    assert.equal(panel({ sprache: "en" })._festeZahl(-0.04, 1), "0.0");
  },

  /** Minus 2,5 °C heißen im Stundenraster, in der Zeile darunter, an der Achse und auf der Karte gleich. */
  minusgrade() {
    const element = panel();
    const stunden = Array.from({ length: 24 }, (_, stunde) => ({ stunde, roh: -2.5, aktion: "programm" }));
    const kreis = { heizkreis: "k", tag: { stunden, jetzt: null }, kennwerte: { heizgrenze: 15 } };
    const raster = element._automatikStundenraster(kreis);
    assert.equal(text(raster.querySelector(".t")), "−3°");
    const zeile = raster.querySelectorAll(".automatik-stundenwerte").flatMap((z) => [...z.children]).map(text);
    assert.ok(zeile.includes("Außen −3\u202f°C"), zeile.join("|"));
    const bild = globalThis.document.createElement("div");
    element._automatikBildBeschriften(bild, { stunden: stunden.map((s) => ({ ...s, roh: -8 })) }, null);
    element._automatikBildBeschriften(bild, { stunden: stunden.map((s) => ({ ...s, roh: -4.6 })) }, null);
    const achse = [...bild.children].map(text);
    assert.deepEqual(achse, ["−5°"]);
    const hass = { ...element._hass, states: { "sensor.a": { state: "-2.5", attributes: { unit_of_measurement: "°C" } } } };
    assert.equal(anzeige(hass, "sensor.a", 1, "de"), "−2,5\u202f°C");
  },

  /** Eingestellte Minuten stehen in „Wartung“ so lang da, wie sie in den Einstellungen gewählt sind. */
  abrufdauer() {
    const dauer = (minuten, sprache = "de") => {
      const alter = { messwerte: minuten * 60, betriebswerte: minuten * 60, einstellwerte: minuten * 60 };
      const zeilen = panel({ sprache })._abrufAbstaende({ profil: "individuell", alter_s: alter }).slice(1, 4);
      const werte = [...new Set(zeilen.map((zeile) => text(zeile.children[1])))];
      assert.equal(werte.length, 1, werte.join("|"));
      return werte[0];
    };
    assert.equal(dauer(1), "1\u202fmin");
    assert.equal(dauer(89), "89\u202fmin");
    assert.equal(dauer(90), "90\u202fmin");
    assert.equal(dauer(120), "2\u202fh");
    assert.equal(dauer(150), "2,5\u202fh");
    assert.equal(dauer(150, "en"), "2.5\u202fh");
    assert.equal(dauer(180), "3\u202fh");
  },

  /** Liegt der Speicher knapp über der Schwelle, nennt die Absage zwei verschiedene Zahlen. */
  async zu_warm() {
    const absage = async (ist, soll = 55, grad = "°C") => {
      const element = panel({
        grad,
        states: {
          "sensor.ist": { state: String(ist), attributes: { unit_of_measurement: grad } },
          "sensor.soll": { state: String(soll), attributes: { unit_of_measurement: grad } },
          "switch.laden": { state: "off", attributes: {} },
        },
      });
      const gruende = [];
      element._hass.callService = async () => {};
      element._abgelehnt = (taste, anzeige, grund) => gruende.push(grund);
      const taste = element._bedientaste({ entity: "switch.laden", titel: "Laden", ist: "sensor.ist", soll: "sensor.soll", abstand: 5 }, false);
      await taste.ausloesen("click");
      await new Promise((weiter) => setImmediate(weiter));
      return gruende;
    };
    assert.deepEqual(await absage(50.3), ["schon 50,3\u202f°C, lädt erst unter 50\u202f°C"]);
    assert.deepEqual(await absage(62.7), ["schon 63\u202f°C, lädt erst unter 50\u202f°C"]);
    // Dieselbe Anlage in °F: 55 °C sind 131 °F, 5 K Abstand sind 9 °F, die Schwelle liegt bei 122 °F.
    assert.deepEqual(await absage(125.6, 131, "°F"), ["schon 126\u202f°F, lädt erst unter 122\u202f°F"]);
    assert.deepEqual(await absage(121.9, 131, "°F"), []);
  },

  /** Der Balken im geöffneten Editor schreibt Werte im Zahlenformat des Panels, nicht in dem des Browsers. */
  editorbalken() {
    for (const [sprache, soll] of [["de", "20,5\u00a0°C"], ["en", "20.5\u00a0°C"]]) {
      const element = panel({ sprache });
      const programm = { entity: "sensor.p1" };
      const bloecke = [{ tage: ["Mo"], punkte: [{ zeit: 0, wert: 20.5 }] }];
      element._zpOffen = element._zeileBinden(programm, { stelle: 0, ...bloecke[0] }, bloecke);
      const editor = element._zeileneditor(programm, bloecke, { min: 16, max: 25, schalt: false }, null, sprache);
      const tipps = editor.querySelector(".zp-ze-vorschau").querySelectorAll(".zp-stueck").map((stueck) => stueck.dataset.tipp);
      assert.deepEqual(tipps.map((tipp) => tipp.replace("\u202f", "\u00a0")), [`00:00–24:00 · ${soll}`]);
    }
  },

  /** Ein Tag ohne Wert hat keinen Balken und heißt nicht „0“; ein Tag mit null behält sie. */
  tag_ohne_wert() {
    const element = panel();
    const tipps = [];
    element._befundAblesbar = (_feld, gruppe, tipp) => tipps.push([gruppe.children.length, tipp]);
    element._bildBalken([["2026-12-01", 5], ["2026-12-02", null], ["2026-12-03", 0]], "", (_tag, wert) => `${wert} h`);
    assert.deepEqual(tipps.map(([teile]) => teile), [2, 1, 2]);
    assert.deepEqual([tipps[0][1], tipps[2][1]], ["5 h", "0 h"]);
    assert.match(tipps[1][1], /: kein Wert$/);
  },

  /** 1,125 Srm am Tag sind auf Englisch 1.125 und nicht eintausend. */
  lager_je_tag() {
    for (const [sprache, soll] of [["de", ["1,125", "2", "0,250"]], ["en", ["1.125", "2", "0.250"]]]) {
      const element = panel({ sprache });
      assert.deepEqual([1.125, 2, 0.25].map((wert) => element._lagermenge(wert)), soll);
    }
  },

  /** Dieselbe Uhrzeit steht als Schaltzeit, Restzeit und Zeitpunkt in derselben Schreibweise. */
  uhrzeit() {
    const wahlen = [["de", "language", "06:30"], ["en", "language", "6:30 AM"], ["nl", "language", "06:30"], ["en", "24", "06:30"], ["de", "12", "6:30 AM"]];
    wahlen.forEach(([sprache, format, soll]) => {
      const { _hass: hass } = panel({ sprache, zeit: format });
      const schreiben = [tageszeitText("06:30", hass, sprache), uhrzeitText("2026-07-01T04:30:00Z", hass, sprache), uhrzeitText("2026-01-01T05:30:00Z", hass, sprache)];
      assert.deepEqual(schreiben.map((zeit) => zeit.replace(/\u202f/g, " ")), [soll, soll, soll], `${sprache} ${format}`);
    });
    const { _hass: englisch } = panel({ sprache: "en" });
    assert.equal(uhrzeitText("2026-07-01T04:30:05Z", englisch, "en", true), "6:30:05 AM");
    assert.equal(uhrzeitText("2026-06-30T22:05:00Z", englisch, "en"), "12:05 AM");
  },

  /** Ohne Sollwert sind − und + der Steuerung gesperrt und schreiben nichts, ebenso am ausgeschalteten Kreis und an den Grenzen. */
  async sollwert_fehlt() {
    const druck = async (state, temperature) => {
      const element = panel({ states: { "climate.hk": { state, attributes: { temperature, target_temp_step: 0.5, min_temp: 10, max_temp: 30 } } } });
      const gerufen = [];
      element._hass.callService = async (...teile) => gerufen.push(teile[2].temperature);
      const karte = element._heizkreisKarte({ titel: "Heizkreis", entity: "climate.hk" });
      element._aktualisieren();
      const tasten = karte.querySelector(".regler").querySelectorAll("button");
      assert.equal(tasten.length, 2);
      for (const taste of tasten) await taste.ausloesen("click");
      await new Promise((weiter) => setImmediate(weiter));
      return [tasten.map((taste) => !!taste.disabled).join(), gerufen.join()];
    };
    for (const [state, soll] of [["heat", null], ["heat", undefined], ["unavailable", undefined], ["unknown", 20], ["unavailable", 20]]) {
      assert.deepEqual(await druck(state, soll), ["true,true", ""], `${state} ${soll}`);
    }
    assert.deepEqual(await druck("heat", 20), ["false,false", "19.5,20.5"]);
    assert.deepEqual(await druck("off", 12), ["true,true", ""]);
    assert.deepEqual(await druck("heat", 30), ["false,true", "29.5"]);
    assert.deepEqual(await druck("heat", 10), ["true,false", "10.5"]);
  },

  /** Die Vorgabe endet um die Zeit ab dem Lesen; die Uhrzeit bleibt bis zum nächsten Abruf stehen. */
  restzeit() {
    const echt = Date.now;
    const um = (zeit) => Date.parse(`2026-01-15T${zeit}:00Z`);
    const klima = (minuten, gelesen, mehr = {}) => ({
      entity_id: "climate.hk",
      last_updated: new Date(um(gelesen)).toISOString(),
      attributes: { override_aktiv: minuten > 0, override_restzeit_min: minuten, ...mehr },
    });
    const zeigt = (element, zustand, jetzt) => {
      Date.now = () => um(jetzt);
      return element._restzeit(zustand).replace(/\u202f/g, " ");
    };
    try {
      const element = panel();
      // Um 11:00 in Wien gelesen, 90 min Rest: Ende 12:30.
      assert.equal(zeigt(element, klima(90, "10:00"), "10:00"), "noch bis 12:30");
      assert.equal(zeigt(element, klima(90, "10:00"), "10:20"), "noch bis 12:30");
      assert.equal(zeigt(panel(), klima(45, "10:00"), "10:21"), "noch 24 min (bis 11:45)");
      // Eine neue Raumtemperatur ohne neu gelesene Restzeit verschiebt das Ende nicht.
      assert.equal(zeigt(element, klima(90, "10:15", { current_temperature: 21 }), "10:20"), "noch bis 12:30");
      assert.equal(zeigt(element, klima(69, "10:21"), "10:22"), "noch bis 12:30");
      // Abgelaufen, aber noch nicht neu gelesen.
      assert.equal(zeigt(panel(), klima(10, "10:00"), "10:12"), "");
      // Dieselbe Dauer später noch einmal gesetzt ist eine neue Vorgabe.
      assert.equal(zeigt(element, klima(69, "12:00"), "12:01"), "noch bis 14:09");
      // Ein anderer Sollwert mit derselben Dauer ist auch nach 20 Minuten eine neue Vorgabe.
      const neu = panel();
      assert.equal(zeigt(neu, klima(180, "10:00", { temperature: 21 }), "10:00"), "noch bis 14:00");
      assert.equal(zeigt(neu, klima(180, "10:20", { temperature: 22 }), "10:20"), "noch bis 14:20");
      // Nach dem Abbrechen beginnt derselbe Sollwert mit derselben Dauer neu.
      const erneut = panel();
      const vorgabe = { temperature: 21 };
      assert.equal(zeigt(erneut, klima(180, "10:00", vorgabe), "10:00"), "noch bis 14:00");
      assert.equal(zeigt(erneut, klima(0, "10:10", vorgabe), "10:10"), "");
      assert.equal(zeigt(erneut, klima(180, "10:20", vorgabe), "10:20"), "noch bis 14:20");
      // Eine Uhr des Browsers, die nachgeht, verlängert die Restzeit nicht.
      assert.equal(zeigt(panel(), klima(45, "10:00"), "09:55"), "noch 45 min (bis 11:45)");
    } finally {
      Date.now = echt;
    }
  },

  /** Drei Kreise mit gleichen Werten: gleiche Zahl, Farbe und Klasse auf Übersicht, Steuerung, Schaubild und Karte. */
  gleiche_kreise() {
    const kreise = ["climate.hk1", "climate.hk2", "climate.hk3"].map((entity, nr) => ({ entity, titel: `Kreis ${nr + 1}` }));
    for (const [ist, zahltext] of [[15.9, "15,9"], [16, "16,0"], [20.5, "20,5"], [23, "23,0"], [24, "24,0"], [25, "25,0"], [25.1, "25,1"], [-0.5, "−0,5"]]) {
      const klima = { state: "heat", attributes: { current_temperature: ist, temperature: ist, min_temp: 5, max_temp: 30, target_temp_step: 0.5 } };
      const element = panel({ states: Object.fromEntries(kreise.map(({ entity }) => [entity, klima])) });
      element._hass.formatEntityState = ({ state, attributes }) => `${state.replace(".", ",")} ${attributes.unit_of_measurement}`;
      element._anordnung = { einstellungen: { kreisfarbe: "temperatur" } };
      const kacheln = kreise.map((kreis) => element._heizkreiskachel(kreis));
      const karten = kreise.map((kreis) => element._heizkreisKarte(kreis));
      element._aktualisieren();
      const bild = kacheln.map((k) => [text(k.querySelector(".zahl")), text(k.querySelector(".soll-zahl")), k.className, k.style["--kachel-ton"]].join("|"));
      assert.equal(new Set(bild).size, 1, bild.join("\n"));
      const [oben, soll, klassen, ton] = bild[0].split("|");
      assert.equal(oben, zahltext);
      assert.equal(soll, `${zahltext}\u202f°C`);
      assert.ok(klassen.includes("bunt") && ton, bild[0]);
      const marken = kreise.map(({ entity }) => element._markentext({ entity, attribut: "current_temperature" }));
      assert.deepEqual([...new Set(marken)], [`${zahltext}\u202f°C`]);
      const steuerung = karten.map((k) => k.querySelectorAll(".zahl").map(text).join("|"));
      assert.equal(new Set(steuerung).size, 1, steuerung.join("\n"));
      assert.equal(steuerung[0], `${zahltext}\u202f°C|${zahltext}\u202f°C`);
    }
  },

  /** Vorzeichen, Bezug und Rundung stimmen in den Sätzen der Auswertung. */
  auswertung_saetze() {
    const element = panel();
    const kalt = { art: "naechte", status: "hinweis", wert: 0.4, einheit: "K", angaben: { geheizt_mittel: -1.8 } };
    assert.equal(element._befundKurzgrund(kalt), "−1,8\u202fK am Morgen gegenüber dem Absenkziel");
    const abgas = (wert) => element._befundBeisatz({ art: "abgas", wert, angaben: {} });
    assert.equal(abgas(5), "mehr als nach der Reinigung");
    assert.equal(abgas(-3), "gegenüber der Zeit nach der Reinigung");
    assert.equal(element._befundZahl(0.57 * 100), "57");
    assert.equal(element._befundZahl(null), "–");
    assert.equal(element._befundGrundKurz({ art: "pufferlage", grund: "tpe" }), "Temperatur oben fehlt");
    assert.equal(element._vorratText(0.04, "t"), "40\u202fkg");
    assert.equal(element._vorratText(1.24, "t"), "1,2\u202ft");
    assert.equal(element._vorratText(0, "t"), "0\u202ft");
  },

  /** Die Spur der Räume zeigt dieselben Anteile wie die Zahl; Starts stehen im echten Verhältnis. */
  auswertung_spuren() {
    const anteile = raumanteile({ a: { am: 100, stunden: 200 }, b: { am: 20, unter: 80, stunden: 20 } });
    assert.deepEqual(anteile, { unter: 40, am: 60, leicht: 0, ueber: 0, stunden: 200 });
    const [schreibt, rechnet] = panel()._spurStarts({ schreibt: 0.12, haette: 0.48 }).stuecke;
    assert.equal(rechnet.gewicht / schreibt.gewicht, 4);
  },

  /** Standby hat einen eigenen Text, und das Sonnenfenster folgt dem Zeitformat. */
  automatik_marken() {
    const kreis = (wert) => markeAussage({ name: "betriebsart", erfuellt: false, wert });
    assert.equal(kreis(0), "Heizkreis im Standby");
    assert.equal(kreis(21), "Heizkreis im Standby");
    assert.equal(kreis(8), "Heizkreis im Standby, Heizgrenze erreicht");
    const fenster = { name: "beginn", erfuellt: true, wert: "11:00", schwelle: "14:16" };
    assert.equal(markeAussage(fenster, undefined, (zeit) => `<${zeit}>`), "Sonnenfenster bis <14:16>");
  },

  /** Ein Pelletpreis von 0 ist nicht eingetragen, kein kostenloser Brennstoff. */
  pelletpreis_null() {
    const preis = (kosten) => {
      const states = { "n.k": { state: String(kosten), attributes: {} }, "n.h": { state: "4.9", attributes: {} }, "n.w": { state: "90", attributes: {} } };
      return panel({ states })._hybridWaermepreis({ kosten: "n.k", heizwert: "n.h", wirkungsgrad: "n.w" });
    };
    assert.equal(preis(0), null);
    assert.ok(preis(300) > 0.06);
  },

  /** „Wieder übernehmen“ erscheint nur, wo es etwas aufhebt. */
  automatik_pause() {
    const hinweis = (pausiert_bis) =>
      panel()._automatikHinweis({ heizkreis: "k", zustand: "pausiert", begruendung: "Urlaubsprogramm", konfig: { modus: "schalten", aktiv: true }, pausiert_bis }, true);
    assert.equal(hinweis(null).querySelectorAll("button").length, 0);
    assert.equal(hinweis("2026-12-28T18:00:00+01:00").querySelectorAll("button").length, 1);
  },
};

await FAELLE[fall]();
console.log("in Ordnung");
