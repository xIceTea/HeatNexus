/** Stil: Karte „Abruf“ im Reiter „Wartung“. Zusammengesetzt in `stil.js`. */

export const ABRUF = `
  /* --- Karte „Abruf“ --------------------------------------------------- */
  .ab-karte .kartenkopf { flex-wrap: wrap; }
  .ab-karte .kartenkopf h2 { flex: 1 0 auto; max-width: 100%; }
  .abzeichen.ab-abzeichen { padding: 3px 10px; white-space: nowrap; }
  .ab-abzeichen.faellig, .ab-meldung.faellig { background: var(--hn-warnung-hauch); color: var(--hn-warnung); }
  .ab-abzeichen.dringend, .ab-meldung.dringend { background: var(--hn-fehler-hauch); color: var(--hn-fehler); }
  /* Lange Namen wie „Neustart-Hinweis voraussichtlich am“ brechen um, statt abgeschnitten zu werden. */
  .ab-karte .status-zeile .titel { white-space: normal; overflow-wrap: anywhere; }
  .ab-link {
    flex: none; color: var(--hn-akzent-schrift); font-weight: 600;
    text-decoration: underline; text-underline-offset: 2px;
  }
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
`;
