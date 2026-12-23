/**
 * Karte „Abruf“ im Reiter „Wartung“: Profil, Abstände, Zugriffsprotokoll, Abfragen je Gerät, Wege nach Home Assistant.
 *
 * Aufruf: `node abruf-wartung.mjs <panel.js> <daten.json> <en.json>`
 *
 * Die Lage kommt als Attrappe in die Daten der Anlage; geprüft wird, was das Panel zeigt.
 * Ausgegeben wird eine Zeile je Fall; ein Fehlschlag bricht ab.
 */

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel, pfadDaten, pfadEnglisch] = process.argv.slice(2);
browserAttrappe();
const grund = JSON.parse(readFileSync(pfadDaten, "utf-8"));
const englisch = JSON.parse(readFileSync(pfadEnglisch, "utf-8"));

// Wohin das Panel navigiert; Home Assistant hört auf `location-changed` am Fenster.
const navigiert = [];
const gemeldet = [];
globalThis.history = { pushState: (_zustand, _titel, ziel) => navigiert.push(ziel) };
globalThis.addEventListener("location-changed", (ereignis) => gemeldet.push(ereignis.type));

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const SCHONGANG_ALTER = { messwerte: 1680, betriebswerte: 6720, einstellwerte: 50400 };
const STANDARD_ALTER = { messwerte: 60, betriebswerte: 120, einstellwerte: 120 };

function lage({ profil = "schongang", touch = true, protokoll = {}, ...mehr } = {}) {
  return {
    profil,
    touch,
    laufzeit_tage: profil === "schongang" && touch ? 60 : null,
    alter_s: profil === "schongang" ? SCHONGANG_ALTER : STANDARD_ALTER,
    anfragen_je_durchlauf: 43.2,
    nebenher_je_durchlauf: 2.1,
    je_geraet: [
      { geraet: "SN1-25-0", anfragen_je_durchlauf: 9.25, name: "PuroWIN" },
      { geraet: "SN1-14-0", anfragen_je_durchlauf: 13, name: "UMLZ HEIZKREIS" },
      { geraet: "anlage", anfragen_je_durchlauf: 0.25, name: null },
    ],
    protokoll: touch
      ? {
          anfragen: 51100,
          seit: "2026-11-12T08:00:00+00:00",
          hinweis_am: "2027-01-11",
          hinweis_erreicht: false,
          dringend: false,
          laufzeit_gehalten: true,
          hinweis_ab: 133333,
          dringend_ab: 200000,
          ...protokoll,
        }
      : null,
    optionen: { eintrag: "eintrag-1", schritt: "anlage_0" },
    ...mehr,
  };
}

function panelBauen(abruf, { admin = true, sprache = null, callWS = async () => ({}), reiter = "wartung" } = {}) {
  const daten = JSON.parse(JSON.stringify(grund));
  daten.anlagen[0].wartung.abruf = abruf;
  if (sprache) daten.sprache = sprache;
  const element = new klasse();
  element.hass = { states: {}, user: { is_admin: admin }, callService: async () => true, callWS };
  element.panel = { config: { daten } };
  if (sprache) element._texte = englisch;
  element._reiter = reiter;
  element._gebaut = false;
  element._zeichnen();
  return element;
}

const karteVon = (element) => element.shadowRoot.querySelector(".ab-karte");
const zeilen = (karte) => karte.querySelectorAll(".status-zeile").map((zeile) => [zeile.children[0].textContent, zeile.children[1].textContent]);
const wert = (karte, titel) => (zeilen(karte).find(([name]) => name === titel) || [])[1];
const zellen = (karte) => karte.querySelectorAll("td").map((zelle) => zelle.textContent);
const reiter = (element) => element.shadowRoot.querySelector('[data-reiter="wartung"]');
function erwarten(bedingung, text) {
  if (!bedingung) throw new Error(text);
}

const faelle = [];

