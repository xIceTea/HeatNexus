/**
 * Offene Eingaben im Reiter „Automatik“: eigene Änderungen, Speichern, Zuklappen, Entfernen und Ablehnungen.
 *
 * Aufruf: `node automatik-entwurf.mjs <panel.js>`. Der Server ist eine Attrappe, die eigene Werte als Ganzes ersetzt.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = {};
const fall = (name, bedingung, beleg) => {
  faelle[name] = bedingung ? true : JSON.stringify(beleg === undefined ? null : beleg);
};
const abwarten = async () => {
  for (let i = 0; i < 60; i++) await Promise.resolve();
};
const kopie = (wert) => JSON.parse(JSON.stringify(wert));

const VORGABEN = {
  ausgewogen: { hysterese: 1, absenkung_k: 1.5, grenze_versatz: 0 },
  eco: { hysterese: 1, absenkung_k: 2, grenze_versatz: -2 },
};
const WETTER = { temperatur: [{ entity_id: "sensor.r", name: "R", bereich: "" }], wetter: [{ entity_id: "weather.w", name: "W" }], pv: [], pv_ist: [], personen: [], fenster: [], vorrang: [] };

function reiter(kreise = ["hk"]) {
  const konfig = () => ({ aktiv: true, modus: "beobachten", ausrichtung: "ausgewogen", profil: "gemischt", heizflaechen: "gemischt", raeume: ["sensor.r"], wetter: "weather.w", eigene: {} });
  const server = Object.fromEntries(kreise.map((id) => [id, { konfig: konfig(), heizbetrieb: 18, absenkbetrieb: 10 }]));
  const gesendet = [];
  const gemeldet = [];
  const p = new klasse();
  p._melden = (text) => gemeldet.push(text);
  p._anordnung = { einstellungen: {} };
  p._daten = { anlagen: [{ id: "a", titel: "A", name: "A" }] };
  p._reiter = "automatik";
  const lesen = () => ({
    darf_aendern: true,
    profile: {},
    heizkreise: Object.entries(server).map(([heizkreis, { konfig: k, heizbetrieb, absenkbetrieb }]) => ({
      heizkreis, name: heizkreis, anlage: "A", anlage_id: "a", eingerichtet: true, konfig: kopie(k),
      bereiche: { hysterese: [0.5, 3], absenkung_k: [0.5, 5] },
      vorgabe: VORGABEN[k.ausrichtung], werte: { ...VORGABEN[k.ausrichtung], ...k.eigene },
      zustand: "programm", begruendung: "", kern: {}, entitaeten: {}, beobachtet_seit: "2026-12-01T00:00:00+01:00",
      kennwerte: { grenze_steuerung: heizbetrieb, grenze_absenk: absenkbetrieb },
    })),
  });
  const s = { p, server, gesendet, gemeldet, tor: null, ablehnen: () => false };
  p._hass = {
    states: {},
    user: { is_admin: true },
    callWS: async (nachricht) => {
      if (nachricht.type === "heatnexus/automatik") return lesen();
      if (nachricht.type.endsWith("kandidaten")) return kopie(WETTER);
      gesendet.push(kopie(nachricht));
      const { type, heizkreis, ...rest } = nachricht;
      if (s.tor) await s.tor;
      if (s.ablehnen(nachricht)) throw new Error("abgelehnt");
      if (type.endsWith("einstellen")) Object.assign(server[heizkreis].konfig, kopie(rest));
      if (type.endsWith("heizgrenzen")) Object.assign(server[heizkreis], rest);
      if (type.endsWith("entfernen")) delete server[heizkreis];
      return {};
    },
  };
  p._automatikTag = () => document.createElement("div");
  p._automatikKennwerte = () => document.createElement("div");
  p._bestaetigen = async () => true;
  const wurzel = p.shadowRoot;
  p._zeichnen = () => {
    if (p._gebaut) return;
    p._gebaut = true;
    [...wurzel.children].filter((k) => !k.classList.contains("schleier")).forEach((k) => k.remove());
    p._automatik.heizkreise.forEach((kreis) => wurzel.appendChild(p._automatikBereich(kreis, p._automatik)));
  };
  p._automatik = lesen();
  p._zeichnen();
  const bereich = (i) => wurzel.querySelectorAll(".automatik-bereich")[i];
  return Object.assign(s, {
    wurzel,
    feld: (name, i = 0) => bereich(i).querySelectorAll("input").find((e) => e.getAttribute("aria-label") === name),
    taste: (text, i = 0) => bereich(i).querySelectorAll("button").find((e) => String(e.textContent).trim() === text),
    profil: () => bereich(0).querySelectorAll("select").find((e) => e.getAttribute("aria-label") === "Profil"),
    tippen: (feld, wert) => {
      feld.value = wert;
      feld.ausloesen("input");
    },
    druecken: async (taste) => {
      taste.ausloesen("click");
      await abwarten();
    },
    gewaehlt: (nr) => {
      const segment = bereich(0).querySelectorAll(".automatik-segment")[nr];
      return String(segment.querySelectorAll("button").find((b) => b.getAttribute("aria-pressed") === "true").textContent);
    },
  });
}
const HYSTERESE = "Hysterese Saison";
const ABSENKUNG = "Absenkung am Sonnentag";
const GRENZE = "Heizbetrieb bis";

{
  const s = reiter();
  s.tippen(s.feld(HYSTERESE), "1.4");
  await s.druecken(s.taste("Automatisch"));
  fall("Modus: die Anzeige folgt trotz offener Eingabe", s.gewaehlt(0) === "Automatisch", s.gewaehlt(0));
  fall("Modus: die offene Eingabe bleibt", s.feld(HYSTERESE).value === "1.4" && !s.taste("Speichern").disabled, s.feld(HYSTERESE).value);
  await s.druecken(s.taste("Beobachten"));
  fall("Modus: zurück auf „Beobachten“ geht", s.server.hk.konfig.modus === "beobachten" && s.gewaehlt(0) === "Beobachten", s.server.hk.konfig.modus);
}

{
  const s = reiter();
  s.server.hk.konfig.eigene = { grenze_versatz: -1 };
  await s.p._automatikHolen(true);
  s.tippen(s.feld(HYSTERESE), "1.4");
  await s.druecken(s.taste("Eco"));
  await s.druecken(s.taste("Speichern"));
  const { eigene } = s.gesendet.at(-1);
  fall("Stil: gespeichert wird nur das geänderte Feld neben den eigenen Werten", JSON.stringify(eigene) === '{"grenze_versatz":-1,"hysterese":1.4}', eigene);
}

{
  const s = reiter();
  s.server.hk.konfig.eigene = { hysterese: 1.4, absenkung_k: 1.8 };
  await s.p._automatikHolen(true);
  s.tippen(s.feld(HYSTERESE), "");
  await s.druecken(s.taste("Speichern"));
  fall("Speichern: ein geleertes Feld folgt wieder dem Profil", JSON.stringify(s.gesendet.at(-1).eigene) === '{"absenkung_k":1.8}', s.gesendet);
}

{
  const s = reiter();
  s.server.hk.konfig.eigene = { hysterese: 1.4 };
  await s.p._automatikHolen(true);
  const feld = s.feld(HYSTERESE);
  Object.defineProperty(feld, "validity", { value: { badInput: true } });
  s.tippen(feld, "");
  await s.druecken(s.taste("Speichern"));
  fall("Speichern: eine unlesbare Zahl wird nicht gesendet, sondern gemeldet", !s.gesendet.length && s.gemeldet.join().includes("von 0.5 bis 3"), [s.gesendet, s.gemeldet]);
}

{
  const s = reiter();
  const feld = s.feld(HYSTERESE);
  s.tippen(feld, "1.4");
  s.server.hk.konfig.eigene = { absenkung_k: 1.8 };
  s.p._automatikZeit = 0;
  await s.p._automatikHolen();
  fall("Takt: eine fremde Änderung baut bei offener Eingabe nicht neu", s.feld(HYSTERESE) === feld);
  await s.druecken(s.taste("Speichern"));
  fall("Speichern: eine fremde Änderung bleibt erhalten", s.gesendet.at(-1).eigene.absenkung_k === 1.8, s.gesendet);
}

{
  const s = reiter();
  s.tippen(s.feld(HYSTERESE), "1.4");
  let los;
  s.tor = new Promise((ja) => (los = ja));
  const taste = s.taste("Speichern");
  taste.ausloesen("click");
  fall("Speichern: die Taste ist so lange gesperrt", taste.disabled === true);
  taste.ausloesen("click");
  const altes = s.feld(HYSTERESE);
  s.tippen(s.feld(ABSENKUNG), "2.5");
  s.feld(ABSENKUNG).focus();
  los();
  await abwarten();
  fall("Speichern: ein Doppelklick sendet einmal", s.gesendet.length === 1, s.gesendet);
  fall("Speichern: währenddessen Getipptes bleibt offen", s.feld(ABSENKUNG).value === "2.5" && !s.taste("Speichern").disabled, s.feld(ABSENKUNG).value);
  fall("Speichern: das Eingabefeld behält den Fokus", s.wurzel.activeElement === s.feld(ABSENKUNG));
  altes.ausloesen("change");
  const entwurf = s.p._automatikEntwurf("hk");
  fall("Neuaufbau: das ersetzte Feld ändert den Entwurf nicht", JSON.stringify(entwurf) === '{"absenkung_k":"2.5"}', entwurf);
}

{
  const s = reiter();
  const anfang = s.feld(HYSTERESE).value;
  s.tippen(s.feld(HYSTERESE), "1.4");
  let los;
  s.tor = new Promise((ja) => (los = ja));
  s.taste("Speichern").ausloesen("click");
  s.tippen(s.feld(HYSTERESE), anfang);
  los();
  await abwarten();
  fall("Speichern: währenddessen Zurückgestelltes bleibt offen", s.feld(HYSTERESE).value === anfang && !s.taste("Speichern").disabled, s.feld(HYSTERESE).value);
}

{
  const s = reiter();
  s.tippen(s.feld(GRENZE), "17");
  s.tippen(s.feld(HYSTERESE), "1.4");
  s.ablehnen = (nachricht) => nachricht.type.endsWith("einstellen");
  await s.druecken(s.taste("Speichern"));
  fall("Ablehnung: die Eingabe bleibt und lässt sich erneut speichern", s.feld(HYSTERESE).value === "1.4" && !s.taste("Speichern").disabled, s.feld(HYSTERESE).value);
  s.ablehnen = () => false;
  await s.druecken(s.taste("Speichern"));
  fall("Ablehnung: Gespeichertes geht nicht noch einmal hinaus", s.gesendet.filter((n) => n.type.endsWith("heizgrenzen")).length === 1, s.gesendet);
}

{
  const s = reiter();
  s.tippen(s.feld(GRENZE), "");
  await s.druecken(s.taste("Speichern"));
  fall("Heizgrenze: leer wird nicht gesendet, sondern gemeldet", !s.gesendet.length && s.gemeldet.join().includes("von 0 bis 30\u202f°C"), [s.gesendet, s.gemeldet]);
  s.tippen(s.feld(GRENZE), "35");
  await s.druecken(s.taste("Speichern"));
  fall("Heizgrenze: außerhalb des Bereichs nennt die Meldung ihn", !s.gesendet.length && s.gemeldet.length === 2, [s.gesendet, s.gemeldet]);
  s.tippen(s.feld(GRENZE), "17");
  await s.druecken(s.taste("Speichern"));
  const { type, heizkreis, ...werte } = s.gesendet[0];
  fall("Heizgrenze: nur die geänderte geht an die Steuerung", JSON.stringify(werte) === '{"heizbetrieb":17}', s.gesendet);
}

{
  const s = reiter();
  s.tippen(s.feld(HYSTERESE), "5");
  await s.druecken(s.taste("Speichern"));
  fall("Speichern: ein Wert über dem Bereich wird gemeldet statt gekappt", !s.gesendet.length && s.gemeldet.join().includes("von 0.5 bis 3"), [s.gesendet, s.gemeldet]);
}

{
  const s = reiter();
  s.tippen(s.feld(GRENZE), "18.0");
  fall("Heizgrenze: „18.0“ statt „18“ ist keine Änderung", s.taste("Speichern").disabled === true);
}

{
  const s = reiter();
  s.server.hk.heizbetrieb = null;
  await s.p._automatikHolen(true);
  const feld = s.feld(GRENZE);
  Object.defineProperty(feld, "validity", { value: { badInput: true } });
  s.tippen(s.feld(HYSTERESE), "1.4");
  await s.druecken(s.taste("Speichern"));
  fall("Heizgrenze: unlesbar wird auch ohne bekannten Wert gemeldet", !s.gesendet.length && s.gemeldet.length === 1, [s.gesendet, s.gemeldet]);
}

{
  const s = reiter();
  s.p._automatik.heizkreise[0].korrektur = { an: true };
  s.p._automatikNeuZeichnen();
  const huelle = s.p._automatikKorrektur(s.p._automatik.heizkreise[0]);
  s.tippen(s.feld(HYSTERESE), "1.4");
  let los;
  s.tor = new Promise((ja) => (los = ja));
  s.taste("Speichern").ausloesen("click");
  (huelle.querySelector("button") || huelle.querySelector("input")).ausloesen("click");
  los();
  await abwarten();
  fall("„Prognose anpassen“ während des Speicherns behält die neuen Werte", JSON.stringify(s.server.hk.konfig.eigene) === '{"hysterese":1.4,"anpassen":false}', s.gesendet);
}

{
  const s = reiter(["hk", "hk2"]);
  s.tippen(s.feld(HYSTERESE), "1.4");
  await s.druecken(s.taste("Automatik entfernen"));
  fall("Entfernen: die Automatik verschwindet trotz offener Eingabe", s.wurzel.querySelectorAll(".automatik-bereich").length === 1);
  fall("Entfernen: das Nachladen ist frei", s.p._automatikBearbeitet === false, s.p._automatikEntwuerfe);
}

{
  const s = reiter();
  const karte = s.wurzel.querySelector("details");
  const klappen = (offen) => {
    karte.open = offen;
    karte.ausloesen("toggle");
  };
  klappen(true);
  s.tippen(s.feld(HYSTERESE), "1.4");
  klappen(false);
  klappen(true);
  fall("Zuklappen: danach steht der gespeicherte Wert da", s.feld(HYSTERESE).value === 1 && s.taste("Speichern").disabled, s.feld(HYSTERESE).value);
  s.tippen(s.feld(HYSTERESE), "1.6");
  s.p._automatikZeit = 0;
  await s.p._automatikHolen();
  fall("Zuklappen: danach Getipptes übersteht den Takt", s.feld(HYSTERESE).value === "1.6", s.feld(HYSTERESE).value);
}

{
  const s = reiter();
  s.tippen(s.feld(HYSTERESE), "1.4");
  s.ablehnen = () => true;
  const wahl = s.profil();
  wahl.value = wahl.querySelectorAll("option").map((o) => o.value).find((wert) => wert !== "gemischt");
  wahl.ausloesen("change");
  await abwarten();
  fall("Profil: nach einer Ablehnung steht das gespeicherte da", s.profil().value === "gemischt", s.profil().value);
  fall("Profil: nach einer Ablehnung bleibt die Eingabe", s.p._automatikEntwurf("hk").hysterese === "1.4", s.p._automatikEntwuerfe);
}

{
  const s = reiter();
  await s.p._automatikDialog({ heizkreis: "hk", name: "Neu", eingerichtet: false });
  const dialog = s.wurzel.querySelector(".automatik-dialog");
  dialog.querySelectorAll("input").find((e) => e.value === "sensor.r").checked = true;
  dialog.querySelectorAll("select").filter((e) => e.querySelectorAll("option").some((o) => o.value === "weather.w")).forEach((e) => (e.value = "weather.w"));
  const ziel = dialog.querySelectorAll("input").find((e) => e.getAttribute("aria-label") === "Wunschtemperatur");
  const taste = dialog.querySelectorAll("button").find((b) => b.textContent === "Einrichten");
  ziel.value = "35";
  await s.druecken(taste);
  fall("Dialog: eine Wunschtemperatur außerhalb des Bereichs wird gemeldet", !s.gesendet.length && s.gemeldet.join().includes("von 10 bis 30"), [s.gesendet, s.gemeldet]);
  Object.defineProperty(ziel, "validity", { value: { badInput: true }, configurable: true });
  ziel.value = "";
  await s.druecken(taste);
  fall("Dialog: eine unlesbare Wunschtemperatur wird gemeldet", !s.gesendet.length && s.gemeldet.length === 2, [s.gesendet, s.gemeldet]);
  delete ziel.validity;
  ziel.value = "21";
  taste.ausloesen("click");
  fall("Dialog: „Einrichten“ ist gesperrt, solange es läuft", taste.disabled === true);
  await abwarten();
  fall("Dialog: schließt danach", !s.wurzel.querySelector(".automatik-dialog"));
}

process.stdout.write(JSON.stringify(faelle, null, 2), () => process.exit(0));
