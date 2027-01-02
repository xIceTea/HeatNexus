/**
 * Was die Oberfläche zeigt, wenn die Steuerung schweigt, einen Eingriff nicht annimmt oder ein Fühler fehlt.
 *
 * Aufruf: `node stoerung-anzeige.mjs <panel.js>`. Die Karten werden direkt gebaut; die Zustände kommen als Attrappe.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const gleich = (fall, ist, soll) => {
  if (JSON.stringify(ist) !== JSON.stringify(soll)) throw new Error(`${fall}: ${JSON.stringify(ist)} statt ${JSON.stringify(soll)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");

const HEUTE = new Date();
HEUTE.setHours(0, 1, 0, 0);
const GESTERN = new Date(HEUTE.getTime() - 24 * 3600 * 1000);
const uhr = (zeit) => zeit.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
const zustand = (state, attributes = {}) => ({ state, attributes });
const ANLAGE = {
  id: "a",
  anlagenzustand: "sensor.anlage",
  kesselzustand: { bezug: "sensor.art", betriebsart: "sensor.art", regeln: [], offline: { text: "Steuerung nicht erreichbar", symbol: "mdi:lan-disconnect" } },
  stoerungen: [{ entity: "sensor.klartext" }],
  stoerspeicher: "sensor.liste",
  heizkreise: [{ titel: "EG", automatik: "sensor.eg" }],
  regelung: { automatik: "sensor.status" },
};
const STUMM = Object.fromEntries(["sensor.art", "sensor.klartext", "sensor.liste"].map((name) => [name, zustand("unavailable")]));
const ausfallSeit = (zeit, extra = {}) => ({
  ...STUMM,
  "sensor.anlage": zustand("nicht_erreichbar", { ...(zeit ? { zuletzt_gelesen: zeit.toISOString() } : {}), ...extra }),
});
const abgewiesenSeit = (zeit) => ausfallSeit(zeit, { grund: "anmeldung" });
const DA = {
  "sensor.anlage": zustand("in_ordnung"),
  "sensor.art": zustand("Heizen"),
  "sensor.klartext": zustand("OK"),
  "sensor.liste": zustand("0", { eintraege: [] }),
};

function panel(states, admin = true) {
  const element = new klasse();
  element._hass = { states, user: { is_admin: admin }, callWS: async () => ({}), language: "de" };
  element._daten = { anlagen: [ANLAGE] };
  element._anordnung = { einstellungen: {} };
  element._zeichnen = () => {};
  element._bindungen = [];
  return element;
}
/** Einen Knoten bauen und seine Bindungen einmal ausführen. */
const gezeigt = (element, bauen) => {
  const knoten = bauen(element);
  element._bindungen.forEach((bindung) => bindung());
  return knoten;
};

