/**
 * Bedienung des Reiters „Zeitprogramme“: Programmwahl, Zeilen, Tipp, Editor, Tastatur und Vorleser.
 *
 * Aufruf: `node zeitprogramme-bedienung.mjs <frontend-ordner> <sprachen-ordner>`
 * Ausgabe: ein JSON-Objekt mit einem Befund je Abschnitt; geprüft wird in
 * `test_oberflaeche_zeitprogramme_bedienung.py`. Ein Fehler steht als `fehler` im Abschnitt.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { Knoten, browserAttrappe } from "./dom-attrappe.mjs";

const [ordner, sprachen] = process.argv.slice(2);
browserAttrappe();
console.warn = () => {};

await import(pathToFileURL(join(ordner, "heatnexus-panel.js")).href);
const seite = await import(pathToFileURL(join(ordner, "zeitprogrammseite.js")).href);
const [klasse] = [...globalThis.customElements._klassen.values()];
const woerterbuch = (sprache) => JSON.parse(readFileSync(join(sprachen, `${sprache}.json`), "utf-8"));

const text = (knoten) => String((knoten && knoten.textContent) || "").trim();
const punkte = (...paare) => paare.map(([time, value]) => ({ time, value }));
const WERKTAGE = ["Mo", "Tu", "We", "Th", "Fr"];

const BETRIEBSWAHL = { entity: "select.betriebswahl", wahl_name: "Betriebswahl" };
const ZIRKULATION = { entity: "select.zirkulation", wahl_name: "WW-Zirkulationspumpe" };

/** Zwei Heizprogramme und zwei Zirkulationsprogramme eines Heizkreises. */
function programme(namen = {}) {
  const programm = (entity, titel, extra) => ({
    entity,
    titel: namen[titel] || titel,
    anlagenteil: "Heizkreis",
    teil: "heizkreis",
    symbol: "mdi:radiator",
    ...extra,
  });
  return [
    programm("sensor.heizprogramm_1", "Heizprogramm 1", {
      gruppe: "heizen", art: "raum", nummer: 1, wirkung: { ...BETRIEBSWAHL, muster: "programm 1", ziel: "Programm 1" },
    }),
    programm("sensor.heizprogramm_2", "Heizprogramm 2", {
      gruppe: "heizen", art: "raum", nummer: 2, wirkung: { ...BETRIEBSWAHL, muster: "programm 2", ziel: "Programm 2" },
    }),
    programm("sensor.zirkulation_temperatur", "WW-Zirkulationsprogramm Temperatursteuerung", {
      gruppe: "zirkulation", art: "wasser",
      wirkung: { ...ZIRKULATION, muster: "mit temperatursteuerung", ziel: "Mit Temperatursteuerung" },
    }),
    programm("sensor.zirkulation_zeit", "WW-Zirkulationsprogramm Zeitsteuerung", {
      gruppe: "zirkulation",
      wirkung: { ...ZIRKULATION, muster: "mit zeitsteuerung", muster_auch: "mit impulssteuerung", ziel: "Mit Zeitsteuerung" },
    }),
  ];
}

function zustaende(bloecke = {}) {
  const zustand = (entity, state, attributes = {}) => ({ entity_id: entity, state, attributes });
  const plan = (eigene, vorgabe) => zustand(eigene, "", { blocks: bloecke[eigene] || vorgabe });
  return {
    "select.betriebswahl": zustand("select.betriebswahl", "Programm 1", { options: ["Standby", "Programm 1", "Programm 2"] }),
    "select.zirkulation": zustand("select.zirkulation", "Mit Zeitsteuerung", {
      options: ["Aus", "Mit Zeitsteuerung", "Mit Temperatursteuerung"],
    }),
    "sensor.heizprogramm_1": plan("sensor.heizprogramm_1", [
      { weekdays: WERKTAGE, switchPoints: punkte(["06:00", 21], ["22:00", 16]) },
      { weekdays: ["Sa", "Su"], switchPoints: punkte(["07:30", 21], ["23:00", 16]) },
    ]),
    "sensor.heizprogramm_2": plan("sensor.heizprogramm_2", [
      { weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 20], ["21:00", 17]) },
    ]),
    "sensor.zirkulation_temperatur": plan("sensor.zirkulation_temperatur", [
      { weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["05:00", 45], ["22:00", 40]) },
    ]),
    "sensor.zirkulation_zeit": plan("sensor.zirkulation_zeit", [
      { weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 1], ["08:00", 0]) },
    ]),
  };
}

