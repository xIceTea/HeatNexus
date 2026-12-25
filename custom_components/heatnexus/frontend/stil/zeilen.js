/** Stil: Zeilen und Statuszeilen der Karten. Zusammengesetzt in `stil.js`. */

export const ZEILEN = `
  /* --- Zeilen ---------------------------------------------------------- */
  .zeile {
    display: flex; align-items: center; gap: 12px;
    padding: 10px 12px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche);
  }
  .zeile + .zeile { margin-top: 6px; }
  .zeile .text { flex: 1; min-width: 0; }
  .zeile .titel { font-size: var(--hn-schrift-14); font-weight: 600; }
  .zeile .unter { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  /* Rechte Spalte einer Zeile: großer Wert, darunter die Bezeichnung. */
  .zeile .rechts { text-align: right; min-width: 0; }
  .zeile .wert {
    font-size: var(--hn-zahl-20); font-weight: 600; line-height: 1.2;
    overflow-wrap: anywhere;
  }
  .zeile .wert.lang { font-size: var(--hn-schrift-14); }
  .zeile .bezeichnung { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); margin-top: 2px; }
  .betriebsart-klein { font-size: var(--hn-schrift-12); font-weight: 600; margin-top: 2px; }
  .betriebsart-klein.heizt { color: var(--hn-warm); }
  .betriebsart-klein.abgesenkt { color: var(--hn-wert); }
  .kreis-symbole { display: flex; gap: 10px; margin-left: 12px; }
  /* Abweichung der Automatik unter der Betriebsart; Sonne warm, alles andere in der Farbe der Marken. */
  .automatik-abzeichen {
    display: inline-flex; align-items: center; gap: 4px; margin-top: 4px; padding: 2px 8px 2px 6px;
    border: none; border-radius: var(--hn-radius-pille); font: inherit; font-size: var(--hn-schrift-12); font-weight: 600; cursor: pointer;
    color: var(--hn-marke); background: var(--hn-marke-hauch);
    --mdc-icon-size: 15px;
  }
  .automatik-abzeichen[hidden] { display: none; }
  .automatik-abzeichen[data-zustand="sonnentag"] {
    color: var(--hn-sonne); background: var(--hn-sonne-hauch);
  }
  .kreis-symbole ha-icon { --mdc-icon-size: 20px; opacity: 0.7; }
  .kreis-symbole ha-icon.heizt { color: var(--hn-warm); opacity: 1; }
  .kreis-symbole ha-icon.abgesenkt { color: var(--hn-wert); opacity: 1; }
  .status-zeile {
    display: flex; align-items: center; gap: 12px; padding: 8px 0;
    border-bottom: 1px solid var(--hn-flaeche);
  }
  .status-zeile:last-child { border-bottom: none; }
  /* Über einer Abschnittskopfzeile zieht die Kopfzeile die Linie; transparent hält die Höhe. */
  .status-zeile:has(+ .status-abschnitt) { border-bottom-color: transparent; }
  .status-zeile:has(+ .trenner) { border-bottom-color: transparent; }
  .status-zeile .titel {
    flex: 1; font-size: var(--hn-schrift-14); min-width: min-content;
  }
  /* Neben einem Zahlenfeld gibt der Name nach; sonst rutscht das Feld in eine eigene Zeile. */
  .status-zeile:has(> .zahl-feld) .titel { min-width: 0; }
  /* Der Name bricht zwischen Wörtern um und bleibt ganz; gekürzt wird nur der Wert. */
  /* Lange Werte (z.B. ein ganzes Zeitprogramm) sprengten die Karte über
     zwanzig Zeilen. Sie werden gekürzt; der volle Text steht im Tooltip und
     in der Detailansicht. */
  .status-zeile .wert {
    font-weight: 600; font-size: var(--hn-schrift-14); color: var(--hn-wert);
    max-width: 60%; text-align: right;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  /* In der Regelung bleibt der Name ganz; ein langer Wert bricht um. */
  .status-zeile.umbruch .titel { flex: none; }
  .status-zeile.umbruch .wert { flex: 1; max-width: none; white-space: pre-line; }
  /* Tabelle: Name links, Zahlen rechts und in gleicher Breite, die Summe unter einer Linie. */
  .tabelle {
    width: 100%; border-collapse: collapse;
    font-size: var(--hn-schrift-13); font-variant-numeric: tabular-nums;
  }
  .tabelle th {
    padding: 0 0 6px; text-align: left;
    font-size: var(--hn-schrift-12); font-weight: 400; color: var(--hn-gedaempft);
  }
  .tabelle td { padding: 3px 0; overflow-wrap: anywhere; }
  .tabelle .zahl { padding-left: 16px; text-align: right; white-space: nowrap; }
  .tabelle td.zahl { font-weight: 600; }
  .tabelle .summe td { padding-top: 6px; border-top: 1px solid var(--hn-linie); font-weight: 600; }
  .status-zeile.mit-teil .titel { white-space: normal; overflow-wrap: anywhere; }
  .status-zeile .wert.zustand { color: var(--hn-gut); }
  .status-zeile .wert.gesperrt { color: var(--hn-info); }
  .status-erzeuger + .status-erzeuger { border-top: 1px solid var(--hn-flaeche); }
  .status-erzeuger > summary {
    display: flex; align-items: center; gap: 12px; padding: 10px 0; cursor: pointer; list-style: none;
    border-radius: var(--hn-radius-feld);
  }
  .status-erzeuger > summary::-webkit-details-marker { display: none; }
  .status-erzeuger[open] > summary { border-bottom: 1px solid var(--hn-flaeche); }
  .erzeuger-name { font-weight: 600; font-size: var(--hn-schrift-14); flex: none; }
  .erzeuger-werte {
    flex: 1; min-width: 0; text-align: right; font-weight: 600; font-size: var(--hn-schrift-14); color: var(--hn-wert);
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .status-erzeuger .pfeil { --mdc-icon-size: 20px; opacity: 0.6; transform: rotate(-90deg); transition: transform var(--hn-dauer); }
  .status-erzeuger[open] > summary .pfeil { transform: none; }
  .abhilfe {
    font-size: var(--hn-schrift-13); color: var(--hn-gedaempft);
    padding: 0 0 8px; white-space: pre-line;
  }
  ha-icon { --mdc-icon-size: 22px; opacity: 0.85; flex: none; }
  .stoerspeicher-kopf, .status-abschnitt {
    margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--hn-flaeche);
    font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft);
  }
  .stoerspeicher-kacheln { display: grid; }
  .stoerspeicher-kachel, .stoerspeicher-zeile {
    display: grid; grid-template-columns: 36px minmax(0, 1fr) 32px; gap: 12px; align-items: center;
    padding: 8px; cursor: pointer;
  }
  .stoerspeicher-kachel { padding: 8px 12px; border-radius: var(--hn-radius-zeile); background: var(--hn-ton); }
  .stoerspeicher-kachel .stoerspeicher-text { font-weight: 600; }
  .stoerspeicher-kachel .stoerspeicher-herkunft { color: var(--hn-farbe); }
  .stoerspeicher-zeile { border-bottom: 1px solid var(--hn-flaeche); }
  .stoerspeicher-zeile:last-child { border-bottom: none; }
  .stoerspeicher-taste, .stoerspeicher-muell {
    background: none; border: none; color: var(--hn-gedaempft); cursor: pointer; padding: 4px;
    display: flex; align-items: center; justify-content: center; border-radius: var(--hn-radius-feld);
  }
  .stoerspeicher-taste { color: var(--hn-farbe); }
  .stoerspeicher-kopf { display: flex; align-items: center; gap: 8px; }
  .stoerspeicher-leeren {
    margin-left: auto; background: none; border: 0; border-radius: var(--hn-radius-feld);
    color: var(--hn-gedaempft); font: inherit; font-weight: 500; padding: 3px 8px; cursor: pointer;
  }
  .stoerspeicher-leeren:hover { background: var(--hn-flaeche); color: var(--hn-text, inherit); }
  .stoerspeicher-leeren[hidden] { display: none; }
  .stoerspeicher-taste:hover, .stoerspeicher-muell:hover { background: var(--hn-flaeche); }
  .stoerspeicher-text { font-size: var(--hn-schrift-14); overflow-wrap: anywhere; }
  .stoerspeicher-herkunft { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .meldung-anzahl .titel { white-space: normal; }
  .stoerspeicher-symbol {
    width: 36px; height: 36px; border-radius: var(--hn-radius-feld); display: flex; align-items: center; justify-content: center;
    background: var(--hn-ton); color: var(--hn-farbe);
  }
  .stoerspeicher-symbol ha-icon { opacity: 1; }
  .stoerspeicher-kachel.alarm, .stoerspeicher-symbol.alarm { --hn-ton: var(--hn-fehler-hauch); --hn-farbe: var(--hn-fehler); }
  .stoerspeicher-kachel.fehler, .stoerspeicher-symbol.fehler { --hn-ton: var(--hn-warnung-hauch); --hn-farbe: var(--hn-warnung); }
  .stoerspeicher-kachel.info, .stoerspeicher-symbol.info { --hn-ton: var(--hn-info-hauch); --hn-farbe: var(--hn-info); }
  .stoerspeicher-symbol.erledigt { --hn-ton: var(--hn-flaeche); --hn-farbe: var(--hn-aus); }
  .stoerspeicher-kachel .stoerspeicher-symbol { background: var(--hn-vertiefung); }
  .stoerspeicher-ende { display: flex; justify-content: center; }
`;