// --- Schongang am Touch: alles ohne Hinweis ------------------------------------
{
  const element = panelBauen(lage());
  const karte = karteVon(element);
  erwarten(karte, "keine Karte „Abruf“ im Reiter Wartung");
  erwarten(wert(karte, "Profil") === "Schongang, 60 Tage", `Profil lautet ${wert(karte, "Profil")}`);
  const abstaende = ["Messwerte", "Betriebswerte", "Einstellwerte"].map((name) => wert(karte, name));
  erwarten(JSON.stringify(abstaende) === JSON.stringify(["28\u202fmin", "2\u202fh", "14\u202fh"]), `Abstände lauten ${abstaende}`);
  erwarten(wert(karte, "Gezählt seit 12.11.2026") === "51.100 Abfragen", `Zähler: ${JSON.stringify(zeilen(karte))}`);
  erwarten(wert(karte, "Neustart-Hinweis voraussichtlich am") === "11.01.2027", "Datum des Hinweises fehlt");
  const [fuellung, marke] = karte.querySelector(".ab-balken").children;
  erwarten(fuellung.style.width === "25.6%" && marke.style.left === "66.7%", `Balken ${fuellung.style.width} / ${marke.style.left}`);
  const neben = karte.querySelectorAll(".ab-neben").map((absatz) => absatz.textContent);
  erwarten(neben.some((satz) => satz.includes("liest HeatNexus sofort nach")), "der Satz zum Nachlesen fehlt");
  erwarten(!karte.querySelector(".ab-abzeichen") && !karte.querySelector(".ab-meldung"), "ohne Hinweis ein Abzeichen oder eine Meldung");
  erwarten(!reiter(element).classList.contains("punkt"), "ohne Hinweis ein Punkt am Reiter");
  const tabelle = zellen(karte);
  const soll = ["PuroWIN", "9", "UMLZ HEIZKREIS", "13", "Weitere Werte", "0,3", "Meldungen und Störspeicher", "2", "Summe", "43"];
  erwarten(JSON.stringify(tabelle) === JSON.stringify(soll), `Tabelle lautet ${JSON.stringify(tabelle)}`);
  erwarten(karte.querySelector(".summe"), "die Summe steht nicht unter der Linie");
  erwarten(karte.querySelector("td").dataset.roh !== undefined, "der Gerätename ginge durch das Wörterbuch");
  faelle.push("Schongang am Touch: Laufzeit, Abstände, Zähler, Datum, Tabelle");
}

// --- Standard an einer anderen Steuerung: ohne Protokoll ------------------------
{
  const karte = karteVon(panelBauen(lage({ profil: "standard", touch: false })));
  erwarten(wert(karte, "Profil") === "Standard", `Profil lautet ${wert(karte, "Profil")}`);
  const abstaende = ["Messwerte", "Betriebswerte", "Einstellwerte"].map((name) => wert(karte, name));
  erwarten(JSON.stringify(abstaende) === JSON.stringify(["1\u202fmin", "2\u202fmin", "2\u202fmin"]), `Abstände lauten ${abstaende}`);
  erwarten(!karte.querySelector(".ab-balken"), "eine andere Steuerung zeigt das Protokoll");
  erwarten(!karte.querySelectorAll("h3").some((kopf) => kopf.textContent.includes("Protokoll")), "Abschnitt Protokoll ohne Touch");
  erwarten(karte.querySelectorAll(".ab-neben").length === 1, "im Standard steht der Satz zum Nachlesen");
  faelle.push("Standard ohne Touch: kein Protokoll, Abstände in Minuten");
}

// --- Menüansicht: Öffnungen heute, an jeder Steuerung --------------------------
{
  const titel = "Öffnungen der Menüansicht heute";
  const touch = karteVon(panelBauen(lage({ menueansicht_heute: 3 })));
  erwarten(wert(touch, titel) === "3", `Öffnungen der Menüansicht: ${JSON.stringify(zeilen(touch))}`);
  const andere = karteVon(panelBauen(lage({ profil: "standard", touch: false, menueansicht_heute: 0 })));
  erwarten(wert(andere, titel) === "0", "ohne Touch fehlt die Zahl der Öffnungen");
  erwarten(!wert(karteVon(panelBauen(lage())), titel), "ohne Zähler vom Server steht eine Zeile da");
  faelle.push("Menüansicht: Öffnungen heute am Touch und an anderen Steuerungen");
}

