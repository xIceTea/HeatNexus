/** Stil: Karten, Klappkarten, Überschriften und Abzeichen. Zusammengesetzt in `stil.js`. */

export const KARTEN = `
  /* --- Karte zum Aufklappen -------------------------------------------- */
  .karte:is(.es-karte, .es-liste, .es-vorlage, .hilfe-karte) { padding: var(--hn-abstand-tippkarte); }
  /* Der Verlauf ist in der Übersicht zugeklappt: Er ist das größte Element
     der Seite, und wer ihn wirklich lesen will, geht in den eigenen Reiter. */
  .klappkarte > summary {
    cursor: pointer;
    list-style: none;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .klappkarte > summary::-webkit-details-marker { display: none; }
  .klappkarte > summary h2 { flex: 1; margin: 0; }
  .klappkarte > summary .pfeil {
    flex: none; opacity: 0.5; transition: transform var(--hn-dauer) ease;
    --mdc-icon-size: 20px;
  }
  .klappkarte[open] > summary { margin-bottom: 12px; }
  .klappkarte[open] > summary .pfeil { transform: rotate(180deg); }
  /* --- Klappkarte mit Stand im Kopf ------------------------------------ */
  /* Die Tippfläche der Taste reicht über den ganzen Kopf samt Rand der Karte. */
  .faltkarte > .kartenkopf { position: relative; min-height: 24px; margin-bottom: 0; }
  .faltkarte.auf > .kartenkopf { margin-bottom: 12px; }
  .faltkarte > .kartenkopf h2 { flex: 0 1 auto; }
  .falt-stand {
    flex: 1 1 0; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 4px 8px;
    font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); text-align: right; font-variant-numeric: tabular-nums;
  }
  .falt-stand .abzeichen { padding: 3px 10px; text-align: center; font-size: var(--hn-schrift-12); }
  .faltkarte.auf > .kartenkopf .falt-leise { display: none; }
  .faltkarte:not(.auf) > .kartenkopf .fragezeichen { display: none; }
  .faltkarte > .kartenkopf .fragezeichen { position: relative; z-index: 1; }
  .falt-taste {
    flex: none; display: inline-flex; padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer;
    --mdc-icon-size: 20px;
  }
  .falt-taste::after {
    content: ""; position: absolute; border-radius: var(--hn-radius-karte);
    inset: calc(-1 * var(--hn-abstand-karte-y)) calc(-1 * var(--hn-abstand-karte-x));
  }
  .falt-taste:focus-visible { outline: none; }
  .falt-taste:focus-visible::after { outline: 2px solid var(--hn-akzent); outline-offset: -2px; }
  .falt-taste .pfeil { opacity: 0.6; transition: transform var(--hn-dauer) ease; }
  .faltkarte.auf .falt-taste .pfeil { transform: rotate(180deg); }
  .falt-inhalt { display: flex; flex-direction: column; }
  .falt-inhalt > h3:first-child { margin-top: 0; }
  /* Neben einer offenen Karte bleibt eine zugeklappte so flach wie ihr Kopf. */
  .raster > .faltkarte:not(.auf) { align-self: start; }
  .raster > .klappkarte:not([open]) { align-self: start; }
  .karte {
    background: var(--hn-karte);
    border: 1px solid var(--hn-flaeche);
    border-radius: var(--hn-radius-karte);
    padding: var(--hn-abstand-karte);
  }
  .karte + .karte { margin-top: 16px; }
  /* Der Abstand liegt am Kopf, nicht am Titel; sonst rückt das „?“ unter die Titelmitte. */
  .kartenkopf { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .kartenkopf h2 { flex: 1; margin-bottom: 0; }
  /* Unter „Alle“ der Name der Anlage vor dem Kartentitel; mehrere Namen brechen am Telefon um. */
  .karten-anlage {
    display: inline-flex; align-items: center; flex: 0 1 auto; min-width: 0; max-width: 100%;
    padding: 3px 9px; border-radius: var(--hn-radius-pille); overflow-wrap: anywhere;
    font-size: var(--hn-schrift-12); font-weight: 700; line-height: 1.2;
    color: var(--hn-marke); background: var(--hn-marke-hauch);
  }
  .karte > .karten-anlage { align-self: flex-start; margin-bottom: 8px; }
  /* Gleiche Karten mehrerer Anlagen in einem Rahmen: je Anlage ein Abschnitt ohne eigenen Rahmen. */
  .karte.verschmolzen > .eingebettet {
    background: none; border: none; border-radius: 0; box-shadow: none; padding: 0; margin: 0;
  }
  .karte.verschmolzen > .eingebettet + .eingebettet {
    margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--hn-linie);
  }
  .eingebettet .karten-anlage {
    margin-right: auto; padding: 0; background: none; color: var(--hn-gedaempft); font-size: var(--hn-schrift-14); font-weight: 600;
  }
  .faltkarte.eingebettet .karten-anlage { margin-right: 0; }
  .faltkarte.eingebettet .falt-taste::after { inset: -13px 0; border-radius: var(--hn-radius-zeile); }
  .fragezeichen {
    position: relative; width: 22px; height: 22px; flex: none; border-radius: var(--hn-radius-kreis); padding: 0;
    display: inline-flex; align-items: center; justify-content: center;
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 700; line-height: 1;
    cursor: pointer; color: var(--hn-marke);
    background: var(--hn-marke-hauch);
    border: 1px solid color-mix(in srgb, var(--hn-marke) 35%, transparent);
  }
  /* Auf der dichteren Fläche reicht die Markenfarbe nicht für 4,5:1; die Schrift übernimmt. */
  .fragezeichen:hover {
    color: var(--hn-text);
    background: color-mix(in srgb, var(--hn-marke) 28%, transparent);
    border-color: color-mix(in srgb, var(--hn-marke) 70%, transparent);
  }
  /* Tippfläche mindestens 24 px (WCAG 2.5.8), auch am kleinen Zeichen mit 18 px. */
  .fragezeichen::after { content: ""; position: absolute; inset: -4px; border-radius: inherit; }
  .fragezeichen.auf-taste { position: absolute; top: 7px; right: 7px; }
  .taste-huelle { position: relative; display: grid; }
  .taste[disabled] + .auf-taste { opacity: var(--hn-gesperrt); }
  h2 {
    margin: 0 0 12px;
    font-size: var(--hn-schrift-17);
    font-weight: 600;
    letter-spacing: 0.2px;
  }
  h3 {
    margin: 18px 0 10px;
    font-size: var(--hn-schrift-13);
    font-weight: 600;
    color: var(--hn-gedaempft);
  }
  .abzeichen {
    display: inline-flex; align-items: center; gap: 8px;
    padding: 8px 14px; border-radius: var(--hn-radius-pille); font-weight: 600; font-size: var(--hn-schrift-14);
    background: var(--hn-gut-hauch); color: var(--hn-gut);
  }
  .abzeichen.alarm { background: var(--hn-fehler-hauch); color: var(--hn-fehler); }
  .abzeichen.fehler { background: var(--hn-warnung-hauch); color: var(--hn-warnung); }
  .abzeichen.info { background: var(--hn-info-hauch); color: var(--hn-info); }
  .abzeichen.sonderbetrieb { background: var(--hn-info-hauch); color: var(--hn-info); }
  .plaketten { display: flex; flex-wrap: wrap; gap: 6px; margin: -4px 0 10px; }
  .plaketten .abzeichen { padding: 4px 11px; font-size: var(--hn-schrift-13); }
  .plaketten .abzeichen ha-icon { --mdc-icon-size: 16px; }
`;
