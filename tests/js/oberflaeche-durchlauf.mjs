/**
 * Die Oberfläche einmal komplett aufbauen – in Node, ohne Browser.
 *
 * Aufruf: `node oberflaeche-durchlauf.mjs <panel.js> <daten.json>`
 *
 * Die Aufteilung kommt aus der **echten** Serverseite (`panel/daten.py`), der
 * Test schreibt sie vorher als JSON heraus. Damit prüft dieser Durchlauf
 * beides zugleich: dass der Browser mit dem umgeht, was der Server liefert.
 *
 * Ausgegeben wird eine Bilanz je Reiter. Ein Fehler beim Aufbau bricht den
 * Lauf ab – genau darum geht es.
 */

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadDaten] = process.argv.slice(2);
const zeit = browserAttrappe();

/** Text eines Knotens, ohne Rand. */
const text = (knoten) => String((knoten && knoten.textContent) || "").trim();

/** Die Wahlfelder der Zeitprogramme: gezeigtes Programm und Namen in der Liste. */
const programmwahlen = (wurzel) => [...wurzel.querySelectorAll(".zp-wahl")].map((wahl) => ({
  gezeigt: wahl.value,
  liste: [...wahl.querySelectorAll("option")].map(text),
}));

/** Namen der Zeitprogramme, in der Wahl wie im Kopf, in der Reihenfolge auf der Seite. */
const programmNamen = (wurzel) => [
  ...programmwahlen(wurzel).flatMap((wahl) => wahl.liste),
  ...[...wurzel.querySelectorAll(".zp-programmname")].map(text),
];

/** Die Programme, deren geltender Wert groß dasteht. */
const geltendeProgramme = (wurzel) =>
  [...wurzel.querySelectorAll(".zp-geltend")].map((zeile) => zeile.dataset.programm).filter(Boolean);

/** Wert und Zusatz jeder Zeile „Was gilt“. */
const geltendTexte = (wurzel) => [...wurzel.querySelectorAll(".zp-geltend")].map((zeile) =>
  [zeile.querySelector("b"), zeile.querySelector("span")].map(text));

/** Karten, deren Titel „Heute“ lautet. */
const heuteKarten = (wurzel) =>
  [...wurzel.querySelectorAll(".karte")].filter((karte) => text(karte.querySelector("h2")) === "Heute").length;

const daten = JSON.parse(readFileSync(pfadDaten, "utf-8"));

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
if (!klasse) throw new Error("Die Oberfläche hat kein Element angemeldet");

// ---------------------------------------------------------------------------
// Zustände: zu jeder Entität, die in der Aufteilung vorkommt, einen Wert
// ---------------------------------------------------------------------------
const entitaeten = new Set();
const sammeln = (wert) => {
  if (Array.isArray(wert)) return wert.forEach(sammeln);
  if (!wert || typeof wert !== "object") return;
  Object.entries(wert).forEach(([schluessel, inhalt]) => {
    if (typeof inhalt === "string" && /^[a-z_]+\.[a-z0-9_]+$/.test(inhalt)) entitaeten.add(inhalt);
    else sammeln(inhalt);
    if (schluessel === "entity" && typeof inhalt === "string") entitaeten.add(inhalt);
  });
};
sammeln(daten);

const zeitprogramme = new Set(
  (daten.anlagen || []).flatMap((anlage) => (anlage.zeitprogramme || []).map((p) => p.entity))
);

// Werte, die nur über null etwas bedeuten – die Wärmeanforderung des
// Pumpen-/Relaismoduls. Sie stehen im Durchlauf auf null, damit sich prüfen
// lässt, dass dort dann ein Strich steht.
const ohneAnforderung = new Set(
  (daten.anlagen || []).flatMap((anlage) =>
    (anlage.kennwerte || []).filter((k) => k.ersatz_unter_null).map((k) => k.entity)
  )
);

const states = {};
entitaeten.forEach((entity) => {
  const bereich = entity.split(".")[0];
  states[entity] = {
    entity_id: entity,
    state: bereich === "binary_sensor" || bereich === "switch" ? "on" : "21.5",
    attributes: {
      friendly_name: entity,
      unit_of_measurement: "°C",
      options: ["Standby", "Programm 1", "Heizbetrieb"],
      temperature: 21.5,
      current_temperature: 20.8,
      target_temp_step: 0.5,
      preset_mode: "1",
      preset_modes: ["0", "1", "2"],
      hvac_action: "heating",
      override_aktiv: false,
      override_restzeit_min: 0,
      stoerung_aktiv: false,
      meldungen: [{ code: 346, kind: "Fehler", text: "Verkleidungstür offen", info: "schließen" }],
    },
  };
  if (ohneAnforderung.has(entity)) states[entity].state = "0";
  if (zeitprogramme.has(entity)) {
    states[entity].state = "täglich: 06:00→21°";
    states[entity].attributes.blocks = [
      {
        weekdays: ["Mo", "Tu", "We", "Th", "Fr"],
        switchPoints: [
          { time: "06:00", value: 21 },
          { time: "22:00", value: 16 },
        ],
      },
      { weekdays: ["Sa", "Su"], switchPoints: [{ time: "07:30", value: 21 }] },
    ];
  }
});

const gerufeneDienste = [];
const dienstAufrufe = [];
const hass = {
  states,
  callWS: async () => {
    throw new Error("kein Server im Test");
  },
  callService: async (bereich, dienst, angaben, ziel) => {
    gerufeneDienste.push(`${bereich}.${dienst}`);
    dienstAufrufe.push({ dienst: `${bereich}.${dienst}`, angaben, ...(ziel ? { ziel } : {}) });
    return true;
  },
  formatEntityState: (zustand) => `${zustand.state} °C`,
};

// ---------------------------------------------------------------------------
// Aufbau je Reiter
// ---------------------------------------------------------------------------
const flaeche = new klasse();
flaeche.hass = hass;
flaeche.panel = { config: { daten } };

// Die Betriebswahl steht auf einem der Programme – genau dessen Karte soll
// sich im Reiter Zeitprogramme abheben.
if (states["select.betriebswahl"]) states["select.betriebswahl"].state = "Programm 1";

// Eine anstehende Störung, damit die Störungskarte ihre Zeilen zeigt.
if (states["sensor.meldung_klartext"]) states["sensor.meldung_klartext"].attributes.stoerung_aktiv = true;

// Der Störspeicher: ein erledigter Eintrag und darunter ein älterer, der noch anliegt.
const STOERSPEICHER = [
  { id: 156, code: 346, symbol: "E", art: "Fehler", text: "Verkleidungstür offen", geraet: "PuroWIN",
    aktiv: false, status: "receipted", zuerst: "2026-10-14T21:41:00+02:00", zuruecksetzbar: false, quittierbar: false, loeschbar: true },
  { id: 155, code: 346, symbol: "E", art: "Fehler", text: "Verkleidungstür offen", geraet: "PuroWIN",
    aktiv: true, status: "new", zuerst: "2026-10-14T21:40:34+02:00", zuruecksetzbar: false, quittierbar: true, loeschbar: false },
];
const ANLIEGEND = STOERSPEICHER[1];

/** Die Texte aller Blätter eines Baums, ohne Stil. */
const blaetter = (knoten, ablage = []) => {
  if (knoten.tagName === "STYLE" || knoten.tagName === "SCRIPT") return ablage;
  if (!knoten.children.length) {
    const text = String(knoten.textContent || "").trim();
    if (text) ablage.push(text);
    return ablage;
  }
  knoten.children.forEach((kind) => blaetter(kind, ablage));
  return ablage;
};

const bilanz = {};
const REITER = ["uebersicht", "steuerung", "wartung", "verlauf", "zeitprogramme"];
REITER.forEach((reiter) => {
  flaeche._reiter = reiter;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._aktualisieren();
  const zeilen = flaeche.shadowRoot.querySelectorAll(".zeile");
  bilanz[reiter] = {
    karten: flaeche.shadowRoot.querySelectorAll(".karte").length,
    titel: [...flaeche.shadowRoot.querySelectorAll(".kartenkopf")].map((kopf) =>
      String(kopf.textContent || "").trim()
    ),
    bindungen: flaeche._bindungen.length,
    // Zahlen vor einer Einheit, wie sie dastehen; das Dezimalzeichen folgt der Sprache der Anlage.
    // Der Istwert einer Kachel steht getrennt von seiner Einheit.
    zahlen: [
      ...blaetter(flaeche.shadowRoot),
      ...[...flaeche.shadowRoot.querySelectorAll(".kreiskachel-wert")].map((wert) => String(wert.textContent)),
    ].filter((t) => /^[-−+]?\d+([.,]\d+)?[ \u202f]?(°C|K|%|min|h)/.test(t)),
    // Die hervorgehobene Karte: das Programm, auf dem die Betriebswahl steht.
    // Einfache Wähler, keine zusammengesetzten – mehr kann die DOM-Attrappe nicht.
    aktiveKarten: [...flaeche.shadowRoot.querySelectorAll(".karte")]
      .filter((karte) => karte.classList.contains("aktiv"))
      .map((karte) => {
        // Die Überschrift, nicht den ganzen Kopf: daneben steht das Fragezeichen.
        const ueberschrift = karte.querySelector("h2");
        return text(ueberschrift);
      }),
    zeilen: zeilen.length,
    versteckteZeilen: zeilen.filter((zeile) => zeile.hidden).length,
    // Statt zu verschwinden steht in der Zeile jetzt ein Strich.
    ohneAnforderung: [...flaeche.shadowRoot.querySelectorAll(".wert")].filter(
      (knoten) => String(knoten.textContent || "").trim() === "–"
    ).length,
    // Zeitprogramme: groß der geltende Wert, die übrigen Programme im Aufklappfeld.
    aktiveProgramme: geltendeProgramme(flaeche.shadowRoot),
    geltend: geltendTexte(flaeche.shadowRoot),
    programmwahlen: programmwahlen(flaeche.shadowRoot),
    programmNamen: programmNamen(flaeche.shadowRoot),
    listenzeilen: flaeche.shadowRoot.querySelectorAll(".zp-listenzeile").length,
    achsen: flaeche.shadowRoot.querySelectorAll(".zp-achse").length,
    spurwerte: [...flaeche.shadowRoot.querySelectorAll(".zp-stueck")].map(text).filter(Boolean),
    oeffnenTasten: [...flaeche.shadowRoot.querySelectorAll(".zp-taste")].filter((taste) => text(taste) === "Öffnen").length,
    heuteKarten: heuteKarten(flaeche.shadowRoot),
    // Eigene Tasten am Zahlenfeld – die Pfeile des Browsers sind abgeschaltet.
    zahlTasten: [...flaeche.shadowRoot.querySelectorAll(".zahl-feld")].map((feld) =>
      [...feld.children].map((teil) => (teil.className === "zahl-taste" ? text(teil) : teil.className))),
    // Unter der aktiven Störung steht die Handlungsempfehlung.
    abhilfe: [...flaeche.shadowRoot.querySelectorAll(".abhilfe")]
      .filter((knoten) => knoten.style.display !== "none")
      .map((knoten) => String(knoten.textContent || "").trim()),
    zahlFelder: [...flaeche.shadowRoot.querySelectorAll(".status-zeile")]
      .filter((zeile) => zeile.querySelector(".zahl-feld"))
      .map((zeile) => String(zeile.querySelector(".titel").textContent || "").trim()),
  };
});

// ---------------------------------------------------------------------------
// Werkzeugmenü der Kopfzeile
//
// „Einstellungen“ steht dort nur für Administratoren. Die Dashboard-Vorlage liegt
// auf jener Seite; hier zählt, dass ihr Fenster den Text zum Kopieren zeigt.
// ---------------------------------------------------------------------------
hass.user = { is_admin: true };
hass.callWS = async (anfrage) =>
  anfrage.type === "heatnexus/dashboard_yaml"
    ? { yaml: "title: Heizung\nviews: []\n" }
    : {};
flaeche._reiter = "uebersicht";
flaeche._gebaut = false;
flaeche._zeichnen();

const werkzeugliste = flaeche.shadowRoot.querySelector(".werkzeugliste");
bilanz.werkzeugmenueDa = !!werkzeugliste;
bilanz.werkzeugeZu = !!werkzeugliste && werkzeugliste.hidden === true;
bilanz.werkzeuge = werkzeugliste
  ? werkzeugliste.children.map((punkt) => String(punkt.textContent || "").trim())
  : [];
const werkzeugTaste = flaeche.shadowRoot
  .querySelector(".werkzeuge")
  .querySelector("button");
werkzeugTaste.ausloesen("click");
bilanz.werkzeugeOffen = werkzeugliste.hidden === false;

werkzeugTaste.ausloesen("click");
bilanz.werkzeugeNachKlickZu = werkzeugliste.hidden === true;
await flaeche._dashboardVorlageOeffnen();
const yamlFeld = flaeche.shadowRoot.querySelector(".yaml-feld");
bilanz.yamlImFenster = !!yamlFeld && String(yamlFeld.value || "").includes("views");
const yamlHinweis = yamlFeld && yamlFeld.parentElement.querySelector(".dialog-text");
bilanz.yamlHinweis = yamlHinweis ? String(yamlHinweis.textContent || "") : "";

// Ohne Verwalterrecht fehlt der Eintrag, das Anordnen bleibt.
hass.user = { is_admin: false };
flaeche._gebaut = false;
flaeche._zeichnen();
bilanz.werkzeugeOhneRecht = flaeche.shadowRoot
  .querySelector(".werkzeugliste")
  .children.map((punkt) => String(punkt.textContent || "").trim());
hass.user = { is_admin: true };

// ---------------------------------------------------------------------------
// Farbsatz des Schaubilds
//
// Die Zeichnung liegt als Daten-URL in einem `<img>` und erbt darin kein CSS.
// Beide Fassungen kommen deshalb mit; gewählt wird hier, bei jedem Abgleich.
// ---------------------------------------------------------------------------
flaeche._reiter = "uebersicht";
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();
// Zwei Schritte, weil die Attrappe nur einfache Wähler kennt.
const huelle = flaeche.shadowRoot.querySelector(".schaubild");
const schaubild = huelle ? huelle.querySelector("img") : null;
const beiDunkel = schaubild ? schaubild.src : null;
hass.themes = { darkMode: false };
flaeche._aktualisieren();
const beiHell = schaubild ? schaubild.src : null;
// Eine eigene Wahl schlägt das Erscheinungsbild: dunkles Bild trotz hellem HA.
flaeche._anordnung = { ...flaeche._anordnung, einstellungen: { farbsatz: "terrakotta" } };
flaeche._aktualisieren();
const beiTerrakotta = schaubild ? schaubild.src : null;
flaeche._anordnung = { ...flaeche._anordnung, einstellungen: { farbsatz: "dunkel" } };
flaeche._aktualisieren();
const beiWahlDunkel = schaubild ? schaubild.src : null;
flaeche._anordnung = { ...flaeche._anordnung, einstellungen: {} };
flaeche._aktualisieren();
bilanz.schaubild = {
  dunkel: beiDunkel,
  hell: beiHell,
  terrakotta: beiTerrakotta,
  wahlDunkel: beiWahlDunkel,
};

// Der Farbsatz färbt auch die Oberfläche, nicht nur das Bild: gesetzt werden
// die Variablen am Wirtselement.
flaeche._anordnung = { ...flaeche._anordnung, einstellungen: { farbsatz: "terrakotta" } };
flaeche._gebaut = false;
flaeche._zeichnen();
const beiWahl = flaeche.style.getPropertyValue("--hn-akzent");
flaeche._anordnung = { ...flaeche._anordnung, einstellungen: {} };
flaeche._gebaut = false;
flaeche._zeichnen();
bilanz.palette = { terrakotta: beiWahl, auto: flaeche.style.getPropertyValue("--hn-akzent") };

