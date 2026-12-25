/** Stil: Tasten und Rückmeldungen. Zusammengesetzt in `stil.js`. */

export const TASTEN = `
  /* --- Tasten ---------------------------------------------------------- */
  .taste {
    display: flex; flex-direction: column; align-items: center; gap: 8px;
    padding: 16px 10px; border-radius: var(--hn-radius-taste); cursor: pointer;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-flaeche);
    color: inherit; font: inherit; text-align: center;
  }
  .taste:hover { background: var(--hn-linie); }
  .taste .beschriftung { font-size: var(--hn-schrift-13); font-weight: 600; }
  .taste.an { border-color: color-mix(in srgb, var(--hn-akzent) 50%, transparent); color: var(--hn-akzent-schrift); }
  /* Läuft die Ladung, bricht dieselbe Taste sie ab. Eigene Farbe statt der
     von „an": Warm sagt, dass ein Druck hier einen Gegenbefehl auslöst. */
  .taste.abbrechen { border-color: color-mix(in srgb, var(--hn-warm) 55%, transparent); color: var(--hn-warm); }
  /* Zweimal rot aufblitzen, wenn die Anlage einen Eingriff nicht annimmt.
     Der Grund steht klein darunter und wird sonst überlesen. */
  @keyframes taste-abgewiesen {
    0%, 100% { border-color: var(--hn-fehler-hauch); }
    50% { border-color: var(--hn-fehler); background: var(--hn-fehler-hauch); }
  }
  .taste.blinkt { animation: taste-abgewiesen 0.6s ease-in-out 2; }
  /* Gesperrt, aber ohne Wartezeiger: Die Anlage braucht für eine Antwort gut
     zwei Sekunden, und dass etwas läuft, sagt die Zeile darunter. */
  .taste[disabled] { opacity: var(--hn-gesperrt); cursor: default; }
  /* Jede Taste antwortet gleich: ein kurzer Übergang unter dem Zeiger, ein leichtes Eindrücken beim Tippen. */
  .taste, .zp-taste, .dialog-taste, .automatik-knopf, .befund-sprung, .zahl-taste, .regler button {
    transition: background-color var(--hn-dauer), border-color var(--hn-dauer), color var(--hn-dauer), transform var(--hn-dauer);
  }
  @media (prefers-reduced-motion: no-preference) {
    :is(.taste, .zp-taste, .dialog-taste, .automatik-knopf, .befund-sprung, .zahl-taste, .regler button):active:not(:disabled) {
      transform: scale(0.98);
    }
  }
  select {
    width: 100%; padding: 9px 10px; border-radius: var(--hn-radius-feld);
    background: var(--hn-flaeche); color: inherit;
    border: 1px solid var(--hn-linie); font: inherit;
  }
  .rueckmeldung { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); min-height: 14px; }
  .rueckmeldung.laeuft { color: var(--hn-akzent-schrift); }
  .rueckmeldung.erfolg { color: var(--hn-gut); }
  .rueckmeldung.fehler { color: var(--hn-fehler); }
  .rueckmeldung.wartet { color: var(--hn-warm); }
  /* Schnellzugriff: am Handy Felder über die ganze Zeile, breit zwei nebeneinander wie die Tasten. */
  .schnellzugriff-huelle { container-type: inline-size; }
  .schnellzugriff-huelle .feld { margin-top: 0; }
  .schnellzugriff-huelle .feld > .rueckmeldung:empty { display: none; }
  .schnellzugriff-huelle .ganze-zeile { grid-column: 1 / -1; }
  @container (min-width: 500px) {
    .schnellzugriff-huelle .ganze-zeile:not(:last-child:nth-child(odd)) { grid-column: auto; }
  }
`;
