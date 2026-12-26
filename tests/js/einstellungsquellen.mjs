/**
 * Seite „Einstellungen“, Bereich „Wärmequellen“: hinzufügen, ändern und entfernen.
 *
 * Aufruf: `node einstellungsquellen.mjs <panel.js>`. Home Assistant ist eine Attrappe; Zeitgeber laufen auf Zuruf.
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
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const abwarten = async () => {
  for (let i = 0; i < 40; i++) await Promise.resolve();
};

const WEG = "config/config_entries/subentries/flow";
const texte = {
  "step.quelle.data.name": "Name",
  "step.quelle.data.art": "Bauart",
  "step.quelle.data.quelle": "Entität",
  "step.regel.description": "Wann liefert die Quelle Wärme? {quelle} entscheidet.",
  "step.regel.data.zustaende": "Zustände, in denen die Quelle Wärme liefert",
  "step.regel.data.ein": "Einschaltwert",
  "step.regel.data.aus": "Ausschaltwert",
  "step.regel.data.pumpe": "Pumpe im Schaubild",
  "step.regel.data.saecke": "Säcke zählen",
  "step.regel.data_description.saecke": "Sackgrößen in kg, mit Semikolon getrennt.",
  "error.name_fehlt": "Die Quelle braucht einen Namen.",
  "error.saecke_ungueltig": "Sackgrößen sind Zahlen.",
  "error.bedingung_unvollstaendig": "Die Bedingung ist unvollständig.",
  "abort.zu_viele": "Im Schaubild ist kein Platz für weitere Wärmequellen. Entferne zuerst eine andere.",
  "abort.reconfigure_successful": "Die Wärmequelle wurde geändert.",
  "quellenart.options.ofen": "Ofen",
  "quellenart.options.solar": "Solaranlage",
};

const OFEN = { id: "s1", name: "Kachelofen", art: "Ofen", lieferung: "binary_sensor.ofen", buch: true };
const SOLAR = { id: "s2", name: "Dach", art: "Solaranlage", lieferung: null, buch: false };
const steuerung = (name, adresse, quellen, voll = false) => ({
  name, adresse, port: 80, zugang: null, modell: "InfoWIN Touch", software: null, zustand: "verbunden", quellen, quellen_voll: voll,
  kurz: { verbindung: adresse, abruf: "", werte: "", erweitert: 0 },
  felder: [{ kennung: "label", bereich: "verbindung", art: "text", name: "Name der Steuerung", wert: name, auswahl: null, grenzen: null, stand: null }],
});
const wahl = (name, select, mehr = {}) => ({ name, required: true, selector: { select }, ...mehr });
const entitaet = (name, wert = null) => ({ name, required: false, optional: true, selector: { entity: { multiple: false } }, description: { suggested_value: wert } });
const zahl = (name, wert, pflicht = false) => ({ name, required: pflicht, selector: { number: { mode: "box", step: "any" } }, description: { suggested_value: wert } });
const formular = (schritt, felder, mehr = {}) => ({ type: "form", flow_id: "f1", step_id: schritt, errors: {}, data_schema: felder, description_placeholders: {}, ...mehr });
const erster = (name = "", mehr = {}) =>
  formular("quelle", [
    { type: "string", name: "name", required: true, default: name },
    wahl("art", { options: ["solar", "heizstab", "kessel", "ofen"], translation_key: "quellenart", multiple: false }, { default: "ofen" }),
    entitaet("quelle", name ? "sensor.abgas" : null),
  ], mehr);
const schwelle = (aus = null, mehr = {}) =>
  formular("regel", [
    zahl("ein", aus === null ? null : 60, true),
    zahl("aus", aus),
    { type: "boolean", name: "pumpe", required: true, default: false },
    { name: "saecke", required: false, selector: { text: {} }, description: { suggested_value: aus === null ? null : "15" } },
  ], { description_placeholders: { quelle: "Abgas" }, ...mehr });
const zustaende = (optionen, gewaehlt = null) =>
  formular("regel", [
    { name: "zustaende", required: false, selector: { select: { options: optionen.map((wert) => ({ value: wert, label: wert })), multiple: true, custom_value: true } }, description: { suggested_value: gewaehlt } },
  ]);
const angelegt = { type: "create_entry", flow_id: "f1", title: "Ofen" };
const geaendert = { type: "abort", flow_id: "f1", reason: "reconfigure_successful" };
const abgelehnt = (status_code, body) => Promise.reject({ status_code, body });

async function seite(antworten, { steuerungen = [steuerung("Haus 1", "192.0.2.10", [OFEN, SOLAR])], stelle = 0, ansicht = "liste", ziel = { eintrag: "e1", stelle, bereich: "quellen" }, admin = true, loeschen = null } = {}) {
  const element = new klasse();
  const s = { element, rufe: [], befehle: [], gemeldet: [], zeit: [] };
  s.stand = {
    ablauf: { felder: {}, meldungen: {}, quellen: texte },
    eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: { oberflaeche: "", erweitert: 0 }, alle: [], steuerungen, weitere_moeglich: false }],
  };
  element._zeitgeber = (ruf) => s.zeit.push(ruf);
  element._zeitgeberLoesen = (kennung) => kennung && (s.zeit[kennung - 1] = null);
  element.addEventListener("hass-notification", (ereignis) => s.gemeldet.push(ereignis.detail.message));
  element._esAnsicht = () => ansicht;
  element._hass = {
    user: { is_admin: admin },
    states: { "binary_sensor.ofen": { entity_id: "binary_sensor.ofen", state: "on", attributes: {} }, "sensor.abgas": { entity_id: "sensor.abgas", state: "20", attributes: { friendly_name: "Abgas" } } },
    callWS: async (befehl) => {
      if (befehl.type === "heatnexus/einstellungen") return structuredClone(s.stand);
      if (befehl.type !== "config_entries/subentries/delete") return { folge: "sofort", anzahl: 0 };
      s.befehle.push(befehl);
      if (loeschen) throw loeschen;
      return null;
    },
    callApi: async (art, pfad, eingabe) => {
      s.rufe.push([art, pfad, structuredClone(eingabe)]);
      if (art === "DELETE") return {};
      const antwort = antworten.shift();
      return typeof antwort === "function" ? antwort() : structuredClone(antwort);
    },
  };
  element._daten = { anlagen: [] };
  element._einstellungenOeffnen(ziel);
  await abwarten();
  const baum = element.shadowRoot;
  const alle = (auswahl) => baum.querySelectorAll(auswahl);
  return Object.assign(s, {
    baum,
    bei: (kennung) => alle("[data-feld]").find((k) => k.dataset.feld === kennung),
    dialog: () => baum.querySelector(".dialog"),
    fehler: () => alle(".es-fehler").filter((k) => !k.hidden && k.textContent).map((k) => [k.id, k.textContent]),
    tippen: (name, wert) => {
      const feld = s.bei(`quelle|${name}`);
      feld.value = wert;
      feld.ausloesen("input");
    },
    klicken: async (kennung) => {
      s.bei(kennung).ausloesen("click");
      await abwarten();
    },
    druecken: async (text) => {
      const taste = alle("button").filter((k) => k.textContent === text).at(-1);
      if (!taste) throw new Error(`Taste fehlt: ${text}`);
      taste.ausloesen("click");
      await abwarten();
    },
    ablaufen: async () => {
      s.zeit.splice(0).forEach((ruf) => ruf && ruf());
      await abwarten();
    },
  });
}

// --- Bereich ---------------------------------------------------------------------
{
  const s = await seite([]);
  const text = s.baum.querySelector(".es-karte").textContent;
  pruefen(text.includes("Kachelofen") && text.includes("Ofen · liefert gerade Wärme"), "Zeile: Name, Bauart und Stand", text);
  pruefen(text.includes("Solaranlage") && !text.includes("Solaranlage ·"), "Zeile: ohne Entität kein Stand", text);
  s.element._es = null;
  const liste = await seite([], { ziel: null, steuerungen: [steuerung("Haus 1", "192.0.2.10", [OFEN, SOLAR])] });
  pruefen(liste.bei("e1|0|quellen").textContent.includes("2"), "Liste: nennt die Anzahl", liste.baum.textContent);
  const leer = await seite([], { ziel: null, steuerungen: [steuerung("Haus 1", "192.0.2.10", [])] });
  pruefen(leer.bei("e1|0|quellen").textContent.includes("keine"), "Liste: ohne Quelle steht „keine“", leer.baum.textContent);
  const ganz = await seite([], { ziel: null, ansicht: "seite" });
  pruefen(ganz.bei("quelle-neu|e1|192.0.2.10") && ganz.bei("quelle-aendern|s1"), "Eine Seite: derselbe Bereich", ganz.baum.textContent);
  const voll = await seite([], { steuerungen: [steuerung("Haus 1", "192.0.2.10", [OFEN], true)] });
  pruefen(!voll.bei("quelle-neu|e1|192.0.2.10") && voll.baum.textContent.includes(texte["abort.zu_viele"]), "Höchstzahl: der Grund steht statt der Taste", voll.baum.textContent);
  const fremd = await seite([], { admin: false });
  pruefen(!fremd.bei("quelle-neu|e1|192.0.2.10") && fremd.rufe.length === 0, "Rechte: ohne Administrator kein Bereich", fremd.rufe);
}

// --- Hinzufügen ---------------------------------------------------------------------
{
  const s = await seite(
    [
      formular("user", [], { errors: null }),
      erster(),
      erster("", { errors: { name: "name_fehlt" } }),
      schwelle(),
      () => abgelehnt(400, { errors: { ein: "required key not provided" } }),
      schwelle(null, { errors: { saecke: "saecke_ungueltig" } }),
      angelegt,
    ],
    { steuerungen: [steuerung("Haus 1", "192.0.2.10", []), steuerung("Haus 2", "192.0.2.11", [])], stelle: 1 }
  );
  const name = s.element._esZugriff("e1", "192.0.2.10", s.stand.eintraege[0].steuerungen[0].felder[0]);
  name.setzen("Nebengebäude");
  await s.klicken("quelle-neu|e1|192.0.2.11");
  pruefen(gleich(s.rufe, [["POST", WEG, { handler: ["e1", "waermequelle"] }], ["POST", `${WEG}/f1`, { host: "192.0.2.11" }]]), "Hinzufügen: die Steuerung steht durch den Ort fest", s.rufe);
  pruefen(s.dialog().textContent.includes("Bauart") && s.bei("quelle|art").value === "ofen" && s.bei("quelle|art").textContent.includes("Solaranlage"), "Hinzufügen: Felder, Vorgabe und Auswahl vom Server", s.dialog().textContent);
  s.tippen("quelle", "sensor.abgas");
  await s.druecken("Weiter");
  pruefen(gleich(s.fehler(), [["es-fensterfehler-name", texte["error.name_fehlt"]]]) && s.bei("quelle|quelle").value === "sensor.abgas", "Fehler: steht am Feld, die Eingaben bleiben", s.fehler());
  s.tippen("name", " Ofen ");
  await s.druecken("Weiter");
  pruefen(gleich(s.rufe.at(-1)[2], { name: " Ofen ", art: "ofen", quelle: "sensor.abgas" }) && s.dialog().textContent.includes("Abgas entscheidet."), "Hinzufügen: der zweite Schritt nennt die Entität", s.dialog().textContent);
  await s.druecken("Hinzufügen");
  pruefen(gleich(s.rufe.at(-1)[2], { pumpe: false }) && gleich(s.fehler(), [["es-fensterfehler-ein", "Dieses Feld ist nötig."]]), "Fehler: ein leeres Pflichtfeld nennt Home Assistant", s.fehler());
  s.tippen("ein", "60");
  s.tippen("saecke", "viele");
  await s.druecken("Hinzufügen");
  pruefen(gleich(s.fehler(), [["es-fensterfehler-saecke", texte["error.saecke_ungueltig"]]]) && s.bei("quelle|ein").value === "60", "Fehler: im letzten Schritt bleiben die Eingaben", s.fehler());
  s.tippen("saecke", "15");
  await s.druecken("Hinzufügen");
  pruefen(!s.dialog() && gleich(s.rufe.at(-1)[2], { ein: 60, pumpe: false, saecke: "15" }) && s.gemeldet.at(-1) === "Die Wärmequelle ist hinzugefügt.", "Hinzufügen: über alle Schritte angelegt", s.rufe.at(-1));
  pruefen(!s.rufe.some(([art]) => art === "DELETE"), "Hinzufügen: ein fertiger Ablauf wird nicht abgebrochen", s.rufe);
  s.stand.eintraege[0].steuerungen[1].quellen = [OFEN];
  await s.ablaufen();
  const offen = [...s.element._es.entwurf.values()];
  pruefen(offen.length === 1 && offen[0].wert === "Nebengebäude" && s.bei("quelle-aendern|s1"), "Neu geladen: offene Änderungen bleiben, die Quelle steht da", offen);
  s.element._es = null;
}

// --- Ändern ----------------------------------------------------------------------------
{
  const s = await seite([erster("Kachelofen"), schwelle(40), geaendert]);
  await s.klicken("quelle-aendern|s1");
  pruefen(gleich(s.rufe[0][2], { handler: ["e1", "waermequelle"], subentry_id: "s1" }) && s.bei("quelle|name").value === "Kachelofen", "Ändern: beginnt mit dem gespeicherten Stand", s.rufe);
  await s.druecken("Weiter");
  s.tippen("aus", "");
  s.tippen("saecke", "");
  s.bei("quelle|pumpe").ausloesen("click");
  await s.druecken("Speichern");
  pruefen(gleich(s.rufe.at(-1)[2], { ein: 60, pumpe: true }) && s.gemeldet.at(-1) === texte["abort.reconfigure_successful"], "Ändern: ein geleertes Feld bleibt leer", s.rufe.at(-1));
  s.element._es = null;

  const u = await seite([erster("Kachelofen"), schwelle(40), () => abgelehnt(400, { errors: { aus: "expected float" } })]);
  await u.klicken("quelle-aendern|s1");
  await u.druecken("Weiter");
  u.bei("quelle|aus").validity = { badInput: true };
  u.tippen("aus", "");
  await u.druecken("Speichern");
  pruefen(u.rufe.at(-1)[2].aus === "" && gleich(u.fehler(), [["es-fensterfehler-aus", "Dieser Wert passt nicht in das Feld."]]), "Ändern: eine unlesbare Zahl löscht den Wert nicht", u.rufe.at(-1));
  u.element._es = null;

  const z = await seite([erster("Dach"), zustaende(["aktiv"], ["aktiv"]), geaendert]);
  await z.klicken("quelle-aendern|s2");
  await z.druecken("Weiter");
  z.baum.querySelector(".es-eigener").querySelector("input").value = "";
  const haken = z.bei("quelle|zustaende|aktiv");
  haken.checked = false;
  haken.ausloesen("change");
  await z.druecken("Speichern");
  pruefen(gleich(z.rufe.at(-1)[2], { zustaende: [] }), "Zustände: abgewählt heißt leer", z.rufe.at(-1));
  z.element._es = null;

  const e = await seite([erster("Dach"), zustaende([]), geaendert]);
  await e.klicken("quelle-aendern|s2");
  await e.druecken("Weiter");
  const eigener = e.baum.querySelector(".es-eigener").querySelector("input");
  eigener.value = "läuft";
  await e.druecken("Übernehmen");
  eigener.value = "heizt";
  await e.druecken("Speichern");
  pruefen(gleich(e.rufe.at(-1)[2], { zustaende: ["läuft", "heizt"] }), "Zustände: eigene gehen mit, auch ohne „Übernehmen“", e.rufe.at(-1));
  e.element._es = null;
}

// --- Abbrechen und Neustart ----------------------------------------------------------------
{
  const s = await seite([erster("Kachelofen")]);
  await s.klicken("quelle-aendern|s1");
  await s.druecken("Abbrechen");
  pruefen(!s.dialog() && gleich(s.rufe.at(-1).slice(0, 2), ["DELETE", `${WEG}/f1`]), "Abbruch: beendet den Ablauf", s.rufe);

  const n = await seite([erster("Kachelofen"), schwelle(40), () => abgelehnt(404), erster("Kachelofen"), schwelle(40), geaendert]);
  await n.klicken("quelle-aendern|s1");
  await n.druecken("Weiter");
  await n.druecken("Speichern");
  const wege = n.rufe.map(([, weg]) => weg);
  pruefen(!n.dialog() && gleich(wege.slice(3), [WEG, `${WEG}/f1`, `${WEG}/f1`]) && gleich(n.rufe[4][2], n.rufe[1][2]), "Neustart: der Ablauf läuft mit den Eingaben weiter", n.rufe);
  n.element._es = null;

  const u = await seite([formular("user", []), erster(), schwelle(), () => abgelehnt(502), () => abgelehnt(404)]);
  await u.klicken("quelle-neu|e1|192.0.2.10");
  await u.druecken("Weiter");
  await u.druecken("Hinzufügen");
  const vorher = u.rufe.length;
  await u.druecken("Hinzufügen");
  pruefen(!u.dialog() && u.rufe.length === vorher + 1 && u.gemeldet.at(-1).startsWith("Die Verbindung war unterbrochen."), "Antwort bleibt aus: legt die Quelle kein zweites Mal an", u.rufe);
  u.element._es = null;

  const r = await seite([erster("Dach"), schwelle(40), () => abgelehnt(404), erster("Dach"), erster("Dach", { errors: { quelle: "quelle_fehlt" } }), schwelle(40), geaendert]);
  await r.klicken("quelle-aendern|s2");
  await r.druecken("Weiter");
  await r.druecken("Speichern");
  pruefen(r.bei("quelle|art") && r.fehler().length === 1 && r.fehler()[0][0] === "es-fensterfehler-quelle", "Neustart: lehnt Home Assistant einen früheren Schritt ab, steht er wieder da", r.fehler());
  await r.druecken("Weiter");
  await r.druecken("Speichern");
  pruefen(!r.dialog(), "Neustart: danach geht es normal weiter", r.rufe);
  r.element._es = null;

  const v = await seite([{ type: "abort", flow_id: "f1", reason: "zu_viele" }]);
  await v.klicken("quelle-neu|e1|192.0.2.10");
  pruefen(!v.dialog() && v.gemeldet.at(-1) === texte["abort.zu_viele"], "Höchstzahl: lehnt Home Assistant ab, sagt es die Seite", v.gemeldet);
}

// --- Entfernen ----------------------------------------------------------------------------
{
  const s = await seite([]);
  await s.klicken("quelle-entfernen|s1");
  const frage = s.dialog().textContent;
  pruefen(frage.includes("Kachelofen entfernen?") && frage.includes("gezählte Säcke") && frage.includes("nicht rückgängig"), "Entfernen: die Rückfrage nennt, was mitgeht", frage);
  await s.druecken("Abbrechen");
  pruefen(s.befehle.length === 0, "Entfernen: Abbrechen entfernt nichts", s.befehle);
  await s.klicken("quelle-entfernen|s2");
  pruefen(!s.dialog().textContent.includes("Säcke"), "Entfernen: Säcke nennt nur eine Quelle mit Brennstoffbuch", s.dialog().textContent);
  await s.druecken("Wärmequelle entfernen");
  pruefen(gleich(s.befehle, [{ type: "config_entries/subentries/delete", entry_id: "e1", subentry_id: "s2" }]) && s.element._es.wartetBis > 0, "Entfernen: löscht den Untereintrag und wartet auf das Neuladen", s.befehle);
  s.element._es = null;

  const f = await seite([], { loeschen: { code: "not_found" } });
  await f.klicken("quelle-entfernen|s1");
  await f.druecken("Wärmequelle entfernen");
  pruefen(!f.dialog() && !f.element._es.wartetBis && f.gemeldet.at(-1) === "Die Wärmequelle konnte nicht entfernt werden.", "Entfernen: ein Fehler wird gemeldet", f.gemeldet);
}

console.log(JSON.stringify({ faelle }));
