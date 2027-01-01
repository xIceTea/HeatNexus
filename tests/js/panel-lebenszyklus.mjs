/**
 * Lebenszyklus der Oberfläche: Neuaufbau, Hörer, Zeitgeber, Dialoge, Tastatur.
 *
 * Aufruf: `node panel-lebenszyklus.mjs <panel.js>`
 * Ausgabe: ein JSON-Objekt mit je einem Befund je Prüfung; geprüft wird in
 * `test_panel_lebenszyklus.py`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
const zeit = browserAttrappe();
console.warn = () => {};

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

const abwarten = async () => {
  for (let runde = 0; runde < 8; runde++) await Promise.resolve();
};

function anlage(name, id) {
  return {
    id,
    name,
    hilfe_liste: [{ titel: "Heizgrenze", hilfe: "Ab dieser Außentemperatur heizt der Kreis." }],
  };
}

const DATEN = { anlagen: [anlage("Heizhaus", "a"), anlage("Wohnhaus", "b")] };

/** Eine Oberfläche mit zwei Anlagen im Reiter „Hilfe“; `ws` beantwortet WebSocket-Aufrufe. */
function bauen({ ws = async () => ({}), daten = DATEN, reiter = "hilfe", texte = {} } = {}) {
  const flaeche = new klasse();
  flaeche._texte = texte;
  const gerufen = [];
  flaeche._reiter = reiter;
  flaeche.hass = {
    states: { "sensor.aussen": { entity_id: "sensor.aussen", state: "5", attributes: {} } },
    user: { is_admin: true },
    language: "de",
    locale: { language: "de" },
    callWS: async (nachricht) => {
      gerufen.push(nachricht);
      return ws(nachricht);
    },
    callService: async () => true,
  };
  flaeche.panel = { config: { daten } };
  return { flaeche, gerufen };
}

const inhalt = (flaeche) => flaeche.shadowRoot.children.find((kind) => !kind.classList.contains("schleier") && kind.tagName !== "STYLE");
const befund = {};

// --- Neuaufbau: Hörer am Schattenbaum und das Stylesheet --------------------
{
  const { flaeche } = bauen();
  for (let runde = 0; runde < 5; runde++) {
    flaeche._gebaut = false;
    flaeche._zeichnen();
  }
  befund.klickhoererNachFuenfAufbauten = flaeche.shadowRoot.hoererZahl("click");
  befund.stilknoten = flaeche.shadowRoot.children.filter((kind) => kind.tagName === "STYLE").length;
  befund.geteilteBoegen = flaeche.shadowRoot.adoptedStyleSheets.length;
  const zweite = bauen().flaeche;
  befund.bogenGeteilt = zweite.shadowRoot.adoptedStyleSheets[0] === flaeche.shadowRoot.adoptedStyleSheets[0];
}

// --- Gestapelt wird mit eingetragenen Werten und nur nach einem Neuaufbau ---
{
  const { flaeche } = bauen({ reiter: "uebersicht" });
  const folge = [];
  const werte = flaeche._aktualisieren;
  flaeche._aktualisieren = function eintragen() { folge.push("werte"); return werte.call(this); };
  flaeche._stapelBeginnen = () => folge.push("stapeln");
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._zeichnen();
  befund.stapelfolge = [...folge];
}

// --- Gleiche Daten lösen keinen Neuaufbau aus -------------------------------
{
  const { flaeche } = bauen({ ws: async () => JSON.parse(JSON.stringify(DATEN)) });
  await abwarten();
  const knoten = inhalt(flaeche);
  await flaeche._datenHolen();
  flaeche.panel = { config: { daten: DATEN } };
  await abwarten();
  befund.neuaufbauBeiGleichenDaten = inhalt(flaeche) !== knoten;
}

// --- Zustandsmeldungen: nur gelesene Entitäten, gebündelt je Bild -------------
{
  const { flaeche } = bauen();
  let durchlaeufe = 0;
  const alt = flaeche._aktualisieren.bind(flaeche);
  flaeche._aktualisieren = () => {
    durchlaeufe++;
    alt();
  };
  const hass = flaeche._hass;
  flaeche._gelesen.add("sensor.aussen");
  const mit = (zustaende) => ({ ...hass, states: { ...hass.states, ...zustaende } });
  flaeche.hass = mit({ "sensor.fremd": { state: "1", attributes: {} } });
  zeit.zeitLaufenLassen();
  befund.durchlaeufeBeiFremderEntitaet = durchlaeufe;
  flaeche.hass = mit({ "sensor.aussen": { state: "6", attributes: {} } });
  flaeche.hass = mit({ "sensor.aussen": { state: "7", attributes: {} } });
  zeit.zeitLaufenLassen();
  befund.durchlaeufeBeiGelesenerEntitaet = durchlaeufe;
}

