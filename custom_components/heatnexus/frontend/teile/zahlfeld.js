/**
 * Zahlenfeld „− Wert +“: ein Eingabefeld mit eigenen Tasten statt der Pfeile des Browsers.
 * Gemeinsam für Steuerung, Automatik, Zeitprogramme, Einstellungen und Dialoge; Stil in `stil/zeitprogramme.js`.
 */

import { stellenVon } from "./werte.js";

// Mehr Schritte zwischen Minimum und Maximum tippt man schneller, als man sie drückt.
const SCHRITTE_MAX = 200;

/** Ob sich Tasten lohnen: eine Schrittweite und ein Bereich, der sich mit ihnen durchlaufen lässt. */
export function mitTasten(grenzen) {
  const { min = null, max = null, schritt } = grenzen || {};
  return min !== null && max !== null && Number(schritt) > 0 && (max - min) / schritt <= SCHRITTE_MAX;
}

/**
 * Einen Schritt weiter, gerundet auf die Schrittweite und innerhalb der Grenzen des Felds.
 * Ein leeres Feld zählt von `start` weiter; ohne Zahl bleibt es leer.
 */
export function stufe(feld, richtung, start) {
  const schritt = Number(feld.step) || 1;
  const grundwert = feld.value === "" ? parseFloat(start) : Number(feld.value);
  if (!Number.isFinite(grundwert)) return false;
  let neu = Math.round((grundwert + richtung * schritt) / schritt) * schritt;
  if (feld.min && neu < Number(feld.min)) neu = Number(feld.min);
  if (feld.max && neu > Number(feld.max)) neu = Number(feld.max);
  // Nachkommastellen der Schrittweite übernehmen, sonst steht „4.9999“ da.
  feld.value = neu.toFixed(stellenVon(schritt));
  return true;
}

/** Das Feld zwischen Minus und Plus. Ohne `schieben` meldet eine Taste `input` und `change` wie getippt. */
export function zahlHuelle(feld, { t, name, einheit = null, start, schieben = null }) {
  const huelle = document.createElement("div");
  huelle.className = "zahl-feld";
  const druecken =
    schieben ||
    ((richtung) => {
      if (!stufe(feld, richtung, start)) return;
      ["input", "change"].forEach((art) => feld.dispatchEvent(new Event(art, { bubbles: true })));
    });
  const taste = (richtung, zeichen, beschriftung) => {
    const knopf = document.createElement("button");
    knopf.type = "button";
    knopf.className = "zahl-taste";
    knopf.textContent = zeichen;
    knopf.disabled = Boolean(feld.disabled);
    knopf.setAttribute("aria-label", `${name}: ${t(beschriftung)}`);
    knopf.addEventListener("click", () => druecken(richtung));
    return knopf;
  };
  feld.inputMode = "decimal";
  if (!feld.getAttribute("aria-label")) feld.setAttribute("aria-label", name);
  // Als `label` führt auch ein Tipp auf die Einheit ins Feld.
  const wert = document.createElement("label");
  wert.className = "zahl-wert";
  const zeichen = einheit instanceof Object ? einheit : document.createElement("span");
  zeichen.className = "zahl-einheit";
  if (typeof einheit === "string") zeichen.textContent = einheit;
  wert.append(feld, zeichen);
  huelle.append(taste(-1, "−", "verringern"), wert, taste(1, "+", "erhöhen"));
  return huelle;
}
