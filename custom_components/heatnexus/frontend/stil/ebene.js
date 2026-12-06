/** Stil: Service- und Werksebene auf Zeit, vom langen Druck bis zur offenen Ansicht. Zusammengesetzt in `stil.js`. */

export const EBENE = `
  /* --- Service- und Werksebene ---------------------------------------- */
  /* Langer Druck auf den Reiter „Wartung“: Nach einer halben Sekunde füllt sich ein Ring um das Symbol bis zur dritten. */
  .reiter button.eb-halten { -webkit-touch-callout: none; -webkit-user-select: none; user-select: none; }
  .eb-symbol { position: relative; display: inline-grid; place-items: center; }
  .eb-ring {
    position: absolute; left: 50%; top: 50%; width: 34px; height: 34px;
    transform: translate(-50%, -50%) rotate(-90deg); opacity: 0; pointer-events: none;
  }
  .eb-ring circle { fill: none; stroke-width: 3; }
  .eb-ring-spur { stroke: var(--hn-linie); }
  .eb-ring-bogen { stroke: var(--hn-akzent); stroke-dasharray: 100; stroke-dashoffset: 100; stroke-linecap: round; }
  .eb-haelt .eb-ring { opacity: 1; }
  .eb-haelt .eb-ring-bogen { animation: eb-fuellen 2.5s linear forwards; }
  @keyframes eb-fuellen { to { stroke-dashoffset: 0; } }
  @media (prefers-reduced-motion: reduce) {
    .eb-haelt .eb-ring-bogen { animation: none; stroke-dashoffset: 40; }
  }
  .eb-blase {
    position: fixed; z-index: 30; transform: translateX(-50%);
    padding: 5px 9px; border-radius: var(--hn-radius-feld);
    background: var(--hn-text); color: var(--hn-grund);
    font-size: var(--hn-schrift-12); font-weight: 600; white-space: nowrap; pointer-events: none;
    box-shadow: var(--hn-schatten-schwebend);
  }
  .reiter .eb-restzeit { font-weight: 400; font-variant-numeric: tabular-nums; }
  /* „Neu lesen“: Während die Anlage antwortet, dreht sich das Symbol; danach ruht die Taste zehn Sekunden. */
  .zp-taste.eb-neu-lesen.laedt ha-icon { animation: eb-dreht 1s linear infinite; }
  @keyframes eb-dreht { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .zp-taste.eb-neu-lesen.laedt ha-icon { animation: none; } }

  /* Karte im Reiter „Wartung“: je Gerät eine Zeile zum Öffnen. */
  .eb-neben { margin: 0 0 10px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .eb-eintrag { width: 100%; border: 0; font: inherit; color: inherit; text-align: left; cursor: pointer; }
  .eb-eintrag .titel { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .eb-eintrag:hover { background: var(--hn-linie); }
  .eb-eintrag:disabled { opacity: var(--hn-gesperrt); cursor: default; background: var(--hn-flaeche); }
  .eb-eintrag:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 2px; }
  .eb-oeffnen {
    display: inline-flex; align-items: center; gap: 4px; flex: none;
    font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-akzent-schrift);
  }
  .eb-oeffnen ha-icon { --mdc-icon-size: 16px; }

  /* Die offene Ansicht: Kopf mit Sitzung, Ebene als Segment, links die Menüs, rechts die Werte. */
  .eb-karte .kartenkopf { flex-wrap: wrap; }
  .eb-karte .kartenkopf h2 { flex: 1 0 auto; max-width: 100%; }
  .abzeichen.eb-abzeichen { padding: 3px 10px; white-space: nowrap; }
  .abzeichen.eb-nurlesen { background: var(--hn-warm-hauch); color: var(--hn-warm); }
  .eb-frist {
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px;
    font-size: var(--hn-schrift-13); font-variant-numeric: tabular-nums;
  }
  /* Die Geräte der Anlage als dieselben Pillen wie beim Öffnen; sie brechen um, die Seite rollt nicht waagrecht. */
  .eb-karte .eb-geraete { margin-top: 12px; }
  .eb-geraete button { max-width: 100%; overflow-wrap: anywhere; }
  /* Das erste Lesen: eine Zeile mit dem Balken aus dem Reiter „Wartung“; die Werte stehen schon darunter. */
  .eb-fortschritt { margin-top: 12px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  .eb-balken {
    position: relative; height: 8px; margin: 8px 0 4px;
    border-radius: var(--hn-radius-pille); background: var(--hn-flaeche);
  }
  .eb-balken i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--hn-menge); }
  .zp-reiter.eb-segment { display: inline-flex; flex: none; max-width: 100%; margin-top: 14px; }
  .eb-meldung {
    margin: 12px 0 0; padding: 10px 12px; border-radius: var(--hn-radius-zeile);
    font-size: var(--hn-schrift-14); background: var(--hn-flaeche);
  }
  .eb-meldung.gut { background: var(--hn-gut-hauch); color: var(--hn-gut); }
  .eb-meldung.warm { background: var(--hn-warm-hauch); color: var(--hn-warm); }
  .eb-zwei { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 16px; margin-top: 14px; align-items: start; }
  /* Die Menüs sind ein Wähler: am Telefon seine Pillen, auf breiten Bildschirmen eine Liste; gewählt wie dort. */
  @media (min-width: 701px) {
    .eb-menues { display: grid; gap: 4px; }
    .eb-menues button {
      padding: 9px 12px; border: 0; border-radius: var(--hn-radius-taste); background: none;
      font-size: var(--hn-schrift-14); font-weight: 400; text-align: left; color: var(--hn-gedaempft);
    }
    .eb-menues button:not([aria-selected="true"]):hover { color: var(--hn-text); background: var(--hn-flaeche); }
    .eb-menues button[aria-selected="true"] { font-weight: 600; }
  }
  .eb-werte { min-width: 0; }
  .eb-werte-kopf { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin-bottom: 4px; }
  .eb-werte-kopf h3 { margin: 0; flex: 1 0 auto; max-width: 100%; }
  .eb-stand { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); white-space: nowrap; }
  /* Wertzeilen wie im Systemstatus; hier brechen Namen und Werte um, nur stellbare Werte stehen in der Wertfarbe. */
  .eb-werte .status-zeile { gap: 10px; min-height: 44px; padding: 7px 0; }
  .eb-werte .status-zeile .titel { white-space: normal; overflow-wrap: anywhere; }
  .eb-werte .status-zeile .wert {
    max-width: 55%; color: inherit; white-space: normal; overflow-wrap: anywhere; font-variant-numeric: tabular-nums;
  }
  .eb-grund { display: block; margin-top: 2px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .status-zeile .wert.eb-laedt { color: var(--hn-gedaempft); font-style: italic; }
  p.eb-grund { margin: 0 0 4px; }
  .status-zeile.stellbar {
    width: 100%; border: 0; border-bottom: 1px solid var(--hn-flaeche); background: none;
    font: inherit; color: inherit; text-align: left; cursor: pointer;
  }
  .status-zeile.stellbar:last-child { border-bottom: none; }
  .eb-werte .status-zeile.stellbar .wert { color: var(--hn-wert); }
  .eb-werte .status-zeile.stellbar.frisch .wert { color: var(--hn-gut); }
  .status-zeile.stellbar:hover .eb-stift { color: var(--hn-text); }
  .status-zeile.stellbar:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .status-zeile.stellbar:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  .eb-stift { flex: none; --mdc-icon-size: 18px; color: var(--hn-gedaempft); }
  .eb-leer { margin: 14px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  /* Aufnehmen: leise Taste neben der Zeile, aufgenommen im Akzent wie angeheftete Kacheln. */
  .eb-zeile { display: flex; align-items: center; gap: 8px; border-bottom: 1px solid var(--hn-flaeche); }
  .eb-zeile:last-child { border-bottom: none; }
  .eb-zeile > .status-zeile { flex: 1; min-width: 0; border-bottom: none; }
  .zp-taste.eb-aufnahme {
    flex: none; padding: 6px 8px; background: transparent; border-color: transparent;
    color: var(--hn-gedaempft); font-weight: 500;
  }
  .zp-taste.eb-aufnahme:hover { background: var(--hn-flaeche); color: var(--hn-text); }
  .zp-taste.eb-aufnahme[aria-pressed="true"] {
    color: var(--hn-text); background: var(--hn-akzent-hauch);
    border-color: color-mix(in srgb, var(--hn-akzent) 40%, transparent);
  }
  .zp-taste.eb-aufnahme.vorgemerkt { border-style: dashed; border-color: var(--hn-akzent); }
  .zp-taste.eb-aufnahme ha-icon { --mdc-icon-size: 18px; }
  @media (max-width: 700px) { .zp-taste.eb-aufnahme span { display: none; } }
  /* Am Telefon stehen die Menüs als rollende Pillen über den Werten. */
  @media (max-width: 700px) {
    .eb-zwei { grid-template-columns: minmax(0, 1fr); gap: 10px; }
    .eb-menues { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 2px; }
    .eb-menues button { flex: none; white-space: nowrap; }
  }

  /* Rückfrage, Eingabe und Bestätigung */
  .eb-dialog .eb-neben { margin: 12px 0 0; }
  .eb-feldname { margin: 16px 0 6px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .eb-dialog .dialog-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .eb-dialog select { margin-top: 14px; }
  .eb-zahlfeld {
    display: grid; grid-template-columns: 44px minmax(0, 1fr) 44px; align-items: center; gap: 6px;
    margin-top: 14px; padding: 4px; border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-feld);
    background: var(--hn-flaeche);
  }
  .eb-zahlfeld button {
    height: 40px; border: 0; border-radius: calc(var(--hn-radius-feld) - 2px); background: var(--hn-karte);
    color: inherit; font: inherit; font-size: var(--hn-zahl-20); line-height: 1; cursor: pointer;
    box-shadow: var(--hn-schatten-angehoben);
  }
  .eb-zahlfeld input {
    width: 100%; min-width: 0; border: 0; background: transparent; color: inherit; text-align: center;
    font: inherit; font-size: var(--hn-zahl-20); font-weight: 600; font-variant-numeric: tabular-nums;
  }
  .eb-hinweis { margin: 10px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-warm); }
  .eb-laeuft { margin: 12px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .eb-laeuft:empty, .eb-fehler:empty { display: none; }
  .eb-fehler { margin: 12px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-fehler); }
`;