// --- Abbau: Zeitgeber und offener Speicherauftrag --------------------------
{
  const { flaeche, gerufen } = bauen();
  let nachgefasst = 0;
  flaeche._zeitgeber(() => nachgefasst++, 5000);
  flaeche._takt(() => nachgefasst++, 1000);
  await abwarten();
  flaeche._anordnungSichern("uebersicht", { karten: ["a"] });
  flaeche.disconnectedCallback();
  zeit.zeitLaufenLassen();
  await abwarten();
  befund.zeitgeberNachAbbau = nachgefasst;
  befund.gespeichertBeimAbbau = gerufen.filter((n) => n.type === "heatnexus/anordnung/setzen").length;
}

// --- Anordnung: zwei Reiter kurz nacheinander -------------------------------
{
  const geschrieben = async (danach) => {
    const { flaeche, gerufen } = bauen();
    await abwarten();
    flaeche._anordnungSichern("uebersicht", { spalten: 3 });
    danach(flaeche);
    zeit.zeitLaufenLassen();
    await abwarten();
    return gerufen.filter((n) => n.type.startsWith("heatnexus/anordnung/")).map((n) => `${n.type.split("/")[2]} ${n.reiter}`);
  };
  befund.zweiReiter = await geschrieben((flaeche) => flaeche._anordnungSichern("wartung", { spalten: 1 }));
  befund.gleicherReiter = await geschrieben((flaeche) => flaeche._anordnungSichern("uebersicht", { spalten: 1 }));
  befund.andererZurueckgesetzt = await geschrieben((flaeche) => flaeche._zuruecksetzen("wartung"));
  befund.selbstZurueckgesetzt = await geschrieben((flaeche) => flaeche._zuruecksetzen("uebersicht"));
}

// --- Fenster: Gerüst, Neuaufbau, Escape, Abbau ------------------------------
{
  const { flaeche } = bauen();
  const ausloeser = flaeche.shadowRoot.querySelector("button");
  ausloeser.focus();
  flaeche._erklaeren("Heizgrenze", "Ab dieser Außentemperatur heizt der Kreis.");
  const schleier = () => flaeche.shadowRoot.querySelectorAll(".schleier");
  document.ausloesen("keydown", { key: "Escape" });
  befund.fokusZurueck = flaeche.shadowRoot.activeElement === ausloeser;
  flaeche._erklaeren("Heizgrenze", "Ab dieser Außentemperatur heizt der Kreis.");
  const fenster = flaeche.shadowRoot.querySelector(".dialog");
  befund.fensterRolle = [fenster.getAttribute("role"), fenster.getAttribute("aria-modal")];
  befund.fensterBeschriftet = Boolean(fenster.getAttribute("aria-labelledby"));
  flaeche._gebaut = false;
  flaeche._zeichnen();
  befund.fensterNachNeuaufbau = schleier().length;
  document.ausloesen("keydown", { key: "Escape" });
  befund.fensterNachEscape = schleier().length;
  befund.tastenhoerer = document.hoererZahl("keydown");
  flaeche._erklaeren("A", "B");
  flaeche.disconnectedCallback();
  befund.fensterNachAbbau = schleier().length;
  befund.tastenhoererNachAbbau = document.hoererZahl("keydown");
}

// --- Reiter und Werkzeugmenü per Tastatur ------------------------------------
{
  const { flaeche } = bauen();
  const wurzel = flaeche.shadowRoot;
  const reiter = [...wurzel.querySelector(".reiter").children];
  befund.reiterTabindex = reiter.map((taste) => taste.getAttribute("tabindex"));
  befund.reiterSteuernFlaeche = Boolean(reiter[0].getAttribute("aria-controls"));
  befund.flaecheBeschriftet = wurzel.querySelectorAll('[role="tabpanel"]').length;
  const aktiv = reiter.findIndex((taste) => taste.getAttribute("aria-selected") === "true");
  reiter[aktiv].focus();
  wurzel.querySelector(".reiter").ausloesen("keydown", { key: "ArrowRight", target: reiter[aktiv] });
  befund.pfeilFokus = reiter.indexOf(wurzel.activeElement) === (aktiv + 1) % reiter.length;

  const huelle = wurzel.querySelector(".werkzeuge");
  const taste = huelle.querySelector("button");
  taste.ausloesen("click", { detail: 0 });
  const liste = huelle.querySelector(".werkzeugliste");
  befund.menueOffen = !liste.hidden;
  befund.menueFokus = wurzel.activeElement === liste.children[0];
  huelle.ausloesen("keydown", { key: "Escape", target: liste.children[0] });
  befund.menueNachEscape = [liste.hidden, wurzel.activeElement === taste];
}