// Automatik: Kopf der Kachel
const kreis = (extra = {}) => ({
  heizkreis: "hk", anlage_id: "a", name: "Heizkreis", konfig: { aktiv: true, modus: "schalten" }, zustand: "sonnentag",
  begruendung: "Sonnenquote 80 % – 19,0 °C bis 14:31.", kern: {}, entitaeten: {}, kennwerte: { modus_seit: HEUTE.toISOString() }, ...extra,
});
const kopf = (states, k) => {
  const karte = gezeigt(panel(states), (e) => e._automatikKarte(k, { darf_aendern: true }));
  const [hinweis, warum] = karte.querySelectorAll(".automatik-warum");
  const marke = karte.querySelector(".automatik-marke");
  return { marke: text(marke), klasse: marke.className, hinweis: hinweis.hidden ? null : text(hinweis), warum: text(warum), meta: text(karte.querySelector(".automatik-meta")) };
};
{
  const da = kopf(DA, kreis());
  gleich("Automatik: bei Antwort Zustand ohne Hinweis", [da.marke, da.hinweis, da.warum], ["Sonnentag", null, kreis().begruendung]);
  const still = kopf(ausfallSeit(HEUTE), kreis());
  gleich("Automatik: bei Ausfall wartet sie und nennt die Uhrzeit", [still.marke, still.hinweis], [
    "Wartet auf die Steuerung",
    `Die Steuerung antwortet seit ${uhr(HEUTE)} Uhr nicht. Die Werte sind von diesem Zeitpunkt. Eingriffe sind erst wieder möglich, wenn sie antwortet.`,
  ]);
  const gestern = kopf(ausfallSeit(GESTERN), kreis()).hinweis;
  gleich("Automatik: ein Ausfall seit gestern steht mit Datum", gestern.includes(`${GESTERN.toLocaleDateString("de-DE")} ${uhr(GESTERN)}`), true);
  const ohne = kopf(ausfallSeit(null), kreis()).hinweis;
  gleich("Automatik: ohne Zeitpunkt kein „seit“", ohne.startsWith("Die Steuerung antwortet nicht."), true);
}
{
  const geplant = `Geplant: ${kreis().begruendung}`;
  const mit = (grund, ab = HEUTE.toISOString()) => kopf(DA, kreis({ begruendung: geplant, nicht_geschrieben: { grund, ab } }));
  const stumm = mit("ohne_antwort");
  gleich("Nicht geschrieben: Marke statt Zustand", [stumm.marke, stumm.klasse.includes("z-sonnentag")], ["Nicht geschrieben", false]);
  gleich("Nicht geschrieben: Grund und nächster Versuch", stumm.warum, `${geplant} Die Steuerung hat nicht geantwortet, nächster Versuch ab ${uhr(HEUTE)}.`);
  gleich("Nicht geschrieben: Ablehnung", mit("abgelehnt").warum, `${geplant} Die Steuerung hat den Eingriff abgelehnt, nächster Versuch ab ${uhr(HEUTE)}.`);
  gleich("Nicht geschrieben: Tagesbudget", mit("budget", null).warum, `${geplant} Das Tagesbudget für Eingriffe ist erreicht, nächster Versuch morgen.`);
  gleich("Nicht geschrieben: kein „Sonnentag seit“", [stumm.meta.includes("Sonnentag seit"), kopf(DA, kreis()).meta.includes("Sonnentag seit")], [false, true]);
  const beides = kopf(ausfallSeit(HEUTE), kreis({ begruendung: geplant, nicht_geschrieben: { grund: "ohne_antwort", ab: null } }));
  gleich("Nicht geschrieben: ein Ausfall geht vor", [beides.marke, beides.hinweis !== null], ["Wartet auf die Steuerung", true]);
}
{
  const gilt = "An der Steuerung gilt weiter: Heizpause, 18,0 °C bis 14:40. Geplant: Grund.";
  const pause = kopf(DA, kreis({ begruendung: gilt, nicht_geschrieben: { grund: "abgelehnt", ab: HEUTE.toISOString(), gilt: "heizpause" } }));
  gleich("Nicht geschrieben: die Marke zeigt den laufenden Eingriff", [pause.marke, pause.klasse.includes("z-heizpause")], ["Heizpause", true]);
  gleich("Nicht geschrieben: der Grund steht unter dem laufenden Eingriff", pause.warum, `${gilt} Die Steuerung hat den Eingriff abgelehnt, nächster Versuch ab ${uhr(HEUTE)}.`);
}
{
  // Die Karte steht schon; Beginn und Ende des Ausfalls kommen danach.
  const element = panel(DA);
  const karte = gezeigt(element, (e) => e._automatikKarte(kreis(), { darf_aendern: true }));
  const stand = () => [
    karte.querySelectorAll(".gilt").map(text),
    [...karte.querySelector(".automatik-meta").children].filter((teil) => text(teil).startsWith("Sonnentag seit")).map((teil) => !!teil.hidden),
  ];
  const abruf = (states) => {
    element._hass.states = states;
    element._bindungen.forEach((bindung) => bindung());
    return stand();
  };
  const antwortet = [["Automatisch", "Ausgewogen"], [false]];
  gleich("Automatik: bei Ausfall gilt nichts und „seit“ entfällt", [stand(), abruf(ausfallSeit(HEUTE)), abruf(DA)], [antwortet, [[], [true]], antwortet]);
}
{
  const satz = `Seit ${uhr(HEUTE)} Uhr lehnt die Steuerung das Passwort ab. Zugangsdaten unter Geräte & Dienste neu eingeben.`;
  gleich("Passwort abgelehnt: Automatik nennt den Weg", kopf(abgewiesenSeit(HEUTE), kreis()).hinweis, satz);
  gleich("Passwort abgelehnt: ohne Zeitpunkt", kopf(abgewiesenSeit(null), kreis()).hinweis, satz.replace(/^Seit .* Uhr lehnt die Steuerung/, "Die Steuerung lehnt"));
}

