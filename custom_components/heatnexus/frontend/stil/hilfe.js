/** Stil: Die Hilfe (teile/hilfe.js). Zusammengesetzt in `stil.js`. */

export const HILFE = `
  .hilfe-suche {
    width: 100%;
    box-sizing: border-box;
    margin-bottom: 12px;
    padding: 8px 10px;
    border-radius: var(--hn-radius-feld);
    border: 1px solid var(--hn-linie);
    background: var(--hn-flaeche);
    color: inherit;
    font: inherit;
  }
  .hilfe-eintrag { border-top: 1px solid var(--hn-flaeche); }
  .hilfe-eintrag:first-child { border-top: none; }
  .hilfe-eintrag summary {
    display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 6px 0; box-sizing: border-box; list-style: none; cursor: pointer;
    font-weight: 500; border-radius: var(--hn-radius-feld);
  }
  .hilfe-eintrag summary::-webkit-details-marker { display: none; }
  .hilfe-eintrag summary span { flex: 1; min-width: 0; }
  .hilfe-eintrag .pfeil { --mdc-icon-size: 20px; opacity: 0.6; transition: transform var(--hn-dauer); }
  .hilfe-eintrag[open] .pfeil { transform: rotate(180deg); }
  /* Die Texte tragen Absätze und Aufzählungen als Zeilenumbruch, kein Markup. */
  .hilfe-eintrag p { margin: 0 0 12px; opacity: 0.85; white-space: pre-line; }
  .hilfe-leer { color: var(--hn-gedaempft); padding: 6px 0; }
`;
