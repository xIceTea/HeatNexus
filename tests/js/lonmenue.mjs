/**
 * Karte „LON-Bridge“ in den Einstellungen: Schalter, Zeilen und die Lage der Firmware.
 *
 * Aufruf: `node lonmenue.mjs <panel.js>`. Projektseite und Server sind Attrappen.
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
const abwarten = async () => {
  for (let i = 0; i < 20; i++) await Promise.resolve();
};

const SEITE = "https://xicetea.github.io/HeatNexus/lon-bridge/";
globalThis.fetch = async (adresse) => {
  throw new Error(`Anfrage ins Internet: ${adresse}`);
};
const LAEUFT = { erreichbar: true, firmware: "0.3.0", board: "bridge", sender: "on", geraete: 3, neu: null };

async function seite({ bridge = false, gewaehlt, sprache = "de", stand, gefunden = [], zustand = "verbunden", fehler = false } = {}) {
  const element = new klasse();
  const gesendet = [];
  const antwort = { bridges: stand ? { "192.0.2.20": stand } : {}, gefunden };
  const steuerung = { name: "Kessel", adresse: "192.0.2.20", port: 7654, zustand, kurz: {}, felder: [], lon_bridge: bridge };
  element._hass = {
    user: { is_admin: true },
    states: {},
    callWS: async (nachricht) => {
      gesendet.push(nachricht);
      if (nachricht.type === "heatnexus/lon_stand") {
        if (fehler) throw new Error("unknown_command");
        return antwort;
      }
      return nachricht.type === "heatnexus/einstellungen" ? { eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: {}, alle: [], steuerungen: [steuerung] }] } : {};
    },
  };
  element._daten = { anlagen: [], sprache };
  if (gewaehlt !== undefined) element._anordnung = { einstellungen: { lon_bridge: gewaehlt } };
  element._einstellungenOeffnen();
  await abwarten();
  const baum = element.shadowRoot;
  const karte = () => baum.querySelector(".es-lon");
  return {
    element, gesendet, karte, antwort,
    text: () => karte().textContent,
    schalter: () => baum.querySelectorAll("[data-feld]").find((k) => k.dataset.feld === "lon_bridge"),
    ziele: () => karte().querySelectorAll("a").map((k) => k.href),
    wichtig: () => karte().querySelectorAll("a").filter((k) => k.classList.contains("akzent")).map((k) => k.href),
    abfragen: () => gesendet.filter(({ type }) => type === "heatnexus/lon_stand").length,
  };
}

{
  const s = await seite();
  pruefen(s.schalter().getAttribute("aria-checked") === "false" && !s.ziele().length && !s.abfragen(), "Ohne Bridge: nur die Zeile mit dem Schalter", s.ziele());
  s.schalter().ausloesen("click");
  await abwarten();
  const gespeichert = s.gesendet.find(({ type }) => type === "heatnexus/anordnung/einstellungen");
  pruefen(gespeichert.einstellungen.lon_bridge === true && s.schalter().getAttribute("aria-checked") === "true", "Einschalten wird gespeichert", gespeichert);
  pruefen(s.ziele().join() === SEITE && s.wichtig().join() === SEITE, "Ohne Bridge: genau ein Weg, die Anleitung", s.ziele());
  const en = await seite({ gewaehlt: true, sprache: "en" });
  pruefen(en.ziele().join() === `${SEITE}en/`, "Andere Sprachen: die englische Anleitung", en.ziele());
}
{
  const s = await seite({ gewaehlt: true, gefunden: ["heatnexus-lon-1a2b"] });
  pruefen(s.text().includes("heatnexus-lon-1a2b") && s.wichtig().join() === "/config/integrations/dashboard", "Gefundene Bridge: Hinzufügen steht vorn", s.ziele());
}
{
  const s = await seite({ bridge: true, stand: LAEUFT });
  pruefen(!s.schalter() && s.ziele()[0] === "http://192.0.2.20/", "Mit Bridge: kein Schalter, der Weg zu ihrer Seite", s.ziele());
  pruefen(/Verbunden · Firmware 0\.3\.0/.test(s.text()) && !s.wichtig().length, "Läuft: Zustand und Firmware", s.text());
  pruefen(s.ziele().slice(1).join() === `${SEITE}einstellungen,${SEITE}fehlersuche`, "Läuft: dazu nur Sicherung und Fehlersuche", s.ziele());
  s.element._esNeuZeichnen();
  await abwarten();
  pruefen(s.abfragen() === 1, "Neuaufbau: keine zweite Anfrage", s.abfragen());
  s.antwort.bridges["192.0.2.20"] = { ...LAEUFT, sender: "off" };
  s.element._lonAuffrischen();
  await abwarten();
  pruefen(s.abfragen() === 2 && s.text().includes("Sender ausgeschaltet"), "Zurück von der Bridge-Seite: der Stand ist neu", s.text());
}
for (const [fall, stand, wort, wichtig, zustand] of [
  ["Sender aus: die Taste zur Bridge ist hervorgehoben", { ...LAEUFT, sender: "off" }, "Sender ausgeschaltet", 1],
  ["Hört mit: nichts zu tun", { ...LAEUFT, sender: "listening" }, "Hört noch mit", 0],
  ["Bus still: Anschluss prüfen", { ...LAEUFT, sender: "silent" }, "Anschluss am Bus prüfen", 0],
  ["Störung: stromlos machen", { ...LAEUFT, sender: "fault" }, "Fehler beim Senden", 0],
  ["Nicht erreichbar: Strom und WLAN prüfen", { erreichbar: false }, "Strom und WLAN der Bridge prüfen", 0],
  ["Kein Gerät: suchen lassen", { ...LAEUFT, geraete: 0 }, "Kein Gerät gefunden", 1],
  ["Einlesen läuft: nicht als Fehler zeigen", { ...LAEUFT, geraete: 0 }, "Wird eingelesen", 0, "liest_ein"],
]) {
  const s = await seite({ bridge: true, stand, zustand });
  const marke = { ...Object.fromEntries(["off", "silent", "fault"].map((k) => [k, "#am-lon-bus"])), on: zustand ? "" : "#am-lon-bus" }[stand.sender] ?? (stand.erreichbar === false ? "#installation-und-wlan" : "");
  pruefen(s.text().includes(wort) && s.wichtig().length === wichtig && !s.text().includes("Verbunden") && s.ziele().includes(`${SEITE}fehlersuche${marke}`), fall, [s.text(), s.ziele()]);
}
{
  const gut = await seite({ bridge: true, fehler: true });
  const weg = await seite({ bridge: true, fehler: true, zustand: "nicht_verbunden" });
  pruefen(!weg.ziele().some((z) => z.startsWith("http://")) && weg.ziele().filter((z) => z.includes("fehlersuche")).length === 1, "Nicht erreichbar: kein Weg zur toten Seite", weg.ziele());
  pruefen(gut.text().includes("Verbunden") && weg.text().includes("Nicht erreichbar"), "Ohne Antwort: der Zustand der Steuerung gilt", weg.text());
}
{
  const datei = (board) => `${SEITE}firmware/${board}-0.4.0-firmware.bin`;
  const eins = await seite({ bridge: true, stand: { ...LAEUFT, neu: "0.4.0", board: "core2" } });
  pruefen(eins.ziele()[1] === datei("core2") && eins.text().includes("Firmware 0.4.0 verfügbar") && !eins.ziele().includes(datei("bridge")), "Neue Firmware: nur die Datei für das eigene Board", eins.ziele());
  const beide = await seite({ bridge: true, stand: { ...LAEUFT, neu: "0.4.0", board: null } });
  pruefen([datei("bridge"), datei("core2")].every((z) => beide.ziele().includes(z)) && beide.text().includes("M5Stack Core2"), "Board unbekannt: beide Dateien mit Namen", beide.ziele());
}

console.log(JSON.stringify({ faelle }));
