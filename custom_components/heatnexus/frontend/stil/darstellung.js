/** Stil: Fenster „Darstellung“ (teile/darstellung.js). Zusammengesetzt in `stil.js`. */

export const DARSTELLUNG = `
  /* --- Darstellung ----------------------------------------------------- */
  .dialog.darstellung { max-width: 600px; }
  .darstellung-zeile {
    display: grid; grid-template-columns: minmax(0, 150px) minmax(0, 1fr); gap: 16px;
    padding: 16px 0; border-top: 1px solid var(--hn-linie);
  }
  .dialog-titel + .darstellung-zeile { margin-top: 14px; }
  /* Überschrift je Gruppe; die erste Zeile darunter braucht keine eigene Linie. */
  .darstellung-gruppe {
    margin: 26px 0 0; padding: 0 0 8px; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-marke);
    border-bottom: 3px double var(--hn-linie);
  }
  .dialog-titel + .darstellung-gruppe { margin-top: 16px; }
  .darstellung-gruppe + .darstellung-zeile { border-top: none; }
  .darstellung-name {
    margin: 0; font-size: var(--hn-schrift-14); font-weight: 600; letter-spacing: 0;
    text-transform: none; opacity: 1; color: var(--hn-text);
  }
  .darstellung-erklaerung { margin: 4px 0 0; font-size: var(--hn-schrift-12); line-height: 1.4; color: var(--hn-gedaempft); }
  /* Schmal steht der Name über der Wahl. */
  @media (max-width: 560px) {
    .darstellung-zeile { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  }
  .darstellung-wahl { display: grid; gap: 8px; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); }
  .darstellung-wahl.farben { grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); }
  .darstellung-wahl.menue, .darstellung-wahl.strang, .darstellung-wahl.alle {
    grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  }
  .darstellung-muster {
    display: flex; flex-direction: column; gap: 8px; padding: 8px; border-radius: var(--hn-radius-zeile);
    font: inherit; color: inherit; text-align: left; cursor: pointer;
    background: var(--hn-grund); border: 2px solid var(--hn-linie);
  }
  .darstellung-muster:hover { border-color: color-mix(in srgb, var(--hn-akzent) 45%, transparent); }
  .darstellung-muster[aria-pressed="true"] { border-color: var(--hn-akzent); }
  .muster-name { font-size: var(--hn-schrift-13); font-weight: 600; }

  /* Jede Vorschau ist ein Ausschnitt der Oberfläche: gleiche Fläche, gleicher Rahmen. */
  .farb-vorschau, .kopf-vorschau, .alle-vorschau, .strang-vorschau, .skala-vorschau {
    position: relative; box-sizing: border-box; height: 52px; border-radius: var(--hn-radius-feld); overflow: hidden;
    border: 1px solid color-mix(in srgb, var(--hn-text) 18%, transparent);
  }
  .farb-vorschau i { position: absolute; left: 8px; right: 8px; border-radius: var(--hn-radius-klein); }
  .farb-vorschau .balken { top: 8px; right: auto; width: 30px; height: 5px; }
  .farb-vorschau .flaeche { top: 19px; bottom: 8px; }
  .kopf-vorschau {
    display: flex; align-items: center; justify-content: center; gap: 8px; padding: 0 10px;
    container-type: inline-size;
  }
  /* Die Farbskala als kurze Spur über die ganze Spanne, von kühl nach warm. */
  .skala-vorschau { display: flex; align-items: center; gap: 2px; padding: 0 8px; background: var(--hn-karte); }
  .skala-vorschau i { flex: 1; height: 20px; border-radius: var(--hn-radius-klein); }
  .kopf-vorschau .zeichen { width: 26px; height: 26px; flex: none; }
  .kopf-vorschau ha-icon { --mdc-icon-size: 22px; color: var(--hn-gedaempft); }
  .kopf-vorschau > i { flex: 0 1 44px; min-width: 12px; height: 6px; border-radius: var(--hn-radius-pille); background: color-mix(in srgb, var(--hn-text) 22%, transparent); }
  .kopf-vorschau .wortmarke .marke { font-size: var(--hn-schrift-17); }
  .kopf-vorschau .wortmarke.farbig .marke { font-size: var(--hn-schrift-17); }
  /* In einer schmalen Kachel ist der Name kleiner, sonst stößt er an den Rand. */
  @container (max-width: 135px) {
    .kopf-vorschau .wortmarke .marke, .kopf-vorschau .wortmarke.farbig .marke { font-size: var(--hn-schrift-14); }
  }

  /* Anlagenteile als Kärtchen an einer Leitung, wie im Schaubild. */
  .strang-vorschau { display: flex; align-items: center; justify-content: center; }
  .strang-vorschau .strang { display: flex; flex-direction: column; align-items: flex-start; gap: 5px; }
  .strang-vorschau .gruppe { position: relative; display: flex; gap: 5px; }
  .strang-vorschau .gruppe::before {
    content: ""; position: absolute; left: 4px; right: 4px; top: 50%; height: 2px; margin-top: -1px;
    background: color-mix(in srgb, var(--hn-akzent) 70%, transparent);
  }
  .strang-vorschau i, .alle-vorschau i {
    position: relative; box-sizing: border-box; border-radius: var(--hn-radius-klein); background: var(--hn-karte);
    border: 1px solid color-mix(in srgb, var(--hn-text) 16%, transparent);
  }
  .strang-vorschau i { width: 20px; height: 15px; }
  .strang-vorschau i::after {
    content: ""; position: absolute; left: 3px; top: 3px; width: 4px; height: 4px;
    border-radius: var(--hn-radius-kreis); background: var(--hn-akzent);
  }
  .strang-vorschau.verkleinern i { width: 12px; height: 10px; }
  .strang-vorschau.verkleinern i::after { left: 2px; top: 2px; width: 3px; height: 3px; }

  /* Zwei Anlagen, unterschieden an der Farbe der Kartenkante. */
  .alle-vorschau { display: flex; flex-direction: column; justify-content: center; gap: 4px; padding: 5px 8px; }
  .alle-vorschau .gruppe { display: flex; gap: 4px; flex: 1; }
  .alle-vorschau i { flex: 1; border-top: 2px solid var(--hn-akzent); }
  .alle-vorschau i.b { border-top-color: var(--hn-gedaempft); }
  .alle-vorschau.zusammen { flex-direction: row; }
  .alle-vorschau.zusammen .gruppe {
    flex-direction: column; gap: 3px; padding: 3px; border-radius: var(--hn-radius-klein); background: var(--hn-karte);
    border: 1px solid color-mix(in srgb, var(--hn-text) 16%, transparent);
  }
  .alle-vorschau.zusammen i { border-left: 0; border-right: 0; border-bottom: 0;
    background: color-mix(in srgb, var(--hn-text) 7%, var(--hn-karte)); }

  /* Farben der Beschriftung: Name links, Wähler rechts; die Deckkraft mit Prozentzahl. */
  .beschriftung-wahl { display: flex; flex-direction: column; gap: 10px; }
  .eigene-skala { margin-top: 12px; }
  .eigene-skala[hidden] { display: none; }
  .beschriftung-feld {
    display: grid; grid-template-columns: minmax(0, 1fr) auto 3.5em; align-items: center; gap: 10px;
    font-size: var(--hn-schrift-13); color: var(--hn-text);
  }
  .beschriftung-farbzeile { display: flex; flex-direction: column; gap: 6px; font-size: var(--hn-schrift-13); color: var(--hn-text); }
  .beschriftung-farben { display: flex; flex-wrap: wrap; gap: 8px; }
  .beschriftung-warnung { margin: 0; font-size: var(--hn-schrift-12); color: var(--hn-warnung); }
  .beschriftung-farbe, .beschriftung-eigene {
    width: 34px; height: 34px; padding: 0; border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-kreis);
    cursor: pointer;
  }
  /* Der Regenbogen und die Pipette kennzeichnen das freie Feld; gewählt zeigt es die Farbe selbst. */
  .beschriftung-eigene {
    position: relative; box-sizing: border-box; display: grid; place-items: center;
    color: var(--hn-farbrad-symbol); --mdc-icon-size: 18px;
    background: var(--hn-farbrad);
  }
  .beschriftung-eigene.gewaehlt { background: var(--eigene-farbe); }
  .beschriftung-eigene ha-icon { pointer-events: none; filter: drop-shadow(var(--hn-schatten-kontur)); }
  .beschriftung-eigene input {
    position: absolute; inset: 0; width: 100%; height: 100%; padding: 0; border: none;
    opacity: 0; cursor: pointer;
  }
  .beschriftung-farbe[aria-pressed="true"], .beschriftung-eigene.gewaehlt {
    box-shadow: 0 0 0 2px var(--hn-karte), 0 0 0 4px var(--hn-akzent);
  }
  .beschriftung-farbe:focus-visible { outline-offset: 4px; }
  .beschriftung-eigene:focus-within { outline: 2px solid var(--hn-akzent); outline-offset: 4px; }
  .beschriftung-feld input[type="range"] { width: 140px; accent-color: var(--hn-akzent); }
  .beschriftung-zahl { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  .beschriftung-zurueck { align-self: flex-start; }
  /* Eine Wahl, die nur bei einer anderen gilt, steht darunter als schmaler Umschalter. */
  .darstellung-unter { margin-top: 14px; }
  .unter-name {
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 10px;
    margin-bottom: 6px; font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-text);
  }
  .unter-bedingung { font-weight: 400; color: var(--hn-gedaempft); }
  .darstellung-wahl.kompakt {
    grid-template-columns: none; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 3px; padding: 3px;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche);
  }
  .darstellung-wahl.kompakt .darstellung-muster {
    justify-content: center; align-items: center; text-align: center; min-height: var(--hn-hoehe-feld); padding: 6px;
    border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); background: none; color: var(--hn-gedaempft);
  }
  .darstellung-wahl.kompakt .darstellung-muster:hover { color: var(--hn-text); }
  .darstellung-wahl.kompakt .darstellung-muster[aria-pressed="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text);
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  .darstellung-wahl.kompakt .darstellung-muster:focus-visible { outline-offset: -3px; }
  .darstellung-unter.gesperrt .darstellung-wahl { opacity: var(--hn-gesperrt); }
  .darstellung-unter.gesperrt .darstellung-muster { cursor: not-allowed; }
  .darstellung-unter.gesperrt .darstellung-muster:hover { background: var(--hn-grund); }

  /* Der Schleier misst den Platz für das Fenster; unter 868 px steht der Streifen statt der Spalte. */
  .schleier.mit-vorschau { container: dv-platz / inline-size; }
  /* Vorschau: breit eine Spalte rechts, die beim Blättern stehen bleibt; die runde Taste klappt sie ein.
     Ein Raster statt Flex: Die Zeile wächst mit der Auswahl, so reicht die Spalte bis ans Ende. */
  .dialog.darstellung.mit-vorschau {
    max-width: 968px; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr) 344px;
  }
  .dialog.darstellung.mit-vorschau.zu { max-width: 640px; grid-template-columns: minmax(0, 1fr) 40px; }
  .dialog.mit-vorschau > .d-inhalt { min-width: 0; padding: 22px 24px; }
  /* Breit rollt das Fenster, das hier keinen Innenabstand hat; schmal rollt der Inhalt. */
  .dialog.mit-vorschau > .d-inhalt > .dialog-leiste { bottom: 0; }
  .dv {
    --dv-rand: 20px; position: relative; min-width: 0; padding: 22px var(--dv-rand);
    border-left: 1px solid var(--hn-linie); background: color-mix(in srgb, var(--hn-text) 4%, var(--hn-karte));
  }
  .dialog.mit-vorschau.zu .dv { --dv-rand: 0px; }
  .dialog.mit-vorschau.zu .dv-inhalt { display: none; }
  .dv-halt { position: sticky; top: 22px; }
  .dv-klappe {
    position: absolute; left: calc(-15px - var(--dv-rand)); top: -6px; z-index: 2;
    display: grid; place-items: center; width: 30px; height: 30px; padding: 0; border-radius: var(--hn-radius-kreis);
    background: var(--hn-karte); border: 1px solid var(--hn-linie); color: var(--hn-text); cursor: pointer;
    box-shadow: var(--hn-schatten-angehoben); --mdc-icon-size: 18px;
  }
  .dv-klappe ha-icon { transition: transform 0.2s ease; }
  .dialog.mit-vorschau.zu .dv-klappe ha-icon { transform: rotate(180deg); }
  .dv-kopf {
    margin: 0 0 12px 14px; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-marke);
  }
  .dv-flaeche {
    display: flex; flex-direction: column; gap: 10px; padding: 12px; border-radius: var(--hn-radius-karte);
    background: var(--hn-grund); border: 1px solid var(--hn-linie); color: var(--hn-text);
  }
  .dv-flaeche .markenblock .zeichen { width: 26px; height: 26px; }
  .dv-flaeche .markenblock ha-icon { --mdc-icon-size: 22px; color: var(--hn-gedaempft); }
  .dv-flaeche .wortmarke .marke { font-size: var(--hn-schrift-17); }
  .dv-flaeche .wortmarke.farbig .marke { font-size: var(--hn-schrift-17); }
  .dv-reiter {
    display: flex; gap: 2px; border-bottom: 1px solid var(--hn-flaeche);
    font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-gedaempft);
  }
  .dv-reiter span { padding: 6px 10px; border-bottom: 2px solid transparent; }
  .dv-reiter span.an { color: var(--hn-akzent-schrift); border-bottom-color: var(--hn-akzent); }
  .dv-flaeche .karte { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: var(--hn-radius-karte); }
  .dv-flaeche .kartenkopf { margin: 0; }
  .dv-flaeche .karte h2 { margin: 0; font-size: var(--hn-schrift-14); }
  .dv-flaeche .fragezeichen { cursor: default; }
  .dv-zeile { display: flex; justify-content: space-between; gap: 12px; font-size: var(--hn-schrift-13); }
  .dv-zeile b { color: var(--hn-wert); font-weight: 600; font-variant-numeric: tabular-nums; }
  .dv-lage { display: flex; align-items: center; gap: 6px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .dv-lage i { width: 7px; height: 7px; border-radius: var(--hn-radius-kreis); background: var(--hn-akzent); }
  .dv-lage b { color: var(--hn-text); font-weight: 600; }
  .dv-flaeche .zp-listenzeile { min-height: 24px; font-size: var(--hn-schrift-13); }
  .dv-unten { display: flex; gap: 10px; align-items: stretch; }
  .dv-unten .befund-kachel { flex: 0 1 170px; background: var(--hn-karte); cursor: default; }
  .dv-unten .befund-kachel:hover { background: var(--hn-karte); }
  .dv-tasten { display: flex; flex-direction: column; justify-content: center; gap: 8px; }
  .dv-tasten .zp-taste { cursor: default; }
  .dv-tasten .zp-taste:hover { background: var(--hn-flaeche); }
  .dv-tasten .zp-taste.zp-aktivieren {
    background: var(--hn-haupttaste); border-color: var(--hn-haupttaste-rand); color: var(--hn-haupttaste-text);
  }
  .dv-tasten .zp-taste.zp-aktivieren:hover { background: var(--hn-haupttaste); filter: none; }

  /* Schmal deckt das Fenster das Panel; der Streifen oben zeigt die Wahl, darunter blättert nur die Auswahl. */
  .dv-streifen {
    display: none; flex: none; padding: 10px 12px;
    border-radius: calc(var(--hn-radius-karte) - 1px) calc(var(--hn-radius-karte) - 1px) 0 0; border-bottom: 1px solid var(--hn-linie);
    background: color-mix(in srgb, var(--hn-text) 4%, var(--hn-karte));
  }
  .dv-streifen .dv-kopf { margin: 0 0 6px 4px; }
  .dv-streifen .dv-flaeche { padding: 8px 10px; gap: 8px; border-radius: var(--hn-radius-zeile); }
  .dv-streifenzeile { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .dv-streifenzeile .markenblock { min-width: 0; }
  .dv-streifenzeile .dv-wert {
    margin-left: auto; font-weight: 600; color: var(--hn-wert); font-variant-numeric: tabular-nums; white-space: nowrap;
  }
  .dv-streifenzeile .dv-tasten { flex-direction: row; }
  .dv-streifen .zp-taste { padding: 5px 10px; font-size: var(--hn-schrift-12); }
  .dv-streifen .zp-rahmen { padding: 2px; border-radius: calc(var(--hn-radius-zeile) - 3px); }
  .dv-streifen .zp-spur { height: 16px; }
  .dv-streifen .zp-stueck { font-size: 0; border-radius: var(--hn-radius-feld); }
  .dv-streifen .jetzt-linie { top: -3px; bottom: -3px; }
  @container dv-platz (width < 868px) {
    .dialog.darstellung.mit-vorschau, .dialog.darstellung.mit-vorschau.zu {
      max-width: 600px; display: flex; flex-direction: column; overflow: hidden;
    }
    .dialog.mit-vorschau > .d-inhalt { flex: 1 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
    .dialog.mit-vorschau > .d-inhalt > .dialog-leiste { bottom: -22px; }
    .dialog.mit-vorschau > .dv { display: none; }
    .dv-streifen { display: block; }
  }
`;