/** Eine Oberfläche im Reiter „Zeitprogramme“; `stil` wählt „tabelle“ oder „spur“. */
function bauen({ namen = {}, bloecke = {}, texte = {}, stil = null, karten = null, liste = null, weitere = {} } = {}) {
  const flaeche = new klasse();
  const aufrufe = [];
  flaeche._texte = texte;
  flaeche._reiter = "zeitprogramme";
  flaeche._jetzt = () => new Date("2026-11-18T10:00:00Z");
  flaeche.hass = {
    states: { ...zustaende(bloecke), ...weitere },
    user: { is_admin: true },
    language: "de",
    locale: { language: "de" },
    config: { time_zone: "UTC" },
    callWS: async () => ({}),
    callService: async (bereich, dienst, angaben) => {
      aufrufe.push({ dienst: `${bereich}.${dienst}`, angaben });
      return true;
    },
  };
  flaeche.panel = { config: { daten: { anlagen: [{ id: "a", name: "Heizhaus", zeitprogramme: liste || programme(namen) }] } } };
  if (stil || karten) flaeche._vorschau = { ...(stil ? { zeitprogramme: stil } : {}), ...(karten ? { zp_karten: karten } : {}) };
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._aktualisieren();
  return { flaeche, aufrufe, wurzel: flaeche.shadowRoot };
}

const gruppe = (wurzel, name) => wurzel.querySelectorAll(".zp-gruppe").find((knoten) => knoten.dataset.gruppe === name);
const optionen = (knoten) => knoten.querySelector(".zp-wahl").querySelectorAll("option");
/** Die Tageszeile mit diesem Namen aufklappen, sonst die erste; steht der Editor offen, bleibt er. */
const aufklappen = (wurzel, name, tag = null) => {
  const zeilen = gruppe(wurzel, name).querySelectorAll(".zp-zeile");
  const zeile = tag ? zeilen.find((eine) => text(eine.querySelector(".zp-tagname")) === tag) : zeilen[0];
  if (zeile.getAttribute("aria-expanded") !== "true") zeile.ausloesen("click");
};
const bearbeiten = (wurzel, name, tag = null) => {
  aufklappen(wurzel, name, tag);
  const kinder = [...gruppe(wurzel, name).querySelector(".zp-zeilen").children];
  const stelle = kinder.findIndex(
    (kind) => kind.classList.contains("zp-zeile") && (!tag || text(kind.querySelector(".zp-tagname")) === tag)
  );
  kinder[stelle + 1].querySelector(".zp-bearbeiten").ausloesen("click");
};
const waehlen = (wurzel, name, entity) => {
  const wahl = gruppe(wurzel, name).querySelector(".zp-wahl");
  wahl.value = entity;
  wahl.ausloesen("change");
};

const befund = {};
function abschnitt(name, pruefung) {
  try {
    befund[name] = pruefung();
  } catch (err) {
    befund[name] = { fehler: String((err && err.stack) || err) };
  }
}

// --- Warmwasserprogramm und Betriebswahl -------------------------------------
abschnitt("ww_gilt", () => {
  const { flaeche } = bauen();
  const wirkung = { entity: "select.betriebswahl", muster_nicht: ["standby", "absenkbetrieb"] };
  return ["Standby", "Absenkbetrieb", "Programm 1", "WW-Betrieb"].map((state) => {
    flaeche._hass.states["select.betriebswahl"] = { state, attributes: {} };
    return flaeche._gilt({ wirkung });
  });
});

// --- Programmwahl ohne gemeinsamen Anfang ------------------------------------
abschnitt("wahl", () => {
  const lesen = (wurzel, name) => optionen(gruppe(wurzel, name)).map(text);
  const deutsch = bauen().wurzel;
  const englisch = bauen({
    namen: {
      "WW-Zirkulationsprogramm Temperatursteuerung": "DHW circulation program temperature control",
      "WW-Zirkulationsprogramm Zeitsteuerung": "DHW circulation program time control",
    },
  }).wurzel;
  const heizen = lesen(deutsch, "heizen");
  waehlen(deutsch, "heizen", "sensor.heizprogramm_2");
  return {
    zirkulation: lesen(deutsch, "zirkulation"),
    heizen,
    anderes: lesen(deutsch, "heizen"),
    fokus: deutsch.activeElement === gruppe(deutsch, "heizen").querySelector(".zp-wahl"),
    gezeigt: gruppe(deutsch, "heizen").querySelector(".zp-wahl").value,
    ruht: text(gruppe(deutsch, "heizen").querySelector(".zp-geltend").querySelector("b")),
    englisch: lesen(englisch, "zirkulation"),
    gleich: seite.wahlNamen(["Programm", "Programm"]),
    teil: seite.wahlNamen(["Programm", "Programm 2"]),
    ohne: seite.wahlNamen(["Heizprogramm 1", "Warmwasserprogramm"]),
    bezeichnung: seite.wahlNamen(["Heizprogramm 1 – Winter", "Heizprogramm 2 – Übergangszeit"]),
    nummer: seite.wahlNamen(["Heizprogramm 1", "Heizprogramm 2 – Übergangszeit"]),
  };
});

