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
  /* Schnellzugriff: Kacheln wie die Heizkreise. Oben der Name, unten die Bedienfläche, mindestens 44 px hoch. */
  .schnellzugriff-huelle { container-type: inline-size; }
  .schnellzugriff-huelle > .gitter { grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); }
  @container (min-width: 500px) {
    .schnellzugriff-huelle > .gitter { grid-template-columns: repeat(auto-fill, minmax(165px, 1fr)); }
  }
  .schnellzugriff-huelle :is(.taste, .feld) {
    display: flex; flex-direction: column; align-items: stretch; gap: 0; margin: 0;
    padding: 12px; border-radius: var(--hn-radius-karte); background: var(--hn-flaeche); text-align: left;
  }
  .schnellzugriff-huelle .taste { padding: 11px; }
  .schnellzugriff-huelle :is(.taste, .feld) > .beschriftung { padding: 0 2px; font-size: var(--hn-schrift-14); font-weight: 600; }
  .schnellzugriff-huelle .taste-huelle .beschriftung { padding-right: 26px; }
  .schnellzugriff-huelle .feld > .beschriftung { align-items: flex-start; justify-content: space-between; margin: 0; }
  .schnellzugriff-huelle .feld > .beschriftung > span { color: var(--hn-text); }
  /* Der Anlagenteil steht als Unterzeile, wie das Programm an der Heizkreiskachel. */
  .schnellzugriff-huelle .teil-punkt { display: none; }
  .schnellzugriff-huelle .beschriftung [data-roh] { display: block; font-size: var(--hn-schrift-12); font-weight: 400; color: var(--hn-gedaempft); overflow-wrap: anywhere; }
  .schnellzugriff-huelle .rueckmeldung { padding: 2px 2px 0; font-size: var(--hn-schrift-12); }
  .schnellzugriff-huelle .feld > .rueckmeldung:empty { display: none; }
  /* Das Symbol steht als Bedienfläche unten; gedrückt wird die ganze Kachel. */
  .schnellzugriff-huelle .taste > :first-child {
    display: flex; align-items: center; justify-content: center; order: 1; width: 100%; height: 44px; margin-top: auto;
    border-radius: var(--hn-radius-zeile); background: var(--hn-karte); color: var(--hn-akzent-schrift);
  }
  .schnellzugriff-huelle .taste > .rueckmeldung { margin-bottom: 10px; }
  .schnellzugriff-huelle .feld > select { min-height: 44px; margin-top: auto; border-color: transparent; border-radius: var(--hn-radius-zeile); font-size: var(--hn-schrift-13); font-weight: 600; padding: 8px 6px 8px 10px; text-overflow: ellipsis; background: var(--hn-karte); }
  .schnellzugriff-huelle .feld > .beschriftung { margin-bottom: 10px; }
`;
