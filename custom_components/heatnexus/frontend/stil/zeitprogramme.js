/** Stil: Zeitprogramme: Wochenraster und Editor (teile/zeitprogramme.js). Zusammengesetzt in `stil.js`. */

// Schwarz oder Weiß, je nachdem, was vor dem Grund mindestens 4,5:1 hält: Leuchtdichte nach WCAG, Grenze 0,18.
const POL = "clamp(0, (0.18 - (0.2126 * r + 0.7152 * g + 0.0722 * b)) * 100000, 1)";
const gegenpol = (grund) => `color(from ${grund} srgb-linear ${POL} ${POL} ${POL})`;

export const ZEITPROGRAMME = `
  /* --- Zeitprogramme: Wochenraster und Editor -------------------------- */
  /* Die Balken sitzen in Prozent der Spur, nicht in Bildpunkten: Die Karte
     ist mal eine Spalte breit und mal vier. In Bildpunkten säßen die Zeiten
     schon bei der zweiten Breite daneben. */
  /* Die Einheit hinter dem Eingabefeld: leise, aber da. */
  .zp-einheit { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); min-width: 20px; }

  /* Mit „?“ bricht der Titel um, statt die Taste abzuschneiden. */
  .status-zeile .titel.mit-hilfe { display: flex; align-items: center; gap: 8px; white-space: normal; overflow: visible; }
  .titel.mit-hilfe > span { min-width: 0; hyphens: auto; overflow-wrap: anywhere; }
  .titel.mit-hilfe .fragezeichen { flex: none; }

  /* Zahlenfeld in einer Statuszeile - es soll aussehen wie der Wert daneben,
     nicht wie ein Formularfeld. Die Pfeilchen des Browsers sind abgeschaltet:
     Sie sassen ueber der Einheit und trafen die Schrittweite der Anlage
     ohnehin nicht. */
  .zahl-feld {
    display: flex; align-items: center; flex: none;
    background: var(--hn-flaeche); border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-pille);
  }
  .zahl-feld:has(input:focus-visible) { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  /* Neben den Tasten bricht ein langer Name um, statt gekürzt zu werden. */
  .status-zeile:has(> .zahl-feld) .titel { white-space: normal; hyphens: auto; overflow-wrap: anywhere; }
  .zahl-wert { display: flex; align-items: baseline; justify-content: center; gap: 3px; min-width: 76px; cursor: text; }
  .zahl-feld input {
    width: 5ch; padding: 4px 0; text-align: right; background: transparent; border: 0; outline: none;
    font: inherit; font-size: var(--hn-schrift-14); font-weight: 600; font-variant-numeric: tabular-nums;
    color: var(--hn-text);
  }
  /* Kein Zahlenfeld zeigt die Pfeile des Browsers: Wo Schritte sinnvoll sind, stehen Minus und Plus. */
  input[type="number"]::-webkit-outer-spin-button,
  input[type="number"]::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
  input[type="number"] { -moz-appearance: textfield; appearance: textfield; }
  /* So breit wie die Zahl, damit Zahl und Einheit zusammen in der Mitte stehen. */
  @supports (field-sizing: content) { .zahl-feld input { width: auto; min-width: 1ch; field-sizing: content; } }
  .zahl-einheit { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  /* Die Rückmeldung steht darunter: Daneben schöbe sie die Tasten unter dem Finger weg. */
  .status-zeile:has(> .zahl-feld) { flex-wrap: wrap; row-gap: 2px; }
  .zahl-feld + .rueckmeldung { flex-basis: 100%; text-align: right; }
  .zahl-feld + .rueckmeldung:empty { display: none; }
  .zahl-taste {
    width: 40px; height: 38px; padding: 0; border: 0; border-radius: var(--hn-radius-pille); background: transparent;
    color: var(--hn-text); font: inherit; font-size: var(--hn-zahl-20); line-height: 1; cursor: pointer;
  }
  .zahl-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .zahl-taste:not(:disabled):hover { background: var(--hn-linie); }
  .zahl-taste:focus-visible { outline-offset: -2px; }
  /* Am Telefon braucht ein Finger mehr Fläche als ein Mauszeiger. */
  @media (max-width: 700px) { .zahl-taste { width: 44px; height: 44px; } }

  /* Karte je Anlagenteil: je Gruppe der geltende Wert, der Balken für heute und je Tagesgruppe eine Zeile.
     Die Farbstufen stehen als Rollen in grund.js; jede Skala wird zur Wärme hin dunkler oder bleibt je Familie geordnet. */
  :host {
    --zp-aus: color-mix(in srgb, var(--hn-text) 8%, var(--hn-grund));
  }
  /* --zp-flaeche ist der Grund der Gruppe, --zp-innen der ihrer Felder und Tasten. */
  .zp-karte { container-type: inline-size; align-self: start; --zp-flaeche: var(--hn-karte); --zp-innen: var(--hn-flaeche); }
  .zp-gruppe + .zp-gruppe { margin-top: 12px; padding-top: 14px; border-top: 1px solid var(--hn-linie); }
  /* Mit Platz stehen die Gruppen nebeneinander, jede als Kachel wie in der Übersicht. */
  @container (min-width: 620px) {
    .zp-gruppen { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .zp-gruppen:has(> :only-child) { display: block; max-width: 620px; }
    .zp-gruppe:not(:only-child) {
      margin: 0; padding: 14px 14px 6px; border: 0; border-radius: var(--hn-radius-karte); background: var(--hn-flaeche);
      --zp-flaeche: var(--hn-flaeche); --zp-innen: var(--hn-karte);
    }
    .zp-gruppe:last-child:nth-child(odd):not(:only-child) { grid-column: 1 / -1; }
  }
  @container (min-width: 940px) {
    .zp-gruppen { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
    .zp-gruppe:last-child:nth-child(odd):not(:only-child) { grid-column: auto; }
  }
  .zp-programm { display: flex; flex-direction: column; }
  .zp-kopfzeile { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 36px; }
  .zp-gruppenname { flex: none; margin: 0; color: var(--hn-text); font-size: var(--hn-schrift-14); font-weight: 600; line-height: 1.3; }
  .zp-programmname { min-width: 0; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); overflow-wrap: anywhere; text-align: right; }
  /* So breit wie der Name des Programms, höchstens bis zum Namen der Gruppe. */
  select.zp-wahl {
    width: auto; min-width: 0; max-width: 100%; min-height: 44px; padding: 6px 32px 6px 12px; border-color: transparent;
    border-radius: var(--hn-radius-zeile); -webkit-appearance: none; appearance: none;
    background:
      linear-gradient(45deg, transparent 42%, currentColor 42% 58%, transparent 58%) calc(100% - 17px) 50% / 6px 6px no-repeat,
      linear-gradient(-45deg, transparent 42%, currentColor 42% 58%, transparent 58%) calc(100% - 12px) 50% / 6px 6px no-repeat,
      var(--zp-innen);
    font-size: var(--hn-schrift-13); font-weight: 600; text-overflow: ellipsis; cursor: pointer;
  }
  /* Die Liste malt der Browser; ohne eigene Farben stünde dort im dunklen Thema helle Schrift auf Weiß. */
  select.zp-wahl option { background: var(--hn-karte); color: var(--hn-text); }
  .zp-geltend { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; margin: 6px 0 12px; }
  .zp-geltend b { font-size: var(--hn-zahl-30); font-weight: 500; line-height: 1.1; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .zp-geltend span { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  /* Gilt nichts, steht ein Wort statt einer Zahl; daneben die Taste, die es ändert. */
  .zp-geltend.ruht { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
  .zp-geltend.ruht b { font-size: var(--hn-schrift-17); font-weight: 600; letter-spacing: 0; line-height: 1.3; }
  .zp-geltend .zp-aktivieren { grid-area: 1 / 2 / span 2; padding: 0 16px; }
  .zp-reiter {
    flex: 1; min-width: 0; display: flex; gap: 3px; padding: 3px; border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche);
  }
  .zp-reiter button {
    position: relative; flex: 1; min-width: 0; display: flex; align-items: center; justify-content: center; gap: 6px;
    padding: 7px 8px; border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); background: transparent; color: var(--hn-gedaempft);
    font: inherit; font-size: var(--hn-schrift-13); white-space: nowrap; cursor: pointer;
  }
  .zp-reiter button:hover { color: var(--hn-text); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--hn-text) 45%, transparent); }
  .zp-reiter button[aria-selected="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text);
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  @media (max-width: 420px) {
    .zp-reiter button { flex: 1 1 auto; padding: 7px 5px; gap: 5px; }
  }
  .zp-zeilen { display: flex; flex-direction: column; }
  .zp-heute .zp-achse { margin-top: 4px; }
  .zp-zeile {
    display: grid; grid-template-columns: 62px minmax(0, 1fr) 20px; align-items: center; gap: 10px;
    min-height: 44px; border-top: 1px solid var(--hn-linie); cursor: pointer; font-size: var(--hn-schrift-13);
  }
  .zp-zeile.heute { grid-template-columns: auto minmax(0, 1fr) 20px; border-top: 0; }
  .zp-zeile:focus-visible { margin: 0 -10px; padding: 0 10px; outline-offset: -2px; border-radius: var(--hn-radius-feld); }
  .zp-gruppe .ohne-rahmen:focus-visible { outline: none; }
  .zp-zeile:hover .zp-pfeil { color: var(--hn-text); }
  .zp-tagname { white-space: nowrap; }
  .zp-zeilenwort { font-weight: 600; color: var(--hn-akzent-schrift); }
  .zp-zeile.heute .zp-tagname, .zp-zeilenwert { color: var(--hn-gedaempft); }
  .zp-pfeil { --mdc-icon-size: 20px; display: inline-flex; color: var(--hn-gedaempft); transition: transform var(--hn-dauer); }
  .zp-zeile.offen .zp-pfeil { transform: rotate(180deg); }
  .zp-detail { display: flex; flex-direction: column; gap: 8px; padding-bottom: 12px; }
  /* Der Wert vom Vortag, der eine Zeile vom Rest ihres Blocks trennt. */
  .zp-vortag { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .zp-listenzeile {
    display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; column-gap: 10px; align-items: center; min-height: 32px;
    margin: 0 -8px; padding: 0 8px; border-radius: var(--hn-radius-feld); font-size: var(--hn-schrift-14); font-variant-numeric: tabular-nums;
  }
  .zp-listenzeile.nun { background: var(--zp-innen); font-weight: 600; }
  .zp-detailtasten { gap: 8px; }
  .zp-detailtasten .zp-taste { flex: 1; }
  /* Tasten der Karte in der Form von .kachel-fuss: ruhige Fläche, Schrift im Akzent, hoch genug für den Finger. */
  .zp-detailtasten .zp-taste, .zp-geltend .zp-aktivieren {
    justify-content: center; min-height: 44px; border-color: transparent; border-radius: var(--hn-radius-zeile);
    background: var(--zp-innen); color: var(--hn-akzent-schrift);
  }
  .zp-detailtasten .zp-taste:hover, .zp-geltend .zp-aktivieren:hover { background: var(--hn-linie); }
  .zp-rahmen {
    --zp-unter: var(--hn-grund);
    padding: 3px; border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--zp-unter);
  }
  .zp-spur { position: relative; display: flex; gap: 2px; height: 30px; }
  .zp-rahmen.schmal { padding: 0; border: 0; border-radius: 0; background: none; --zp-aus: color-mix(in srgb, var(--hn-text) 16%, var(--zp-flaeche, var(--hn-karte))); }
  .zp-rahmen.schmal .zp-spur { height: 14px; }
  .zp-zeile .zp-rahmen.schmal .zp-spur { height: 10px; }
  .zp-rahmen.schmal .zp-stueck { border-radius: var(--hn-radius-klein); }
  .zp-rahmen.schmal .jetzt-linie { top: -4px; bottom: -4px; box-shadow: 0 0 0 2px var(--zp-flaeche, var(--hn-karte)); }
  .zp-rahmen.schmal + .zp-achse { margin-left: 0; margin-right: 0; }
  /* Die Schrift im Stück ist Schwarz oder Weiß, je nach seiner Farbe; ohne relative Farben gilt die erste Angabe.
     Auch der Ruhewert steht in voller Farbe: Mit dem Grund gemischt würden die Stufen trüb. */
  .zp-stueck {
    --zp-fond: var(--zp-ton, var(--zp-aus));
    flex: 0 0 auto; min-width: 0; height: 100%; border-radius: var(--hn-radius-feld); background: var(--zp-fond);
    display: grid; place-items: center; overflow: hidden; white-space: nowrap;
    font-size: var(--hn-schrift-12); font-style: normal; font-weight: 600; font-variant-numeric: tabular-nums;
    color: var(--hn-dunkle-schrift);
    color: ${gegenpol("var(--zp-fond)")};
  }
  .zp-spur .jetzt-linie {
    position: absolute; top: -6px; bottom: -6px; width: 2px; margin-left: -1px; border-radius: var(--hn-radius-pille);
    background: var(--hn-text); pointer-events: none;
  }
  .zp-tipp {
    position: absolute; top: calc(100% + 8px); z-index: 2; transform: translateX(-50%);
    padding: 5px 9px; border-radius: var(--hn-radius-feld); background: var(--hn-text); color: var(--hn-grund);
    box-shadow: var(--hn-schatten-schwebend); font-size: var(--hn-schrift-12); font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; pointer-events: none;
  }
  .zp-achse {
    position: relative; height: 14px; margin: 0 3px; font-size: var(--hn-schrift-11); color: var(--hn-gedaempft);
    font-variant-numeric: tabular-nums;
  }
  .zp-tipphinweis { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  /* Mit Maus zeigt schon das Überfahren Zeit und Wert; der Hinweis gilt dem Finger. */
  @media (hover: hover) { .zp-tipphinweis { display: none; } }
  .zp-achse span { position: absolute; transform: translateX(-50%); }
  .zp-achse span:first-child { transform: none; }
  .zp-achse span:last-child { transform: translateX(-100%); }
  .zp-feld { width: 10px; height: 10px; border-radius: var(--hn-radius-klein); background: var(--hn-akzent); }
  .zp-feld.leer { background: color-mix(in srgb, var(--hn-text) 16%, var(--zp-flaeche, var(--hn-karte))); }
  .zp-twert { font-weight: 600; text-align: right; }
  .zp-ohne-fenster {
    display: flex; justify-content: space-between; gap: 10px; padding: 9px 12px; border: 1px dashed var(--hn-linie);
    border-radius: var(--hn-radius-zeile); color: var(--hn-gedaempft); font-size: var(--hn-schrift-13);
  }
  .zp-benennen { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: var(--hn-radius-zeile); background: var(--zp-innen, var(--hn-flaeche)); }
  .zp-benennen .zp-bezeichnung-zeile { margin-bottom: 0; }
  .zp-benennen .zp-meldung { margin-top: 0; min-height: 0; }
  .zp-benennen .zp-meldung:empty { display: none; }
  .zp-zeileneditor {
    display: flex; flex-direction: column; gap: 8px; margin: 0 0 12px; padding: 12px;
    border-radius: var(--hn-radius-zeile); background: var(--zp-innen, var(--hn-flaeche));
  }
  .zp-ze-kopf { font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); text-wrap: pretty; }
  .zp-ze-punkte { display: flex; flex-direction: column; gap: 6px; }
  .zp-ze-punkt { display: grid; grid-template-columns: auto minmax(5.8em, 1fr) minmax(0, 6em) auto auto; gap: 6px; align-items: center; }
  .zp-ze-punkt > .zahl-feld { grid-column: span 2; background: var(--hn-karte); }
  .zp-ze-punkt .zahl-wert { flex: 1; min-width: 56px; }
  .zp-ze-ab { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .zp-ze-feld {
    min-width: 0; padding: 5px 8px; border-radius: var(--hn-radius-feld); font: inherit; font-size: var(--hn-schrift-13); font-weight: 600;
    color: inherit; background: var(--hn-karte); border: 1px solid var(--hn-linie);
  }
  .zp-ze-weg, .zp-ze-mehr {
    font: inherit; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); background: transparent; cursor: pointer;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-pille); padding: 3px 10px;
  }
  .zp-ze-weg { border: 0; font-size: var(--hn-schrift-14); }
  .zp-ze-mehr { align-self: flex-start; }
  .zp-ze-mehr:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .zp-ze-tage { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
  .zp-tagwahl {
    padding: 4px 0; border-radius: var(--hn-radius-pille); font: inherit; font-size: var(--hn-schrift-13); cursor: pointer; color: inherit;
    background: transparent; border: 1px solid var(--hn-linie);
  }
  .zp-tagwahl[aria-pressed="true"] {
    background: var(--hn-gewaehlt-hauch); border-color: var(--hn-gewaehlt-rand); color: var(--hn-text); font-weight: 600;
  }
  .zp-ze-vorschau .zp-rahmen { --zp-unter: var(--hn-karte); }
  .zp-ze-aktionen { display: flex; justify-content: flex-end; gap: 8px; }
  .zp-ze-loesen { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); text-wrap: pretty; }
  .zp-zeileneditor .zp-meldung { margin-top: 0; min-height: 0; }
  .zp-zeileneditor .zp-meldung:empty { display: none; }
  .zp-abschnitt { margin: 4px 0 10px; padding-top: 12px; border-top: 1px solid var(--hn-linie); font-size: var(--hn-schrift-13); font-weight: 600; }
  .zp-abschnitt + .zp-geltend { margin-top: 0; }
  .zp-leer { padding: 4px 0 10px; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .zp-warnung { font-size: var(--hn-schrift-13); margin-bottom: 2px; color: var(--hn-warnung); }
  .zp-karteleiste { display: flex; align-items: center; gap: 12px; }
  .zp-karteleiste:empty, .zp-karteleiste:has(> .rueckmeldung:only-child:empty) { display: none; }
  .zp-karteleiste > .rueckmeldung { margin: -6px 0 8px; font-size: var(--hn-schrift-12); }
  .zp-taste {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 12px; border-radius: var(--hn-radius-taste); font: inherit; font-size: var(--hn-schrift-13);
    font-weight: 600; cursor: pointer; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .zp-taste ha-icon { --mdc-icon-size: 18px; }
  .zp-taste:hover { background: var(--hn-linie); }
  .zp-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .zp-taste.betont { background: var(--hn-akzent-hauch); border-color: color-mix(in srgb, var(--hn-akzent) 40%, transparent); }

  .dialog.zp-dialog { max-width: 560px; }
  .zp-bezeichnung-zeile { display: flex; flex-direction: column; gap: 6px;
    margin-bottom: 12px; font-size: var(--hn-schrift-13); }
  .zp-bezeichnung { font: inherit; padding: 7px 10px; border-radius: var(--hn-radius-feld);
    border: 1px solid var(--hn-linie); background: var(--hn-flaeche); color: inherit; }
  .zp-editor { max-height: 58vh; overflow-y: auto; display: flex;
    flex-direction: column; gap: 12px; }
  /* Leseansicht: dieselben Blockkaesten wie im Editor, aber statt der
     Startpunkte die fertigen Spannen - so steht es auch im Bediengeraet. */
  .zp-uebersicht { max-height: 58vh; overflow-y: auto; display: flex;
    flex-direction: column; gap: 12px; }
  .zp-spannen { display: flex; flex-direction: column; gap: 7px; }
  .zp-spanne { display: flex; align-items: center; gap: 9px; font-size: var(--hn-schrift-14); }
  .zp-spanne i { width: 9px; height: 9px; border-radius: var(--hn-radius-klein); flex: none; }
  .zp-spannezeit { font-variant-numeric: tabular-nums; }
  .zp-spannewert { margin-left: auto; font-weight: 600; }
  .zp-spanne.jetzt { margin: 0 -6px; padding: 3px 6px; border-radius: var(--hn-radius-feld);
    background: var(--hn-akzent-hauch); }
  .zp-spanne.jetzt .zp-spannezeit { font-weight: 600; }
  .zp-jetzt { font-size: var(--hn-schrift-11); font-weight: 600; letter-spacing: 0.04em;
    text-transform: uppercase; color: var(--hn-akzent-schrift); }
  /* Ueber der Punktetabelle: was hier eingestellt wird, ist der Start einer
     Spanne, nicht die Spanne selbst. */
  .zp-punktekopf {
    font-size: var(--hn-schrift-11); font-weight: 600; opacity: 0.5; margin-bottom: 6px;
    text-transform: uppercase; letter-spacing: 0.04em;
  }
  .zp-block {
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); padding: 12px;
  }
  .zp-blockkopf {
    font-size: var(--hn-schrift-12); font-weight: 600; opacity: 0.6; margin-bottom: 8px;
  }
  .zp-tage { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
  .zp-tag {
    width: 36px; padding: 6px 0; border-radius: var(--hn-radius-feld); font: inherit; font-size: var(--hn-schrift-12);
    font-weight: 600; cursor: pointer; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .zp-tag[aria-pressed="true"] {
    background: var(--hn-gewaehlt-hauch); border-color: var(--hn-gewaehlt-rand); color: var(--hn-text);
  }
  .zp-punkte { display: flex; flex-direction: column; gap: 6px; }
  .zp-punkt { display: flex; align-items: center; gap: 8px; }
  .zp-punkt input, .zp-punkt select {
    padding: 6px 8px; border-radius: var(--hn-radius-feld); font: inherit; font-size: var(--hn-schrift-13);
    color: inherit; background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .zp-punkt > .zp-wert { width: 92px; }
  .zp-weg {
    display: inline-flex; align-items: center; justify-content: center;
    width: 32px; height: 32px; border-radius: var(--hn-radius-feld); font: inherit;
    cursor: pointer; color: inherit; background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .zp-weg ha-icon { --mdc-icon-size: 18px; }
  .zp-weg:hover { background: var(--hn-verwerfen); color: var(--hn-verwerfen-text); }
  .zp-blockleiste { display: flex; gap: 8px; margin-top: 10px; }
  .zp-meldung { font-size: var(--hn-schrift-13); margin-top: 10px; min-height: 18px; }
  .zp-meldung.fehler { color: var(--hn-fehler); }
`;