// --- Modbus TCP: Zahl der Werte, Ausfall, Hinweis je Grund, sonst nichts --------
{
  const titel = "Werte über Modbus TCP";
  const an = karteVon(panelBauen(lage({ modbus: { werte: 25, ausfall: false } })));
  erwarten(wert(an, titel) === "25", `Modbus an: ${JSON.stringify(zeilen(an))}`);
  const aus = karteVon(panelBauen(lage({ modbus: { werte: 0, ausfall: true } })));
  erwarten(wert(aus, titel) === "Ausfall, Abruf über HTTP", `Modbus ausgefallen: ${JSON.stringify(zeilen(aus))}`);
  erwarten(!wert(karteVon(panelBauen(lage({ modbus: null }))), titel), "ohne Modbus steht eine Zeile dazu da");
  const hinweisAn = (karte) => [...karte.querySelectorAll(".ab-meldung")].map((p) => p.textContent).filter((text) => text.includes("Modbus TCP"));
  erwarten(!hinweisAn(an).length && !hinweisAn(aus).length, "Hinweis, obwohl Modbus liest oder nur gerade ausfällt");
  const mit = (hinweis) => hinweisAn(karteVon(panelBauen(lage({ modbus: { werte: 0, ausfall: false, hinweis, port: 1502 } })))).join("");
  const ausgeschaltet = karteVon(panelBauen(lage({ modbus: { werte: 0, ausfall: false, hinweis: "server_aus", port: 502 } })));
  erwarten(wert(ausgeschaltet, titel) === "aus", `Server aus: ${JSON.stringify(zeilen(ausgeschaltet))}`);
  erwarten(mit("server_aus").includes("den Server einschalten") && !mit("server_aus").includes("Register-Mapping"), `Server aus: ${mit("server_aus")}`);
  erwarten(mit("server_aus_ohne_register").includes("den Server einschalten und danach einmal „Register-Mapping initialisieren“"), `Server aus, ohne Register: ${mit("server_aus_ohne_register")}`);
  erwarten(mit("ohne_register").includes("vergibt dabei alle Register neu"), `ohne Register: ${mit("ohne_register")}`);
  erwarten(mit("port_zu").includes("Port 1502 nimmt keine Verbindung an"), `Port zu: ${mit("port_zu")}`);
  erwarten(mit("weiterleitung").includes("den der Router für Modbus TCP weiterleitet"), `Weiterleitung: ${mit("weiterleitung")}`);
  faelle.push("Modbus TCP: Zahl der Werte, Ausfall, Hinweis je Grund, sonst keine Zeile");
}

// --- Erster Hinweis: Abzeichen, Meldung, Punkt am Reiter -----------------------
{
  const element = panelBauen(lage({ protokoll: { anfragen: 139400, hinweis_erreicht: true } }));
  const karte = karteVon(element);
  const abzeichen = karte.querySelector(".ab-abzeichen");
  erwarten(abzeichen && abzeichen.textContent === "Neustart fällig" && abzeichen.classList.contains("faellig"), "Abzeichen „Neustart fällig“ fehlt");
  const meldung = karte.querySelector(".ab-meldung");
  erwarten(meldung && meldung.classList.contains("faellig"), "keine Meldung zum Hinweis");
  erwarten(meldung.textContent.includes("stromlos machen") && !meldung.textContent.includes("Im Schongang"), `Meldung lautet ${meldung.textContent}`);
  const weg = meldung.querySelector(".ab-link");
  erwarten(weg && weg.textContent === "Zum Hinweis" && weg.href === "/config/repairs", "der Weg zu den Reparaturen fehlt");
  erwarten(!wert(karte, "Neustart-Hinweis voraussichtlich am"), "erreicht steht noch ein Datum in der Zukunft");
  const taste = reiter(element);
  erwarten(taste.classList.contains("punkt") && taste.title === "Neustart fällig", "kein Punkt am Reiter Wartung");
  erwarten(taste.classList.contains("eb-halten"), "der lange Druck auf den Reiter fehlt neben dem Punkt");
  faelle.push("Hinweis erreicht: Abzeichen, Meldung mit Weg, Punkt am Reiter");
}

