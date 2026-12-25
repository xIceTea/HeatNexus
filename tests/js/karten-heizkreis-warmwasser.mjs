/**
 * Heizkreiskarte der Steuerung, Warmwasserkarte und Betriebsphase der Übersicht.
 *
 * Aufruf: `node karten-heizkreis-warmwasser.mjs <panel.js>`. Die Karten werden direkt gebaut.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");

const PHASE = { phase: "sensor.phase", phasen: { "sensor.phase": { gesperrt: ["Brenner gesperrt"], neutral: ["Verkleidungstür offen"] } } };
const thermostat = (mehr = {}) => ({ state: "heat", attributes: { current_temperature: 20.4, temperature: 20.5, ...mehr } });

const panel = (states, hilfe = { Heizkreise: "Erklärung" }) => {
  const element = new klasse();
  element._hass = { states, language: "de", locale: { language: "de", number_format: "language" } };
  element._daten = { anlagen: [{ id: "a", kesselzustand: PHASE }] };
  element._hilfe = hilfe;
  element._bindungen = [];
  return element;
};
const binden = (element) => element._bindungen.forEach((bindung) => bindung());

const KREIS = { id: "hk", titel: "Heizkreis Süd", entity: "climate.hk", betriebswahl: "select.hk" };
const heizkreis = (states, kreis = KREIS, hilfe = undefined) => {
  const element = panel(states, hilfe);
  const karte = element._heizkreisKarte(kreis);
  binden(element);
  return { karte };
};
const wahl = (state) => ({ state, attributes: { options: ["Standby", "Programm 1"] } });

{
  const { karte } = heizkreis({ "climate.hk": thermostat(), "select.hk": wahl("Programm 1") });
  pruefen(!karte.querySelector(".regler-dauer"), "Heizkreis: kein Satz unter dem Sollwert", null);
  pruefen(!!karte.querySelector(".kartenkopf").querySelector(".fragezeichen"), "Heizkreis: Karte mit „?“", text(karte.querySelector(".kartenkopf")));
}
{
  const { karte } = heizkreis({ "climate.hk": thermostat() }, KREIS, {});
  pruefen(!karte.querySelector(".kartenkopf").querySelector(".fragezeichen"), "Heizkreis: abgewählte Hilfe ohne „?“", null);
}
{
  const programm = (nummer) => ({ entity: `sensor.p${nummer}`, wirkung: { entity: "select.hk", muster: `programm ${nummer}` } });
  const kreis = { ...KREIS, programm: "sensor.p1", programme: [programm(1), programm(2)] };
  const gezeigt = (betriebswahl) => {
    const stand = { state: "heizen", attributes: {} };
    const { karte } = heizkreis({ "climate.hk": thermostat(), "select.hk": wahl(betriebswahl), "sensor.p1": stand, "sensor.p2": stand }, kreis);
    return karte.querySelectorAll(".status-zeile").map((zeile) => zeile.style.display !== "none");
  };
  pruefen(gezeigt("Programm 2").join() === "false,true", "Heizkreis: Zeile folgt dem gewählten Programm", gezeigt("Programm 2"));
  pruefen(gezeigt("Standby").join() === "true,false", "Heizkreis: ohne gewähltes Programm das erste", gezeigt("Standby"));
}
{
  const element = panel({ "button.a": { state: "unknown", attributes: {} } });
  const karte = element._kesselKarte([{ entity: "button.a", titel: "Reinigung erledigt", anlagenteil: "Nord" }]);
  pruefen(text(karte.querySelector(".beschriftung")).includes("Nord"), "Kessel: gleicher Titel nennt den Kessel", text(karte));
}
{
  const element = panel({ "sensor.a": { state: "35.5", attributes: {} }, "sensor.b": { state: "11.7", attributes: {} } });
  const anlage = {
    id: "a",
    warmwasser: [
      { entity: "sensor.a", titel: "Warmwasser Soll-Temperatur", anlagenteil: "HK2" },
      { entity: "sensor.b", titel: "Warmwasser Ist-Temperatur" },
    ],
  };
  const [karte] = element._kreiskarten(anlage, new Set());
  const [mit, ohne] = karte.knoten.querySelectorAll(".status-zeile").map((zeile) => zeile.querySelector(".titel"));
  const teil = [...mit.querySelectorAll("span")].pop();
  pruefen(text(mit).endsWith(" · HK2") && text(teil) === "HK2" && teil.dataset.roh === "", "Warmwasser: gleicher Titel nennt den Heizkreis", text(mit));
  pruefen(!ohne.querySelector("span"), "Warmwasser: eindeutiger Titel bleibt allein", text(ohne));
}
{
  const farbe = (state, entity = "sensor.phase") => {
    const element = panel({ [entity]: { state, attributes: {} } });
    const zeile = element._statuszeile(entity, "Betriebszustand");
    binden(element);
    return zeile.querySelector(".wert").className;
  };
  pruefen(farbe("Brenner gesperrt") === "wert gesperrt", "Betriebsphase: gesperrt in der Farbe der Plakette", farbe("Brenner gesperrt"));
  pruefen(farbe("Verkleidungstür offen") === "wert", "Betriebsphase: offene Tür ist nicht grün", farbe("Verkleidungstür offen"));
  pruefen(farbe("Modulation") === "wert zustand", "Betriebsphase: im Betrieb grün", farbe("Modulation"));
  pruefen(farbe("Brenner gesperrt", "sensor.andere") === "wert", "Betriebsphase: nur an der Phase des Kessels", farbe("Brenner gesperrt", "sensor.andere"));
  pruefen(farbe("Standby nach langer Sperrzeit") === "wert zustand", "Betriebsphase: Farbe hängt nicht an der Textlänge", farbe("Standby nach langer Sperrzeit"));
}
{
  // Die Zeile einer Entität: Klasse und Text, wie sie im Systemstatus stehen.
  const zeile = (state, attributes = {}, entity = "sensor.wert") => {
    const element = panel({ [entity]: { state, attributes } });
    element._hass.formatEntityState = (z) => `${String(z.state).replace(".", ",")}${attributes.unit_of_measurement ? ` ${attributes.unit_of_measurement}` : ""}`;
    element._daten.anlagen[0].regelung = { automatik: "sensor.automatik" };
    const knoten = element._statuszeile(entity, "Wert").querySelector(".wert");
    binden(element);
    return knoten;
  };
  const probe = (knoten) => `${knoten.className}|${knoten.textContent}`;
  const gleich = (knoten, soll, fall) => pruefen(probe(knoten) === soll, fall, probe(knoten));
  gleich(zeile("Gesperrt"), "wert|Gesperrt", "Farbe: ein kurzer Text bleibt in Textfarbe");
  gleich(zeile("0", { unit_of_measurement: "%" }), "wert|0\u202f%", "Farbe: 0 % ist nicht orange");
  gleich(zeile("12.5", { unit_of_measurement: "kW" }), "wert|12,5\u202fkW", "Farbe: eine Leistung steht in Textfarbe");
  gleich(zeile("programm", {}, "sensor.automatik"), "wert zustand|programm", "Farbe: die Automatik behält ihre");
  gleich(zeile("keine_daten", {}, "sensor.automatik"), "wert|keine_daten", "Farbe: eine Automatik ohne Daten ist nicht grün");
  gleich(zeile("unavailable", { unit_of_measurement: "%" }), "wert ohne-wert|–", "Ohne Wert: gedämpfter Strich ohne Einheit");
  gleich(zeile("-1.4", { unit_of_measurement: "°C" }), "wert|−1,4\u202f°C", "Zahl: Minuszeichen und schmaler Abstand");
  pruefen(zeile("-1.4", { unit_of_measurement: "°C" }).title === "-1,4\u202f°C", "Zahl: title behält „-“", null);
  gleich(zeile("7", { unit_of_measurement: "h", device_class: "duration" }), "wert|7\u202fh", "Zahl: Dauer mit schmalem Abstand");
  gleich(zeile("-abc"), "wert|-abc", "Text: ein Bindestrich im Text bleibt");
}
{
  const element = panel({});
  pruefen(element._zahlText(-5) === "−5" && element._festeZahl(-0.8, 1) === "−0,8", "Zahl: beide Schreibweisen mit Minuszeichen", [element._zahlText(-5), element._festeZahl(-0.8, 1)]);
  const sonne = (sonnenquote) => element._kachelSonne({ id: "hk", werte: {}, konfig: {}, kennwerte: { sonnenquote } }).querySelector(".zahl");
  pruefen(sonne(null).textContent === "–" && sonne(null).classList.contains("ohne-wert"), "Sonne heute: ohne Quote ein gedämpfter Strich ohne „%“", sonne(null).textContent);
}
{
  const { karte } = heizkreis({ "climate.hk": thermostat({ current_temperature: null }) });
  const zahl = karte.querySelector(".gross .zahl") || karte.querySelector(".zahl");
  pruefen(text(zahl) === "–" && zahl.classList.contains("ohne-wert"), "Raumtemperatur: ohne Fühler ein gedämpfter Strich", text(zahl));
}

{
  const wert = { state: "0.5", attributes: { min: -3, max: 3, step: 0.1, unit_of_measurement: "K" } };
  const zeile = ({ karte }) => karte.querySelectorAll(".status-zeile").find((z) => text(z.querySelector(".titel")).startsWith("Behaglichkeits\u00adkorrektur"));
  const kreis = { ...KREIS, dauerhaft: "number.dauerhaft", dauerhaft_hilfe: "Gilt weiter" };
  const mit = zeile(heizkreis({ "climate.hk": thermostat(), "number.dauerhaft": wert }, kreis));
  const feld = mit.querySelector("input");
  pruefen(feld.value === "0.5" && feld.min === "-3" && feld.max === "3", "Behaglichkeitskorrektur: Feld mit Wert und Grenzen der Anlage", feld.value);
  pruefen(!!mit.querySelector(".fragezeichen"), "Behaglichkeitskorrektur: Zeile mit „?“", null);
  pruefen(!zeile(heizkreis({ "climate.hk": thermostat() })), "Behaglichkeitskorrektur: ohne Einsteller keine Zeile", null);

  // Die Anlage rundet auf ihre Schrittweite; gesendet und bestätigt wird deshalb der gerundete Wert.
  const element = panel({ "climate.hk": thermostat(), "number.dauerhaft": wert });
  const aufrufe = [];
  element._hass.callService = async (bereich, dienst, daten) => aufrufe.push(daten.value);
  const getippt = zeile({ karte: element._heizkreisKarte(kreis) });
  binden(element);
  getippt.querySelector("input").value = "0.75";
  getippt.querySelector("input").dispatchEvent(new Event("change"));
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
  element._hass.states["number.dauerhaft"] = { ...wert, state: "0.8" };
  element._pruefeWartende();
  const stand = [aufrufe.join(), getippt.querySelector("input").value, text(getippt.querySelector(".rueckmeldung"))];
  pruefen(stand.join("|") === "0.8|0.8|übernommen ✓", "Behaglichkeitskorrektur: Zwischenwert wird gerundet gesendet und bestätigt", stand);
}

{
  const SPERRE = {
    ist: "sensor.ww",
    wahl: "select.hk",
    wahl_gesperrt: ["Standby", "Absenkbetrieb"],
    art: "sensor.art",
    art_gesperrt: ["Urlaubsprogramm", "Estrich"],
    art_offen: ["WW-Ladung", "Eco / Comfort"],
  };
  const zeigen = (wahlwert, art, ww = "48.5") => {
    const element = panel({
      "climate.hk": thermostat(),
      "sensor.ww": { state: ww, attributes: {} },
      "select.hk": { state: wahlwert, attributes: {} },
      "sensor.art": { state: art, attributes: {} },
    });
    const zeile = element._heizkreiskachel({ titel: "Heizkreis Süd", entity: "climate.hk", warmwasser_sperre: SPERRE });
    const karte = element._warmwasserKarte({ ist: "sensor.ww", sperre: SPERRE });
    binden(element);
    const hinweis = karte.querySelector(".hinweis");
    return { zeile: text(zeile.querySelector(".kreiskachel-unter")), hinweis: hinweis.hidden ? "" : text(hinweis) };
  };
  const absenkung = zeigen("Absenkbetrieb", "Absenkbetrieb");
  pruefen(absenkung.zeile.endsWith("Warmwasser gesperrt"), "Warmwasser gesperrt: steht am Heizkreis der Übersicht", absenkung);
  pruefen(absenkung.hinweis.startsWith("Bei „Absenkbetrieb“ lädt die Steuerung kein Warmwasser."), "Warmwasser gesperrt: die Karte nennt die Betriebswahl", absenkung);
  const urlaub = zeigen("Programm 1", "Urlaubsprogramm");
  pruefen(urlaub.hinweis.startsWith("Bei „Urlaubsprogramm“"), "Warmwasser gesperrt: Urlaubsprogramm trotz Programm 1", urlaub);
  const frei = [zeigen("Programm 1", "Absenkbetrieb"), zeigen("Standby", "WW-Ladung"), zeigen("Standby", "Standby", "unknown")];
  pruefen(frei.every((f) => !f.hinweis && !f.zeile.includes("gesperrt")), "Warmwasser frei: Nachtabsenkung im Programm, laufende Ladung, ohne Speicher", frei);
}

{
  const element = panel({
    "sensor.ww": { state: "48.5", attributes: {} },
    "select.ww": { state: "Standby", attributes: { options: ["Standby", "Automatik"] } },
  });
  const mit = element._warmwasserKarte({ ist: "sensor.ww", betriebswahl: "select.ww", betriebswahl_hilfe: "Erklärung" });
  const ohne = element._warmwasserKarte({ ist: "sensor.ww", betriebswahl: null, betriebswahl_hilfe: "" });
  binden(element);
  pruefen(mit.querySelector("select") && !ohne.querySelector("select"), "Warmwasser: eigene Betriebswahl nur am eigenen Modul", null);
}

{
  const states = {
    "sensor.a": { state: "48.5", attributes: {} },
    "sensor.b": { state: "52.0", attributes: {} },
    "button.a": { state: "unknown", attributes: {} },
    "button.b": { state: "unknown", attributes: {} },
    "switch.b": { state: "off", attributes: {} },
  };
  const element = panel(states);
  element._t = (wort) => ({ Warmwasser: "Warm water", "Befüllung anfordern": "Vullen aanvragen" })[wort] || wort;
  const taste = { entity: "switch.b", titel: "Warm water laden" };
  const mehrere = {
    id: "a",
    steuerung: {
      warmwasser: { ist: "sensor.a", anlagenteil: "Nord" },
      warmwasser_weitere: [{ id: "g2", ist: "sensor.b", anlagenteil: "Süd", taste }],
      lagerraum: { anfordern: "button.a", anlagenteil: "Kessel 1" },
      lagerraum_weitere: [{ id: "k2", anfordern: "button.b", anlagenteil: "Kessel 2" }],
    },
  };
  const karten = element._steuerung(mehrere).filter((karte) => karte.knoten);
  binden(element);
  const kennungen = karten.map((karte) => karte.id).join();
  pruefen(kennungen === "warmwasser,warmwasser:g2,lagerraum,lagerraum:k2", "Zweites Gerät: das erste behält seine Kennung", kennungen);
  const kopf = karten.map((karte) => karte.knoten.querySelector("h2"));
  pruefen(text(kopf[1]).endsWith(" · Süd") && [...kopf[1].querySelectorAll("span")].pop().dataset.roh === "", "Zweites Gerät: die Karte nennt ihr Gerät", text(kopf[1]));
  pruefen(karten[1].titel === "Warm water · Süd", "Zweites Gerät: auch beim Anordnen übersetzt und benannt", karten[1].titel);
  const beschriftet = karten.slice(1).map((karte) => text(karte.knoten.querySelector(".taste") && karte.knoten.querySelector(".taste").querySelector(".beschriftung")));
  pruefen(beschriftet.join() === "Warm water laden · Süd,Vullen aanvragen · Kessel 1,Vullen aanvragen · Kessel 2", "Zweites Gerät: die Taste nennt ihr Gerät", beschriftet);

  // Eine gespeicherte Anordnung kennt nur das erste Gerät; es bleibt an seiner Stelle.
  element._reiter = "steuerung";
  element._anordnung = { steuerung: { ordnung: ["a|lagerraum", "a|warmwasser"], breite: { "a|warmwasser": 2 } } };
  const raster = element._raster(mehrere, karten, "leer");
  const folge = raster.children.map((karte) => text(karte.querySelector("h2")));
  pruefen(folge.indexOf("Lagerraum befüllen · Kessel 1") < folge.indexOf("Warmwasser · Nord"), "Zweites Gerät: gespeicherte Folge gilt weiter", folge);
  pruefen(karten[0].knoten.style["--breite"] === "2", "Zweites Gerät: gespeicherte Breite gilt weiter", null);

  const einzeln = { id: "a", steuerung: { warmwasser: { ist: "sensor.a" }, lagerraum: { anfordern: "button.a" } } };
  const eine = element._steuerung(einzeln).filter((karte) => karte.knoten);
  const bild = eine.map((karte) => `${karte.id}|${karte.titel}|${text(karte.knoten.querySelector("h2"))}`).join();
  pruefen(bild === "warmwasser|Warmwasser|Warmwasser,lagerraum|Lagerraum befüllen|Lagerraum befüllen", "Ein Gerät: Karten und Kennungen wie bisher", bild);
}

{
  const element = panel({ "climate.hk": thermostat({ current_temperature: 69, temperature: 70 }) });
  element._hass.config = { unit_system: { temperature: "°F" } };
  const texte = [element._heizkreiskachel(KREIS), element._heizkreisKarte(KREIS)];
  binden(element);
  pruefen(texte.every((k) => text(k).includes("70\u202f°F") && !text(k).includes("70\u202f°C")), "Fahrenheit: Ist und Soll in der Einheit von Home Assistant", texte.map(text));
}

{
  // Die Vorgabe ist in °C gespeichert; 22,5 °C meldet Home Assistant in °F als 72.
  const stand = thermostat({ temperature: 72, override_aktiv: true });
  const element = panel({ "climate.hk": stand });
  element._hass.config = { unit_system: { temperature: "°F" } };
  element._daten.uebersteuerung = { comfort: { temperatur: 22.5, dauer: 60 } };
  const taste = element._uebersteuerungsTaste(KREIS, "comfort", "Comfort", "mdi:sofa");
  binden(element);
  pruefen(text(taste).includes("72,5 °F") && taste.classList.contains("an"), "Fahrenheit: Comfort nennt °F und erkennt ihren Stand", text(taste));
  stand.attributes.temperature = 71;
  binden(element);
  pruefen(!taste.classList.contains("an"), "Fahrenheit: ein anderer Sollwert ist nicht Comfort", null);
}

{
  const element = panel({});
  element._reiter = "zeitprogramme";
  const titel = text(element._raster(null, [], "Diese Anlage meldet keine Zeitprogramme.").querySelector("h2"));
  pruefen(titel === "Zeitprogramme", "Leerer Reiter: Karte trägt seinen Namen", titel);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
