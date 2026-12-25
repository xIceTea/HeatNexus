/** Stil: Kacheln der Karte „Heizkreise und Warmwasser“ (teile/kreiskacheln.js). Zusammengesetzt in `stil.js`. */

import { POL, gegenpol } from "./zeitprogramme.js";

// Das Gegenstück zur Schriftfarbe: Eine Fläche, die sich dorthin mischt, gewinnt an Kontrast.
const FERN = `calc(1 - ${POL})`;
const fernpol = (grund) => `color(from ${grund} srgb-linear ${FERN} ${FERN} ${FERN})`;

export const KREISKACHELN = `
  /* --- Heizkreise und Warmwasser als Kacheln --------------------------- */
  .kreiskacheln-huelle { container-type: inline-size; }
  .kreiskacheln { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
  .kreiskacheln-huelle ~ .status-zeile { margin-top: 0; }
  .kreiskacheln-huelle + .status-zeile { margin-top: 8px; }
  /* Schmal stehen zwei nebeneinander; eine einzelne letzte Kachel nimmt die ganze Breite. */
  @container (max-width: 560px) {
    .kreiskacheln { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .kreiskacheln > :last-child:nth-child(odd) { grid-column: 1 / -1; }
  }
  .kreiskachel { display: flex; flex-direction: column; min-width: 0; font-variant-numeric: tabular-nums; }
  .kreiskachel > .befund-kachel { flex: 1; gap: 0; }
  .kreiskachel > .befund-kachel:not(.klickbar) { cursor: default; }
  .kreiskachel-name { font-size: var(--hn-schrift-14); font-weight: 600; overflow-wrap: anywhere; }
  .kreiskachel-unter { min-height: 1.4em; font-size: var(--hn-schrift-12); line-height: 1.4; color: var(--hn-gedaempft); }
  .kreiskachel-wert { margin-top: 8px; white-space: nowrap; }
  .kreiskachel-wert small { margin-left: 3px; }
  .kreiskachel-wert .zahl.ohne-wert { color: var(--hn-gedaempft); font-weight: 400; }
  .kreiskachel > .automatik-abzeichen { align-self: flex-start; margin: 6px 0 10px; }
  .kreiskachel-soll { flex: 1; min-width: 0; text-align: center; font-size: var(--hn-schrift-14); font-weight: 600; line-height: 1.15; }
  .kreiskachel-laden { flex-direction: column; }
  .kreiskachel-laden .rueckmeldung { min-height: 0; }
  .kreiskachel-laden .rueckmeldung:not([data-belegt]) { display: none; }
  .kreiskachel-laden.blinkt { animation: taste-abgewiesen 0.6s ease-in-out 2; }

  /* Farbe nach Temperatur. Schwarz oder Weiß hält auf dem Ton 4,5:1; Flächen darauf rücken von der
     Schrift weg. Ohne relative Farben im Browser bleibt die Kachel neutral. */
  @supports (color: color(from transparent srgb r g b)) {
    .kreiskachel.bunt {
      --kachel-schrift: ${gegenpol("var(--kachel-ton)")};
      --kachel-fern: ${fernpol("var(--kachel-ton)")};
      background: linear-gradient(155deg, color-mix(in srgb, var(--kachel-fern) 18%, var(--kachel-ton)), var(--kachel-ton));
      color: var(--kachel-schrift);
    }
    .kreiskachel.bunt > .befund-kachel, .kreiskachel.bunt > .befund-kachel:hover { background: transparent; color: inherit; }
    .kreiskachel.bunt :is(.kreiskachel-unter, .kreiskachel-soll small, .rueckmeldung) { color: inherit; }
    .kreiskachel.bunt > :is(.kachel-stell, .kachel-fuss, .automatik-abzeichen) {
      background: color-mix(in srgb, var(--kachel-fern) 40%, var(--kachel-ton)); color: inherit;
    }
  }
`;
