/** Stil: Seite „Einstellungen“. Zusammengesetzt in `stil.js`; Schalter und Segment kommen aus `automatik.js`. */

export const EINSTELLUNGEN = `
  /* --- Seite „Einstellungen“ ------------------------------------------- */
  .es-seite { --hn-leiste: 76px; container: es-seite / inline-size; display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; }
  .es-kopf { display: flex; align-items: center; gap: 8px; min-height: 60px; padding: 8px 16px 8px 8px; }
  .es-titel { flex: 1; min-width: 0; }
  .es-kopf h1 { margin: 0; font-size: var(--hn-schrift-17); font-weight: 600; line-height: 1.25; outline: none; }
  .es-kopf .unterzeile { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .es-ansicht { flex: none; }
  .es-ansicht button { width: 44px; padding: 0; --mdc-icon-size: 20px; }
  .es-koerper {
    display: flex; flex-direction: column; gap: 16px;
    box-sizing: border-box; width: 100%; max-width: 760px; margin: 0 auto; padding: 16px 16px 24px;
  }
  .es-koerper .karte { display: block; margin: 0; }
  .es-eintrag { margin: 8px 0 -4px 16px; font-size: var(--hn-schrift-17); font-weight: 600; text-transform: none; letter-spacing: 0; opacity: 1; }
  .es-gruppentitel {
    margin: 8px 0 -8px 16px; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft);
  }
  .es-koerper > .es-eintrag:first-child, .es-koerper > .es-gruppentitel:first-child,
  .es-spalten:first-child > .es-spalte:first-child > .es-eintrag:first-child,
  .es-spalten:first-child > .es-spalte:first-child > .es-gruppentitel:first-child { margin-top: 0; }

  /* Breite Bildschirme: zwei Spalten; schmaler stehen die Karten in derselben Reihenfolge untereinander. */
  .es-spalten, .es-spalte { display: contents; }
  @container es-seite (min-width: 1100px) {
    .es-koerper.breit { max-width: 1440px; }
    .es-spalten { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 24px; align-items: start; }
    .es-spalte { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
    .es-koerper .es-spalte > .es-eintrag:first-child, .es-koerper .es-spalte > .es-gruppentitel:first-child { margin-top: 0; }
  }

  /* Karte „HeatNexus vervollständigen“. */
  .es-koerper .vorschlaege { container: vorschlaege / inline-size; }
  .vorschlaege-kopf { display: flex; align-items: baseline; justify-content: space-between; gap: 4px 16px; }
  .vorschlaege-kopf h3 { margin: 0; font-size: var(--hn-schrift-17); font-weight: 600; opacity: 1; color: inherit; }
  .vorschlaege-kopf .es-unter { flex: none; margin: 0; }
  .vorschlaege-balken { height: 4px; margin: 12px 0 6px; border-radius: var(--hn-radius-pille); background: var(--hn-linie); overflow: hidden; }
  .vorschlaege-balken > i { display: block; height: 100%; border-radius: inherit; background: var(--hn-akzent); }
  .vorschlaege-liste { display: grid; gap: 0 40px; margin: 0; padding: 0; list-style: none; }
  .vorschlag { display: flex; align-items: center; gap: 4px 12px; min-height: 60px; border-bottom: 1px solid var(--hn-linie); }
  .vorschlag > ha-icon { flex: none; color: var(--hn-gedaempft); --mdc-icon-size: 22px; }
  .vorschlag > .es-name { flex: 1; min-width: 0; }
  .vorschlag-fertig { display: inline-flex; align-items: center; gap: 6px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .vorschlag-fertig ha-icon { color: var(--hn-gut); --mdc-icon-size: 18px; }
  .vorschlag-leise {
    min-height: 44px; padding: 0 6px; border: 0; border-radius: var(--hn-radius-taste); background: none;
    color: var(--hn-gedaempft); font: inherit; font-size: var(--hn-schrift-13); cursor: pointer;
  }
  .vorschlag-leise:hover { color: var(--hn-text); }
  .vorschlaege-fuss { display: flex; justify-content: flex-end; margin: 4px 0 -6px; }
  @container vorschlaege (min-width: 760px) {
    .vorschlaege-liste { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @container vorschlaege (max-width: 420px) {
    .vorschlag:has(> button) { flex-wrap: wrap; padding: 10px 0 6px; }
    .vorschlag:has(> button) > .es-name { flex-basis: calc(100% - 34px); }
    .vorschlag > .es-taste { margin-left: 34px; }
  }

  /* Liste: je Bereich eine Zeile mit dem Stand rechts. */
  /* Die getönte Zeile reicht über den Text hinaus, der wie in jeder Karte einrückt. */
  .es-liste > .es-listenzeile { width: calc(100% + 20px); margin: 0 -10px; }
  .es-listenzeile, .es-weiter {
    display: flex; align-items: center; gap: 4px 10px; width: 100%; min-height: 52px;
    border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer;
  }
  .es-listenzeile { position: relative; padding: 7px 10px; border-radius: var(--hn-radius-taste); }
  .es-listenzeile + .es-listenzeile::before {
    content: ""; position: absolute; inset: 0 10px auto; height: 1px; background: var(--hn-linie);
  }
  .es-listenzeile:hover { background: var(--hn-flaeche); }
  .es-listenzeile ha-icon, .es-weiter ha-icon { flex: none; color: var(--hn-gedaempft); --mdc-icon-size: 20px; }
  .es-kurz {
    flex: 1; min-width: 0; text-align: right; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft);
    overflow-wrap: anywhere; font-variant-numeric: tabular-nums;
  }

  /* Karte und Zeilen eines Bereichs. */
  .es-koerper .es-karte { outline: none; scroll-margin-top: var(--hn-leiste); }
  .es-kartenkopf h3 { flex: 1; margin: 0; font-size: var(--hn-schrift-17); font-weight: 600; opacity: 1; color: inherit; }
  .es-koerper .es-kartenkopf { display: flex; align-items: center; min-height: 44px; margin: 0; }
  .es-karte.klappkarte[open] > summary { margin-bottom: 0; }
  .es-zeile {
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px;
    box-sizing: border-box; width: 100%; min-height: 60px; padding: 10px 0; border-top: 1px solid var(--hn-linie);
  }
  .es-karte > .es-zeile:first-child, .es-kartenkopf:not(summary) + .es-zeile { border-top: 0; }
  .es-zeile[hidden], .es-taste[hidden] { display: none; }
  .es-zeile.es-weiter { flex-wrap: nowrap; }
  .es-weiter .es-name { flex: 1; }
  .es-zeile.breit > :last-child { flex: 1 1 100%; min-width: 0; }
  .es-text { flex: 1 1 200px; min-width: 0; }
  .es-name { font-size: var(--hn-schrift-14); font-weight: 600; overflow-wrap: anywhere; }
  .es-unter { margin-top: 2px; font-size: var(--hn-schrift-13); line-height: 1.4; color: var(--hn-gedaempft); overflow-wrap: anywhere; }
  .es-fehler { color: var(--hn-fehler-schrift); }
  .es-punkt {
    display: inline-block; width: 7px; height: 7px; margin-right: 7px; vertical-align: middle;
    border-radius: var(--hn-radius-kreis); background: var(--hn-akzent);
  }
  .es-wert { font-size: var(--hn-schrift-14); font-weight: 600; text-align: right; overflow-wrap: anywhere; }
  .es-wert.leise { font-weight: 400; color: var(--hn-gedaempft); }
  .es-wert.verbunden { color: var(--hn-gut); }
  .es-wert.nicht_verbunden { color: var(--hn-fehler); }
  .es-taste { min-height: 44px; font-size: var(--hn-schrift-14); }
  .es-vorlage > .es-zeile { border-top: 0; }
  .es-vorlage .es-zeile > ha-icon { flex: none; color: var(--hn-gedaempft); --mdc-icon-size: 22px; }
  .es-lon > .es-zeile > ha-icon { flex: none; color: var(--hn-gedaempft); --mdc-icon-size: 22px; }
  .es-lon > .es-zeile { flex-wrap: nowrap; }
  .es-lonwert { white-space: nowrap; }
  .es-lonlage { font-weight: 600; }
  .es-lonlage::before {
    content: ""; display: inline-block; width: 8px; height: 8px; margin-right: 7px;
    border-radius: var(--hn-radius-kreis); background: currentColor;
  }
  .es-lonlage.gut { color: var(--hn-gut); }
  .es-lonlage.achtung { color: var(--hn-warnung); }
  .es-lonlage.stoerung { color: var(--hn-fehler-schrift); }
  .es-lon > .es-lonzeilen > .es-lonhilfe { flex-wrap: wrap; gap: 0 20px; padding: 4px 0; }
  .es-lonhilfe > span { font-size: var(--hn-schrift-14); color: var(--hn-gedaempft); }
  @media (max-width: 480px) { .es-lonhilfe > span { flex: 1 0 100%; padding-top: 10px; } }
  .es-lonhilfe > a, .es-lonseite { display: inline-flex; align-items: center; min-height: 44px; font-size: var(--hn-schrift-14); font-weight: 600; color: var(--hn-akzent); text-decoration: none; }
  button.es-lonseite { padding: 0; border: 0; background: none; font-family: inherit; text-align: left; cursor: pointer; }
  .es-lonhilfe > a:hover, .es-lonseite:hover { text-decoration: underline; }
  a.es-taste { display: inline-flex; align-items: center; box-sizing: border-box; text-decoration: none; }
  .es-sonderwarnung { margin: 0 0 8px; font-size: var(--hn-schrift-13); line-height: 1.4; color: var(--hn-warnung); }
  .es-karte > .es-nachtrag { min-height: 0; padding: 6px 0 10px 16px; border-top: 0; }
  .es-nachtrag .es-name { font-weight: 400; font-variant-numeric: tabular-nums; }
  .es-tun ha-icon { color: var(--hn-akzent); }
  .es-quelle > .es-text { flex-basis: 120px; }
  .es-quellentasten { display: flex; flex: none; align-items: center; gap: 4px; }
  .es-quellentasten .menue-taste { color: var(--hn-gedaempft); }
  .es-gefahr .es-name { color: var(--hn-fehler-schrift); }
  .es-taste:disabled, .es-tun:disabled, .es-gefahr:disabled, .es-dialog .dialog-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }

  /* Fenster mit Adresse und Zugang. */
  .es-fensterfeld { display: flex; flex-direction: column; gap: 4px; margin-top: 14px; }
  .es-fensterfeld .es-eingabe { width: 100%; }
  .es-fensterfeld .es-eingabe[hidden], .es-fensterfeld .es-fehler[hidden] { display: none; }
  .es-portklappe { margin-top: 14px; }
  .es-portklappe > .es-fensterfeld { margin-top: 8px; }
  .es-fensterfeld .es-name { display: flex; align-items: center; gap: 8px; }
  .es-fensterfeld .es-segment { align-self: flex-start; }
  .es-fensterfeld.quer { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
  .es-fensterfeld.quer > .es-fehler { grid-column: 1 / -1; }
  .es-eigener { display: flex; gap: 8px; margin-top: 6px; }
  .es-fensterstand { min-height: 20px; margin-top: 14px; }

  .es-schalter { justify-content: flex-end; width: 52px; height: 44px; }
  .es-segment { flex: none; max-width: 100%; }
  .es-segment button[aria-checked="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text); font-weight: 600;
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  .es-eingabe { width: 260px; max-width: 100%; }
  .es-eingabe option { background: var(--hn-karte); color: var(--hn-text); }
  .es-eingabe[aria-invalid="true"] { border-color: var(--hn-fehler); box-shadow: 0 0 0 1px var(--hn-fehler); }
  .es-eingabehuelle { max-width: 100%; }
  .es-eingabehuelle.zahl { display: flex; align-items: center; gap: 8px; }
  .es-eingabehuelle.zahl .es-eingabe { width: 104px; text-align: right; font-variant-numeric: tabular-nums; }
  .es-einheit { min-width: 26px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }

  /* Hauptwahl: Profile mit ihren Abständen, Umfang mit der Zahl der Werte. */
  .es-wahlhuelle { container: es-wahl / inline-size; }
  .es-wahl { display: flex; flex-direction: column; gap: 6px; }
  .es-wahl > button {
    display: grid; grid-template-columns: 18px minmax(0, 1fr); gap: 2px 12px; align-items: center;
    width: 100%; min-height: 48px; padding: 9px 12px; border: 1px solid transparent; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); color: inherit; font: inherit; text-align: left; cursor: pointer;
  }
  .es-wahl > button:hover { background: var(--hn-linie); }
  .es-wahl > button[aria-checked="true"] { background: var(--hn-gewaehlt-hauch); border-color: var(--hn-gewaehlt-rand); }
  .es-knopf {
    display: grid; place-items: center; box-sizing: border-box; width: 18px; height: 18px;
    border: 2px solid var(--hn-gedaempft); border-radius: var(--hn-radius-kreis);
  }
  .es-wahl [aria-checked="true"] > .es-knopf { border-color: var(--hn-akzent); }
  .es-wahl [aria-checked="true"] > .es-knopf::after {
    content: ""; width: 8px; height: 8px; border-radius: var(--hn-radius-kreis); background: var(--hn-akzent);
  }
  .es-wahltext b { display: block; font-size: var(--hn-schrift-14); font-weight: 600; }
  .es-wahl small { display: block; font-size: var(--hn-schrift-13); line-height: 1.4; color: var(--hn-gedaempft); }
  .es-wahl small.es-warnung { grid-column: 2 / -1; color: var(--hn-warnung); }
  .es-unter.es-warnung { color: var(--hn-warnung); }
  .es-wahl .eng { display: none; }
  .es-wahlkopf { display: grid; align-items: end; padding: 0 13px 4px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .es-wahlkopf span:nth-child(n+3), .es-zahl { text-align: right; font-size: var(--hn-schrift-13); font-variant-numeric: tabular-nums; }
  .es-wahlkopf span:nth-child(n+3) { font-size: var(--hn-schrift-12); }
  .tabelle .es-wahlkopf, .tabelle .es-wahl > button { grid-template-columns: 18px minmax(0, 1fr) 76px 86px 88px 84px; gap: 2px 10px; }
  .ohne-tage .es-wahlkopf, .ohne-tage .es-wahl > button { grid-template-columns: 18px minmax(0, 1fr) 76px 86px 88px; }
  @container es-wahl (max-width: 560px) {
    .es-wahlkopf, .es-wahl .es-zahl { display: none; }
    .tabelle .es-wahl > button { grid-template-columns: 18px minmax(0, 1fr); gap: 2px 12px; }
    .es-wahl .eng { display: block; }
  }

  /* Neues: Punkt an Menü, Bereich und Einstellung, Zeile „HeatNexus“. */
  .neu-punkt {
    display: inline-block; flex: none; box-sizing: border-box; width: 10px; height: 10px; vertical-align: middle;
    border: 1px solid var(--hn-neu-rand); border-radius: var(--hn-radius-kreis); background: var(--hn-neu);
  }
  .neu-punkt.update { border-color: transparent; background: var(--hn-gut); }
  .neu-punkt[hidden], .neu-lesetaste[hidden] { display: none; }
  .neu-lesetaste {
    display: inline-flex; flex: none; align-items: center; justify-content: center; gap: 8px; min-width: 44px; min-height: 44px; padding: 0 12px;
    border: 0; border-radius: var(--hn-radius-taste); background: none; color: inherit; font: inherit; font-size: var(--hn-schrift-14); cursor: pointer; --mdc-icon-size: 20px;
  }
  .neu-lesetaste:hover { background: var(--hn-flaeche); }
  .werkzeuge > .menue-taste { position: relative; }
  .menue-taste > .neu-punkt { position: absolute; top: 8px; right: 9px; }
  .werkzeugliste .neu-punkt { margin: 0 4px 0 auto; }
  .es-name > .neu-punkt, .es-kartenkopf .neu-punkt { margin-left: 8px; }
  .neu-wort {
    display: inline-flex; align-items: center; gap: 6px; margin-left: 10px; padding: 1px 10px 1px 7px;
    border-radius: var(--hn-radius-pille); background: color-mix(in srgb, var(--hn-neu) 18%, transparent); font-size: var(--hn-schrift-12); font-weight: 600;
  }
  .neu-wort .neu-punkt { width: 8px; height: 8px; }
  .es-fassung .es-kurz { display: flex; flex: none; margin-left: auto; align-items: center; justify-content: flex-end; gap: 8px; overflow-wrap: normal; }
  .es-fassung .es-text > *, .erster-start summary .es-text > * { display: block; }
  div.es-fassung { cursor: default; }
  div.es-fassung:hover { background: none; }

  /* Karte „Erster Start“ über der Übersicht. */
  .karte.erster-start { display: block; margin: 16px 16px 0; container: erster-start / inline-size; }
  .erster-start-laedt { margin: 16px 16px 0; background: var(--hn-karte); }
  .erster-start-block + .erster-start-block { margin-top: 8px; padding-top: 14px; border-top: 1px solid var(--hn-linie); }
  .erster-start-name { margin: 0; font-size: var(--hn-schrift-14); font-weight: 600; opacity: 1; color: inherit; }
  .erster-start-fragen { display: grid; gap: 0 32px; }
  .erster-start-fragen > .es-zeile { align-content: start; border-top: 0; }
  .erster-start > .es-klappliste { margin-top: 8px; }
  .erster-start > .es-speichertasten { justify-content: flex-end; margin-top: 10px; }
  @container erster-start (min-width: 760px) {
    .erster-start-fragen:has(> :nth-child(2)) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }

  /* Mehrfachwahl. */
  .es-haken { display: flex; flex-direction: column; }
  .es-hakenzeile { display: flex; align-items: center; gap: 12px; min-height: 44px; font-size: var(--hn-schrift-14); cursor: pointer; overflow-wrap: anywhere; }
  .es-gruppe { margin: 12px 0 2px; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft); }
  .es-klappliste > summary {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; box-sizing: border-box; min-height: 44px; padding: 8px 12px;
    border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); font-size: var(--hn-schrift-14); cursor: pointer; list-style: none;
  }
  .es-klappliste > summary::-webkit-details-marker { display: none; }
  .es-klappliste .pfeil { --mdc-icon-size: 20px; color: var(--hn-gedaempft); transition: transform var(--hn-dauer) ease; }
  .es-klappliste[open] .pfeil { transform: rotate(180deg); }
  .es-klappliste > .es-haken { padding: 4px 12px 0; }

  /* Unterseite „Einzelne Werte“. */
  .es-einzelliste { display: contents; }
  .es-hakenzeile > .es-text { flex: 1 1 0; padding: 6px 0; }
  .es-hakenzeile .es-unter:empty { margin: 0; }
  .es-hakenzeile:has(input:disabled) { cursor: default; }
  .es-hakenzeile.leise { color: var(--hn-gedaempft); }
  .es-adresse { flex: none; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  .es-geraet + .es-geraet { border-top: 1px solid var(--hn-linie); }
  .es-geraet > summary { box-sizing: border-box; list-style: none; }
  .es-geraet > summary::-webkit-details-marker { display: none; }
  .es-geraet .pfeil { transition: transform var(--hn-dauer) ease; }
  .es-geraet[open] > summary .pfeil { transform: rotate(180deg); }
  .es-geraet > .es-haken { padding: 0 10px 8px; }
  .es-einzelwerte .es-kurz { flex: none; }
  .es-einzelwerte:disabled { cursor: default; opacity: var(--hn-gesperrt); }

  /* Hinweise über den Bereichen. */
  .es-streifen {
    display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 12px 16px;
    border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); font-size: var(--hn-schrift-14);
  }
  .es-streifen[hidden] { display: none; }
  .es-streifen > span:not(.es-dreher) { flex: 1 1 200px; }
  .es-stand { font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .es-dreher {
    flex: none; box-sizing: border-box; width: 20px; height: 20px; border-radius: var(--hn-radius-kreis);
    border: 2.5px solid var(--hn-linie); border-top-color: var(--hn-akzent); animation: es-dreh 1s linear infinite;
  }
  @keyframes es-dreh { to { transform: rotate(360deg); } }

  /* Speicherleiste: schwebt unten, solange etwas geändert ist. */
  .es-fuss {
    position: sticky; bottom: 0; z-index: 3; box-sizing: border-box; width: 100%; max-width: 760px; margin: auto auto 0;
    padding: 0 16px max(12px, env(safe-area-inset-bottom, 0px)); pointer-events: none;
  }
  .es-speicher {
    display: flex; flex-wrap: wrap; align-items: center; gap: 10px 12px; padding: 12px 14px 12px 18px; pointer-events: auto;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-karte); background: var(--hn-karte); box-shadow: var(--hn-schatten-schwebend);
  }
  .es-speichertext { flex: 1 1 250px; min-width: 0; min-height: 40px; font-size: var(--hn-schrift-14); line-height: 1.4; }
  .es-speichertext b { display: block; font-weight: 600; }
  .es-speichertext .es-kosten { display: block; }
  .es-speichertext .gefahr { color: var(--hn-fehler-schrift); }
  .es-speichertasten { display: flex; gap: 10px; }
  .es-speichertasten .dialog-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .werkzeugliste button { min-height: 44px; }

  @media (max-width: 700px) {
    .neu-lesetaste { padding: 0; }
    .neu-lesetaste > span { display: none; }
    .es-segment { display: flex; width: 100%; }
    .es-segment button { flex: 1; padding: 6px 8px; }
    .es-zeile > .es-segment, .es-zeile > .es-eingabe, .es-zeile > .es-eingabehuelle:not(.zahl) { flex: 1 1 100%; }
    .es-eingabehuelle:not(.zahl) .es-eingabe, select.es-eingabe { width: 100%; }
    .es-speichertasten { flex: 1 1 100%; }
    .es-speichertasten .dialog-taste { flex: 1; }
  }
  @media (prefers-reduced-motion: reduce) {
    .es-dreher { animation: none; }
    .es-klappliste .pfeil, .es-geraet .pfeil { transition: none; }
  }
`;
