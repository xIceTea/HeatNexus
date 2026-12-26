/**
 * Karte „Systemstatus“: Standardfolge und in der Anordnung Umsortieren per Pfeil, Pfeiltaste und Ziehen.
 *
 * Aufruf: `node systemstatus-anordnung.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau der
 * Seite ist hier ein neuer Aufruf von `_statuskarte`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const zustand = (entity_id, state, unit) => ({ entity_id, state, attributes: unit ? { unit_of_measurement: unit } : {} });
const ANLAGE = {
  id: "anlage-1",
  name: "Testhaus",
  status: [{ entity: "sensor.aussen", titel: "Außentemperatur", symbol: "mdi:thermometer" }],
  erzeuger: [
    { id: "aero", name: "AeroWIN", kopf: [{ entity: "sensor.wp_phase", titel: "Betriebszustand" }], zeilen: [] },
    { id: "bio", name: "BioWIN", kopf: [{ entity: "sensor.bio_phase", titel: "Betriebszustand" }], zeilen: [] },
  ],
  kennwerte: [{ entity: "sensor.anforderung", titel: "ZSP-PTS", untertitel: "Anforderung", symbol: "mdi:fire", ersatz_unter_null: "–" }],
  regelung: { zeilen: [{ entity: "sensor.sg", titel: "SG Ready", symbol: "mdi:transmission-tower" }] },
};
const ZWEITE = { ...ANLAGE, id: "anlage-2", name: "Nebenhaus" };

const element = new klasse();
const gesendet = [];
element._hass = {
  states: Object.fromEntries(
    [
      zustand("sensor.aussen", "8.8", "°C"),
      zustand("sensor.wp_phase", "Heizen"),
      zustand("sensor.bio_phase", "Standby"),
      zustand("sensor.anforderung", "55", "°C"),
      zustand("sensor.sg", "Normalbetrieb"),
    ].map((z) => [z.entity_id, z])
  ),
  callWS: async (nachricht) => (gesendet.push(nachricht), {}),
  callService: async () => {},
};
element._daten = { anlagen: [ANLAGE, ZWEITE] };
element._anlageIndex = 0;
element._bindungen = [];
element._zeichnen = () => {};
element._melden = () => {};

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const wahl = (ordnung) => (element._anordnung = { einstellungen: ordnung ? { status_ordnung: ordnung } : {} });
const eigene = (anlage = ANLAGE) => (element._einstellungen().status_ordnung || {})[anlage.id];
// Was die Karte zeigt, in ihrer Folge: Zeilen mit ihrem Titel, Erzeuger mit Namen, der Kopf der Regelung.
const folge = (karte) =>
  karte.children
    .filter((k) => k.className !== "kartenkopf" && k.className !== "plaketten")
    .map((k) => {
      if (k.tagName === "DETAILS") return k.querySelector(".erzeuger-name").textContent;
      if (k.className === "status-abschnitt") return "Regelung";
      return k.querySelector(".titel").textContent;
    });
const rahmen = (karte) => karte.querySelectorAll(".status-eintrag");

{
  element._anordnen = false;
  wahl();
  const karte = element._statuskarte(ANLAGE);
  pruefen(
    gleich(folge(karte), ["Außentemperatur", "AeroWIN", "BioWIN", "ZSP-PTS · Anforderung", "Regelung", "SG Ready"]),
    "Standard: Statuszeilen, Erzeuger, Leitwerte, zuletzt die Regelung",
    folge(karte)
  );
  pruefen(!karte.querySelector(".schieberahmen"), "Ohne Anordnung: kein Rahmen", null);

  wahl({ [ANLAGE.id]: ["regelung", "leitwert:sensor.anforderung", "erzeuger:bio", "erzeuger:aero", "status:sensor.aussen"] });
  pruefen(
    gleich(folge(element._statuskarte(ANLAGE)), ["Regelung", "SG Ready", "ZSP-PTS · Anforderung", "BioWIN", "AeroWIN", "Außentemperatur"]),
    "Eigene Reihenfolge gilt",
    folge(element._statuskarte(ANLAGE))
  );
  wahl({ [ANLAGE.id]: ["regelung", "weg:alt", "status:sensor.aussen"] });
  pruefen(
    gleich(folge(element._statuskarte(ANLAGE)), ["Regelung", "SG Ready", "Außentemperatur", "AeroWIN", "BioWIN", "ZSP-PTS · Anforderung"]),
    "Neue Einträge an ihrem Standardplatz, unbekannte fallen weg",
    folge(element._statuskarte(ANLAGE))
  );
}

{
  element._anordnen = true;
  wahl();
  const plaketten = document.createElement("div");
  plaketten.className = "plaketten";
  const karte = element._statuskarte(ANLAGE, new Set(), plaketten);
  pruefen(karte.children[1] === plaketten && rahmen(karte).length === 5, "Anordnung: Plaketten oben, je Eintrag ein Rahmen", rahmen(karte).length);
  const tasten = (stelle) => rahmen(karte)[stelle].querySelector(".schiebeleiste").querySelectorAll("button");
  pruefen(
    tasten(0).length === 3 && tasten(1).length === 2 && tasten(0)[0].disabled && !tasten(0)[1].disabled && tasten(4)[1].disabled,
    "Anordnung: Pfeile nach oben und unten, am Rand gesperrt, Entfernen nur an Werten",
    tasten(0).map((t) => t.title)
  );
  pruefen(rahmen(karte).every((r) => r.firstChild.getAttribute("inert") === ""), "Anordnung: Inhalt gesperrt", null);
  const regelung = rahmen(karte)[4].firstChild;
  pruefen(regelung.children.length === 2 && regelung.children[0].className === "status-abschnitt", "Anordnung: die Regelung zieht als Ganzes", regelung.children.length);

  tasten(0)[1].ausloesen("click");
  pruefen(
    gleich(eigene(), ["erzeuger:aero", "status:sensor.aussen", "erzeuger:bio", "leitwert:sensor.anforderung", "regelung"]),
    "Nach unten tauscht mit der Nachbarin",
    eigene()
  );
  pruefen(gesendet.at(-1).type === "heatnexus/anordnung/einstellungen" && gesendet.at(-1).einstellungen.status_ordnung[ANLAGE.id].length === 5, "Pfeil speichert", gesendet.at(-1));

  const neu = element._statuskarte(ANLAGE);
  const letzter = rahmen(neu)[4];
  pruefen(letzter.getAttribute("tabindex") === "0" && letzter.getAttribute("aria-keyshortcuts") === "ArrowUp ArrowDown", "Tastatur: der Rahmen nennt die Pfeiltasten", null);
  letzter.ausloesen("keydown", { key: "ArrowUp", preventDefault() {} });
  pruefen(
    gleich(eigene(), ["erzeuger:aero", "status:sensor.aussen", "erzeuger:bio", "regelung", "leitwert:sensor.anforderung"]),
    "Tastatur: Pfeil nach oben am Rahmen schiebt",
    eigene()
  );

  const eintraege = rahmen(element._statuskarte(ANLAGE));
  pruefen(eintraege.every((e) => e.draggable === true), "Ziehen: jeder Rahmen lässt sich ziehen", null);
  const daten = { setData() {}, effectAllowed: "" };
  eintraege[3].ausloesen("dragstart", { dataTransfer: daten });
  eintraege[0].getBoundingClientRect = () => ({ top: 0, height: 40, left: 0, width: 300 });
  eintraege[0].ausloesen("dragover", { clientX: 290, clientY: 5, dataTransfer: daten });
  eintraege[0].ausloesen("drop", {});
  pruefen(
    gleich(eigene(), ["regelung", "erzeuger:aero", "status:sensor.aussen", "erzeuger:bio", "leitwert:sensor.anforderung"]),
    "Ziehen: obere Hälfte legt davor ab",
    eigene()
  );

  const fremd = rahmen(element._statuskarte(ZWEITE));
  const eigen = rahmen(element._statuskarte(ANLAGE));
  fremd[4].ausloesen("dragstart", { dataTransfer: daten });
  eigen[1].getBoundingClientRect = () => ({ top: 0, height: 40, left: 0, width: 300 });
  eigen[1].ausloesen("dragover", { clientY: 5, dataTransfer: daten });
  eigen[1].ausloesen("drop", {});
  pruefen(eigene(ZWEITE) === undefined && eigene()[0] === "regelung", "Ziehen: ein Eintrag einer anderen Anlage wird nicht angenommen", element._einstellungen().status_ordnung);
  fremd[4].ausloesen("dragend", {});
}

{
  // Ein Wert, den das Schaubild zeigt, fehlt in der Karte, behält aber seinen Platz in der Reihenfolge.
  element._anordnen = true;
  wahl();
  const karte = element._statuskarte(ANLAGE, new Set(["sensor.aussen"]));
  pruefen(rahmen(karte).length === 4, "Schaubild: Wert fehlt im Systemstatus", rahmen(karte).length);
  rahmen(karte)[0].querySelector(".schiebeleiste").querySelectorAll("button")[1].ausloesen("click");
  pruefen(
    gleich(eigene(), ["status:sensor.aussen", "erzeuger:bio", "erzeuger:aero", "leitwert:sensor.anforderung", "regelung"]),
    "Schaubild: verborgener Eintrag bleibt in der gespeicherten Folge",
    eigene()
  );
}

{
  element._anordnung = {
    uebersicht: { spalten: 2 },
    einstellungen: { farbsatz: "windhager", status_ordnung: { [ANLAGE.id]: ["regelung"] } },
  };
  await element._zuruecksetzen("uebersicht");
  pruefen(gleich(element._anordnung, { einstellungen: { farbsatz: "windhager" } }), "Übersicht zurücksetzen: die Reihenfolge geht mit", element._anordnung);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
