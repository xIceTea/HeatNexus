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
const manifest = (ziel, pfad = `${ziel}-0.4.0-firmware.bin`) => ({
  version: "0.4.0",
  builds: [{ parts: [{ path: `${ziel}-0.4.0-bootloader.bin`, offset: 4096 }, { path: pfad, offset: 65536 }] }],
});
const ANLEITUNG = [`${SEITE}anleitung`, `${SEITE}anleitung#einstellungen-und-sicherung`];
const gibt = (inhalt) => ({ ok: true, status: 200, json: async () => inhalt });
const fehlt = { ok: false, status: 404 };
let gefragt = [];
let netz = () => fehlt;
globalThis.fetch = async (adresse) => {
  gefragt.push(adresse);
  return netz(adresse.slice(`${SEITE}firmware/manifest-`.length, -".json".length));
};

async function seite({ bridge = false, gewaehlt, sprache = "de" } = {}) {
  gefragt = [];
  const element = new klasse();
  const gesendet = [];
  const steuerung = { name: "Kessel", adresse: "192.0.2.20", port: 7654, zustand: "verbunden", kurz: {}, felder: [], lon_bridge: bridge };
  element._hass = {
    user: { is_admin: true },
    states: {},
    callWS: async (nachricht) => {
      gesendet.push(nachricht);
      return nachricht.type === "heatnexus/einstellungen" ? { eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: {}, alle: [], steuerungen: [steuerung] }] } : {};
    },
  };
  element._daten = { anlagen: [], sprache };
  if (gewaehlt !== undefined) element._anordnung = { einstellungen: { lon_bridge: gewaehlt } };
  element._einstellungenOeffnen();
  await abwarten();
  const baum = element.shadowRoot;
  return {
    element, gesendet,
    karte: () => baum.querySelector(".es-lon"),
    schalter: () => baum.querySelectorAll("[data-feld]").find((k) => k.dataset.feld === "lon_bridge"),
    ziele: () => baum.querySelector(".es-lon").querySelectorAll("a").map((k) => k.href),
  };
}

{
  const s = await seite();
  pruefen(s.karte() && s.schalter().getAttribute("aria-checked") === "false" && !s.ziele().length, "Ohne Bridge: nur die Zeile mit dem Schalter", s.ziele());
  pruefen(!gefragt.length, "Ausgeschaltet: keine Anfrage ins Internet", gefragt);
  s.schalter().ausloesen("click");
  await abwarten();
  const letzte = s.gesendet.at(-1);
  pruefen(letzte.type === "heatnexus/anordnung/einstellungen" && letzte.einstellungen.lon_bridge === true, "Einschalten wird gespeichert", letzte);
  pruefen(s.schalter().getAttribute("aria-checked") === "true" && gefragt.length === 2, "Einschalten: das Menü erscheint und fragt je Board einmal", gefragt);
  pruefen(s.karte().textContent.includes("Noch nicht veröffentlicht.") && s.ziele().join() === ANLEITUNG.join(), "Ohne Firmware: Hinweis statt Verweis", s.ziele());
  s.element._esNeuZeichnen();
  await abwarten();
  pruefen(gefragt.length === 2, "Neuaufbau: keine zweite Anfrage", gefragt);
}
{
  netz = (ziel) => gibt(manifest(ziel));
  const s = await seite({ gewaehlt: true });
  pruefen(
    s.ziele().join() === [...ANLEITUNG, SEITE, `${SEITE}firmware/bridge-0.4.0-firmware.bin`, `${SEITE}firmware/core2-0.4.0-firmware.bin`].join(),
    "Mit Firmware: Installationsseite und je Board eine Datei", s.ziele()
  );
  pruefen(s.karte().textContent.includes("Version 0.4.0"), "Mit Firmware: die Version steht wörtlich da", s.karte().textContent);
  const en = await seite({ gewaehlt: true, sprache: "en" });
  pruefen(en.ziele()[0] === `${SEITE}en/guide` && en.ziele()[1] === `${SEITE}en/guide#settings-and-backup` && en.ziele()[2] === `${SEITE}en/`, "Andere Sprachen: öffnen die englischen Seiten", en.ziele());
  netz = (ziel) => (ziel === "bridge" ? gibt(manifest(ziel)) : fehlt);
  const eins = await seite({ gewaehlt: true });
  pruefen(eins.ziele().length === 4 && /Core2.*Noch nicht veröffentlicht/s.test(eins.karte().textContent), "Nur ein Board: beim anderen steht der Hinweis", eins.ziele());
  netz = (ziel) => gibt(manifest(ziel, "https://example.org/fremd.bin"));
  const fremd = await seite({ gewaehlt: true });
  pruefen(fremd.ziele().length === 2, "Manifest mit fremder Adresse: kein Verweis", fremd.ziele());
}
{
  netz = () => {
    throw new TypeError("Failed to fetch");
  };
  const s = await seite({ bridge: true });
  pruefen(s.ziele()[0] === "http://192.0.2.20/", "Mit Bridge: das Menü ist offen und führt zu ihrer Seite", s.ziele());
  pruefen(s.karte().textContent.includes("Internetverbindung prüfen"), "Ohne Internet: eigener Hinweis", s.karte().textContent);
  netz = (ziel) => gibt(manifest(ziel));
  s.element._esNeuZeichnen();
  await abwarten();
  pruefen(s.karte().textContent.includes("Version 0.4.0"), "Internet wieder da: der nächste Neuaufbau fragt erneut", s.karte().textContent);
  const aus = await seite({ bridge: true, gewaehlt: false });
  pruefen(!aus.ziele().length && !gefragt.length, "Mit Bridge: lässt sich trotzdem ausschalten", aus.ziele());
}

console.log(JSON.stringify({ faelle }));
