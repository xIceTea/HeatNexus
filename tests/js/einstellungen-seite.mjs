/**
 * Seite „Einstellungen“: beide Ansichten, Speicherweg, Rückfragen und Rechte.
 *
 * Aufruf: `node einstellungen-seite.mjs <panel.js>`. Der Server ist eine Attrappe; Zeitgeber laufen auf Zuruf.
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
  for (let i = 0; i < 12; i++) await Promise.resolve();
};

const feld = (kennung, bereich, art, name, wert, mehr = {}) => ({ kennung, bereich, art, name, wert, auswahl: null, grenzen: null, stand: null, ...mehr });
const wahl = (...paare) => paare.map(([wert, name]) => ({ wert, name }));

function steuerung(name, adresse, mehr = {}) {
  return {
    name, adresse, port: 80, zugang: "Service", modell: "InfoWIN Touch", software: "3.2.0", zustand: "verbunden",
    kurz: { verbindung: adresse, abruf: "Schongang, 60 Tage", werte: "Für den Alltag", erweitert: 0 },
    felder: [
      feld("label", "verbindung", "text", "Name der Steuerung", name),
      feld("lon", "verbindung", "auswahl", "Werte vom LON-Bus lesen", "aus", { auswahl: wahl(["an", "An"], ["aus", "Aus"]), stand: { liest: false } }),
      feld("abruf", "abruf", "auswahl", "Profil", "automatisch", {
        auswahl: [
          { wert: "automatisch", name: "Automatisch", messwerte: "15 min", betriebswerte: "59 min", einstellwerte: "7 h", tage: "60" },
          { wert: "schongang_60", name: "Schongang, 60 Tage", messwerte: "15 min", betriebswerte: "59 min", einstellwerte: "7 h", tage: "60" },
          { wert: "standard", name: "Standard", messwerte: "60 s", betriebswerte: "2 min", einstellwerte: "2 min", tage: "< 1" },
        ],
        stand: { wirksam: "schongang_60", automatisch: "schongang_60" },
      }),
      feld("writable_advanced", "werte", "schalter", "Fachparameter ändern", true),
      feld("umfang", "werte", "auswahl", "Umfang der Werte", "alltag", {
        auswahl: wahl(["alltag", "Für den Alltag"], ["fachparameter", "Auch Fachparameter"], ["herstellerparameter", "Auch Herstellerparameter"]),
        stand: { alltag: 59, fachparameter: 51, herstellerparameter: null },
      }),
      feld("zusatzwerte", "werte", "mehrfach", "Zusatzwerte", ["a"], {
        auswahl: ["a", "b", "c", "d", "e"].map((wert, i) => ({ wert, name: `Wert ${wert}`, gruppe: i < 2 ? "Zähler" : "Laufzeiten" })),
      }),
      feld("neuartig", "erweitert", "farbrad", "Neuartiges Feld", 7),
      feld("fremd", "gibt_es_nicht", "schalter", "Feld ohne Bereich", false),
    ],
    ...mehr,
  };
}

const daten = (...steuerungen) => ({
  eintraege: [
    {
      entry_id: "e1",
      titel: "Heizung",
      kurz: { oberflaeche: "Automatisch", erweitert: 0 },
      alle: [
        feld("hilfe", "oberflaeche", "schalter", "Erklärungen anzeigen", true),
        feld("eco_temperatur", "oberflaeche", "zahl", "Eco: Temperatur", 10, { grenzen: { min: 6, max: 30, schritt: 0.5, einheit: "°C" } }),
        feld("aussentemperatur", "oberflaeche", "entitaet", "Außentemperatur", null, { grenzen: { domain: ["sensor"] } }),
        feld("marken", "erweitert", "label", "Labels", [], { auswahl: wahl(["l1", "Keller"], ["l2", "Dach"]), grenzen: { hoechstens: 1 } }),
      ],
      steuerungen,
    },
  ],
});

async function seite({ antwort = daten(steuerung("Haus 1", "192.0.2.10"), steuerung("Haus 2", "192.0.2.11")), admin = true, speichern = () => ({ folge: "sofort", anzahl: 0 }), ziel = null } = {}) {
  const element = new klasse();
  const zeit = [];
  const gerufen = [];
  const gemeldet = [];
  element._zeitgeber = (ruf) => zeit.push(ruf);
  element._zeitgeberLoesen = (kennung) => kennung && (zeit[kennung - 1] = null);
  element.addEventListener("hass-notification", (ereignis) => gemeldet.push(ereignis.detail.message));
  element._hass = {
    user: { is_admin: admin },
    states: { "sensor.aussen": { entity_id: "sensor.aussen", state: "3", attributes: { friendly_name: "Außen" } }, "light.flur": { entity_id: "light.flur", state: "on", attributes: {} } },
    callWS: async (nachricht) => {
      gerufen.push(JSON.parse(JSON.stringify(nachricht)));
      if (nachricht.type === "heatnexus/einstellungen") {
        const wert = typeof antwort === "function" ? antwort() : antwort;
        return JSON.parse(JSON.stringify(wert));
      }
      if (nachricht.type === "heatnexus/einstellungen/speichern") return speichern(nachricht);
      return {};
    },
  };
  element._daten = { anlagen: [] };
  element._einstellungenOeffnen(ziel);
  await abwarten();
  const baum = element.shadowRoot;
  const s = {
    element, baum, gerufen, gemeldet, zeit,
    ablaufen: async () => {
      zeit.splice(0).forEach((ruf) => ruf && ruf());
      await abwarten();
    },
    text: () => baum.querySelector(".es-seite").textContent,
    bei: (kennung) => baum.querySelectorAll("[data-feld]").find((k) => k.dataset.feld === kennung),
    taste: (text) => baum.querySelectorAll("button").find((k) => k.textContent === text),
    zeilen: () => baum.querySelectorAll(".es-listenzeile").filter((k) => !k.classList.contains("es-tun")),
    gespeichert: () => gerufen.filter((n) => n.type === "heatnexus/einstellungen/speichern" && !n.nur_pruefen),
    kennungen: () => baum.querySelectorAll(".es-name").map((k) => k.textContent),
    druecken: async (knoten) => {
      knoten.ausloesen("click");
      await abwarten();
    },
  };
  return s;
}

const ANSICHT = "heatnexus.einstellungen_ansicht";
const ansicht = (wert) => localStorage.setItem(ANSICHT, wert);

// --- Liste und eine Seite zeigen dieselben Felder ------------------------------
{
  const s = await seite();
  const zeilentexte = () => s.zeilen().map((k) => k.textContent);
  pruefen(s.zeilen().length === 4 && zeilentexte()[1].includes("Haus 2") && zeilentexte()[1].includes("verbunden"), "Liste: je Steuerung eine Zeile, dazu zwei für alle", zeilentexte());
  const gruppen = s.baum.querySelectorAll(".es-gruppentitel").map((k) => k.textContent);
  pruefen(JSON.stringify(gruppen) === '["Steuerungen","Für alle"]', "Zwei Steuerungen: stehen zusammen in einer Karte", gruppen);
  const zurueck = () => s.druecken(s.baum.querySelector(".menue-taste"));
  await s.druecken(s.zeilen()[1]);
  pruefen(s.baum.querySelector("h1").textContent === "Haus 2" && s.zeilen().length === 4, "Steuerung: zeigt ihre vier Bereiche", s.text());
  await s.druecken(s.zeilen()[2]);
  await zurueck();
  pruefen(s.baum.querySelector("h1").textContent === "Haus 2", "Zurück: vom Bereich zu seiner Steuerung", s.text());
  await zurueck();
  await s.druecken(s.zeilen()[0]);
  pruefen(s.zeilen()[0].querySelector(".es-kurz").textContent === "192.0.2.10", "Liste: Kurzwert steht rechts", s.zeilen()[0].textContent);

  const inListe = [];
  await zurueck();
  const sammeln = async (zeile) => {
    await s.druecken(s.zeilen()[zeile]);
    inListe.push(...s.kennungen());
    await zurueck();
  };
  for (const haus of [0, 1]) {
    await s.druecken(s.zeilen()[haus]);
    for (let i = 0; i < 4; i++) await sammeln(i);
    await zurueck();
  }
  await sammeln(2);
  await sammeln(3);
  await s.druecken(s.baum.querySelectorAll(".es-ansicht")[0].children[1]);
  // Vorlage und LON-Bridge sind keine Einstellungen der Anlage und stehen in beiden Ansichten als eigene Karten.
  const aufSeite = s.kennungen().filter((n) => !["Dashboard-Vorlage", "LON-Bridge"].includes(n));
  pruefen(aufSeite.length > 20 && JSON.stringify([...inListe].sort()) === JSON.stringify([...aufSeite].sort()), "Beide Ansichten zeigen dieselben Felder", { inListe, aufSeite });
  const gesetzt = s.gerufen.filter((n) => n.type === "heatnexus/anordnung/einstellungen");
  pruefen(gesetzt.length === 1 && gesetzt[0].einstellungen.einstellungen_ansicht === "seite", "Umschalter: die Ansicht wird gespeichert", gesetzt);
  const erweitert = s.baum.querySelectorAll("details").filter((k) => k.classList.contains("es-karte"));
  pruefen(erweitert.length === 3 && erweitert.every((k) => !k.open), "Eine Seite: „Erweitert“ ist zugeklappt", erweitert.length);
  pruefen(s.text().includes("Neuartiges Feld") && s.text().includes("7"), "Unbekannte Art: steht zum Lesen da", s.text());
  pruefen(aufSeite.filter((n) => n === "Feld ohne Bereich").length === 2, "Unbekannter Bereich: steht unter „Erweitert“", aufSeite);
  ansicht("liste");
}

// --- Eine Steuerung: keine Gruppentitel, „Erweitert“ einmal ---------------------
{
  const s = await seite({ antwort: daten(steuerung("Haus 1", "192.0.2.10")) });
  pruefen(s.zeilen().length === 5 && !s.baum.querySelector(".es-gruppentitel"), "Eine Steuerung: fünf Bereiche ohne Gruppentitel", s.zeilen().map((z) => z.textContent));
}

// --- Abruf und Umfang -----------------------------------------------------------
{
  const s = await seite({ ziel: { eintrag: "e1", stelle: 1, bereich: "abruf" } });
  pruefen(s.baum.querySelector("h1").textContent === "Abruf" && s.baum.querySelector(".unterzeile").textContent === "Haus 2", "Ziel: öffnet den Bereich der Steuerung und nennt sie", s.text());
  const [automatisch, , standard] = s.baum.querySelector(".es-wahl").children;
  pruefen(automatisch.textContent.includes("Schongang, 60 Tage") && automatisch.getAttribute("aria-checked") === "true", "Abruf: Automatisch nennt sein Profil", automatisch.textContent);
  pruefen(automatisch.querySelectorAll(".es-zahl").map((k) => k.textContent).join("|") === "15 min|59 min|7 h|60 Tagen", "Abruf: vier Spalten", automatisch.textContent);
  const warnung = standard.querySelector(".es-warnung");
  pruefen(warnung.hidden, "Abruf: die Warnung steht erst bei der Wahl da", warnung.hidden);
  await s.druecken(standard);
  pruefen(!warnung.hidden, "Abruf: Standard warnt vor dem Ausfall der Anzeige", warnung.hidden);
}
{
  const s = await seite({ ziel: { eintrag: "e1", stelle: 0, bereich: "werte" } });
  pruefen(s.kennungen()[0] === "Umfang der Werte", "Umfang: steht im Bereich zuerst", s.kennungen());
  pruefen(["59 Werte", "51 Werte mehr", "HeatNexus liest diese Werte nach dem Speichern ein."].every((t) => s.text().includes(t)), "Umfang: nennt die Zahlen aus dem Stand", s.text());
  pruefen(s.baum.querySelectorAll(".es-gruppe").map((k) => k.textContent).join() === "Zähler,Laufzeiten", "Mehrfachwahl: nach Gruppe gegliedert", s.text());
}

// --- Speichern: nur Geändertes, Folge vorher ------------------------------------
{
  const s = await seite({ ziel: { eintrag: "e1", stelle: null, bereich: "oberflaeche" } });
  const fuss = () => s.baum.querySelector(".es-fuss");
  pruefen(fuss().hidden, "Speicherleiste: ohne Änderung nicht da", fuss().hidden);
  const hilfe = s.bei("e1||hilfe");
  await s.druecken(hilfe);
  await s.druecken(hilfe);
  pruefen(fuss().hidden, "Speicherleiste: zurückgestellt gilt nicht als Änderung", fuss().textContent);
  await s.druecken(hilfe);
  await s.ablaufen();
  const probe = s.gerufen.at(-1);
  pruefen(probe.nur_pruefen === true && fuss().textContent.includes("Gilt sofort nach dem Speichern."), "Folge: wird vor dem Speichern abgefragt", [probe, fuss().textContent]);
  await s.druecken(s.taste("Speichern"));
  const [gesendet] = s.gespeichert();
  pruefen(
    JSON.stringify(gesendet) === '{"type":"heatnexus/einstellungen/speichern","entry_id":"e1","alle":{"hilfe":false},"steuerungen":{}}',
    "Speichern: nur geänderte Felder gehen an den Server", gesendet
  );
  pruefen(s.gerufen.at(-1).type === "heatnexus/einstellungen", "Speichern: liest danach neu", s.gerufen.at(-1));
}

// --- Entitäten entfallen: erst fragen -------------------------------------------
for (const [anzahl, titel] of [[41, "41 Entitäten entfernen?"], [null, "Entitäten entfernen?"]]) {
  const s = await seite({
    ziel: { eintrag: "e1", stelle: 1, bereich: "werte" },
    speichern: () => ({ folge: "entfernt_entitaeten", anzahl }),
  });
  await s.druecken(s.bei("e1|192.0.2.11|writable_advanced"));
  await s.druecken(s.taste("Speichern"));
  const dialog = () => s.baum.querySelector(".dialog");
  pruefen(dialog().querySelector(".dialog-titel").textContent === titel, `Bestätigung: ${titel}`, dialog().textContent);
  pruefen(dialog().getRootNode().activeElement === s.taste("Abbrechen"), `Bestätigung: Eingabetaste bricht ab (${anzahl})`, "Fokus");
  await s.druecken(s.taste("Abbrechen"));
  pruefen(s.gespeichert().length === 1 && !s.gespeichert()[0].bestaetigt && !s.baum.querySelector(".es-fuss").hidden, `Bestätigung: Abbrechen behält die Änderung (${anzahl})`, s.gespeichert());
  await s.druecken(s.taste("Speichern"));
  await s.druecken(s.taste("Speichern und entfernen"));
  const letzte = s.gespeichert().at(-1);
  pruefen(letzte.bestaetigt === true && letzte.steuerungen["192.0.2.11"].writable_advanced === false, `Bestätigung: danach mit bestaetigt (${anzahl})`, letzte);
}

// --- Ein Fehler steht am Feld -----------------------------------------------------
{
  const s = await seite({
    ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" },
    speichern: () => Promise.reject(Object.assign(new Error("label"), { code: "wert_ungueltig" })),
  });
  const name = s.bei("e1|192.0.2.10|label");
  name.value = " ";
  name.ausloesen("input");
  await s.ablaufen();
  const fehler = s.baum.querySelectorAll(".es-fehler").filter((k) => !k.hidden);
  pruefen(fehler.length === 1 && name.getAttribute("aria-invalid") === "true", "Fehler: steht am Feld", fehler.map((k) => k.textContent));
  pruefen(s.taste("Speichern").disabled, "Fehler: Speichern ist gesperrt", s.taste("Speichern").disabled);
}

// --- Der Server nennt ein Feld, das der Nutzer nicht geändert hat -------------------
{
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].steuerungen[0].felder.push(
    feld("lager_messwert", "lager", "entitaet", "Messender Sensor", null, { grenzen: { domain: ["sensor"] } }),
    feld("lager_voll", "lager", "zahl", "Voller Bestand", null),
    feld("lager_messwert_2", "lager", "entitaet", "Messender Sensor", null, { grenzen: { domain: ["sensor"] } })
  );
  const s = await seite({
    antwort,
    ziel: { eintrag: "e1", stelle: 0, bereich: "lager" },
    speichern: () => Promise.reject(Object.assign(new Error("lager_voll"), { code: "lagersensor_voll" })),
  });
  const sensor = s.bei("e1|192.0.2.10|lager_messwert");
  for (const feldknoten of [sensor, s.bei("e1|192.0.2.10|lager_messwert_2")]) {
    feldknoten.value = "sensor.aussen";
    feldknoten.ausloesen("input");
  }
  await s.ablaufen();
  const fehler = s.baum.querySelectorAll(".es-fehler").filter((k) => !k.hidden).map((k) => k.textContent);
  pruefen(fehler.length === 1 && fehler[0].includes("fehlt der volle Bestand"), "Fehler: der Grund steht nur an der Änderung desselben Kessels", fehler);
  pruefen(s.taste("Speichern").disabled, "Fehler: ein fehlendes Feld sperrt das Speichern", s.taste("Speichern").disabled);
}

// --- Der Eintrag lädt neu: warten, kein Fehler -------------------------------------
{
  let stand = daten(steuerung("Haus 1", "192.0.2.10"));
  const s = await seite({ antwort: () => stand, ziel: { eintrag: "e1", stelle: 0, bereich: "abruf" }, speichern: () => ({ folge: "laedt_neu", anzahl: 0 }) });
  await s.druecken(s.baum.querySelector(".es-wahl").children[1]);
  await s.druecken(s.taste("Speichern"));
  pruefen(s.text().includes("HeatNexus lädt neu."), "Neuladen: die Seite zeigt das Warten", s.text());
  stand = daten(steuerung("Haus 1", "192.0.2.10", { zustand: "nicht_verbunden", felder: [] }));
  await s.ablaufen();
  pruefen(s.text().includes("HeatNexus lädt neu.") && !s.text().includes("antwortet nicht"), "Neuladen: eine stille Steuerung ist kein Fehler", s.text());
  stand = daten(steuerung("Haus 1", "192.0.2.10"));
  await s.ablaufen();
  pruefen(!s.text().includes("HeatNexus lädt neu.") && s.baum.querySelector("h1").textContent === "Abruf", "Neuladen: danach steht der neue Stand da", s.text());
}

// --- Verlassen mit offener Änderung --------------------------------------------------
{
  const s = await seite({ ziel: { eintrag: "e1", stelle: null, bereich: "oberflaeche" } });
  await s.druecken(s.bei("e1||hilfe"));
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(!s.baum.querySelector(".dialog") && s.zeilen().length === 4, "Verlassen: zurück zur Liste ohne Frage", s.text());
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(s.baum.querySelector(".dialog-titel").textContent === "Änderungen verwerfen?", "Verlassen: fragt bei offenen Änderungen nach", s.text());
  await s.druecken(s.taste("Weiter bearbeiten"));
  pruefen(s.element._einstellungenOffen(), "Verlassen: Weiter bearbeiten bleibt auf der Seite", null);
  s.element.disconnectedCallback();
  const danach = new klasse();
  danach._hass = s.element._hass;
  pruefen(danach._einstellungenOffen() && danach._es.entwurf.size === 1, "Verlassen: ein Seitenwechsel behält die Änderung", null);
  danach._es = null;

  // Die Rückfrage ist offen, während Home Assistant die Seite abbaut.
  const w = await seite({ ziel: { eintrag: "e1", stelle: 1, bereich: "werte" }, speichern: () => ({ folge: "entfernt_entitaeten", anzahl: 5 }) });
  await w.druecken(w.bei("e1|192.0.2.11|writable_advanced"));
  await w.druecken(w.taste("Speichern"));
  w.element.disconnectedCallback();
  for (let i = 0; i < 10; i += 1) await null;
  const zurueck = new klasse();
  zurueck._hass = w.element._hass;
  pruefen(zurueck._es && zurueck._es.entwurf.size === 1 && !zurueck._es.speichert, "Verlassen: die offene Rückfrage behält die Änderung", zurueck._es);
  zurueck._es = null;
  s.baum.querySelector(".es-seite").ausloesen("keydown", { key: "Escape" });
}

// --- Label, Zahl und Entität ----------------------------------------------------------
{
  ansicht("seite");
  const s = await seite({ antwort: daten(steuerung("Haus 1", "192.0.2.10")) });
  const [keller, dach] = ["e1||marken|l1", "e1||marken|l2"].map(s.bei);
  keller.checked = true;
  keller.ausloesen("change");
  pruefen(dach.disabled && !keller.disabled, "Label: höchstens so viele wie erlaubt", [keller.disabled, dach.disabled]);
  const zahl = s.bei("e1||eco_temperatur");
  zahl.value = "11.5";
  zahl.ausloesen("input");
  const entitaet = s.bei("e1||aussentemperatur");
  const vorschlaege = s.baum.querySelectorAll("option").map((k) => k.value);
  pruefen(vorschlaege.includes("sensor.aussen") && !vorschlaege.includes("light.flur"), "Entität: nur passende Vorschläge", vorschlaege);
  entitaet.value = "sensor.au";
  entitaet.ausloesen("input");
  pruefen(s.element._es.entwurf.size === 2, "Entität: halb Getipptes zählt nicht", s.element._es.entwurf.size);
  entitaet.value = "sensor.aussen";
  entitaet.ausloesen("input");
  await s.druecken(s.taste("Speichern"));
  pruefen(
    JSON.stringify(s.gespeichert()[0].alle) === '{"marken":["l1"],"eco_temperatur":11.5,"aussentemperatur":"sensor.aussen"}',
    "Speichern: jede Art mit ihrem Typ", s.gespeichert()[0]
  );
  ansicht("liste");
}

// --- Rechte ----------------------------------------------------------------------------
{
  const menue = (admin) => {
    const element = new klasse();
    element._hass = { user: { is_admin: admin }, states: {} };
    element._aufbauAbbruch = new AbortController();
    return element._werkzeugmenue().querySelectorAll('[role="menuitem"]').map((k) => k.textContent);
  };
  pruefen(menue(true).join() === "Anordnung,Darstellung,Einstellungen", "Menü: Einstellungen stehen ganz unten", menue(true));
  pruefen(menue(false).join() === "Anordnung,Darstellung", "Menü: ohne Administratorrechte keine Einstellungen", menue(false));
  const s = await seite({ admin: false });
  pruefen(!s.element._einstellungenOffen() && !s.gerufen.some((n) => n.type === "heatnexus/einstellungen"), "Rechte: ohne Administrator keine Seite und kein Abruf", s.gerufen);
  for (const art of ["liste", "seite"]) {
    localStorage.setItem(ANSICHT, art);
    const vorlage = await seite();
    const karten = vorlage.baum.querySelectorAll(".es-vorlage");
    pruefen(karten.length === 1, `Dashboard-Vorlage: eigene Karte, ${art}`, karten.length);
    await vorlage.druecken(karten[0].querySelector("button"));
    pruefen(vorlage.gerufen.at(-1).type === "heatnexus/dashboard_yaml", `Dashboard-Vorlage: die Taste öffnet sie, ${art}`, vorlage.gerufen.at(-1));
  }
  ansicht("liste");
  const oberflaeche = await seite({ ziel: { eintrag: "e1", stelle: null, bereich: "oberflaeche" } });
  pruefen(!oberflaeche.baum.querySelector(".es-weiter"), "Dashboard-Vorlage: nicht mehr unter „Oberfläche“", null);
}

// --- Zahnrad in Home Assistant und Ausschalten des Panels ----------------------------------
{
  const wege = [];
  globalThis.location = { pathname: "/heatnexus-anlage", search: "?config_entry=e1" };
  globalThis.history = { state: null, replaceState: (_z, _t, ziel) => wege.push(ziel), pushState: (_z, _t, ziel) => wege.push(ziel) };
  const oeffnen = (admin, stand) => {
    const element = new klasse();
    element._hass = { user: { is_admin: admin }, states: {} };
    element._es = stand;
    element._zahnradFolgen();
    return element._es;
  };
  const entwurf = { entwurf: new Map([["x", {}]]) };
  pruefen(oeffnen(true, null) && wege.at(-1) === "/heatnexus-anlage", "Zahnrad: öffnet die Einstellungen und räumt die Adresse auf", wege);
  pruefen(oeffnen(true, entwurf) === entwurf, "Zahnrad: behält offene Änderungen", wege);
  pruefen(oeffnen(false, null) === null, "Zahnrad: ohne Administratorrechte keine Seite", wege);
  globalThis.location.search = "";
  pruefen(oeffnen(true, null) === null, "Zahnrad: ohne Zusatz bleibt die Übersicht", wege);

  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].alle.push(feld("panel", "erweitert", "schalter", "HeatNexus-Panel", true));
  const s = await seite({ antwort, ziel: { eintrag: "e1", stelle: null, bereich: "erweitert" } });
  await s.druecken(s.bei("e1||panel"));
  await s.druecken(s.taste("Speichern"));
  const frage = s.baum.querySelector(".es-dialog").textContent;
  await s.druecken(s.taste("Abbrechen"));
  pruefen(frage.includes("Wieder einschalten") && !s.gespeichert().length, "Panel aus: nennt den Rückweg und speichert erst nach dem Ja", frage);
  await s.druecken(s.taste("Speichern"));
  await s.druecken(s.taste("Ausschalten"));
  pruefen(s.gespeichert()[0].alle.panel === false && wege.at(-1) === "/config/integrations/integration/heatnexus", "Panel aus: führt danach zu Home Assistant", wege);

  const zwei = structuredClone(antwort);
  zwei.eintraege.push({ ...structuredClone(zwei.eintraege[0]), entry_id: "e2" });
  const t = await seite({ antwort: zwei });
  const [erster] = t.element._es.eintraege;
  t.element._esZugriff("e1", "", erster.alle.find((f) => f.kennung === "panel")).setzen(false);
  pruefen(!t.element._esPanelAus(), "Panel aus: fragt nicht, solange ein anderer Eintrag es will", null);
}

// --- Strompreis: Felder nach der Wahl, Endpreis aus dem Entwurf --------------------------------
for (const [sensor, erwartet] of [["sensor.lager", "Eingerichtet"], [null, ""]]) {
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].steuerungen[0].felder.push(feld("lager_messwert", "lager", "entitaet", "Messender Sensor", sensor));
  const zeile = (await seite({ antwort })).zeilen().find((z) => z.textContent.includes("Brennstofflager"));
  pruefen(zeile && zeile.querySelector(".es-kurz").textContent === erwartet, `Brennstofflager: eigener Bereich, Kurzwert „${erwartet}“`, zeile && zeile.textContent);
}
{
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].steuerungen[0].felder.push(feld("lager_min", "lager", "entitaet", "Schalter „Min“", null, { erklaerung: "Schaltet bei wenig Vorrat." }));
  const text = (await seite({ antwort, ziel: { eintrag: "e1", stelle: 0, bereich: "lager" } })).text();
  pruefen(text.includes("Schaltet bei wenig Vorrat."), "Brennstofflager: die Erklärung steht am Feld", text);
}

{
  const bei = (...paare) => ({ nur_bei: Object.fromEntries(paare) });
  const ausEntitaet = ["strompreis_art", "entitaet"];
  const vomMarkt = ["strompreis_liefert", "marktpreis"];
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].alle.push(
    feld("strompreis_art", "strompreis", "auswahl", "Strompreis", "fest", { auswahl: wahl(["fest", "Fest"], ["entitaet", "Entität"]) }),
    feld("strompreis_fest", "strompreis", "zahl", "Fester Preis", 34.5, bei(["strompreis_art", "fest"])),
    feld("strompreis_entitaet", "strompreis", "entitaet", "Preis-Entität", null, { ...bei(ausEntitaet), stand: { faktoren: { "ct/kwh": 1, "€/mwh": 0.1 } } }),
    feld("strompreis_liefert", "strompreis", "auswahl", "Die Entität liefert", "marktpreis", { ...bei(ausEntitaet), auswahl: wahl(["marktpreis", "Marktpreis"], ["endpreis", "Endpreis"]) }),
    feld("strompreis_zuschlag", "strompreis", "zahl", "Zuschlag je kWh", 15, bei(ausEntitaet, vomMarkt)),
    feld("strompreis_steuer", "strompreis", "zahl", "Steuer", 20, bei(ausEntitaet, vomMarkt))
  );
  antwort.eintraege[0].steuerungen[0].felder.push(feld("stromtarif_quelle", "erweitert", "entitaet", "Preis-Entität", null, { stand: { vorschlag: "sensor.boerse" } }));
  const s = await seite({ antwort });
  Object.assign(s.element._hass.states, {
    "sensor.boerse": { entity_id: "sensor.boerse", state: "100", attributes: { friendly_name: "Börse", unit_of_measurement: "€ / MWh" } },
    "sensor.leistung": { entity_id: "sensor.leistung", state: "100", attributes: { unit_of_measurement: "W" } },
  });
  const kurz = s.zeilen().find((z) => z.textContent.includes("Strompreis")).querySelector(".es-kurz").textContent;
  pruefen(kurz.replace(/\s/g, " ") === "34,5 ct/kWh", "Strompreis: der Kurzwert nennt den festen Preis", kurz);
  await s.druecken(s.zeilen().find((z) => z.textContent.includes("Strompreis")));
  const sichtbar = () => s.baum.querySelectorAll(".es-zeile").filter((z) => !z.hidden).map((z) => z.querySelector(".es-name").textContent);
  pruefen(JSON.stringify(sichtbar()) === '["Strompreis","Fester Preis"]', "Strompreis: „Fest“ zeigt nur den Preis", sichtbar());
  const setzen = (kennung, wert) => s.element._esZugriff("e1", "", antwort.eintraege[0].alle.find((f) => f.kennung === kennung)).setzen(wert);
  const endpreis = () => s.baum.querySelectorAll(".es-zeile").at(-1).textContent.replace(/\s/g, " ");
  setzen("strompreis_art", "entitaet");
  pruefen(sichtbar().length === 6 && !sichtbar().includes("Fester Preis") && endpreis() === "Endpreis jetzt–", "Strompreis: „Entität“ zeigt ihre Felder", sichtbar());
  setzen("strompreis_entitaet", "sensor.boerse");
  pruefen(endpreis() === "Endpreis jetzt30,0 ct/kWh", "Strompreis: Zuschlag und Steuer zählen auf den Marktpreis", endpreis());
  setzen("strompreis_liefert", "endpreis");
  pruefen(endpreis() === "Endpreis jetzt10,0 ct/kWh" && !sichtbar().includes("Steuer"), "Strompreis: ein Endpreis bleibt, wie er ist", endpreis());
  setzen("strompreis_entitaet", "sensor.leistung");
  pruefen(endpreis().includes("braucht eine Einheit"), "Strompreis: eine Entität ohne Preis je kWh nennt den Grund", endpreis());

  const t = await seite({ antwort, ziel: { eintrag: "e1", stelle: null, bereich: "erweitert" } });
  const taste = t.baum.querySelectorAll("button").find((k) => k.textContent.includes("sensor.boerse übernehmen"));
  await t.druecken(taste);
  pruefen(taste.hidden && t.bei("e1|192.0.2.10|stromtarif_quelle").value === "sensor.boerse", "Energy Pilot: übernimmt die Entität des Hauses auf Druck", taste.hidden);
}

// Nach dem Speichern stimmen auch Eco, Comfort und die Auswertung.
{
  const s = await seite({ ziel: { eintrag: "e1", stelle: null, bereich: "oberflaeche" } });
  s.element._befund = {};
  const eco = s.element._esFelder("e1", "").find((f) => f.kennung === "eco_temperatur");
  s.element._esZugriff("e1", "", eco).setzen(17);
  await s.element._esSpeichern();
  await abwarten();
  const typen = s.gerufen.map((n) => n.type);
  pruefen(typen.includes("heatnexus/panel_daten") && s.element._befund === undefined, "Speichern: Panel und Auswertung laden neu", typen);
}

// Wer die Seite vor der Antwort schließt und wieder öffnet, bekommt ihre Felder.
{
  const s = await seite();
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  let los;
  const spaet = new Promise((fertig) => (los = fertig));
  const rufen = s.element._hass.callWS;
  s.element._hass.callWS = (n) => (n.type === "heatnexus/einstellungen" ? spaet : rufen(n));
  await s.element._esZurueck();
  s.element._einstellungenOeffnen();
  await s.element._esZurueck();
  s.element._einstellungenOeffnen();
  s.element._hass.callWS = rufen;
  los(antwort);
  await abwarten();
  await s.ablaufen();
  pruefen(Boolean(s.element._es.eintraege), "Öffnen: ein Abruf der geschlossenen Seite sperrt die neue nicht", s.element._es.eintraege);
}

// Ein ausgeblendetes Feld geht nicht an den Server.
{
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  antwort.eintraege[0].alle.push(
    feld("strompreis_liefert", "strompreis", "auswahl", "Liefert", "marktpreis", { auswahl: wahl(["marktpreis", "Markt"], ["endpreis", "Ende"]) }),
    feld("strompreis_zuschlag", "strompreis", "zahl", "Zuschlag", 5, { nur_bei: { strompreis_liefert: "marktpreis" } })
  );
  const s = await seite({ antwort });
  const setzen = (kennung, wert) => s.element._esZugriff("e1", "", s.element._esFelder("e1", "").find((f) => f.kennung === kennung)).setzen(wert);
  setzen("strompreis_zuschlag", null);
  setzen("strompreis_liefert", "endpreis");
  await s.element._esSpeichern();
  await abwarten();
  const [auftrag] = s.gespeichert();
  pruefen(JSON.stringify(auftrag.alle) === '{"strompreis_liefert":"endpreis"}' && !s.element._es.entwurf.size, "Speichern: ausgeblendete Felder bleiben außen vor", auftrag);
}

// Das Profil „Individuell“ zeigt seine Minuten und die Tage bis zum Neustart-Hinweis zur Eingabe.
{
  const antwort = daten(steuerung("Haus 1", "192.0.2.10"));
  const { felder } = antwort.eintraege[0].steuerungen[0];
  felder.find((f) => f.kennung === "abruf").auswahl.push({ wert: "individuell", name: "Individuell", messwerte: null, betriebswerte: null, einstellwerte: null, tage: null });
  const nur_bei = { abruf: "individuell" };
  felder.push(
    feld("abruf_messwerte", "abruf", "zahl", "Messwerte", 1, { nur_bei }),
    feld("abruf_betriebswerte", "abruf", "zahl", "Betriebswerte", 2, { nur_bei }),
    feld("abruf_einstellwerte", "abruf", "zahl", "Einstellwerte", 15, { nur_bei, stand: { tage: "2" } })
  );
  const s = await seite({ antwort, ziel: { eintrag: "e1", stelle: 0, bereich: "abruf" }, speichern: () => ({ folge: "laedt_neu", anzahl: 0, hinweis_tage: { "192.0.2.10": "31" } }) });
  const finden = (kennung) => s.element._esFelder("e1", "192.0.2.10").find((f) => f.kennung === kennung);
  const zugriff = (kennung) => s.element._esZugriff("e1", "192.0.2.10", finden(kennung));
  const aus = () => s.element._esAusgeblendet("e1", "192.0.2.10", finden("abruf_messwerte"));
  const zeile = (kennung) => {
    const el = { classList: { toggle: (_, an) => (el.warnt = an) } };
    return [s.element._esFolgezeile(finden(kennung), zugriff(kennung), el), Boolean(el.warnt)];
  };
  const spalten = () => {
    const { teil, stellen } = s.element._esHauptwahl(finden("abruf"), zugriff("abruf"));
    stellen();
    const taste = teil.children.at(-1).children.at(-1);
    return taste.children.filter((el) => el.className === "es-zahl").map((el) => el.textContent.replace("\u202f", " "));
  };
  pruefen(spalten().join() === "1 min,2 min,15 min,2 Tagen", "Individuell: die Zeile zeigt Minuten und Tage", spalten());
  const vorher = aus();
  zugriff("abruf").setzen("individuell");
  pruefen(vorher && !aus(), "Individuell: die Minuten erscheinen nur bei dieser Wahl", [vorher, aus()]);
  const wenig = zeile("abruf_einstellwerte");
  pruefen(wenig[1] && wenig[0].includes("2 Tagen") && wenig[0].includes("ausfallen"), "Individuell: wenige Tage bis zum Hinweis warnen", wenig);
  zugriff("abruf_messwerte").setzen(5);
  await s.ablaufen();
  await abwarten();
  const viel = zeile("abruf_einstellwerte");
  pruefen(spalten().join() === "5 min,5 min,15 min,31 Tagen", "Individuell: die Zeile folgt der Eingabe", spalten());
  pruefen(!viel[1] && !viel[0] && zeile("abruf_messwerte")[0].includes("Ausbrand"), "Individuell: die Tage folgen der Eingabe", viel);
  pruefen(s.element._abrufProfil({ profil: "individuell" }).textContent.includes("Individuell"), "Individuell: die Karte „Abruf“ nennt das Profil", null);
}

// Antworten des Servers von Hand: `offen` sammelt jede Prüfung mit ihrem Ausgang.
const vonHand = async (mehr = {}) => {
  const offen = [];
  const speichern = (nachricht) => new Promise((ja, nein) => offen.push({ nachricht, ja, nein: (feld) => nein(Object.assign(new Error(feld), { code: "wert_ungueltig" })) }));
  const s = await seite({ ziel: { eintrag: "e1", stelle: 0, bereich: "verbindung" }, speichern, ...mehr });
  const tippen = (kennung, wert) => {
    const eingabe = s.bei(kennung);
    eingabe.value = wert;
    eingabe.ausloesen("input");
  };
  return { ...s, offen, tippen };
};
const NAME = "e1|192.0.2.10|label";

{
  const s = await vonHand();
  s.tippen(NAME, "");
  await s.ablaufen();
  s.tippen(NAME, "Keller");
  s.offen[0].nein("label");
  await abwarten();
  await s.ablaufen();
  s.offen[1].ja({ folge: "sofort", anzahl: 0, hinweis_tage: {} });
  await abwarten();
  pruefen(!s.taste("Speichern").disabled && !s.element._es.fehler.size, "Prüfung: eine späte Ablehnung gilt der neuen Eingabe nicht", [...s.element._es.fehler]);
}

{
  const s = await vonHand();
  s.tippen(NAME, "");
  await s.ablaufen();
  await s.druecken(s.taste("Verwerfen"));
  s.offen[0].nein("label");
  await abwarten();
  pruefen(!s.gemeldet.length, "Verwerfen: eine späte Ablehnung meldet nichts", s.gemeldet);
}

{
  const s = await vonHand();
  s.element._es.wartetBis = Date.now() + 60000;
  s.tippen(NAME, "Neu");
  await s.ablaufen();
  pruefen(!s.offen.length, "Warten: geprüft wird erst, wenn die Steuerung wieder da ist", s.offen);
  await s.element._esLesen();
  await s.ablaufen();
  pruefen(s.offen.length === 1 && s.offen[0].nachricht.nur_pruefen, "Warten: danach folgt die Prüfung", s.offen);
}

{
  const zwei = daten(steuerung("Haus 1", "192.0.2.10"));
  zwei.eintraege.push({ ...JSON.parse(JSON.stringify(zwei.eintraege[0])), entry_id: "e2" });
  ansicht("seite");
  const speichern = (nachricht) => {
    if (nachricht.entry_id === "e2" && !nachricht.nur_pruefen) throw Object.assign(new Error("weg"), { code: "eintrag_unbekannt" });
    return { folge: "sofort", anzahl: 0, hinweis_tage: {} };
  };
  const s = await seite({ antwort: zwei, speichern });
  await s.druecken(s.bei("e1||hilfe"));
  await s.druecken(s.bei("e2||hilfe"));
  await s.ablaufen();
  await s.druecken(s.taste("Speichern"));
  pruefen(s.gemeldet.join() === "Die Einstellungen konnten nicht gespeichert werden.", "Teilfehler: keine Erfolgsmeldung nach dem Fehler", s.gemeldet);
}

{
  const zwei = daten(steuerung("Haus 1", "192.0.2.10"));
  zwei.eintraege.push({ ...JSON.parse(JSON.stringify(zwei.eintraege[0])), entry_id: "e2" });
  ansicht("seite");
  const s = await seite({ antwort: zwei, speichern: (nachricht) => ({ folge: nachricht.entry_id === "e2" && !nachricht.nur_pruefen ? "entfernt_entitaeten" : "sofort", anzahl: 3 }) });
  await s.druecken(s.bei("e1||hilfe"));
  await s.druecken(s.bei("e2||hilfe"));
  await s.druecken(s.taste("Speichern"));
  await s.druecken(s.taste("Abbrechen"));
  pruefen(s.gespeichert().length === 2 && !s.gemeldet.length, "Teilweise abgelehnt: keine Erfolgsmeldung", s.gemeldet);
}

{
  let stand = daten(steuerung("Haus 1", "192.0.2.10", { zustand: "liest_ein" }));
  const s = await seite({ antwort: () => stand, ziel: { eintrag: "e1", stelle: null, bereich: "oberflaeche" } });
  const entitaet = () => s.bei("e1||aussentemperatur");
  const altes = entitaet();
  altes.focus();
  altes.value = "sensor.auss";
  altes.ausloesen("input");
  // Der Browser meldet `change`, wenn das Feld mit dem Fokus aus der Seite fällt.
  const ersetzen = s.element._flaecheErsetzen;
  s.element._flaecheErsetzen = function (...knoten) {
    altes.ausloesen("change");
    ersetzen.apply(this, knoten);
  };
  stand = daten(steuerung("Haus 1", "192.0.2.10"));
  await s.ablaufen();
  pruefen(entitaet() !== altes && entitaet().value === "sensor.auss", "Entität: halb Getipptes übersteht das Neuzeichnen", entitaet().value);
  pruefen(!s.element._es.entwurf.size, "Entität: halb Getipptes gilt beim Neuzeichnen noch nicht", [...s.element._es.entwurf]);
  entitaet().ausloesen("blur");
  pruefen(s.element._es.entwurf.size === 1, "Entität: beim Verlassen des Felds gilt der Text", s.element._es.entwurf.size);
}

// --- Zusatzwerte: das Feld fehlt, solange die Steuerung einliest ---------------
{
  ansicht("seite");
  const voll = () => daten(steuerung("Haus 1", "192.0.2.10"));
  const ohneFeld = (zustand) => {
    const halb = steuerung("Haus 1", "192.0.2.10", { zustand });
    return daten({ ...halb, felder: halb.felder.filter((f) => f.kennung !== "zusatzwerte") });
  };
  let stand = voll();
  const s = await seite({ antwort: () => stand, ziel: { eintrag: "e1", stelle: 0, bereich: "werte" } });
  const zusatz = stand.eintraege[0].steuerungen[0].felder.find((f) => f.kennung === "zusatzwerte");
  s.element._es.entwurf.set("e1|192.0.2.10|zusatzwerte", { eintrag: "e1", adresse: "192.0.2.10", feld: zusatz, wert: ["a", "b"] });
  stand = ohneFeld("liest_ein");
  await s.element._esLesen();
  pruefen(s.element._es.entwurf.size === 1, "Zusatzwerte: die offene Änderung übersteht das Einlesen", s.element._es.entwurf.size);
  const spaeter = "Die Steuerung ist noch nicht verbunden. Offene Änderungen danach speichern.";
  await s.element._esPruefen();
  await s.element._esSpeichern();
  pruefen(!s.gespeichert().length && s.gemeldet.join() === spaeter, "Zusatzwerte: beim Einlesen geht nichts an den Server", s.gemeldet);
  await s.druecken(s.bei("e1||hilfe"));
  await s.element._esSpeichern();
  const [auftrag] = s.gespeichert();
  pruefen("hilfe" in auftrag.alle && !Object.keys(auftrag.steuerungen).length, "Zusatzwerte: andere Änderungen lassen sich speichern", auftrag);
  pruefen(s.gemeldet.at(-1) === spaeter && s.element._es.entwurf.size === 1, "Zusatzwerte: die Meldung nennt, was offen bleibt", s.gemeldet);
  // Was vorher geplant war, läuft ab, solange die Steuerung noch einliest.
  await s.ablaufen();
  stand = voll();
  await s.element._esLesen();
  pruefen(s.element._es.entwurf.size === 1, "Zusatzwerte: nach dem Einlesen steht die Änderung noch da", s.element._es.entwurf.size);
  const geprueft = () => s.gerufen.filter((n) => n.nur_pruefen && "zusatzwerte" in (n.steuerungen["192.0.2.10"] || {})).length;
  const vorher = geprueft();
  await s.ablaufen();
  pruefen(!vorher && geprueft() === 1, "Zusatzwerte: nach dem Einlesen fragt die Seite nach der Folge", [vorher, geprueft()]);
  stand = null;
  await s.element._esLesen();
  await s.ablaufen();
  pruefen(geprueft() === 1, "Zusatzwerte: nach gescheitertem Lesen fragt die Seite nicht nach der Folge", geprueft());
  stand = ohneFeld("verbunden");
  await s.element._esLesen();
  pruefen(!s.element._es.entwurf.size, "Zusatzwerte: ohne Feld entfällt die Änderung", s.element._es.entwurf.size);
}

// --- Zahl: Unlesbares ist kein geleertes Feld -----------------------------------
{
  ansicht("seite");
  const frei = daten(steuerung("Haus 1", "192.0.2.10"));
  frei.eintraege[0].alle.push(feld("strompreis_fest", "strompreis", "zahl", "Fester Preis", 32.5, { grenzen: { min: 0.01, max: 500, schritt: 0.01, einheit: "ct/kWh" } }));
  const s = await seite({ antwort: frei });
  const preis = s.bei("e1||strompreis_fest");
  const geprueft = () => s.gerufen.filter((n) => n.nur_pruefen).at(-1).alle.strompreis_fest;
  // So meldet der Browser „32,5 ct“: leerer Text und `badInput`.
  preis.value = "";
  preis.validity = { badInput: true };
  preis.ausloesen("input");
  await s.ablaufen();
  pruefen(geprueft() === "", "Zahl: Unlesbares geht nicht als geleertes Feld an den Server", geprueft());
  preis.validity = { badInput: false };
  preis.ausloesen("input");
  await s.ablaufen();
  pruefen(geprueft() === null, "Zahl: ein geleertes Feld entfernt den Wert", geprueft());
}

// --- Sondereinstellungen: Der Fokus bleibt nach Nachtragen und Rücknahme am Zähler ----------------
{
  ansicht("liste");
  const s = await seite();
  const [mitTaste, mitFeld] = ["sensor.stunden", "number.starts"];
  const nachtrag = (zeit, zurueck = null) => ({ zeit: `2026-12-24T${zeit}:00:00+00:00`, benutzer: "Alex", von: 100, auf: 150, zurueck, zurueck_benutzer: zurueck && "Alex" });
  let zaehler = {};
  s.element._hass.callWS = async () => ({ zaehler, staende: {} });
  // Ohne Zählerstand sind die Tasten gesperrt und nehmen keinen Fokus an.
  const stand = { state: "150", attributes: {} };
  s.element._hass.states = { ...s.element._hass.states, [mitTaste]: stand, [mitFeld]: stand };
  s.element._anlagen = () => [{ name: "Haus", wartung: { zaehler: [{ entity: mitTaste, titel: "Betriebsstunden", nachtrag: {} }] } }];
  s.element._esNeuZeichnen();
  await abwarten();
  const laden = async (neu) => {
    zaehler = neu;
    await s.element._nachtraegeLaden();
    return s.baum.activeElement;
  };
  s.taste("Nachtragen").focus();
  const nachgetragen = await laden({ [mitTaste]: [nachtrag("10"), nachtrag("09")], [mitFeld]: [nachtrag("10")] });
  pruefen(nachgetragen && nachgetragen.textContent === "Nachtragen", "Nachtragen: der Fokus bleibt an der Taste", nachgetragen);

  const zeilen = () => s.baum.querySelectorAll(".es-nachtrag");
  const ruecknahme = (nr) => zeilen()[nr].querySelector("button");
  ruecknahme(0).focus();
  const naechster = await laden({ [mitTaste]: [nachtrag("10", "2026-12-24T11:00:00+00:00"), nachtrag("09")], [mitFeld]: [nachtrag("10")] });
  pruefen(naechster && naechster === ruecknahme(1), "Rücknahme: der Fokus geht zum nächsten offenen Nachtrag des Zählers", naechster && naechster.textContent);
  ruecknahme(2).focus();
  const letzter = await laden({ [mitTaste]: [nachtrag("10", "2026-12-24T11:00:00+00:00"), nachtrag("09")], [mitFeld]: [nachtrag("10", "2026-12-24T11:00:00+00:00")] });
  pruefen(letzter && letzter === zeilen()[2] && letzter.getAttribute("tabindex") === "-1", "Rücknahme: ohne offenen Nachtrag geht der Fokus auf die neueste Zeile", letzter && letzter.textContent);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
