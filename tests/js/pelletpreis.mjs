/**
 * Pelletpreis: die Gruppe im Fenster „Brennstoff reicht bis“ und der Bereich in den Einstellungen.
 *
 * Aufruf: `node pelletpreis.mjs <panel.js>`. Der Server ist eine Attrappe.
 */

import { pathToFileURL } from "node:url";

import { browserAttrappe } from "./dom-attrappe.mjs";

const [pfadPanel] = process.argv.slice(2);
browserAttrappe();
await import(pathToFileURL(pfadPanel).href);
const [klasse] = [...globalThis.customElements._klassen.values()];

const faelle = [];
const fall = async (name, tun) => {
  await tun();
  faelle.push(name);
};
const glatt = (text) => text.replace(/\s/g, " ");
const gleich = (ist, soll) => {
  if (JSON.stringify(ist) !== JSON.stringify(soll)) throw new Error(`${JSON.stringify(ist)} statt ${JSON.stringify(soll)}`);
};

// --- Fenster --------------------------------------------------------------------

function fenster(pelletpreis, { waehrung = "EUR" } = {}) {
  const element = new klasse();
  element._hass = { config: { time_zone: "UTC", currency: waehrung }, states: {}, callWS: async () => ({ anlagen: {} }) };
  const b = {
    art: "brennstoff", status: "unauffaellig", stufe: "belastbar", wert: 60,
    angaben: { einheit: "t", bestand: 3, voll: 6, je_tag: 0.03, korrektur: 1, vorjahr: false, datum: "2099-03-15", lieferungen: [], kosten: {}, pelletpreis },
  };
  const huelle = document.createElement("div");
  huelle.append(...element._befundDetail({ abschnitt: { art: "brennstoff", kennung: "k", titel: "PuroWIN" }, b, anlageId: "a", ort: "" }));
  const klappe = huelle.querySelectorAll("details").find((k) => k.dataset.klappe === "pelletpreis");
  if (!klappe) return null;
  const zellen = klappe.querySelector(".befund-vergleich").children.map((z) => glatt(z.textContent));
  const zeilen = [];
  for (let i = 0; i < zellen.length; i += 2) zeilen.push([zellen[i], zellen[i + 1]]);
  return { kopf: glatt(klappe.querySelector("summary").textContent), zeilen };
}

const VOLL = {
  jetzt: 412.5,
  lieferung: { tag: "2026-03-14", abstand: 8.2 },
  jahr: { tief: 376.77, mittel: 418.2, hoch: 464.61 },
  kosten: { menge: 4.8, preis: 1980 },
  bestellen_bis: "2099-10-12",
  vorbei: false,
};

await fall("Fenster: vier Zeilen mit Abstand, Spanne, Kosten und Bestelltag", () => {
  const { kopf, zeilen } = fenster(VOLL);
  gleich(kopf, "Pelletpreis412,5 €/t");
  gleich(zeilen, [
    ["Heute", "412,5 €/t8 % mehr als bei der Lieferung vom 14.03.2026"],
    ["Letzte zwölf Monate", "377 bis 465 €/tim Mittel 418 €/t"],
    ["Lieferung wie zuletzt", "1.980 €4,8 t"],
    ["Bestellen bis", "12.10.2099"],
  ]);
});

await fall("Fenster: günstiger, gleich und ohne Lieferung mit Preis", () => {
  const heute = (abstand) => fenster({ jetzt: 400, ...(abstand === null ? {} : { lieferung: { tag: "2026-03-14", abstand } }) }).zeilen[0][1];
  gleich(heute(-12.4), "400 €/t12 % weniger als bei der Lieferung vom 14.03.2026");
  gleich(heute(-0.3), "400 €/twie bei der Lieferung vom 14.03.2026");
  gleich(heute(null), "400 €/t");
});

await fall("Fenster: vergangener Bestelltag steht als vorbei da", () => {
  gleich(fenster({ bestellen_bis: "2026-10-12", vorbei: true }), { kopf: "Pelletpreis", zeilen: [["Bestellen bis", "12.10.2026, vorbei"]] });
});

await fall("Fenster: ohne Werte keine Gruppe", () => {
  gleich([fenster(undefined), fenster({})], [null, null]);
});

await fall("Fenster: andere Währung", () => {
  const { zeilen } = fenster(VOLL, { waehrung: "CHF" });
  gleich(zeilen.slice(1, 3).map(([, wert]) => wert), ["377 bis 465 CHF/tim Mittel 418 CHF/t", "1.980 CHF4,8 t"]);
});

// --- Einstellungen --------------------------------------------------------------

const feld = (kennung, art, name, wert, mehr = {}) => ({ kennung, bereich: "pelletpreis", art, name, wert, auswahl: null, grenzen: null, stand: null, ...mehr });