// --- Ein Programm als Wert einer Zeile ----------------------------------------
abschnitt("alsWert", () => {
  const woche = [{ weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 1]) }];
  const { flaeche } = bauen({ bloecke: { "sensor.zirkulation_temperatur": woche } });
  for (const [entity, eintrag] of Object.entries(flaeche._hass.states)) if (entity.startsWith("sensor.")) eintrag.state = "Mo–Fr: 06:00→21 °C";
  const lesen = (entity) => flaeche._text(entity);
  return {
    heute: lesen("sensor.heizprogramm_1"),
    morgen: lesen("sensor.zirkulation_zeit"),
    ohneWechsel: lesen("sensor.zirkulation_temperatur"),
  };
});

// --- Gleiche Nachbartage in einer Zeile ---------------------------------------
const abwarten = async () => {
  for (let runde = 0; runde < 10; runde++) await Promise.resolve();
};
const tagesbloecke = (tage, schaltpunkte) => tage.map((tag) => ({ weekdays: [tag], switchPoints: schaltpunkte }));
const ARBEIT = punkte(["06:00", 21], ["22:00", 16]);
const FREI = punkte(["07:30", 21], ["23:00", 16]);
const EINZELN = {
  "sensor.heizprogramm_1": [...tagesbloecke(WERKTAGE, ARBEIT), ...tagesbloecke(["Sa", "Su"], FREI)],
  "sensor.heizprogramm_2": [
    { weekdays: ["Mo"], switchPoints: ARBEIT },
    { weekdays: ["Tu"], switchPoints: FREI },
    { weekdays: ["We"], switchPoints: ARBEIT },
  ],
};
const tagnamen = (wurzel) => gruppe(wurzel, "heizen").querySelectorAll(".zp-tagname").map(text);
const zeitprogrammAufrufe = (aufrufe) => aufrufe.filter((aufruf) => aufruf.dienst === "heatnexus.set_time_program");
const speichernMit = async (bloecke, aendern) => {
  const { wurzel, aufrufe } = bauen({ bloecke });
  bearbeiten(wurzel, "heizen");
  const editor = gruppe(wurzel, "heizen").querySelector(".zp-zeileneditor");
  aendern(editor);
  editor.querySelector(".zp-speichern").ausloesen("click");
  await abwarten();
  return zeitprogrammAufrufe(aufrufe).map((aufruf) => aufruf.angaben.blocks);
};
{
  let zusammen;
  try {
    const { wurzel, flaeche } = bauen({ bloecke: EINZELN });
    const werktage = tagnamen(wurzel);
    waehlen(wurzel, "heizen", "sensor.heizprogramm_2");
    const getrennt = tagnamen(flaeche.shadowRoot);
    const unveraendert = await speichernMit(EINZELN, () => {});
    const geaendert = await speichernMit(EINZELN, (editor) => {
      const feld = editor.querySelector(".zp-wert");
      feld.value = "22";
      feld.ausloesen("change");
    });
    const ohneVortag = gruppe(wurzel, "heizen").querySelectorAll(".zp-vortag").length;
    zusammen = { werktage, getrennt, unveraendert, geaendert, ohneVortag };
  } catch (err) {
    zusammen = { fehler: String((err && err.stack) || err) };
  }
  befund.zusammen = zusammen;
}

// --- Eine Sammelzeile mit verschiedenem Vortag wird geteilt ---------------------
{
  let vortag;
  try {
    const VORTAG = {
      "sensor.heizprogramm_1": [
        { weekdays: WERKTAGE, switchPoints: punkte(["05:30", 21], ["23:00", 16]) },
        { weekdays: ["Sa", "Su"], switchPoints: punkte(["21:00", 19]) },
      ],
    };
    const ansicht = (stil) => {
      const { wurzel } = bauen({ bloecke: VORTAG, stil });
      tagnamen(wurzel).forEach((tag) => aufklappen(wurzel, "heizen", tag));
      const heizen = gruppe(wurzel, "heizen");
      return {
        tage: heizen.querySelectorAll(".zp-tagname").map(text),
        text: text(heizen),
        vortag: heizen.querySelectorAll(".zp-vortag").map(text),
      };
    };
    const { wurzel, aufrufe } = bauen({ bloecke: VORTAG });
    bearbeiten(wurzel, "heizen", "Mo");
    const editor = gruppe(wurzel, "heizen").querySelector(".zp-zeileneditor");
    const loesen = text(editor.querySelector(".zp-ze-loesen") || { textContent: "" });
    const feld = editor.querySelector(".zp-wert");
    feld.value = "22";
    feld.ausloesen("change");
    editor.querySelector(".zp-speichern").ausloesen("click");
    await abwarten();
    const geschrieben = zeitprogrammAufrufe(aufrufe).map((aufruf) => aufruf.angaben.blocks);
    vortag = { tabelle: ansicht("tabelle"), spur: ansicht("spur"), geschrieben, loesen };
  } catch (err) {
    vortag = { fehler: String((err && err.stack) || err) };
  }
  befund.vortag = vortag;
}