// --- Beim Anordnen folgt der Fokus der Karte; zwei Namen unterscheiden sich nur in der Ziffer ---
{
  const { flaeche: ordnen } = bauen();
  await abwarten();
  const mitTastatur = (knoten) => {
    knoten.matches = (wahl) => wahl === ":focus-visible";
    knoten.focus();
    return knoten;
  };
  ordnen._anlageIndex = 0;
  ordnen._anordnen = true;
  ordnen._reiterKarten = () => ({
    karten: ["Puffer", "Heizkreis 1", "Heizkreis 2"].map((titel) => ({ id: titel, titel, knoten: document.createElement("div") })),
  });
  ordnen._gebaut = false;
  ordnen._zeichnen();
  const name = () => ordnen.shadowRoot.activeElement && ordnen.shadowRoot.activeElement.getAttribute("aria-label");
  const griff = (text) => ordnen.shadowRoot.querySelectorAll("button").find((taste) => taste.getAttribute("aria-label") === text);
  // Die Attrappe rollt nicht; gemerkt wird, was ins Bild geholt wird: erst die Hülle, dann die Taste.
  const gerollt = [];
  Object.getPrototypeOf(document).scrollIntoView = function (wie) {
    gerollt.push([this.dataset.kennung || this.dataset.griff, wie.block, wie.behavior || "auto"].join("|"));
  };
  const enter = () => {
    mitTastatur(ordnen.shadowRoot.activeElement).ausloesen("click", { detail: 0 });
    return name();
  };
  const druecken = (text, mal) => {
    mitTastatur(griff(text));
    return Array.from({ length: mal }, enter);
  };
  befund.fokusAnordnen = {
    vorn: druecken("Nach vorn: Heizkreis 2", 2),
    hinten: druecken("Nach hinten: Heizkreis 2", 2),
    breiter: druecken("Breiter: Puffer", 3),
    schmaler: druecken("Schmaler: Puffer", 3),
    auge: druecken("Ausblenden: Heizkreis 1", 2),
  };
  befund.fokusReiter = {
    links: druecken("Nach links: Steuerung", 2),
    auge: druecken("Ausblenden: Verlauf", 2),
  };
  befund.insBild = {
    mitte: gerollt.slice(0, 2),
    rand: gerollt.slice(2, 4),
    reiter: gerollt.slice(-2),
  };
  gerollt.length = 0;
  griff("Nach vorn: Heizkreis 1").focus();
  griff("Nach vorn: Heizkreis 1").ausloesen("click", { detail: 1 });
  befund.fokusAnordnen.maus = name();
  befund.insBild.maus = gerollt.length;
  delete Object.getPrototypeOf(document).scrollIntoView;
}

