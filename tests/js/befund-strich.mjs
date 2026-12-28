/**
 * Der Strich in den Spuren der Auswertung: Maus, Finger und Pfeiltasten.
 *
 * Aufruf: `node befund-strich.mjs <panel.js>`. Die Attrappe kennt keine Lage auf dem Bildschirm;
 * jede Fläche und jedes Teil bekommt hier ein festes Rechteck.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const element = new klasse();
element._hass = { states: {}, callWS: async () => ({ anlagen: {} }) };

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};

/** Fläche 0…breite, die Teile gleich breit nebeneinander. */
function vermessen(flaeche, teile, breite = 120) {
  flaeche.getBoundingClientRect = () => ({ left: 0, right: breite, width: breite, top: 0, bottom: 12, height: 12 });
  const schritt = breite / teile.length;
  teile.forEach((teil, i) => {
    teil.getBoundingClientRect = () => ({ left: i * schritt, right: (i + 1) * schritt, width: schritt, top: 0, bottom: 12, height: 12 });
  });
}

const strich = (flaeche) => flaeche.querySelector(".befund-strich");
const blase = (flaeche) => flaeche.querySelector(".befund-blase");
const sichtbar = (flaeche) => flaeche.classList.contains("mit-strich");

// Räume am Ziel: Anteile als Segmente.
const raeume = {
  art: "raeume",
  status: "unauffaellig",
  wert: 92,
  einheit: "%",
  angaben: { je_raum: { "sensor.raum": { stunden: 196, unter: 8, am: 60, leicht: 22, ueber: 10 } } },
};
const stelle = { abschnitt: { kennung: "hk" }, b: raeume, anlageId: "a", ort: "" };

{
  const kachel = element._befundKachel(stelle).querySelector(".befund-kachel");
  const flaeche = kachel.querySelector(".zp-spur");
  const stuecke = flaeche.querySelectorAll(".zp-stueck");
  vermessen(flaeche, stuecke);
  pruefen(strich(flaeche) && !sichtbar(flaeche), "Kachel: Strich angelegt, aber verborgen", flaeche.className);
  flaeche.ausloesen("pointermove", { pointerType: "mouse", clientX: 45 });
  pruefen(sichtbar(flaeche) && strich(flaeche).style.left === "45px", "Maus: Strich steht an der Maus", strich(flaeche).style.left);
  pruefen(blase(flaeche).textContent === "60\u202f% am Ziel ±1\u202fK", "Segmente: Blase nennt das Segment unter dem Strich", blase(flaeche).textContent);
  flaeche.ausloesen("pointermove", { pointerType: "mouse", clientX: 500 });
  pruefen(strich(flaeche).style.left === "120px" && blase(flaeche).textContent === "10\u202f% über 2\u202fK darüber", "Maus: Strich bleibt in der Spur", strich(flaeche).style.left);
  flaeche.ausloesen("pointerleave", { pointerType: "mouse" });
  pruefen(!sichtbar(flaeche), "Maus: Verlassen blendet aus", flaeche.className);
  pruefen(kachel.querySelector(".zp-rahmen").getAttribute("aria-hidden") === "true", "Kachel: Spur bleibt für Vorleser verborgen", null);

  // Finger: halten und ziehen; die Fläche hält den Zeiger, die Seite rollt nur senkrecht.
  const gehalten = [];
  flaeche.setPointerCapture = (kennung) => gehalten.push(kennung);
  flaeche.hasPointerCapture = (kennung) => gehalten.includes(kennung);
  flaeche.ausloesen("pointerdown", { pointerType: "touch", pointerId: 7, clientX: 5 });
  pruefen(sichtbar(flaeche) && gehalten[0] === 7 && blase(flaeche).textContent === "8\u202f% unter Ziel", "Finger: Halten zeigt den Strich", blase(flaeche).textContent);
  flaeche.ausloesen("pointermove", { pointerType: "touch", pointerId: 7, clientX: 70 });
  pruefen(blase(flaeche).textContent === "22\u202f% 1–2\u202fK darüber", "Finger: Ziehen bewegt den Strich", blase(flaeche).textContent);
  flaeche.ausloesen("pointerup", { pointerType: "touch", pointerId: 7 });
  pruefen(!sichtbar(flaeche), "Finger: Loslassen blendet aus", flaeche.className);
  // Nach dem Ziehen öffnet derselbe Finger nicht das Fenster.
  let geschluckt = false;
  flaeche.ausloesen("click", { stopPropagation: () => (geschluckt = true) });
  pruefen(geschluckt, "Finger: nach dem Ziehen kein Klick auf die Kachel", null);
  pruefen(flaeche.classList.contains("befund-strichflaeche"), "Finger: Fläche trägt die Klasse für touch-action", flaeche.className);

  // Tastatur: Die Kachel ist der Fokus, die Pfeile bewegen den Strich.
  let verhindert = false;
  kachel.ausloesen("keydown", { key: "ArrowRight", preventDefault: () => (verhindert = true) });
  pruefen(sichtbar(flaeche) && verhindert && blase(flaeche).textContent === "8\u202f% unter Ziel", "Tastatur: erster Pfeil nach rechts zeigt das erste Teil", blase(flaeche).textContent);
  kachel.ausloesen("keydown", { key: "ArrowRight" });
  pruefen(blase(flaeche).textContent === "60\u202f% am Ziel ±1\u202fK" && strich(flaeche).style.left === "45px", "Tastatur: Pfeil setzt den Strich auf die Mitte des nächsten Teils", strich(flaeche).style.left);
  kachel.ausloesen("keydown", { key: "End" });
  pruefen(blase(flaeche).textContent === "10\u202f% über 2\u202fK darüber", "Tastatur: Ende springt ans letzte Teil", blase(flaeche).textContent);
  kachel.ausloesen("blur");
  pruefen(!sichtbar(flaeche), "Tastatur: Fokus weg blendet aus", flaeche.className);
}

