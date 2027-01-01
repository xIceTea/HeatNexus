/** Stil: Der Anordnen-Modus (teile/anordnen.js). Zusammengesetzt in `stil.js`. */

export const ANORDNEN = `
  /* --- Anordnen -------------------------------------------------------- */
  .anordnen-leiste {
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    margin: 10px 16px 12px; padding: 10px 14px; border-radius: var(--hn-radius-karte);
    max-height: 45vh; overflow-y: auto;
    background: var(--hn-karte); border: 1px solid var(--hn-linie);
    box-shadow: var(--hn-schatten-angehoben);
  }
  .anordnen-leiste .titel { font-weight: 700; font-size: var(--hn-schrift-14); }
  .anordnen-leiste .hinweis { font-size: var(--hn-schrift-12); flex: 1; min-width: 180px; color: var(--hn-gedaempft); }
  .anordnen-leiste .abstand { flex: 1; }
  .anordnen-taste {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 8px 14px; border-radius: var(--hn-radius-pille); cursor: pointer;
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 600; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .anordnen-taste:hover { background: var(--hn-linie); }
  /* „Fertig“ ist die einzige gefüllte Taste der Leiste. */
  .anordnen-taste.fertig {
    padding: 9px 22px; background: var(--hn-haupttaste); border-color: var(--hn-haupttaste-rand);
    color: var(--hn-haupttaste-text);
  }
  .anordnen-taste.fertig:hover { background: var(--hn-haupttaste); filter: brightness(1.08); }
  .anordnen-taste.mehr { padding: 8px; background: transparent; border-color: transparent; }
  .anordnen-taste.mehr:hover { background: var(--hn-flaeche); }
  .anordnen-taste ha-icon { --mdc-icon-size: 18px; }
  @media (max-width: 700px) {
    .anordnen-leiste .hinweis { flex-basis: 100%; }
    .anordnen-leiste .titel { flex: 1; order: -2; }
    .anordnen-taste.mehr { order: -1; }
    .anordnen-taste.fertig { order: 9; flex: 1 0 100%; justify-content: center; padding: 12px; font-size: var(--hn-schrift-14); }
  }
  /* Die Spaltenwahl sieht aus wie die Anlagenwahl oben – gleiche Geste. */
  /* Umbrechend statt überlaufend: Was auf einem Telefon rechts hinausläuft,
     ist nicht erreichbar. */
  .spaltenwahl { display: flex; flex-wrap: wrap; gap: 4px; max-width: 100%; }
  .spalten-feld { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .wahl-name { font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft); }
  .spaltenwahl button {
    min-width: 34px; padding: 7px 10px; border-radius: var(--hn-radius-pille);
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 600; cursor: pointer;
    color: inherit; opacity: 0.6;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .spaltenwahl button[aria-pressed="true"] {
    opacity: 1; color: var(--hn-text);
    background: var(--hn-gewaehlt-hauch); border-color: var(--hn-gewaehlt-rand);
  }

  /* Die Hülle, die im Anordnen-Modus um jede Karte liegt. Ohne sie müsste die
     Karte selbst die Griffleiste tragen – und jede Kartenart hätte sie neu
     bekommen müssen. */
  .anordner { display: flex; flex-direction: column; min-width: 0; }
  .anordner > .karte, .anordner > .klappkarte {
    flex: 1;
    border-color: var(--hn-linie);
    border-top-left-radius: 0; border-top-right-radius: 0;
  }
  .anordner-griff {
    display: flex; align-items: center; gap: 4px;
    padding: 6px 8px; cursor: grab;
    border: 1px solid var(--hn-linie); border-bottom: none;
    border-radius: var(--hn-radius-karte) var(--hn-radius-karte) 0 0;
    background: var(--hn-flaeche);
  }
  .anordner-griff .name {
    flex: 1; min-width: 0; font-size: var(--hn-schrift-12); font-weight: 600;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .anordner-griff button {
    display: inline-flex; align-items: center; justify-content: center;
    width: 28px; height: 28px; flex: none; border-radius: var(--hn-radius-feld);
    background: var(--hn-karte); border: 1px solid var(--hn-linie);
    color: inherit; font: inherit; cursor: pointer;
  }
  .anordner-griff button:hover { background: var(--hn-linie); }
  .anordner-griff button:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .anordner-griff button ha-icon { --mdc-icon-size: 16px; }
  /* Die Breite ist eine Anzeige, keine Taste – geklickt wird links und rechts
     davon. */
  .anordner-griff .breite {
    flex: none; min-width: 26px; padding: 0 2px;
    font-size: var(--hn-schrift-12); font-weight: 700; text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .anordner.gezogen { opacity: 0.4; }
  .anordner.ziel-vor { box-shadow: -3px 0 0 0 var(--hn-akzent); }
  .anordner.ziel-nach { box-shadow: 3px 0 0 0 var(--hn-akzent); }
  /* Versteckte Karten verschwinden nur außerhalb des Anordnen-Modus. Drin
     bleiben sie blass stehen – sonst wüsste niemand mehr, wo sie hinkommen. */
  .anordner.versteckt > .karte, .anordner.versteckt > .klappkarte {
    opacity: 0.35; filter: grayscale(1);
  }

  /* Ein Eintrag zum Umsortieren in einer Karte (_schieberahmen in teile/bausteine.js): Rahmen, Griffe und
     Trenner wie am Rahmen eines Reiters in kopfleiste.js, die Leiste rechts unter dem Inhalt. */
  .schieberahmen {
    display: flex; flex-direction: column; gap: 2px; min-width: 0; padding: 3px;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--hn-karte);
  }
  .schiebeleiste { display: flex; align-items: center; justify-content: flex-end; gap: 2px; }
  .schiebeleiste .reiter-griff {
    display: inline-grid; place-items: center; width: 30px; height: 30px; padding: 0;
    border: none; border-radius: calc(var(--hn-radius-zeile) - 3px); color: var(--hn-gedaempft);
    background: none; cursor: pointer;
  }
  .schiebeleiste .reiter-griff:hover { background: var(--hn-flaeche); color: var(--hn-text); }
  .schiebeleiste .reiter-griff:disabled { opacity: var(--hn-gesperrt); cursor: default; background: none; }
  .schiebeleiste .reiter-griff ha-icon { --mdc-icon-size: 18px; }
  .schiebeleiste .trenner { width: 1px; height: 18px; margin: 0 3px; background: var(--hn-linie); }
  /* Schnellzugriff: Ziehen und Pfeiltasten am Rahmen; die Taste darin ist gesperrt und trägt keinen eigenen Rand. */
  .schnellzugriff-eintrag { cursor: grab; }
  .schnellzugriff-eintrag.ziel-vor { box-shadow: -3px 0 0 0 var(--hn-akzent); }
  .schnellzugriff-eintrag.ziel-nach { box-shadow: 3px 0 0 0 var(--hn-akzent); }
  .schnellzugriff-eintrag .taste { border-color: transparent; border-radius: calc(var(--hn-radius-zeile) - 3px); }
  /* Systemstatus: Einträge untereinander, die Pfeile rechts daneben; die Linie des Eintrags trägt der Rahmen. */
  .status-eintrag { flex-direction: row; align-items: center; gap: 6px; margin-bottom: 6px; padding-left: 10px; cursor: grab; }
  .status-eintrag > :first-child { flex: 1; min-width: 0; }
  .status-eintrag > .status-zeile { border-bottom: none; }
  .status-eintrag .status-abschnitt { margin-top: 0; border-top: none; }
  .status-eintrag.ziel-vor { box-shadow: 0 -3px 0 0 var(--hn-akzent); }
  .status-eintrag.ziel-nach { box-shadow: 0 3px 0 0 var(--hn-akzent); }
  /* Abweichung vom Standard, nur in der Anordnung: Marke im Kopf, Hinzugefügtes getönt, Entferntes am Fuß der Karte. */
  .karte-angepasst {
    flex: none; padding: 3px 9px; border-radius: var(--hn-radius-pille); background: var(--hn-flaeche);
    font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-akzent-schrift);
  }
  .hinzugefuegt { background: color-mix(in srgb, var(--hn-akzent) 9%, var(--hn-karte)); }
  .schieberahmen.hinzugefuegt { border-color: var(--hn-akzent); }
  .hinzugefuegt > .befund-kachel, .hinzugefuegt > .kachel-rahmen { background: transparent; }
  .marke-dazu { flex: none; font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-akzent-schrift); white-space: nowrap; }
  /* Die Marke steht am Namen, der Wert bleibt rechts. */
  .hinzugefuegt .titel:has(+ .marke-dazu) { flex: 0 1 auto; }
  .status-zeile > .marke-dazu { margin-right: auto; }
  .befund-imblick-eintrag > .marke-dazu, .schnellzugriff-eintrag > .marke-dazu { padding: 6px 9px 0; }
  .entfernt-liste { margin-top: 12px; }
  .entfernt-kopf { font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft); }
  .entfernt-zeile {
    display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 0 9px 0 10px;
    border: 0; border-radius: var(--hn-radius-taste); background: none; color: var(--hn-gedaempft);
    font: inherit; font-size: var(--hn-schrift-14); text-align: left; cursor: pointer;
  }
  .entfernt-zeile:hover { background: var(--hn-flaeche); color: var(--hn-text); }
  .entfernt-name { flex: 1; min-width: 0; text-decoration: line-through; overflow-wrap: anywhere; }
  /* Wahlfenster: Ort unter dem Namen, die weiteren Werte eingeklappt. */
  .imblick-name { min-width: 0; overflow-wrap: break-word; }
  .imblick-ort { display: block; margin-top: 1px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .imblick-weitere { margin-top: 8px; border-top: 1px solid var(--hn-linie); }
  .imblick-weitere > .imblick-zeile { width: 100%; margin-top: 2px; }
  .imblick-weitere > summary {
    display: flex; align-items: center; gap: 8px; min-height: 44px; margin: 0; padding: 0 6px;
    border-radius: var(--hn-radius-feld); cursor: pointer; list-style: none;
  }
  .imblick-weitere > summary::-webkit-details-marker { display: none; }
  .imblick-weitere .imblick-anzahl { flex: 1; font-weight: 400; }
  .imblick-weitere > summary .pfeil { --mdc-icon-size: 20px; transition: transform var(--hn-dauer); }
  .imblick-weitere[open] > summary .pfeil { transform: rotate(180deg); }
  @media (max-width: 700px) {
    .schiebeleiste .reiter-griff { width: 36px; height: 36px; }
    /* Neben Wert und drei Tasten bleibt kein Platz; die Marke rückt unter die Zeile. */
    .status-zeile.hinzugefuegt, .status-eintrag.hinzugefuegt > .status-zeile { flex-wrap: wrap; row-gap: 2px; }
    .hinzugefuegt .titel:has(+ .marke-dazu) { flex: 1; }
    .status-zeile > .marke-dazu { order: 9; flex: 1 0 100%; }
  }
`;
