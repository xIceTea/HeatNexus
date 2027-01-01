/**
 * Karte „Erster Start“, Punkte für neue Einstellungen und Updates, Zeile „HeatNexus“.
 *
 * Aufruf: `node neues.mjs <panel.js>`. Der Server ist eine Attrappe; Zeitgeber laufen auf Zuruf.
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

const feld = (kennung, bereich, art, name, wert, mehr = {}) => ({ kennung, bereich, art, name, wert, auswahl: null, grenzen: null, stand: null, neu: false, ...mehr });
const profil = (wert, name, tage) => ({ wert, name, messwerte: "15 min", betriebswerte: "59 min", einstellwerte: "7 h", tage });

function steuerung(name, adresse, { touch = true, zustand = "verbunden" } = {}) {
  // Wie der Server: „Individuell“ steht an jeder Steuerung, seine Minuten in eigenen Feldern.
  const eigenes = { wert: "individuell", name: "Individuell", messwerte: null, betriebswerte: null, einstellwerte: null, tage: null };
  const profile = touch
    ? [profil("automatisch", "Automatisch", "60"), profil("standard", "Standard", "< 1"), ...["7", "14", "30", "60", "120"].map((tage) => profil(`schongang_${tage}`, `Schongang, ${tage} Tage${tage === "60" ? " (empfohlen)" : ""}`, tage)), eigenes]
    : [profil("automatisch", "Automatisch", null), profil("standard", "Standard", null), profil("schongang", "Schongang", null), eigenes];
  return {
    name, adresse, port: 80, zugang: "Service", modell: "", software: null, zustand,
    kurz: { verbindung: adresse, abruf: "", werte: "", erweitert: 0 },
    felder: [
      feld("abruf", "abruf", "auswahl", "Profil", "automatisch", { auswahl: profile, stand: { wirksam: "schongang_60", automatisch: touch ? "schongang_60" : "standard" } }),
      feld("umfang", "werte", "auswahl", "Umfang der Werte", "alltag", {
        auswahl: [["alltag", "Für den Alltag"], ["fachparameter", "Auch Fachparameter"], ["herstellerparameter", "Auch Herstellerparameter"]].map(([wert, titel]) => ({ wert, name: titel })),
        stand: { alltag: 59, fachparameter: 51, herstellerparameter: null },
      }),
      ...[["messwerte", 2], ["betriebswerte", 10], ["einstellwerte", 30]].map(([name, minuten]) => feld(`abruf_${name}`, "abruf", "zahl", name, minuten, { nur_bei: { abruf: "individuell" } })),
    ],
  };
}

function antwort({ vorschlaege = [], start = null, nie = false, neu = [], update = null, steuerungen = [steuerung("Haus 1", "192.0.2.10")] } = {}) {
  return {
    eintraege: [
      {
        entry_id: "e1", titel: "Heizung", kurz: { oberflaeche: "", erweitert: 0 }, erster_start: start, vorschlaege, steuerungen,
        alle: [
          feld("hilfe", "oberflaeche", "schalter", "Erklärungen anzeigen", true, { neu: neu.includes("hilfe") }),
          feld("marken", "erweitert", "schalter", "Labels", false, { neu: neu.includes("marken") }),
        ],
      },
    ],
    nie_geoeffnet: nie, fassung: "1.18.0", update,
  };
}

async function panel(stand, { admin = true, speichern = () => ({ folge: "sofort", anzahl: 0 }), zustaende = {} } = {}) {
  const element = new klasse();
  const s = { element, stand, zeit: [], abstand: [], gerufen: [], gemeldet: [] };
  element._zeitgeber = (ruf, ms) => {
    if (ruf.toString().includes("_neuesHolen")) s.abstand.push(ms);
    return s.zeit.push(ruf);
  };
  element._zeitgeberLoesen = (kennung) => kennung && (s.zeit[kennung - 1] = null);
  element.addEventListener("hass-notification", (ereignis) => s.gemeldet.push(ereignis.detail.message));
  element.addEventListener("hass-more-info", (ereignis) => (s.fenster = ereignis.detail.entityId));
  element._datenHolen = async () => s.gerufen.push({ type: "daten" });
  element._reiter = "uebersicht";
  element._uebersicht = () => [];
  element._daten = { anlagen: [{ id: "a", name: "Haus 1" }] };
  element._hass = {
    user: { is_admin: admin }, states: zustaende,
    callWS: async (nachricht) => {
      s.gerufen.push(JSON.parse(JSON.stringify(nachricht)));
      if (nachricht.type === "heatnexus/einstellungen" && s.stoerung) throw new Error("weg");
      if (nachricht.type === "heatnexus/einstellungen") return JSON.parse(JSON.stringify(s.stand));
      if (nachricht.type === "heatnexus/einstellungen/speichern") return speichern(nachricht);
      return {};
    },
  };
  const baum = element.shadowRoot;
  Object.assign(s, {
    baum,
    karte: () => baum.querySelector(".erster-start"),
    taste: (text) => baum.querySelectorAll("button").find((k) => k.textContent === text),
    menue: () => baum.querySelector('[aria-haspopup="menu"]'),
    eintrag: () => baum.querySelectorAll('[role="menuitem"]').at(-1),
    punkt: (knoten) => knoten.querySelectorAll(".neu-punkt").find((k) => !k.hidden) || null,
    vom: (art) => s.gerufen.filter((n) => n.type === `heatnexus/einstellungen/${art}`),
    ablaufen: async () => {
      s.zeit.splice(0).forEach((ruf) => ruf && ruf());
      await abwarten();
    },
    druecken: async (knoten) => {
      knoten.ausloesen("click");
      await abwarten();
    },
  });
  element._zeichnen();
  await element._neuesHolen();
  await abwarten();
  return s;
}

// --- Karte: wann sie steht -----------------------------------------------------------
{
  pruefen(!(await panel(antwort())).karte(), "Karte: ein bestehender Eintrag sieht sie nicht", null);
  const gast = await panel(antwort({ start: "offen", nie: true }), { admin: false });
  pruefen(!gast.karte() && !gast.gerufen.length && !gast.punkt(gast.menue()), "Rechte: ohne Administrator keine Karte, kein Punkt, kein Abruf", gast.gerufen);
  const s = await panel(antwort({ start: "wartet", nie: true }));
  pruefen(!s.karte(), "Karte: während des Einlesens steht sie nicht da", null);
  s.stand = antwort({ start: "offen", nie: true });
  await s.ablaufen();
  pruefen(Boolean(s.karte()), "Karte: nach dem Einlesen erscheint sie von selbst", null);
  s.element._reiter = "wartung";
  s.element._wartung = () => [];
  s.element._gebaut = false;
  s.element._zeichnen();
  pruefen(!s.karte(), "Karte: steht nur in der Übersicht", null);
}

// --- Zeile zum ersten Einlesen -----------------------------------------------------------
{
  const zeile = (s) => s.baum.querySelector(".erster-start-laedt");
  const s = await panel(antwort({ start: "liest_ein" }));
  pruefen(zeile(s) && zeile(s).textContent.startsWith("HeatNexus liest die Anlage ein.") && !s.karte(), "Einlesen: die Übersicht sagt es", null);
  const anlage = { liest_ein: true, stoerungen: [] };
  pruefen(s.element._stoerungsstufe(anlage) === "liest", "Einlesen: noch kein „Anlage in Ordnung“", null);
  pruefen(s.element._stoerungsstufe({ stoerungen: [] }) === "ok", "Einlesen: eine fertige Anlage bleibt in Ordnung", null);
  s.stand.eintraege[0].einlesen = { n: 2, gesamt: 5 };
  await s.ablaufen();
  pruefen(zeile(s).textContent.endsWith("Gerät 2 von 5"), "Einlesen: nennt das Gerät, das gerade gelesen wird", zeile(s).textContent);
  pruefen(Boolean(zeile(s)) && s.abstand.every((ms) => ms === 10000), "Einlesen: fragt im vorhandenen Abstand nach", s.abstand);
  s.gerufen.length = 0;
  s.stand = antwort({ start: "offen" });
  await s.ablaufen();
  pruefen(!zeile(s) && Boolean(s.karte()), "Einlesen: danach steht die Karte da", null);
  await s.element._neuesHolen();
  await abwarten();
  const auswertung = s.gerufen.filter((n) => n.type === "heatnexus/befund").length;
  pruefen(auswertung === 1, "Einlesen: danach lädt die Auswertung einmal neu", s.gerufen);
  for (const start of ["wartet", null]) {
    const ende = await panel(antwort({ start: "liest_ein" }));
    ende.gerufen.length = 0;
    ende.stand = antwort({ start });
    await ende.ablaufen();
    pruefen(!zeile(ende) && ende.gerufen.some((n) => n.type === "daten"), `Einlesen: endet auch ohne Karte (${start})`, ende.gerufen);
  }
  pruefen(!zeile(await panel(antwort({ start: "wartet" }))), "Einlesen: beim Abgleich keine Zeile", null);
  pruefen(!zeile(await panel(antwort({ start: "liest_ein" }), { admin: false })), "Einlesen: ohne Administrator keine Zeile", null);
}

// --- Nachfragen ------------------------------------------------------------------------
{
  const s = await panel(antwort({ start: "wartet" }));
  for (let i = 0; i < 20; i++) await s.ablaufen();
  pruefen(s.abstand[0] === 10000 && s.abstand.at(-1) === 60000, "Nachfragen: wird nach drei Minuten seltener", s.abstand);
  s.stoerung = true;
  await s.ablaufen();
  s.stoerung = false;
  s.stand = antwort({ start: "offen" });
  await s.ablaufen();
  pruefen(Boolean(s.karte()), "Nachfragen: ein Fehler beendet es nicht", null);
  const danach = s.abstand.length;
  await s.ablaufen();
  pruefen(s.abstand.length === danach, "Nachfragen: endet mit der Karte", s.abstand.length);
}
{
  const s = await panel(antwort({ start: "wartet" }));
  s.element.disconnectedCallback();
  s.zeit.length = 0;
  s.stand = antwort({ start: "offen" });
  s.element.connectedCallback();
  await abwarten();
  pruefen(Boolean(s.karte()), "Nachfragen: geht nach dem Wiedereinhängen weiter", null);
}
{
  const s = await panel(antwort({ start: "wartet" }));
  await s.druecken(s.eintrag());
  s.gerufen.length = 0;
  s.stand = antwort({ start: "offen" });
  await s.ablaufen();
  pruefen(s.gerufen.some((n) => n.type === "daten"), "Nachfragen: holt die Anlagendaten auch bei offenen Einstellungen", s.gerufen);
}

// --- Karte: Fragen -------------------------------------------------------------------
{
  const s = await panel(antwort({ start: "offen", nie: true }));
  const [umfang, abruf] = s.karte().querySelectorAll('[role="radiogroup"]');
  const namen = (gruppe) => gruppe.children.map((k) => k.querySelector("b").textContent);
  pruefen(namen(umfang)[0] === "Für den Alltag (empfohlen)" && namen(umfang).length === 3, "Karte: fragt nach dem Umfang", namen(umfang));
  pruefen(namen(abruf).join("|") === "Schongang, 60 Tage (empfohlen)|Schongang, 30 Tage|Schongang, 7 Tage|Standard", "Karte: fragt am Touch nach dem Abruf, auch nach dem Standard", namen(abruf));
  pruefen(abruf.children[0].getAttribute("aria-checked") === "true", "Karte: die Empfehlung ist gewählt", null);
  const warnung = () => abruf.querySelectorAll(".es-warnung").find((k) => !k.hidden);
  const vorher = warnung();
  await s.druecken(abruf.children[3]);
  pruefen(!vorher && Boolean(warnung()), "Karte: der Standard warnt am Touch, sobald er gewählt ist", null);
  const plus = await panel(antwort({ start: "offen", steuerungen: [steuerung("Haus 1", "192.0.2.10", { touch: false })] }));
  const amPlus = namen(plus.karte().querySelectorAll('[role="radiogroup"]')[1]);
  pruefen(amPlus.join("|") === "Standard (empfohlen)|Schongang", "Karte: ohne Touch Standard oder Schongang", amPlus);
  for (const touch of [true, false]) {
    const eigen = steuerung("Haus 1", "192.0.2.10", { touch });
    eigen.felder[0].wert = "individuell";
    const e = await panel(antwort({ start: "offen", steuerungen: [eigen] }));
    const gewaehlt = e.karte().querySelectorAll('[role="radiogroup"]')[1].children.find((k) => k.getAttribute("aria-checked") === "true");
    pruefen(gewaehlt.textContent.includes("Individuell") && gewaehlt.textContent.includes("30\u202fmin"), `Karte: gespeicherte eigene Minuten bleiben zu sehen (${touch ? "Touch" : "ohne Touch"})`, gewaehlt.textContent);
  }
  const fest = steuerung("Haus 1", "192.0.2.10");
  fest.felder[0].wert = "schongang_60";
  fest.felder[1].stand.herstellerparameter = 1;
  const f = await panel(antwort({ start: "offen", steuerungen: [fest] }));
  const [werte, feste] = f.karte().querySelectorAll('[role="radiogroup"]');
  pruefen(namen(feste).join("|") === namen(abruf).join("|") && feste.children[0].getAttribute("aria-checked") === "true", "Karte: ein fest gewähltes Profil steht nur einmal da", namen(feste));
  pruefen(werte.children[2].textContent.endsWith("1 Wert mehr"), "Karte: ein einzelner Wert steht in der Einzahl", werte.children[2].textContent);
  const drei = await panel(antwort({ start: "offen", steuerungen: [1, 2, 3].map((n) => steuerung(`Haus ${n}`, `192.0.2.1${n}`)) }));
  const klappen = drei.karte().querySelectorAll("details");
  pruefen(klappen.length === 3 && klappen.every((k) => !k.open) && klappen[1].querySelector(".es-unter").textContent.startsWith("Für den Alltag (empfohlen) · Schongang, 60 Tage"), "Karte: ab drei Steuerungen zugeklappt mit der Wahl im Kopf", klappen.map((k) => k.textContent));
}

// --- „Übernehmen“ und „Später“ ----------------------------------------------------
{
  const s = await panel(antwort({ start: "offen", nie: true }));
  await s.druecken(s.taste("Übernehmen"));
  const [gesendet] = s.vom("speichern");
  pruefen(JSON.stringify(gesendet.steuerungen) === "{}" && gesendet.erster_start_erledigt === true, "Übernehmen: ohne Änderung speichert es keine Einstellung", gesendet);
  pruefen(!s.karte() && !s.gemeldet.length, "Übernehmen: die Karte ist weg, ohne Meldung", s.gemeldet);
  pruefen(s.vom("gesehen").length === 1 && !s.punkt(s.menue()), "Übernehmen: gilt als gesehen", s.gerufen);
}
{
  const s = await panel(antwort({ start: "offen", nie: true }), { speichern: () => ({ folge: "liest_neu_ein", anzahl: 0 }) });
  const [umfang, abruf] = s.karte().querySelectorAll('[role="radiogroup"]');
  await s.druecken(umfang.children[1]);
  await s.druecken(abruf.children[1]);
  await s.druecken(s.taste("Übernehmen"));
  pruefen(JSON.stringify(s.vom("speichern")[0].steuerungen) === '{"192.0.2.10":{"umfang":"fachparameter","abruf":"schongang_30"}}', "Übernehmen: schickt nur geänderte Antworten", s.vom("speichern"));
  pruefen(s.gemeldet.join() === "Gespeichert. HeatNexus liest die Anlage neu ein.", "Übernehmen: nennt die Folge", s.gemeldet);
  s.stand = antwort();
  s.gerufen.length = 0;
  await s.ablaufen();
  pruefen(s.gerufen.some((n) => n.type === "daten"), "Übernehmen: holt nach dem Neuladen die Anlagendaten", s.gerufen);
}
{
  const s = await panel(antwort({ start: "offen", nie: true }));
  await s.druecken(s.karte().querySelectorAll('[role="radiogroup"]')[0].children[1]);
  await s.druecken(s.taste("Später"));
  pruefen(JSON.stringify(s.vom("speichern")[0].steuerungen) === "{}" && !s.karte(), "Später: speichert keine Antwort und schließt die Karte", s.vom("speichern"));
  pruefen(!s.vom("gesehen").length && Boolean(s.punkt(s.menue())), "Später: der gelbe Punkt bleibt", s.gerufen);
}
{
  const s = await panel(antwort({ start: "offen" }), { speichern: () => Promise.reject(new Error("weg")) });
  await s.druecken(s.taste("Übernehmen"));
  pruefen(Boolean(s.karte()) && !s.taste("Übernehmen").disabled && s.gemeldet.length === 1, "Fehler: die Karte bleibt und meldet ihn", s.gemeldet);
}

// --- Gelber Punkt --------------------------------------------------------------------
{
  const s = await panel(antwort());
  pruefen(!s.punkt(s.menue()) && s.menue().getAttribute("aria-label") === "Werkzeuge" && !s.punkt(s.eintrag()), "Punkt: ohne Neues keiner", null);
}
{
  const s = await panel(antwort({ nie: true }));
  pruefen(Boolean(s.punkt(s.menue())) && s.menue().getAttribute("aria-label") === "Werkzeuge, neue Einstellungen", "Punkt: nach dem Update an der Taste, auch im aria-label", s.menue().getAttribute("aria-label"));
  pruefen(Boolean(s.punkt(s.eintrag())) && s.eintrag().getAttribute("aria-label") === "Einstellungen, neu", "Punkt: nach dem Update am Menüeintrag", null);
  await s.druecken(s.eintrag());
  pruefen(!s.baum.querySelector(".neu-wort") && !s.punkt(s.baum.querySelector(".es-koerper")), "Punkt: Vorhandenes trägt kein „Neu“", null);
  pruefen(s.vom("gesehen").length === 1, "Punkt: das Öffnen der Seite wird gemerkt", s.gerufen);
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(!s.punkt(s.menue()) && !s.punkt(s.eintrag()), "Punkt: danach ist er weg", null);
}
{
  const s = await panel(antwort({ neu: ["hilfe", "marken"] }));
  pruefen(Boolean(s.punkt(s.menue())), "Neue Einstellung: löst den Punkt aus", null);
  await s.druecken(s.eintrag());
  const zeile = (name) => s.baum.querySelectorAll(".es-listenzeile").find((k) => k.textContent.startsWith(name));
  pruefen(Boolean(s.punkt(zeile("Oberfläche"))) && !s.punkt(zeile("Werte")), "Neue Einstellung: der Punkt steht am Bereich", null);
  pruefen(!s.vom("gesehen").length, "Neue Einstellung: die Liste allein gilt nicht als gesehen", s.gerufen);
  await s.druecken(zeile("Oberfläche"));
  const worte = s.baum.querySelectorAll(".neu-wort");
  pruefen(worte.length === 1 && worte[0].textContent === "Neu" && worte[0].parentElement.textContent.includes("Erklärungen anzeigen"), "Neue Einstellung: trägt das Wort „Neu“", worte.length);
  pruefen(JSON.stringify(s.vom("gesehen").map((n) => n.kennungen)) === '[["hilfe"]]', "Neue Einstellung: gesehen, sobald sie zu sehen war", s.vom("gesehen"));
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(!s.punkt(zeile("Oberfläche")) && Boolean(s.punkt(zeile("Erweitert"))), "Neue Einstellung: der andere Bereich behält seinen Punkt", null);
}

// --- Mehrere Steuerungen: eine Zeile je Steuerung, ihre Bereiche eine Ebene tiefer -------
{
  const zwei = [steuerung("Haus 1", "192.0.2.10"), steuerung("Haus 2", "192.0.2.11")];
  zwei[1].felder.push(feld("modulpumpe", "werte", "schalter", "Modulpumpe", false, { neu: true }));
  const s = await panel(antwort({ steuerungen: zwei }));
  await s.druecken(s.eintrag());
  const zeile = (name) => s.baum.querySelectorAll(".es-listenzeile").find((k) => k.textContent.startsWith(name));
  pruefen(!s.punkt(zeile("Haus 1")) && Boolean(s.punkt(zeile("Haus 2"))), "Mehrere Steuerungen: der Punkt steht an der betroffenen", null);
  await s.druecken(zeile("Haus 2"));
  pruefen(Boolean(s.punkt(zeile("Werte"))) && !s.punkt(zeile("Abruf")) && !zeile("HeatNexus"), "Mehrere Steuerungen: darunter am Bereich, ohne Zeile „HeatNexus“", null);
  await s.druecken(zeile("Werte"));
  await s.druecken(s.baum.querySelector(".menue-taste"));
  await s.druecken(s.baum.querySelector(".menue-taste"));
  pruefen(!s.punkt(zeile("Haus 2")) && Boolean(zeile("HeatNexus")), "Mehrere Steuerungen: nach dem Ansehen ist der Punkt weg", null);
}

// --- Im Bild heißt: der Browser meldet das Wort als sichtbar ----------------------------
{
  const waechter = [];
  globalThis.IntersectionObserver = class {
    constructor(ruf) {
      this.ruf = ruf;
      this.ziele = [];
      waechter.push(this);
    }
    observe(ziel) {
      this.ziele.push(ziel);
    }
    disconnect() {}
  };
  const s = await panel(antwort({ neu: ["hilfe"] }));
  await s.druecken(s.eintrag());
  await s.druecken(s.baum.querySelectorAll(".es-listenzeile").find((k) => k.textContent.startsWith("Oberfläche")));
  const letzter = waechter.at(-1);
  letzter.ruf([{ isIntersecting: false, target: letzter.ziele[0] }]);
  pruefen(!s.vom("gesehen").length, "Sichtbar: außerhalb des Bilds zählt nicht", s.vom("gesehen"));
  letzter.ruf([{ isIntersecting: true, target: letzter.ziele[0] }]);
  pruefen(s.vom("gesehen").length === 1 && Boolean(s.baum.querySelector(".neu-wort")), "Sichtbar: gemerkt, das Wort bleibt bis zum Verlassen", s.vom("gesehen"));
  delete globalThis.IntersectionObserver;
}

// --- Version und Update -----------------------------------------------------------------
{
  const s = await panel(antwort());
  await s.druecken(s.eintrag());
  const zeilen = s.baum.querySelectorAll(".es-listenzeile");
  pruefen(zeilen.at(-1).textContent === "HeatNexus1.18.0" && zeilen.at(-1).tagName === "DIV", "Version: letzte Zeile ohne Update-Entität", zeilen.at(-1).textContent);
}
{
  const zustaende = { "update.hn": { entity_id: "update.hn", state: "on", attributes: { installed_version: "1.18.0", latest_version: "v1.19.0" } } };
  const s = await panel(antwort({ update: "update.hn" }), { zustaende });
  pruefen(!s.punkt(s.menue()) && s.punkt(s.eintrag()).classList.contains("update"), "Update: grüner Punkt am Menüeintrag, nicht an den drei Punkten", null);
  pruefen(s.eintrag().getAttribute("aria-label") === "Einstellungen, Update verfügbar", "Update: steht im aria-label", s.eintrag().getAttribute("aria-label"));
  await s.druecken(s.eintrag());
  const zeile = s.baum.querySelectorAll(".es-listenzeile").at(-1);
  pruefen(zeile.textContent.includes("1.19.0 verfügbar") && zeile.textContent.includes("Installiert: 1.18.0"), "Update: die Zeile nennt beide Versionen", zeile.textContent);
  await s.druecken(zeile);
  pruefen(s.fenster === "update.hn", "Update: Antippen öffnet das Fenster von Home Assistant", s.fenster);
  const beide = await panel(antwort({ update: "update.hn", nie: true }), { zustaende });
  pruefen(!beide.punkt(beide.eintrag()).classList.contains("update"), "Update: Gelb geht vor", null);
  zustaende["update.hn"].state = "off";
  beide.stand = antwort({ update: "update.hn" });
  await beide.element._neuesHolen();
  pruefen(!beide.punkt(beide.eintrag()), "Update: ohne neuere Version kein Punkt", null);
}

// --- „Alle als gelesen markieren“ -----------------------------------------------------
{
  const s = await panel(antwort({ neu: ["hilfe", "marken"] }));
  s.element._einstellungenOeffnen();
  await abwarten();
  const taste = () => s.baum.querySelector(".neu-lesetaste");
  pruefen(!taste().hidden, "Gelesen: die Taste steht im Kopf, solange etwas neu ist", null);
  await s.druecken(taste());
  pruefen(taste().hidden && !s.punkt(s.baum), "Gelesen: alle Punkte und die Taste sind weg", null);
  pruefen(s.vom("gesehen").at(-1).kennungen.sort().join() === "hilfe,marken", "Gelesen: der Server merkt sich alle", s.vom("gesehen"));
  const ohne = await panel(antwort());
  ohne.element._einstellungenOeffnen();
  await abwarten();
  pruefen(ohne.baum.querySelector(".neu-lesetaste").hidden, "Gelesen: ohne Neues keine Taste", null);
}

// --- „HeatNexus vervollständigen“ und Spalten --------------------------------------------
{
  const vorschlaege = [
    { punkt: "quellen", eingerichtet: true },
    { punkt: "aussentemperatur", eingerichtet: false },
    { punkt: "brennstoff", eingerichtet: false, anlage: "b" },
  ];
  const seite = async (stand = antwort({ vorschlaege }), vorher = () => {}) => {
    const s = await panel(stand);
    vorher(s.element);
    s.element._einstellungenOeffnen();
    await abwarten();
    s.vorschlag = () => s.baum.querySelector(".vorschlaege");
    s.zeilen = () => s.baum.querySelectorAll(".vorschlag");
    s.knopf = (text) => s.vorschlag().querySelectorAll("button").find((k) => k.textContent === text);
    return s;
  };
  let s = await seite();
  pruefen(s.zeilen().length === 3 && s.vorschlag().querySelector(".es-unter").textContent === "2 Vorschläge", "Vervollständigen: Kopf zählt die offenen Punkte", null);
  pruefen(s.vorschlag().querySelector(".vorschlaege-balken").getAttribute("aria-valuenow") === "1", "Vervollständigen: der Balken zählt Eingerichtetes", null);
  await s.druecken(s.knopf("Einrichten"));
  pruefen(s.element._es.ziel.bereich === "oberflaeche" && !s.vorschlag(), "Vervollständigen: Einrichten öffnet den Bereich", s.element._es.ziel);

  s = await seite();
  await s.druecken(s.knopf("Ignorieren"));
  pruefen(JSON.stringify(s.vom("ignorieren").map(({ entry_id, punkte }) => [entry_id, punkte])) === '[["e1",["aussentemperatur"]]]' && s.zeilen().length === 2, "Vervollständigen: Ignorieren merkt sich der Server", s.vom("ignorieren"));
  await s.druecken(s.knopf("Alle ignorieren"));
  pruefen(!s.vorschlag(), "Vervollständigen: ohne offenen Punkt keine Karte", null);

  s = await seite(antwort({ vorschlaege: vorschlaege.slice(1) }), (element) => (element._daten.anlagen = [{ id: "a", name: "Haus 1" }, { id: "b", name: "Haus 2" }]));
  s.element._zeichnen = () => {};
  await s.element._vorschlagEinrichten(s.element._es.eintraege[0], vorschlaege[2]);
  pruefen(!s.element._es && s.element._reiter === "wartung" && s.element._anlageIndex === 1, "Vervollständigen: die Lieferung führt in die Wartung der Anlage", s.element._reiter);

  s = await seite(antwort({ vorschlaege: [vorschlaege[2]] }), (element) => (element._anordnung = { einstellungen: { reiter_versteckt: ["wartung"] } }));
  pruefen(!s.vorschlag(), "Vervollständigen: ein ausgeblendeter Reiter wird nicht vorgeschlagen", null);

  for (const ansicht of ["liste", "seite"]) {
    s = await seite(antwort(), (element) => (element._anordnung = { einstellungen: { einstellungen_ansicht: ansicht } }));
    const [links, rechts] = s.baum.querySelectorAll(".es-spalte");
    const karten = (teil) => teil.querySelectorAll(".karte").length;
    pruefen(s.baum.querySelector(".es-koerper").classList.contains("breit") && karten(links) > 0 && karten(rechts) > 0, `Spalten: ${ansicht}, beide Spalten sind belegt`, null);
    pruefen(Boolean(rechts.querySelector(".es-fassung")), `Spalten: ${ansicht}, HeatNexus steht zuletzt`, null);
  }
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