// --- Der Fokus nach einem Neuaufbau, nach dem Menü und in der Rückfrage -------
{
  const mitTastatur = (knoten) => {
    knoten.matches = (wahl) => wahl === ":focus-visible";
    knoten.focus();
    return knoten;
  };
  const { flaeche } = bauen();
  flaeche._anlageIndex = 0;
  const wurzel = flaeche.shadowRoot;
  const neu = () => {
    flaeche._gebaut = false;
    flaeche._zeichnen();
  };
  const inhaltAlt = flaeche._anlagenInhalt;
  const mitZeilen = (werte) => {
    flaeche._anlagenInhalt = function (...angaben) {
      const kasten = inhaltAlt.apply(this, angaben);
      werte.forEach((wert) => {
        const zeile = document.createElement("div");
        zeile.setAttribute("role", "button");
        zeile.textContent = `Vorlauf ${wert} °C`;
        kasten.appendChild(zeile);
      });
      return kasten;
    };
    neu();
  };
  const alsText = () => wurzel.activeElement && (wurzel.activeElement.textContent || wurzel.activeElement.title);
  const vorlauf = () => wurzel.querySelectorAll("div").filter((e) => e.getAttribute("role") === "button" && e.textContent.startsWith("Vorlauf"));
  mitZeilen(["30,5", "40,5"]);
  const ergebnis = {};
  mitTastatur(vorlauf()[1]);
  mitZeilen(["31,0", "41,0"]);
  ergebnis.gleicheStelle = alsText();
  mitTastatur(wurzel.activeElement || vorlauf()[1]);
  mitZeilen([]);
  ergebnis.weg = wurzel.activeElement === wurzel.querySelector(".reiter").querySelector('[aria-selected="true"]');
  mitZeilen(["30,5"]);
  vorlauf()[0].focus();
  neu();
  ergebnis.maus = wurzel.activeElement === null;

  // Der Auslöser verschwindet hinter dem Fenster durch einen Neuaufbau.
  mitTastatur(vorlauf()[0]);
  flaeche._erklaeren("Heizgrenze", "Ab dieser Außentemperatur heizt der Kreis.");
  mitZeilen(["32,0"]);
  document.ausloesen("keydown", { key: "Escape" });
  ergebnis.nachFenster = alsText();

  const huelle = wurzel.querySelector(".werkzeuge");
  huelle.querySelector("button").ausloesen("click", { detail: 0 });
  huelle.querySelector(".werkzeugliste").children[1].ausloesen("click");
  ergebnis.darstellungOffen = wurzel.querySelectorAll(".schleier").length;
  document.ausloesen("keydown", { key: "Escape" });
  ergebnis.nachMenue = wurzel.activeElement === wurzel.querySelector(".werkzeuge").querySelector("button");

  // Werte und Übersetzung kommen erst nach dem Aufbau in die Elemente.
  mitZeilen(["30,5", "40,5"]);
  const einsetzen = flaeche._aktualisieren;
  flaeche._aktualisieren = function (...angaben) {
    einsetzen.apply(this, angaben);
    const zeile = vorlauf()[1];
    if (zeile) zeile.textContent = "Betriebswahl Eco";
  };
  neu();
  mitTastatur(wurzel.querySelectorAll("div").find((e) => e.textContent === "Betriebswahl Eco" && e.getAttribute("role") === "button"));
  neu();
  ergebnis.spaeterText = alsText();
  flaeche._aktualisieren = einsetzen;
  befund.fokusHalten = ergebnis;

  const kasten = inhalt(flaeche);
  kasten.querySelector(".leiste").offsetHeight = 180;
  flaeche._reiterZeigen(kasten, 0);
  befund.leistenhoehe = kasten.style["--hn-leiste"];

  flaeche._bestaetigen("Reinigung erledigt", "Zähler wirklich zurücksetzen?");
  const fenster = wurzel.querySelector(".dialog");
  const frage = fenster.querySelector(".dialog-text");
  let gehalten = 0;
  const enter = (repeat) => document.ausloesen("keydown", { key: "Enter", repeat, preventDefault: () => (gehalten += 1) });
  enter(false);
  const nachEinem = gehalten;
  enter(true);
  befund.rueckfrage = {
    frageVerbunden: Boolean(frage.id) && fenster.getAttribute("aria-describedby") === frage.id,
    enter: nachEinem,
    enterGehalten: gehalten,
  };
  document.ausloesen("keydown", { key: "Escape" });
}

// --- Menütaste ---------------------------------------------------------------
{
  const { flaeche } = bauen();
  const taste = () => flaeche.shadowRoot.querySelector(".menue-taste").style.display || "";
  const ergebnis = { breit: (flaeche._aktualisieren(), taste()) };
  flaeche.narrow = true;
  zeit.zeitLaufenLassen();
  ergebnis.schmal = taste();
  flaeche.narrow = false;
  flaeche.hass = { ...flaeche._hass, dockedSidebar: "always_hidden" };
  zeit.zeitLaufenLassen();
  ergebnis.versteckteLeiste = taste();
  befund.menuetaste = ergebnis;
}