// --- Der Tipp bleibt in der Spur und lässt sich schließen ----------------------
// Maße wie am Telefon: Die Spur ist 330 px breit, ein Tipp 120 px.
const masse = (name, vorgabe) =>
  Object.defineProperty(Knoten.prototype, name, {
    configurable: true,
    get() {
      return this._mass && this._mass[name] !== undefined ? this._mass[name] : vorgabe(this);
    },
  });
masse("offsetWidth", (knoten) => (knoten.classList.contains("zp-tipp") ? 120 : 0));
masse("offsetLeft", () => 0);
masse("clientWidth", () => 0);
abschnitt("tipp", () => {
  const grenzen = { min: 14, max: 24, schalt: false, art: "raum" };
  const spurBauen = () => {
    const stuecke = [{ von: 0, bis: 60, wert: 21 }, { von: 60, bis: 1380, wert: 16 }, { von: 1380, bis: 1440, wert: 21 }];
    const spur = seite.tagesspur(stuecke, grenzen, { tippen: true }).querySelector(".zp-spur");
    spur._mass = { clientWidth: 330 };
    const teile = spur.children.filter((kind) => kind.classList.contains("zp-stueck"));
    [[0, 12], [14, 290], [306, 24]].forEach(([links, breite], n) => {
      teile[n]._mass = { offsetLeft: links, offsetWidth: breite };
    });
    return { spur, teile };
  };
  const { spur, teile } = spurBauen();
  const tipp = () => spur.querySelector(".zp-tipp");
  const lage = (stueck) => {
    stueck.ausloesen("click");
    const links = tipp() ? parseFloat(tipp().style.left) : null;
    document.ausloesen("click");
    return links;
  };
  const lagen = teile.map(lage);
  teile[2].ausloesen("click");
  const offen = !!tipp();
  document.ausloesen("keydown", { key: "a" });
  const nachTaste = !!tipp();
  document.ausloesen("keydown", { key: "Escape" });
  const nachEscape = !!tipp();
  teile[1].ausloesen("click");
  const nachbar = spurBauen();
  nachbar.teile[1].ausloesen("click");
  const zweiOffen = [spur, nachbar.spur].filter((eine) => eine.querySelector(".zp-tipp")).length;
  document.ausloesen("click");
  return { lagen, offen, nachTaste, nachEscape, zweiOffen, nachKlick: !!nachbar.spur.querySelector(".zp-tipp") };
});

// --- Editor: Fokus bleibt, Escape schließt ----------------------------------------
abschnitt("editor", () => {
  const { wurzel } = bauen();
  const heizen = () => gruppe(wurzel, "heizen");
  const editor = () => heizen().querySelector(".zp-zeileneditor");
  const aktiv = () => wurzel.activeElement;
  const lage = () => {
    const element = aktiv();
    if (!element) return null;
    if (element.classList.contains("zp-zeile")) return `zeile ${element.getAttribute("aria-expanded")}`;
    return element.dataset.fokus || element.className;
  };
  const zeile = () => heizen().querySelector(".zp-zeile");
  zeile().focus();
  zeile().ausloesen("keydown", { key: "Enter" });
  const nachEnter = { lage: lage(), offen: !!editor() };
  heizen().querySelector(".zp-bearbeiten").ausloesen("click", { detail: 0 });
  const nachBearbeiten = { lage: lage(), offen: !!editor() };
  const tippen = (wahl) => {
    const element = editor().querySelector(wahl);
    element.focus();
    element.ausloesen("click", { detail: 0 });
    return lage();
  };
  const nachMehr = tippen(".zp-ze-mehr");
  const nachTag = tippen('[data-fokus="tag:Sa"]');
  const nachWeg = tippen('[data-fokus="weg:2"]');
  editor().querySelector('[data-fokus="zeit:0"]').focus();
  editor().ausloesen("keydown", { key: "Escape" });
  const nachEscape = { lage: lage(), offen: !!editor() };
  bearbeiten(wurzel, "heizen");
  editor().querySelector(".zp-abbrechen").ausloesen("click");
  const nachAbbrechen = { lage: lage(), offen: !!editor() };
  zeile().ausloesen("keydown", { key: " " });
  const nachLeertaste = lage();
  return { nachEnter, nachBearbeiten, nachLeertaste, nachMehr, nachTag, nachWeg, nachEscape, nachAbbrechen };
});

// --- Uhrzeit tippen: Chrome meldet nach jeder Ziffer eine Änderung -----------------------
abschnitt("tippen", () => {
  const { wurzel } = bauen();
  bearbeiten(wurzel, "heizen");
  const editor = gruppe(wurzel, "heizen").querySelector(".zp-zeileneditor");
  const feld = editor.querySelector('[data-fokus="zeit:0"]');
  feld.ausloesen("focus");
  const waehrend = ["07:03", "07:38"].map((stand) => {
    feld.value = stand;
    feld.ausloesen("change");
    return feld.value;
  });
  feld.value = "";
  feld.ausloesen("change");
  const leer = feld.value;
  feld.ausloesen("blur");
  return { waehrend, leer, danach: feld.value };
});

