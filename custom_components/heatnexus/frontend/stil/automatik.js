/** Stil: Die Automatik (teile/automatik.js). Zusammengesetzt in `stil.js`. */

export const AUTOMATIK = `
  /* --- Automatik ------------------------------------------------------- */
  /* Gelb steht für Sonne, Blau für nur Warmwasser; Rot bleibt der Störung vorbehalten. */
  .automatik-bereich { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
  .raster:has(> .automatik-bereich) > * { align-self: start; }
  /* Die Hauptspalte reicht über viele Zeilen; Protokoll und Einladungen stapeln sich rechts daneben. */
  @media (min-width: 1181px) { .raster > .automatik-bereich { grid-row: span 24; } }
  .automatik-bereich > .karte + .karte { margin-top: 0; }
  /* Wahl des Heizkreises: Chips wie die Anlagenwahl; der Punkt nennt eine offene Empfehlung. */
  .automatik-kreiswahl button { position: relative; }
  .automatik-kreiswahl button.punkt::after {
    content: ""; position: absolute; top: -2px; right: -2px; width: 10px; height: 10px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-akzent); box-shadow: 0 0 0 2px var(--hn-grund);
  }
  .automatik-bereich h3 { margin: 0; font-size: var(--hn-schrift-17); font-weight: 600; letter-spacing: 0.2px; color: var(--hn-text); }

  /* Kopfkarte */
  .karte.automatik { padding: var(--hn-abstand-karte); }
  .karte.automatik > .kartenkopf { margin-bottom: 0; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
  .karte.automatik > .kartenkopf h2 { flex: 0 1 auto; min-width: 0; margin: 0; overflow-wrap: anywhere; line-height: 1.25; }
  .karte.automatik > .kartenkopf .automatik-knopf { margin-left: auto; }
  .automatik-marke {
    display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: var(--hn-radius-pille);
    font-size: var(--hn-schrift-12); font-weight: 600; white-space: nowrap; line-height: 1.2;
    background: var(--hn-flaeche); color: var(--hn-gedaempft);
  }
  .automatik-marke::before { content: ""; width: 6px; height: 6px; border-radius: var(--hn-radius-kreis); background: currentColor; }
  .automatik-marke.z-sonnentag { background: var(--hn-sonne-hauch); color: var(--hn-sonne); }
  .automatik-marke.z-heizpause { background: var(--hn-at-hauch); color: var(--hn-text); }
  .automatik-marke.z-heizpause::before { background: var(--hn-at); }
  .automatik-marke.z-nur_ww { background: var(--hn-ww-hauch); color: var(--hn-text); }
  .automatik-marke.z-nur_ww::before { background: var(--hn-ww); }
  .automatik-marke.z-programm { background: var(--hn-gut-hauch); color: var(--hn-gut); }
  .automatik-marke.z-pausiert, .automatik-marke.z-fenster, .automatik-marke.z-abwesend {
    background: var(--hn-marke-hauch); color: var(--hn-marke);
  }
  .automatik-marke.z-sicherheit, .automatik-marke.z-keine_daten {
    background: var(--hn-warm-hauch); color: var(--hn-warm);
  }
  /* Automatik im Schaubild: Pille im Kopf, Begründung darunter, Marke am Heizkörper. */
  .kartenkopf:has(.im-bild) { flex-wrap: wrap; }
  .kartenkopf:has(.im-bild) h2 { flex: 0 1 auto; min-width: 0; }
  .kartenkopf:has(.im-bild) .fragezeichen { margin-left: auto; }
  .automatik-marke.im-bild { border: none; font-family: inherit; cursor: pointer; --mdc-icon-size: 15px; max-width: 100%; }
  .automatik-marke.im-bild span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  .bild-automatik-kreis { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
  .automatik-marke.im-bild::before { display: none; }
  .automatik-marke.z-empfehlung { background: var(--hn-marke-hauch); color: var(--hn-marke); }
  .bild-automatik { display: flex; flex-direction: column; gap: 6px; margin: -4px 0 10px; }
  .bild-automatik-zeile { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .bild-automatik-zeile .automatik-knopf { padding: 4px 12px; border-radius: var(--hn-radius-pille); font-size: var(--hn-schrift-12); }
  .automatik-marke.im-bild[hidden], .bild-automatik-zeile[hidden], .bild-automatik-zeile [hidden],
  .automatik-bildmarke[hidden] { display: none; }
  .schaubild .automatik-bildmarke {
    position: absolute; aspect-ratio: 1; transform: translate(-50%, -50%); border-radius: var(--hn-radius-kreis);
    left: var(--bild-links); top: var(--bild-oben); width: var(--bild-groesse);
    cursor: pointer; color: var(--hn-marke);
    background: color-mix(in srgb, currentColor 22%, var(--hn-karte));
    box-shadow: 0 0 0 2px var(--hn-karte);
  }
  /* Die Scheibe bleibt beim Überfahren sichtbar; die Marken des Schaubilds werden dort sonst durchsichtig. */
  .schaubild .automatik-bildmarke.klickbar:hover { background-color: color-mix(in srgb, currentColor 22%, var(--hn-karte)); }
  /* Gerades Maß, ganzer Pixel und ein gemeinsamer Kasten: So runden Scheibe und Zeichen gleich, und das Zeichen bleibt mittig. */
  @supports (width: round(1%, 2px)) {
    .schaubild .automatik-bildmarke {
      left: round(var(--bild-links), 1px); top: round(var(--bild-oben), 1px); width: round(var(--bild-groesse), 2px);
    }
  }
  .schaubild .automatik-bildmarke ha-icon { position: absolute; inset: 0; display: flex; transform: scale(0.64); --mdc-icon-size: 100%; }
  .schaubild .automatik-bildmarke[data-zustand="sonnentag"] { color: var(--hn-sonne); }
  .schaubild .automatik-bildmarke[data-zustand="heizpause"] { color: var(--hn-at); }
  .schaubild .automatik-bildmarke[data-zustand="nur_ww"] { color: var(--hn-ww); }
  .automatik-meta {
    display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 6px 0 0;
    font-size: var(--hn-schrift-13); color: var(--hn-gedaempft);
  }
  .automatik-warum { margin: 16px 0 0; font-size: var(--hn-schrift-17); line-height: 1.5; }
  .automatik-zeile {
    display: flex; align-items: center; gap: 12px 24px; flex-wrap: wrap;
    margin-top: 16px; padding-top: 16px; border-top: 1px solid var(--hn-linie);
  }
  .automatik-gruppe { display: inline-flex; align-items: center; gap: 10px; }
  .automatik-gruppe + .automatik-gruppe, .automatik-schalter + .automatik-gruppe {
    padding-left: 24px; border-left: 1px solid var(--hn-linie);
  }
  .automatik-gruppentitel {
    display: inline-flex; align-items: center; gap: 6px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft);
  }
  .automatik-gruppentitel .fragezeichen { width: 18px; height: 18px; font-size: var(--hn-schrift-11); }
  /* Schalter: Text vorn, dahinter eine runde Spur; eingeschaltet mit Haken. */
  .automatik-schalter {
    position: relative; display: inline-flex; align-items: center; gap: 12px; padding: 0; cursor: pointer;
    border-radius: var(--hn-radius-feld); background: none; border: none; color: inherit; font: inherit; font-size: var(--hn-schrift-14); font-weight: 600;
  }
  /* Die Tippfläche reicht über die Spur hinaus auf 44 px. */
  .automatik-schalter::after { content: ""; position: absolute; inset: -10px 0; }
  .automatik-schalter i {
    flex: none; width: 42px; height: 24px; border-radius: var(--hn-radius-pille); position: relative;
    background: var(--hn-flaeche); border: 1px solid var(--hn-linie);
    transition: background 0.2s, border-color 0.2s;
  }
  .automatik-schalter i::after {
    content: ""; position: absolute; top: 3px; left: 3px; width: 16px; height: 16px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-gedaempft); transition: transform 0.2s, background 0.2s;
  }
  /* Der Haken sitzt im Knopf der eingeschalteten Seite. */
  .automatik-schalter i::before {
    content: ""; position: absolute; z-index: 1; top: 6px; left: 27px; width: 4px; height: 8px;
    border: solid var(--hn-akzent-text); border-width: 0 2px 2px 0; transform: rotate(45deg);
    opacity: 0; transition: opacity 0.15s;
  }
  .automatik-schalter.an i {
    background: color-mix(in srgb, var(--hn-akzent) 20%, transparent); border-color: var(--hn-akzent);
  }
  .automatik-schalter.an i::after { transform: translateX(18px); background: var(--hn-akzent); }
  .automatik-schalter.an i::before { opacity: 1; }
  @media (prefers-reduced-motion: reduce) {
    .automatik-schalter i, .automatik-schalter i::before, .automatik-schalter i::after { transition: none; }
  }
  .automatik-segment {
    display: inline-flex; padding: 3px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); border: 1px solid var(--hn-linie);
  }
  .automatik-segment button {
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    padding: 6px 12px; border-radius: calc(var(--hn-radius-zeile) - 3px); border: none; background: none; cursor: pointer;
    color: var(--hn-gedaempft); font: inherit; font-size: var(--hn-schrift-13); font-weight: 500;
  }
  .automatik-segment button:hover:not([disabled]) { color: var(--hn-text); }
  /* Gewählt wie in allen Reitern: angehobene Fläche mit Akzentrand, Schrift in Textfarbe. */
  .automatik-segment button[aria-pressed="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text); font-weight: 600;
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  /* Was gerade wirkt: getönte Fläche und Punkt wie das laufende Zeitprogramm, ohne zweiten Rand. */
  .automatik-segment button.gilt { background: var(--hn-gilt-flaeche); color: var(--hn-text); }
  .automatik-punkt-gilt { flex: none; width: 7px; height: 7px; border-radius: var(--hn-radius-kreis); background: var(--hn-gilt); }
  .automatik-hinweis {
    display: flex; gap: 12px; align-items: center; margin-top: 14px; padding: 10px 14px;
    border-radius: var(--hn-radius-zeile); font-size: var(--hn-schrift-13);
    background: var(--hn-akzent-hauch);
    border: 1px dashed color-mix(in srgb, var(--hn-akzent) 45%, transparent);
  }
  .automatik-hinweis .text { flex: 1; }
  .automatik-hinweis.empfehlung {
    padding: 12px 16px; border: 1px solid var(--hn-marke);
    background: var(--hn-marke-hauch);
    box-shadow: inset 4px 0 0 var(--hn-marke);
  }
  .empfehlung-titel {
    display: flex; align-items: center; gap: 6px; margin-bottom: 4px;
    font-size: var(--hn-schrift-12); font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--hn-marke);
  }
  .empfehlung-titel ha-icon { --mdc-icon-size: 16px; }
  .empfehlung-grund { font-size: var(--hn-schrift-14); line-height: 1.45; }

  /* Tasten */
  .automatik-knopf {
    padding: 8px 16px; border-radius: var(--hn-radius-taste); border: 1px solid transparent; cursor: pointer; white-space: nowrap;
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 600;
    background: var(--hn-akzent); color: var(--hn-akzent-text);
  }
  .automatik-knopf:hover:not([disabled]) { filter: brightness(1.08); }
  .automatik-knopf.leise { background: transparent; color: inherit; border-color: var(--hn-linie); }
  .automatik-knopf.leise:hover:not([disabled]) { background: var(--hn-flaeche); filter: none; }
  .automatik-knopf.umriss {
    background: var(--hn-akzent-hauch); color: var(--hn-akzent-schrift);
    border-color: color-mix(in srgb, var(--hn-akzent) 45%, transparent);
  }
  .automatik-knopf.klein { padding: 6px 12px; font-size: var(--hn-schrift-13); }
  .automatik-knopf.warnung { color: var(--hn-warm); border-color: color-mix(in srgb, var(--hn-warm) 45%, transparent); }
  .automatik-knopf[disabled], .automatik-segment button[disabled], .automatik-schalter[disabled] {
    opacity: var(--hn-gesperrt); cursor: default;
  }
  /* Speichern bleibt grau, bis ein Feld vom gespeicherten Wert abweicht. */
  .automatik-knopf.speichern[disabled] {
    opacity: 1; background: var(--hn-flaeche); color: var(--hn-gedaempft); border-color: var(--hn-linie);
  }
  .automatik-gespeichert { align-self: center; font-size: var(--hn-schrift-12); color: var(--hn-gut); }
  /* Nur Teile ohne eigenen Radius: Eine Pille bleibt eine Pille. */
  :where(.automatik-bereich .klickbar) { border-radius: var(--hn-radius-feld); }

  /* Kennwerte */
  .automatik-werte { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
  .automatik-wert {
    padding: var(--hn-abstand-karte); border-radius: var(--hn-radius-karte); min-width: 0;
    background: var(--hn-karte); border: 1px solid var(--hn-flaeche);
  }
  .automatik-wert .titel {
    display: flex; align-items: center; gap: 10px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); margin-bottom: 8px;
  }
  .automatik-wert .titel .fragezeichen { width: 18px; height: 18px; font-size: var(--hn-schrift-11); }
  /* Breite Kacheln wie die Auswertung stehen über zwei Spalten. */
  .automatik-wert.breit { grid-column: span 2; }
  .automatik-wert .werte { display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .automatik-wert .zahl { font-size: var(--hn-zahl-30); font-weight: 700; line-height: 1.1; font-variant-numeric: tabular-nums; }
  .automatik-wert.sonne .zahl:not(.ohne-wert) { color: var(--hn-sonne); }
  .automatik-wert .neben { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .automatik-wert .fuss { font-size: var(--hn-schrift-11); margin-top: 8px; color: var(--hn-gedaempft); line-height: 1.4; }
  .automatik-wert .automatik-knopf { margin-top: 10px; }
  .automatik-wert .raeume { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; font-size: var(--hn-schrift-13); }
  .automatik-wert .raeume .raum { display: flex; justify-content: space-between; gap: 10px; }
  .automatik-wert .raeume .name { color: var(--hn-gedaempft); }
  .automatik-wert .raeume .wert { font-variant-numeric: tabular-nums; text-align: right; }
  .automatik-wert .raeume .heizt { color: var(--hn-warm); }
  .automatik-wert .raeume .veraltet { color: var(--hn-warm); }
  .automatik-wert .vorschlaege { margin-top: 12px; display: flex; flex-direction: column; gap: 10px; font-size: var(--hn-schrift-13); }
  .automatik-wert .vorschlag { border-top: 1px solid var(--hn-linie); padding-top: 8px; }
  .automatik-wert .vorschlag .kopf { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .automatik-wert .vorschlag .name { font-weight: 500; }
  .automatik-wert .vorschlag .empfehlung { font-size: var(--hn-schrift-12); padding: 2px 8px; border-radius: var(--hn-radius-pille); text-align: right;
    background: color-mix(in srgb, var(--hn-akzent) 18%, transparent); }
  .automatik-wert .vorschlag .empfehlung.passt { background: color-mix(in srgb, var(--hn-gut) 22%, transparent); }
  .automatik-wert .vorschlag .empfehlung.vorlaeufig { background: transparent; border: 1px dashed var(--hn-gedaempft); }
  .automatik-wert .vorschlag .angabe { color: var(--hn-gedaempft); font-size: var(--hn-schrift-12); margin-top: 2px; font-variant-numeric: tabular-nums; }
  .automatik-skala { margin-top: 14px; }
  .automatik-skala .bahn { position: relative; height: 18px; }
  .automatik-skala .bahn::before {
    content: ""; position: absolute; left: 0; right: 0; top: 7px; height: 4px;
    border-radius: var(--hn-radius-pille); background: var(--hn-linie);
  }
  .automatik-skala .zone { position: absolute; top: 7px; height: 4px; }
  .automatik-skala .zone:first-child { border-radius: var(--hn-radius-pille) 0 0 var(--hn-radius-pille); }
  .automatik-skala .zone.heizt, .automatik-skala .zone.kalt { background: color-mix(in srgb, var(--hn-fehler) 55%, transparent); }
  .automatik-skala .zone.hysterese { background: color-mix(in srgb, var(--hn-text) 25%, transparent); }
  .automatik-skala .zone.aus { background: color-mix(in srgb, var(--hn-gut) 55%, transparent); }
  .automatik-skala .zone.sonne { background: var(--hn-sonne); border-radius: var(--hn-radius-pille); }
  .automatik-skala .zone.neutral { background: color-mix(in srgb, var(--hn-text) 18%, transparent); }
  .automatik-skala .zone.moeglich { background: color-mix(in srgb, var(--hn-sonne) 45%, transparent); }
  .automatik-skala .zone.ueber { background: color-mix(in srgb, var(--hn-gut) 45%, transparent); }
  .automatik-skala .punkt-wert {
    position: absolute; top: -14px; transform: translateX(-50%);
    font-size: var(--hn-schrift-11); font-weight: 700; color: var(--hn-text); white-space: nowrap;
  }
  .automatik-skala .bahn:has(.punkt-wert) { margin-top: 14px; }
  .automatik-skala .marke { position: absolute; top: 2px; height: 14px; width: 0; border-left: 2px solid var(--hn-text); }
  .automatik-skala .marke.automatik { border-left-style: dashed; border-left-color: var(--hn-akzent); }
  .automatik-skala .marke.stark, .automatik-skala .marke.schwelle { opacity: 0.6; }
  .automatik-skala .marke.ziel { opacity: 0.35; }
  .automatik-skala .punkt {
    position: absolute; top: 3px; width: 12px; height: 12px; margin-left: -6px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-karte); border: 2px solid var(--hn-text);
  }
  .automatik-skala .punkt.gedaempft { border-color: var(--hn-gedaempft); }
  .automatik-skala .punkt.jetzt { width: 3px; height: 16px; top: 1px; margin-left: -1px; border: none; border-radius: var(--hn-radius-pille); background: var(--hn-text); }
  .automatik-skala .achse {
    display: flex; justify-content: space-between; gap: 6px; margin-top: 8px;
    font-size: var(--hn-schrift-12); color: var(--hn-gedaempft);
  }
  .automatik-skala .achse > span { min-width: 0; overflow-wrap: anywhere; }
  .automatik-skala .achse > span:last-child:not(:first-child) { text-align: right; }
  .automatik-skala .achse > span:not(:first-child, :last-child) { flex: none; }
  .automatik-skala .achse .vorrang-zeile { color: var(--hn-gedaempft); }

  /* Tagesverlauf */
  .karte.automatik-verlauf { padding: var(--hn-abstand-karte); }
  .automatik-verlaufkopf { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 16px; margin-bottom: 14px; }
  .automatik-verlaufkopf .automatik-tagwahl { margin: 0; }
  .automatik-tagwahl {
    display: inline-flex; gap: 2px; padding: 3px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); border: 1px solid var(--hn-linie);
  }
  .automatik-tagwahl button {
    padding: 5px 12px; border-radius: calc(var(--hn-radius-zeile) - 3px); border: none; background: none; cursor: pointer;
    color: var(--hn-gedaempft); font: inherit; font-size: var(--hn-schrift-13); font-weight: 500;
  }
  .automatik-tagwahl button[aria-pressed="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text); font-weight: 600;
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  .automatik-stundenlegende {
    display: flex; flex-wrap: wrap; gap: 4px 16px; margin-left: auto;
    font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); cursor: help;
  }
  .automatik-stundenlegende i { display: inline-block; width: 12px; height: 3px; border-radius: var(--hn-radius-pille); margin-right: 6px; vertical-align: middle; }
  .automatik-stundenlegende i.m-absenkung { background: var(--hn-sonne); }
  .automatik-stundenlegende i.m-heizpause { background: var(--hn-at); }
  .automatik-stundenlegende i.m-nur_ww { background: var(--hn-ww); }
  .automatik-stundenlegende i.m-programm { background: color-mix(in srgb, var(--hn-text) 35%, transparent); }
  .automatik-vorschau {
    margin: 0 0 12px; padding: 8px 12px; border-radius: var(--hn-radius-zeile); font-size: var(--hn-schrift-13);
    background: var(--hn-flaeche); border: 1px dashed var(--hn-linie);
  }
  .automatik-stunden {
    display: grid; grid-template-columns: repeat(17, minmax(0, 1fr)); gap: 2px; margin-bottom: 12px;
    user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent;
  }
  .automatik-stunde {
    text-align: center; font: inherit; font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); cursor: pointer;
    border-radius: var(--hn-radius-taste); padding: 6px 0 5px; background: none; border: 1px solid transparent;
  }
  .automatik-stunde:hover { background: var(--hn-flaeche); }
  .automatik-stunde.gezeigt { background: var(--hn-flaeche); border-color: var(--hn-linie); }
  .automatik-stunde.plan .sym { opacity: 0.55; }
  .automatik-stunde.plan .streifen { opacity: 0.45; }
  /* Die Reihe rollt am Handy und schnitte einen Ring außerhalb der Kachel ab. */
  .automatik-stunde:focus-visible { outline-offset: -2px; }
  .automatik-stunde .sym { font-size: var(--hn-schrift-14); line-height: 1.4; color: var(--hn-gedaempft); }
  .automatik-stunde .sym.sonne { color: var(--hn-sonne); }
  .automatik-stunde .sym.mond { color: color-mix(in srgb, var(--hn-sonne) 70%, var(--hn-text)); }
  .automatik-stunde .sym.wolke { color: var(--hn-gedaempft); }
  .automatik-stunde .uhr { white-space: nowrap; }
  .automatik-stunde .t { font-size: var(--hn-schrift-14); font-weight: 700; color: var(--hn-text); }
  .automatik-stunde.plan .t { color: var(--hn-gedaempft); }
  .automatik-stunde .streifen {
    height: 3px; border-radius: var(--hn-radius-pille); margin: 6px 6px 5px;
    background: color-mix(in srgb, var(--hn-text) 30%, transparent);
  }
  .automatik-stunde .streifen.absenkung { background: var(--hn-sonne); }
  .automatik-stunde .streifen.heizpause { background: var(--hn-at); }
  .automatik-stunde .streifen.nur_ww { background: var(--hn-ww); }
  .automatik-stunde .raum { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  .automatik-stundenkasten {
    margin: 0 0 14px; padding: 10px 14px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); font-size: var(--hn-schrift-13); line-height: 1.5;
  }
  .automatik-stundenwerte { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 20px; }
  .automatik-stundenwerte .kopf { font-weight: 700; }
  .automatik-stundenwerte .modus { font-weight: 600; }
  .automatik-stundenwerte .modus.m-absenkung { color: var(--hn-sonne); }
  .automatik-stundenwerte .modus.m-heizpause { color: var(--hn-at); }
  .automatik-stundenwerte .modus.m-nur_ww { color: var(--hn-ww); }
  .automatik-stundenwerte .vorrang { color: var(--hn-sonne); }
  .automatik-verlaufkopf .korrektur {
    display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px 8px;
    font-size: var(--hn-schrift-12); color: var(--hn-gedaempft);
  }
  .automatik-schalter.klein { font-size: var(--hn-schrift-12); font-weight: 500; gap: 8px; }
  .automatik-schalter.klein i { width: 32px; height: 18px; }
  .automatik-schalter.klein i::after { top: 2px; left: 2px; width: 12px; height: 12px; }
  .automatik-schalter.klein i::before { top: 4px; left: 21px; width: 3px; height: 6px; }
  .automatik-schalter.klein.an i::after { transform: translateX(14px); }
  .automatik-korrekturmarke {
    padding: 2px 8px; border-radius: var(--hn-radius-pille); font-size: var(--hn-schrift-12); font-weight: 600; white-space: nowrap;
    background: var(--hn-flaeche); color: var(--hn-gedaempft); opacity: 0.75;
  }
  .automatik-korrekturmarke.wirkt {
    opacity: 1; background: var(--hn-akzent-hauch); color: var(--hn-akzent-schrift);
  }
  .automatik-stundenkasten .protokoll { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); margin-top: 2px; }
  .automatik-tag-bild {
    position: relative; touch-action: pan-y; cursor: crosshair;
    user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent;
  }
  .automatik-tag-bild svg { display: block; width: 100%; height: 190px; }
  .automatik-tagesmarke {
    position: absolute; transform: translateY(-110%); font-size: var(--hn-schrift-11); line-height: 1;
    color: var(--hn-gedaempft); pointer-events: none;
  }
  .automatik-tagesmarke.achse { left: 4px; }
  .automatik-tagesmarke.grenze { right: 4px; }
  .automatik-zeiger {
    position: absolute; top: 0; bottom: 0; width: 0; pointer-events: none;
    border-left: 1px solid var(--hn-text); opacity: 0.6;
  }
  .automatik-tipp {
    position: absolute; top: 4px; pointer-events: none; z-index: 2;
    background: var(--hn-text); color: var(--hn-grund); border-radius: var(--hn-radius-feld);
    padding: 6px 9px; font-size: var(--hn-schrift-12); line-height: 1.45; white-space: nowrap;
    box-shadow: var(--hn-schatten-schwebend);
  }
  .automatik-tipp > div:first-child { font-weight: 700; }
  .automatik-tag .al-sonne {
    fill: color-mix(in srgb, var(--hn-sonne) 22%, transparent);
    stroke: color-mix(in srgb, var(--hn-sonne) 55%, transparent); stroke-width: 1; vector-effect: non-scaling-stroke;
  }
  .automatik-tag .al-grund { fill: var(--hn-flaeche); }
  .automatik-tag .al-m-programm { fill: color-mix(in srgb, var(--hn-text) 28%, transparent); }
  .automatik-tag .al-m-absenkung, .automatik-tag .al-absenkung { fill: var(--hn-sonne); }
  .automatik-tag .al-m-heizpause { fill: var(--hn-at); }
  .automatik-tag .al-m-nur_ww { fill: var(--hn-ww); }
  .automatik-tag .al-plan, .automatik-tag .al-verlaengerung { opacity: 0.45; }
  .automatik-tag .al-verlaengerung { fill: var(--hn-sonne); }
  .automatik-tag .al-jetzt {
    stroke: var(--hn-text); stroke-width: 1; stroke-dasharray: 3 3; vector-effect: non-scaling-stroke; opacity: 0.7;
  }
  .automatik-tag .al-aussen { fill: none; stroke: var(--hn-warm); stroke-width: 2; vector-effect: non-scaling-stroke; }
  .automatik-tag .al-prognose {
    fill: none; stroke: var(--hn-warm); stroke-width: 2; stroke-dasharray: 3 4; vector-effect: non-scaling-stroke;
  }
  .automatik-tag .al-gedaempft { fill: none; stroke: var(--hn-at); stroke-width: 2; vector-effect: non-scaling-stroke; }
  .automatik-tag .al-vorhersage {
    fill: none; stroke: var(--hn-akzent); stroke-width: 2; stroke-dasharray: 4 3; vector-effect: non-scaling-stroke;
  }
  .automatik-tag .al-grenze { stroke: var(--hn-gedaempft); stroke-dasharray: 6 5; vector-effect: non-scaling-stroke; }
  .automatik-achse { display: flex; justify-content: space-between; font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); margin-top: 6px; }
  .automatik-legende { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); margin-top: 12px; }
  /* Farbmarke und Text je Eintrag auf einer Mittellinie, auch für die dünnen Linien. */
  .automatik-legende > span { display: inline-flex; align-items: center; }
  .automatik-legende i { display: inline-block; width: 14px; height: 10px; border-radius: var(--hn-radius-klein); margin-right: 6px; flex-shrink: 0; }
  .automatik-legende i.al-aussen { background: var(--hn-warm); height: 2px; }
  .automatik-legende i.al-prognose { height: 2px; background: repeating-linear-gradient(90deg, var(--hn-warm) 0 3px, transparent 3px 6px); }
  .automatik-legende i.al-gedaempft { background: var(--hn-at); height: 2px; }
  .automatik-legende i.al-vorhersage { height: 2px; background: repeating-linear-gradient(90deg, var(--hn-akzent) 0 4px, transparent 4px 7px); }
  .automatik-legende i.al-grenze { height: 2px; background: repeating-linear-gradient(90deg, var(--hn-gedaempft) 0 4px, transparent 4px 7px); }
  .automatik-legende i.al-sonne { background: color-mix(in srgb, var(--hn-sonne) 45%, transparent); }

  /* Einstellungen */
  .karte.automatik-erweitert { padding: 0; }
  .automatik-einstellungskopf {
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 16px var(--hn-abstand-karte-x);
    cursor: pointer; list-style: none;
  }
  .automatik-einstellungskopf::-webkit-details-marker { display: none; }
  .automatik-einstellungskopf { position: relative; padding-right: calc(var(--hn-abstand-karte-x) + 32px); }
  .automatik-einstellungskopf .pfeil {
    position: absolute; top: calc(50% - 10px); right: var(--hn-abstand-karte-x);
    --mdc-icon-size: 20px; opacity: 0.6; transition: transform var(--hn-dauer);
  }
  .automatik-erweitert[open] .automatik-einstellungskopf .pfeil { transform: rotate(180deg); }
  .automatik-einstellungskopf .titelblock { flex: 1; min-width: 180px; }
  .automatik-einstellungskopf .unter { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); margin-top: 2px; }
  .karte.automatik-erweitert { position: relative; }
  /* Die Tasten stehen nach dem summary und sitzen optisch in dessen Zeile; zugeklappt sind sie verborgen. */
  .automatik-einstellungstasten {
    display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
    position: absolute; top: 14px; right: calc(var(--hn-abstand-karte-x) + 32px);
  }
  .automatik-erweitert[open] > .automatik-einstellungskopf { padding-right: 412px; }
  .automatik-erweitert:not([open]) .automatik-einstellungstasten { display: none; }
  .automatik-gruppen {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; padding: 0 var(--hn-abstand-karte-x) 4px;
  }
  .automatik-einstellungsgruppe {
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); padding: 4px 16px 6px; min-width: 0;
  }
  .automatik-einstellungsgruppe h4 {
    margin: 10px 0 4px; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft);
  }
  .automatik-feld {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px;
    padding: 9px 0; border-top: 1px solid var(--hn-flaeche); min-height: 48px;
  }
  .automatik-einstellungsgruppe h4 + .automatik-feld { border-top: none; }
  /* Passt das längste Wort des Titels nicht neben das Feld, rutscht das Feld darunter. */
  .automatik-feldtext { position: relative; flex: 1 1 0; min-width: min-content; }
  .automatik-feldtitel {
    padding: 0; border: none; background: none; color: inherit; font: inherit; font-size: var(--hn-schrift-14); text-align: left;
  }
  button.automatik-feldtitel { cursor: help; border-radius: var(--hn-radius-klein); }
  /* Mittig zur Zeile, die mindestens 48 px hoch ist; so berühren sich die Tippflächen zweier Zeilen nicht. */
  button.automatik-feldtitel::before {
    content: ""; position: absolute; left: 0; top: 50%; transform: translateY(-50%);
    width: 100%; min-width: var(--hn-tippziel); height: max(var(--hn-tippziel), 100%);
  }
  /* Reicht die Tippfläche des Titels bis ans Feld, gehört der Tipp dem Feld. */
  .automatik-feldtext + * { position: relative; z-index: 1; margin-left: auto; }
  button.automatik-feldtitel:hover { text-decoration: underline dotted; text-underline-offset: 3px; }
  .automatik-feld.geaendert .automatik-feldtitel::after {
    content: ""; display: inline-block; width: 6px; height: 6px; margin-left: 8px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-akzent); vertical-align: middle;
  }
  .automatik-feld .profilwert { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); margin-top: 2px; }
  .automatik-feld.gesperrt { opacity: var(--hn-gesperrt); }
  .automatik-feld .eingabe { display: flex; align-items: center; gap: 8px; flex: none; }
  .automatik-feld .eingabe > input, .automatik-feld select {
    padding: 6px 10px; border-radius: var(--hn-radius-feld); font: inherit; font-size: var(--hn-schrift-14);
    background: var(--hn-grund); color: inherit; border: 1px solid var(--hn-linie);
  }
  .automatik-feld .eingabe > input { width: 72px; text-align: right; font-variant-numeric: tabular-nums; }
  .automatik-feld .eingabe > input[type="time"] { width: 96px; }
  .automatik-feld select { min-width: 100px; }
  .automatik-feld.breit select { min-width: 200px; }
  .automatik-feld.geaendert .eingabe > input, .automatik-feld.geaendert .zahl-feld, .automatik-feld.geaendert select { border-color: color-mix(in srgb, var(--hn-akzent) 55%, transparent); }
  .automatik-feld .einheit { width: 28px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .automatik-leiste { display: flex; gap: 8px; margin: 0; padding: 16px var(--hn-abstand-karte-x); flex-wrap: wrap; }

  /* Protokoll */
  .automatik-protokollkarte { padding: var(--hn-abstand-karte); }
  .automatik-protokollkarte > .kartenkopf { margin-bottom: 0; }
  .automatik-verweis {
    padding: 0; border: none; background: none; cursor: pointer;
    font: inherit; font-size: var(--hn-schrift-13); color: var(--hn-akzent-schrift);
  }
  .automatik-verweis:hover { text-decoration: underline; }
  .automatik-protokolltag {
    margin: 16px 0 2px; padding-bottom: 6px; border-bottom: 1px solid var(--hn-linie);
    font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft);
  }
  .automatik-protokoll { list-style: none; margin: 0; padding: 0; }
  .automatik-protokoll li {
    display: grid; grid-template-columns: 48px minmax(0, 1fr); gap: 12px; align-items: baseline;
    padding: 10px 0; border-bottom: 1px solid var(--hn-flaeche); font-size: var(--hn-schrift-13); line-height: 1.45;
  }
  .automatik-protokoll li:last-child { border-bottom: none; }
  .automatik-protokoll li.automatik-laeufe { display: block; padding: 6px 0; }
  .automatik-laeufe summary {
    display: flex; align-items: center; gap: 6px; list-style: none; cursor: pointer;
    font-size: var(--hn-schrift-12); color: var(--hn-gedaempft);
  }
  .automatik-laeufe summary::-webkit-details-marker { display: none; }
  .automatik-laeufe summary .pfeil { --mdc-icon-size: 16px; transform: rotate(-90deg); transition: transform var(--hn-dauer); }
  .automatik-laeufe details[open] summary .pfeil { transform: none; }
  .automatik-laeufe .automatik-regellauf { margin-top: 4px; padding-left: 10px; border-left: 2px solid var(--hn-linie); }
  .automatik-protokoll .zeit {
    color: var(--hn-gedaempft); font-variant-numeric: tabular-nums;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: var(--hn-schrift-12);
  }
  .automatik-protokoll .inhalt { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; min-width: 0; }
  .automatik-protokoll .art { font-size: var(--hn-schrift-11); font-weight: 700; padding: 2px 8px; border-radius: var(--hn-radius-pille); white-space: nowrap; }
  .automatik-protokoll .art.geschrieben { background: var(--hn-gut-hauch); color: var(--hn-gut); }
  .automatik-protokoll .art.haette, .automatik-protokoll .art.empfohlen, .automatik-protokoll .art.verworfen { border: 1px dashed color-mix(in srgb, var(--hn-sonne) 60%, transparent); color: var(--hn-sonne); }
  .automatik-protokoll .art.abgelehnt { background: var(--hn-fehler-hauch); color: var(--hn-fehler); }
  .automatik-protokoll .art.budget, .automatik-protokoll .art.eingriff { background: var(--hn-warm-hauch); color: var(--hn-warm); }
  .automatik-protokoll .art.geprueft, .automatik-protokoll .art.einstellung { background: var(--hn-flaeche); color: var(--hn-gedaempft); }
  .automatik-protokoll .art.schreibt { background: var(--hn-gut-hauch); color: var(--hn-gut); }
  .automatik-protokoll .art.zaehlt, .automatik-protokoll .art.haelt { background: var(--hn-flaeche); color: var(--hn-gedaempft); }
  .automatik-protokoll .art.wechselt { background: var(--hn-marke-hauch); color: var(--hn-marke); }
  .automatik-protokoll .lauf.schreibt, .automatik-protokoll .lauf.wechselt { font-weight: 600; }
  .automatik-kern { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin-top: 6px; max-width: 100%; }
  .automatik-kern .anstehend { font-size: var(--hn-schrift-12); font-weight: 600; margin-right: 4px; }
  .bewertung { font-size: var(--hn-schrift-11); padding: 1px 7px; border-radius: var(--hn-radius-pille); background: var(--hn-flaeche); color: var(--hn-gedaempft); max-width: 100%; overflow-wrap: anywhere; }
  /* Unerfüllt in Orange wie andere Hinweise; Rot bleibt der Störung. */
  .bewertung.nein { background: var(--hn-warm-hauch); color: var(--hn-warm); }
  .bewertung.kern { outline: 1px solid var(--hn-linie); color: inherit; }

  /* Einladung */
  .automatik-einladungskarte { border-style: dashed; padding: var(--hn-abstand-karte); }
  .automatik-einladungskarte > .kartenkopf { margin-bottom: 0; }
  .automatik-stand { margin-left: auto; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); white-space: nowrap; }
  .automatik-einladung { font-size: var(--hn-schrift-13); line-height: 1.55; color: var(--hn-gedaempft); margin: 10px 0 14px; }
  .karte > .automatik-knopf { align-self: flex-start; }

  /* Einrichtungsdialog */
  .automatik-beschriftet { margin-top: 8px; }
  .automatik-unter { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); margin-bottom: 4px; }
  .automatik-haken-zeile.veraltet { color: var(--hn-warm); }
  .automatik-dialog {
    max-width: 560px; max-height: 86vh; padding: 0; overflow: hidden;
    display: flex; flex-direction: column;
  }
  .automatik-dialog .dialog-kopf {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 14px 14px 12px 24px; border-bottom: 1px solid var(--hn-linie);
  }
  .automatik-dialog .dialog-titel { margin: 0; }
  .automatik-dialog-inhalt { flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 4px 24px 18px; }
  .automatik-dialog .dialog-leiste {
    margin-top: 0; padding: 14px 24px 18px; border-top: 1px solid var(--hn-linie);
  }
  .dialog-schliessen {
    flex-shrink: 0; width: 36px; height: 36px; border-radius: var(--hn-radius-kreis);
    border: none; background: transparent; color: inherit; opacity: 0.7;
    font-size: var(--hn-schrift-17); line-height: 1; cursor: pointer;
  }
  .dialog-schliessen:hover { background: var(--hn-flaeche); opacity: 1; }
  .automatik-dialog section { margin-top: 14px; }
  .automatik-dialog h4 { margin: 0 0 6px; font-size: var(--hn-schrift-13); font-weight: 600; opacity: 0.7; }
  .automatik-dialog select { margin-top: 6px; }
  .automatik-haken {
    max-height: 160px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px;
  }
  .automatik-haken-zeile {
    display: flex; align-items: center; gap: 8px; font-size: var(--hn-schrift-13); flex-shrink: 0;
  }
  .automatik-beschriftet > .automatik-haken-zeile { margin-bottom: 6px; }
  .automatik-haken-zeile[hidden] { display: none; }
  .automatik-suche {
    width: 100%; box-sizing: border-box; margin-bottom: 8px; padding: 8px 10px;
    border-radius: var(--hn-radius-feld); border: 1px solid var(--hn-linie);
    background: var(--hn-flaeche); color: inherit; font: inherit;
  }
  .automatik-suche-leer { margin: 4px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  @media (max-width: 900px) {
    .automatik-gruppen { grid-template-columns: minmax(0, 1fr); }
  }
  @media (max-width: 700px) {
    .automatik-stunden {
      grid-template-columns: repeat(17, minmax(52px, 1fr)); overflow-x: auto;
      scroll-snap-type: x proximity; scrollbar-width: thin; padding-bottom: 4px;
    }
    .automatik-stunde { scroll-snap-align: start; }
    .automatik-werte { grid-template-columns: minmax(0, 1fr); }
    .automatik-wert.breit { grid-column: auto; }
    .automatik-feld.breit select { min-width: 0; max-width: 55vw; }
    .automatik-gruppe + .automatik-gruppe, .automatik-schalter + .automatik-gruppe { padding-left: 0; border-left: none; }
    /* Das Segment nimmt die ganze Zeile unter dem Titel ein; lange Tasten brechen um, statt überzustehen. */
    .automatik-gruppe { flex: 1 1 100%; min-width: 0; flex-wrap: wrap; gap: 6px 10px; }
    .automatik-segment { flex: 1 1 100%; min-width: 0; flex-wrap: wrap; }
    .automatik-segment button { flex: 1 1 auto; padding: 6px 8px; white-space: nowrap; }
    .automatik-hinweis { flex-wrap: wrap; }
    .automatik-hinweis .text { flex: 1 1 100%; }
    .automatik-stundenlegende { margin-left: 0; }
    .automatik-einstellungstasten { position: static; padding: 0 20px 12px; }
    .automatik-erweitert[open] > .automatik-einstellungskopf { padding-right: calc(var(--hn-abstand-karte-x) + 32px); }
  }
`;