// --- Dringend: zweite Stufe, Balken voll ---------------------------------------
{
  const karte = karteVon(panelBauen(lage({ protokoll: { anfragen: 204800, hinweis_erreicht: true, dringend: true } })));
  const abzeichen = karte.querySelector(".ab-abzeichen");
  erwarten(abzeichen.textContent === "Neustart dringend" && abzeichen.classList.contains("dringend"), "Abzeichen „Neustart dringend“ fehlt");
  const meldung = karte.querySelector(".ab-meldung");
  erwarten(meldung.classList.contains("dringend") && meldung.textContent.includes("fast voll"), `Meldung lautet ${meldung.textContent}`);
  const balken = karte.querySelector(".ab-balken");
  erwarten(balken.classList.contains("dringend") && balken.children[0].style.width === "100.0%", "der Balken steht nicht voll");
  faelle.push("dringend: Abzeichen, Meldung, Balken voll");
}

// --- Standard am Touch mit Hinweis: der Satz zum Schongang ----------------------
{
  const karte = karteVon(panelBauen(lage({ profil: "standard", protokoll: { anfragen: 136900, hinweis_erreicht: true } })));
  erwarten(wert(karte, "Profil") === "Standard", "Profil im Standard");
  erwarten(karte.querySelector(".ab-meldung").textContent.includes("Im Schongang kommt der nächste Hinweis"), "der Satz zum Schongang fehlt");
  faelle.push("Standard am Touch: Meldung nennt den Schongang");
}

// --- Ändern: Weg in die Einstellungen dieser Steuerung --------------------------
{
  const panel = panelBauen(lage({ optionen: { eintrag: "eintrag-1", schritt: "anlage_1" } }));
  const [aendern] = karteVon(panel).querySelectorAll(".ab-link");
  erwarten(aendern && aendern.textContent === "Ändern", "kein „Ändern“ am Profil");
  let ziel = null;
  panel._einstellungenOeffnen = (wohin) => (ziel = wohin);
  aendern.ausloesen("click");
  const soll = { eintrag: "eintrag-1", stelle: 1, bereich: "abruf" };
  erwarten(JSON.stringify(ziel) === JSON.stringify(soll), `Ändern führt nach ${JSON.stringify(ziel)}`);
  faelle.push("Ändern: führt zum Bereich „Abruf“ der Steuerung");
}

// --- Zum Hinweis: Weg in die Reparaturen, ohne die Seite neu zu laden -----------
{
  const karte = karteVon(panelBauen(lage({ protokoll: { anfragen: 139400, hinweis_erreicht: true } })));
  const link = karte.querySelector(".ab-meldung").querySelector(".ab-link");
  let verhindert = false;
  link.ausloesen("click", { preventDefault: () => (verhindert = true) });
  erwarten(verhindert && navigiert.at(-1) === "/config/repairs" && gemeldet.at(-1) === "location-changed", "Zum Hinweis navigiert nicht wie Home Assistant");
  const vorher = navigiert.length;
  link.ausloesen("click", { ctrlKey: true });
  erwarten(navigiert.length === vorher, "mit Strg übernimmt das Panel den Klick, statt einen neuen Tab zuzulassen");
  faelle.push("Zum Hinweis: Weg zu den Reparaturen ohne Neuladen");
}

// --- Ohne Administrator: keine Wege in die Einstellungen -----------------------
{
  const karte = karteVon(panelBauen(lage({ protokoll: { anfragen: 139400, hinweis_erreicht: true } }), { admin: false }));
  erwarten(!karte.querySelector(".ab-link"), "ohne Administrator ein Weg in die Einstellungen");
  erwarten(karte.querySelector(".ab-meldung"), "ohne Administrator fehlt die Meldung");
  faelle.push("ohne Administrator: Meldung ohne Wege");
}