// --- Nach einem Dialog von Home Assistant neu zeichnen -----------------------
{
  const { flaeche } = bauen();
  flaeche.isConnected = true;
  zeit.zeitLaufenLassen();
  const umriss = () => flaeche.style.getPropertyValue("transform");
  const schliessen = () => zeit.fenster.ausloesen("dialog-closed", { detail: { dialog: "ha-more-info-dialog" } });
  schliessen();
  const ergebnis = { gleichDanach: umriss() };
  zeit.bilderLaufenLassen();
  ergebnis.zweiBilderSpaeter = umriss();
  flaeche._erklaeren("A", "B");
  schliessen();
  ergebnis.beiEigenemFenster = umriss();
  const vorher = zeit.fenster.hoererZahl("dialog-closed");
  flaeche.disconnectedCallback();
  ergebnis.hoererNachAbbau = vorher - zeit.fenster.hoererZahl("dialog-closed");
  befund.nachDialog = ergebnis;
}

// --- Nach der Rückkehr der App neu zeichnen ---------------------------------
{
  const { flaeche } = bauen();
  flaeche.isConnected = true;
  zeit.zeitLaufenLassen();
  const umriss = () => flaeche.style.getPropertyValue("transform");
  const ergebnis = {};
  document.visibilityState = "hidden";
  document.ausloesen("visibilitychange");
  ergebnis.beimVerstecken = umriss();
  document.visibilityState = "visible";
  document.ausloesen("visibilitychange");
  ergebnis.beimZeigen = umriss();
  zeit.bilderLaufenLassen();
  ergebnis.zweiBilderSpaeter = umriss();
  zeit.fenster.ausloesen("pageshow");
  ergebnis.nachPageshow = umriss();
  zeit.bilderLaufenLassen();
  const vorher = document.hoererZahl("visibilitychange");
  flaeche.disconnectedCallback();
  ergebnis.hoererNachAbbau = vorher - document.hoererZahl("visibilitychange");
  befund.nachRueckkehr = ergebnis;
}

// --- Namen aus der Anlage werden nicht übersetzt -----------------------------
{
  const { flaeche } = bauen({ texte: { Wohnhaus: "Residence", Hilfe: "Help" } });
  const knoepfe = flaeche.shadowRoot.querySelector(".waehler").children.map((taste) => taste.textContent);
  befund.anlagenNamen = knoepfe;
}

// --- Ein neues Element nach dem Seitenwechsel: Lage und Neuzeichnen ----------
// Home Assistant baut beim Zurückkehren auf die Seite ein neues Element.
{
  const alt = bauen({ reiter: "befund" }).flaeche;
  alt._anlageIndex = 1;
  alt._gebaut = false;
  alt._zeichnen();
  zeit.zeitLaufenLassen();
  const neu = new klasse();
  befund.lageNachSeitenwechsel = { reiter: neu._reiter, anlage: neu._anlageIndex };

  const { flaeche } = bauen();
  flaeche.isConnected = true;
  const umriss = () => flaeche.style.getPropertyValue("transform");
  const ergebnis = { gleichNachAufbau: umriss() };
  zeit.einBild();
  ergebnis.erstesBild = umriss();
  zeit.bilderLaufenLassen();
  ergebnis.danach = umriss();
  befund.nachErstemAufbau = ergebnis;

  const gemerkt = globalThis.sessionStorage;
  const sperre = () => {
    throw new Error("gesperrt");
  };
  globalThis.sessionStorage = { getItem: sperre, setItem: sperre };
  const gesperrt = bauen({ reiter: "befund" }).flaeche;
  befund.gesperrterSpeicher = { reiter: new klasse()._reiter, gebaut: Boolean(inhalt(gesperrt)) };
  globalThis.sessionStorage = gemerkt;
}

// --- Anheben beim zweiten Aufbau, gemerkte Anlage außerhalb der Liste, Reiterausrichtung ---
{
  const { flaeche } = bauen();
  flaeche.isConnected = true;
  zeit.bilderLaufenLassen();
  const umriss = () => flaeche.style.getPropertyValue("transform");
  flaeche._gebaut = false;
  flaeche._zeichnen();
  zeit.einBild();
  befund.zweiterAufbauHebtAn = umriss();
  zeit.bilderLaufenLassen();

  globalThis.sessionStorage.setItem("heatnexus.lage", JSON.stringify({ reiter: "hilfe", anlage: 7 }));
  befund.anlageNachZuGrosserLage = bauen().flaeche._anlageIndex;

  const ausrichten = klasse.prototype._reiterZeigen;
  let aufrufe = 0;
  klasse.prototype._reiterZeigen = function (...werte) {
    aufrufe++;
    return ausrichten.apply(this, werte);
  };
  const gezaehlt = bauen().flaeche;
  gezaehlt.isConnected = true;
  zeit.bilderLaufenLassen();
  klasse.prototype._reiterZeigen = ausrichten;
  befund.reiterAusrichtungen = aufrufe;
}