// Übersicht: Regelung, Abzeichen am Heizkreis, Schaubild
const EG = zustand("sonnentag", { kurz: "Sonnentag · 19,0 °C", begruendung: "Grund." });
const EG_GILT = zustand("sonnentag", { kurz: "Heizpause · 18,0 °C", begruendung: "Grund.", nicht_geschrieben: "abgelehnt", gilt: "heizpause" });
const EG_OFFEN = zustand("sonnentag", { kurz: "Nicht geschrieben", begruendung: "Geplant: Grund.", nicht_geschrieben: "abgelehnt" });
{
  const zeilen = (states) => {
    const e = panel({ ...states, "sensor.status": zustand("bereit"), "sensor.eg": states["sensor.eg"] || EG });
    const knoten = e._regelung(ANLAGE);
    e._bindungen.forEach((bindung) => bindung());
    const werte = knoten.slice(1).map((zeile) => zeile.querySelector(".wert"));
    return { texte: werte.map(text), farbe: werte.at(-1).classList.contains("zustand") };
  };
  gleich("Übersicht: Automatik und Heizkreise bei Antwort", zeilen(DA), { texte: ["EG: sonnentag", "bereit"], farbe: true });
  gleich("Übersicht: bei Ausfall wartet die Automatik", zeilen(ausfallSeit(HEUTE)), { texte: ["–", "Wartet auf die Steuerung"], farbe: false });
  const farbe = (stand, rest = DA) => panel({ ...rest, "sensor.status": zustand(stand) })._zustandsfarbe("sensor.status");
  gleich("Übersicht: eine Störung der Automatik steht nicht in Grün", [farbe("stoerung"), farbe("bereit"), farbe("stoerung", ausfallSeit(HEUTE))], ["schlecht", "zustand", ""]);
  gleich("Übersicht: nicht geschrieben steht am Heizkreis", zeilen({ ...DA, "sensor.eg": EG_OFFEN }).texte[0], "EG: Nicht geschrieben");
  gleich("Übersicht: der laufende Eingriff statt des geplanten", zeilen({ ...DA, "sensor.eg": EG_GILT }).texte[0], "EG: heizpause");
}
{
  const mit = (meldung) => {
    const liste = { stoerung_aktiv: true, meldungen: [{ code: 245, symbol: "E", kind: "Fehler", text: "Sonde", ...meldung }] };
    const element = panel({ "sensor.anlage": DA["sensor.anlage"], "sensor.klartext": zustand("Sonde", liste) });
    const karte = gezeigt(element, (e) => e._stoerungskarte({ ...ANLAGE, stoerspeicher: null }));
    return { element, zeile: karte.querySelector(".abhilfe").children[0] };
  };
  const { element, zeile } = mit({ info: "Sonde prüfen", behebung: "Schlauch freilegen." });
  zeile.ausloesen("click");
  gleich(
    "Meldungen: ohne Meldungsliste öffnet der Rat die ausführliche Abhilfe",
    [text(zeile), text(element.shadowRoot.querySelector(".dialog-text"))], ["Sonde prüfen", "Schlauch freilegen."]
  );
  gleich("Meldungen: ohne ausführliche Abhilfe öffnet der Rat nichts", mit({ info: "Sonde prüfen" }).zeile.getAttribute("role") || null, null);
}
{
  const abzeichen = (states) => {
    const knoten = gezeigt(panel(states), (e) => e._automatikAbzeichen("sensor.eg"));
    return [knoten.hidden, knoten.dataset.zustand];
  };
  gleich("Heizkreis: Abzeichen nur bei Antwort", [abzeichen({ ...DA, "sensor.eg": EG }), abzeichen({ ...ausfallSeit(HEUTE), "sensor.eg": EG })[0]], [[false, "sonnentag"], true]);
  gleich("Heizkreis: Abzeichen ohne den Zustand des geplanten Eingriffs", abzeichen({ ...DA, "sensor.eg": EG_OFFEN }), [false, "nicht_geschrieben"]);
  const lage = (states) => panel(states)._automatikLage(ANLAGE.heizkreise[0]);
  gleich("Schaubild: bei Ausfall keine Automatik", [lage({ ...DA, "sensor.eg": EG }).art, lage({ ...ausfallSeit(HEUTE), "sensor.eg": EG })], ["sonnentag", null]);
  gleich("Heizkreis und Schaubild: der laufende Eingriff", [abzeichen({ ...DA, "sensor.eg": EG_GILT })[1], lage({ ...DA, "sensor.eg": EG_GILT }).art], ["heizpause", "heizpause"]);
  const programm = zustand("programm", { ...EG_OFFEN.attributes });
  gleich("Schaubild: nicht geschriebene Rückkehr steht da", [lage({ ...DA, "sensor.eg": programm })].map((l) => [l.art, l.text]), [["nicht_geschrieben", "Nicht geschrieben"]]);
}

