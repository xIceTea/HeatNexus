/** Stil: Die Hilfe (teile/hilfe.js, teile/hilfethemen.js). Zusammengesetzt in `stil.js`. */

export const HILFE = `
  .hilfe-seite { container: hilfe / inline-size; }
  .hilfe-seite > * { margin: 0 0 12px; }
  .hilfe-seite [hidden] { display: none; }
  .hilfe-suchfeld {
    display: flex; align-items: center; gap: 10px; height: 48px; box-sizing: border-box; padding: 0 14px;
    border-radius: var(--hn-radius-karte); background: var(--hn-flaeche); color: var(--hn-gedaempft); --mdc-icon-size: 20px;
  }
  .hilfe-suchfeld:focus-within { box-shadow: 0 0 0 2px var(--hn-akzent); }
  .hilfe-suche {
    flex: 1; min-width: 0; height: 100%; padding: 0; border: 0; outline: none; background: none; color: var(--hn-text);
    font: inherit; font-size: var(--hn-schrift-17); -webkit-appearance: none; appearance: none;
  }
  .hilfe-gitter { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  @container hilfe (min-width: 640px) { .hilfe-gitter { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
  .hilfe-kachel {
    display: flex; flex-direction: column; align-items: flex-start; min-height: 104px; min-width: 0; padding: 14px; box-sizing: border-box;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-karte); background: var(--hn-karte);
    color: var(--hn-text); font: inherit; text-align: left; cursor: pointer;
  }
  .hilfe-kachel:hover { background: var(--hn-flaeche); }
  .hilfe-kachel ha-icon {
    display: grid; place-items: center; width: 38px; height: 38px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); color: var(--hn-akzent-schrift); --mdc-icon-size: 22px;
  }
  .hilfe-kachel b { margin-top: auto; padding-top: 12px; max-width: 100%; font-weight: 600; overflow-wrap: anywhere; hyphens: auto; }
  .karte.hilfe-karte { padding: 4px 16px; }
  .hilfe-zeile, .hilfe-begriffe > summary {
    display: flex; align-items: center; gap: 12px; width: 100%; min-height: 56px; padding: 8px 0; box-sizing: border-box;
    border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; list-style: none;
  }
  .hilfe-zeile + .hilfe-zeile { border-top: 1px solid var(--hn-linie); }
  .hilfe-zeile span { flex: 1; min-width: 0; }
  .hilfe-zeile :is(b, small) { display: block; overflow-wrap: anywhere; }
  .hilfe-zeile b, .hilfe-begriffe > summary b { font-weight: 600; }
  .hilfe-zeile small { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .hilfe-zeile ha-icon { color: var(--hn-gedaempft); --mdc-icon-size: 20px; }
  .hilfe-begriffe > summary b { flex: 1; }
  .hilfe-seite summary::-webkit-details-marker { display: none; }
  .hilfe-seite summary { border-radius: var(--hn-radius-feld); }
  .hilfe-fenster { max-width: 480px; }
  .hilfe-fensterkopf { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
  .hilfe-fensterkopf .dialog-titel { margin: 0; min-width: 0; overflow-wrap: anywhere; }
  .hilfe-zu {
    flex: none; display: grid; place-items: center; width: 44px; height: 44px; padding: 0; border: 0; border-radius: var(--hn-radius-kreis);
    background: var(--hn-flaeche); color: inherit; cursor: pointer;
  }
  .hilfe-zu:hover { background: var(--hn-linie); }
  /* Am Handy steht das Fenster unten, in Reichweite des Daumens. */
  @media (max-width: 600px) {
    .hilfe-schleier { align-items: flex-end; padding: var(--hn-rand-oben) 0 0; }
    .hilfe-fenster {
      max-width: none; box-sizing: border-box; border-width: 1px 0 0; border-radius: var(--hn-radius-karte) var(--hn-radius-karte) 0 0;
      padding-bottom: var(--hn-rand-unten);
    }
  }
  .hilfe-eintrag { border-top: 1px solid var(--hn-linie); }
  .hilfe-eintrag summary {
    display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 6px 0; box-sizing: border-box; list-style: none; cursor: pointer;
    font-weight: 500;
  }
  .hilfe-eintrag summary span { flex: 1; min-width: 0; }
  .hilfe-seite .pfeil { --mdc-icon-size: 20px; opacity: 0.6; transition: transform var(--hn-dauer); }
  .hilfe-seite details[open] > summary > .pfeil { transform: rotate(180deg); }
  /* Die Texte tragen Absätze und Aufzählungen als Zeilenumbruch, kein Markup. */
  .hilfe-eintrag p { margin: 0 0 12px; opacity: 0.85; white-space: pre-line; }
  .hilfe-leer { color: var(--hn-gedaempft); padding: 6px 0; }
`;