// Fenster: Zeitspur mit Datum und Wert, die Spur selbst ist fokussierbar.
{
  const vorlauf = {
    art: "vorlauf",
    status: "unauffaellig",
    wert: 3.5,
    einheit: "%",
    angaben: { je_tag: [["2026-10-01", 1], ["2026-10-02", 0], ["2026-10-03", 2]] },
  };
  const huelle = document.createElement("div");
  huelle.append(...element._befundDetail({ abschnitt: { kennung: "hk" }, b: vorlauf, anlageId: "a", ort: "" }));
  const flaeche = huelle.querySelector(".befund-spur").querySelector(".zp-spur");
  const stuecke = flaeche.querySelectorAll(".zp-stueck");
  vermessen(flaeche, stuecke, 300);
  pruefen(flaeche.getAttribute("tabindex") === "0" && flaeche.getAttribute("role") === "slider", "Fenster: Spur ist fokussierbar", [flaeche.getAttribute("tabindex"), flaeche.getAttribute("role")]);
  pruefen(flaeche.getAttribute("aria-label") === "Vorlauf unter Soll", "Fenster: Spur trägt den Namen des Kennwerts", flaeche.getAttribute("aria-label"));
  pruefen(stuecke.every((s) => !s.title), "Fenster: kein verzögerter Titel am Stück", stuecke.map((s) => s.title));
  flaeche.ausloesen("pointermove", { pointerType: "mouse", clientX: 150 });
  pruefen(blase(flaeche).textContent === "02.10.: 0\u202fh unter Soll", "Zeitspur: Blase nennt Datum und Wert", blase(flaeche).textContent);
  flaeche.ausloesen("keydown", { key: "ArrowLeft" });
  pruefen(blase(flaeche).textContent === "01.10.: 1\u202fh unter Soll" && flaeche.getAttribute("aria-valuetext") === "01.10.: 1\u202fh unter Soll", "Fenster: Pfeil nach links ab der Maus, Wert für Vorleser", flaeche.getAttribute("aria-valuetext"));
  flaeche.ausloesen("keydown", { key: "Escape" });
  pruefen(!sichtbar(flaeche), "Fenster: Escape blendet aus", flaeche.className);
}

// Bild im Fenster: Tagesbalken, jeder Tag ein Teil.
{
  const tage = Array.from({ length: 20 }, (_, i) => [`2026-11-${String(i + 1).padStart(2, "0")}`, 60 + i]);
  const abgas = { art: "abgas", angaben: { je_tag: tage, bezug_k: 60 } };
  const feld = element._befundBildBenannt(abgas);
  const flaeche = feld.querySelector(".befund-strichflaeche");
  const teile = flaeche.querySelector("svg").children.filter((kind) => kind.tagName === "G");
  vermessen(flaeche, teile, 200);
  flaeche.ausloesen("pointermove", { pointerType: "mouse", clientX: 55 });
  pruefen(sichtbar(flaeche) && blase(flaeche).textContent === "06.11.: Abgas 65\u202fK wärmer als das Kesselwasser", "Tagesbalken: Blase nennt den Tag unter dem Strich", blase(flaeche).textContent);
  pruefen(teile[5].classList.contains("gewaehlt") && !teile[4].classList.contains("gewaehlt"), "Tagesbalken: der Tag unter dem Strich ist hervorgehoben", null);
  pruefen(flaeche.getAttribute("role") === "slider" && flaeche.getAttribute("aria-label") === "Abgastemperatur", "Tagesbalken: fokussierbar mit Beschriftung", flaeche.getAttribute("aria-label"));
}