// Reiter lassen sich je Benutzer umordnen und ausblenden.
{
  const vorherAnordnung = flaeche._anordnung;
  const vorherWS = hass.callWS;
  const gesendet = [];
  hass.callWS = async (nachricht) => {
    gesendet.push(nachricht);
    return {};
  };
  await flaeche._anordnungHolen();
  const reiterfolge = () => flaeche.shadowRoot.querySelector(".reiter").children.map((t) => t.dataset.reiter);
  flaeche._anordnung = { ...flaeche._anordnung, einstellungen: { reiter_versteckt: ["hilfe"] } };
  flaeche._gebaut = false;
  flaeche._zeichnen();
  const ohneHilfe = reiterfolge();
  for (let i = 0; i < 5; i += 1) flaeche._reiterVerschieben("zeitprogramme", -1);
  const verschoben = reiterfolge();
  flaeche._reiterAusblenden("verlauf");
  bilanz.reiter = {
    ohneHilfe,
    verschoben,
    ausgeblendet: reiterfolge(),
    gesendet: gesendet.length ? gesendet[gesendet.length - 1].einstellungen : null,
  };
  hass.callWS = vorherWS;
  flaeche._anordnung = vorherAnordnung;
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

// Eine gewählte Farbe wird im Browser gemerkt: Die nächste Oberfläche steht
// damit vom ersten Aufbau an richtig, ohne auf die Einstellungen zu warten.
flaeche._darstellungSetzen({ farbsatz: "petrol" });
const zweite = new (customElements.get("heatnexus-panel"))();
bilanz.gemerkt = { gesetzt: window.localStorage.getItem("heatnexus.farbsatz"), beimAufbau: zweite._farbsatz() };

// Die Kopfzeile folgt der Wahl in „Darstellung“ und wird ebenso gemerkt.
{
  const marke = () => flaeche.shadowRoot.querySelector(".markenblock");
  const stand = () => ({ klasse: marke().className, unterzeile: Boolean(marke().querySelector(".unterzeile")) });
  const vorher = stand();
  flaeche._darstellungSetzen({ kopf: "schlicht" });
  const schlicht = stand();
  flaeche._darstellungSetzen({ kopf: "farbig" });
  const farbig = stand();
  flaeche._darstellungSetzen({ kopf: "farbig_schlicht" });
  const kurz = stand();
  const dritte = new (customElements.get("heatnexus-panel"))();
  bilanz.kopf = { vorher, schlicht, farbig, kurz, beimAufbau: dritte._kopfstil() };
  flaeche._darstellungSetzen({ kopf: "standard" });
}

// Die Seitenleiste öffnet das Zeichen selbst; auf Wunsch steht eine Menütaste davor.
{
  const wurzel = flaeche.shadowRoot;
  const kopfTasten = () => wurzel.querySelector(".kopfleiste").querySelectorAll(".menue-taste").map((t) => t.className);
  const gesendet = [];
  const vorherDispatch = flaeche.dispatchEvent;
  flaeche.dispatchEvent = (ereignis) => gesendet.push(ereignis.type);
  wurzel.querySelector(".zeichen-taste").ausloesen("click");
  const zeichen = kopfTasten();
  flaeche._darstellungSetzen({ menue: "taste" });
  const mitTaste = kopfTasten();
  wurzel.querySelector(".seitenleiste-taste").ausloesen("click");
  flaeche.dispatchEvent = vorherDispatch;
  bilanz.menue = { zeichen, mitTaste, gesendet };
  flaeche._darstellungSetzen({ menue: "zeichen" });
}

// Die Farben der Beschriftung stehen als Felder im Fenster; ein Klick zeigt die Wahl sofort.
{
  const wurzel = flaeche.shadowRoot;
  const vorher = wurzel.querySelectorAll(".schleier").length;
  flaeche._darstellungOeffnen();
  const fenster = wurzel.querySelectorAll(".schleier")[vorher];
  const leisten = fenster.querySelectorAll(".beschriftung-farben");
  const tasten = leisten[1].querySelectorAll(".beschriftung-farbe");
  const gedrueckt = () => tasten.filter((k) => k.getAttribute("aria-pressed") === "true").map((k) => k.dataset.wert);
  const anfangs = gedrueckt();
  tasten.find((k) => k.dataset.wert === "#ffd166").ausloesen("click");
  const warnung = fenster.querySelector(".beschriftung-warnung");
  const anfangsLesbar = warnung.hidden;
  const hintergrund = leisten[0].querySelectorAll(".beschriftung-farbe");
  hintergrund.find((k) => k.dataset.wert === "#ffffff").ausloesen("click");
  tasten.find((k) => k.dataset.wert === "#ffffff").ausloesen("click");
  const gleich = warnung.hidden;
  tasten.find((k) => k.dataset.wert === "#0a0e13").ausloesen("click");
  const dunkelAufHell = warnung.hidden;
  tasten.find((k) => k.dataset.wert === "#ffd166").ausloesen("click");
  const nachKlick = gedrueckt();
  const vorschau = flaeche._beschriftung().schrift;
  const eigenes = leisten[1].querySelector(".beschriftung-eigene");
  const gewaehltVorher = eigenes.classList.contains("gewaehlt");
  const eingabe = eigenes.querySelector("input");
  eingabe.value = "#123456";
  eingabe.ausloesen("change");
  const zurueck = fenster.querySelector(".beschriftung-zurueck");
  bilanz.beschriftungFarben = {
    eigenesFeld: {
      symbol: eigenes.querySelector("ha-icon").getAttribute("icon"),
      gewaehltVorher,
      gewaehltDanach: eigenes.classList.contains("gewaehlt"),
      farbe: eigenes.style["--eigene-farbe"],
      titel: eigenes.title,
    },
    knopf: String(zurueck.textContent),
    warnung: { anfangsLesbar, gleich, dunkelAufHell },
    name: { titel: tasten[2].title, aria: tasten[2].getAttribute("aria-label") },
    leisten: leisten.length,
    eigene: leisten.map((l) => l.querySelectorAll(".beschriftung-eigene").length),
    anfangs,
    nachKlick,
    vorschau,
  };
  fenster.querySelector(".dialog-leiste").querySelector(".dialog-taste").ausloesen("click");
}

// Das Fenster „Darstellung“ zeigt je Einstellung Vorschaukacheln; ein Klick zeigt die Wahl sofort als Vorschau.
{
  const wurzel = flaeche.shadowRoot;
  const vorher = wurzel.querySelectorAll(".schleier").length;
  flaeche._darstellungOeffnen();
  const fenster = wurzel.querySelectorAll(".schleier")[vorher];
  const gruppen = fenster.querySelectorAll(".darstellung-wahl");
  const gedrueckt = () =>
    gruppen.map((g) => g.querySelectorAll(".darstellung-muster").filter((k) => k.getAttribute("aria-pressed") === "true").map((k) => k.dataset.wert));
  const anfangs = gedrueckt();
  gruppen[2].querySelectorAll(".darstellung-muster").find((k) => k.dataset.wert === "farbig").ausloesen("click");
  const nachKlick = gedrueckt();
  const kopfNachKlick = flaeche._kopfstil();
  const [schliessen, uebernehmen] = fenster.querySelector(".dialog-leiste").querySelectorAll(".dialog-taste");
  const beimOeffnen = {
    fokusOhneScrollen: !!(schliessen._fokusOptionen && schliessen._fokusOptionen.preventScroll),
    oben: fenster.querySelector(".dialog").scrollTop === 0,
  };
  const leiste = () => ({ text: String(schliessen.textContent), rot: schliessen.classList.contains("verwerfen"), uebernehmen: !uebernehmen.hidden });
  const leisteNachKlick = leiste();
  // Das Mausrad bleibt im Fenster: am Ende der Liste und neben dem Fenster scrollt die Seite dahinter nicht.
  const rahmen = fenster.querySelector(".dialog");
  Object.assign(rahmen, { scrollHeight: 1000, clientHeight: 500, scrollTop: 500 });
  const innen = gruppen[0];
  const gesperrt = (ziel, deltaY) => {
    let gestoppt = false;
    fenster.ausloesen("wheel", { target: ziel, deltaY, preventDefault() { gestoppt = true; } });
    return gestoppt;
  };
  const scrollen = {
    amEndeWeiter: gesperrt(innen, 100),
    amEndeZurueck: gesperrt(innen, -100),
    daneben: gesperrt(fenster, 100),
  };
  rahmen.scrollTop = 0;
  uebernehmen.ausloesen("click");
  const kopfNachUebernehmen = flaeche._kopfstil();
  // Ein zweites Fenster: geändert und verworfen bleibt die alte Wahl.
  flaeche._darstellungOeffnen();
  const zweites = wurzel.querySelectorAll(".schleier")[vorher];
  const zweiteGruppen = zweites.querySelectorAll(".darstellung-wahl");
  const leisteAnfangs = { text: String(zweites.querySelector(".dialog-leiste").querySelector(".dialog-taste").textContent) };
  zweiteGruppen[2].querySelectorAll(".darstellung-muster").find((k) => k.dataset.wert === "schlicht").ausloesen("click");
  // Die Helligkeit ist blass, solange „Home Assistant“ gewählt ist.
  const helligkeitsblock = zweiteGruppen[1].parentElement;
  const helligkeitStand = () => ({
    aus: helligkeitsblock.classList.contains("gesperrt"),
    grund: helligkeitsblock.querySelector(".unter-bedingung").hidden ? "" : String(helligkeitsblock.querySelector(".unter-bedingung").textContent),
  });
  const satzWaehlen = (satz) => zweiteGruppen[0].querySelectorAll(".darstellung-muster").find((k) => k.dataset.wert === satz).ausloesen("click");
  const helligkeit = { anfangs: helligkeitStand() };
  satzWaehlen("home_assistant");
  helligkeit.homeAssistant = helligkeitStand();
  satzWaehlen("terrakotta");
  helligkeit.terrakotta = helligkeitStand();
  satzWaehlen("windhager");
  helligkeit.windhager = helligkeitStand();
  const kopfInDerVorschau = flaeche._kopfstil();
  zweites.querySelector(".dialog-leiste").querySelector(".dialog-taste").ausloesen("click");
  bilanz.darstellung = {
    kacheln: gruppen.map((g) => g.querySelectorAll(".darstellung-muster").length),
    ueberschriften: fenster.querySelectorAll(".darstellung-gruppe").map((k) => String(k.textContent)),
    zeilen: fenster.querySelectorAll(".darstellung-name").map((k) => String(k.textContent)),
    anfangs,
    nachKlick,
    kopfNachKlick,
    leisteNachKlick,
    kopfNachUebernehmen,
    leisteAnfangs,
    kopfInDerVorschau,
    kopfNachVerwerfen: flaeche._kopfstil(),
    zu: wurzel.querySelectorAll(".schleier").length === vorher,
    beimOeffnen,
    scrollen,
    helligkeit,
  };
  flaeche._darstellungSetzen({ kopf: "standard" });
  // Ein gewählter Satz geht mit seiner Helligkeit zum Server, auch wenn diese gleich blieb.
  const gesendet = [];
  const setzen = flaeche._darstellungSetzen;
  flaeche._darstellungSetzen = (teil) => gesendet.push(teil);
  flaeche._darstellungOeffnen();
  const drittes = wurzel.querySelectorAll(".schleier")[vorher];
  drittes.querySelectorAll(".darstellung-wahl")[0].querySelectorAll(".darstellung-muster").find((k) => k.dataset.wert === "heatnexus").ausloesen("click");
  drittes.querySelector(".dialog-leiste").querySelectorAll(".dialog-taste")[1].ausloesen("click");
  flaeche._darstellungSetzen = setzen;
  bilanz.darstellung.gesendet = gesendet;
}

// „Schließen" im Menü neben „Fertig" schließt das Fenster.
{
  const fenster = () => flaeche.shadowRoot.querySelectorAll(".schleier");
  const vorher = fenster().length;
  flaeche._anordnenMenue();
  const offen = fenster().length - vorher;
  const neuestes = fenster()[fenster().length - 1];
  neuestes.querySelector(".dialog-leiste").querySelector(".dialog-taste").ausloesen("click");
  bilanz.anordnenMenue = { offen, danach: fenster().length - vorher };
}

// Nach einem Verbindungsabriss stellt Home Assistant die Panel-Anmeldung
// erneut zu. Der Abzug darin ist älter als das, was schon geholt wurde.
const frisch = new (customElements.get("heatnexus-panel"))();
const frischeDaten = { anlagen: [{ ...daten.anlagen[0], name: "frisch" }] };
frisch.hass = {
  ...hass,
  callWS: async (anfrage) =>
    anfrage.type === "heatnexus/panel_daten" ? frischeDaten : {},
};
// Der erste Stand gilt erst, wenn auch Anordnung und Linienwahl da sind.
for (let runde = 0; runde < 12; runde++) await Promise.resolve();
frisch.panel = { config: { daten: { anlagen: [{ ...daten.anlagen[0], name: "veraltet" }] } } };
bilanz.wiederverbunden = { name: frisch._daten && frisch._daten.anlagen[0].name };

// Anordnen-Modus: eigener Zweig mit Griffen, Menü und Speicherauftrag.
flaeche._reiter = "uebersicht";
flaeche._anordnen = true;
flaeche._gebaut = false;
flaeche._zeichnen();
{
  const rahmen = flaeche.shadowRoot.querySelector(".reiter").children;
  const knopf = (r, nr) => r.querySelectorAll("button")[nr];
  const leistentasten = flaeche.shadowRoot.querySelectorAll(".anordnen-taste");
  const fertig = leistentasten.find((taste) => taste.className.split(" ").includes("fertig"));
  bilanz.anordnen = {
    griffe: flaeche.shadowRoot.querySelectorAll(".anordner-griff").length,
    leisteBearbeiten: flaeche.shadowRoot.querySelector(".reiter").className.split(" ").includes("bearbeiten"),
    rahmen: rahmen.map((r) => r.classList.contains("rahmen")),
    inhalt: rahmen.map((r) => r.querySelectorAll("button").length),
    gewaehlt: rahmen.filter((r) => r.classList.contains("an")).map((r) => knopf(r, 0).dataset.reiter),
    randGesperrt: [knopf(rahmen[0], 1).disabled, knopf(rahmen[rahmen.length - 1], 2).disabled, knopf(rahmen[0], 2).disabled],
    trenner: rahmen.every((r) => !!r.querySelector(".trenner")),
    fertig: !!fertig,
    mehr: leistentasten.some((taste) => taste.className.split(" ").includes("mehr")),
  };
}
flaeche._anordnen = false;

// ---------------------------------------------------------------------------
// Bedienen: der Weg von der Taste bis zum Aufräumen der Rückmeldung
// ---------------------------------------------------------------------------
const anzeige = document.createElement("div");
anzeige.className = "rueckmeldung";
let bestaetigt = false;
await flaeche._uebertragen(
  anzeige,
  () => hass.callService("climate", "set_temperature", {}),
  () => bestaetigt,
  "climate.pruefung"
);
const beiUebertragung = anzeige.textContent;
bestaetigt = true;
flaeche._pruefeWartende();
const nachBestaetigung = anzeige.textContent;
// Erst hier räumt die Anzeige sich auf – und genau dabei ist beim Schnitt in
// ES-Module eine nicht ausgeführte Konstante aufgefallen.
zeit.zeitLaufenLassen();

bilanz.bedienen = {
  dienste: gerufeneDienste,
  waehrend: beiUebertragung,
  bestaetigt: nachBestaetigung,
  aufgeraeumt: anzeige.textContent,
};

// ---------------------------------------------------------------------------
// Betriebswahl: verwandte Werte ziehen nicht von allein nach
//
// Die Anlage setzt mit der Betriebswahl auch den Sollwert neu. Ohne
// Nachfassen stünde er bis zum nächsten Abruf auf dem alten Stand.
// ---------------------------------------------------------------------------
states["climate.heizkreis"] = {
  entity_id: "climate.heizkreis",
  state: "heat",
  attributes: { friendly_name: "Heizkreis", temperature: 20 },
};
states["select.betriebswahl"] = {
  entity_id: "select.betriebswahl",
  state: "Programm 3",
  attributes: { friendly_name: "Betriebswahl", options: ["Programm 2", "Programm 3"] },
};

const vorAuswahl = dienstAufrufe.length;
const auswahlFeld = flaeche._auswahlFeld("Betriebswahl", "select.betriebswahl", null, {
  entity: "climate.heizkreis",
  betriebswahl: "select.betriebswahl",
});
const auswahlKnoten = auswahlFeld.querySelector("select");
auswahlKnoten.value = "Programm 2";
auswahlKnoten.ausloesen("change");
for (let runde = 0; runde < 5; runde++) await Promise.resolve();
const geplanteRunden = zeit.offeneAuftraege();
// Die Anlage zieht nach – ab hier ist nichts mehr nachzufassen.
states["climate.heizkreis"].attributes.temperature = 23;
zeit.zeitLaufenLassen();

bilanz.betriebswahl = {
  aufrufe: dienstAufrufe.slice(vorAuswahl).map((eintrag) => ({
    dienst: eintrag.dienst,
    entitaeten: [].concat((eintrag.angaben || {}).entity_id || []),
  })),
  geplant: geplanteRunden,
};

// Die Anzeige der Auswahl selbst kommt erst nach dem Aufruf an, der Sollwert
// steht noch. Das Nachfassen läuft weiter, bis der Sollwert nachzieht.
zeit.zeitLaufenLassen();
states["select.betriebswahl"].state = "Programm 3";
const vorSpaeterAnzeige = dienstAufrufe.length;
const spaetesFeld = flaeche._auswahlFeld("Betriebswahl", "select.betriebswahl", null, {
  entity: "climate.heizkreis",
});
const spaeterKnoten = spaetesFeld.querySelector("select");
spaeterKnoten.value = "Programm 2";
spaeterKnoten.ausloesen("change");
for (let runde = 0; runde < 5; runde++) await Promise.resolve();
states["select.betriebswahl"].state = "Programm 2";
zeit.zeitLaufenLassen();
bilanz.betriebswahl.spaeteAnzeige = dienstAufrufe
  .slice(vorSpaeterAnzeige)
  .filter((eintrag) => eintrag.dienst === "homeassistant.update_entity").length;

// Ein gemeldeter Wert außerhalb der Liste steht als gesperrte erste Option im Feld.
const erklaert = [];
const echtesErklaeren = flaeche._erklaeren;
flaeche._erklaeren = (titel, text) => erklaert.push(text);
const gemeldetesFeld = (attribute) => {
  states["select.fremd"] = {
    state: "unknown",
    attributes: { friendly_name: "Betriebswahl", options: ["Programm 2", "Programm 3"], ...attribute },
  };
  const feld = flaeche._auswahlFeld("Betriebswahl", "select.fremd", null, null);
  flaeche._bindungen.at(-1)();
  const knoten = feld.querySelector("select");
  const [erste] = knoten.children;
  const frage = feld.querySelector(".fragezeichen");
  if (frage && !frage.hidden) frage.ausloesen("click");
  return {
    erste: erste.textContent,
    gesperrt: Boolean(erste.disabled),
    gewaehlt: knoten.value === erste.value,
    optionen: knoten.children.length,
    fragezeichen: Boolean(frage && !frage.hidden),
  };
};
bilanz.gemeldet = {
  klartext: gemeldetesFeld({ rohwert: 0, rohwert_text: "Standby" }),
  zahl: gemeldetesFeld({ rohwert: 7 }),
  ohne: gemeldetesFeld({}),
  erklaert,
};
flaeche._erklaeren = echtesErklaeren;

// Die Steuerung rechnet den Sollwert erst Sekunden nach der Betriebswahl neu.
// Bis dahin steht „lädt …" statt des alten Werts.
states["climate.heizkreis"].attributes.temperature = 20;
flaeche._sollwertAbwarten("climate.heizkreis");
bilanz.betriebswahl.sollwert = {
  wartet: flaeche._sollwertText("climate.heizkreis", 20),
  nachgezogen: flaeche._sollwertText("climate.heizkreis", 21.5),
  danach: flaeche._sollwertText("climate.heizkreis", 20),
};
zeit.zeitLaufenLassen();

// Lehnt die Anlage die Auswahl ab, bleibt nichts zu erwarten.
const echterAufruf = hass.callService;
hass.callService = async () => {
  throw new Error("abgelehnt");
};
const abgelehntesFeld = flaeche._auswahlFeld("Betriebswahl", "select.betriebswahl", null, {
  entity: "climate.heizkreis",
});
const abgelehnterKnoten = abgelehntesFeld.querySelector("select");
abgelehnterKnoten.value = "Programm 3";
abgelehnterKnoten.ausloesen("change");
for (let runde = 0; runde < 5; runde++) await Promise.resolve();
bilanz.betriebswahl.sollwert.abgelehnt = flaeche._sollwertText("climate.heizkreis", 20);
hass.callService = echterAufruf;
zeit.zeitLaufenLassen();

// Ohne Raumfühler zeigt die Karte als große Zahl nur den Sollwert; auch er öffnet die Detailansicht.
const geoeffnet = [];
flaeche.addEventListener("hass-more-info", (ereignis) => geoeffnet.push(ereignis.detail.entityId));
const heizkreisKarte = flaeche._heizkreisKarte({ titel: "Heizkreis", entity: "climate.heizkreis" });
heizkreisKarte.querySelector(".sollwert").ausloesen("click");
bilanz.betriebswahl.sollwertOeffnet = geoeffnet;

// ---------------------------------------------------------------------------
// Zeitprogramm-Dialog: erst lesen, dann bearbeiten
//
// Im Bediengerät stehen die Zeiten als „von – bis"; eingestellt wird dagegen
// der Startpunkt, weil ein Punkt gilt, bis der nächste kommt. Beides in einer
// Ansicht zu mischen hiess, beim Verstellen die falsche Zeit zu erwischen.
// ---------------------------------------------------------------------------
const einProgramm = (daten.anlagen || []).flatMap((anlage) => anlage.zeitprogramme || [])[0];

let zeitprogrammDialog = null;
if (einProgramm) {
  // Montag, 10:00 in der Zone von Home Assistant.
  flaeche._jetzt = () => new Date("2026-09-21T10:00:00Z");
  hass.config = { time_zone: "UTC" };
  const meldung = document.createElement("div");
  flaeche._zeitprogrammBearbeiten(einProgramm, meldung);
  const dialog = flaeche.shadowRoot.querySelector(".zp-dialog");
  const tasten = () =>
    [...dialog.querySelectorAll(".dialog-taste")].map((t) => String(t.textContent || "").trim());

  const beimLesen = {
    spannen: [...dialog.querySelectorAll(".zp-spanne")].map((knoten) =>
      String(knoten.textContent || "").trim()
    ),
    editoren: dialog.querySelectorAll(".zp-editor").length,
    tasten: tasten(),
    jetzt: dialog
      .querySelectorAll(".zp-spanne")
      .filter((zeile) => zeile.classList.contains("jetzt"))
      .map((zeile) => String(zeile.querySelector(".zp-spannezeit").textContent)),
    jetztFolge: dialog
      .querySelectorAll(".zp-spanne")
      .filter((zeile) => zeile.classList.contains("jetzt"))
      .map((zeile) => zeile.children.map((kind) => kind.className).filter(Boolean)),
  };

  // Der zweite Knopf holt den Editor.
  dialog._bearbeiten();

  const beimBearbeiten = {
    spannen: dialog.querySelectorAll(".zp-spanne").length,
    editoren: dialog.querySelectorAll(".zp-editor").length,
    startpunkte: [...dialog.querySelectorAll(".zp-punktekopf")].map((knoten) =>
      String(knoten.textContent || "").trim()
    ),
    tasten: tasten(),
  };

  zeitprogrammDialog = { lesen: beimLesen, bearbeiten: beimBearbeiten };
}
bilanz.zeitprogrammDialog = zeitprogrammDialog;

// ---------------------------------------------------------------------------
// Zeitprogramm aktivieren: Rückfrage, dann die Betriebswahl umstellen
// ---------------------------------------------------------------------------
states["select.betriebswahl"] = {
  entity_id: "select.betriebswahl",
  state: "Programm 1",
  attributes: {
    friendly_name: "Betriebswahl",
    options: ["Standby", "Programm 1", "Programm 2", "Programm 3"],
  },
};
flaeche._reiter = "zeitprogramme";
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();
const sichtbareAktivieren = () =>
  flaeche.shadowRoot.querySelectorAll(".zp-aktivieren").filter((taste) => !taste.hidden);
// Nur die Rückfrage: Ein früher geöffneter Programmdialog kann noch im Baum stehen.
const rueckfrageDialog = () =>
  flaeche.shadowRoot
    .querySelectorAll(".dialog")
    .find((dialog) => dialog.getAttribute("role") === "alertdialog");
const dialogTaste = (haupttaste) =>
  rueckfrageDialog()
    .querySelectorAll(".dialog-taste")
    .find((taste) => taste.classList.contains("akzent") === haupttaste);
const gruppeVon = (name) => flaeche.shadowRoot.querySelectorAll(".zp-gruppe").find((gruppe) => gruppe.dataset.gruppe === name);
const heizprogrammWaehlen = (entity) => {
  const wahl = gruppeVon("heizen").querySelector(".zp-wahl");
  wahl.value = entity;
  wahl.ausloesen("change");
};
/** Die Zeile für heute aufklappen; erst darunter stehen Zeiten, „Bearbeiten“ und „Umbenennen“. */
const heuteAufklappen = (name) => {
  const zeile = gruppeVon(name).querySelectorAll(".zp-zeile")[0];
  if (zeile.getAttribute("aria-expanded") !== "true") zeile.ausloesen("click");
};
// „Aktivieren“ steht am gezeigten Programm, das nicht gilt: erst Programm 2 wählen.
const vorWahl = sichtbareAktivieren().length;
const vorBlaettern = dienstAufrufe.length;
heizprogrammWaehlen("sensor.programm_2");
const beimBlaettern = dienstAufrufe.length - vorBlaettern;
const vorAktivieren = sichtbareAktivieren().length;

const vorNein = dienstAufrufe.length;
sichtbareAktivieren()[0].ausloesen("click");
await Promise.resolve();
const rueckfrage = rueckfrageDialog() && rueckfrageDialog().querySelector(".dialog-text");
const frageText = rueckfrage ? String(rueckfrage.textContent) : null;
dialogTaste(false).ausloesen("click");
for (let runde = 0; runde < 5; runde++) await Promise.resolve();
const nachNein = dienstAufrufe.length - vorNein;

const vorJa = dienstAufrufe.length;
sichtbareAktivieren()[0].ausloesen("click");
await Promise.resolve();
dialogTaste(true).ausloesen("click");
for (let runde = 0; runde < 5; runde++) await Promise.resolve();
const gesetzt = dienstAufrufe
  .slice(vorJa)
  .find((aufruf) => aufruf.dienst === "select.select_option");

// Die Programme, an denen die Taste gerade sichtbar ist.
const mitAktivieren = () => sichtbareAktivieren().map((taste) => taste.getAttribute("aria-label"));
const vorUmstellen = mitAktivieren();

states["select.betriebswahl"].state = "Programm 2";
flaeche._aktualisieren();
const waehrendUmstellung = sichtbareAktivieren().length;
zeit.zeitLaufenLassen();
bilanz.aktivieren = {
  vorWahl,
  beimBlaettern,
  vorher: vorAktivieren,
  tasten: vorUmstellen,
  frage: frageText,
  nachNein,
  gesetzt: gesetzt ? gesetzt.angaben.option : null,
  waehrendUmstellung,
  danach: mitAktivieren(),
  // Das neu geltende Programm steht mit seinem Wert groß da.
  giltDanach: geltendeProgramme(flaeche.shadowRoot),
};

// Eine nicht verfügbare Auswahl behält ihre Optionen, stellt aber nichts um.
states["select.betriebswahl"].state = "unavailable";
flaeche._aktualisieren();
bilanz.aktivieren.nichtVerfuegbar = mitAktivieren();
states["select.betriebswahl"].state = "Programm 2";
flaeche._aktualisieren();

// ---------------------------------------------------------------------------
// Bezeichnung: im Dialog ändern, ohne das Programm neu zu schreiben
// ---------------------------------------------------------------------------
const wsAufrufe = [];
hass.callWS = async (anfrage) => {
  wsAufrufe.push(anfrage);
  return anfrage.type === "heatnexus/panel_daten" ? daten : { gespeichert: true };
};
const programmZwei = (daten.anlagen || [])
  .flatMap((anlage) => anlage.zeitprogramme || [])
  .find((programm) => programm.titel === "Programm 2");
let bezeichnung = null;
if (programmZwei) {
  const vorBezeichnung = dienstAufrufe.length;
  const offeneDialoge = flaeche.shadowRoot.querySelectorAll(".zp-dialog").length;
  flaeche._zeitprogrammBearbeiten(programmZwei, document.createElement("div"));
  // Der zuletzt geöffnete; ein früherer Programmdialog kann noch im Baum stehen.
  const dialog = flaeche.shadowRoot.querySelectorAll(".zp-dialog").at(-1);
  const titel = String(dialog.querySelector(".dialog-titel").textContent);
  const imLesen = dialog.querySelectorAll(".zp-bezeichnung").length;
  dialog._bearbeiten();
  const feld = dialog.querySelector(".zp-bezeichnung");
  const vorbelegt = feld ? feld.value : null;
  if (feld) feld.value = "  Winter ";
  const uebernehmen = dialog
    .querySelectorAll(".dialog-taste")
    .find((taste) => taste.classList.contains("akzent"));
  uebernehmen.ausloesen("click");
  // Bis die Antwort da ist, nimmt die Taste keinen zweiten Druck an.
  const gesperrt = uebernehmen.disabled === true;
  for (let runde = 0; runde < 5; runde++) await Promise.resolve();
  bezeichnung = {
    gesperrt,
    titel,
    imLesen,
    vorbelegt,
    gesendet: wsAufrufe.filter((anfrage) => anfrage.type === "heatnexus/bezeichnung"),
    neuGeholt: wsAufrufe.some((anfrage) => anfrage.type === "heatnexus/panel_daten"),
    programmGeschrieben: dienstAufrufe
      .slice(vorBezeichnung)
      .some((aufruf) => aufruf.dienst === "heatnexus.set_time_program"),
    dialogZu: flaeche.shadowRoot.querySelectorAll(".zp-dialog").length <= offeneDialoge,
  };
}
bilanz.bezeichnung = bezeichnung;

// Bezeichnung in der Karte: „Umbenennen“ unter den Schaltzeiten öffnet das Feld, Speichern sendet nur die Bezeichnung.
{
  flaeche._reiter = "zeitprogramme";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  heizprogrammWaehlen("sensor.programm_2");
  const zwei = () => gruppeVon("heizen");
  const zugeklappt = zwei().querySelectorAll(".zp-stift").length;
  heuteAufklappen("heizen");
  const vorStift = !!zwei().querySelector(".zp-benennen");
  zwei().querySelector(".zp-stift").ausloesen("click");
  const form = zwei().querySelector(".zp-benennen");
  const feld = form && form.querySelector(".zp-bezeichnung");
  const vorbelegt = feld ? feld.value : null;
  if (feld) feld.value = " Herbst ";
  const vorWs = wsAufrufe.length;
  const vorDienst = dienstAufrufe.length;
  if (form) form.querySelector(".zp-speichern").ausloesen("click");
  for (let runde = 0; runde < 5; runde++) await Promise.resolve();
  bilanz.stift = {
    zugeklappt,
    vorStift,
    offen: !!form,
    vorbelegt,
    gesendet: wsAufrufe
      .slice(vorWs)
      .filter((anfrage) => anfrage.type === "heatnexus/bezeichnung")
      .map((anfrage) => [anfrage.entity_id, anfrage.bezeichnung]),
    programmGeschrieben: dienstAufrufe.slice(vorDienst).some((aufruf) => aufruf.dienst === "heatnexus.set_time_program"),
    zu: !zwei().querySelector(".zp-benennen"),
  };
}

// Die Betriebswahl zeigt die Bezeichnung, der Wert bleibt der Optionstext.
states["select.betriebswahl"].state = "Programm 1";
const beschriftetesFeld = flaeche._auswahlFeld("Betriebswahl", "select.betriebswahl", null, null);
flaeche._aktualisieren();
bilanz.auswahlName = beschriftetesFeld.querySelector("select").getAttribute("aria-label");
bilanz.optionen = beschriftetesFeld
  .querySelector("select")
  .children.map((knoten) => ({ wert: knoten.value, text: String(knoten.textContent) }));

// ---------------------------------------------------------------------------
// Bezeichnung und Zeiten zugleich
//
// Die neue Bezeichnung baut die Oberfläche neu auf. Die Rückmeldung zum
// Schreiben der Zeiten muss an der Karte stehen, die danach zu sehen ist.
// ---------------------------------------------------------------------------
let gespeicherteBezeichnung = null;
hass.callWS = async (anfrage) => {
  if (anfrage.type === "heatnexus/bezeichnung") {
    gespeicherteBezeichnung = anfrage.bezeichnung;
    return { gespeichert: true };
  }
  if (anfrage.type !== "heatnexus/panel_daten") return {};
  const neu = JSON.parse(JSON.stringify(daten));
  neu.anlagen
    .flatMap((anlage) => anlage.zeitprogramme || [])
    .filter((programm) => programm.titel === "Programm 2")
    .forEach((programm) => {
      programm.bezeichnung = gespeicherteBezeichnung;
    });
  return neu;
};
flaeche._reiter = "zeitprogramme";
flaeche._gebaut = false;
flaeche._zeichnen();
const nameZwei = programmZwei && {
  ausloesen: () => flaeche._zeitprogrammBearbeiten(programmZwei, document.createElement("div")),
};
let bezeichnungUndZeiten = null;
if (nameZwei) {
  const vorZugleich = dienstAufrufe.length;
  nameZwei.ausloesen("click");
  const dialog = flaeche.shadowRoot.querySelectorAll(".zp-dialog").at(-1);
  dialog._bearbeiten();
  dialog.querySelector(".zp-bezeichnung").value = "Sommer";
  const sollwert = dialog.querySelector(".zp-wert");
  sollwert.value = "22";
  sollwert.ausloesen("change");
  dialog
    .querySelectorAll(".dialog-taste")
    .find((taste) => taste.classList.contains("akzent"))
    .ausloesen("click");
  for (let runde = 0; runde < 10; runde++) await Promise.resolve();
  const sichtbareRueckmeldungen = () =>
    flaeche.shadowRoot
      .querySelectorAll(".rueckmeldung")
      .map((knoten) => String(knoten.textContent || "").trim())
      .filter(Boolean);
  const waehrend = sichtbareRueckmeldungen();
  const geschrieben = dienstAufrufe
    .slice(vorZugleich)
    .find((aufruf) => aufruf.dienst === "heatnexus.set_time_program");
  // Die Anlage meldet die neuen Zeiten zurück, in der Schreibweise des Zustands.
  if (geschrieben) {
    states[geschrieben.angaben.entity_id].attributes.blocks = geschrieben.angaben.blocks.map(
      (block) => ({ weekdays: block.weekdays, switchPoints: block.switch_points })
    );
  }
  flaeche._aktualisieren();
  bezeichnungUndZeiten = {
    geschrieben: !!geschrieben,
    waehrend,
    bestaetigt: sichtbareRueckmeldungen(),
    titel: programmNamen(flaeche.shadowRoot),
  };
  zeit.zeitLaufenLassen();
}
bilanz.bezeichnungUndZeiten = bezeichnungUndZeiten;

// Editor unter der Zeile: aufklappen, bearbeiten, Samstag dazunehmen, speichern.
{
  states["select.betriebswahl"].state = "Programm 1";
  flaeche._reiter = "zeitprogramme";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  heizprogrammWaehlen("sensor.programm_1");
  const editor = () => gruppeVon("heizen").querySelector(".zp-zeileneditor");
  heuteAufklappen("heizen");
  const vorher = !!editor();
  gruppeVon("heizen").querySelector(".zp-bearbeiten").ausloesen("click");
  const offen = !!editor();
  flaeche._aktualisieren();
  const bleibt = !!editor();
  editor().querySelectorAll(".zp-tagwahl").find((taste) => taste.dataset.tag === "Sa").ausloesen("click");
  const vorSpeichern = dienstAufrufe.length;
  editor().querySelector(".zp-speichern").ausloesen("click");
  for (let runde = 0; runde < 10; runde++) await Promise.resolve();
  const geschrieben = dienstAufrufe
    .slice(vorSpeichern)
    .find((aufruf) => aufruf.dienst === "heatnexus.set_time_program");
  bilanz.zeileneditor = { vorher, offen, bleibt, geschrieben: geschrieben ? geschrieben.angaben : null, zu: !editor() };
  zeit.zeitLaufenLassen();
  heizprogrammWaehlen("sensor.programm_2");
}

// ---------------------------------------------------------------------------
// Reiterleiste am Telefon: Sie behält ihre Position; nur ein verdeckter Reiter rückt nach.
// ---------------------------------------------------------------------------
{
  const inhalt = flaeche.shadowRoot;
  const leiste = inhalt.querySelector(".reiter");
  const taste = leiste.querySelector('[aria-selected="true"]');
  Object.assign(leiste, { scrollWidth: 900, clientWidth: 375 });
  leiste.getBoundingClientRect = () => ({ left: 0, right: 375, width: 375 });
  taste.getBoundingClientRect = () => ({ left: 100, right: 220, width: 120 });
  flaeche._reiterZeigen(inhalt, 200);
  const sichtbar = leiste.scrollLeft;
  taste.getBoundingClientRect = () => ({ left: 600, right: 720, width: 120 });
  flaeche._reiterZeigen(inhalt, 0);
  const rechtsVerdeckt = leiste.scrollLeft;
  taste.getBoundingClientRect = () => ({ left: -50, right: 70, width: 120 });
  flaeche._reiterZeigen(inhalt, 300);
  const linksVerdeckt = leiste.scrollLeft;
  bilanz.reiterImBild = { gewaehlt: taste.dataset.reiter, sichtbar, rechtsVerdeckt, linksVerdeckt };
}

// Ein Tipp auf den gewählten Reiter rollt eine gescrollte Seite nach oben, ohne neu zu zeichnen.
{
  const gewaehlt = () => flaeche.shadowRoot.querySelector('.reiter').querySelector('[aria-selected="true"]');
  const rollen = [];
  flaeche.scrollTo = (ziel) => rollen.push(ziel.top);
  const taste = gewaehlt();
  flaeche.scrollTop = 800;
  taste.ausloesen("click", { detail: 1 });
  const gescrollt = { rollen: [...rollen], neu: gewaehlt() !== taste };
  flaeche.scrollTop = 0;
  taste.ausloesen("click", { detail: 1 });
  bilanz.reiterNachOben = { gescrollt, oben: { rollen: rollen.length, neu: gewaehlt() !== taste } };
  delete flaeche.scrollTo;
}

// ---------------------------------------------------------------------------
// Heute-Streifen, leeres Programm, „Alle“
// ---------------------------------------------------------------------------
{
  flaeche._jetzt = () => new Date("2026-09-21T10:00:00Z");
  hass.config = { time_zone: "UTC" };
  states["select.betriebswahl"].state = "Programm 1";
  const zwei = states["sensor.programm_2"];
  const zweiBloecke = zwei.attributes.blocks;
  zwei.attributes.blocks = [{ weekdays: ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], switchPoints: [] }];
  flaeche._reiter = "zeitprogramme";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  heizprogrammWaehlen("sensor.programm_1");
  const wurzel = flaeche.shadowRoot;
  const heute = {
    zeilen: [...wurzel.querySelectorAll(".zp-gruppe")]
      .filter((gruppe) => gruppe.dataset.gruppe)
      .map((gruppe) => ({
        gruppe: gruppe.dataset.gruppe,
        name: text(gruppe.querySelector(".zp-gruppenname")),
        wahlen: gruppe.querySelectorAll(".zp-wahl").length,
        geltend: geltendTexte(gruppe),
        jetztLinien: gruppe.querySelectorAll(".jetzt-linie").length,
      })),
    wahl: programmwahlen(wurzel),
  };
  // Aufgeklappt stehen Zeiten und Werte von heute in einer Liste.
  heuteAufklappen("heizen");
  heute.liste = gruppeVon("heizen").querySelectorAll(".zp-listenzeile").map((zeile) =>
    [zeile.querySelector(".zp-tzeit"), zeile.querySelector(".zp-twert")].map(text));
  // Ein leeres Programm lässt sich ansehen, aber nicht aktivieren.
  heizprogrammWaehlen("sensor.programm_2");
  heute.leer = {
    spuren: gruppeVon("heizen").querySelectorAll(".zp-spur").length,
    aktivieren: sichtbareAktivieren().length,
    satz: gruppeVon("heizen").querySelectorAll(".zp-leer").map(text),
    wahl: programmwahlen(wurzel)[0].liste,
  };
  // Ein Programm mit einem Wert für den ganzen Tag: der Wert als Wort statt einer leeren Spur.
  zwei.attributes.blocks = [
    { weekdays: ["Mo", "Tu", "We", "Th", "Fr"], switchPoints: [] },
    { weekdays: ["Sa", "Su"], switchPoints: [{ time: "00:00", value: 18 }] },
  ];
  flaeche._aktualisieren();
  heuteAufklappen("heizen");
  heute.ohneFenster = [...gruppeVon("heizen").querySelectorAll(".zp-zeilenwert"), ...gruppeVon("heizen").querySelectorAll(".zp-leer")].map(text);
  heute.ohneFensterSpuren = gruppeVon("heizen").querySelectorAll(".zp-spur").length;
  heizprogrammWaehlen("sensor.programm_1");
  zwei.attributes.blocks = zweiBloecke;

  // „Darstellung“: Werte im Balken statt nur in der Liste.
  flaeche._vorschau = { zeitprogramme: "spur" };
  flaeche._gebaut = false;
  flaeche._zeichnen();
  heute.inDerSpur = {
    werte: [...wurzel.querySelectorAll(".zp-stueck")].map(text).filter(Boolean).length,
    tipps: [...wurzel.querySelectorAll(".zp-stueck")].filter((stueck) => stueck.dataset.tipp).length,
  };
  // „Darstellung“: die Farbskala färbt die Spur.
  const toene = () => [...wurzel.querySelectorAll(".zp-stueck")].map((stueck) => stueck.style["--zp-ton"]).filter(Boolean);
  heute.farbskala = {};
  for (const farbskala of ["glut", "kupfer", "waerme", "blaurot", "akzent", "eigene"]) {
    flaeche._vorschau = { zp_farbskala: farbskala, zp_farbe_kuehl: "#123456", zp_farbe_normal: "#123456", zp_farbe_warm: "#123456" };
    flaeche._gebaut = false;
    flaeche._zeichnen();
    heute.farbskala[farbskala] = toene();
  }
  flaeche._vorschau = null;
  flaeche._gebaut = false;
  flaeche._zeichnen();

  const vorherDaten = flaeche._daten;
  const vorherIndex = flaeche._anlageIndex;
  const erste = vorherDaten.anlagen[0];
  flaeche._daten = {
    ...vorherDaten,
    anlagen: [
      { ...erste, id: "anlage-a", name: "Anlage A" },
      { ...erste, id: "anlage-b", name: "Anlage B" },
    ],
  };
  flaeche._anlageIndex = -1;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  heute.alle = {
    karten: heuteKarten(wurzel),
    programmKarten: wurzel.querySelectorAll(".zp-karte").length,
  };
  flaeche._daten = vorherDaten;
  flaeche._anlageIndex = vorherIndex;
  flaeche._gebaut = false;
  bilanz.heute = heute;

  // Zirkulation: Die Pumpe steht auf Temperatursteuerung; das Zeitprogramm bleibt klein sichtbar.
  const block = (punkte) => [{ weekdays: ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], switchPoints: punkte }];
  states["select.zirk_modus"] = { entity_id: "select.zirk_modus", state: "Mit Temperatursteuerung", attributes: {} };
  states["sensor.zirk_zeit"] = { entity_id: "sensor.zirk_zeit", state: "", attributes: { blocks: block([{ time: "06:00", value: 1 }, { time: "08:00", value: 0 }]) } };
  states["sensor.zirk_temp"] = { entity_id: "sensor.zirk_temp", state: "", attributes: { blocks: block([{ time: "05:00", value: 45 }]) } };
  const zirkulation = {
    gruppe: "zirkulation",
    eintraege: [
      { programm: { entity: "sensor.zirk_zeit", wirkung: { entity: "select.zirk_modus", muster: "mit zeitsteuerung" } }, vorlauf: null },
      { programm: { entity: "sensor.zirk_temp", wirkung: { entity: "select.zirk_modus", muster: "mit temperatursteuerung" } }, vorlauf: null },
    ],
  };
  const stand = flaeche._gruppenStand(zirkulation);
  bilanz.zirkulation = {
    sichtbar: stand.sichtbar.map((eintrag) => eintrag.programm.entity),
  };

  // Ohne bekannte Betriebswahl gilt von mehreren Heizprogrammen keines.
  const ohneWahl = flaeche._gruppenStand({
    gruppe: "heizen",
    eintraege: [
      { programm: { entity: "sensor.zirk_temp" }, vorlauf: null },
      { programm: { entity: "sensor.zirk_zeit" }, vorlauf: null },
    ],
  });
  const einzeln = flaeche._gruppenStand({ gruppe: "puffer", eintraege: [{ programm: { entity: "sensor.zirk_temp" }, vorlauf: null }] });
  bilanz.ohneWahl = { aktiv: ohneWahl.aktiv, einzelnAktiv: !!einzeln.aktiv };

  // Ein Vorlaufprogramm meldet sich an seiner eigenen Rückmeldung zurück.
  const teile = flaeche._programmTeile({ programm: { entity: "sensor.raum_1" }, vorlauf: { entity: "sensor.vorlauf_1" } });
  bilanz.vorlaufRueckmeldung = teile.vorlaufRueckmeldung && teile.vorlaufRueckmeldung.dataset.programm;
}

