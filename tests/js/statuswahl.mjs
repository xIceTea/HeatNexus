/** Systemstatus und „Im Blick“ mit Rollen: Plätze ab Werk, „+ Wert“, „Hinzugefügt“, „Entfernt“ und Standard je Karte. */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

browserAttrappe();
await import(pathToFileURL(process.argv[2]).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const zeile = (entity, titel, rolle) => ({ entity: `sensor.${entity}`, titel, symbol: "mdi:fire", ...(rolle ? { rolle } : {}) });
const befund = (art, wert, angaben = {}) => ({ art, status: "unauffaellig", wert, einheit: "", stufe: "belastbar", angaben, grund: null, vergleich: {} });
const ANLAGE = {
  id: "a1",
  name: "Testhaus",
  aussentemperatur: "sensor.aussen",
  status: [
    zeile("phase", "Betriebszustand", "zustand"),
    zeile("aussen", "Außentemperatur", "aussen"),
    zeile("starts", "Brennerstarts", "zaehler"),
    zeile("rest", "Bis Reinigung", "pflege"),
    zeile("label", "Eigener Wert"),
  ],
  wartung: {
    zaehler: [{ entity: "sensor.starts", titel: "Brennerstarts", geraet: "k1" }, { entity: "sensor.stunden", titel: "Betriebsstunden", geraet: "k1" }],
    weitere: [{ entity: "button.start", titel: "Ausbrand starten" }],
    restlaufzeiten: [{ entity: "sensor.rest", titel: "Laufzeit bis Reinigung", geraet: "k1", adresse: "20/61" }],
  },
};
const PFLEGE = { art: "pflege", kennung: "k1", titel: "Kessel", befunde: [befund("pflege_hauptreinigung", 20), befund("pflege_reinigung", 60)] };
const KREIS = { art: "heizkreis", kennung: "hk", titel: "Heizkreis", befunde: [befund("raeume", 92), befund("vorlauf", null)] };

const element = new klasse();
const gesendet = [];
element._hass = {
  states: Object.fromEntries(["phase", "aussen", "starts", "rest", "label", "stunden"].map((n) => [`sensor.${n}`, { entity_id: `sensor.${n}`, state: "7", attributes: {} }])),
  callWS: async (nachricht) => (gesendet.push(nachricht), {}),
};
element._daten = { anlagen: [ANLAGE] };
element._anlageIndex = 0;
element._reiter = "uebersicht";
element._bindungen = [];
element._zeichnen = () => {};
element._melden = () => {};
const setzen = (einstellungen = {}, anordnung = {}, abschnitte = [PFLEGE, KREIS]) => {
  element._anordnung = { ...anordnung, einstellungen };
  element._befund = abschnitte && { [ANLAGE.id]: { lage: {}, abschnitte } };
  element._befundZeit = Date.now();
};
const e = () => element._einstellungen();
const plaketten = () => Object.assign(document.createElement("div"), { className: "plaketten" });
const karte = (anlage = ANLAGE, oben = null) => element._statuskarte(anlage, new Set(), oben);
const titel = (anlage) => karte(anlage).querySelectorAll(".status-zeile").map((z) => z.querySelector(".titel").textContent);
const kacheln = () => element._imBlick(ANLAGE).querySelectorAll(".befund-kachel").map((k) => k.dataset.kennwert).filter(Boolean);

element._anordnen = false;
setzen();
pruefen(gleich(titel(), ["Betriebszustand", "Brennerstarts", "Eigener Wert"]), "Ab Werk: verlegte Zeilen fehlen, Zustand, Zähler und Label bleiben", titel());
pruefen(gleich(kacheln(), ["k1|pflege_hauptreinigung", "k1|pflege_reinigung"]), "„Im Blick“ ab Werk: nächste Pflege und die der ausgeblendeten Zeile", kacheln());
setzen({ im_blick: { a1: ["hk|raeume"] } });
pruefen(titel().includes("Bis Reinigung"), "Eigene Wahl in „Im Blick“ ohne die Kachel: die Zeile bleibt", titel());
setzen({}, { uebersicht: { versteckt: ["a1|imblick"] } });
pruefen(titel().includes("Bis Reinigung"), "Karte „Im Blick“ ausgeblendet: die Zeile bleibt", titel());
setzen({}, { wartung: { versteckt: ["a1|pflege"] } });
pruefen(titel().includes("Bis Reinigung"), "Pflege in der Wartung ausgeblendet: die Zeile bleibt", titel());
{
  // Grenzwerte der Wärmepumpe stehen mit Wert in „Im Blick“, auch ohne Hinweis; ohne Wert und ausgeblendet nicht.
  const grenzwerte = { art: "waermepumpe", kennung: "wp", titel: "Wärmepumpe", befunde: [befund("wp_starts", 2), befund("wp_eheizung", 0), befund("wp_volumenstrom", null)] };
  setzen({}, {}, [PFLEGE, grenzwerte]);
  pruefen(gleich(kacheln().slice(-2), ["wp|wp_starts", "wp|wp_eheizung"]) && kacheln().length === 4, "„Im Blick“ ab Werk: Grenzwerte mit Wert, auch null", kacheln());
}
{
  // Ohne Schaubild: Der Istwert steht schon in der Speicherkachel, solange deren Karte sichtbar ist.
  const speicher = {
    ...ANLAGE, status: [], kennwerte: [{ entity: "sensor.ww", titel: "Warmwasser" }, { entity: "sensor.puffer", titel: "Puffer" }],
    steuerung: { warmwasser_weitere: [{ ist: "sensor.ww" }] },
  };
  setzen();
  pruefen(gleich(titel(speicher), ["Puffer"]), "Speicherkachel sichtbar: ihr Istwert fehlt im Systemstatus", titel(speicher));
  setzen({}, { uebersicht: { versteckt: ["a1|warmwasser"] } });
  pruefen(gleich(titel(speicher), ["Warmwasser", "Puffer"]), "Warmwasser ausgeblendet: der Istwert steht im Systemstatus", titel(speicher));
  setzen({ kreis_wahl: { a1: ["weg:speicher:sensor.ww"] } });
  const mitZeile = { ...speicher, warmwasser: [{ entity: "sensor.ww", titel: "Warmwasser Ist" }] };
  pruefen([speicher, mitZeile].every((a) => gleich(titel(a), ["Warmwasser", "Puffer"])), "Kachel entfernt: der Istwert steht im Systemstatus", titel(mitZeile));
  const mitZirkulation = { ...speicher, kennwerte: [{ entity: "sensor.zirk", titel: "Zirkulation" }], warmwasser: [{ entity: "sensor.zirk", titel: "Zirkulation" }] };
  setzen();
  const vorher = titel(mitZirkulation);
  setzen({ kreis_wahl: { a1: ["weg:wasser:sensor.zirk"] } });
  pruefen(!vorher.includes("Zirkulation") && gleich(titel(mitZirkulation), ["Zirkulation"]), "Zeile entfernt: ihr Wert steht im Systemstatus", [vorher, titel(mitZirkulation)]);
}
setzen({ status_bestand: true });
pruefen(titel().length === 5 && gleich(kacheln(), ["k1|pflege_hauptreinigung"]), "Bestand: alle Zeilen, „Im Blick“ wie bisher", titel());
setzen({}, {}, null);
element._befund = undefined;
element._befundLaeuft = Promise.resolve();
pruefen(titel().includes("Bis Reinigung"), "Solange die Auswertung lädt, bleibt die Zeile", titel());
let gebaut = 0;
element._zeichnenAnOrt = () => (gebaut += 1);
element._imBlickKarten = [];
element._imBlick(ANLAGE);
setzen();
element._imBlickAlle();
pruefen(gebaut === 1, "Nach dem Laden baut sich die Übersicht mit den neuen Plätzen auf", gebaut);
titel();
element._imBlickAlle();
pruefen(gebaut === 1, "Unveränderte Plätze bauen nichts neu", gebaut);
element._befundLaeuft = null;

{
  // „Alle“: Nur die Entität der Kopfzeile steht dort, die andere Anlage behält ihre Zeile.
  const zweite = { ...ANLAGE, id: "a2", aussentemperatur: "sensor.aussen2", status: [zeile("aussen2", "Außentemperatur", "aussen")] };
  element._alleAnlagen = () => true;
  element._anlagen = () => [ANLAGE, zweite];
  pruefen(!titel().includes("Außentemperatur") && titel(zweite).includes("Außentemperatur"), "„Alle“: die übrigen Anlagen behalten ihre Außentemperatur", titel(zweite));
  delete element._alleAnlagen;
  delete element._anlagen;
}
{
  // Zwei Kessel: Jede Restlaufzeit richtet sich nach der Kachel ihres eigenen Kessels.
  const block = (nr) => ({ id: `b${nr}`, name: `Kessel ${nr}`, kopf: [], zeilen: [zeile(`rest${nr}`, "Bis Reinigung", "pflege")] });
  const kaskade = {
    ...ANLAGE, status: [], erzeuger: [block(1), block(2)],
    wartung: { restlaufzeiten: [1, 2].map((nr) => ({ entity: `sensor.rest${nr}`, geraet: `k${nr}`, adresse: "20/61" })) },
  };
  element._daten = { anlagen: [kaskade] };
  setzen();
  const jeBlock = () => element._statuskarte(kaskade).querySelectorAll(".status-erzeuger").map((b) => b.querySelectorAll(".status-zeile").length);
  pruefen(gleich(jeBlock(), [0, 1]), "Kaskade: nur der Kessel mit Kachel gibt seine Zeile ab", jeBlock());
  element._daten = { anlagen: [ANLAGE] };
}
{
  const nurAussen = { ...ANLAGE, status: [zeile("aussen", "Außentemperatur", "aussen")] };
  const oben = plaketten();
  const allein = karte(nurAussen, oben);
  pruefen(allein.children.includes(oben) && allein.children.length === 2, "Ohne Zeile stehen die Plaketten allein", allein.children.length);
  pruefen(karte({ id: "a1", status: [] }, plaketten()).children.length === 2, "Anlage ohne Werte: kein Satz „Keine Statuswerte gefunden.“", null);
}

element._anordnen = true;
const griff = (rahmen, name) => rahmen.querySelectorAll(".reiter-griff").find((t) => t.title === name);
const rahmenVon = (k, kennung) => k.querySelectorAll(".status-eintrag").find((r) => r.dataset.status === `a1|${kennung}`);
const fenster = () => element.shadowRoot.querySelector(".imblick-auswahl");
const wahlzeile = (name) => fenster().querySelectorAll(".imblick-zeile").find((z) => z.querySelector(".imblick-name").textContent.startsWith(name));
const zu = () => fenster().querySelectorAll(".dialog-taste").at(-1).ausloesen("click");
{
  setzen();
  let k = karte();
  pruefen(!k.querySelector(".karte-angepasst") && !k.querySelector(".hinzugefuegt") && !k.querySelector(".entfernt-liste"), "Standard: keine Marke", null);
  k.querySelector(".befund-plus").ausloesen("click");
  const [passt, weitere] = [fenster().querySelector(".imblick-liste").children, fenster().querySelector(".imblick-weitere")];
  pruefen(passt.filter((z) => z.className === "imblick-zeile").length === 3 && !weitere.open, "Fenster: Passendes oben, weitere Werte eingeklappt", passt.length);
  pruefen(!wahlzeile("Ausbrand starten"), "Fenster: keine Tasten", null);
  pruefen(wahlzeile("Betriebsstunden").querySelector(".imblick-ort").textContent === "im Reiter Wartung", "Fenster: der Ort steht unter dem Namen", null);
  pruefen(wahlzeile("Bis Reinigung").querySelector(".imblick-ort").textContent === "im Fenster der Kachel „Reinigung“", "Fenster: der Ort nennt die Kachel", null);
  wahlzeile("Außentemperatur").ausloesen("click");
  pruefen(gleich(e().status_wahl, { a1: ["status:sensor.aussen"] }) && gesendet.at(-1).type === "heatnexus/anordnung/einstellungen", "Hinzufügen speichert je Anlage", e().status_wahl);
  pruefen(wahlzeile("Außentemperatur").getAttribute("aria-pressed") === "true", "Hinzufügen setzt das Häkchen", null);
  wahlzeile("Betriebsstunden").ausloesen("click");
  zu();
  k = karte();
  pruefen(k.querySelector(".karte-angepasst").textContent === "Angepasst", "Geänderte Karte: Angepasst", null);
  const neu = k.querySelectorAll(".status-eintrag").filter((r) => r.className.includes("hinzugefuegt")).map((r) => r.dataset.status);
  pruefen(gleich(neu, ["a1|status:sensor.aussen", "a1|wert:sensor.stunden"]) && k.querySelectorAll(".marke-dazu").length === 2, "Hinzugefügte Zeilen sind markiert", neu);

  griff(rahmenVon(k, "status:sensor.phase"), "Entfernen").ausloesen("click");
  pruefen(element._tastaturFokus === '[data-zurueck="status|a1|status:sensor.phase"]', "Entfernen: der Fokus geht an die Zeile unter „Entfernt“", element._tastaturFokus);
  k = karte();
  const entfernt = k.querySelectorAll(".entfernt-zeile");
  pruefen(!rahmenVon(k, "status:sensor.phase") && entfernt.length === 1 && entfernt[0].getAttribute("aria-label") === "Wieder anzeigen: Betriebszustand", "Entfernte Zeile steht unter „Entfernt“", null);
  entfernt[0].ausloesen("click");
  pruefen(rahmenVon(karte(), "status:sensor.phase") && element._tastaturFokus === '[data-status="a1|status:sensor.phase"]', "Zurückholen: Zeile und Fokus sind wieder da", element._tastaturFokus);
  griff(rahmenVon(karte(), "wert:sensor.stunden"), "Entfernen").ausloesen("click");
  pruefen(element._tastaturFokus === '[data-plus="status|a1"]' && !karte().querySelector(".entfernt-liste"), "Hinzugefügtes verschwindet ganz, der Fokus bleibt an „+ Wert“", element._tastaturFokus);

  element._anordnen = false;
  k = karte();
  pruefen(titel().includes("Außentemperatur") && !k.querySelector(".karte-angepasst") && !k.querySelector(".marke-dazu"), "Außerhalb der Anordnung ist nichts markiert", null);
  element._anordnen = true;

  element._anordnung.einstellungen = { ...e(), status_ordnung: { a1: ["regelung"], a2: ["x"] }, im_blick: { a1: [] } };
  karte().querySelector(".befund-plus").ausloesen("click");
  fenster().querySelector(".wahl-standard").ausloesen("click");
  pruefen(gleich(e(), { status_wahl: {}, status_ordnung: { a2: ["x"] }, im_blick: { a1: [] } }), "Standard: nur diese Karte dieser Anlage", e());
  zu();
}
{
  setzen({ status_bestand: true, status_ordnung: { a1: ["status:sensor.rest"] } });
  const k = karte();
  pruefen(k.querySelectorAll(".marke-dazu").length === 1 && k.querySelector(".karte-angepasst"), "Bestand: die verlegten Zeilen sind markiert", null);
  k.querySelector(".befund-plus").ausloesen("click");
  fenster().querySelector(".wahl-standard").ausloesen("click");
  zu();
  element._anordnung.einstellungen = { status_bestand: true };
  griff(rahmenVon(karte(), "status:sensor.phase"), "Entfernen").ausloesen("click");
  pruefen(titel().length === 4, "Bestand: Entfernen nimmt nur diese eine Zeile heraus", e().status_wahl);
  element._daten = { anlagen: [ANLAGE, { ...ANLAGE, id: "a2" }] };
  element._statusStandard(ANLAGE);
  pruefen(gleich(e().status_wahl.a2, ["status:sensor.aussen", "status:sensor.rest"]) && !e().status_wahl.a1, "Bestand: Standard einer Anlage lässt der anderen ihre Zeilen", e().status_wahl);
  element._daten = { anlagen: [ANLAGE] };
  element._anordnung.einstellungen.status_wahl = {};
  pruefen(gleich(e().status_wahl, {}) && e().status_bestand === false && karte().querySelectorAll(".status-eintrag").length === 3 && !karte().querySelector(".karte-angepasst"), "Bestand: Standard führt zu den neuen Plätzen", e());
}
{
  setzen({ im_blick: { a1: ["k1|pflege_reinigung", "hk|raeume", "wert:sensor.phase"] } });
  const blick = element._imBlick(ANLAGE);
  const eintrag = element._imBlickKarten.at(-1);
  const vorher = [element._bindungen.length, eintrag.bindungen.length];
  element._imBlickFuellen(eintrag);
  pruefen(vorher[1] > 0 && gleich([element._bindungen.length, eintrag.bindungen.length], vorher), "„Im Blick“ neu gefüllt: keine Bindungen alter Kacheln bleiben zurück", vorher);
  const eintraege = blick.querySelectorAll(".befund-imblick-eintrag");
  pruefen(gleich(eintraege.map((r) => r.className.includes("hinzugefuegt")), [false, true, true]), "„Im Blick“: Hinzugefügtes ist markiert", eintraege.map((r) => r.className));
  pruefen(blick.querySelectorAll(".entfernt-zeile").map((z) => z.getAttribute("aria-label"))[0] === "Wieder anzeigen: Hauptreinigung", "„Im Blick“: Entferntes steht am Fuß", null);
  pruefen(blick.querySelector(".karte-angepasst") && blick.querySelector(".befund-kachelwert").textContent === "7", "„Im Blick“: ein Wert des Systemstatus als Kachel", null);
  const wertkachel = eintraege[2].querySelector(".befund-kachel");
  wertkachel.ausloesen("keydown", { key: "ArrowLeft", preventDefault() {} });
  const gemerkt = element._tastaturFokus.match(/data-kennwert="([^"]+)"/)[1];
  const ziel = element._imBlick(ANLAGE).querySelector(`[data-kennwert="${gemerkt}"]`);
  pruefen(gemerkt === "wert:sensor.phase" && ziel.getAttribute("tabindex") === "0" && ziel.className.includes("befund-kachel"), "„Im Blick“: nach dem Pfeil bleibt der Fokus an der Wertkachel", ziel.className);
  blick.querySelector(".entfernt-zeile").ausloesen("click");
  pruefen(e().im_blick.a1.at(-1) === "k1|pflege_hauptreinigung", "„Im Blick“: + holt den Kennwert zurück", e().im_blick);
  blick.querySelector(".befund-plus").ausloesen("click");
  pruefen(wahlzeile("Betriebszustand").querySelector(".imblick-ort").textContent === "im Systemstatus" && wahlzeile("Räume am Ziel").querySelector(".imblick-ort").textContent === "im Reiter Auswertung", "„Im Blick“: weitere Werte nennen ihren Ort", null);
  zu();
  element._statusImBild = () => new Set(["sensor.phase"]);
  element._imBlick(ANLAGE).querySelector(".befund-plus").ausloesen("click");
  pruefen(wahlzeile("Betriebszustand").querySelector(".imblick-ort").textContent === "im Schaubild", "„Im Blick“: ein Wert des Schaubilds nennt das Schaubild als Ort", null);
  zu();
  delete element._statusImBild;
  setzen();
  pruefen(!element._imBlick(ANLAGE).querySelector(".marke-dazu"), "„Im Blick“: ohne eigene Wahl keine Marke", null);
}

process.stdout.write(JSON.stringify({ faelle }), () => process.exit(0));