// Übersicht: Plakette und Karte „Meldungen“
const meldungen = (states) => {
  const karte = gezeigt(panel(states), (e) => e._stoerungskarte(ANLAGE));
  return { haupt: text(karte.querySelector(".haupt")), neben: text(karte.querySelector(".neben")), alles: text(karte) };
};
{
  const plakette = (states) => gezeigt(panel(states), (e) => e._plaketten(ANLAGE)).children[1];
  const still = plakette(ausfallSeit(HEUTE));
  gleich("Plakette: Ausfall in der Farbe eines Fehlers", ["fehler", "sonderbetrieb"].map((name) => still.classList.contains(name)), [true, false]);
  const karte = meldungen(ausfallSeit(HEUTE));
  gleich("Meldungen: Beginn und Abhilfe beim Ausfall", [karte.haupt, karte.neben], [
    "Steuerung nicht erreichbar",
    `Seit ${uhr(HEUTE)} Uhr keine Antwort. Prüfe, ob die Steuerung eingeschaltet und mit dem Netzwerk verbunden ist.`,
  ]);
  const zwoelf = panel(ausfallSeit(HEUTE));
  zwoelf._hass.locale = { language: "de", time_format: "12" };
  gleich("Übersicht: vor „Uhr“ stehen 24 Stunden", zwoelf._ausfallSatz({ seit: HEUTE }, "Seit {zeit} Uhr", ""), `Seit ${uhr(HEUTE)} Uhr`);
  const abgelehnt = meldungen(abgewiesenSeit(HEUTE));
  gleich("Passwort abgelehnt: „Meldungen“ sagt es", [abgelehnt.haupt, abgelehnt.neben.startsWith(`Seit ${uhr(HEUTE)} Uhr lehnt`)], ["Passwort abgelehnt", true]);
  gleich("Meldungen: keine Entwarnung beim Ausfall", [karte.alles, meldungen(DA).alles].map((t) => t.includes("Keine Meldungen vorhanden")), [false, true]);
}
{
  const eintrag = (extra) => ({ id: "1", aktiv: true, symbol: "E", code: 346, text: "Verkleidungstür offen", info: "Verkleidungstür schließen", ...extra });
  const mit = (...eintraege) => meldungen({ ...DA, "sensor.liste": zustand(String(eintraege.length), { eintraege }) }).neben;
  gleich("Meldungen: der Kurzhinweis statt des allgemeinen Satzes", mit(eintrag()), "Verkleidungstür schließen");
  gleich("Meldungen: zwei Hinweise mit ihrem Klartext", mit(eintrag(), eintrag({ id: "2", text: "Asche voll", info: "Asche leeren" })), "Verkleidungstür offen: Verkleidungstür schließen\nAsche voll: Asche leeren");
  gleich("Meldungen: ohne Hinweis der allgemeine Satz", mit(eintrag({ info: null })), "Bitte prüfe den Fehler bald.");
}

// Wartung: „Zu tun“
{
  const zeilen = (states, admin) => panel(states, admin)._zuTunZeilen({ ...ANLAGE, wartung: {} }, [], []);
  const [zeile, ...rest] = zeilen(ausfallSeit(HEUTE));
  gleich("Zu tun: der Ausfall steht dringend da", [zeile.titel, zeile.angabe, zeile.dringend, rest.length], ["Steuerung antwortet nicht", `Seit ${uhr(HEUTE)} Uhr. Strom und Netzwerk der Steuerung prüfen.`, true, 0]);
  gleich("Zu tun: der Weg zum Hinweis nur für Administratoren", [zeile.taste.art, zeilen(ausfallSeit(HEUTE), false)[0].taste], ["reparaturen", null]);
  gleich("Zu tun: bei Antwort nichts", zeilen(DA), []);
  gleich("Passwort abgelehnt: „Zu tun“ nennt es", zeilen(abgewiesenSeit(HEUTE))[0].titel, "Passwort abgelehnt");
  // Die Karte steht beim Aufbau bereit; der Ausfall beginnt erst danach.
  const element = panel(DA);
  const karte = gezeigt(element, (e) => e._zuTun({ ...ANLAGE, wartung: {} }, [], []));
  const vorher = karte && karte.hidden;
  element._hass.states = ausfallSeit(HEUTE);
  element._bindungen.forEach((bindung) => bindung());
  gleich("Zu tun: ein späterer Ausfall erscheint ohne Neuaufbau", [vorher, karte && karte.hidden], [true, false]);
}