// --- Ohne Lage vom Server: keine Karte -----------------------------------------
{
  const element = panelBauen(null);
  erwarten(!karteVon(element), "ohne Lage eine Karte „Abruf“");
  erwarten(element.shadowRoot.querySelector(".eb-einstieg"), "die Karte „Service- und Werksebene“ fehlt");
  faelle.push("ohne Lage: keine Karte");
}

// --- Englisch: Texte, Zahlen und Datum in der Sprache der Anlage ---------------
{
  const texte = [];
  [lage({ menueansicht_heute: 2, modbus: { werte: 25, ausfall: false } }), lage({ profil: "standard", modbus: { werte: 0, ausfall: true }, protokoll: { anfragen: 136900, hinweis_erreicht: true } })].forEach((abruf) => {
    const karte = karteVon(panelBauen(abruf, { sprache: "en" }));
    const sammeln = (knoten) => {
      ["aria-label", "title"].forEach((merkmal) => knoten.getAttribute(merkmal) && texte.push(knoten.getAttribute(merkmal)));
      if (!knoten.children.length) texte.push(String(knoten.textContent || "").trim());
      knoten.children.forEach(sammeln);
    };
    sammeln(karte);
    if (abruf.profil === "schongang") {
      erwarten(wert(karte, "Profile") === "Gentle, 60 days", `Profil lautet ${wert(karte, "Profile")}`);
      erwarten(wert(karte, "Counted since 11/12/2026") === "51,100 requests", `Zähler: ${JSON.stringify(zeilen(karte))}`);
      erwarten(wert(karte, "Restart notice expected on") === "01/11/2027", "Datum nicht englisch");
      erwarten(zellen(karte).includes("0.3"), "Dezimalzeichen nicht englisch");
    }
  });
  const reste = texte.filter((text) => englisch[text] && englisch[text] !== text);
  erwarten(!reste.length, `auf Englisch noch deutsch: ${JSON.stringify(reste)}`);
  erwarten(texte.includes("Open notice") && texte.includes("Change"), "die Wege fehlen auf Englisch");
  faelle.push("Englisch: Texte, Zahlen und Datum der Anlage");
}

// --- Sparbestand: Häkchen je Funktion, Rechnung vom Server, Übernehmen ----------
const warten = async () => {
  for (let i = 0; i < 20; i += 1) await Promise.resolve();
};
const R = (aus, anfragen, abstand, tage, abgeschaltet) => ({
  aus,
  schongang: { anfragen_je_durchlauf: anfragen, abstand_s: abstand, laufzeit_tage: 60 },
  standard: { anfragen_je_durchlauf: anfragen + 27, tage_bis_hinweis: tage },
  abgeschaltet,
});
function sparServer(antworten = {}) {
  const gerufen = [];
  const callWS = async (nachricht) => {
    if (!nachricht.type.startsWith("heatnexus/sparbestand")) return {};
    gerufen.push(nachricht);
    if (nachricht.type === "heatnexus/sparbestand/uebernehmen") return { aus: nachricht.aus, neuladen: nachricht.aus.length > 0 };
    if (antworten.fehler) throw new Error("kaputt");
    const aus = nachricht.aus || [];
    const wahl = aus.includes("thermostat") ? R(["thermostat", "automatik"], 35.8, 1392, 10.5, 41) : aus.length ? R(aus, 40.1, 1560, 7.2, 12) : R([], 44.3, 1722, 5.9, 0);
    return { funktionen: ["thermostat", "automatik", "befund", "brennstoff"], angebot: true, gespeichert: null, heute: R([], 44.3, 1722, 5.9, 0), wahl };
  };
  return { gerufen, callWS };
}
const sparLage = (sparbestand) => lage({ geraet: "geraet-1", sparbestand: { angebot: true, aus: [], gespeichert: null, ...sparbestand } });
const haken = (karte) => Object.fromEntries(karte.querySelector(".ab-spar").querySelectorAll("input").map((e) => [e.dataset.funktion, e]));
const sparZellen = (karte) => karte.querySelector(".ab-spar-tabelle").querySelectorAll("td").map((zelle) => zelle.textContent);

