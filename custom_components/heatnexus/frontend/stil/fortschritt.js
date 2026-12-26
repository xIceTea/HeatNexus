/** Balken und Stand eines Kennwerts, der noch Tage zählt. Teil von `stil.js`. */

export const FORTSCHRITT = `
  /* In der Kachel steht der Balken unten, damit er neben den Spuren der Nachbarn liegt. */
  .fortschritt { display: flex; flex: 1; flex-direction: column; gap: 6px; min-width: 0; }
  .fortschritt-text { font-size: var(--hn-schrift-13); font-weight: 600; line-height: 1.3; color: var(--hn-text); overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
  .fortschritt-balken { display: block; height: 5px; margin-top: auto; overflow: hidden; border-radius: var(--hn-radius-pille); background: var(--hn-linie); }
  .fortschritt-balken > i { display: block; height: 100%; border-radius: inherit; background: var(--hn-akzent); }
`;