// --- Öffnen: ein Aufbau mit Anordnung und Linienwahl, ohne auf sie angewiesen zu sein ---
{
  const oeffnen = async (nebenbei) => {
    const aufbauen = klasse.prototype._aufbauen;
    const { flaeche } = bauen({
      daten: null,
      ws: ({ type }) => (type === "heatnexus/panel_daten" ? JSON.parse(JSON.stringify(DATEN)) : nebenbei(type)),
    });
    const stand = { aufbauten: 0 };
    flaeche._aufbauen = function () {
      stand.aufbauten++;
      return aufbauen.call(this);
    };
    await abwarten();
    await abwarten();
    return { flaeche, stand };
  };
  const spaeter = async (antwort) => {
    for (let runde = 0; runde < 5; runde++) await Promise.resolve();
    return antwort;
  };
  const wahl = (type) =>
    type === "heatnexus/anordnung" ? { hilfe: { spalten: 1 } } : type === "frontend/get_user_data" ? { value: { "Haus 1|24": [] } } : {};
  const ergebnis = {};

  const beide = await oeffnen((type) => spaeter(wahl(type)));
  ergebnis.beideDa = [beide.stand.aufbauten, beide.flaeche._anordnung.hilfe?.spalten, Boolean(beide.flaeche._linien)];

  const fehler = await oeffnen(async (type) => {
    if (type === "heatnexus/anordnung") throw new Error("kaputt");
    return {};
  });
  ergebnis.fehler = fehler.stand.aufbauten;

  let nachreichen;
  const haengt = await oeffnen((type) =>
    type === "heatnexus/anordnung" ? new Promise((weiter) => (nachreichen = weiter)) : {}
  );
  const vorFrist = haengt.stand.aufbauten;
  zeit.zeitBis(250);
  await abwarten();
  const nachFrist = haengt.stand.aufbauten;
  nachreichen(wahl("heatnexus/anordnung"));
  await abwarten();
  ergebnis.haengt = [vorFrist, nachFrist, haengt.stand.aufbauten, haengt.flaeche._anordnung.hilfe?.spalten];

  const verlassen = await oeffnen((type) => (type === "heatnexus/anordnung" ? new Promise(() => {}) : {}));
  verlassen.flaeche.disconnectedCallback();
  await abwarten();
  const beimVerlassen = verlassen.stand.aufbauten;
  verlassen.flaeche.connectedCallback();
  ergebnis.rueckkehr = [beimVerlassen, verlassen.stand.aufbauten];
  befund.oeffnen = ergebnis;
}

// --- Eine späte Antwort weckt ein verlassenes Panel nicht ------------------
{
  let antworten;
  const { flaeche } = bauen({
    ws: ({ type }) =>
      type === "heatnexus/panel_daten" ? new Promise((weiter) => (antworten = weiter)) : Promise.resolve({}),
  });
  await abwarten();
  flaeche.disconnectedCallback();
  const vorher = zeit.fenster.hoererZahl("dialog-closed");
  antworten({ anlagen: [...DATEN.anlagen, anlage("Werkstatt", "c")] });
  await abwarten();
  befund.hoererNachSpaeterAntwort = zeit.fenster.hoererZahl("dialog-closed") - vorher;
}

{
  let antworten;
  const { flaeche, gerufen } = bauen({
    ws: ({ type }) =>
      type === "heatnexus/service/oeffnen" ? new Promise((weiter) => (antworten = weiter)) : Promise.resolve({}),
  });
  await abwarten();
  flaeche._ebeneDirekt({ anlage: DATEN.anlagen[0], teil: { kennung: "g1", name: "Kessel" } });
  flaeche.disconnectedCallback();
  gerufen.length = 0;
  antworten({ rest_s: 600, rest_spaetestens_s: 3600, ebene: "info", bereiche: [], liest: false });
  await abwarten();
  befund.ebeneNachVerlassen = { offen: !!flaeche._ebene, gerufen: gerufen.map((ruf) => ruf.type) };
}

process.stdout.write(JSON.stringify(befund, null, 2));