// Uhr: Ohne Zustandsänderung rücken geltender Wert und Jetzt-Linie mit dem Minutentakt vor.
{
  flaeche._jetzt = () => new Date("2026-09-21T10:00:00Z");
  hass.config = { time_zone: "UTC" };
  states["select.betriebswahl"].state = "Programm 1";
  flaeche._reiter = "zeitprogramme";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  // Der Takt läuft nur, solange das Panel im Dokument hängt.
  Object.defineProperty(flaeche, "isConnected", { value: true, configurable: true });
  const wurzel = flaeche.shadowRoot;
  heizprogrammWaehlen("sensor.programm_1");
  const gross = () => gruppeVon("heizen").querySelector(".zp-programm");
  const vorher = { text: geltendTexte(gross())[0], gross: gross() };
  flaeche._jetzt = () => new Date("2026-09-21T22:30:00Z");
  zeit.takteAusloesen(60 * 1000);
  const linie = gross().querySelector(".jetzt-linie");
  bilanz.uhr = {
    vorher: vorher.text,
    nachher: geltendTexte(gross())[0],
    gleicherKnoten: gross() === vorher.gross,
    linie: linie && linie.style.left,
  };

  // Fokus: Ein Neuaufbau der Gruppe lässt die Taste fokussiert, an der man stand.
  flaeche._jetzt = () => new Date("2026-09-21T10:00:00Z");
  flaeche._aktualisieren();
  heizprogrammWaehlen("sensor.programm_2");
  const taste = wurzel.querySelectorAll(".zp-aktivieren").find((knopf) => !knopf.hidden);
  taste.focus();
  const vorUmstellung = gross();
  states["select.betriebswahl"].state = "Standby";
  flaeche._aktualisieren();
  bilanz.fokus = { neuGezeichnet: gross() !== vorUmstellung, behalten: wurzel.activeElement === taste };
  bilanz.ohneProgramm = geltendTexte(wurzel);
  states["select.betriebswahl"].state = "Programm 1";
  flaeche._aktualisieren();
  delete flaeche.isConnected;
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“
//
// Die Daten stehen fest; geholt wird nichts. Ein Heizkreis ist eingerichtet,
// einer lädt zum Einrichten ein.
// ---------------------------------------------------------------------------
{
  const anlageId = (daten.anlagen[0] || {}).id;
  flaeche._automatik = {
    darf_aendern: true,
    profile: {
      standard: { heizgrenze: 17, absenkung_k: 1.5, sonnenquote: 60, stark: false, entscheidung: "07:00" },
    },
    heizkreise: [
      {
        heizkreis: "SN1-2-0",
        name: "Heizkreis",
        anlage_id: anlageId,
        eingerichtet: true,
        konfig: { aktiv: true, modus: "beobachten", profil: "standard", heizflaechen: "gemischt" },
        werte: { heizgrenze: 17, absenkung_k: 2, sonnenquote: 60, stark: false, entscheidung: "07:00" },
        zustand: "sonnentag",
        begruendung: "Sonnenquote 78 % – 19,5 °C bis 16:55.",
        kennwerte: {
          sonnenquote: 78,
          raum: 21.4,
          soll: 21,
          at_gedaempft: 11.8,
          heizgrenze: 17,
          eingriffe: 1,
          budget: 4,
          abweichung: 0.4,
          rueckkehr_k: 1,
          stark_k: 1.5,
          fruehester_beginn: "2026-09-28T07:00:00+02:00",
          modus_seit: "2026-09-27T07:00:00+02:00",
        },
        tag: { sonne: [0, 0.5, 0], absenkung_von: 7, absenkung_bis: 13.67, absenkung_ziel: 16.92, beginn: 7, jetzt: 11.3 },
        protokoll: [{ zeit: "2026-09-27T07:00:00+02:00", art: "haette", text: "Sonnenquote 78 %.", werte: [] }],
        beobachtet_seit: "2026-09-20T07:00:00+02:00",
        pausiert_bis: null,
        korrektur: { an: true, noetig: 7, temperatur: { versatz: -1.4, tage: 9 }, sonne: { aktiv: true, faktor: 1.12, tage: 8 } },
        entitaeten: {
          zustand: "sensor.heizkreis_automatik_zustand",
          gedaempft: "sensor.heizkreis_automatik_gedaempft",
          sonnenquote: "sensor.heizkreis_automatik_sonnenquote",
          abweichung: "sensor.heizkreis_automatik_abweichung",
          eingriffe: "sensor.heizkreis_automatik_eingriffe",
          naechste_entscheidung: "sensor.heizkreis_automatik_naechste_entscheidung",
          aussen: "sensor.heizkreis_aussentemperatur",
          auskuehlzeit: "sensor.heizkreis_automatik_auskuehlzeit",
        },
      },
      { heizkreis: "SN1-3-0", name: "Heizkreis 2", anlage_id: anlageId, eingerichtet: false },
    ],
  };
  flaeche._automatikZeit = Date.now();
  flaeche._reiter = "automatik";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  const wurzel = flaeche.shadowRoot;
  bilanz.automatik = {
    karten: wurzel.querySelectorAll(".karte").length,
    marken: [...wurzel.querySelectorAll(".automatik-marke")].map((m) => String(m.textContent || "").trim()),
    felder: wurzel.querySelectorAll(".automatik-feld").length,
    geaendert: [...wurzel.querySelectorAll(".automatik-feld")].filter((f) => f.classList.contains("geaendert")).length,
    protokoll: [...wurzel.querySelectorAll(".automatik-protokoll")].reduce(
      (anzahl, liste) => anzahl + liste.childNodes.length,
      0
    ),
    einladungen: wurzel.querySelectorAll(".automatik-einladung").length,
    hinweise: [...wurzel.querySelectorAll(".automatik-hinweis")].map((t) => String(t.textContent || "").trim()),
    tagesleiste: wurzel.querySelectorAll(".automatik-tag-bild").length,
    knoepfe: [...wurzel.querySelectorAll(".automatik-knopf")].map((k) => String(k.textContent || "").trim()),
    kacheln: wurzel.querySelectorAll(".automatik-wert").map((k) => String(k.className).split(" ")[1]),
    skalen: wurzel.querySelectorAll(".automatik-skala").length,
    meta: String((wurzel.querySelector(".automatik-meta") || {}).textContent || ""),
    // In der Zone von Home Assistant, nicht in der des Rechners, auf dem der Test läuft.
    beginnUhrzeit: new Intl.DateTimeFormat("de", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: (hass.config || {}).time_zone,
    }).format(new Date("2026-09-28T07:00:00+02:00")),
    alteEingriffe: wurzel.querySelectorAll(".automatik-eingriffe").length,
    alteProfilzeile: wurzel.querySelectorAll(".automatik-profil").length,
    raumZonen: (wurzel.querySelectorAll(".automatik-wert").find((k) => k.classList.contains("raum")) || { querySelectorAll: () => [] })
      .querySelectorAll(".zone").length,
    raumWert: String(((wurzel.querySelectorAll(".automatik-wert").find((k) => k.classList.contains("raum")) || { querySelector: () => null })
      .querySelector(".punkt-wert") || {}).textContent || ""),
    grenzenEingaben: wurzel
      .querySelectorAll(".automatik-feld")
      .filter((f) => f.classList.contains("grenze"))
      .reduce((anzahl, f) => anzahl + f.querySelectorAll("input").length, 0),
    gruppen: wurzel.querySelectorAll(".automatik-einstellungsgruppe").map((g) => String((g.querySelector("h4") || {}).textContent || "")),
    klickbar: (wurzel.querySelector(".automatik-bereich") || { querySelectorAll: () => [] })
      .querySelectorAll(".klickbar")
      .map((k) => String(k.className).split(" ")[0]),
    korrektur: wurzel
      .querySelectorAll(".automatik-korrekturmarke")
      .map((m) => [String(m.textContent || ""), m.classList.contains("wirkt")]),
    korrekturSchalter: wurzel
      .querySelectorAll(".automatik-schalter")
      .filter((k) => k.classList.contains("klein"))
      .map((k) => k.getAttribute("aria-checked")),
    speichernGrau: (wurzel.querySelectorAll(".automatik-knopf").find((k) => k.classList.contains("speichern")) || {}).disabled,
    // Ja/Nein-Felder der Einstellungen sind Schalter; jeder Schalter mit Text nennt ihn vor der Spur.
    jaNein: wurzel
      .querySelectorAll(".automatik-feld")
      .flatMap((f) => f.querySelectorAll(".automatik-schalter"))
      .map((k) => [k.getAttribute("aria-label"), k.getAttribute("aria-checked")]),
    textVorn: wurzel
      .querySelectorAll(".automatik-schalter")
      .filter((k) => String(k.textContent || "").trim())
      .every((k) => k.children[0].tagName === "SPAN" && k.children[k.children.length - 1].tagName === "I"),
    ausrichtung: wurzel
      .querySelectorAll(".automatik-segment")
      .filter((segment) => segment.classList.contains("ausrichtung"))
      .flatMap((segment) => segment.children.map((t) => [String(t.textContent || "").trim(), t.getAttribute("aria-pressed")])),
    // Name · Zustand links, Einrichtung und Hilfe rechts.
    kopf: wurzel
      .querySelector(".automatik")
      .querySelector(".kartenkopf")
      .children.map((k) => (k.tagName === "H2" ? "h2" : String(k.className).split(" ")[0])),
  };

  // Zwei Heizkreise: Chips wählen einen; der zweite lädt zum Einrichten ein.
  bilanz.automatik.kreiswahl = wurzel
    .querySelectorAll(".automatik-kreiswahl")
    .flatMap((wahl) => wahl.querySelectorAll('[role="tab"]'))
    .map((chip) => [String(chip.textContent || ""), chip.getAttribute("aria-selected")]);
  {
    const vorherAnordnung = flaeche._anordnung;
    flaeche._anordnung = { ...vorherAnordnung, einstellungen: { ...((vorherAnordnung || {}).einstellungen || {}), heizkreis_wahl: { [anlageId]: "SN1-3-0" } } };
    flaeche._gebaut = false;
    flaeche._zeichnen();
    bilanz.automatik.einladungNachWahl = wurzel.querySelectorAll(".automatik-einladung").length;
    bilanz.automatik.protokollNachWahl = wurzel.querySelectorAll(".automatik-protokoll").length;
    flaeche._anordnung = vorherAnordnung;
    flaeche._gebaut = false;
    flaeche._zeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
  }

  // Ein Klick auf einen Ja/Nein-Schalter ist eine Änderung wie jede Eingabe: Speichern wird aktiv.
  {
    const speichern = wurzel.querySelectorAll(".automatik-knopf").find((k) => k.classList.contains("speichern"));
    const schalter = wurzel
      .querySelectorAll(".automatik-feld")
      .flatMap((f) => f.querySelectorAll(".automatik-schalter"))
      .find((k) => k.getAttribute("aria-label") === "Sonnentag absenken");
    const vorher = schalter.value;
    schalter.ausloesen("click");
    bilanz.automatik.jaNeinKlick = [vorher, schalter.value, schalter.getAttribute("aria-checked"), speichern.disabled];
    schalter.ausloesen("click");
    bilanz.automatik.jaNeinZurueck = [schalter.value, speichern.disabled];
  }

  // Die feste Uhrzeit ist nur mit „Feste Uhrzeit“ als frühestem Beginn bedienbar.
  {
    const zeile = (titel) =>
      wurzel.querySelectorAll(".automatik-feld").find((f) => String((f.querySelector(".automatik-feldtitel") || {}).textContent) === titel);
    const art = zeile("Frühester Beginn").querySelector("select");
    const uhr = zeile("Feste Uhrzeit");
    const stand = () => [uhr.classList.contains("gesperrt"), uhr.querySelector("input").disabled];
    const vorher = art.value;
    const verlauf = [stand()];
    for (const wert of ["uhrzeit", "aufgang", vorher]) {
      art.value = wert;
      art.ausloesen("change");
      verlauf.push(stand());
    }
    bilanz.automatik.uhrzeitGesperrt = verlauf.slice(0, 3);
  }

  // Speichern wird erst mit einer Abweichung vom gespeicherten Wert aktiv, und zurück wieder grau.
  {
    const speichern = wurzel.querySelectorAll(".automatik-knopf").find((k) => k.classList.contains("speichern"));
    const feld = wurzel.querySelectorAll(".automatik-feld").find((f) => f.classList.contains("grenze"));
    const eingabe = feld.querySelector("input");
    const vorher = eingabe.value;
    eingabe.value = "19";
    eingabe.ausloesen("input");
    const nachAenderung = speichern.disabled;
    eingabe.value = vorher;
    eingabe.ausloesen("input");
    bilanz.automatik.speichernFolge = [nachAenderung, speichern.disabled];
  }

  // Eine nicht gespeicherte Eingabe übersteht den Neuaufbau, etwa nach einem Klick ins Stundenraster.
  {
    const grenzfeld = () =>
      wurzel.querySelectorAll(".automatik-feld").find((f) => f.classList.contains("grenze")).querySelector("input");
    grenzfeld().value = "19";
    grenzfeld().ausloesen("input");
    flaeche._automatikNeuZeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    const speichern = wurzel.querySelectorAll(".automatik-knopf").find((k) => k.classList.contains("speichern"));
    bilanz.automatik.entwurfNachAufbau = [grenzfeld().value, speichern.disabled, flaeche._automatikBearbeitet];

    // Heizgrenze und eigener Wert zusammen: zwei Aufrufe, danach einmal nachladen.
    const aufrufe = [];
    const vorherWs = hass.callWS;
    hass.callWS = async (nachricht) => {
      aufrufe.push(nachricht.type);
      return nachricht.type === "heatnexus/automatik" ? flaeche._automatik : {};
    };
    const hysterese = wurzel
      .querySelectorAll(".automatik-feld")
      .find((f) => String((f.querySelector(".automatik-feldtitel") || {}).textContent) === "Hysterese Saison")
      .querySelector("input");
    hysterese.value = "0.8";
    hysterese.ausloesen("input");
    speichern.ausloesen("click");
    // Die Attrappe führt Zeitgeber selbst; die Aufrufe laufen über Microtasks durch.
    for (let runde = 0; runde < 20; runde += 1) await Promise.resolve();
    await flaeche._automatikLaeuft;
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    hass.callWS = vorherWs;
    bilanz.automatik.gemeinsamGespeichert = aufrufe;
    bilanz.automatik.entwurfNachSpeichern = flaeche._automatikHatEntwurf();
  }

  // Ein offener Dialog übersteht das Nachladen im Takt.
  flaeche._dialogeSchliessen();
  const schleier = document.createElement("div");
  schleier.className = "schleier";
  wurzel.appendChild(schleier);
  const vorherWS = hass.callWS;
  hass.callWS = async () => flaeche._automatik;
  await flaeche._automatikHolen(true);
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  bilanz.automatik.dialogBleibt = wurzel.querySelectorAll(".schleier").length === 1;
  schleier.remove();
  hass.callWS = vorherWS;

  // Frisch gebaute Felder tragen keine Eingabe; die Sperre fürs Nachladen fällt.
  flaeche._automatikBearbeitet = true;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  bilanz.automatik.sperreNachAufbau = flaeche._automatikBearbeitet;

  // Wer „Erweitert“ zuklappt, gibt die Ansicht wieder frei.
  flaeche._automatikBearbeitet = true;
  const erweitert = wurzel.querySelector(".automatik-erweitert");
  erweitert.open = false;
  erweitert.ausloesen("toggle");
  bilanz.automatik.sperreNachZuklappen = flaeche._automatikBearbeitet;

  // Nach dem Speichern baut der Reiter neu; ein offenes „Erweitert“ bleibt offen.
  erweitert.open = true;
  erweitert.ausloesen("toggle");
  const vorherSpeichern = hass.callWS;
  hass.callWS = async () => flaeche._automatik;
  await flaeche._automatikAufruf({ type: "heatnexus/automatik/einstellen" });
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  hass.callWS = vorherSpeichern;
  const neu = wurzel.querySelector(".automatik-erweitert");
  bilanz.automatik.erweitertBleibtOffen = neu !== erweitert && neu.open === true;

  // Speichern unter „Erweitert“ meldet sich nach dem Neuaufbau mit „übernommen ✓“.
  hass.callWS = async () => flaeche._automatik;
  await flaeche._automatikSpeichern(flaeche._automatik.heizkreise[0], { eigene: {} });
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  hass.callWS = vorherSpeichern;
  bilanz.automatik.gespeichert = [...wurzel.querySelectorAll(".automatik-gespeichert")].map((t) => String(t.textContent || ""));

  // Der Einrichtungsdialog schließt oben rechts; Kopf und Tasten scrollen nicht mit.
  const vorherDialog = hass.callWS;
  hass.callWS = async () => ({
    temperatur: [],
    wetter: [],
    pv: [],
    pv_ist: [],
    personen: [],
    fenster: [],
    vorrang: [{ entity_id: "binary_sensor.solaranlage", name: "Solaranlage", bereich: "" }],
  });
  // Eine eingetragene Wetter-Entität, die nicht mehr zur Wahl steht, liefert keine Vorhersage.
  const vorherKonfig = flaeche._automatik.heizkreise[0].konfig;
  flaeche._automatik.heizkreise[0].konfig = { ...vorherKonfig, wetter: "weather.alt" };
  await flaeche._automatikDialog(flaeche._automatik.heizkreise[0]);
  flaeche._automatik.heizkreise[0].konfig = vorherKonfig;
  hass.callWS = vorherDialog;
  const dialog = wurzel.querySelector(".automatik-dialog");
  bilanz.automatik.wetterOptionen = dialog
    .querySelectorAll("option")
    .filter((o) => String(o.value).startsWith("weather."))
    .map((o) => String(o.textContent || ""));
  bilanz.automatik.vorrangWahl = dialog
    .querySelectorAll("input")
    .some((e) => e.value === "binary_sensor.solaranlage");
  const kopfzeile = dialog.querySelector(".dialog-kopf");
  const kreuz = kopfzeile && kopfzeile.querySelector(".hilfe-zu");
  const inhalt = dialog.querySelector(".automatik-dialog-inhalt");
  bilanz.automatik.dialogKopf = Boolean(kreuz) && Boolean(inhalt) && !inhalt.querySelector(".dialog-leiste");
  if (kreuz) kreuz.ausloesen("click");
  bilanz.automatik.kreuzSchliesst = wurzel.querySelectorAll(".schleier").length === 0;

  // Nach „Übernehmen“ zeigt die Seite den neuen Stand, obwohl er geladen wurde, als der Dialog noch offen war.
  {
    const [kreisVorher] = flaeche._automatik.heizkreise;
    const bearbeitet = { ...kreisVorher, eingerichtet: true, konfig: { ...kreisVorher.konfig, raeume: ["sensor.raum"], wetter: "weather.test" } };
    const raum = "sensor.raum";
    const neuerStand = { ...flaeche._automatik, heizkreise: [{ ...bearbeitet, name: "Nach dem Bearbeiten" }, ...flaeche._automatik.heizkreise.slice(1)] };
    const vorherStand = flaeche._automatik;
    const vorherRuf = hass.callWS;
    hass.callWS = async (nachricht) => {
      if (nachricht.type === "heatnexus/automatik/kandidaten") {
        return {
          temperatur: [{ entity_id: raum, name: "Raum", bereich: "" }],
          wetter: [{ entity_id: bearbeitet.konfig.wetter, name: "Wetter", bereich: "" }],
          pv: [],
          pv_ist: [],
          personen: [],
          fenster: [],
          vorrang: [],
        };
      }
      return nachricht.type === "heatnexus/automatik" ? neuerStand : {};
    };
    flaeche._reiter = "automatik";
    // Die Nachricht steht fest; der Dialog braucht hier keine Auswahl.
    flaeche._automatikDialogNachricht = (k) => ({ type: "heatnexus/automatik/einstellen", heizkreis: k.heizkreis, raeume: [raum], wetter: "weather.test" });
    flaeche._dialogeSchliessen();
    await flaeche._automatikDialog(bearbeitet);
    const uebernehmen = wurzel
      .querySelector(".automatik-dialog")
      .querySelectorAll("button")
      .find((t) => String(t.textContent || "") === "Übernehmen");
    uebernehmen.ausloesen("click");
    for (let runde = 0; runde < 20; runde += 1) await Promise.resolve();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    hass.callWS = vorherRuf;
    bilanz.automatik.nachDemDialog = [
      wurzel.querySelectorAll(".schleier").length,
      wurzel.querySelectorAll("h2").some((h) => String(h.textContent || "").includes("Nach dem Bearbeiten")),
    ];
    delete flaeche._automatikDialogNachricht;
    flaeche._automatik = vorherStand;
    flaeche._gebaut = false;
    flaeche._zeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
  }

  // Mit eigenen Zielen nennt die Raum-Kachel jeden Raum mit Ist und Ziel.
  const [mitZielen] = flaeche._automatik.heizkreise;
  const vorherKennwerte = mitZielen.kennwerte;
  mitZielen.kennwerte = {
    ...vorherKennwerte,
    eigene_ziele: true,
    abweichung: -0.2,
    raeume: [{ entity_id: "climate.bad", name: "Bad", wert: 20.8, ziel: 21, heizt: true, veraltet: false }],
    vorrang: { laeuft: false, minuten: 90 },
  };
  const vorherTag = mitZielen.tag;
  mitZielen.tag = { ...vorherTag, stunden: Array.from({ length: 24 }, (_, stunde) => ({ stunde, vorrang: stunde === 10 })) };
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  bilanz.automatik.raumliste = wurzel
    .querySelectorAll(".raeume")
    .flatMap((l) => l.children.map((z) => z.children.map((t) => String(t.textContent || ""))));
  const raumKachel = wurzel.querySelectorAll(".automatik-wert").find((k) => k.classList.contains("raum"));
  bilanz.automatik.raumKachel = [...raumKachel.querySelectorAll(".zahl"), ...raumKachel.querySelectorAll(".neben")].map((teil) =>
    String(teil.textContent || "")
  );
  bilanz.automatik.raumSkalaMitListe = raumKachel.querySelectorAll(".zone").length;
  bilanz.automatik.vorrangZeile = [...wurzel.querySelectorAll(".vorrang-zeile")].map((l) => String(l.textContent || ""));
  bilanz.automatik.modusStunden = wurzel.querySelectorAll(".automatik-stunde").filter((z) => z.classList.contains("m-programm")).length;
  bilanz.automatik.stundenLegende = wurzel.querySelectorAll(".automatik-stundenlegende").length;
  bilanz.automatik.legendeHilfe = wurzel
    .querySelectorAll(".automatik-stundenlegende")
    .map((l) => l.querySelectorAll(".fragezeichen").length);
  const zehn = wurzel.querySelectorAll(".automatik-stunde").find((z) => String((z.querySelector(".uhr") || {}).textContent) === "10 Uhr");
  zehn.ausloesen("click");
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  bilanz.automatik.stundenKasten = flaeche.shadowRoot.querySelectorAll(".automatik-stundenkasten").map((k) => String((k.querySelector(".kopf") || {}).textContent || ""));
  bilanz.automatik.stundeJeKreis = Object.entries(flaeche._automatikStundeOffen || {});
  bilanz.automatik.stundeOffen = flaeche.shadowRoot.querySelectorAll(".automatik-stunde").filter((z) => z.classList.contains("offen")).length;
  flaeche._automatikStundeOffen = {};
  mitZielen.kennwerte = vorherKennwerte;
  mitZielen.tag = vorherTag;
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“: Kachel „Haus“ und Kurve „Raum laut Vorhersage“
//
// Die Kachel folgt dem Stand des Hausmodells: lernt, beobachtet, aktiv. Ohne
// Angabe vom Server (ältere Fassung) fehlt sie.
// ---------------------------------------------------------------------------
{
  const [kreis] = flaeche._automatik.heizkreise;
  const vorherKennwerte = kreis.kennwerte;
  const vorherTag = kreis.tag;
  const wurzel = flaeche.shadowRoot;
  const text = (knoten) => String((knoten || {}).textContent || "");
  const modell = { auskuehlzeit_h: 40, sonne_k_h: 0.6, heizwirkung: 0.03, wind: false, fehler: 0.3, fehler_bleibt: 0.5, vergleiche: 14, tage: 6, status: "aktiv" };
  const zeigen = (hausmodell, vorhersage = undefined) => {
    kreis.kennwerte = { ...vorherKennwerte, hausmodell };
    kreis.tag = { ...vorherTag, vorhersage };
    flaeche._reiter = "automatik";
    flaeche._gebaut = false;
    flaeche._zeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    const kachel = wurzel.querySelectorAll(".automatik-wert").find((k) => k.classList.contains("haus"));
    return {
      kachel: Boolean(kachel),
      titel: text(kachel && kachel.querySelector(".titel")),
      zahl: text(kachel && kachel.querySelector(".zahl")),
      neben: text(kachel && kachel.querySelector(".neben")),
      fuss: kachel ? kachel.querySelectorAll(".fuss").map(text) : [],
      tasten: kachel ? kachel.querySelectorAll(".automatik-knopf").map(text) : [],
      // Zahl und Einordnung öffnen den Sensor der Auskühlzeit.
      klickbar: kachel ? kachel.querySelectorAll(".klickbar").map((k) => String(k.className).split(" ")[0]) : [],
      kurve: wurzel.querySelectorAll(".al-vorhersage").length,
      legende: wurzel.querySelectorAll(".automatik-legende").flatMap((l) => l.children.map(text)),
    };
  };
  bilanz.automatikHaus = {
    aktiv: zeigen(modell, [[9, 21.4], [10, 21.3]]),
    beobachtetWenige: zeigen({ ...modell, status: "beobachtet", vergleiche: 3 }),
    beobachtetVoll: zeigen({ ...modell, status: "beobachtet", fehler: 0.36, fehler_bleibt: 0.41 }),
    lernt: zeigen({ status: "lernt", grund: "unpassend" }),
    lerntOhneGrund: zeigen({ status: "lernt", grund: null }),
    ohneAngabe: zeigen(undefined),
  };

  // „Hausmodell neu lernen“ steht in den Einstellungen und fragt vorher nach.
  zeigen(modell);
  const aufrufe = [];
  const fragen = [];
  const vorherWs = hass.callWS;
  const vorherFrage = flaeche._bestaetigen;
  hass.callWS = async (nachricht) => {
    aufrufe.push(nachricht);
    return nachricht.type === "heatnexus/automatik" ? flaeche._automatik : {};
  };
  flaeche._bestaetigen = async (titel) => {
    fragen.push(titel);
    return true;
  };
  const einstellungen = wurzel.querySelector(".automatik-erweitert");
  const taste = einstellungen.querySelectorAll(".automatik-knopf").find((k) => text(k) === "Hausmodell neu lernen");
  taste.ausloesen("click");
  for (let runde = 0; runde < 20; runde += 1) await Promise.resolve();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  hass.callWS = vorherWs;
  flaeche._bestaetigen = vorherFrage;
  bilanz.automatikHaus.frage = fragen;
  bilanz.automatikHaus.neuLernen = aufrufe.map((a) => [a.type, a.heizkreis]);

  kreis.kennwerte = vorherKennwerte;
  kreis.tag = vorherTag;
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“: Kachel „Adaptive Heizkurve“ und nachgespielte Einträge
//
// Der Fuß nennt, was das Schreiben aufhält: Modus, Woche der Messung, Tage ohne Verlauf.
// ---------------------------------------------------------------------------
{
  const [kreis] = flaeche._automatik.heizkreise;
  const vorher = { konfig: kreis.konfig, heizkurve: kreis.heizkurve, messblock: kreis.messblock, protokoll: kreis.protokoll };
  const text = (knoten) => String((knoten || {}).textContent || "");
  const kurve = { aktiv: true, schreibt: false, schreibt_ab: "2026-09-30T07:00:00+02:00", verschiebung: -0.5, grenze_k: -1, hinweise: [] };
  const zeigen = (modus, heizkurve, messblock = null) => {
    kreis.konfig = { ...vorher.konfig, modus };
    kreis.heizkurve = { ...kurve, ...heizkurve };
    kreis.messblock = messblock;
    kreis.protokoll = [
      { zeit: "2026-09-27T07:00:00+02:00", art: "einstellung", text: "Aus dem Verlauf nachgespielt.", werte: [] },
      { zeit: "2026-09-26T03:00:00+02:00", art: "haette", text: "Heizkurve −0,5 K.", werte: [], nachgespielt: true },
    ];
    flaeche._reiter = "automatik";
    flaeche._gebaut = false;
    flaeche._zeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    const kachel = flaeche.shadowRoot.querySelectorAll(".automatik-wert").find((k) => k.classList.contains("heizkurve"));
    return {
      neben: text(kachel && kachel.querySelector(".neben")),
      fuss: kachel ? kachel.querySelectorAll(".fuss").map(text) : [],
      arten: flaeche.shadowRoot.querySelectorAll(".automatik-protokoll").flatMap((l) => l.querySelectorAll(".art").map(text)),
    };
  };
  bilanz.automatikKurve = {
    beobachten: zeigen("beobachten", { vorlauf: { tage: 7 } }),
    messung: zeigen("schalten", { vorlauf: { tage: 7 } }, "haette"),
    nachgespielt: zeigen("schalten", { vorlauf: { tage: 3 } }),
    ohneVerlauf: zeigen("schalten", { vorlauf: { tage: 0, grund: "rekorder" } }),
    ohneBetriebsart: zeigen("schalten", { vorlauf: { tage: 0, grund: "betriebsart" } }),
    frist: zeigen("schalten", { vorlauf: { tage: 0, grund: "frist" } }),
    fehler: zeigen("schalten", { vorlauf: { tage: 0, grund: "fehler" } }),
    keineWerte: zeigen("schalten", { vorlauf: { tage: 0, grund: "keine_werte" } }),
    abgelaufen: zeigen("schalten", { vorlauf: { tage: 0, grund: "abgelaufen" } }),
    schreibt: zeigen("schalten", { schreibt: true, vorlauf: { tage: 7 } }),
  };
  Object.assign(kreis, vorher);
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“: Läufe der Regel im Protokoll
//
// Läufe zwischen zwei Einträgen stehen als aufklappbare Zeile; offen bleibt offen.
// ---------------------------------------------------------------------------
{
  const [kreis] = flaeche._automatik.heizkreise;
  const lauf = (zeit, kandidat, ergebnis, zaehler = null) => ({
    zeit, kandidat, zustand: "programm", zaehler, noetig: zaehler ? 3 : null, halten_bis: null, ergebnis,
    bewertungen: [{ name: "sonne", erfuellt: true, wert: 78, schwelle: 60, einheit: "%", entscheidend: true }],
  });
  kreis.regellauf = [
    lauf("2026-09-27T07:10:00+02:00", "sonnentag", "zaehlt", 2),
    lauf("2026-09-27T07:05:00+02:00", "sonnentag", "zaehlt", 1),
    lauf("2026-09-27T06:55:00+02:00", "programm", "bleibt"),
  ];
  const zeichnen = () => {
    flaeche._gebaut = false;
    flaeche._zeichnen();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    return flaeche.shadowRoot.querySelectorAll(".automatik-protokollkarte")[0];
  };
  let karte = zeichnen();
  const folge = () =>
    karte
      .querySelectorAll(".automatik-protokoll")
      .filter((l) => !l.classList.contains("automatik-regellauf"))
      .flatMap((l) => l.childNodes.map((li) => (li.classList.contains("automatik-laeufe") ? "laeufe" : "eintrag")));
  const gruppen = () => karte.querySelectorAll(".automatik-laeufe");
  const vorher = folge();
  const texte = gruppen().map((g) => String(g.querySelector("summary").textContent || "").trim());
  const zeilen = gruppen().map((g) => g.querySelector(".automatik-regellauf").childNodes.length);
  const erste = gruppen()[0].querySelector("details");
  erste.open = true;
  erste.ausloesen("toggle");
  karte = zeichnen();
  bilanz.automatikLaeufe = {
    folge: vorher,
    texte,
    zeilen,
    offen: gruppen().map((g) => !!g.querySelector("details").open),
    regellaufKarte: flaeche.shadowRoot.querySelectorAll(".kartenkopf").filter((k) => String(k.textContent || "").includes("Regellauf")).length,
  };

  // Geschrieben, ruhig, von selbst beendet: jede Zeile sagt in Worten, was geschah.
  kreis.regellauf = [
    { ...lauf("2026-09-27T16:16:00+02:00", "programm", "wechselt"), vorher: "sonnentag", bewertungen: [{ name: "thermostate", erfuellt: false, entscheidend: true }] },
    { ...lauf("2026-09-27T12:51:00+02:00", "sonnentag", "bleibt"), zustand: "sonnentag", bewertungen: [] },
    { ...lauf("2026-09-27T11:21:00+02:00", "sonnentag", "schreibt"), zustand: "sonnentag" },
  ];
  karte = zeichnen();
  gruppen().forEach((g) => {
    const bereich = g.querySelector("details");
    bereich.open = true;
    bereich.ausloesen("toggle");
  });
  karte = zeichnen();
  bilanz.automatikLaeufe.zeilenText = gruppen().flatMap((g) =>
    g.querySelector(".automatik-regellauf").childNodes.map((li) =>
      li.querySelector(".inhalt").childNodes.map((teil) => String(teil.textContent || "").trim())
    )
  );
  kreis.regellauf = [];

  // Die Kreiskarte ist ab Werk drei Spalten breit, höchstens so breit wie die gewählte Spaltenzahl.
  const breite = () => (flaeche.shadowRoot.querySelector(".automatik-bereich") || { style: {} }).style["--breite"];
  const vorherAnordnung = flaeche._anordnung;
  zeichnen();
  const abWerk = breite();
  flaeche._anordnung = { ...vorherAnordnung, automatik: { spalten: 2 } };
  zeichnen();
  bilanz.automatikLaeufe.breite = [abWerk, breite()];
  flaeche._anordnung = vorherAnordnung;
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“: Modus „Manuell mit Empfehlung“
//
// Eine offene Empfehlung steht als Hinweis mit Knopf unter dem Kreis; der Knopf
// ruft den Übernahmebefehl auf.
// ---------------------------------------------------------------------------
{
  const [kreis] = flaeche._automatik.heizkreise;
  const vorherKonfig = kreis.konfig;
  kreis.konfig = { ...vorherKonfig, modus: "empfehlen" };
  kreis.empfehlung = { zustand: "heizpause", begruendung: "Heizpause empfohlen: 22 °C Außentemperatur.", seit: "2026-09-27T07:00:00+02:00" };
  flaeche._reiter = "automatik";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  const wurzel = flaeche.shadowRoot;
  const modus = wurzel
    .querySelectorAll(".automatik-gruppe")
    .find((g) => String((g.querySelector(".automatik-gruppentitel") || {}).textContent) === "Modus");
  const hinweis = wurzel.querySelectorAll(".automatik-hinweis").find((h) => String(h.textContent).includes("Heizpause empfohlen"));
  const knopf = hinweis && hinweis.querySelector("button");
  const aufrufe = [];
  const vorherWs = hass.callWS;
  hass.callWS = async (nachricht) => {
    aufrufe.push(nachricht);
    return nachricht.type === "heatnexus/automatik" ? flaeche._automatik : {};
  };
  if (knopf) knopf.ausloesen("click");
  for (let runde = 0; runde < 20; runde += 1) await Promise.resolve();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  hass.callWS = vorherWs;
  // Der Punkt am Reiter folgt dem Sensor „Empfehlung“, auch ohne geladene Automatik.
  const vorherEntities = hass.entities;
  const sensor = "sensor.heizkreis_empfehlung";
  hass.entities = { [sensor]: { entity_id: sensor, platform: "heatnexus", translation_key: "automatik_empfehlung" } };
  const punkt = () => {
    flaeche._aktualisieren();
    const taste = wurzel.querySelector(".reiter").querySelectorAll("button").find((b) => b.dataset.reiter === "automatik");
    return Boolean(taste && taste.classList.contains("punkt"));
  };
  const punktFolge = [];
  for (const zustand of ["heizpause", "keine"]) {
    states[sensor] = { entity_id: sensor, state: zustand, attributes: {} };
    punktFolge.push(punkt());
  }
  delete states[sensor];
  hass.entities = vorherEntities;
  bilanz.automatikEmpfehlung = {
    modus: modus ? modus.querySelectorAll("button").map((t) => [String(t.textContent || "").trim(), t.getAttribute("aria-pressed")]) : [],
    hinweise: [...wurzel.querySelectorAll(".automatik-hinweis")].map((t) => String(t.textContent || "").trim()),
    knopf: knopf ? String(knopf.textContent || "").trim() : null,
    knoepfe: hinweis ? hinweis.querySelectorAll("button").map((t) => String(t.textContent || "").trim()) : [],
    markiert: Boolean(hinweis && hinweis.classList.contains("empfehlung")),
    titel: hinweis ? hinweis.querySelectorAll(".empfehlung-titel").map((t) => String(t.textContent || "").trim()) : [],
    aufrufe: aufrufe.map((a) => [a.type, a.heizkreis]),
    punkt: punktFolge,
  };
  // „Aus“ steht in derselben Auswahl wie die Modi und schaltet nur `aktiv` ab.
  {
    const aus = modus ? modus.querySelectorAll("button").find((t) => String(t.textContent || "").trim() === "Aus") : null;
    const gesendet = [];
    hass.callWS = async (nachricht) => {
      gesendet.push(nachricht);
      return flaeche._automatik;
    };
    if (aus) aus.ausloesen("click");
    for (let runde = 0; runde < 20; runde += 1) await Promise.resolve();
    clearInterval(flaeche._automatikUhr);
    flaeche._automatikUhr = null;
    hass.callWS = vorherWs;
    bilanz.automatikEmpfehlung.ausGesendet = gesendet
      .filter((n) => n.type === "heatnexus/automatik/einstellen")
      .map(({ aktiv, modus: wahl }) => ({ aktiv, modus: wahl }));
  }
  delete kreis.empfehlung;
  kreis.konfig = vorherKonfig;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Reiter „Automatik“ über alle Anlagen
//
// Die Automatik arbeitet je Heizkreis. Bei „Alle Anlagen“ stehen die Kreise
// deshalb in einem Raster, eingerichtete zuerst, mit der Anlage im Titel.
// ---------------------------------------------------------------------------
{
  const vorherDaten = flaeche._daten;
  const vorherIndex = flaeche._anlageIndex;
  const erste = vorherDaten.anlagen[0];
  flaeche._daten = {
    ...vorherDaten,
    anlagen: [
      { ...erste, id: "anlage-a", name: "Anlage A" },
      { ...erste, id: "anlage-b", name: "Anlage B" },
    ],
  };
  flaeche._anlageIndex = -1;
  const [eingerichtet] = flaeche._automatik.heizkreise;
  flaeche._automatik = {
    ...flaeche._automatik,
    heizkreise: [
      { heizkreis: "SN9-2-0", name: "Heizkreis 2", anlage: "Anlage A", anlage_id: "anlage-a", eingerichtet: false },
      { ...eingerichtet, anlage: "Anlage B", anlage_id: "anlage-b" },
    ],
  };
  flaeche._reiter = "automatik";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  const wurzel = flaeche.shadowRoot;
  bilanz.automatikAlle = {
    chips: wurzel.querySelectorAll(".automatik-kreiswahl").flatMap((wahl) => wahl.querySelectorAll('[role="tab"]')).map((chip) => String(chip.textContent || "")),
    raster: wurzel.querySelectorAll(".raster").length,
    trenner: wurzel.querySelectorAll(".anlagen-trenner").length,
    titel: [...wurzel.querySelectorAll(".karte")].map((karte) => {
      const kopf = karte.querySelector("h2");
      return kopf ? String(kopf.textContent || "").trim() : "";
    }),
  };
  flaeche._daten = vorherDaten;
  flaeche._anlageIndex = vorherIndex;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// „Alle“ zusammen und die Hilfe über alle Anlagen
//
// Zusammen steht ein Raster da, Karten gleicher Art beieinander und jede mit
// ihrer Anlage. Die Hilfe fasst immer zusammen und nennt jede Erklärung einmal.
// ---------------------------------------------------------------------------
{
  const vorherDaten = flaeche._daten;
  const vorherIndex = flaeche._anlageIndex;
  const vorherAnordnung = flaeche._anordnung;
  const erste = vorherDaten.anlagen[0];
  const gleich = { titel: "Heizgrenze", hilfe: "Ab dieser Außentemperatur heizt der Kreis." };
  flaeche._daten = {
    ...vorherDaten,
    anlagen: [
      { ...erste, id: "anlage-a", name: "Anlage A", hilfe_liste: [gleich, { titel: "Puffer", hilfe: "Speicher." }] },
      {
        ...erste,
        id: "anlage-b",
        name: "Anlage B",
        hilfe_liste: [gleich, { titel: "Kessel", hilfe: "Erzeuger." }, { titel: "Pufferspeicher", hilfe: "Speicher." }],
      },
    ],
  };
  flaeche._anlageIndex = -1;
  const wurzel = flaeche.shadowRoot;
  const karten = () =>
    wurzel.querySelector(".raster").children.map((karte) => ({
      anlagen: karte.querySelectorAll(".karten-anlage").map((marke) => String(marke.textContent)),
      titel: String((karte.querySelector("h2") || {}).textContent || "").trim(),
      verschmolzen: karte.classList.contains("verschmolzen"),
      klappen: karte.querySelectorAll(".klappkarte").length,
    }));
  const zeichnen = (reiter, einstellungen, ordnung) => {
    flaeche._anordnung = { einstellungen, ...(ordnung ? { [reiter]: { ordnung } } : {}) };
    flaeche._reiter = reiter;
    flaeche._gebaut = false;
    flaeche._zeichnen();
  };
  zeichnen("uebersicht", { alle: "getrennt" });
  const getrennt = { raster: wurzel.querySelectorAll(".raster").length, marken: wurzel.querySelectorAll(".karten-anlage").length };
  zeichnen("uebersicht", { alle: "zusammen" });
  const zusammen = { raster: wurzel.querySelectorAll(".raster").length, trenner: wurzel.querySelectorAll(".anlagen-trenner").length, karten: karten() };
  // Die verschmolzene Karte hat eine eigene Kennung und lässt sich wie jede andere verschieben.
  zeichnen("uebersicht", { alle: "zusammen" }, ["alle|stoerungen", "alle|schaubild"]);
  const gespeichert = karten().slice(0, 2);
  zeichnen("steuerung", { alle: "zusammen" });
  const steuerung = karten();
  // Jeder Reiter, der zusammenfasst, nennt an jeder Karte ihre Anlage – auch an künftigen Karten.
  const jeReiter = {};
  for (const reiter of ["uebersicht", "steuerung", "wartung", "verlauf", "zeitprogramme"]) {
    zeichnen(reiter, { alle: "zusammen" });
    const liste = karten().filter((k) => k.titel !== "HeatNexus");
    jeReiter[reiter] = { karten: liste.length, ohneAnlage: liste.filter((k) => !k.anlagen.length).map((k) => k.titel) };
  }
  // Im Anordnen-Modus: Pfeile schieben ganze Karten, am Ende ist der Pfeil gesperrt.
  flaeche._anordnen = true;
  zeichnen("uebersicht", { alle: "zusammen" });
  const griffe = (nr) => wurzel.querySelectorAll(".anordner")[nr].querySelector(".anordner-griff").querySelectorAll("button");
  const erster = griffe(0);
  const anordnen = { linksGesperrt: erster[0].disabled, rechtsGesperrt: erster[1].disabled };
  erster[1].ausloesen("click");
  flaeche._gebaut = false;
  flaeche._zeichnen();
  anordnen.nachSchritt = wurzel.querySelectorAll(".anordner").slice(0, 2).map((h) => h.dataset.kennung);
  flaeche._anordnen = false;
  zeichnen("hilfe", { alle: "getrennt" });
  const hilfe = {
    raster: wurzel.querySelectorAll(".raster").length,
    eintraege: wurzel.querySelectorAll(".hilfe-eintrag").map((e) => String(e.querySelector("summary").textContent)),
    offen: wurzel.querySelectorAll(".hilfe-eintrag").filter((e) => e.open || e.getAttribute("open") !== null).length,
  };
  bilanz.alleZusammen = { getrennt, zusammen, gespeichert, steuerung, jeReiter, anordnen, hilfe };
  flaeche._daten = vorherDaten;
  flaeche._anlageIndex = vorherIndex;
  flaeche._anordnung = vorherAnordnung;
  flaeche._reiter = "uebersicht";
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Reiter „Auswertung“
//
// Eine Karte mit einer Gruppe je Anlagenteil und einer Kachel je Kennwert. Die Kachel
// öffnet ein Fenster mit Spur, Tabelle und Tasten; ohne Ergebnis ist sie gestrichelt.
// ---------------------------------------------------------------------------
{
  const anlageId = (daten.anlagen[0] || {}).id;
  const kreis = flaeche._automatik.heizkreise.find((k) => k.eingerichtet);
  const kennung = kreis.heizkreis;
  const befund = (art, status, wert, angaben = {}, grund = null) => ({ art, status, wert, einheit: "", stufe: "vorlaeufig", angaben, grund, vergleich: {} });
  const vorlauf = (wert) => befund("vorlauf", "unauffaellig", wert, { je_tag: [["2026-10-01", 0], ["2026-10-02", 4]] });
  const stand = {
    lage: { befunde: 3, seit: "2026-08-01", unauffaellig: 1, hinweise: 0, sammelt: 1, braucht_daten: 1 },
    abschnitte: [
      { art: "haus", kennung, titel: "Heizkreis", befunde: [befund("waermespeicher", "braucht_daten", null, {}, "raeume")] },
      { art: "heizkreis", kennung, titel: "Heizkreis", befunde: [{ ...vorlauf(3.5), entity: "sensor.vorlauf_unter_soll" }, befund("naechte", "sammelt", null)] },
    ],
  };
  flaeche._befund = { [anlageId]: stand, [kreis.anlage_id]: stand };
  flaeche._befundZeit = Date.now();
  flaeche._reiter = "befund";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  const wurzel = flaeche.shadowRoot;
  const text = (knoten) => String((knoten && knoten.textContent) || "");
  const kacheln = () => [...wurzel.querySelectorAll(".befund-kachel")];
  const namen = (liste) => liste.map((k) => text(k.querySelector(".befund-kachelname")));
  const fenster = () => wurzel.querySelector(".befund-fenster");
  const gruppennamen = () => [...wurzel.querySelectorAll(".befund-gruppenname")].map((g) => g.children.map(text).join(" "));
  bilanz.befund = {
    karten: wurzel.querySelector(".raster").children.length,
    titel: [...wurzel.querySelectorAll("h2")].map(text),
    gruppen: gruppennamen(),
    kacheln: namen(kacheln()),
    leer: namen(kacheln().filter((k) => k.classList.contains("leer"))),
    gruende: kacheln().map((k) => text(k.querySelector(".befund-kachelgrund"))).filter(Boolean),
    zahl: text(kacheln()[0].querySelector(".befund-kachelzahl")),
    stufe: text(kacheln()[0].querySelector(".befund-kachelstufe")),
    stuecke: kacheln()[0].querySelectorAll(".zp-stueck").length,
    kopfzahl: text(wurzel.querySelector(".befund-kopfzahl")),
    seit: text(wurzel.querySelector(".befund-seit")),
    eingeklappt: [text(wurzel.querySelector(".befund-ohneliste").querySelector("summary")), wurzel.querySelector(".befund-ohneliste").open],
    voll: wurzel.querySelector(".raster").children[0].classList.contains("voll"),
  };

  // Das Fenster des Kennwerts mit Wert: Zahl, Spur mit Tipp je Stück, Tabelle, Verlauf.
  kacheln()[0].ausloesen("click");
  bilanz.befund.fenster = {
    titel: text(fenster().querySelector(".dialog-titel")),
    ort: text(fenster().querySelector(".befund-ort")),
    zahl: text(fenster().querySelector(".befund-wert").querySelector(".zahl")),
    beisatz: text(fenster().querySelector(".befund-wert").querySelector(".neben")),
    tipps: [...fenster().querySelector(".befund-spur").querySelectorAll(".zp-stueck")].map((s) => s.dataset.tipp),
    achse: fenster().querySelector(".befund-achse").children.map(text),
    tabelle: fenster().querySelector(".befund-vergleich").children.map(text),
    tasten: [...fenster().querySelectorAll("button")].map((t) => text(t) || t.getAttribute("aria-label")),
    klappen: [...fenster().querySelectorAll(".bf-klappe")].map((k) => k.dataset.klappe),
  };
  // Die Einzelheiten stehen anfangs offen; eine zugeklappte Zeile bleibt beim Neuladen zu.
  bilanz.befund.fenster.anfangsOffen = [...fenster().querySelectorAll(".bf-klappe")].every((k) => k.open);
  fenster().querySelector(".bf-klappe").open = false;
  // Nach dem Neuladen zeigt das offene Fenster den neuen Wert.
  flaeche._befund = { ...flaeche._befund, [anlageId]: { ...stand, abschnitte: [stand.abschnitte[0], { ...stand.abschnitte[1], befunde: [vorlauf(7)] }] } };
  flaeche._befundFensterNeu();
  bilanz.befund.fenster.nachLaden = text(fenster().querySelector(".befund-wert").querySelector(".zahl"));
  bilanz.befund.fenster.zuGeblieben = !fenster().querySelector(".bf-klappe").open;
  fenster().querySelector(".hilfe-zu").ausloesen("click");
  bilanz.befund.fenster.zu = !fenster();
  flaeche._befund = { [anlageId]: stand, [kreis.anlage_id]: stand };

  // Ohne Ergebnis: der Grund steht im Fenster, und „Zur Automatik“ führt dorthin.
  kacheln().find((k) => text(k).includes("Wärmespeicher")).ausloesen("click");
  bilanz.befund.ohne = {
    grund: text(fenster().querySelector(".befund-ohne")),
    tasten: [...fenster().querySelectorAll("button")].map((t) => text(t) || t.getAttribute("aria-label")),
  };
  [...fenster().querySelectorAll("button")].find((t) => text(t) === "Zur Automatik").ausloesen("click");
  bilanz.befund.ohne.reiter = flaeche._reiter;
  bilanz.befund.ohne.zu = !fenster();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;

  // Einzelne Fenster: Wirkung der Automatik, Räume meist zu warm, Heizgrenze als Skala.
  const detail = (abschnitt, b) => flaeche._befundDetail({ abschnitt, b, anlageId, ort: "" });
  const alles = (teile) => teile.map(text).join(" | ");
  const kessel = { art: "kessel", kennung: "/1/60/0", titel: "Kessel" };
  const heizkreis = { art: "heizkreis", kennung, titel: "Heizkreis" };
  const wirkung = {
    wochen: { schreibt: 4, haette: 4 },
    aktivitaet: [["2026-01-12", "schreibt", { heizpause: 14 }, 3], ["2026-01-19", "haette", {}, null]],
    komfort: { schreibt: 3.5, haette: 2.8 },
    starts: { schreibt: 0.4, haette: 0.6, prozent: -32, spanne: [-40, -24], mit_pv: true },
    laufzeit: { prozent: 1, spanne: [-5, 7] },
  };
  bilanz.befund.starts = alles(detail(kessel, befund("starts", "unauffaellig", -32, wirkung)));
  const leer = { ...wirkung, starts: { ...wirkung.starts, spanne: [-40, 5] } };
  bilanz.befund.startsOhneWert = alles(detail(kessel, befund("starts", "sammelt", null, leer, "wochen")));
  const jeRaum = { "sensor.a": { unter: 0, am: 5, leicht: 30, ueber: 65, stunden: 100 }, "sensor.b": { unter: 10, am: 5, leicht: 20, ueber: 65, stunden: 300 } };
  const kalender = { ...befund("pflege_wartung", "hinweis", -5, { rest_h: 900, grenze: "kalender", datum: "2026-01-05" }) };
  bilanz.befund.kalendergrenze = flaeche._befundSatz(kalender);
  bilanz.befund.zuWarm = alles(detail(heizkreis, befund("raeume", "hinweis", 95, { zu_warm: true, je_raum: jeRaum })));
  const seiten = { ein: -6.4, aus: -7.1 };
  const grenze = { ...befund("heizgrenze", "hinweis", 16.9, { abweichung: -7.1, ein: 16.6, aus: 17.9, seite: "aus", seiten, ursache: "unbekannt" }), einheit: "°C", vergleich: { eingestellt: 24 } };
  const skala = flaeche._befundSpur(grenze);
  bilanz.befund.heizgrenze = {
    wert: flaeche._befundKachelwert(grenze),
    urteil: flaeche._befundBeisatz(grenze),
    marke: Math.round(skala.marke),
    achse: skala.achse.map(([, beschriftung]) => beschriftung),
    fenster: alles(detail(heizkreis, grenze)),
    fensterPasst: alles(detail(heizkreis, { ...grenze, status: "unauffaellig" })),
    fensterRaumsoll: alles(detail(heizkreis, { ...grenze, angaben: { ...grenze.angaben, ursache: "raumsoll" } })),
    urteilEin: flaeche._befundBeisatz({ ...grenze, angaben: { ...grenze.angaben, seite: "ein", seiten: { ein: 1.5, aus: 0.2 } } }),
  };
  // Eine lange Reihe fasst die Spur zusammen; das Fenster zeigt weiter jeden Tag.
  const lang = befund("vorlauf", "unauffaellig", 2, { je_tag: Array.from({ length: 30 }, (_, i) => [`2026-10-${String(i + 1).padStart(2, "0")}`, i % 3]) });
  const langesFenster = detail(heizkreis, lang);
  const feld = langesFenster.find((t) => t.classList.contains("befund-feld"));
  const balken = [...feld.querySelectorAll(".ablesbar")];
  // Die Attrappe kennt keine Lage; mit der Tastatur zählt nur die Folge der Tage.
  const bildflaeche = feld.querySelector(".befund-bildflaeche");
  [bildflaeche, ...balken].forEach((k) => (k.getBoundingClientRect = () => ({ left: 0, right: 0, width: 0 })));
  bildflaeche.ausloesen("keydown", { key: "ArrowRight" });
  bildflaeche.ausloesen("keydown", { key: "ArrowRight" });
  bilanz.befund.lang = {
    stuecke: flaeche._befundSpur(lang).stuecke.length,
    ersterTipp: flaeche._befundSpur(lang).stuecke[0].tipp,
    balken: balken.length,
    abgelesen: [...feld.querySelectorAll(".befund-blase")].map(text),
  };

  // Mehrere Heizkreise: Was an allen aus demselben Grund fehlt, steht einmal.
  const zweiKreise = {
    lage: stand.lage,
    abschnitte: ["A", "B"].flatMap((name) => [
      { art: "haus", kennung: `hk-${name}`, titel: name, befunde: [befund("waermespeicher", "sammelt", null)] },
      {
        art: "heizkreis",
        kennung: `hk-${name}`,
        titel: name,
        befunde: [vorlauf(name === "A" ? 1 : 12), befund("naechte", name === "A" ? "sammelt" : "braucht_daten", null, {}, name === "A" ? null : "raeume")],
      },
    ]),
  };
  flaeche._befund = { [anlageId]: zweiKreise };
  flaeche._reiter = "befund";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  bilanz.befund.mehrere = {
    gruppen: gruppennamen(),
    jeGruppe: [...wurzel.querySelectorAll(".befund-kacheln")].map((g) => namen([...g.children])),
  };
  flaeche._befund = { [anlageId]: stand, [kreis.anlage_id]: stand };

  // Unter „Alle“ stehen beide Anlagen in einer Karte: jede Gruppe mit ihrer Anlage,
  // kein Verweis auf den fremden Kessel.
  const vorherDaten = flaeche._daten;
  const vorherIndex = flaeche._anlageIndex;
  flaeche._daten = {
    ...vorherDaten,
    anlagen: [
      { ...vorherDaten.anlagen[0], id: "anlage-a", name: "Anlage A" },
      { ...vorherDaten.anlagen[0], id: "anlage-b", name: "Anlage B" },
    ],
  };
  flaeche._anlageIndex = -1;
  const ohneKessel = {
    lage: { ...stand.lage },
    abschnitte: [...stand.abschnitte, { art: "waermeerzeuger", kennung: "", titel: "", befunde: [] }],
  };
  const mitKessel = {
    lage: { befunde: 2, seit: "2026-07-15", unauffaellig: 1, hinweise: 1, sammelt: 0, braucht_daten: 0 },
    abschnitte: [
      { art: "heizkreis", kennung: "SN9-2-0", titel: "Heizkreis 2", befunde: [befund("vorlauf", "hinweis", 12)] },
      { art: "kessel", kennung: "/1/60/0", titel: "Anlage B", befunde: [befund("laufzeit", "unauffaellig", 2.4)] },
      { art: "abgas", kennung: "geraet-1", titel: "PuroWIN", befunde: [befund("abgas", "unauffaellig", 14.5)] },
    ],
  };
  flaeche._befund = { "anlage-a": ohneKessel, "anlage-b": mitKessel };
  flaeche._reiter = "befund";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  bilanz.befundAlle = {
    raster: wurzel.querySelectorAll(".raster").length,
    karten: wurzel.querySelector(".raster").children.length,
    trenner: wurzel.querySelectorAll(".anlagen-trenner").length,
    kopfzahl: text(wurzel.querySelector(".befund-kopfzahl")),
    seit: text(wurzel.querySelector(".befund-seit")),
    gruppen: gruppennamen(),
    verweise: wurzel.querySelectorAll(".befund-verweis").length,
  };
  // Der Verweis steht, solange keine Anlage einen Kessel hat.
  flaeche._befund = { "anlage-a": ohneKessel };
  flaeche._gebaut = false;
  flaeche._zeichnen();
  bilanz.befundAlle.verweisOhneKessel = [...wurzel.querySelectorAll(".befund-verweis")].map(text);
  flaeche._daten = vorherDaten;
  flaeche._anlageIndex = vorherIndex;
  flaeche._befund = { [anlageId]: stand, [kreis.anlage_id]: stand };

  // Im Reiter Automatik stehen dieselben Kacheln; eine Kachel öffnet ihr Fenster, die Taste den Reiter.
  flaeche._reiter = "automatik";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  clearInterval(flaeche._automatikUhr);
  flaeche._automatikUhr = null;
  const kompakt = wurzel.querySelector(".befund-kompakt");
  bilanz.befund.automatik = {
    kacheln: kompakt.querySelectorAll(".befund-kachel").length,
    optimierung: wurzel.querySelectorAll(".optimierung-art").length + wurzel.querySelectorAll(".automatik-optimierung").length,
  };
  kompakt.querySelector(".befund-kachel").ausloesen("click");
  bilanz.befund.automatik.fenster = text(fenster() && fenster().querySelector(".dialog-titel"));
  flaeche._befundFensterSchliessen();
  [...kompakt.querySelectorAll("button")].find((t) => text(t) === "Alle Kennwerte").ausloesen("click");
  bilanz.befund.automatik.nachKlick = flaeche._reiter;
  flaeche._befund = undefined;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Reiter „Wartung“ mit Pflege und Brennstoff
//
// Pflege und Brennstoff stehen als Kacheln im Reiter Wartung, nicht in der Auswertung.
// Die Karte Brennstoff trägt ihre Tasten auch ohne bekannten Vorrat.
// ---------------------------------------------------------------------------
{
  const anlage = daten.anlagen[0];
  const kessel = anlage.wartung.restlaufzeiten[0].geraet;
  const befund = (art, status, wert, angaben = {}, grund = null) => ({ art, status, wert, einheit: "d", stufe: "belastbar", angaben, grund, vergleich: {} });
  const lager = { ...befund("brennstoff", "braucht_daten", null, { einheit: "t" }, "vorrat"), eingabe: { art: "vorrat", entity: "number.brennstoffvorrat" } };
  const stand = {
    lage: { befunde: 4, seit: "2026-08-01", unauffaellig: 2, hinweise: 1, sammelt: 0, braucht_daten: 1 },
    abschnitte: [
      { art: "heizkreis", kennung: "hk", titel: "Heizkreis", befunde: [{ ...befund("vorlauf", "unauffaellig", 3.5), einheit: "%" }] },
      {
        art: "pflege",
        kennung: kessel,
        titel: "PuroWIN",
        befunde: [
          befund("pflege_kaminkehrer", "unauffaellig", null, { ereignis: true, erledigt: [] }),
          befund("pflege_asche", "hinweis", 3, { zuletzt: "2026-09-18", datum: "2099-01-01", rest_h: 85, erledigt: [] }),
        ],
      },
      { art: "brennstoff", kennung: kessel, titel: "PuroWIN", befunde: [lager] },
    ],
  };
  const wurzel = flaeche.shadowRoot;
  const text = (knoten) => String((knoten && knoten.textContent) || "");
  const zeigen = (reiter, befundStand, wartung = anlage.wartung) => {
    flaeche._daten = { ...daten, anlagen: [{ ...anlage, wartung }, ...daten.anlagen.slice(1)] };
    flaeche._befund = befundStand;
    flaeche._befundZeit = Date.now();
    flaeche._reiter = reiter;
    flaeche._gebaut = false;
    flaeche._zeichnen();
  };
  const karten = () => wurzel.querySelector(".raster").children;
  const karte = (titel) => karten().find((k) => text(k.querySelector("h2")) === titel);
  const kachelnamen = (wo) => [...wo.querySelectorAll(".befund-kachelname")].map(text);
  // Der Vorrat ist eine Kachel, die Werte der Steuerung stehen als Zeilen darunter.
  const brennstoffnamen = (wo) => [...kachelnamen(wo), ...[...wo.querySelectorAll(".status-zeile")].map((z) => text(z.querySelector(".titel")))];
  const tasten = (wo) => [...wo.querySelectorAll(".kachel-fuss"), ...wo.querySelectorAll(".zp-taste")].map(text);
  const vorherDaten = flaeche._daten;

  zeigen("befund", { [anlage.id]: stand });
  bilanz.wartungKacheln = { auswertung: kachelnamen(wurzel), auswertungZahl: text(wurzel.querySelector(".befund-seit")) };

  zeigen("wartung", { [anlage.id]: stand });
  const pflege = karte("Pflege");
  const brennstoff = karte("Brennstoff");
  Object.assign(bilanz.wartungKacheln, {
    titel: karten().map((k) => text(k.querySelector("h2"))),
    pflege: kachelnamen(pflege),
    pflegeZahl: text(pflege.querySelector(".befund-kopfzahl")),
    pflegeLeer: kachelnamen(pflege.querySelectorAll(".befund-kachel").find((k) => k.classList.contains("leer"))),
    brennstoff: brennstoffnamen(brennstoff),
    brennstoffKacheln: kachelnamen(brennstoff),
    wert: text(brennstoff.querySelector(".status-zeile").querySelector(".wert")),
    tasten: tasten(brennstoff),
  });
  brennstoff.querySelector(".kachel-fuss").ausloesen("click");
  bilanz.wartungKacheln.dialog = text(wurzel.querySelector(".dialog-titel"));
  flaeche._dialogeSchliessen();

  // An der BioWIN steht dort auch die Taste des Vorratsbehälters; sie fragt nach und drückt dann.
  const mitTaste = { ...anlage.wartung, tasten: [{ entity: "button.vorratsbehaelter_befuellt", titel: "Vorratsbehälter befüllt", geraet: kessel }] };
  zeigen("wartung", { [anlage.id]: stand }, mitTaste);
  const behaelter = [...karte("Brennstoff").querySelectorAll(".zp-taste")].find((t) => text(t) === "Vorratsbehälter befüllt");
  const vorher = dienstAufrufe.length;
  behaelter.ausloesen("click");
  const frage = text(wurzel.querySelector(".dialog-text"));
  [...wurzel.querySelectorAll(".dialog-taste")].find((t) => text(t) === "Ausführen").ausloesen("click");
  for (let runde = 0; runde < 5; runde++) await Promise.resolve();
  bilanz.wartungKacheln.behaelter = { tasten: tasten(karte("Brennstoff")), frage, aufruf: dienstAufrufe.slice(vorher) };

  // Ohne Vorrat ist der Befüllgrad der Steuerung eine Zeile, mit Vorrat eine Zeile im Fenster. Der Verbrauch
  // zieht zu den Zählerständen, außer der Nutzer hat diese Karte ausgeblendet.
  const befuellgrad = { entity: "sensor.befuellgrad_lagerraum", titel: "Befüllgrad Lagerraum", teil: "PuroWIN", geraet: kessel, adresse: "43/78" };
  const verbrauch = { entity: "sensor.brennstoffverbrauch", titel: "Brennstoffverbrauch gesamt", teil: "PuroWIN", geraet: kessel, adresse: "23/103", zaehler: true };
  const mitZaehler = { ...anlage.wartung, brennstoff: [...(anlage.wartung.brennstoff || []), befuellgrad, verbrauch] };
  const mitVorrat = { ...lager, status: "unauffaellig", wert: 90, grund: null, angaben: { einheit: "t", bestand: 3.2 } };
  const austragung = befund("pflege_ascheaustragung", "sammelt", 3, { rest_kg: 60, datum: "2099-01-01" });
  const vollerStand = {
    ...stand,
    abschnitte: [
      { ...stand.abschnitte[1], befunde: [...stand.abschnitte[1].befunde, austragung] },
      { ...stand.abschnitte[2], befunde: [mitVorrat] },
    ],
  };
  const zaehlerzeilen = () => text(karte("Zählerstände")).includes("Brennstoffverbrauch gesamt");
  zeigen("wartung", { [anlage.id]: stand }, mitZaehler);
  bilanz.wartungKacheln.ohneVorrat = brennstoffnamen(karte("Brennstoff"));
  zeigen("wartung", { [anlage.id]: vollerStand }, mitZaehler);
  const selbst = karte("Pflege").querySelector(".befund-vonselbst");
  bilanz.wartungKacheln.mitVorrat = {
    kacheln: brennstoffnamen(karte("Brennstoff")),
    beiZaehlern: zaehlerzeilen(),
    pflege: kachelnamen(karte("Pflege")),
    pflegeRest: text(karte("Pflege").querySelector(".befund-kachelstufe")),
    selbst: selbst.children.map(text),
  };
  selbst.ausloesen("click");
  bilanz.wartungKacheln.mitVorrat.selbstFenster = text(wurzel.querySelector(".dialog-titel"));
  flaeche._befundFensterSchliessen();
  karte("Brennstoff").querySelector(".befund-kachel").ausloesen("click");
  bilanz.wartungKacheln.mitVorrat.fenster = wurzel.querySelectorAll(".bf-zeile").some((z) => text(z).startsWith("Befüllgrad laut Steuerung"));
  flaeche._befundFensterSchliessen();
  const ohneWert = { ...stand.abschnitte[1], befunde: [befund("pflege_ascheaustragung", "braucht_daten", null, {}, "pflege")] };
  zeigen("wartung", { [anlage.id]: { ...vollerStand, abschnitte: [ohneWert] } }, mitZaehler);
  bilanz.wartungKacheln.selbstOhneWert = wurzel.querySelectorAll(".befund-vonselbst").length;
  const anordnungVorher = flaeche._anordnung;
  flaeche._anordnung = { ...anordnungVorher, wartung: { versteckt: [`${anlage.id}|zaehler`] } };
  zeigen("wartung", { [anlage.id]: vollerStand }, mitZaehler);
  bilanz.wartungKacheln.zaehlerVersteckt = brennstoffnamen(karte("Brennstoff"));
  // Unter „Alle“ zusammen ist die gemeinsame Karte ausgeblendet, nicht die der Anlage.
  const wieBisher = [flaeche._alleAnlagen, flaeche._alleStil];
  flaeche._alleAnlagen = () => true;
  flaeche._alleStil = () => "zusammen";
  flaeche._anordnung = { ...anordnungVorher, wartung: { versteckt: ["alle|zaehler"] } };
  bilanz.wartungKacheln.gemeinsamVersteckt = flaeche
    ._wartungZaehlerTrennen(anlage, flaeche._befundGruppenVon(anlage, ["brennstoff"]), mitZaehler)
    .brennstoff.map((zeile) => zeile.titel);
  [flaeche._alleAnlagen, flaeche._alleStil] = wieBisher;
  flaeche._anordnung = anordnungVorher;

  // Eine Wärmequelle mit Säcken: je Größe eine Taste, die größte zuerst, rechts daran die Rücknahme.
  // Ihre Reinigung zählt HeatNexus selbst; ohne Rest führt das Fenster zum Eintragen.
  const quelle = "steuerung-PST11N015-waermequelle-q1";
  const reinigung = { art: "datum", entity: "date.quelle_letzte_reinigung", pflege: "reinigung", rest: "number.quelle_rest", erledigt: "button.quelle_reinigung_erledigt" };
  const ohneRest = { ...befund("pflege_reinigung", "braucht_daten", null, {}, "pflege"), eingabe: reinigung };
  const mitRest = { ...befund("pflege_reinigung", "sammelt", null, { rest_h: 500, laufzeit: true, intervall_h: 1000, erledigt: [] }), eingabe: reinigung };
  const quellenLager = { ...lager, eingabe: { art: "vorrat", entity: "number.quelle_vorrat" } };
  const quellenStand = (pflegeBefund) => ({
    ...stand,
    abschnitte: [
      { art: "pflege", kennung: quelle, titel: "FireWIN", befunde: [pflegeBefund] },
      { art: "brennstoff", kennung: quelle, titel: "FireWIN", befunde: [quellenLager] },
    ],
  });
  ["15000", "12500"].forEach((gramm) => {
    flaeche._hass.states[`button.sack_${gramm}`] = { entity_id: `button.sack_${gramm}`, state: "unknown", attributes: { gewicht_kg: Number(gramm) / 1000 } };
  });
  const saecke = [
    { entity: "button.sack_12500", titel: "Sack 12,5 kg eingefüllt", geraet: quelle },
    { entity: "button.sack_15000", titel: "Sack 15 kg eingefüllt", geraet: quelle },
  ];
  const quellenMeldungen = [];
  flaeche.addEventListener("hass-notification", (ereignis) => quellenMeldungen.push(ereignis.detail && ereignis.detail.message));
  const sackRunde = async () => {
    for (let runde = 0; runde < 5; runde++) await Promise.resolve();
  };
  zeigen("wartung", { [anlage.id]: quellenStand(ohneRest) }, { ...anlage.wartung, saecke });
  const quellenKarte = karte("Brennstoff");
  const leerePflege = karte("Pflege").querySelector(".befund-kachel");
  const vorSack = dienstAufrufe.length;
  const paare = [...quellenKarte.querySelectorAll(".befund-sack")];
  paare[0].querySelector(".zp-taste").ausloesen("click");
  await sackRunde();
  paare[0].querySelector(".befund-sackzurueck").ausloesen("click");
  await sackRunde();
  bilanz.wartungKacheln.quelle = {
    saecke: paare.map((paar) => text(paar.querySelector(".zp-taste"))),
    zurueck: paare.map((paar) => paar.querySelector(".befund-sackzurueck").getAttribute("aria-label")),
    aufrufe: dienstAufrufe.slice(vorSack),
    meldungen: quellenMeldungen.slice(),
    fuss: quellenKarte.querySelectorAll(".kachel-fuss").map(text),
    pflegeLeer: leerePflege.classList.contains("leer"),
    pflegeGrund: text(leerePflege.querySelector(".befund-kachelgrund")),
  };
  leerePflege.ausloesen("click");
  bilanz.wartungKacheln.quelle.fensterOhneRest = {
    grund: text(wurzel.querySelector(".befund-ohne")),
    tasten: wurzel.querySelectorAll(".bf-haupt").map(text),
  };
  flaeche._befundFensterSchliessen();
  zeigen("wartung", { [anlage.id]: quellenStand(mitRest) }, { ...anlage.wartung, saecke });
  karte("Pflege").querySelector(".befund-kachel").ausloesen("click");
  const zeilen = wurzel.querySelector(".befund-vergleich").children.map(text);
  const vorErledigt = dienstAufrufe.length;
  wurzel.querySelectorAll(".bf-haupt").find((t) => text(t) === "Erledigt").ausloesen("click");
  const erledigtFrage = text([...wurzel.querySelectorAll(".dialog-text")].pop());
  [...wurzel.querySelectorAll(".dialog-taste")].find((t) => text(t) === "Eintragen").ausloesen("click");
  await sackRunde();
  bilanz.wartungKacheln.quelle.fensterMitRest = {
    zeilen,
    erledigtFrage,
    erledigtAufruf: dienstAufrufe.slice(vorErledigt),
  };
  flaeche._dialogeSchliessen();
  flaeche._befundFensterSchliessen();

  // Ohne Stand der Auswertung bleiben die Listen der Steuerung.
  zeigen("wartung", {});
  bilanz.wartungKacheln.ohneAuswertung = {
    titel: karten().map((k) => text(k.querySelector("h2"))),
    kacheln: wurzel.querySelectorAll(".befund-kachel").length,
  };
  flaeche._daten = vorherDaten;
  flaeche._befund = undefined;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Karte „Im Blick“ der Übersicht
//
// Ohne eigene Wahl stehen dort der Vorrat, die nächste Pflege und Kennwerte mit Hinweis.
// „In Übersicht zeigen“ im Fenster eines Kennwerts macht daraus die eigene Wahl je Anlage.
// ---------------------------------------------------------------------------
{
  const anlage = daten.anlagen[0];
  const kessel = anlage.wartung.restlaufzeiten[0].geraet;
  const befund = (art, status, wert, angaben = {}, grund = null) => ({ art, status, wert, einheit: "d", stufe: "belastbar", angaben, grund, vergleich: {} });
  const stand = {
    lage: { befunde: 5, seit: "2026-08-01", unauffaellig: 3, hinweise: 1, sammelt: 0, braucht_daten: 1 },
    abschnitte: [
      { art: "heizkreis", kennung: "hk", titel: "Heizkreis", befunde: [{ ...befund("vorlauf", "unauffaellig", 3.5), einheit: "%" }, { ...befund("raeume", "hinweis", 54), einheit: "%" }] },
      {
        art: "pflege",
        kennung: kessel,
        titel: "PuroWIN",
        befunde: [
          befund("pflege_hauptreinigung", "unauffaellig", 40, { zuletzt: "2026-09-18", datum: "2099-02-01", erledigt: [] }),
          befund("pflege_asche", "unauffaellig", 12, { zuletzt: "2026-09-18", datum: "2099-01-01", erledigt: [] }),
        ],
      },
      { art: "brennstoff", kennung: kessel, titel: "PuroWIN", befunde: [befund("brennstoff", "unauffaellig", 40, { einheit: "t", bestand: 3 })] },
    ],
  };
  const wurzel = flaeche.shadowRoot;
  const text = (knoten) => String((knoten && knoten.textContent) || "");
  const zeigen = (reiter, befundStand) => {
    flaeche._befund = befundStand;
    flaeche._befundZeit = Date.now();
    flaeche._reiter = reiter;
    flaeche._gebaut = false;
    flaeche._zeichnen();
  };
  const karte = () => wurzel.querySelector(".raster").children.find((k) => text(k.querySelector("h2")) === "Im Blick");
  const kacheln = () => [...karte().querySelectorAll(".befund-kachelname")].map(text);
  const nadel = () => wurzel.querySelector(".befund-nadel");
  const gesendet = [];
  const vorherWS = hass.callWS;
  hass.callWS = async (nachricht) => {
    gesendet.push(nachricht);
    return { gespeichert: true };
  };
  const vorherAnordnung = flaeche._anordnung;

  zeigen("uebersicht", { [anlage.id]: stand });
  bilanz.imBlick = { vorgabe: kacheln(), folge: wurzel.querySelector(".raster").children.map((k) => text(k.querySelector("h2"))).slice(0, 3) };

  // Die Kachel öffnet dasselbe Fenster; dort steht die Wahl als Schalter.
  karte().querySelector(".befund-kachel").ausloesen("click");
  const schalter = () => nadel().querySelector(".automatik-schalter").classList.contains("an");
  bilanz.imBlick.fenster = { titel: text(wurzel.querySelector(".dialog-titel")), taste: text(nadel()), an: nadel().getAttribute("aria-checked") };
  bilanz.imBlick.fensterSchalter = schalter();
  nadel().ausloesen("click");
  bilanz.imBlick.abgewaehlt = {
    taste: text(nadel()),
    an: nadel().getAttribute("aria-checked"),
    schalter: schalter(),
    kacheln: kacheln(),
    gesendet: gesendet.at(-1),
  };
  flaeche._befundFensterSchliessen();

  // Aus der Auswertung kommt ein weiterer Kennwert dazu.
  zeigen("befund", { [anlage.id]: stand });
  [...wurzel.querySelectorAll(".befund-kachel")].find((k) => text(k).includes("Vorlauf unter Soll")).ausloesen("click");
  nadel().ausloesen("click");
  flaeche._befundFensterSchliessen();
  zeigen("uebersicht", { [anlage.id]: stand });
  bilanz.imBlick.gewaehlt = { kacheln: kacheln(), eigene: flaeche._einstellungen().im_blick[anlage.id] };

  // Eine leere eigene Wahl nennt den Weg; ohne Auswertung fehlt die Karte, beim Laden steht sie schon.
  flaeche._anordnung = { ...flaeche._anordnung, einstellungen: { ...flaeche._einstellungen(), im_blick: { [anlage.id]: [] } } };
  zeigen("uebersicht", { [anlage.id]: stand });
  bilanz.imBlick.leer = text(karte().querySelector(".befund-ohne"));
  zeigen("uebersicht", {});
  bilanz.imBlick.ohneAuswertung = karte().hidden === true;
  flaeche._befund = undefined;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  bilanz.imBlick.laedt = { verborgen: karte().hidden === true, text: text(karte().querySelector(".befund-imblick")) };
  for (let runde = 0; runde < 5; runde++) await Promise.resolve();

  hass.callWS = vorherWS;
  flaeche._anordnung = vorherAnordnung;
  flaeche._befund = undefined;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Auswertung: Gruppen als Raster, Gründe statt „Sammelt noch Tage“, Wortlaut am Abgas
// ---------------------------------------------------------------------------
{
  const anlageId = (daten.anlagen[0] || {}).id;
  const befund = (art, status, wert, angaben = {}, grund = null) => ({ art, status, wert, einheit: "", stufe: "vorlaeufig", angaben, grund, vergleich: {} });
  const energie = befund("energie", "braucht_daten", null, { gradtage: 0, heiztage: 75 }, "aussen");
  const speicher = { ...befund("waermespeicher", "sammelt", null, { tage: 13 }), fortschritt: { stand: 1, ziel: 14, art: "vergleichstage" } };
  const fertig = befund("waermespeicher", "sammelt", null, {}, "ungenau");
  const abgas = { ...befund("abgas", "unauffaellig", 5.2, { je_tag: [["2026-11-01", 57.3], ["2026-11-02", 62.5]], bezug_k: 57.3 }), einheit: "K" };
  const spur = flaeche._befundSpur(abgas);
  // Im Fenster jeder Tag als Balken: die Achse mit Einheit, der Bezug als Linie.
  const tage = Array.from({ length: 14 }, (_, nr) => [`2026-11-${String(nr + 1).padStart(2, "0")}`, 60 + nr]);
  const bild = flaeche._befundBild({ ...abgas, angaben: { ...abgas.angaben, je_tag: tage } });
  const bildtexte = bild.querySelectorAll("text").map((knoten) => knoten.textContent);
  bilanz.befundGruende = {
    aussen: [flaeche._befundGrundKurz(energie), flaeche._befundGrund(energie)],
    speicher: flaeche._befundGrund(speicher),
    ungenau: flaeche._befundGrund(fertig),
    abgas: { wert: flaeche._befundKachelwert(abgas), beisatz: flaeche._befundBeisatz(abgas), tipp: spur.stuecke[1].tipp, achse: spur.achse[1][1], achseOhneDatum: flaeche._befundSpur({ ...abgas, angaben: { ...abgas.angaben, ohne_reinigungsdatum: true } }).achse[1][1], bild: bildtexte },
  };
  flaeche._befund = {
    [anlageId]: {
      lage: { seit: "2026-08-01" },
      abschnitte: [
        { art: "heizkreis", kennung: "hk", titel: "Hebebühne", befunde: [befund("vorlauf", "unauffaellig", 3.5)] },
        { art: "kessel", kennung: "/1/60/0", titel: "Kessel", befunde: [energie] },
        { art: "waermeerzeuger", kennung: "", titel: "", befunde: [] },
      ],
    },
  };
  flaeche._befundZeit = Date.now();
  flaeche._reiter = "befund";
  flaeche._gebaut = false;
  flaeche._zeichnen();
  const raster = flaeche.shadowRoot.querySelector(".befund-gruppen");
  bilanz.befundGruende.raster = raster.children.map((feld) => ({
    ganz: feld.classList.contains("befund-ganz"),
    teile: feld.children.map((kind) => String(kind.className).split(" ")[0]),
  }));
  bilanz.befundGruende.name = String(raster.querySelector(".befund-eigenname").textContent);
  flaeche._befund = undefined;
  flaeche._gebaut = false;
}

// ---------------------------------------------------------------------------
// Misslungenes Speichern
//
// Die Attrappe wirft bei jedem `callWS`. Wer die Farbwahl anfasst, muss das
// erfahren – sonst springt die Ansicht beim nächsten Laden zurück.
// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Störspeicher: Zeilen, Tasten im Detail, Dienstaufruf
// ---------------------------------------------------------------------------
// Erst hier: Der Übersichtslauf oben prüft den Weg ohne Störspeicher.
const speicherZustand = flaeche._hass.states["sensor.stoerspeicher"];
if (speicherZustand) speicherZustand.attributes.eintraege = STOERSPEICHER;
flaeche._reiter = "uebersicht";
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();
// Die Übersicht zeigt die ganze Liste, die Wartung dieselbe im Fenster.
const speicherUebersicht = {
  zeilen: flaeche.shadowRoot.querySelectorAll(".stoerspeicher-zeile").length,
  kacheln: [...flaeche.shadowRoot.querySelectorAll(".stoerspeicher-kachel")].map((k) => String(k.className)),
  kachelTasten: [...flaeche.shadowRoot.querySelectorAll(".stoerspeicher-taste")].map((t) => t.getAttribute("aria-label")),
};
const speicherSprung = () => [...flaeche.shadowRoot.querySelectorAll(".befund-sprung")].find((t) => /Meldung/.test(String(t.textContent || "")));
speicherZustand.attributes.eintraege = [ANLIEGEND];
flaeche._aktualisieren();
speicherUebersicht.zeilenNachher = flaeche.shadowRoot.querySelectorAll(".stoerspeicher-zeile").length;
speicherZustand.attributes.eintraege = STOERSPEICHER;
flaeche._reiter = "wartung";
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();
speicherSprung().ausloesen("click");
const speicherFenster = flaeche.shadowRoot.querySelector(".schleier");
const fensterKacheln = speicherFenster.querySelectorAll(".stoerspeicher-kachel").length;
const speicherZeilen = [...speicherFenster.querySelectorAll(".stoerspeicher-zeile")];
const speicherMuell = speicherFenster.querySelectorAll(".stoerspeicher-muell").length;
const leerenTasten = [...speicherFenster.querySelectorAll(".stoerspeicher-kopf")]
  .flatMap((kopf) => [...kopf.querySelectorAll(".befund-sprung")]);
// Ein neuer Stand kommt im offenen Fenster an.
speicherZustand.attributes.eintraege = [ANLIEGEND];
flaeche._aktualisieren();
const zeilenNachher = speicherFenster.querySelectorAll(".stoerspeicher-zeile").length;
speicherZustand.attributes.eintraege = STOERSPEICHER;
flaeche._aktualisieren();
speicherFenster.querySelector(".dialog-taste").ausloesen("click");
flaeche._reiter = "uebersicht";
flaeche._gebaut = false;
flaeche._zeichnen();
flaeche._aktualisieren();
flaeche._stoerspeicherDetail(ANLIEGEND, "sensor.stoerspeicher");
const tasten = [...flaeche.shadowRoot.querySelectorAll(".dialog-taste")].map((t) => String(t.textContent || "").trim());
const dialogTasten = () => [...flaeche.shadowRoot.querySelectorAll(".dialog-taste")].map((t) => String(t.textContent || "").trim());
const detailTasten = (eintrag) => {
  // Die erste Taste jedes offenen Dialogs ist „Schließen“.
  for (const offen of flaeche.shadowRoot.querySelectorAll(".schleier")) offen.querySelector(".dialog-taste").ausloesen("click");
  flaeche._stoerspeicherDetail({ ...ANLIEGEND, ...eintrag }, "sensor.stoerspeicher");
  const aus = dialogTasten();
  flaeche.shadowRoot.querySelector(".schleier").querySelector(".dialog-taste").ausloesen("click");
  return aus;
};
const tastenVarianten = {
  kessel: detailTasten({ zuruecksetzbar: true, quittierbar: true }),
  erledigt: detailTasten({ aktiv: false, zuruecksetzbar: false, quittierbar: false, loeschbar: true }),
  beides: detailTasten({ aktiv: false, zuruecksetzbar: false, quittierbar: true, loeschbar: true }),
};
const echtesBestaetigen = flaeche._bestaetigen;
flaeche._bestaetigen = async () => true;
const vorQuittung = dienstAufrufe.length;
await flaeche._stoerspeicherAktion("quittieren", ANLIEGEND, "sensor.stoerspeicher");
const vorLeeren = dienstAufrufe.length;
await flaeche._stoerspeicherLeeren("sensor.stoerspeicher");
const leerenAufruf = dienstAufrufe[vorLeeren];
flaeche._bestaetigen = echtesBestaetigen;
bilanz.stoerspeicher = {
  zeilen: speicherZeilen.length,
  fensterKacheln,
  zeilenNachher,
  uebersicht: speicherUebersicht,
  tastenVarianten,
  meldungsstand: (() => {
    const stufe = (...staende) => {
      const stoerungen = staende.map((state, i) => {
        flaeche._hass.states[`sensor.text${i}`] = { entity_id: `sensor.text${i}`, state, attributes: {} };
        flaeche._hass.states[`binary_sensor.m${i}`] = { entity_id: `binary_sensor.m${i}`, state, attributes: {} };
        return { entity: `sensor.text${i}`, melder: `binary_sensor.m${i}` };
      });
      return flaeche._stoerungsstufe({ stoerungen });
    };
    return { getrennt: stufe("unavailable", "unavailable"), teils: stufe("unavailable", "off"), ohneZeilen: stufe() };
  })(),
  stoerungImKopf: flaeche._stoerungsstufe({ stoerungen: [], stoerspeicher: "sensor.stoerspeicher" }),
  stufen: (() => {
    const stufe = (eintraege) => {
      flaeche._hass.states["sensor.stufe"] = { entity_id: "sensor.stufe", state: "1", attributes: { eintraege } };
      return flaeche._stoerungsstufe({ stoerungen: [], stoerspeicher: "sensor.stufe" });
    };
    // Eine Gerätezeile mit E346; ihr Melder liegt an.
    const mitZeile = (eintraege) => {
      flaeche._hass.states["sensor.zeile"] = {
        entity_id: "sensor.zeile",
        state: "Verkleidungstür offen",
        attributes: { stoerung_aktiv: true, meldungen: [{ code: 346 }] },
      };
      flaeche._hass.states["sensor.stufe"] = { entity_id: "sensor.stufe", state: "1", attributes: { eintraege } };
      return flaeche._stoerungsstufe({ stoerungen: [{ entity: "sensor.zeile" }], stoerspeicher: "sensor.stufe" });
    };
    return {
      leer: stufe([]),
      info: stufe([{ aktiv: true, symbol: "I" }]),
      fehler: stufe([{ aktiv: true, symbol: "I" }, { aktiv: true, symbol: "E" }]),
      alarm: stufe([{ aktiv: true, symbol: "I" }, { aktiv: true, symbol: "A" }]),
      erledigt: stufe([{ aktiv: false, symbol: "A" }]),
      zeileOhneEintrag: mitZeile([{ aktiv: true, symbol: "I", code: 9 }]),
      zeileImSpeicher: mitZeile([{ aktiv: true, symbol: "I", code: 346 }]),
      infoOhneSpeicher: (() => {
        const attributes = { stoerung_aktiv: true, meldungen: [{ code: 524, symbol: "I", kind: "Info" }] };
        flaeche._hass.states["sensor.zeile"] = { entity_id: "sensor.zeile", state: "Wartung", attributes };
        return flaeche._stoerungsstufe({ stoerungen: [{ entity: "sensor.zeile" }] });
      })(),
    };
  })(),
  muell: speicherMuell,
  leeren: leerenTasten.map((t) => String(t.textContent || "").trim()),
  leerenAufruf,
  tasten,
  aufruf: dienstAufrufe[vorQuittung],
};

const meldungen = [];
flaeche.addEventListener("hass-notification", (ereignis) => {
  meldungen.push(ereignis.detail && ereignis.detail.message);
});
hass.callWS = async () => {
  throw new Error("kein Server im Test");
};
flaeche._darstellungSetzen({ farbsatz: "kontrast" });
await Promise.resolve();
await Promise.resolve();
bilanz.meldungBeimSpeichern = meldungen;

// ---------------------------------------------------------------------------
// Abzeichen der Automatik am Heizkreis: verborgen im Programm, sonst die
// Kurzfassung des Zustands; ein Klick öffnet den Reiter „Automatik“.
// ---------------------------------------------------------------------------
{
  const zustaende = flaeche._hass.states;
  const vorherReiter = flaeche._reiter;
  zustaende["sensor.hk_automatik"] = { entity_id: "sensor.hk_automatik", state: "programm", attributes: { kurz: null } };
  const vorher = flaeche._bindungen.length;
  const zeile = flaeche._heizkreiskachel({ entity: "climate.heizkreis", titel: "HK", automatik: "sensor.hk_automatik" });
  const binden = () => flaeche._bindungen.slice(vorher).forEach((bindung) => bindung());
  const abzeichen = zeile.querySelector(".automatik-abzeichen");
  binden();
  const imProgramm = abzeichen.hidden;
  zustaende["sensor.hk_automatik"] = {
    entity_id: "sensor.hk_automatik",
    state: "sonnentag",
    attributes: { kurz: "Sonnentag · 19 °C" },
  };
  binden();
  const sonnentag = {
    verborgen: abzeichen.hidden,
    text: String(abzeichen.querySelector("span").textContent),
    zustand: abzeichen.dataset.zustand,
  };
  abzeichen.ausloesen("click");
  const reiter = flaeche._reiter;
  const ohneAutomatik = flaeche._heizkreiskachel({ entity: "climate.heizkreis", titel: "HK" });
  bilanz.automatikAbzeichen = { imProgramm, sonnentag, reiter, ohne: !ohneAutomatik.querySelector(".automatik-abzeichen") };
  flaeche._reiter = vorherReiter;
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

// ---------------------------------------------------------------------------
// Kopf der Übersicht: Der Kesselzustand erscheint als zweites Abzeichen und
// ersetzt „Anlage in Ordnung“, solange er etwas Besonderes meldet.
// ---------------------------------------------------------------------------
{
  const zustaende = flaeche._hass.states;
  const setzen = (kennung, wert) => {
    zustaende[kennung] = { entity_id: kennung, state: wert, attributes: {} };
  };
  const beschreibung = {
    bezug: "sensor.kz_art",
    betriebsart: "sensor.kz_art",
    betriebswahl: "sensor.kz_wahl",
    phase: "sensor.kz_phase",
    serviceausbrand: ["Serviceausbrand"],
    offline: { text: "Steuerung nicht erreichbar", symbol: "mdi:lan-disconnect" },
    regeln: [
      { quelle: "betriebsart", wenn: ["Kaminkehrerfunktion"], serviceausbrand: null, text: "Kaminkehrer aktiv", symbol: "mdi:account-hard-hat" },
    ],
  };
  const kopf = (kesselzustandBeschreibung, stoerungen = []) => {
    const vorher = flaeche._bindungen.length;
    const karte = flaeche._plaketten({ name: "A", stoerungen, kesselzustand: kesselzustandBeschreibung });
    flaeche._bindungen.slice(vorher).forEach((bindung) => bindung());
    const [ok, sonder] = karte.querySelectorAll(".abzeichen");
    return {
      ok: { anzeige: ok.style.display, text: text(ok) },
      sonder: { anzeige: sonder.style.display, text: text(sonder), symbol: sonder.firstChild.getAttribute("icon") },
    };
  };
  setzen("sensor.kz_art", "Kaminkehrerfunktion");
  const kaminkehrer = kopf(beschreibung);
  setzen("sensor.kz_art", "Kessel-Temperatur");
  const imBetrieb = kopf(beschreibung);
  setzen("sensor.kz_art", "Kaminkehrerfunktion");
  const ohneBeschreibung = kopf(null);
  // Meldung und Kesselzustand zugleich: beide Abzeichen bleiben sichtbar.
  setzen("sensor.kz_art", "Kaminkehrerfunktion");
  setzen("sensor.kz_stoerung", "Fehler");
  setzen("binary_sensor.kz_melder", "on");
  const mitMeldung = kopf(beschreibung, [{ entity: "sensor.kz_stoerung", melder: "binary_sensor.kz_melder" }]);
  bilanz.kesselzustandKopf = { kaminkehrer, imBetrieb, ohneBeschreibung, mitMeldung };
  for (const kennung of ["sensor.kz_art", "sensor.kz_stoerung", "binary_sensor.kz_melder"]) delete zustaende[kennung];
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

// ---------------------------------------------------------------------------
// Verbindung: eine dritte Plakette, nur solange die Steuerung schlecht antwortet.
// ---------------------------------------------------------------------------
{
  const zustaende = flaeche._hass.states;
  const plakette = (zustand, kennung = "sensor.vb_verbindung") => {
    if (zustand === undefined) delete zustaende["sensor.vb_verbindung"];
    else zustaende["sensor.vb_verbindung"] = { entity_id: "sensor.vb_verbindung", state: zustand, attributes: { abruf_ms: 430, median_ms: 999 } };
    const vorher = flaeche._bindungen.length;
    const karte = flaeche._plaketten({ name: "A", stoerungen: [], verbindung: kennung });
    flaeche._bindungen.slice(vorher).forEach((bindung) => bindung());
    const knoten = karte.querySelector(".verbindung");
    return {
      anzeige: knoten.style.display,
      text: text(knoten),
      symbol: knoten.firstChild.getAttribute("icon"),
      stufe: ["info", "fehler"].filter((name) => knoten.classList.contains(name)),
    };
  };
  const vorschauAnfang = flaeche._vorschau;
  flaeche._vorschau = { ...(vorschauAnfang || {}), verbindung: "probleme" };
  bilanz.verbindungStandard = flaeche._stilGespeichert("verbindung");
  bilanz.verbindungPlakette = {
    stabil: plakette("stabil"),
    sammelt: plakette("sammelt"),
    traege: plakette("traege"),
    ueberlastet: plakette("ueberlastet"),
    gestoert: plakette("gestoert"),
    ohneSensor: plakette(undefined, null),
  };
  flaeche._vorschau = vorschauAnfang;
  const vorschauVorher = flaeche._vorschau;
  flaeche._vorschau = { ...(vorschauVorher || {}), verbindung: "immer" };
  bilanz.verbindungImmer = {
    stabil: plakette("stabil"),
    sammelt: plakette("sammelt"),
    gestoert: plakette("gestoert"),
  };
  flaeche._vorschau = { ...(vorschauVorher || {}), verbindung: "immer", verbindung_ms: "aus" };
  bilanz.verbindungOhneZeit = plakette("stabil");
  flaeche._vorschau = vorschauVorher;
  delete zustaende["sensor.vb_verbindung"];
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

// ---------------------------------------------------------------------------
// Automatik im Schaubild: Pille hinter dem Titel, Begründung darunter, Marke am
// Heizkörper; eine offene Empfehlung bringt ihre Tasten mit.
// ---------------------------------------------------------------------------
{
  const zustaende = flaeche._hass.states;
  const setzen = (kennung, state, attributes = {}) => {
    zustaende[kennung] = { entity_id: kennung, state, attributes };
  };
  const kreis = {
    entity: "climate.hk",
    titel: "HK",
    vorlauf: "sensor.hk_vorlauf",
    automatik: "sensor.hk_zustand",
    automatik_empfehlung: "sensor.hk_empfehlung",
    automatik_tasten: { uebernehmen: "button.hk_uebernehmen", verwerfen: "button.hk_verwerfen" },
  };
  const anlage = { name: "A", heizkreise: [kreis, { entity: "climate.ohne", titel: "Ohne" }] };
  const vorher = flaeche._bindungen.length;
  const karte = flaeche._karte("Anlagenübersicht");
  flaeche._automatikImBild(anlage, karte);
  const huelle = document.createElement("div");
  flaeche._automatikMarke(anlage, { entity: "sensor.hk_vorlauf", titel: "HK", left: "40%", top: "30%", breite: "10%" }, huelle);
  const binden = () => flaeche._bindungen.slice(vorher).forEach((bindung) => bindung());
  const kopf = karte.querySelector(".kartenkopf");
  const pille = kopf.querySelector(".im-bild");
  const zeile = karte.querySelector(".bild-automatik-zeile");
  const marke = huelle.querySelector(".automatik-bildmarke");
  const [uebernehmen, verwerfen] = zeile.querySelectorAll(".automatik-knopf");
  const stand = () => ({
    pille: pille.hidden ? null : String(pille.querySelector("span").textContent),
    zustand: pille.dataset.zustand || null,
    grund: zeile.hidden ? null : String(zeile.querySelector(".grund").textContent),
    tasten: !uebernehmen.hidden && !verwerfen.hidden,
    marke: marke.hidden ? null : marke.dataset.zustand,
  });
  setzen("sensor.hk_zustand", "programm", { kurz: null, begruendung: "Sonnenquote 48 % unter 55 % – keine Absenkung." });
  setzen("sensor.hk_empfehlung", "keine");
  setzen("button.hk_uebernehmen", "unknown");
  setzen("button.hk_verwerfen", "unknown");
  binden();
  const programm = { ...stand(), block: !karte.querySelector(".bild-automatik").hidden };
  setzen("sensor.hk_zustand", "sonnentag", { kurz: "Sonnentag · 19,5 °C", begruendung: "Sonnenquote 72 % – 19,5 °C bis 15:30." });
  binden();
  const sonnentag = stand();
  setzen("sensor.hk_zustand", "programm", { kurz: null, begruendung: "" });
  setzen("sensor.hk_empfehlung", "sonnentag", { begruendung: "Sonnenquote 72 % – Absenkung vorgeschlagen." });
  binden();
  const empfehlung = stand();
  const vorAufruf = dienstAufrufe.length;
  uebernehmen.ausloesen("click");
  const gedrueckt = dienstAufrufe.slice(vorAufruf);
  setzen("sensor.hk_zustand", "aus");
  binden();
  const aus = stand();
  const vorherReiter = flaeche._reiter;
  setzen("sensor.hk_zustand", "heizpause", { kurz: "Heizpause", begruendung: "x" });
  binden();
  pille.ausloesen("click");
  const reiter = flaeche._reiter;
  const zweiKreise = { name: "B", heizkreise: [kreis, { ...kreis, titel: "HK 2" }] };
  const karteZwei = flaeche._karte("Anlagenübersicht");
  flaeche._automatikImBild(zweiKreise, karteZwei);
  const zwei = {
    imKopf: karteZwei.querySelector(".kartenkopf").querySelectorAll(".im-bild").length,
    zeilen: karteZwei.querySelectorAll(".bild-automatik-kreis").length,
  };
  bilanz.automatikImBild = {
    nachTitel: kopf.children.indexOf(pille) === kopf.children.indexOf(kopf.querySelector("h2")) + 1,
    zwei,
    markeOeffnet: marke.getAttribute("role") === "button" && marke.getAttribute("tabindex") === "0",
    pillen: kopf.querySelectorAll(".im-bild").length,
    programm,
    sonnentag,
    empfehlung,
    gedrueckt,
    aus,
    reiter,
  };
  for (const kennung of ["sensor.hk_zustand", "sensor.hk_empfehlung", "button.hk_uebernehmen", "button.hk_verwerfen"]) {
    delete zustaende[kennung];
  }
  flaeche._reiter = vorherReiter;
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

// ---------------------------------------------------------------------------
// Farben der Beschriftung: Hintergrund und Schrift der Marken, Namen in der
// Zeichnung; ausgeliefert bleibt alles wie bisher.
// ---------------------------------------------------------------------------
{
  const svg = '<svg><text data-teil="0" x="1" y="2" text-anchor="middle" fill="#e6edf3">Kessel</text><text fill="#e6edf3">x</text></svg>';
  const anlage = { schema_svg: svg, schema_breite: 400 };
  const vorherVorschau = flaeche._vorschau;
  flaeche._vorschau = null;
  const ausgeliefert = { farben: flaeche._beschriftung(), grund: flaeche._bildflaeche(anlage).style["--hn-marke-grund"] || "" };
  flaeche._vorschau = { beschriftung_grund: "#ffffff", beschriftung_deckkraft: "40", beschriftung_schrift: "#ff69b4" };
  const flaecheNeu = flaeche._bildflaeche(anlage);
  const bild = decodeURIComponent(flaeche._schemaBild(anlage));
  flaeche._vorschau = { beschriftung_schrift: "#ff69b4" };
  const nurSchrift = flaeche._beschriftung();
  bilanz.beschriftung = {
    ausgeliefert,
    grund: flaecheNeu.style["--hn-marke-grund"] || "",
    schrift: flaecheNeu.style["--hn-marke-schrift"] || "",
    namePink: bild.includes('data-teil="0" x="1" y="2" text-anchor="middle" fill="#ff69b4"'),
    andererTextBleibt: bild.includes('<text fill="#e6edf3">x</text>'),
    nurSchrift,
  };
  flaeche._vorschau = vorherVorschau;
}

{
  // Gleichnamige Bedienungen: der Anlagenteil steht als Name der Steuerung daneben, nicht im übersetzten Titel.
  const karte = flaeche._schnellzugriff({
    schnellzugriff: [
      { kennung: "hk1|betriebswahl", entity: "select.betriebswahl_hk1", titel: "Betriebswahl", anlagenteil: "Heizkreis (1)", vorgabe: true },
      { kennung: "k2|serviceausbrand", entity: "button.ausbrand_k2", titel: "Serviceausbrand", anlagenteil: "Kessel 2", vorgabe: true },
    ],
  });
  const beschriftungen = karte.querySelectorAll(".beschriftung");
  bilanz.schnellzugriffTeil = beschriftungen.map((b) => ({
    text: text(b),
    roh: b.querySelectorAll("[data-roh]").map((r) => text(r)),
  }));
}

// ---------------------------------------------------------------------------
// Übersicht: Plaketten am Schaubild, jeder Wert einmal, Schnellzugriff aus der Vorgabe
// ---------------------------------------------------------------------------
{
  const anlage = daten.anlagen[0];
  const wurzel = flaeche.shadowRoot;
  const anordnungVorher = flaeche._anordnung;
  // Welche Entität eine Zeile öffnet, ohne die Zuhörer anderer Abschnitte zu erreichen.
  // Die Zeilen der Regelung führen in den Reiter Automatik und tragen keine eigene Entität.
  const entitaeten = (karte, wahl) => {
    const offen = [];
    const echt = flaeche.dispatchEvent;
    flaeche.dispatchEvent = (ereignis) => offen.push(ereignis.detail && ereignis.detail.entityId);
    if (karte) karte.querySelectorAll(wahl).filter((zeile) => !zeile.classList.contains("umbruch")).forEach((zeile) => zeile.ausloesen("click"));
    flaeche.dispatchEvent = echt;
    return offen;
  };
  const vorschauVorher = flaeche._vorschau;
  const seite = (versteckt, plaketten = null) => {
    flaeche._vorschau = plaketten ? { ...(vorschauVorher || {}), plaketten } : vorschauVorher;
    flaeche._anordnung = { ...(anordnungVorher || {}), uebersicht: { versteckt } };
    flaeche._reiter = "uebersicht";
    flaeche._gebaut = false;
    flaeche._zeichnen();
    flaeche._aktualisieren();
    const karten = wurzel.querySelector(".raster").children;
    const karte = (titel) => karten.find((k) => text(k.querySelector("h2")) === titel);
    const [bild, status, schnell] = ["Anlagenübersicht", "Systemstatus", "Schnellzugriff"].map(karte);
    // Heizkreise und Warmwasser teilen sich eine Karte; ohne Speicher heißt sie „Heizkreise“.
    const kreise = karte("Heizkreise und Warmwasser") || karte("Heizkreise");
    const kacheln = entitaeten(kreise, ".befund-kachel");
    const klima = (entity) => String(entity).startsWith("climate.");
    return {
      folge: karten.map((k) => text(k.querySelector("h2"))),
      plakettenIn: karten.filter((k) => k.querySelectorAll(".plaketten").length).map((k) => text(k.querySelector("h2"))),
      plakettenImBild: bild ? bild.querySelectorAll(".plaketten").length : null,
      plakettenImStatus: status ? status.querySelectorAll(".plaketten").length : null,
      bild: entitaeten(bild, ".marke-wert"),
      status: entitaeten(status, ".status-zeile"),
      wasser: entitaeten(kreise, ".status-zeile"),
      speicher: kacheln.filter((entity) => !klima(entity)),
      heizkreise: kacheln.filter(klima),
      schnell: schnell ? schnell.querySelectorAll(".beschriftung").map((b) => text(b)) : [],
    };
  };
  const ohneBild = flaeche._uebersicht({ ...anlage, schema_svg: "" });
  bilanz.uebersichtSeite = {
    kennwerte: (anlage.kennwerte || []).map((k) => k.entity),
    sichtbar: seite([]),
    ueberDemBild: seite([], "schaubild"),
    ohneStatus: seite([`${anlage.id}|status`]),
    ausgeblendet: seite([`${anlage.id}|schaubild`]),
    ohneBildUndStatus: seite([`${anlage.id}|schaubild`, `${anlage.id}|status`]),
    // Stehen alle Werte im Schaubild, fehlt im Systemstatus nichts: kein Hinweis, ohne Plaketten keine Karte.
    statusAllesImBild: flaeche._statuskarte({ status: [{ entity: "sensor.im_bild", titel: "Wert" }] }, new Set(["sensor.im_bild"])),
    statusLeer: text(flaeche._statuskarte({ status: [] })),
    ohneBild: {
      folge: ohneBild.filter((k) => k.knoten).map((k) => k.id),
      plakettenImStatus: ohneBild.find((k) => k.id === "status").knoten.querySelectorAll(".plaketten").length,
    },
    nurVorgabe: flaeche._schnellzugriff({
      schnellzugriff: [
        { kennung: "puffer|betriebswahl", entity: "select.betriebswahl_puffer", titel: "Betriebswahl", vorgabe: true },
        { kennung: "kessel|serviceausbrand", entity: "button.serviceausbrand", titel: "Serviceausbrand", vorgabe: false },
      ],
    }).querySelectorAll(".beschriftung").length,
    ohneVorgabe: flaeche._schnellzugriff({ schnellzugriff: [{ kennung: "kessel|serviceausbrand", entity: "button.serviceausbrand", titel: "Serviceausbrand", vorgabe: false }] }),
  };
  flaeche._anordnung = anordnungVorher;
  flaeche._vorschau = vorschauVorher;
  flaeche._gebaut = false;
  flaeche._zeichnen();
}

console.log(JSON.stringify(bilanz));