// --- Pfeiltasten in den Zeilen -------------------------------------------------------
abschnitt("pfeile", () => {
  const { wurzel } = bauen();
  const liste = gruppe(wurzel, "heizen").querySelector(".zp-zeilen");
  const tage = () => text(wurzel.activeElement.querySelector(".zp-tagname"));
  liste.querySelector(".zp-zeile").focus();
  const zeilen = ["ArrowDown", "ArrowUp", "End", "Home", "ArrowUp"].map((key) => {
    liste.ausloesen("keydown", { key, target: wurzel.activeElement });
    return tage();
  });
  return { zeilen };
});

// --- Vorleser: Achse still, die Programmwahl nennt Gruppe und geltendes Programm -----------------------
const NAMEN = {
  en: { "Heizprogramm 1": "Heating program 1", "Heizprogramm 2": "Heating program 2" },
  nl: { "Heizprogramm 1": "Verwarmingsprogramma 1", "Heizprogramm 2": "Verwarmingsprogramma 2" },
};
abschnitt("vorleser", () => {
  const { wurzel } = bauen();
  const achsen = wurzel.querySelectorAll(".zp-achse").map((achse) => achse.getAttribute("aria-hidden"));
  const beschriftung = (sprache) => {
    const texte = sprache === "de" ? {} : woerterbuch(sprache);
    const ansicht = bauen({ texte, namen: NAMEN[sprache] || {} }).wurzel;
    waehlen(ansicht, "heizen", "sensor.heizprogramm_2");
    const knoten = gruppe(ansicht, "heizen");
    return [knoten.querySelector(".zp-wahl").getAttribute("aria-label"), ...optionen(knoten).map(text)];
  };
  return { achsen, de: beschriftung("de"), en: beschriftung("en"), nl: beschriftung("nl") };
});

// --- Vorleser: Stift und „Aktivieren“ nennen ihr Programm, der Fokus folgt dem Namensfeld -----
abschnitt("benennen", () => {
  const { wurzel, flaeche } = bauen();
  aufklappen(wurzel, "heizen");
  const heizen = () => gruppe(wurzel, "heizen");
  const stift = () => heizen().querySelector(".zp-stift");
  const lage = () => ({
    offen: stift().getAttribute("aria-expanded"),
    feld: wurzel.activeElement === heizen().querySelector(".zp-bezeichnung"),
    stift: wurzel.activeElement === stift(),
  });
  const vorher = stift().getAttribute("aria-expanded");
  stift().focus();
  stift().ausloesen("click");
  const geoeffnet = lage();
  heizen().querySelector(".zp-abbrechen").ausloesen("click");
  const geschlossen = lage();
  // Ein Wechsel des Reiters baut die Seite neu; der getippte Name steht danach noch da.
  const feld = () => heizen().querySelector(".zp-bezeichnung");
  stift().ausloesen("click");
  feld().value = "Ferien";
  feld().ausloesen("input");
  flaeche._gebaut = false;
  flaeche._zeichnen();
  const nachNeubau = feld() && feld().value;
  heizen().querySelector(".zp-abbrechen").ausloesen("click");
  stift().ausloesen("click");
  const nachAbbruch = feld().value;
  return {
    entwurf: [nachNeubau, nachAbbruch],
    namen: [stift(), heizen().querySelector(".zp-aktivieren")].map((taste) => taste.getAttribute("aria-label")),
    vorher, geoeffnet, geschlossen,
  };
});

// --- Hinweis, dass Antippen Zeit und Wert zeigt --------------------------------------
abschnitt("hinweis", () => {
  const hinweise = (optionen) =>
    gruppe(bauen(optionen).wurzel, "heizen").querySelectorAll(".zp-tipphinweis").map(text);
  return {
    spur: hinweise({ stil: "spur" }),
    tabelle: hinweise({ stil: "tabelle" }),
    en: hinweise({ stil: "spur", texte: woerterbuch("en") }),
    nl: hinweise({ stil: "spur", texte: woerterbuch("nl") }),
  };
});