async function einstellungen({ attribute, vergleich = null, einheit = null, zustand = "0.4125" }) {
  const alle = [
    feld("pelletpreis_entitaet", "entitaet", "Pelletpreis", "sensor.pellets", {
      grenzen: { domain: ["sensor"] },
      stand: { faktoren: { "€/t": 1, "€/kg": 1000 }, offen: ["", "eur", "€"], vergleich },
    }),
    feld("pelletpreis_einheit", "auswahl", "Preis gilt", einheit, { auswahl: [{ wert: "t", name: "je Tonne" }, { wert: "kg", name: "je kg" }] }),
    feld("pelletpreis_vorlauf", "zahl", "Lieferzeit", 14, { grenzen: { min: 0, max: 90, schritt: 1, einheit: "d" } }),
  ];
  const antwort = { eintraege: [{ entry_id: "e1", titel: "Heizung", kurz: {}, alle, steuerungen: [] }] };
  const element = new klasse();
  element._zeitgeber = () => 0;
  element._hass = {
    user: { is_admin: true },
    config: { currency: "EUR" },
    states: {
      "sensor.pellets": { entity_id: "sensor.pellets", state: zustand, attributes: attribute },
      "sensor.neu": { entity_id: "sensor.neu", state: "420", attributes: { unit_of_measurement: "€/t", state_class: "measurement" } },
    },
    callWS: async ({ type }) => (type === "heatnexus/einstellungen" ? JSON.parse(JSON.stringify(antwort)) : {}),
  };
  element._daten = { anlagen: [] };
  element._einstellungenOeffnen({ eintrag: "e1", stelle: null, bereich: "pelletpreis" });
  for (let i = 0; i < 12; i++) await Promise.resolve();
  const zeilen = () => element.shadowRoot.querySelectorAll(".es-zeile").filter((z) => !z.hidden);
  return {
    namen: () => zeilen().map((z) => z.querySelector(".es-name").textContent),
    preis: () => glatt(zeilen().at(-1).querySelector(".es-wert").textContent),
    hinweis: () => zeilen().at(-1).querySelectorAll(".es-unter").filter((h) => !h.hidden).map((h) => h.textContent).join(),
    setzen: (kennung, wert) => element._esZugriff("e1", "", alle.find((f) => f.kennung === kennung)).setzen(wert),
  };
}

const MESSUNG = { state_class: "measurement" };

await fall("Einstellungen: erkannte Einheit braucht keine Wahl", async () => {
  const s = await einstellungen({ attribute: { ...MESSUNG, unit_of_measurement: "€ / kg" } });
  gleich(s.namen(), ["Pelletpreis", "Lieferzeit", "Preis heute"]);
  gleich([s.preis(), s.hinweis()], ["412,5 €/t", ""]);
  s.setzen("pelletpreis_entitaet", null);
  gleich(s.namen(), ["Pelletpreis", "Lieferzeit"]);
});

await fall("Einstellungen: nur „€“ verlangt die Wahl", async () => {
  const s = await einstellungen({ attribute: { ...MESSUNG, unit_of_measurement: "€" } });
  gleich(s.namen(), ["Pelletpreis", "Preis gilt", "Lieferzeit", "Preis heute"]);
  gleich([s.preis(), s.hinweis()], ["–", "Auswählen, ob der Preis je Tonne oder je kg gilt."]);
  s.setzen("pelletpreis_einheit", "kg");
  gleich([s.preis(), s.hinweis()], ["412,5 €/t", ""]);
});

await fall("Einstellungen: fremde Einheit nennt den Grund", async () => {
  const s = await einstellungen({ attribute: { ...MESSUNG, unit_of_measurement: "CHF/t" }, einheit: "t" });
  gleich([s.preis(), s.hinweis()], ["–", "Die Entität braucht eine Einheit wie €/t oder €/kg."]);
});

await fall("Einstellungen: warum der Vergleich fehlt", async () => {
  const ohne = await einstellungen({ attribute: { unit_of_measurement: "€/kg" } });
  if (!ohne.hinweis().includes("state_class: measurement")) throw new Error(ohne.hinweis());
  const s = await einstellungen({ attribute: { ...MESSUNG, unit_of_measurement: "€/kg" }, vergleich: "zu_kurz" });
  if (!s.hinweis().includes("90 Tage")) throw new Error(s.hinweis());
  // Zur neu gewählten Entität weiß der Server noch nichts.
  s.setzen("pelletpreis_entitaet", "sensor.neu");
  gleich([s.preis(), s.hinweis()], ["420 €/t", ""]);
});

process.stdout.write(JSON.stringify({ faelle }, null, 2), () => process.exit(0));
