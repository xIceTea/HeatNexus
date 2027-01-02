/**
 * Eigener Sensor am Lager im Fenster „Vorrat“ und an seiner Kachel.
 *
 * Aufruf: `node lagersensor-fenster.mjs <panel.js>`. Geprüft wird, was mit Messwert, ohne Sensor und nach
 * einer vergessenen Lieferung dasteht und dass die Vorschau nur ankündigt, was der Server rechnet.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();

await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const VORRAT = "number.purowin_brennstoffvorrat";
const TAG_MS = 24 * 60 * 60 * 1000;
const tagVor = (n) => new Date(Date.now() - n * TAG_MS).toISOString().slice(0, 10);
const zeitVor = (n) => `${tagVor(n)}T12:00:00+00:00`;
const abschnitt = { art: "brennstoff", kennung: "k", titel: "PuroWIN" };

const befund = (angaben = {}) => ({
  art: "brennstoff", status: "unauffaellig", stufe: "belastbar", wert: 60,
  angaben: { einheit: "t", bestand: 3, voll: 6, voll_seit: null, je_tag: 0.03, korrektur: 1, vorjahr: false, datum: "2099-03-15", lieferungen: [], kosten: {}, ...angaben },
  eingabe: { art: "vorrat", entity: VORRAT },
});

function panelBauen() {
  const element = new klasse();
  const gerufen = [];
  element._hass = {
    config: { time_zone: "UTC" },
    states: {},
    callService: async (bereich, dienst, daten) => gerufen.push({ dienst, daten }),
    callWS: async () => ({ anlagen: {} }),
  };
  return { element, gerufen };
}

function fenster(b, element = panelBauen().element) {
  const huelle = document.createElement("div");
  huelle.append(...element._befundDetail({ abschnitt, b, anlageId: "a", ort: "" }));
  return huelle;
}

const zeile = (wurzel, name) => wurzel.querySelectorAll(".bf-zeile").find((z) => z.children[0].textContent === name);
const saetze = (wurzel) => wurzel.querySelectorAll(".bf-satz").map((s) => s.textContent);
const taste = (wurzel, text) => wurzel.querySelectorAll("button").find((t) => t.textContent === text);
const kachel = (b) => panelBauen().element._befundKachel({ abschnitt, b, anlageId: "a" });
const feldZu = (element, name) => element.shadowRoot.querySelectorAll(".dialog-zahl-zeile").find((z) => z.children[0].textContent === name).children[1];
const danach = (element) => element.shadowRoot.querySelectorAll(".befund-danach").filter((z) => !z.parentNode.hidden).at(-1).children[1].textContent;
const gleich = (ist, soll) => {
  if (JSON.stringify(ist) !== JSON.stringify(soll)) throw new Error(`${JSON.stringify(ist)} statt ${JSON.stringify(soll)}`);
};

function anpassen(b, oeffner = (w) => taste(w, "Anpassen")) {
  const { element, gerufen } = panelBauen();
  oeffner(fenster(b, element)).ausloesen("click");
  const setzen = (werte) => {
    Object.entries(werte).forEach(([name, wert]) => (feldZu(element, name).value = wert));
    element.shadowRoot.querySelector(".dialog").ausloesen("input");
  };
  return { element, gerufen, setzen };
}

const faelle = [];
const fall = async (name, tun) => {
  await tun();
  faelle.push(name);
};

await fall("Ohne Sensor: Fenster und Kachel wie bisher", () => {
  const b = befund({ voll_seit: "2026-10-01", korrektur: 1.08 });
  const f = fenster(b);
  gleich(saetze(f).length, 1);
  for (const text of ["Gemessen", "Messung", "Messwert", "eingetragen", "Einheit"]) {
    if (f.textContent.includes(text)) throw new Error(`${text}: ${f.textContent}`);
  }
  gleich(kachel(b).querySelectorAll(".befund-kachelstufe").length, 0);
  gleich(b.eingabe && zeile(f, "Lieferung nicht eingetragen?"), undefined);
});

await fall("Gemessen: Zeile mit Zeitpunkt, kein Hinweis", () => {
  const b = befund({ gemessen: { zeit: zeitVor(1), veraltet: false } });
  const f = fenster(b);
  const wert = zeile(f, "Gemessen").children[1].textContent;
  if (!/12:00/.test(wert) || !wert.includes(tagVor(1).slice(0, 4))) throw new Error(wert);
  gleich(saetze(f).length, 1);
  gleich(kachel(b).querySelectorAll(".befund-kachelstufe").length, 0);
});

await fall("Veraltet: Hinweis im Fenster und an der Kachel", () => {
  const b = befund({ gemessen: { zeit: zeitVor(6), veraltet: true } });
  gleich(saetze(fenster(b))[1], "Messwert veraltet, seitdem gerechnet");
  gleich(kachel(b).querySelector(".befund-kachelstufe").textContent, "Messwert veraltet");
});

await fall("Fremde Einheit: Hinweis nennt die möglichen, auch ohne Vorrat", () => {
  const soll = "Einheit des Sensors passt nicht. Möglich sind %, kg und t.";
  gleich(saetze(fenster(befund({ einheit_fremd: true })))[1], soll);
  const leer = { ...befund(), status: "braucht_daten", grund: "vorrat", wert: null, angaben: { einheit: "t", einheit_fremd: true } };
  gleich(saetze(fenster(leer)), [soll]);
});

await fall("Prozent ohne vollen Bestand: Hinweis im Fenster", () => {
  const soll = "Für einen Sensor in Prozent fehlt der volle Bestand. Trage ihn in den Einstellungen ein.";
  gleich(saetze(fenster(befund({ voll_fehlt: true })))[1], soll);
});

await fall("Korrektur: aus Messung vom", () => {
  const text = fenster(befund({ korrektur: 1.08, korrektur_gemessen: "2026-12-20" })).textContent;
  if (!/\+8\u202f%, aus Messung vom 20\.12\.2026/.test(text)) throw new Error(text);
});

await fall("Balken: gegen den vollen Bestand, der Rest ist frei", () => {
  const spur = panelBauen().element._befundSpur(befund({ gemessen: { zeit: zeitVor(0), veraltet: false } }));
  gleich(spur.stuecke.map((s) => [s.gewicht, s.tipp]), [[50, "3\u202ft"], [50, "3\u202ft frei"]]);
  gleich(spur.achse[1][1], "6\u202ft");
});

await fall("Lieferung nicht eingetragen: der Tag ist leer und liegt vor dem Sensorstand", async () => {
  const b = befund({ bestand: 1, lieferung_fehlt: true, lieferstand: { fest_bis: tagVor(3) } });
  const { element, gerufen, setzen } = anpassen(b, (w) => zeile(w, "Lieferung nicht eingetragen?"));
  gleich([feldZu(element, "Liefertag").value, feldZu(element, "Liefertag").max], ["", tagVor(3)]);
  gleich(feldZu(element, "Rest vor der Lieferung").disabled, true);
  setzen({ Menge: "4" });
  gleich(danach(element), "–");
  taste(element.shadowRoot, "Speichern").ausloesen("click");
  if (gerufen.length) throw new Error("ohne Liefertag gespeichert");
  if (!element.shadowRoot.querySelector(".befund-fehler").textContent.includes("Liefertag")) throw new Error("Meldung nennt den Liefertag nicht");
  setzen({ Liefertag: tagVor(5) });
  gleich(danach(element), "1\u202ft");
  taste(element.shadowRoot, "Speichern").ausloesen("click");
  gleich(gerufen, [{ dienst: "brennstoff_geliefert", daten: { menge: 4, tag: tagVor(5) } }]);
});

await fall("Vorschau der Lieferung: ab dem Stand vor der Messung", () => {
  const b = befund({ bestand: 5, gemessen: { zeit: zeitVor(0), veraltet: false }, lieferstand: { fest_bis: tagVor(1), davor: 1 }, lagerraum: { hoechst: 30 } });
  const { element, setzen } = anpassen(b);
  const warnlevel = () => element.shadowRoot.querySelector(".befund-warnlevel").textContent;
  setzen({ Menge: "4,5".replace(",", ".") });
  gleich(danach(element), "5,5\u202ft");
  if (!warnlevel().includes("auf 5,5\u202ft")) throw new Error(warnlevel());
  setzen({ Liefertag: tagVor(2) });
  gleich(danach(element), "5\u202ft");
  if (/auf \d/.test(warnlevel().split(".")[0]) || !warnlevel().includes("neu ein")) throw new Error(warnlevel());
});

await fall("Vor „Min“ nachgetragen: kein Satz zum Warnlevel", () => {
  const b = befund({ bestand: 0.5, lieferung_fehlt: true, lieferstand: { fest_bis: tagVor(1), min_bis: tagVor(3) }, lagerraum: { hoechst: 30 } });
  const { element, setzen } = anpassen(b, (w) => zeile(w, "Lieferung nicht eingetragen?"));
  const satz = element.shadowRoot.querySelector(".befund-warnlevel");
  setzen({ Menge: "4", Liefertag: tagVor(3) });
  gleich(satz.hidden, true);
  setzen({ Liefertag: tagVor(2) });
  gleich(satz.hidden, false);
});

await fall("Liefertag über „Min“ hinweg: der Satz zum Warnlevel erscheint", () => {
  const lieferung = { id: 3, menge: 3, tag: tagVor(2), zuletzt_eingetragen: true, danach: [] };
  const grenzen = [tagVor(40), tagVor(5)];
  const oeffnen = (l, stand) => {
    const { element } = panelBauen();
    const b = befund({ bestand: 3, lieferungen: [l], lieferstand: stand, lagerraum: { hoechst: 30, gebucht: 3, verbraucht: 0 } });
    element._lieferungBearbeiten(b, l, l.id);
    const setzen = (tag) => {
      feldZu(element, "Liefertag").value = tag;
      element.shadowRoot.querySelector(".dialog").ausloesen("input");
      return element.shadowRoot.querySelector(".befund-warnlevel")?.hidden;
    };
    return { setzen, text: () => element.shadowRoot.querySelector(".befund-warnlevel").textContent };
  };
  const stand = { fest_bis: tagVor(5), min_bis: tagVor(5), grenzen };
  const hinter = oeffnen(lieferung, stand);
  gleich([hinter.setzen(tagVor(3)), hinter.setzen(tagVor(9))], [true, false]);
  if (!hinter.text().includes("neu ein")) throw new Error(hinter.text());
  // Beide Tage vor dem letzten „Min“: Der Vorrat bleibt, geschrieben wird nichts.
  const vor = oeffnen({ ...lieferung, tag: tagVor(50), zuletzt_eingetragen: undefined, danach: null }, stand);
  gleich([vor.setzen(tagVor(20)), vor.setzen(tagVor(1))], [true, false]);
  gleich(oeffnen({ ...lieferung, zuletzt_eingetragen: undefined }, undefined).setzen(tagVor(9)), undefined);
});

await fall("Erklärung: gemessener und gerechneter Vorrat", () => {
  const { element } = panelBauen();
  const text = (angaben) => element._befundHilfe(befund(angaben));
  gleich([text({ gemessen: { zeit: zeitVor(0), veraltet: false } }).startsWith("Den Vorrat misst"), text({}).startsWith("Den Vorrat misst")], [true, false]);
});

await fall("„Min“ steht in der Liste und lässt sich nur löschen", async () => {
  const min = { id: 2, tag: "2026-12-20", menge: 0, rest: 1, gemessen: "min" };
  const b = befund({ lieferungen: [min, { id: 1, tag: "2026-10-01", menge: 5 }], lagerraum: { hoechst: 30 } });
  const { element, gerufen } = panelBauen();
  const klappe = fenster(b, element).querySelector(".befund-lieferungen").parentNode.parentNode;
  gleich(klappe.querySelector("b").textContent, "1");
  const [zeileMin, zeileLieferung] = klappe.querySelectorAll(".befund-lieferzeile");
  gleich(zeileMin.querySelector(".befund-lieferangabe").textContent, "20.12.2026 · „Min“ erreicht · 1\u202ft");
  gleich([zeileMin, zeileLieferung].map((z) => z.querySelectorAll("button").map((t) => t.textContent)), [["Löschen"], ["Bearbeiten", "Löschen"]]);
  let frage;
  element._bestaetigen = async (...teile) => ((frage = teile), true);
  await element._lieferungLoeschen(b, 2, min);
  gleich(frage[0], "Eintrag löschen?");
  if (!/ohne diese Meldung.*\n\n.*bleibt unverändert/s.test(frage[1])) throw new Error(frage[1]);
  gleich(gerufen, [{ dienst: "brennstoff_lieferung_loeschen", daten: { lieferung: 2 } }]);
});

await fall("Lieferung löschen: ein messender Sensor bestimmt den Vorrat weiter", async () => {
  const lieferung = { id: 1, tag: "2026-10-01", menge: 5 };
  const frage = async (gemessen) => {
    const { element } = panelBauen();
    let satz;
    element._bestaetigen = async (_titel, text) => ((satz = text), false);
    await element._lieferungLoeschen(befund({ lieferungen: [lieferung], gemessen }), 1, lieferung);
    return satz;
  };
  const zeit = zeitVor(0);
  gleich(await frage({ zeit, veraltet: false }), "Den Vorrat bestimmt weiter der Sensor am Lager.");
  for (const ohne of [undefined, { zeit, veraltet: true }]) {
    if (!(await frage(ohne)).startsWith("Der Vorrat sinkt")) throw new Error("ohne frischen Messwert");
  }
});

await fall("Restlaufzeit: Tausender wie in den übrigen Zahlen", () => {
  const { element } = panelBauen();
  element._hass.locale = { language: "de", number_format: "language" };
  gleich(element._befundFrist({ wert: null, angaben: { rest_h: 3433 } }), "Rest 3.433\u202fh");
});

await fall("Vorschau der Lieferung: „Max“ begrenzt", () => {
  const { element, setzen } = anpassen(befund({ lieferstand: { fest_bis: tagVor(2), hoechstens: 6 } }));
  setzen({ Menge: "4" });
  gleich(danach(element), "6\u202ft");
});

await fall("Vorschau der Lieferung: schon gemessen oder über „voll“", () => {
  const vorschau = (mehr, felder) => {
    const { element, setzen } = anpassen(befund({ bestand: 5.9, lieferstand: { fest_bis: tagVor(1), davor: 5.9, voll: 6, ...mehr } }));
    setzen(felder);
    return danach(element);
  };
  gleich(vorschau({ anstieg: 4.9 }, { Menge: "5" }), "5,9\u202ft");
  gleich(vorschau({}, { Menge: "5" }), "6\u202ft");
  gleich(vorschau({ anstieg: 4.9 }, { Menge: "5", "Rest vor der Lieferung": "2" }), "7\u202ft");
});

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