// --- Karten mit laufendem Programm zuerst und als aktiv markiert ---------------------
function aktivAufbau() {
  const WOCHE = [{ weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 50], ["22:00", 40]) }];
  const teil = (teilname, anlagenteil, eintrag) => ({ teil: teilname, anlagenteil, symbol: "mdi:clock", ...eintrag });
  const liste = [
    teil("puffer", "Puffer", {
      entity: "sensor.puffer_programm", titel: "Zeitprogramm", gruppe: "puffer",
      wirkung: { entity: "select.puffer_wahl", muster: "auto mit zeitprogramm", ziel: "Auto mit Zeitprogramm" },
    }),
    teil("aero", "Wärmepumpe", { entity: "sensor.leise", titel: "Zeitprogramm Silentmode" }),
    ...programme(),
  ];
  const zustand = (entity, state, attributes = {}) => ({ entity_id: entity, state, attributes });
  const weitere = {
    "select.puffer_wahl": zustand("select.puffer_wahl", "Automatikbetrieb"),
    "sensor.puffer_programm": zustand("sensor.puffer_programm", "", { blocks: WOCHE }),
    "sensor.leise": zustand("sensor.leise", "", { blocks: WOCHE }),
  };
  return { liste, weitere };
}
const kartenLesen = (flaeche) =>
  flaeche.shadowRoot.querySelectorAll(".zp-karte").map((karte) => {
    return {
      titel: text(karte.querySelector("h2")),
      aktiv: karte.classList.contains("aktiv"),
      gruppen: karte.querySelectorAll(".zp-gruppe").map((knoten) => knoten.dataset.gruppe),
    };
  });
const stellenIn = (flaeche) => (entity, state) => {
  flaeche._hass.states[entity] = { ...flaeche._hass.states[entity], state };
  flaeche._aktualisieren();
};
abschnitt("aktivVorn", () => {
  const { liste, weitere } = aktivAufbau();
  const { flaeche, wurzel } = bauen({ liste, weitere });
  const lesen = () => kartenLesen(flaeche);
  const stellen = stellenIn(flaeche);
  const anfang = lesen();
  flaeche._anordnen = true;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._aktualisieren();
  const anordnen = lesen().map((karte) => karte.titel);
  flaeche._anordnen = false;
  flaeche._gebaut = false;
  flaeche._zeichnen();
  flaeche._aktualisieren();
  stellen("select.betriebswahl", "Standby");
  stellen("select.zirkulation", "Aus");
  stellen("select.puffer_wahl", "Auto mit Zeitprogramm");
  const puffer = lesen();
  stellen("select.puffer_wahl", "Automatikbetrieb");
  const keines = lesen();
  const raster = wurzel.querySelector(".raster");
  const gilt = (sprache, time_format = "language") => {
    const { flaeche: f, wurzel: w } = bauen({ liste, weitere, texte: sprache === "de" ? {} : woerterbuch(sprache) });
    f._sprache = sprache;
    f._hass = { ...f._hass, locale: { language: sprache, time_format } };
    f._gebaut = false;
    f._zeichnen();
    f._aktualisieren();
    return text(w.querySelector(".zp-geltend").querySelector("span"));
  };
  return {
    anfang, puffer, anordnen, keines, rasterKinder: raster ? raster.children.length : 0,
    de: gilt("de"), de12: gilt("de", "12"), en: gilt("en"), en24: gilt("en", "24"), nl: gilt("nl"),
  };
});

// --- Als Zeile in anderen Reitern: dieselbe Regel wie hier ----------------------------
abschnitt("alsZeile", () => {
  const { liste, weitere } = aktivAufbau();
  const { flaeche } = bauen({ liste, weitere });
  const stellen = stellenIn(flaeche);
  ["sensor.puffer_programm", "sensor.leise"].forEach((entity) => stellen(entity, "Mo-So"));
  const wert = () => flaeche._zustandstext("sensor.puffer_programm");
  const aus = wert();
  stellen("select.puffer_wahl", "Auto mit Zeitprogramm");
  return { aus, an: wert(), ohneWahl: flaeche._zustandstext("sensor.leise") };
});

// --- Getrennt: eine Karte je Gruppe, jede mit eigenem Zustand -------------------------
abschnitt("getrennt", () => {
  const { liste, weitere } = aktivAufbau();
  const { flaeche } = bauen({ liste, weitere, karten: "getrennt" });
  const anfang = kartenLesen(flaeche);
  stellenIn(flaeche)("select.betriebswahl", "Standby");
  const ohneHeizen = kartenLesen(flaeche);
  const breiten = flaeche._zeitprogrammeReiter(flaeche._daten.anlagen[0]).map((karte) => (karte.breite || 1) + (karte.spalte ? "@" + karte.spalte : ""));
  const englisch = kartenLesen(bauen({ liste, weitere, karten: "getrennt", texte: woerterbuch("en") }).flaeche)
    .map((karte) => karte.titel);
  return { anfang, ohneHeizen, breiten, englisch };
});

// --- „Aktivieren“ steht neben dem, was gilt -------------------------------------------
abschnitt("tastenOrt", () => {
  const { liste, weitere } = aktivAufbau();
  const { flaeche } = bauen({ liste, weitere });
  const je = {};
  flaeche.shadowRoot.querySelectorAll(".zp-gruppe").forEach((knoten) => {
    const tasten = knoten.querySelectorAll(".zp-aktivieren");
    const geltend = knoten.querySelector(".zp-geltend");
    je[knoten.dataset.gruppe] = [tasten.length, geltend.querySelectorAll(".zp-aktivieren").length];
  });
  return { je };
});

