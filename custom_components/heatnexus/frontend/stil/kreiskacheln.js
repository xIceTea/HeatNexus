/** Stil: Kacheln der Karte „Heizkreise und Warmwasser“ (teile/kreiskacheln.js). Zusammengesetzt in `stil.js`. */

export const KREISKACHELN = `
  /* --- Heizkreise und Warmwasser als Kacheln --------------------------- */
  .kreiskacheln-huelle { container-type: inline-size; }
  /* Je 165 px Platz eine Spalte, mindestens zwei, auf breiten Karten höchstens 280 px; die Zahlen rechnet kachelspalten() ohne einzelnen Rest. */
  .kreiskacheln { display: grid; gap: 10px; grid-template-columns: repeat(var(--spalten-2), minmax(0, 1fr)); }
  .kreiskacheln > :last-child { grid-column: var(--rest-2); }
  @container (min-width: 515px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-3), minmax(0, 280px)); }
    .kreiskacheln > :last-child { grid-column: var(--rest-3); }
  }
  @container (min-width: 690px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-4), minmax(0, 280px)); }
    .kreiskacheln > :last-child { grid-column: var(--rest-4); }
  }
  @container (min-width: 865px) {
    .kreiskacheln { grid-template-columns: repeat(var(--spalten-5), minmax(0, 280px)); }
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
  .kreiskachel > .befund-kachel:not(.klickbar) { cursor: default; }
  .kreiskachel-name { font-size: var(--hn-schrift-14); font-weight: 600; hyphens: auto; overflow-wrap: anywhere; }
  .kreiskachel > .befund-kachel { position: relative; gap: 0; }
  /* Beide Zeilen lassen rechts Platz für das Symbol; langer Text bricht davor um. */
  .kreiskachel > .befund-kachel > :is(.kreiskachel-name, .kreiskachel-unter) { padding-right: 28px; }
  /* Jedes Symbol sitzt in einem gleich großen Ring; Ziffern füllen ihr Bild nur zur Hälfte und stehen deshalb größer. */
  .kreiskachel-symbol {
    position: absolute; top: -2px; right: 0; box-sizing: border-box; display: grid; place-items: center; width: 22px; height: 22px;
    border: 1.5px solid; border-radius: var(--hn-radius-kreis); --mdc-icon-size: 14px; color: var(--hn-gedaempft); pointer-events: none;
  }
  .kreiskachel-symbol.ziffer { --mdc-icon-size: 20px; }
  .kreiskachel.bunt .kreiskachel-symbol { color: var(--hn-text); }
  .kreiskachel-unter { min-height: 1.4em; hyphens: auto; overflow-wrap: anywhere; font-size: var(--hn-schrift-12); line-height: 1.4; color: var(--hn-gedaempft); }
  /* Unten verankert: So stehen die Zahlen einer Reihe auch bei umbrochenem Namen auf einer Höhe. */
  .kreiskachel-wert { margin-top: auto; padding-top: 8px; white-space: nowrap; }
  .kreiskachel-was { display: block; font-size: var(--hn-schrift-12); font-weight: 400; line-height: 1.4; letter-spacing: 0; color: var(--hn-gedaempft); }
  .kreiskachel-was[hidden] { display: none; }
  .kreiskachel-wert small { margin-left: 3px; }
  .kreiskachel-wert .zahl.ohne-wert { color: var(--hn-gedaempft); font-weight: 400; }
  .kreiskachel > .automatik-abzeichen { align-self: flex-start; margin: 6px 0 0; }
  /* Zwischen Zahl und Fuß kann ein verborgenes Abzeichen stehen; der Abstand hängt deshalb am Fuß selbst. */
  .kreiskachel > :is(.kachel-stell, .kachel-fuss) { margin-top: 10px; }
  .kreiskachel > [hidden] { display: none; }
  .kreiskachel-soll { flex: 1; font-size: var(--hn-schrift-14); }
  .kreiskachel-laden { flex-direction: column; }
  .kreiskachel-laden .rueckmeldung { min-height: 0; }
  .kreiskachel-laden .rueckmeldung:not([data-belegt]) { display: none; }
  /* Die Rückmeldung steht an der Stelle der Beschriftung; so bleibt die Taste gleich hoch. */
  .kreiskachel-laden .rueckmeldung { font-size: var(--hn-schrift-12); line-height: 1.25; }
  .kreiskachel-laden:has(> .rueckmeldung[data-belegt]) > .beschriftung { display: none; }
  .kreiskachel-laden.blinkt { animation: taste-abgewiesen 0.6s ease-in-out 2; }

  /* Farbe nach Temperatur: ein zarter Ton auf der ruhigen Fläche, die Schrift bleibt die gewohnte. */
  .kreiskachel.bunt { background: color-mix(in srgb, var(--kachel-ton) 24%, var(--hn-flaeche)); }
  .kreiskachel.bunt :is(.kreiskachel-unter, .kreiskachel-soll small, .rueckmeldung) { color: var(--hn-text); }
  .kreiskachel.bunt > :is(.kachel-stell, .kachel-fuss) { background: color-mix(in srgb, var(--kachel-ton) 8%, var(--hn-karte)); }
`;
