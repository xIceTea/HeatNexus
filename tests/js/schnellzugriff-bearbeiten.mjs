/**
 * Karte „Schnellzugriff“: Vorgabe oder eigene Wahl, in der Anordnung „+ Taste“, Auswahl, Entfernen, Umsortieren.
 *
 * Aufruf: `node schnellzugriff-bearbeiten.mjs <panel.js>`. Die Karte wird direkt gebaut; ein Neuaufbau der
 * Seite ist hier ein neuer Aufruf von `_schnellzugriff`.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const taste = (kennung, entity, titel, teilname, vorgabe, mehr = {}) => ({ kennung, entity, titel, teilname, vorgabe, symbol: "mdi:gesture-tap-button", ...mehr });
const TASTEN = [
  taste("SN1-16-0|betriebswahl", "select.betriebswahl_puffer", "Betriebswahl", "Puffer", true, { anlagenteil: "Puffer" }),
  taste("SN1-14-0|betriebswahl", "select.betriebswahl_hk", "Betriebswahl", "Heizkreis", true, { anlagenteil: "Heizkreis" }),
  taste("SN1-14-0|warmwasser_laden", "button.ww_laden", "Warmwasser laden", "Heizkreis", true),
  taste("SN1-60-0|reinigung", "button.reinigung", "Reinigung", "Kessel", false, { frage: "Reinigung bestätigen?" }),
];
const ANLAGE = { id: "anlage-1", name: "Testhaus", schnellzugriff: TASTEN };
const ZWEITE = { id: "anlage-2", name: "Nebenhaus", schnellzugriff: [taste("SN2-16-0|betriebswahl", "select.betriebswahl_2", "Betriebswahl", "Puffer 2", true)] };
const VORGABE = TASTEN.filter((t) => t.vorgabe).map((t) => t.kennung);

const auswahlZustand = (state) => ({ state, attributes: { options: ["Standby", "Automatikbetrieb"], friendly_name: "Betriebswahl" } });
const element = new klasse();
const gesendet = [];
const gerufen = [];
element._hass = {
  states: {
    "select.betriebswahl_puffer": auswahlZustand("Standby"),
    "select.betriebswahl_hk": auswahlZustand("Automatikbetrieb"),
    "button.ww_laden": { state: "unknown", attributes: {} },
    "button.reinigung": { state: "unknown", attributes: {} },
  },
  callWS: async (nachricht) => (gesendet.push(nachricht), {}),
  callService: async (...aufruf) => (gerufen.push(aufruf), {}),
};
element._anlagen = () => [ANLAGE, ZWEITE];
element._bindungen = [];
element._wartend = [];
element._zeichnen = () => {};
const gemeldet = [];
element._melden = (meldung) => gemeldet.push(meldung);

const faelle = [];
const pruefen = (bedingung, fall, beleg) => {
  if (!bedingung) throw new Error(`${fall}: ${JSON.stringify(beleg)}`);
  faelle.push(fall);
};
const text = (knoten) => String((knoten && knoten.textContent) || "");
const wurzel = element.shadowRoot;
const wahl = (einstellung) => (element._anordnung = { einstellungen: einstellung === undefined ? {} : { schnellzugriff: { [ANLAGE.id]: einstellung } } });
const eigene = (anlage = ANLAGE) => (element._einstellungen().schnellzugriff || {})[anlage.id];
// Welche Entitäten die Karte bedient, in ihrer Folge: Tasten tragen `data-entity`, Auswahlfelder ihre Beschriftung.
const gezeigt = (karte) => karte.querySelectorAll("[data-schnellzugriff]").map((k) => k.dataset.schnellzugriff);
const ganzeAuswahl = () => wurzel.querySelector(".schnellzugriff-auswahl");
const zeilen = () => ganzeAuswahl().querySelectorAll(".imblick-zeile");
const zeile = (kennung) => zeilen().find((z) => z.dataset.kennung === kennung);

{
  element._anordnen = false;
  wahl();
  const karte = element._schnellzugriff(ANLAGE);
  pruefen(JSON.stringify(gezeigt(karte)) === JSON.stringify(VORGABE), "Ohne eigene Wahl: die Vorgabe", gezeigt(karte));
  pruefen(!karte.querySelector(".befund-plus") && !karte.querySelector(".schieberahmen"), "Ohne Bearbeiten: kein „+“, kein Rahmen", null);
  const hinweis = (anlage) => text(element._schnellzugriff(anlage).querySelector(".hinweis"));
  const mitMehr = { ...ANLAGE, schnellzugriff: [...TASTEN, taste("SN1-61-0|reinigung", "button.reinigung_2", "Reinigung", "Kessel 2", false)] };
  const hinweise = [hinweis(ANLAGE), hinweis(mitMehr), hinweis({ ...ANLAGE, schnellzugriff: TASTEN.slice(0, 3) })];
  pruefen(JSON.stringify(hinweise) === JSON.stringify(["Eine weitere Taste lässt sich unter „Anordnung“ auswählen.", "2 weitere Tasten lassen sich unter „Anordnung“ auswählen.", ""]), "Vorgabe ohne Platz für alle: die Karte nennt die übrigen", hinweise);

  wahl(["SN1-60-0|reinigung", "SN1-16-0|betriebswahl"]);
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(ANLAGE))) === JSON.stringify(["SN1-60-0|reinigung", "SN1-16-0|betriebswahl"]), "Eigene Wahl: genau die gewählten in ihrer Folge", gezeigt(element._schnellzugriff(ANLAGE)));
  pruefen(hinweis(ANLAGE) === "", "Eigene Wahl: kein Hinweis auf weitere Tasten", hinweis(ANLAGE));

  wahl(["SN1-14-0|betriebswahl"]);
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(ANLAGE))) === JSON.stringify(["SN1-14-0|betriebswahl"]), "Gleiche Tasten an zwei Teilen getrennt wählbar", gezeigt(element._schnellzugriff(ANLAGE)));

  wahl(["SN1-16-0|betriebswahl"]);
  const umbenannt = { ...ANLAGE, schnellzugriff: TASTEN.map((t) => (t.teilname === "Puffer" ? { ...t, teilname: "Pufferspeicher Keller", anlagenteil: "Pufferspeicher Keller" } : t)) };
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(umbenannt))) === JSON.stringify(["SN1-16-0|betriebswahl"]), "Umbenanntes Anlagenteil behält die Wahl", gezeigt(element._schnellzugriff(umbenannt)));

  wahl(["weg|art", "SN1-16-0|betriebswahl"]);
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(ANLAGE))) === JSON.stringify(["SN1-16-0|betriebswahl"]), "Fehlende Taste wird nicht gezeigt", gezeigt(element._schnellzugriff(ANLAGE)));

  wahl([]);
  const leer = element._schnellzugriff(ANLAGE);
  pruefen(leer && text(leer.querySelector(".befund-ohne")).includes("„Anordnung“") && !leer.querySelector(".befund-plus"), "Leer ohne Bearbeiten: Hinweis statt Karte zu verlieren", text(leer));

  pruefen(element._schnellzugriff({ ...ANLAGE, schnellzugriff: [] }) === null, "Ohne Tasten an der Anlage: keine Karte", null);
}

element._anordnen = true;
{
  wahl();
  const karte = element._schnellzugriff(ANLAGE);
  const plus = karte.querySelector(".kartenkopf").querySelector(".befund-plus");
  pruefen(plus && text(plus).trim() === "+ Taste" && plus.getAttribute("aria-label") === "Taste hinzufügen", "Bearbeiten: „+ Taste“ im Kopf der Karte", text(plus));
  const rahmen = karte.querySelectorAll(".schieberahmen");
  const leiste = rahmen[0].querySelector(".schiebeleiste").children.map((kind) => `${kind.className}:${kind.getAttribute("aria-label") || ""}`);
  pruefen(rahmen.length === 3 && JSON.stringify(leiste) === JSON.stringify(["reiter-griff:Nach vorn", "reiter-griff:Nach hinten", "trenner:", "reiter-griff:Entfernen"]), "Bearbeiten: Rahmen mit Pfeilen, Trenner und Entfernen", leiste);
  pruefen(rahmen.every((r) => r.children[0].getAttribute("inert") !== null), "Bearbeiten: Tasten und Auswahlfelder sind gesperrt", rahmen.map((r) => r.children[0].getAttribute("inert")));

  // Im Bearbeiten löst keine Taste etwas aus und kein Auswahlfeld schreibt, auch wenn ein Ereignis durchkommt.
  karte.querySelectorAll(".taste").forEach((t) => t.ausloesen("click"));
  karte.querySelectorAll("select").forEach((feld) => {
    feld.value = "Automatikbetrieb";
    feld.ausloesen("change");
  });
  for (let runde = 0; runde < 5; runde += 1) await Promise.resolve();
  pruefen(gerufen.length === 0 && !wurzel.querySelector(".schleier"), "Bearbeiten: keine Taste löst aus, kein Auswahlfeld schreibt", gerufen);

  plus.ausloesen("click");
  pruefen(ganzeAuswahl(), "„+ Taste“ öffnet die Auswahl", null);
  const gruppen = ganzeAuswahl().querySelectorAll(".imblick-gruppe").map(text);
  pruefen(JSON.stringify(gruppen) === JSON.stringify(["Puffer", "Heizkreis", "Kessel"]), "Auswahl: nach Anlagenteil gegliedert", gruppen);
  pruefen(text(ganzeAuswahl().querySelector(".befund-ort")) === "Testhaus", "Auswahl: nennt die Anlage", text(ganzeAuswahl().querySelector(".befund-ort")));
  pruefen(zeilen().length === 4 && zeile("SN1-16-0|betriebswahl").getAttribute("aria-pressed") === "true" && zeile("SN1-60-0|reinigung").getAttribute("aria-pressed") === "false", "Auswahl: jede Taste, Häkchen an den gezeigten", zeilen().map((z) => z.getAttribute("aria-pressed")));

  const standard = ganzeAuswahl().querySelector(".wahl-standard");
  pruefen(standard && text(standard) === "Standard wiederherstellen" && standard.disabled === true, "Auswahl: ohne eigene Wahl ist „Standard wiederherstellen“ gesperrt", standard && standard.disabled);
  zeile("SN1-60-0|reinigung").ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify([...VORGABE, "SN1-60-0|reinigung"]), "Erste Wahl übernimmt die Vorgabe", eigene());
  pruefen(gesendet.at(-1).type === "heatnexus/anordnung/einstellungen" && gesendet.at(-1).einstellungen.schnellzugriff, "Antippen speichert", gesendet.at(-1));
  pruefen(zeile("SN1-60-0|reinigung").getAttribute("aria-pressed") === "true", "Antippen setzt das Häkchen", null);
  zeile("SN1-16-0|betriebswahl").ausloesen("click");
  pruefen(!eigene().includes("SN1-16-0|betriebswahl") && zeile("SN1-16-0|betriebswahl").getAttribute("aria-pressed") === "false", "Antippen nimmt auch eine Taste der Vorgabe heraus", eigene());
  pruefen(standard.disabled === false, "Auswahl: mit eigener Wahl ist „Standard wiederherstellen“ bedienbar", null);
  standard.ausloesen("click");
  const haken = (kennung) => zeile(kennung).getAttribute("aria-pressed");
  pruefen(eigene() === undefined && standard.disabled === true && haken("SN1-16-0|betriebswahl") === "true" && haken("SN1-60-0|reinigung") === "false", "„Standard wiederherstellen“ zeigt wieder die Vorgabe", eigene());
  pruefen(gesendet.at(-1).type === "heatnexus/anordnung/einstellungen" && JSON.stringify(gesendet.at(-1).einstellungen) === '{"schnellzugriff":{}}', "„Standard wiederherstellen“ speichert", gesendet.at(-1));
  ganzeAuswahl().querySelectorAll(".dialog-taste").at(-1).ausloesen("click");
  pruefen(!ganzeAuswahl(), "Schließen schließt die Auswahl", null);
}

{
  wahl(["SN1-16-0|betriebswahl", "weg|art", "SN1-14-0|betriebswahl", "SN1-60-0|reinigung"]);
  const schieben = (stelle) => element._schnellzugriff(ANLAGE).querySelectorAll(".schieberahmen")[stelle].querySelector(".schiebeleiste").querySelectorAll("button");
  pruefen(schieben(0)[0].disabled === true && schieben(2)[1].disabled === true && schieben(0)[1].disabled === false, "Pfeile: am Rand gesperrt", null);
  schieben(0)[1].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["SN1-14-0|betriebswahl", "SN1-16-0|betriebswahl", "SN1-60-0|reinigung"]), "Nach hinten tauscht mit der Nachbarin; Fehlendes fällt beim Speichern weg", eigene());

  const rahmen = (stelle) => element._schnellzugriff(ANLAGE).querySelectorAll(".schieberahmen")[stelle];
  pruefen(rahmen(0).getAttribute("tabindex") === "0" && rahmen(0).getAttribute("aria-keyshortcuts") === "ArrowLeft ArrowRight", "Tastatur: der Rahmen nennt die Pfeiltasten", rahmen(0).getAttribute("aria-keyshortcuts"));
  rahmen(2).ausloesen("keydown", { key: "ArrowLeft", preventDefault() {} });
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["SN1-14-0|betriebswahl", "SN1-60-0|reinigung", "SN1-16-0|betriebswahl"]), "Tastatur: Pfeil am Rahmen schiebt", eigene());

  const eintraege = element._schnellzugriff(ANLAGE).querySelectorAll(".schieberahmen");
  pruefen(eintraege.every((e) => e.draggable === true), "Ziehen: jeder Rahmen lässt sich ziehen", eintraege.map((e) => e.draggable));
  const daten = { setData() {}, effectAllowed: "" };
  let angehalten = false;
  eintraege[2].ausloesen("dragstart", { stopPropagation: () => (angehalten = true), dataTransfer: daten });
  eintraege[0].getBoundingClientRect = () => ({ left: 0, width: 100 });
  eintraege[0].ausloesen("dragover", { clientX: 10, dataTransfer: daten });
  eintraege[0].ausloesen("drop", {});
  pruefen(angehalten && JSON.stringify(eigene()) === JSON.stringify(["SN1-16-0|betriebswahl", "SN1-14-0|betriebswahl", "SN1-60-0|reinigung"]), "Ziehen ordnet die Tasten, die Karte darum zieht nicht mit", eigene());

  rahmen(1).querySelector(".schiebeleiste").querySelectorAll("button")[2].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["SN1-16-0|betriebswahl", "SN1-60-0|reinigung"]), "Entfernen nimmt die Taste heraus", eigene());
}

{
  // Marken gegenüber der Vorgabe wie am Systemstatus, nur in der Anordnung.
  const marken = (karte) => [Boolean(karte.querySelector(".karte-angepasst")), karte.querySelectorAll(".hinzugefuegt").map((r) => r.dataset.wahl), karte.querySelectorAll(".entfernt-zeile").map((z) => z.dataset.zurueck)];
  wahl();
  pruefen(JSON.stringify(marken(element._schnellzugriff(ANLAGE))) === "[false,[],[]]", "Marken: an der Vorgabe keine", marken(element._schnellzugriff(ANLAGE)));
  wahl(["SN1-16-0|betriebswahl", "SN1-60-0|reinigung", "SN1-14-0|warmwasser_laden"]);
  const karte = element._schnellzugriff(ANLAGE);
  pruefen(JSON.stringify(marken(karte)) === JSON.stringify([true, ["SN1-60-0|reinigung"], ["schnellzugriff|anlage-1|SN1-14-0|betriebswahl"]]), "Marken: Angepasst, Hinzugefügt und Entfernt", marken(karte));
  pruefen(karte.querySelector(".entfernt-zeile").getAttribute("aria-label") === "Wieder anzeigen: Betriebswahl · Heizkreis", "Marken: Entferntes nennt den Anlagenteil", karte.querySelector(".entfernt-zeile").getAttribute("aria-label"));
  karte.querySelector(".entfernt-zeile").ausloesen("click");
  pruefen(eigene().at(-1) === "SN1-14-0|betriebswahl" && element._tastaturFokus === '[data-wahl="SN1-14-0|betriebswahl"]', "Marken: + holt die Taste zurück, der Fokus geht mit", element._tastaturFokus);
  const entfernen = (kennung) => element._schnellzugriff(ANLAGE).querySelectorAll(".schnellzugriff-eintrag").find((r) => r.dataset.wahl === kennung).querySelector(".schiebeleiste").querySelectorAll("button")[2].ausloesen("click");
  entfernen("SN1-16-0|betriebswahl");
  const zuVorgabe = element._tastaturFokus;
  entfernen("SN1-60-0|reinigung");
  pruefen(zuVorgabe === '[data-zurueck="schnellzugriff|anlage-1|SN1-16-0|betriebswahl"]' && element._tastaturFokus === '[data-plus="schnellzugriff|anlage-1"]', "Entfernen: der Fokus geht an „Entfernt“ oder „+ Taste“", [zuVorgabe, element._tastaturFokus]);
  element._anordnen = false;
  pruefen(JSON.stringify(marken(element._schnellzugriff(ANLAGE))) === "[false,[],[]]", "Marken: nur in der Anordnung", null);
  element._anordnen = true;
  element._tastaturFokus = null;
}

{
  wahl([]);
  const karte = element._schnellzugriff(ANLAGE);
  const leer = karte.querySelector(".befund-ohne");
  pruefen(leer && leer.querySelector(".befund-plus") && karte.querySelector(".kartenkopf").querySelector(".befund-plus").hidden === true, "Leer: Hinweis mit „+“", text(leer));
  pruefen(karte.querySelectorAll(".entfernt-zeile").length === VORGABE.length, "Leer: Entferntes lässt sich zurückholen", null);

  const voll = Array.from({ length: 12 }, (_, nr) => `teil${nr}|art`);
  const viele = { ...ANLAGE, schnellzugriff: [...TASTEN, ...voll.map((k) => taste(k, `button.${k}`, "Taste", "Mehr", false))] };
  element._anordnung = { einstellungen: { schnellzugriff: { [ANLAGE.id]: voll } } };
  element._schnellzugriffUmschalten(viele, "SN1-60-0|reinigung");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(voll), "Volle Liste: nichts fällt heraus", eigene());
  pruefen(gemeldet.at(-1) === "Der Schnellzugriff zeigt höchstens 12 Tasten. Erst eine entfernen, dann hinzufügen.", "Volle Liste: Meldung nennt die Grenze", gemeldet);
}

{
  // Jede Anlage hat ihre eigene Wahl; unter „Alle“ steht die Karte je Anlage mit eigenem „+“.
  wahl();
  element._schnellzugriff(ZWEITE).querySelector(".kartenkopf").querySelector(".befund-plus").ausloesen("click");
  pruefen(text(ganzeAuswahl().querySelector(".befund-ort")) === "Nebenhaus", "„+ Taste“ je Anlage: Auswahl der eigenen Anlage", text(ganzeAuswahl().querySelector(".befund-ort")));
  zeile("SN2-16-0|betriebswahl").ausloesen("click");
  pruefen(JSON.stringify(eigene(ZWEITE)) === "[]" && eigene(ANLAGE) === undefined, "„+ Taste“ je Anlage: speichert nur dort", element._einstellungen().schnellzugriff);
  element._anordnung = { einstellungen: { schnellzugriff: { [ANLAGE.id]: ["SN1-60-0|reinigung"], [ZWEITE.id]: [] } } };
  ganzeAuswahl().querySelector(".wahl-standard").ausloesen("click");
  pruefen(eigene(ZWEITE) === undefined && JSON.stringify(eigene(ANLAGE)) === '["SN1-60-0|reinigung"]', "„Standard wiederherstellen“ je Anlage: die andere behält ihre Wahl", element._einstellungen().schnellzugriff);
  ganzeAuswahl().querySelectorAll(".dialog-taste").at(-1).ausloesen("click");
}

{
  // Abgeschaltet bleibt gespeichert und unsichtbar; was es im Register nicht mehr gibt, fällt beim Speichern weg.
  const ruhend = { ...ANLAGE, schnellzugriff_ruhend: [{ kennung: "SN1-15-0|betriebswahl", titel: "Betriebswahl", teilname: "Puffer 2", symbol: "mdi:tune" }] };
  element._anordnung = { einstellungen: { schnellzugriff: { [ANLAGE.id]: ["SN1-15-0|betriebswahl", "weg|art", "SN1-16-0|betriebswahl", "SN1-14-0|betriebswahl"] } } };
  element._anordnen = false;
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(ruhend))) === JSON.stringify(["SN1-16-0|betriebswahl", "SN1-14-0|betriebswahl"]), "Abgeschaltet: nicht gezeigt", gezeigt(element._schnellzugriff(ruhend)));
  element._anordnen = true;
  const rahmen = (kennung) => element._schnellzugriff(ruhend).querySelectorAll(".schnellzugriff-eintrag").find((r) => r.dataset.wahl === kennung);
  pruefen(JSON.stringify(gezeigt(element._schnellzugriff(ruhend))) === JSON.stringify(["SN1-15-0|betriebswahl", "SN1-16-0|betriebswahl", "SN1-14-0|betriebswahl"]), "Abgeschaltet: im Bearbeiten gezeigt", gezeigt(element._schnellzugriff(ruhend)));
  const grau = rahmen("SN1-15-0|betriebswahl").querySelector(".taste");
  pruefen(grau.disabled && text(grau).includes("Abgeschaltet") && text(grau).includes("Puffer 2"), "Abgeschaltet: ausgegraut mit Hinweis und Anlagenteil", text(grau));
  rahmen("SN1-16-0|betriebswahl").querySelector(".schiebeleiste").querySelectorAll("button")[1].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["SN1-15-0|betriebswahl", "SN1-14-0|betriebswahl", "SN1-16-0|betriebswahl"]), "Abgeschaltet: bleibt beim Speichern, Gelöschtes fällt weg", eigene());
  rahmen("SN1-15-0|betriebswahl").querySelector(".schiebeleiste").querySelectorAll("button")[2].ausloesen("click");
  pruefen(JSON.stringify(eigene()) === JSON.stringify(["SN1-14-0|betriebswahl", "SN1-16-0|betriebswahl"]), "Abgeschaltet: lässt sich entfernen", eigene());
  element._anordnung = { einstellungen: { schnellzugriff: { [ANLAGE.id]: ["SN1-15-0|betriebswahl"] } } };
  const nurRuhend = { ...ruhend, schnellzugriff: [] };
  pruefen(element._schnellzugriff(nurRuhend) !== null && element._schnellzugriff(nurRuhend).querySelectorAll(".schnellzugriff-eintrag").length === 1, "Abgeschaltet: Karte bleibt im Bearbeiten, auch ohne angebotene Taste", null);
  element._anordnen = false;
  pruefen(element._schnellzugriff(nurRuhend) === null, "Abgeschaltet: ohne angebotene Taste keine Karte", null);
  element._anordnen = true;
  element._anordnung = { einstellungen: { schnellzugriff: { [ANLAGE.id]: [...Array.from({ length: 11 }, (_, nr) => `teil${nr}|art`), "SN1-15-0|betriebswahl"] } } };
  const viele = { ...ruhend, schnellzugriff: [...TASTEN, ...Array.from({ length: 11 }, (_, nr) => taste(`teil${nr}|art`, `button.t${nr}`, "Taste", "Mehr", false))] };
  element._schnellzugriffUmschalten(viele, "SN1-60-0|reinigung");
  pruefen(eigene().length === 12 && eigene().includes("SN1-15-0|betriebswahl"), "Abgeschaltet: zählt zur Grenze und bleibt", eigene());
}

{
  // Mit dem Reiter Übersicht gehen Schnellzugriff und „Im Blick“ zurück; die Darstellung bleibt immer.
  element._anordnung = {
    uebersicht: { spalten: 2 },
    befund: { spalten: 1 },
    einstellungen: { farbsatz: "windhager", schnellzugriff: { [ANLAGE.id]: [] }, im_blick: { [ANLAGE.id]: [] }, gruppen_versteckt: ["x"] },
  };
  await element._zuruecksetzen("uebersicht");
  pruefen(JSON.stringify(element._anordnung) === JSON.stringify({ befund: { spalten: 1 }, einstellungen: { farbsatz: "windhager", gruppen_versteckt: ["x"] } }), "Übersicht zurücksetzen: Schnellzugriff und „Im Blick“ gehen mit", element._anordnung);
  pruefen(JSON.stringify(gesendet.at(-1)) === JSON.stringify({ type: "heatnexus/anordnung/zuruecksetzen", reiter: "uebersicht" }), "Übersicht zurücksetzen: fragt den Server", gesendet.at(-1));
  await element._zuruecksetzen(null);
  pruefen(JSON.stringify(element._anordnung) === JSON.stringify({ einstellungen: { farbsatz: "windhager" } }), "Alle Reiter zurücksetzen: die Darstellung bleibt", element._anordnung);
}

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