// --- Die Programmwahl gilt nur, solange der Reiter offen ist ----------------------------
abschnitt("wahlZurueck", () => {
  const { liste, weitere } = aktivAufbau();
  const { flaeche, wurzel } = bauen({ liste, weitere });
  const gewaehlt = () => flaeche.shadowRoot.querySelectorAll(".zp-wahl").map((wahl) => wahl.value);
  const vorher = gewaehlt();
  waehlen(wurzel, "heizen", "sensor.heizprogramm_2");
  const geklickt = gewaehlt();
  const wechseln = (reiter) => {
    flaeche._reiter = reiter;
    flaeche._gebaut = false;
    flaeche._zeichnen();
  };
  wechseln("hilfe");
  wechseln("zeitprogramme");
  return { vorher, geklickt, zurueck: gewaehlt() };
});

// --- Warnung „alle Schaltzeiten Aus“ nur für das geltende Programm --------------------------
abschnitt("ohneEin", () => {
  const AUS = { "sensor.zirkulation_zeit": [{ weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 0]) }] };
  const warnungen = (steuerung) => {
    const { flaeche } = bauen({ bloecke: AUS });
    flaeche._hass.states["select.zirkulation"] = { ...flaeche._hass.states["select.zirkulation"], state: steuerung };
    flaeche._aktualisieren();
    return gruppe(flaeche.shadowRoot, "zirkulation").querySelectorAll(".zp-warnung").length;
  };
  return { temperatur: warnungen("Mit Temperatursteuerung"), zeit: warnungen("Mit Zeitsteuerung") };
});

// --- Was gerade gilt und bis wann ------------------------------------------------------
abschnitt("geltend", () => {
  const WOCHE = [...WERKTAGE, "Sa", "Su"];
  const stand = (bloecke, minute, art = "raum", tag = "We") => {
    const { flaeche } = bauen({ bloecke: { "sensor.heizprogramm_1": bloecke } });
    const { wert, dazu } = flaeche._geltendes({ entity: "sensor.heizprogramm_1", art }, { tag, minute }, "de");
    return [wert, dazu];
  };
  const raum = [{ weekdays: WOCHE, switchPoints: punkte(["06:00", 21], ["22:00", 16]) }];
  return {
    tags: stand(raum, 600),
    abends: stand(raum, 1380),
    wochenende: stand([{ weekdays: ["Mo", "We"], switchPoints: punkte(["06:00", 21]) }, { weekdays: ["Sa"], switchPoints: punkte(["08:00", 18]) }], 600),
    ohneWechsel: stand([{ weekdays: WOCHE, switchPoints: punkte(["00:00", 20]) }], 600),
    gleicheNachbarn: stand([{ weekdays: WOCHE, switchPoints: punkte(["06:00", 21], ["12:00", 21], ["22:00", 16]) }], 600),
    schalt: stand([{ weekdays: WOCHE, switchPoints: punkte(["06:00", 1], ["08:00", 0]) }], 420, "schalt"),
    schaltImmer: stand([{ weekdays: WOCHE, switchPoints: punkte(["00:00", 0]) }], 420, "schalt"),
    tarif: stand([{ weekdays: WOCHE, switchPoints: punkte(["06:00", 0], ["22:00", 1]) }], 600, "tarif"),
    leer: stand([{ weekdays: WOCHE, switchPoints: [] }], 600),
  };
});

// --- Die Minute rückt vor: Wert und Zeile folgen, Editor, Eingabe und Fokus bleiben --------
abschnitt("minute", () => {
  const { flaeche, wurzel } = bauen();
  const heizen = () => gruppe(wurzel, "heizen");
  const wert = () => heizen().querySelector(".zp-geltend").querySelectorAll("b").map(text)[0];
  const nun = () => heizen().querySelectorAll(".zp-listenzeile").filter((z) => z.classList.contains("nun")).map((z) => text(z.querySelector(".zp-tzeit")));
  aufklappen(wurzel, "heizen");
  const vorher = [wert(), nun()];
  bearbeiten(wurzel, "heizen", "Sa, So");
  const editor = heizen().querySelector(".zp-zeileneditor");
  const feld = editor.querySelector(".zp-wert");
  feld.value = "19";
  feld.focus();
  flaeche._jetzt = () => new Date("2026-11-18T22:30:00Z");
  flaeche._aktualisieren();
  return {
    vorher,
    nachher: [wert(), nun()],
    derselbe: heizen().querySelector(".zp-zeileneditor") === editor,
    eingabe: heizen().querySelector(".zp-zeileneditor").querySelector(".zp-wert").value,
    fokus: wurzel.activeElement === feld,
  };
});

