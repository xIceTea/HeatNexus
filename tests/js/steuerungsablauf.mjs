/**
 * Seite „Einstellungen“: Adresse ändern, Steuerung hinzufügen und entfernen über die Abläufe von Home Assistant.
 *
 * Aufruf: `node steuerungsablauf.mjs <panel.js>`. Home Assistant ist eine Attrappe; Zeitgeber laufen auf Zuruf.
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
  for (let i = 0; i < 40; i++) await Promise.resolve();
};

const GEHEIM = "streng-geheim";
const EINTRAG = "config/config_entries/flow";
const OPTIONEN = "config/config_entries/options/flow";
const ablauf = {
  felder: { label: "Name der Steuerung", host: "IP-Adresse der Steuerung", port: "Port", username: "Benutzername" },
  meldungen: {
    cannot_connect: "Keine Antwort von {adresse}.",
    andere_steuerung: "Unter dieser Adresse antwortet eine andere Steuerung",
    invalid_auth: "Anmeldung abgelehnt – bitte Passwort prüfen",
    ungueltiger_port: "Der Port muss zwischen 1 und 65535 liegen.",
    unveraendert: "Adresse, Port und Zugang sind unverändert.",
    letzte_steuerung: "Die letzte Steuerung lässt sich nicht entfernen.",
    steuerung_hinzugefuegt: "Die Steuerung ist hinzugefügt.",
    steuerung_entfernt: "Die Steuerung ist entfernt.",
    unknown: "Unerwarteter Fehler.",
  },
};

const steuerung = (name, adresse) => ({
  name, adresse, port: 80, zugang: null, modell: "InfoWIN Touch", software: null, zustand: "verbunden",
  kurz: { verbindung: adresse, abruf: "", werte: "", erweitert: 0 },
  felder: [{ kennung: "label", bereich: "verbindung", art: "text", name: "Name der Steuerung", wert: name, auswahl: null, grenzen: null, stand: null }],
});
const daten = (steuerungen, mehr = {}) => ({
  ablauf,
  eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: { oberflaeche: "", erweitert: 0 }, alle: [], steuerungen, weitere_moeglich: true, ...mehr }],
});
const formular = (schritt, mehr = {}) => ({ type: "form", flow_id: "f1", step_id: schritt, errors: {}, description_placeholders: {}, ...mehr });
/** Das Formular nach einer abgelehnten Anmeldung; es fragt zusätzlich nach dem Benutzernamen. */
const ohneAnmeldung = (schritt) => formular(schritt, { errors: { base: "invalid_auth" }, data_schema: [{ name: "host" }, { name: "username", default: "USER" }, { name: "password" }] });
const abschluss = (reason) => ({ type: "abort", flow_id: "f1", reason });
const abgelehnt = (status_code, body) => Promise.reject({ error: `Response error: ${status_code}`, status_code, body });

