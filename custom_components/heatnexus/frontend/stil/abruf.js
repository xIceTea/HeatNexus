/** Stil: Karte „Abruf“ im Reiter „Wartung“. Zusammengesetzt in `stil.js`. */

export const ABRUF = `
  /* --- Karte „Abruf“ --------------------------------------------------- */
  .ab-abzeichen.faellig, .ab-meldung.faellig { background: var(--hn-warnung-hauch); color: var(--hn-warnung); }
  .ab-abzeichen.hinweis, .ab-meldung.hinweis { background: var(--hn-info-hauch); }
  .ab-abzeichen.hinweis { color: var(--hn-info); }
  .ab-abzeichen.dringend, .ab-meldung.dringend { background: var(--hn-fehler-hauch); color: var(--hn-fehler); }
  /* Lange Namen wie „Neustart-Hinweis voraussichtlich am“ brechen um, statt abgeschnitten zu werden. */
  .ab-karte .status-zeile .titel { white-space: normal; overflow-wrap: anywhere; }
  .ab-link {
    flex: none; color: var(--hn-akzent-schrift); font-weight: 600;
    text-decoration: underline; text-underline-offset: 2px;
  }
  button.ab-link { padding: 0; border: 0; background: none; font: inherit; font-weight: 600; cursor: pointer; }
  .ab-link:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 2px; }
  .ab-neben { margin: 8px 0 0; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }

  /* Balken bis zum dringenden Hinweis; der Strich markiert den ersten. */
  .ab-balken {
    position: relative; height: 8px; margin: 8px 0 4px;
    border-radius: var(--hn-radius-pille); background: var(--hn-flaeche);
  }
  .ab-balken i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--hn-menge); }
  .ab-balken.faellig i { background: var(--hn-warnung); }
  .ab-balken.dringend i { background: var(--hn-fehler); }
  .ab-balken b { position: absolute; top: -3px; bottom: -3px; width: 2px; margin-left: -1px; background: var(--hn-text); }
  .ab-achse { position: relative; height: 16px; font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); }
  .ab-achse span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
  .ab-achse .ende { right: 0; transform: none; }
  .ab-meldung {
    margin: 10px 0 0; padding: 10px 12px; border-radius: var(--hn-radius-zeile);
    font-size: var(--hn-schrift-14);
  }
  .ab-meldung .ab-link { margin-left: 6px; color: inherit; }

  /* Sparbestand: ein Häkchen je Funktion, darunter heute und mit der Wahl. */
  .ab-spar-haken { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
  .ab-spar-zeile { display: flex; align-items: center; gap: 8px; font-size: var(--hn-schrift-14); }
  .ab-spar-zeile input { accent-color: var(--hn-akzent); }
  .ab-spar-zeile.gesperrt { color: var(--hn-gedaempft); }
  .ab-spar-grund { font-size: var(--hn-schrift-12); }
  .ab-spar-tabelle { margin-top: 10px; }
  .ab-spar-fuss { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 12px; }
  .ab-spar-fuss .dialog-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .ab-spar-fuss .ab-spar-meldung { margin: 0; }
`;