// Wartung: Steht nur „Zu tun“ im Reiter, darf er ohne Aufgabe nicht leer sein
{
  const karte = (e, id) => {
    const anlage = { ...ANLAGE, id, wartung: {} };
    return { id: "zutun", basis: "zutun", anlage: `Anlage ${id}`, titel: "Zu tun", voll: true, zeitweise: true, knoten: e._zuTun(anlage, [], []) };
  };
  const reiter = (bauen) => {
    const element = panel(DA);
    element._reiter = "wartung";
    const raster = gezeigt(element, (e) => e._raster(null, bauen(e), "Keine Wartungswerte gefunden."));
    const sichtbar = () => raster.children.map((kind) => !kind.hidden);
    const vorher = sichtbar();
    element._hass.states = ausfallSeit(HEUTE);
    element._bindungen.forEach((bindung) => bindung());
    return [vorher, sichtbar(), text(raster.children[1]).includes("Keine Wartungswerte gefunden.")];
  };
  const erwartet = [[false, true], [true, false], true];
  gleich("Wartung: der Leertext richtet sich nach sichtbaren Karten", reiter((e) => [karte(e, "a")]), erwartet);
  gleich("Wartung: unter „Alle“ bleibt kein leerer Rahmen", reiter((e) => e._kartenVerschmelzen([karte(e, "a"), karte(e, "b")])), erwartet);
  const immer = (e) => [karte(e, "a"), { id: "pflege", titel: "Pflege", knoten: e._karte("Pflege") }];
  const element = panel(DA);
  element._reiter = "wartung";
  gleich("Wartung: neben einer festen Karte kein Leertext", gezeigt(element, (e) => e._raster(null, immer(e), "leer")).children.length, 2);
}

// Schnellzugriff
{
  const taste = (state) => {
    const knoten = gezeigt(panel({ "switch.kamin": zustand(state) }), (e) => e._bedientaste({ entity: "switch.kamin", titel: "Kaminkehrer", zustand_an: "switch.kamin" }, false));
    return [knoten.disabled, text(knoten.querySelector(".rueckmeldung"))];
  };
  gleich("Schnellzugriff: ohne Antwort gesperrt", [taste("off"), taste("unavailable")], [[false, "bereit"], [true, "nicht erreichbar"]]);
  const auswahl = (state) => {
    const feld = gezeigt(panel({ "select.wahl": zustand(state, { options: ["Auto", "Standby"] }) }), (e) => e._auswahlFeld("Betriebswahl", "select.wahl"));
    return [feld.querySelector("select").disabled, text(feld.querySelector(".auswahl-text"))];
  };
  gleich("Schnellzugriff: Auswahlfeld zeigt den Strich", [auswahl("Auto"), auswahl("unavailable")], [[false, "Auto"], [true, "–"]]);
}

// Automatik: Räume
{
  const raum = (extra) => ({ entity_id: "sensor.raum", name: "Raum", wert: 21, ziel: 21, veraltet: false, ...extra });
  const kachel = (...raeume) => {
    const knoten = gezeigt(panel(DA), (e) => e._kachelRaeume(kreis({ kennwerte: { raeume, soll: 21, abweichung: null } })));
    return [knoten.querySelectorAll(".name").length, knoten.querySelectorAll(".fuss").map(text)];
  };
  gleich("Räume: ein Raum mit Wert bleibt ohne Liste", kachel(raum())[0], 0);
  gleich("Räume: fehlt der einzige Fühler, steht er mit Namen da", kachel(raum({ wert: null })), [1, ["Raum: Fühler nicht verfügbar. Batterie und Funk des Fühlers prüfen."]]);
  gleich("Räume: ein hängender Fühler mit Abhilfe", kachel(raum({ veraltet: true })), [1, ["Raum: seit über 12 Stunden derselbe Wert. Batterie und Funk des Fühlers prüfen."]]);
  const rand = (abweichung) => {
    const wert = gezeigt(panel(DA), (e) => e._kachelRaeume(kreis({ kennwerte: { raeume: [raum()], soll: 21, abweichung } }))).querySelector(".punkt-wert");
    return [wert.style.left, wert.style.transform];
  };
  gleich("Räume: am Rand der Skala bleibt der Wert in der Karte", [rand(-7.6), rand(5)], [["0%", "translateX(-0%)"], ["100%", "translateX(-100%)"]]);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