/** `antworten` beantwortet die Aufrufe der Reihe nach; ein DELETE zählt nicht mit. */
async function seite(antworten, { steuerungen = [steuerung("Haus 1", "192.0.2.10"), steuerung("Haus 2", "192.0.2.11")], ziel = { eintrag: "e1", stelle: 1, bereich: "verbindung" }, admin = true, mehr = {} } = {}) {
  const element = new klasse();
  const s = { element, rufe: [], gemeldet: [], zeit: [], stand: daten(steuerungen, mehr) };
  element._zeitgeber = (ruf) => s.zeit.push(ruf);
  element._zeitgeberLoesen = (kennung) => kennung && (s.zeit[kennung - 1] = null);
  element.addEventListener("hass-notification", (ereignis) => s.gemeldet.push(ereignis.detail.message));
  element._hass = {
    user: { is_admin: admin },
    states: {},
    callWS: async ({ type }) => (type === "heatnexus/einstellungen" ? structuredClone(s.stand) : { folge: "sofort", anzahl: 0 }),
    callApi: async (art, pfad, eingabe) => {
      s.rufe.push([art, pfad, structuredClone(eingabe)]);
      if (art === "DELETE") return { message: "Flow aborted" };
      const antwort = antworten.shift();
      return typeof antwort === "function" ? antwort() : antwort;
    },
  };
  element._daten = { anlagen: [] };
  element._einstellungenOeffnen(ziel);
  await abwarten();
  const baum = element.shadowRoot;
  return Object.assign(s, {
    baum,
    bei: (kennung) => baum.querySelectorAll("[data-feld]").find((k) => k.dataset.feld === kennung),
    feld: (name) => baum.querySelectorAll(".es-eingabe").find((k) => k.id === `es-fenster-${name}`),
    fehler: () => baum.querySelectorAll(".es-fehler").filter((k) => !k.hidden && k.textContent).map((k) => [k.id, k.textContent]),
    dialog: () => baum.querySelector(".dialog"),
    druecken: async (text) => {
      const taste = baum.querySelectorAll("button").filter((k) => k.textContent === text).at(-1);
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

// --- Adresse ändern -------------------------------------------------------------
{
  const s = await seite([
    formular("reconfigure"),
    formular("reconfigure", { errors: { base: "cannot_connect" }, description_placeholders: { adresse: "192.0.2.20" } }),
    formular("reconfigure", { errors: { base: "andere_steuerung" } }),
    formular("reconfigure", { errors: { base: "invalid_auth" } }),
    () => abgelehnt(400, { errors: { base: ["Value 0.0 is too small for dictionary value @ data['anschluss']['port']"] } }),
    abschluss("reconfigure_successful"),
  ]);
  const name = s.bei("e1|192.0.2.11|label");
  name.value = "Nebengebäude";
  name.ausloesen("input");
  await s.druecken("Adresse oder Passwort ändern");
  pruefen(s.rufe.length === 0 && s.feld("host").value === "192.0.2.11" && s.feld("port").value === "80" && !s.feld("username"), "Adresse: vorbelegt mit dem Stand, ohne einen Ablauf zu beginnen", s.rufe);
  const klappe = s.dialog().querySelector(".es-portklappe");
  pruefen(klappe && !klappe.open && klappe.textContent.includes("Anderer Port"), "Port: bei 80 eingeklappt", klappe && klappe.open);
  const passwort = s.feld("password");
  pruefen(passwort.type === "password" && passwort.value === "", "Passwort: verdeckt und nie vorbelegt", passwort.value);
  s.feld("host").value = " 192.0.2.20 ";
  await s.druecken("Prüfen und speichern");
  pruefen(JSON.stringify(s.rufe[0]) === JSON.stringify(["POST", EINTRAG, { handler: "heatnexus", entry_id: "e1" }]), "Adresse: beginnt „Neu konfigurieren“ am Eintrag", s.rufe[0]);
  pruefen(
    JSON.stringify(s.rufe[1]) === JSON.stringify(["POST", `${EINTRAG}/f1`, { anlage: "192.0.2.11", host: "192.0.2.20", anschluss: { port: 80 } }]),
    "Passwort: ein leeres Feld wird nicht mitgeschickt", s.rufe[1]
  );
  pruefen(JSON.stringify(s.fehler()) === '[["es-fensterfehler-host","Keine Antwort von 192.0.2.20."]]' && s.feld("host").getAttribute("aria-invalid") === "true", "Falsche Adresse: der Fehler steht am Feld", s.fehler());
  await s.druecken("Prüfen und speichern");
  pruefen(s.rufe.length === 3 && s.fehler()[0][1] === ablauf.meldungen.andere_steuerung, "Fremde Steuerung: abgelehnt, derselbe Ablauf läuft weiter", s.rufe);
  passwort.value = GEHEIM;
  await s.druecken("Prüfen und speichern");
  pruefen(s.rufe.at(-1)[2].password === GEHEIM && s.fehler()[0][0] === "es-fensterfehler-password", "Anderes Passwort: geht mit, die Ablehnung steht am Passwort", s.fehler());
  s.feld("port").value = "";
  await s.druecken("Prüfen und speichern");
  pruefen(s.fehler()[0][0] === "es-fensterfehler-port" && s.fehler()[0][1] === ablauf.meldungen.ungueltiger_port, "Port: eine Ablehnung des Formulars steht am Port", s.fehler());
  pruefen(klappe.open, "Port: die Ablehnung klappt ihn auf", klappe.open);
  s.feld("port").value = "80";
  await s.druecken("Prüfen und speichern");
  pruefen(!s.dialog() && passwort.value === "" && !JSON.stringify(s.gemeldet).includes(GEHEIM), "Passwort: nach dem Abschluss verworfen", passwort.value);
  pruefen(!s.rufe.some(([art]) => art === "DELETE") && s.baum.textContent.includes("HeatNexus liest die Anlage neu ein."), "Adresse: die Seite wartet auf den Eintrag", s.baum.textContent);
  s.stand = daten([steuerung("Haus 1", "192.0.2.10"), steuerung("Haus 2", "192.0.2.20")]);
  await s.ablaufen();
  const offen = [...s.element._es.entwurf.values()];
  pruefen(offen.length === 1 && offen[0].adresse === "192.0.2.20" && offen[0].wert === "Nebengebäude" && s.bei("e1|192.0.2.20|label").value === "Nebengebäude", "Adresse: offene Änderungen ziehen mit um", offen);
  s.element._es = null;
}

// --- Abbrechen -------------------------------------------------------------------
{
  const s = await seite([formular("reconfigure"), formular("reconfigure", { errors: { base: "cannot_connect" } })]);
  await s.druecken("Adresse oder Passwort ändern");
  await s.druecken("Abbrechen");
  pruefen(s.rufe.length === 0, "Abbruch: ohne begonnenen Ablauf kein Aufruf", s.rufe);
  const ausloeser = s.baum.querySelectorAll("button").filter((k) => k.textContent === "Adresse oder Passwort ändern").at(-1);
  ausloeser.focus();
  await s.druecken("Adresse oder Passwort ändern");
  await s.druecken("Abbrechen");
  pruefen(s.baum.activeElement === ausloeser, "Abbruch: der Tastaturfokus kehrt zur Taste zurück", null);
  await s.druecken("Adresse oder Passwort ändern");
  await s.druecken("Prüfen und speichern");
  await s.druecken("Abbrechen");
  pruefen(JSON.stringify(s.rufe.at(-1).slice(0, 2)) === JSON.stringify(["DELETE", `${EINTRAG}/f1`]) && s.rufe.length === 3, "Abbruch: beendet den begonnenen Ablauf", s.rufe);

  // Geschlossen, während Home Assistant noch antwortet.
  let antworten = null;
  const w = await seite([() => new Promise((fertig) => (antworten = fertig))]);
  await w.druecken("Adresse oder Passwort ändern");
  await w.druecken("Prüfen und speichern");
  await w.druecken("Abbrechen");
  antworten(formular("reconfigure"));
  await abwarten();
  pruefen(w.rufe.length === 2 && w.rufe[1][0] === "DELETE", "Abbruch: ein Ablauf, der erst danach beginnt, endet sofort", w.rufe);

  const spaet = await seite([formular("reconfigure"), () => new Promise((fertig) => (antworten = fertig))]);
  await spaet.druecken("Adresse oder Passwort ändern");
  await spaet.druecken("Prüfen und speichern");
  await spaet.druecken("Abbrechen");
  antworten(abschluss("reconfigure_successful"));
  await abwarten();
  pruefen(spaet.gemeldet.join() === "Einstellungen gespeichert.", "Abbruch: war schon gespeichert, sagt es die Seite", spaet.gemeldet);
}

// --- Unverändert und Neustart von Home Assistant ------------------------------------
{
  const s = await seite([formular("reconfigure"), abschluss("unveraendert"), formular("reconfigure"), formular("reconfigure", { errors: { base: "cannot_connect" } }), () => abgelehnt(404, {}), { ...formular("reconfigure"), flow_id: "f2" }, abschluss("reconfigure_successful")]);
  await s.druecken("Adresse oder Passwort ändern");
  await s.druecken("Prüfen und speichern");
  pruefen(s.dialog().textContent.includes(ablauf.meldungen.unveraendert), "Unverändert: das Fenster bleibt offen und sagt es", s.dialog().textContent);
  await s.druecken("Prüfen und speichern");
  await s.druecken("Prüfen und speichern");
  pruefen(!s.dialog() && s.rufe.at(-1)[1] === `${EINTRAG}/f2`, "Neustart: ein vergessener Ablauf beginnt neu", s.rufe);
}

// --- Antwort ausgeblieben, Ablauf danach unbekannt -----------------------------------
{
  const s = await seite([{ type: "menu", flow_id: "f1" }, formular("steuerung_neu"), () => abgelehnt(504, {}), () => abgelehnt(404, {})], { ziel: null });
  await s.druecken("Steuerung hinzufügen");
  s.feld("label").value = "Haus 3";
  s.feld("host").value = "192.0.2.12";
  s.feld("password").value = GEHEIM;
  await s.druecken("Prüfen und hinzufügen");
  pruefen(s.dialog(), "Ausgeblieben: das Fenster bleibt offen", s.gemeldet);
  await s.druecken("Prüfen und hinzufügen");
  pruefen(!s.dialog() && s.gemeldet.join() === "Die Verbindung war unterbrochen. Prüfe die Steuerung in der Liste.", "Ausgeblieben: die Seite verweist auf die Liste", s.gemeldet);
}

// --- Steuerung hinzufügen --------------------------------------------------------
for (const [fall, steuerungen] of [["einer", [steuerung("Haus 1", "192.0.2.10")]], ["zwei", undefined]]) {
  const s = await seite([{ type: "menu", flow_id: "f1" }, formular("steuerung_neu"), abschluss("steuerung_hinzugefuegt")], { ...(steuerungen ? { steuerungen } : {}), ziel: null });
  const zeilen = s.baum.querySelectorAll(".es-tun");
  pruefen(zeilen.length === 1 && zeilen[0].parentElement.children[0].textContent.includes(steuerungen ? "Verbindung" : "Haus 1"), `Hinzufügen: steht bei ${fall} Steuerung(en) in deren Karte`, zeilen.length);
  await s.druecken("Steuerung hinzufügen");
  s.feld("label").value = "Haus 3";
  s.feld("host").value = "192.0.2.12";
  s.feld("password").value = GEHEIM;
  await s.druecken("Prüfen und hinzufügen");
  const erwartet = [
    ["POST", OPTIONEN, { handler: "e1" }],
    ["POST", `${OPTIONEN}/f1`, { next_step_id: "steuerung_neu" }],
    ["POST", `${OPTIONEN}/f1`, { label: "Haus 3", host: "192.0.2.12", password: GEHEIM, anschluss: { port: 80 } }],
  ];
  pruefen(JSON.stringify(s.rufe) === JSON.stringify(erwartet), `Hinzufügen: geht über die Optionen, mit Namen (${fall})`, s.rufe);
  pruefen(!s.dialog() && s.gemeldet.join() === ablauf.meldungen.steuerung_hinzugefuegt && s.element._neuesLaedt, `Hinzufügen: danach fragt das Panel nach (${fall})`, s.gemeldet);
}
{
  const s = await seite([], { ziel: null, mehr: { weitere_moeglich: false } });
  pruefen(!s.baum.querySelector(".es-tun"), "Hinzufügen: fehlt, wenn keine weitere passt", null);
}

// --- Benutzername erst nach einer abgelehnten Anmeldung ----------------------------
{
  const s = await seite(
    [{ type: "menu", flow_id: "f1" }, formular("steuerung_neu"), ohneAnmeldung("steuerung_neu"), () => abgelehnt(404, {}), { type: "menu", flow_id: "f2" }, { ...formular("steuerung_neu"), flow_id: "f2" }, { ...ohneAnmeldung("steuerung_neu"), flow_id: "f2" }, abschluss("steuerung_hinzugefuegt")],
    { ziel: null }
  );
  await s.druecken("Steuerung hinzufügen");
  pruefen(!s.feld("username") && !s.dialog().textContent.includes("Ab Werk"), "Benutzername: das Fenster fragt zuerst nur nach dem Passwort", s.dialog().textContent);
  s.feld("host").value = "192.0.2.12";
  s.feld("password").value = GEHEIM;
  await s.druecken("Prüfen und hinzufügen");
  const name = s.feld("username");
  pruefen(name && name.value === "USER" && s.fehler()[0][0] === "es-fensterfehler-password", "Benutzername: das Feld erscheint mit der Meldung am Passwort", s.fehler());
  name.value = " Keller ";
  await s.druecken("Prüfen und hinzufügen");
  const mitName = s.rufe.filter(([, , eingabe]) => eingabe && "username" in eingabe);
  pruefen(mitName.length === 1 && mitName[0][2].username === "Keller", "Benutzername: ein eigener Name geht nur an ein Formular, das danach fragt", s.rufe);
  pruefen(s.feld("username") === name && name.value === " Keller ", "Benutzername: der eigene Name bleibt nach einem Neustart stehen", name.value);
  await s.druecken("Prüfen und hinzufügen");
  pruefen(!s.dialog() && s.rufe.at(-1)[2].username === "Keller", "Benutzername: der eigene Name wird angenommen", s.rufe.at(-1));

  const eigener = await seite([], { steuerungen: [{ ...steuerung("Haus 1", "192.0.2.10"), zugang: "Keller" }], ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" } });
  const ab_werk = await seite([], { steuerungen: [steuerung("Haus 1", "192.0.2.10")], ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" } });
  pruefen(eigener.baum.textContent.includes("Port 80 · Keller") && !ab_werk.baum.textContent.includes("Port 80 ·"), "Benutzername: die Seite nennt nur einen eigenen", ab_werk.baum.textContent);
}

// --- Steuerung entfernen ----------------------------------------------------------
{
  const folgen = { geraete: "7", automatiken: "Heizkreis EG", quellen: "–" };
  const anfang = () => [{ type: "menu", flow_id: "f1" }, formular("steuerung_entfernen"), formular("steuerung_entfernen_automatik", { description_placeholders: folgen })];
  const s = await seite([...anfang(), ...anfang(), abschluss("steuerung_entfernt")]);
  await s.druecken("Steuerung entfernen");
  const text = s.dialog().textContent;
  pruefen(["Haus 2 entfernen?", "Geräte, Entitäten und Automatik", "Heizkreis EG", "7"].every((t) => text.includes(t)) && !text.includes("Wärmequellen"), "Entfernen: die Rückfrage nennt, was mitgeht", text);
  await s.druecken("Abbrechen");
  pruefen(s.rufe.at(-1)[0] === "DELETE" && !s.rufe.some(([, , eingabe]) => eingabe && eingabe.verstanden), "Entfernen: Abbrechen entfernt nichts", s.rufe);
  await s.druecken("Steuerung entfernen");
  await s.baum.querySelector(".dialog").querySelectorAll("button").at(-1).ausloesen("click");
  await abwarten();
  pruefen(JSON.stringify(s.rufe.at(-1)) === JSON.stringify(["POST", `${OPTIONEN}/f1`, { verstanden: true }]) && s.rufe.at(-2)[2].host === "192.0.2.11", "Entfernen: erst die Zustimmung entfernt", s.rufe);
  pruefen(s.element._es.ziel === null && s.gemeldet.join() === ablauf.meldungen.steuerung_entfernt, "Entfernen: danach steht die Liste da", s.gemeldet);

  const eine = await seite([], { steuerungen: [steuerung("Haus 1", "192.0.2.10")], ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" } });
  pruefen(!eine.baum.textContent.includes("Steuerung entfernen") && eine.baum.textContent.includes("Adresse oder Passwort ändern"), "Letzte Steuerung: keine Zeile zum Entfernen", eine.baum.textContent);
  const inzwischen = await seite([abschluss("letzte_steuerung")]);
  await inzwischen.druecken("Steuerung entfernen");
  pruefen(!inzwischen.dialog() && inzwischen.gemeldet.join() === ablauf.meldungen.letzte_steuerung, "Letzte Steuerung: lehnt Home Assistant ab, sagt es die Seite", inzwischen.gemeldet);
}

// --- Rückfrage zum Entfernen: Automatik und Neustart ---------------------------------
{
  const frage = (automatiken) => [{ type: "menu", flow_id: "f1" }, formular("steuerung_entfernen"), formular("x", { description_placeholders: { geraete: "7", automatiken, quellen: "–" } })];
  const mit = await seite(frage("Heizkreis EG"));
  await mit.druecken("Steuerung entfernen");
  const ohne = await seite(frage("–"));
  await ohne.druecken("Steuerung entfernen");
  const satz = "Vorher nimmt die Automatik ihre Eingriffe an der Heizung zurück.";
  pruefen(mit.dialog().textContent.includes(satz) && !ohne.dialog().textContent.includes(satz), "Entfernen: nennt die Rücknahme an der Heizung nur mit Automatik", mit.dialog().textContent);

  const s = await seite([...frage("–"), () => abgelehnt(404, {})]);
  await s.druecken("Steuerung entfernen");
  const vorher = s.rufe.length;
  s.dialog().querySelectorAll("button").at(-1).ausloesen("click");
  await abwarten();
  pruefen(s.rufe.length === vorher + 1 && !s.dialog() && s.gemeldet.join().startsWith("Die Rückfrage ist abgelaufen"), "Entfernen: nach einem Neustart wird nichts entfernt, und die Seite sagt es", [s.gemeldet, s.rufe.slice(vorher)]);
}

// --- Offene Änderungen bleiben an ihrer Steuerung --------------------------------------
{
  const folgen = { geraete: "3", automatiken: "–", quellen: "–" };
  const s = await seite(
    [formular("reconfigure"), abschluss("reconfigure_successful"), { type: "menu", flow_id: "f1" }, formular("steuerung_entfernen"), formular("steuerung_entfernen_bestaetigen", { description_placeholders: folgen }), abschluss("steuerung_entfernt")],
    { ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" } }
  );
  const aendern = (adresse, wert) => {
    const feld = s.bei(`e1|${adresse}|label`);
    feld.value = wert;
    feld.ausloesen("input");
  };
  await s.druecken("Adresse oder Passwort ändern");
  s.feld("password").value = GEHEIM;
  await s.druecken("Prüfen und speichern");
  pruefen(!s.element._es.umzug, "Neues Passwort: gleiche Adresse ist kein Umzug", s.element._es.umzug);
  await s.ablaufen();
  aendern("192.0.2.10", "Kessel");
  s.element._esBlaettern({ eintrag: "e1", stelle: 1, bereich: "verbindung" });
  await abwarten();
  aendern("192.0.2.11", "Stall");
  s.element._esBlaettern({ eintrag: "e1", stelle: 0, bereich: "verbindung" });
  await abwarten();
  await s.druecken("Steuerung entfernen");
  s.dialog().querySelectorAll("button").at(-1).ausloesen("click");
  await abwarten();
  const offen = () => [...s.element._es.entwurf.values()].map(({ adresse, wert }) => [adresse, wert]);
  pruefen(JSON.stringify(offen()) === '[["192.0.2.11","Stall"]]', "Entfernen: die offenen Änderungen der Steuerung verfallen sofort", offen());
  s.stand = daten([steuerung("Haus 2", "192.0.2.11")]);
  await s.ablaufen();
  pruefen(JSON.stringify(offen()) === '[["192.0.2.11","Stall"]]', "Entfernen: die offenen Änderungen der anderen bleiben an ihr", offen());
}

// --- Rechte ------------------------------------------------------------------------
{
  const s = await seite([], { admin: false });
  pruefen(!s.element._einstellungenOffen() && !s.baum.querySelector(".es-taste") && !s.rufe.length, "Rechte: ohne Administrator kein Ablauf", s.rufe);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