{
  const server = sparServer();
  const element = panelBauen(sparLage(), { callWS: server.callWS });
  await warten();
  const karte = karteVon(element);
  const abschnitt = karte.querySelector(".ab-spar");
  erwarten(abschnitt && abschnitt.querySelector("h3").textContent === "Sparbestand", "kein Abschnitt „Sparbestand“ am Touch 2.x");
  const alle = haken(karte);
  erwarten(Object.keys(alle).join() === "thermostat,automatik,befund,brennstoff", `Häkchen: ${Object.keys(alle)}`);
  erwarten(Object.values(alle).every((e) => e.checked && !e.disabled), "ab Werk sind nicht alle Funktionen an");
  erwarten(server.gerufen[0].type === "heatnexus/sparbestand" && server.gerufen[0].geraet === "geraet-1", `Anfrage: ${JSON.stringify(server.gerufen)}`);
  erwarten(JSON.stringify(sparZellen(karte).slice(0, 3)) === JSON.stringify(["Abfragen je Durchlauf im Schongang", "44", "44"]), `Rechnung: ${sparZellen(karte)}`);
  const taste = abschnitt.querySelector(".dialog-taste");
  erwarten(taste && !taste.disabled, "ohne gespeicherte Wahl lässt sich nichts übernehmen");
  faelle.push("Sparbestand: Abschnitt am Touch 2.x, alle Häkchen an, Rechnung vom Server");

  alle.thermostat.checked = false;
  alle.thermostat.ausloesen("change");
  await Promise.resolve();
  erwarten(JSON.stringify(server.gerufen.at(-1).aus) === JSON.stringify(["thermostat"]), `Wahl gesendet: ${JSON.stringify(server.gerufen.at(-1))}`);
  erwarten(sparZellen(karteVon(element))[2] === "…", "während der Rechnung steht die alte Zahl");
  await warten();
  const neu = haken(karteVon(element));
  erwarten(!neu.automatik.checked && neu.automatik.disabled, "die Automatik bleibt ohne Thermostat wählbar");
  erwarten(karteVon(element).querySelector(".ab-spar-grund").textContent === "braucht den Thermostat", "der Grund an der Automatik fehlt");
  const zellen = sparZellen(karteVon(element));
  erwarten(zellen[2] === "36" && zellen[5] === "23\u202fmin" && zellen.at(-1) === "41" && zellen.at(-2) === "0", `Rechnung mit Wahl: ${zellen}`);
  erwarten(zellen[10] === "5,9" && zellen[11] === "11", `Tage bis zum Hinweis: ${zellen.slice(9, 12)}`);
  faelle.push("Sparbestand: Rechnung folgt jedem Häkchen, Automatik fällt mit dem Thermostat");

  karteVon(element).querySelector(".ab-spar").querySelector(".dialog-taste").ausloesen("click");
  await warten();
  const uebernommen = server.gerufen.find((n) => n.type === "heatnexus/sparbestand/uebernehmen");
  erwarten(uebernommen && JSON.stringify(uebernommen.aus) === JSON.stringify(["thermostat"]) && uebernommen.geraet === "geraet-1", `Übernehmen: ${JSON.stringify(uebernommen)}`);
  const fuss = karteVon(element).querySelector(".ab-spar-fuss");
  erwarten(fuss.querySelector(".ab-spar-meldung").textContent.includes("lädt die Integration gleich neu"), "der Hinweis aufs Neuladen fehlt");
  erwarten(fuss.querySelector(".dialog-taste").disabled, "nach dem Übernehmen bleibt die Taste offen");
  faelle.push("Sparbestand: Übernehmen sendet die Wahl und nennt das Neuladen");

  const gerechnet = server.gerufen.length;
  const rechnung = () => karteVon(element).querySelector(".ab-spar").querySelectorAll("p").map((p) => p.textContent);
  erwarten(rechnung().includes("Wird übernommen …"), `während des Neuladens: ${rechnung()}`);
  erwarten(!rechnung().includes("Die Wirkung ließ sich nicht berechnen."), "während des Neuladens steht ein Fehler");
  erwarten(server.gerufen.length === gerechnet, "während des Neuladens fragt das Panel den Eintrag");
  const daten = JSON.parse(JSON.stringify(grund));
  daten.anlagen[0].wartung.abruf = sparLage({ aus: ["thermostat", "automatik"], gespeichert: ["thermostat", "automatik"] });
  element.panel = { config: { daten } };
  element._gebaut = false;
  element._zeichnen();
  await warten();
  erwarten(server.gerufen.length > gerechnet && sparZellen(karteVon(element)).length, "mit der neuen Lage rechnet das Panel nicht");
  faelle.push("Sparbestand: nach dem Übernehmen „Wird übernommen …“ bis zur neuen Lage");
}