// Punktspur: der Punkt, dessen Mitte dem Strich am nächsten liegt.
{
  const naechte = [["2026-10-04", 0.3], ["2026-10-05", -0.8], ["2026-10-06", 1.2]];
  const feld = element._bildPunkte(naechte);
  const flaeche = feld.querySelector(".befund-strichflaeche");
  const punkte = flaeche.querySelector("svg").children.filter((kind) => kind.tagName === "G");
  flaeche.getBoundingClientRect = () => ({ left: 0, right: 300, width: 300, top: 0, bottom: 60, height: 60 });
  punkte.forEach((punkt, i) => {
    punkt.getBoundingClientRect = () => ({ left: 40 + i * 100, right: 50 + i * 100, width: 10, top: 0, bottom: 10, height: 10 });
  });
  flaeche.ausloesen("pointermove", { pointerType: "mouse", clientX: 120 });
  pruefen(blase(flaeche).textContent === "05.10.: −0,8\u202fK", "Punktspur: nächster Punkt zum Strich", blase(flaeche).textContent);
}

// Räume je Raum: jeder Balken eine eigene Spur, der Strich bleibt in seiner Zeile.
{
  const feld = element._bildRaeume({
    "sensor.a": { stunden: 10, unter: 50, am: 50, leicht: 0, ueber: 0 },
    "sensor.b": { stunden: 10, unter: 0, am: 20, leicht: 0, ueber: 80 },
  });
  const flaechen = feld.querySelectorAll(".befund-strichflaeche");
  pruefen(flaechen.length === 2, "Räume: jeder Balken hat seine Spur", flaechen.length);
  const teile = flaechen[1].querySelectorAll(".befund-stapel")[0].children;
  vermessen(flaechen[1], teile, 100);
  flaechen[1].ausloesen("pointermove", { pointerType: "mouse", clientX: 80 });
  pruefen(blase(flaechen[1]).textContent.endsWith("über 2\u202fK darüber") && !sichtbar(flaechen[0]), "Räume: Strich nur im überfahrenen Balken", blase(flaechen[1]).textContent);
}

// Die Anteile stehen im Fenster in den Balken, die Spur der Kachel bleibt ohne Schrift.
{
  const anteile = (wurzel) => wurzel.querySelectorAll(".befund-anteil").map((el) => el.textContent);
  const kachel = element._befundKachel(stelle).querySelector(".befund-kachel");
  pruefen(!anteile(kachel).length && !kachel.querySelector(".beschriftet"), "Kachel: Spur ohne Anteile", anteile(kachel));
  const zweiter = { ...raeume.angaben.je_raum, "sensor.b": { stunden: 10, unter: 0, am: 20, leicht: 0, ueber: 80 } };
  const huelle = document.createElement("div");
  huelle.append(...element._befundDetail({ ...stelle, b: { ...raeume, angaben: { je_raum: zweiter } } }));
  const spur = huelle.querySelector(".befund-spur").querySelector(".zp-rahmen");
  const stuecke = spur.querySelectorAll(".zp-stueck");
  pruefen(
    spur.classList.contains("beschriftet") && stuecke.length === 4 && stuecke.every((s) => anteile(s)[0] === s.dataset.tipp.split(" ")[0]),
    "Fenster: große Spur nennt ihre Anteile",
    anteile(spur)
  );
  const balken = huelle.querySelectorAll(".befund-stapel").map(anteile);
  pruefen(JSON.stringify(balken) === JSON.stringify([["8\u202f%", "60\u202f%", "22\u202f%", "10\u202f%"], ["20\u202f%", "80\u202f%"]]), "Räume: jeder Balken nennt seine Anteile", balken);
}

// „N ältere“ in den Läufen ist anfangs zu und behält seinen Stand beim Neuladen, getrennt von der Zeile darüber.
{
  const laufliste = Array.from({ length: 12 }, (_, i) => [`2026-11-${String(20 - i).padStart(2, "0")}`, "08:00", 60, {}]);
  const lauf = { ...stelle, b: { art: "laufzeit", status: "unauffaellig", wert: 60, einheit: "min", angaben: { laufliste } } };
  const offen = { titel: document.createElement("h3"), inhalt: document.createElement("div") };
  const klappe = (klasse) => offen.inhalt.querySelector(klasse);
  element._befundFensterFuellen(offen, lauf);
  pruefen(klappe(".bf-klappe").open && !klappe(".befund-aeltere").open, "Läufe: Liste offen, ältere eingeklappt", null);
  klappe(".bf-klappe").open = false;
  klappe(".befund-aeltere").open = true;
  element._befundFensterFuellen(offen, lauf);
  pruefen(!klappe(".bf-klappe").open && klappe(".befund-aeltere").open, "Läufe: beide Klappen behalten ihren Stand", null);
  pruefen(offen.inhalt.querySelectorAll("details").every((k) => k.dataset.klappe), "Läufe: jede Klappe hat eine Kennung", null);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