// --- Gleiche Nachbarwerte sind nur in der Ansicht eins -------------------------------------
{
  const NACHBARN = {
    "sensor.heizprogramm_1": [
      { weekdays: [...WERKTAGE, "Sa", "Su"], switchPoints: punkte(["06:00", 21], ["12:00", 21], ["22:00", 16]) },
    ],
  };
  let nachbarn;
  try {
    const { wurzel } = bauen({ bloecke: NACHBARN });
    aufklappen(wurzel, "heizen");
    const zeiten = gruppe(wurzel, "heizen").querySelectorAll(".zp-tzeit").map(text);
    bearbeiten(wurzel, "heizen");
    const punkteImEditor = gruppe(wurzel, "heizen").querySelector(".zp-zeileneditor").querySelectorAll(".zp-wert").map((feld) => String(feld.value));
    const geschrieben = await speichernMit(NACHBARN, (editor) => {
      const feld = [...editor.querySelectorAll(".zp-wert")].pop();
      feld.value = "17";
      feld.ausloesen("change");
    });
    nachbarn = { zeiten, punkteImEditor, geschrieben, unveraendert: await speichernMit(NACHBARN, () => {}) };
  } catch (err) {
    nachbarn = { fehler: String((err && err.stack) || err) };
  }
  befund.nachbarn = nachbarn;
}

// --- Gespeicherte Einstellung „tabelle“ und „spur“ -------------------------------------------
abschnitt("stile", () => {
  const ansicht = (stil) => {
    const { wurzel } = bauen({ stil });
    aufklappen(wurzel, "heizen");
    const heute = gruppe(wurzel, "heizen").querySelector(".zp-heute");
    return {
      schmal: heute.querySelector(".zp-rahmen").classList.contains("schmal"),
      werte: heute.querySelectorAll(".zp-stueck").map(text).filter(Boolean),
      liste: gruppe(wurzel, "heizen").querySelectorAll(".zp-listenzeile").length,
    };
  };
  return { vorgabe: ansicht(null), tabelle: ansicht("tabelle"), spur: ansicht("spur") };
});

// --- Nach einem Mausklick bleibt der Fokusrahmen weg, nach einer Taste steht er da ------------
abschnitt("rahmen", () => {
  const { wurzel } = bauen();
  const ohne = () => wurzel.activeElement.classList.contains("ohne-rahmen");
  const zeile = () => gruppe(wurzel, "heizen").querySelector(".zp-zeile");
  zeile().ausloesen("click", { detail: 1 });
  const maus = ohne();
  wurzel.activeElement.ausloesen("keydown", { key: "ArrowDown" });
  const danach = ohne();
  zeile().ausloesen("keydown", { key: "Enter" });
  return { maus, danach, taste: ohne() };
});

// --- Lauf und Pause der Zirkulationspumpe stehen beim Programm -------------------------------
{
  const mit = (bereich) => {
    const liste = programme();
    liste.at(-1).laufzeiten = [
      { entity: `${bereich}.ein`, titel: "Einschaltzeit" },
      { entity: `${bereich}.aus`, titel: "Ausschaltzeit" },
    ];
    // Home Assistant meldet ein Zahlenfeld mit Nachkommastelle, auch bei ganzen Minuten.
    const nach = bereich === "number" ? ".0" : "";
    const merkmale = { min: 0, max: 60, step: 1, unit_of_measurement: "min" };
    const weitere = {
      [`${bereich}.ein`]: { entity_id: `${bereich}.ein`, state: `5${nach}`, attributes: merkmale },
      [`${bereich}.aus`]: { entity_id: `${bereich}.aus`, state: `30${nach}`, attributes: merkmale },
    };
    return bauen({ liste, weitere });
  };
  try {
    const { aufrufe, wurzel } = mit("number");
    const zeile = gruppe(wurzel, "zirkulation").querySelector(".zp-laufzeiten").querySelector(".zp-zeile");
    const zu = { text: text(zeile), offen: zeile.getAttribute("aria-expanded"), verborgen: zeile.parentNode.children[1].hidden };
    zeile.ausloesen("click");
    const auf = { offen: zeile.getAttribute("aria-expanded"), verborgen: zeile.parentNode.children[1].hidden };
    const felder = gruppe(wurzel, "zirkulation").querySelectorAll(".zahl-feld").map((feld) => feld.querySelector("input"));
    const werte = felder.map((feld) => String(feld.value));
    felder[1].value = "20";
    felder[1].ausloesen("change");
    for (let i = 0; i < 5; i += 1) await null;
    const lesend = gruppe(mit("sensor").wurzel, "zirkulation");
    befund.laufzeiten = {
      zu,
      auf,
      werte,
      aufrufe,
      heizen: gruppe(wurzel, "heizen").querySelectorAll(".zp-laufzeiten").length,
      lesend: lesend.querySelectorAll(".status-zeile").map((zeile) => text(zeile.querySelector(".wert"))),
      felder: lesend.querySelectorAll(".zahl-feld").length,
    };
  } catch (err) {
    befund.laufzeiten = { fehler: String((err && err.stack) || err) };
  }
}

console.log(JSON.stringify(befund));
