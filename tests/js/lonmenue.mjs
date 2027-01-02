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
const LAEUFT = { erreichbar: true, firmware: "0.3.0", sender: "on", zustand: "verbunden", neu: null };

async function seite({ zweite = null, bridge = false, gewaehlt, sprache = "de", stand, gefunden = [], zustand = "verbunden", fehler = false } = {}) {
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
        return structuredClone(antwort);
      }
      return nachricht.type === "heatnexus/einstellungen" ? { eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: {}, alle: [], steuerungen: [{ ...steuerung }, ...(zweite ? [{ ...steuerung, ...zweite }] : [])] }] } : {};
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
  const aendern = s.karte().querySelectorAll("button").map((k) => k.textContent);
  pruefen(aendern.join() === "Adresse oder Passwort ändern", "Läuft: das Passwort lässt sich gleich ändern", aendern);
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
  ["Hört mit: nichts zu tun", { ...LAEUFT, sender: "listening" }, "nach einem Neustart eine Minute", 0],
  ["Bus still: zur Fehlersuche", { ...LAEUFT, sender: "silent" }, "prüfe den Anschluss von A, B und Masse", 1],
  ["78 kbit/s: nichts zu beheben", { ...LAEUFT, sender: "rate" }, "wird nicht unterstützt", 0],
  ["Adresse doppelt: eine von zwei Bridges abziehen", { ...LAEUFT, sender: "taken" }, "zieh das LON-Kabel der einen ab", 1],
  ["Störung: zur Fehlersuche", { ...LAEUFT, sender: "fault" }, "Ziehe ihr Netzteil", 1],
  ["Nicht erreichbar: Strom und WLAN prüfen", { erreichbar: false }, "hilft die Fehlersuche", 1],
  ["Kein Gerät: suchen lassen", { ...LAEUFT, sender: "no_devices" }, "Keine Geräte gefunden", 1],
  ["Sender läuft, Anlage noch nicht geladen", { ...LAEUFT, zustand: "nicht_verbunden" }, "Wird eingelesen", 0, "verbunden"],
  ["Einlesen läuft: nicht als Fehler zeigen", { ...LAEUFT, zustand: "liest_ein" }, "Wird eingelesen", 0, "nicht_verbunden"],
]) {
  const s = await seite({ bridge: true, stand, zustand });
  const marke = zustand ? "" : stand.erreichbar ? "#am-lon-bus" : "#installation-und-wlan";
  pruefen(s.text().includes(wort) && s.wichtig().length === wichtig && !s.text().includes("Verbunden") && s.ziele().filter((z) => z.includes("fehlersuche")).join() === `${SEITE}fehlersuche${marke}` && s.ziele().includes("http://192.0.2.20/") === stand.erreichbar, fall, [s.text(), s.ziele()]);
}
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, sender: "fault" } });
  const tasten = s.karte().querySelectorAll("a").filter((k) => /es-taste|es-lonseite/.test(k.className));
  pruefen(tasten.length === 2 && new Set(tasten.map((k) => k.getAttribute("aria-label"))).size === 2 && tasten.every((k) => (k.getAttribute("aria-label") || "").includes(": ")), "Vorlesen: jeder Verweis nennt seine Bridge", tasten.map((k) => k.getAttribute("aria-label")));
}
{
  const gut = await seite({ bridge: true, fehler: true });
  const weg = await seite({ bridge: true, fehler: true, zustand: "nicht_verbunden" });
  pruefen(!weg.ziele().some((z) => z.startsWith("http://")) && weg.ziele().filter((z) => z.includes("fehlersuche")).length === 1, "Nicht erreichbar: kein Weg zur toten Seite", weg.ziele());
  const adresse = weg.karte().querySelectorAll("button").find((k) => k.textContent === "Adresse oder Passwort ändern");
  pruefen(adresse && !adresse.classList.contains("akzent"), "Nicht erreichbar: die neue Adresse lässt sich gleich eintragen", weg.text());
  pruefen(gut.text().includes("Verbunden") && weg.text().includes("Nicht erreichbar"), "Ohne Antwort: der Zustand der Steuerung gilt", weg.text());
}
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, sender: "password" } });
  pruefen(s.text().includes("Passwort abgelehnt") && s.ziele().includes(`${SEITE}fehlersuche#in-home-assistant`), "Passwort abgelehnt: nicht Strom und WLAN prüfen", s.ziele());
  const taste = s.karte().querySelectorAll("button").find((k) => k.textContent === "Adresse oder Passwort ändern");
  pruefen(taste && taste.dataset.feld === "lon|192.0.2.20" && !s.ziele().includes("http://192.0.2.20/"), "Passwort abgelehnt: die Taste öffnet das Fenster dafür", s.ziele());
  taste.ausloesen("click");
  await abwarten();
  const klappe = s.element.shadowRoot.querySelector(".es-portklappe");
  pruefen(klappe && !klappe.open, "Passwort abgelehnt: der Port der Bridge bleibt eingeklappt", klappe && klappe.open);
  const beschriftungen = s.element.shadowRoot.querySelectorAll(".es-fensterfeld").map((k) => k.querySelector(".es-name").textContent);
  pruefen(beschriftungen.includes("IP-Adresse der LON-Bridge"), "Passwort abgelehnt: das Fenster fragt nach der Bridge", beschriftungen);
  const vorher = s.karte().querySelectorAll("a")[0];
  s.element._lonAuffrischen();
  await abwarten();
  pruefen(s.abfragen() === 2 && s.karte().querySelectorAll("a")[0] === vorher, "Gleicher Stand: die Zeilen bleiben stehen, der Fokus auch", s.abfragen());
}
{
  const streifen = async (weitere) => (await seite({ bridge: true, zustand: "nicht_verbunden", ...weitere })).element.shadowRoot.querySelector(".es-streifen");
  const aus = await streifen({ stand: { ...LAEUFT, sender: "off" } });
  const an = await streifen({ stand: LAEUFT });
  const frueh = await streifen({ stand: { ...LAEUFT, sender: "off" }, zustand: "verbunden" });
  const gut = await streifen({ stand: LAEUFT, zustand: "verbunden" });
  pruefen(frueh && !frueh.hidden && gut.hidden, "Streifen: steht da, bevor die Werte ausbleiben", [frueh && frueh.textContent, gut && gut.textContent]);
  pruefen(aus.textContent === "Kessel: Sender ausgeschaltet" && !aus.hidden && an.hidden, "Streifen nennt denselben Grund wie die Karte", [aus.textContent, an.hidden]);
}
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, neu: "0.4.0" } });
  pruefen(s.ziele()[1] === `${SEITE}firmware/heatnexus-lon-0.4.0-firmware.bin` && s.text().includes("Firmware 0.4.0 verfügbar") && s.ziele().includes(`${SEITE}einstellungen#aktualisieren`), "Neue Firmware: Datei zum Herunterladen", s.ziele());
}
{
  const s = await seite({ bridge: true, stand: LAEUFT });
  s.element._es.wartetBis = Date.now() + 60000;
  s.element.disconnectedCallback();
  const danach = new klasse();
  danach._hass = s.element._hass;
  pruefen(danach._es && danach._es.lonStellen.size === 0, "Neuladen: die neue Seite zeichnet nur sich selbst", danach._es && danach._es.lonStellen.size);
  danach._es = null;
}
// --- Nachfragen, Fokus und mehrere Bridges ---------------------------------------------
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, sender: "listening" } });
  const zeit = [];
  s.element._zeitgeber = (ruf, ms) => zeit.push({ ruf, ms });
  const weiter = async (sender) => {
    s.antwort.bridges["192.0.2.20"] = { ...LAEUFT, sender };
    s.element._lonAuffrischen();
    await abwarten();
  };
  await weiter("listening");
  pruefen(zeit.length === 1 && zeit[0].ms === 30000, "Nachfragen: was sich ändert, fragt nach 30 s wieder", zeit.length);
  const bisher = s.abfragen();
  s.antwort.bridges["192.0.2.20"] = { ...LAEUFT, sender: null };
  zeit[0].ruf();
  await abwarten();
  pruefen(s.abfragen() === bisher + 1 && zeit.length === 2, "Nachfragen: eine halbe Antwort zählt nicht als Ruhe", zeit.length);
  await weiter("on");
  pruefen(zeit.length === 2, "Nachfragen: endet, sobald alles läuft", zeit.length);
  s.element._es.eintraege[0].steuerungen[0].adresse = "192.0.2.30";
  s.antwort.bridges = { "192.0.2.30": LAEUFT };
  const vorUmzug = s.abfragen();
  s.element._esNeuZeichnen();
  await abwarten();
  pruefen(s.abfragen() === vorUmzug + 1 && !s.text().includes("Nicht erreichbar"), "Neue Adresse: wird gleich gefragt", [s.abfragen() - vorUmzug, s.text()]);
}
{
  const s = await seite({ gewaehlt: true });
  const zeit = [];
  s.element._zeitgeber = (ruf) => zeit.push(ruf);
  s.element._lonAuffrischen();
  await abwarten();
  s.antwort.gefunden = ["heatnexus-lon-1a2b"];
  zeit[0]();
  await abwarten();
  pruefen(s.text().includes("heatnexus-lon-1a2b"), "Ohne Bridge: eine neu gefundene erscheint von selbst", s.text());
}
{
  const s = await seite({ bridge: true, stand: LAEUFT, zweite: { adresse: "192.0.2.21" } });
  const namen = () => s.karte().querySelectorAll(".es-name").map((k) => k.textContent);
  pruefen(namen().includes("Kessel (192.0.2.20)") && namen().includes("Kessel (192.0.2.21)"), "Gleiche Namen: die Adresse steht dabei", namen());
}
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, sender: "silent" }, zweite: { name: "Werkstatt", adresse: "192.0.2.21" } });
  s.antwort.bridges["192.0.2.21"] = { erreichbar: false };
  s.element._lonAuffrischen();
  await abwarten();
  pruefen(s.text().includes("Kein Empfang am LON-Bus") && s.text().includes("Nicht erreichbar"), "Zwei Bridges: jede mit ihrem Zustand", s.text());
  const fokus = () => (s.element.shadowRoot.activeElement || { dataset: {} }).dataset.feld;
  s.karte().querySelectorAll("a").find((k) => k.dataset.feld === "lon|192.0.2.21").focus();
  s.antwort.bridges["192.0.2.21"] = { ...LAEUFT, sender: "silent" };
  s.element._lonAuffrischen();
  await abwarten();
  pruefen(fokus() === "lon|192.0.2.21", "Zwei Bridges: der Fokus bleibt bei seiner", fokus());
  s.element._esNeuZeichnen();
  await abwarten();
  pruefen(fokus() === "lon|192.0.2.21", "Neuaufbau: der Fokus bleibt auf dem Verweis", fokus());
}
{
  // Nach dem Speichern liest die Seite die Angaben neu, ohne neu zu zeichnen.
  const s = await seite({ bridge: true, stand: LAEUFT });
  s.element._es.eintraege = structuredClone(s.element._es.eintraege);
  s.antwort.bridges["192.0.2.20"] = { ...LAEUFT, sender: "password" };
  s.element._lonAuffrischen();
  await abwarten();
  pruefen(s.text().includes("Passwort abgelehnt"), "Nach dem Speichern: die Karte folgt dem Zustand weiter", s.text());
}
{
  const s = await seite({ bridge: true, stand: { ...LAEUFT, sender: "listening" } });
  s.element._es.wartetBis = Date.now() + 60000;
  s.element.disconnectedCallback();
  const danach = new klasse();
  danach._hass = s.element._hass;
  pruefen(danach._es.lon.zeit === 0 && danach._es.lon.stand.bridges, "Seitenwechsel: der alte Stand bleibt zu sehen und wird neu geholt", danach._es.lon);
  danach._es = null;
}

console.log(JSON.stringify({ faelle }));
