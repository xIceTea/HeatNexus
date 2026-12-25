/** Stil: Kacheln der Karte „Heizkreise und Warmwasser“ (teile/kreiskacheln.js). Zusammengesetzt in `stil.js`. */

import { POL, gegenpol } from "./zeitprogramme.js";

// Das Gegenstück zur Schriftfarbe: Eine Fläche, die sich dorthin mischt, gewinnt an Kontrast.
const FERN = `calc(1 - ${POL})`;
const fernpol = (grund) => `color(from ${grund} srgb-linear ${FERN} ${FERN} ${FERN})`;

export const KREISKACHELN = `
  /* --- Heizkreise und Warmwasser als Kacheln --------------------------- */
  .kreiskacheln-huelle { container-type: inline-size; }
  /* Je 180 px Platz eine Spalte, mindestens zwei; die Zahlen rechnet kachelspalten() ohne einzelnen Rest. */
  .kreiskacheln { display: grid; gap: 10px; grid-template-columns: repeat(var(--spalten-2), minmax(0, 1fr)); }
  .kreiskacheln > :last-child { grid-column: var(--rest-2); }
  @container (min-width: 560px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-3), minmax(0, 1fr)); }
    .kreiskacheln > :last-child { grid-column: var(--rest-3); }
  }
  @container (min-width: 750px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-4), minmax(0, 1fr)); }
    .kreiskacheln > :last-child { grid-column: var(--rest-4); }
  }
  @container (min-width: 940px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-5), minmax(0, 1fr)); }
    .kreiskacheln > :last-child { grid-column: var(--rest-5); }
  }
  .kreiskachel-weitere { margin-top: 10px; }
  .kreiskachel-weitere > summary + :is(.status-zeile, .status-eintrag) { margin-top: 4px; }
  .kreis-dazu { margin-top: 10px; }
  /* In der Anordnung trägt der Rahmen nur „Entfernen“; die Kacheln einer Reihe bleiben gleich hoch. */
  .status-eintrag.kreis-eintrag { cursor: default; }
  .kreis-eintrag > .kreiskachel { flex: 1; }
  /* Die Karte ist oft nur eine Spalte breit; „Hinzugefügt“ steht deshalb immer unter der Zeile. */
  .kreis-eintrag.hinzugefuegt > .status-zeile { flex-wrap: wrap; row-gap: 2px; }
  .kreis-eintrag.hinzugefuegt .titel:has(+ .marke-dazu) { flex: 1; }
  .kreis-eintrag.hinzugefuegt > .status-zeile > .marke-dazu { order: 9; flex: 1 0 100%; }
  .kreiskachel { font-variant-numeric: tabular-nums; }
  .kreiskachel > .befund-kachel { gap: 0; }
  .kreiskachel > .befund-kachel:not(.klickbar) { cursor: default; }
  .kreiskachel-name { font-size: var(--hn-schrift-14); font-weight: 600; overflow-wrap: anywhere; }
  .kreiskachel-unter { min-height: 1.4em; font-size: var(--hn-schrift-12); line-height: 1.4; color: var(--hn-gedaempft); }
  .kreiskachel-wert { margin-top: 8px; white-space: nowrap; }
  .kreiskachel-wert small { margin-left: 3px; }
  .kreiskachel-wert .zahl.ohne-wert { color: var(--hn-gedaempft); font-weight: 400; }
  .kreiskachel > .automatik-abzeichen { align-self: flex-start; margin: 6px 0 0; }
  /* Zwischen Zahl und Fuß kann ein verborgenes Abzeichen stehen; der Abstand hängt deshalb am Fuß selbst. */
  .kreiskachel > :is(.kachel-stell, .kachel-fuss) { margin-top: 10px; }
  .kreiskachel-soll { flex: 1; font-size: var(--hn-schrift-14); }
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
