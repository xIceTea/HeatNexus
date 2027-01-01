/** Stil: Tasten und Rückmeldungen. Zusammengesetzt in `stil.js`. */

export const TASTEN = `
  /* --- Tasten ---------------------------------------------------------- */
  .taste {
    display: flex; flex-direction: column; align-items: center; gap: 8px;
    padding: 16px 10px; border-radius: var(--hn-radius-taste); cursor: pointer;
    background: var(--hn-flaeche);
    border: 1px solid transparent;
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
  /* Eingabefelder; ohne Gewicht, damit eine Klasse nur Breite oder Schrift nennt. */
  :where(select, input:not([type="checkbox"], [type="range"], [type="color"])) {
    min-height: var(--hn-hoehe-feld); padding: 8px 10px; border-radius: var(--hn-radius-feld);
    background: var(--hn-flaeche); color: inherit;
    border: 1px solid var(--hn-linie); font: inherit; font-size: var(--hn-schrift-14);
  }
  select { width: 100%; }
  /* Segmente; bricht der Text um, wächst die Taste. */
  :is(.automatik-segment, .automatik-tagwahl, .zp-reiter, .befund-umschalter) > button { min-height: var(--hn-hoehe-feld); }
  /* Kästchen zum Ankreuzen, überall gleich. */
  input[type="checkbox"] { flex: none; width: 18px; height: 18px; margin: 0; accent-color: var(--hn-akzent); }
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
  /* Das Fragezeichen der Taste steht an derselben Stelle und in derselben Größe wie das am Auswahlfeld. */
  .schnellzugriff-huelle .fragezeichen.auf-taste { top: 12px; right: 12px; width: 18px; height: 18px; font-size: var(--hn-schrift-11); }
  .schnellzugriff-huelle .feld > .beschriftung { align-items: flex-start; justify-content: space-between; margin: 0; }
  .schnellzugriff-huelle .feld > .beschriftung > span { color: var(--hn-text); }
  /* Der Anlagenteil steht als Unterzeile, wie das Programm an der Heizkreiskachel. */
  .schnellzugriff-huelle .teil-punkt { display: none; }
  .schnellzugriff-huelle .beschriftung [data-roh] { display: block; font-size: var(--hn-schrift-12); font-weight: 400; color: var(--hn-gedaempft); overflow-wrap: anywhere; }
  /* Die Zeile der Rückmeldung hält ihren Platz, damit die Kacheln nicht springen. */
  .schnellzugriff-huelle .rueckmeldung { box-sizing: content-box; min-height: 1.4em; padding: 2px 2px 0; font-size: var(--hn-schrift-12); line-height: 1.4; }
  /* Das Symbol steht als Bedienfläche unten; gedrückt wird die ganze Kachel. */
  .schnellzugriff-huelle .taste > :first-child {
    display: flex; align-items: center; justify-content: center; order: 1; width: 100%; height: 44px; margin-top: auto;
    border-radius: var(--hn-radius-zeile); background: var(--hn-karte); color: var(--hn-akzent-schrift);
  }
  .schnellzugriff-huelle :is(.taste, .feld) > .rueckmeldung { margin-bottom: 10px; }
  /* Der Text bricht um, das Auswahlfeld liegt unsichtbar darüber und öffnet die Liste. */
  .auswahl-text { display: none; }
  .schnellzugriff-huelle .auswahl-huelle {
    position: relative; order: 1; display: flex; align-items: center; justify-content: center; box-sizing: border-box; min-height: 44px; margin-top: auto;
    padding: 5px 19px 5px 7px; text-align: center; border-radius: var(--hn-radius-zeile); background: var(--hn-karte);
  }
  .schnellzugriff-huelle .auswahl-huelle::after {
    content: ""; position: absolute; right: 9px; top: 50%; width: 5px; height: 5px; margin-top: -5px;
    border: solid var(--hn-gedaempft); border-width: 0 1.5px 1.5px 0; transform: rotate(45deg);
  }
  .schnellzugriff-huelle .auswahl-text {
    display: block; min-width: 0; font-size: var(--hn-schrift-13); font-weight: 500; line-height: 1.25; hyphens: auto; -webkit-hyphens: auto; overflow-wrap: anywhere;
  }
  .schnellzugriff-huelle .auswahl-huelle > select { position: absolute; inset: 0; height: 100%; opacity: 0; cursor: pointer; }
  .schnellzugriff-huelle .auswahl-huelle:has(> select:focus-visible) { outline: 2px solid var(--hn-akzent); outline-offset: 2px; }
`;