{
  const server = sparServer();
  const element = panelBauen(sparLage({ aus: ["befund"], gespeichert: ["befund"] }), { admin: false, callWS: server.callWS });
  await warten();
  const karte = karteVon(element);
  const alle = haken(karte);
  erwarten(Object.values(alle).every((e) => e.disabled) && !alle.befund.checked, "ohne Administrator lassen sich Häkchen setzen");
  erwarten(!karte.querySelector(".ab-spar").querySelector(".dialog-taste"), "ohne Administrator eine Taste „Übernehmen“");
  erwarten(karte.querySelector(".ab-spar").textContent.includes("Ändern können nur Administratoren."), "der Satz für Nicht-Administratoren fehlt");
  erwarten(server.gerufen.every((n) => n.type === "heatnexus/sparbestand"), "ohne Administrator ein Schreibbefehl");
  faelle.push("Sparbestand: ohne Administrator nur ansehen");
}

{
  const server = sparServer();
  const karte = karteVon(panelBauen(sparLage({ angebot: false, aus: ["befund"], gespeichert: ["befund"] }), { callWS: server.callWS }));
  const alle = haken(karte);
  erwarten(!alle.befund.disabled && alle.thermostat.disabled && alle.brennstoff.disabled, "ohne Angebot lässt sich neu abwählen");
  erwarten(karte.querySelector(".ab-spar").textContent.includes("nur am InfoWIN Touch mit Software 2.x"), "ohne Angebot fehlt der Grund");
  erwarten(!karteVon(panelBauen(sparLage({ angebot: false }), { callWS: server.callWS })).querySelector(".ab-spar"), "ohne Angebot und ohne Wahl ein Abschnitt");
  faelle.push("Sparbestand: ohne Angebot nur wieder anwählen, sonst kein Abschnitt");
}

{
  const element = panelBauen(sparLage({ aus: ["befund"], gespeichert: ["befund"] }), { reiter: "befund", callWS: sparServer().callWS });
  const text = element.shadowRoot.textContent;
  erwarten(text.includes("Die Auswertung ist im Sparbestand abgewählt."), `Reiter Auswertung: ${text.slice(0, 200)}`);
  faelle.push("Sparbestand: Auswertung abgewählt, der Reiter nennt den Weg zurück");
}

{
  const element = panelBauen(sparLage(), { sprache: "en", callWS: sparServer().callWS });
  await warten();
  const abschnitt = karteVon(element).querySelector(".ab-spar");
  erwarten(abschnitt.querySelector("h3").textContent === "Reduced set", `Überschrift: ${abschnitt.querySelector("h3").textContent}`);
  erwarten(abschnitt.querySelector(".dialog-taste").textContent === "Apply", "Übernehmen nicht englisch");
  faelle.push("Sparbestand: Englisch");
}

console.log(JSON.stringify({ faelle }));
