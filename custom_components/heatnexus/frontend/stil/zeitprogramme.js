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
  /* Zahlfelder mit eigenen Tasten blenden die Pfeile des Browsers aus, auch das der Service- und Werksebene. */
  .zahl-feld input::-webkit-outer-spin-button,
  .zahl-feld input::-webkit-inner-spin-button,
  .eb-zahlfeld input::-webkit-outer-spin-button,
  .eb-zahlfeld input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
  .zahl-feld input[type="number"], .eb-zahlfeld input { -moz-appearance: textfield; appearance: textfield; }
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
  .zahl-taste:hover { background: var(--hn-linie); }
  .zahl-taste:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: -2px; }
  /* Am Telefon braucht ein Finger mehr Fläche als ein Mauszeiger. */
  @media (max-width: 700px) { .zahl-taste { width: 44px; height: 44px; } }

  /* Karte je Anlagenteil: ein Reiter je Programm, je Block eine Spur im Rahmen und darunter die Tabelle.
     Die Farbstufen stehen als Rollen in grund.js; jede Skala wird zur Wärme hin dunkler oder bleibt je Familie geordnet. */
  :host {
    --zp-aus: color-mix(in srgb, var(--hn-text) 8%, var(--hn-grund));
  }
  /* Symbol im Kreis wie eine Kachel von Home Assistant: grau in Ruhe, im Akzent, solange ein Programm läuft. */
  .zp-kartensymbol {
    --mdc-icon-size: 20px; flex: none; width: 34px; height: 34px; border-radius: var(--hn-radius-kreis);
    display: inline-flex; align-items: center; justify-content: center;
    background: var(--hn-flaeche); color: var(--hn-gedaempft);
  }
  .zp-karte.aktiv .zp-kartensymbol { background: color-mix(in srgb, var(--hn-akzent) 20%, transparent); color: var(--hn-akzent-schrift); }
  .zp-kopfbereich { display: contents; }
  .zp-karte.aktiv .zp-kopfbereich {
    display: block; margin: -14px -16px 12px; padding: 14px 16px 10px; border-radius: calc(var(--hn-radius-karte) - 1px) calc(var(--hn-radius-karte) - 1px) 0 0;
    background: color-mix(in srgb, var(--hn-akzent) 20%, var(--hn-karte)); border-bottom: 1px solid var(--hn-linie);
  }
  .zp-karte.aktiv .zp-kopfbereich .zp-status { margin-bottom: 0; }
  /* Auf dem getönten Kopf reicht die Markenfarbe nicht für 4,5:1. */
  .zp-karte.aktiv .zp-kopfbereich .fragezeichen { color: var(--hn-text); }
  .zp-status { display: flex; align-items: center; gap: 6px; margin: -6px 0 12px; font-size: var(--hn-schrift-13); color: var(--hn-text); }
  .kartenkopf:has(.zp-kartensymbol) + .zp-status { margin-left: 42px; }
  .zp-status b { font-weight: 600; color: var(--hn-text); }
  .zp-gruppe + .zp-gruppe { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--hn-linie); }
  .zp-programm { display: flex; flex-direction: column; gap: 10px; }
  .zp-lage { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); text-wrap: pretty; }
  .zp-programmname { font-weight: 600; color: var(--hn-text); }
  /* Nur für Vorleser; sichtbar steht der Punkt. */
  .zp-aktiv {
    position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
    color: var(--hn-text);
  }
  .zp-reiter {
    flex: 1; min-width: 0; display: flex; gap: 3px; padding: 3px; border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche);
  }
  .zp-reiter button {
    position: relative; flex: 1; min-width: 0; display: flex; align-items: center; justify-content: center; gap: 6px;
    padding: 7px 8px; border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); background: transparent; color: var(--hn-gedaempft);
    font: inherit; font-size: var(--hn-schrift-13); white-space: nowrap; cursor: pointer;
  }
  /* Überfahren zeigt einen leisen Rand in Schriftfarbe; der Rand des gewählten Programms bleibt im Akzent. */
  .zp-reiter button:hover { color: var(--hn-text); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--hn-text) 45%, transparent); }
  /* Der Rand im Akzent zeigt das gewählte Programm; das laufende behält Tönung und Punkt. */
  .zp-reiter button[aria-selected="true"] {
    background: var(--hn-gewaehlt-flaeche); color: var(--hn-text);
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  .zp-reiter button.leer, .zp-reiter button.leer[aria-selected="true"] { color: var(--hn-gedaempft); }
  /* Das laufende Programm: getönte Fläche und Punkt im Akzent; die Nummer in Schriftfarbe hält so 4,5 : 1. */
  .zp-reiter button.gilt { background: var(--hn-gilt-flaeche); }
  .zp-reiter button.gilt .zp-programmname, .zp-reiter button.gilt .zp-mininame { color: var(--hn-text); font-weight: 600; }
  .zp-punkt-gilt { flex: none; width: 7px; height: 7px; border-radius: var(--hn-radius-kreis); background: var(--hn-gilt); }
  .zp-reiter button:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  .zp-reiter .zp-programmname, .zp-reiter .zp-mininame { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  @media (max-width: 420px) {
    .zp-reiter button { flex: 1 1 auto; padding: 7px 5px; gap: 5px; }
  }
  .zp-zeilen { display: flex; flex-direction: column; }
  .zp-zeile { display: flex; flex-direction: column; gap: 6px; padding: 10px 6px; border-radius: var(--hn-radius-taste); }
  .zp-zeile[role="button"] { cursor: pointer; }
  .zp-zeile + .zp-zeile { border-top: 1px solid var(--hn-linie); }
  .zp-zeile[role="button"]:hover { background: color-mix(in srgb, var(--hn-flaeche) 60%, transparent); }
  .zp-zeile:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  .zp-tagname { font-size: var(--hn-schrift-13); font-weight: 600; white-space: nowrap; }
  /* Der Wert vom Vortag, der eine Zeile vom Rest ihres Blocks trennt; leise direkt unter dem Tag. */
  .zp-vortag { margin-top: -4px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .zp-rahmen {
    --zp-unter: var(--hn-grund);
    padding: 3px; border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--zp-unter);
  }
  .zp-spur { position: relative; display: flex; gap: 2px; height: 30px; }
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
  .zp-tabelle {
    display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; column-gap: 12px; row-gap: 4px;
    align-items: center; font-size: var(--hn-schrift-13); line-height: 1.35; font-variant-numeric: tabular-nums;
  }
  .zp-feld { width: 10px; height: 10px; border-radius: var(--hn-radius-klein); background: var(--hn-akzent); }
  .zp-feld.leer { background: transparent; }
  .zp-twert { font-weight: 600; text-align: right; }
  .zp-tzeit.rest, .zp-twert.rest { color: var(--hn-gedaempft); font-weight: 400; }
  .zp-ohne-fenster {
    display: flex; justify-content: space-between; gap: 10px; padding: 9px 12px; border: 1px dashed var(--hn-linie);
    border-radius: var(--hn-radius-zeile); color: var(--hn-gedaempft); font-size: var(--hn-schrift-13);
  }
  .zp-ohne-fenster b { color: var(--hn-text); font-weight: 600; }
  .zp-kopfzeile { display: flex; align-items: center; gap: 8px; }
  .zp-titel { flex: 1; min-width: 0; font-size: var(--hn-schrift-14); font-weight: 600; line-height: 1.3; color: var(--hn-text); }
  .zp-vorsatz { font-size: var(--hn-schrift-14); font-weight: 600; line-height: 1.3; color: var(--hn-text); }
  .zp-stift {
    flex: none; display: inline-flex; padding: 3px; border: 0; border-radius: var(--hn-radius-feld); background: transparent;
    color: var(--hn-gedaempft); cursor: pointer; --mdc-icon-size: 18px;
  }
  .zp-stift:hover { color: var(--hn-text); background: var(--hn-flaeche); }
  .zp-stift:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  .zp-benennen { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); }
  .zp-benennen .zp-bezeichnung-zeile { margin-bottom: 0; }
  .zp-benennen .zp-meldung { margin-top: 0; min-height: 0; }
  .zp-benennen .zp-meldung:empty { display: none; }
  .zp-zeile.offen { background: var(--hn-flaeche); border-radius: var(--hn-radius-feld) var(--hn-radius-feld) 0 0; }
  /* Der Editor hängt unter seiner Zeile und gehört sichtbar zu ihr. */
  .zp-zeileneditor {
    display: flex; flex-direction: column; gap: 8px; margin: 0 0 6px; padding: 10px 12px 12px;
    border-radius: 0 0 var(--hn-radius-zeile) var(--hn-radius-zeile); background: var(--hn-flaeche);
  }
  .zp-ze-kopf { font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); text-wrap: pretty; }
  .zp-ze-punkte { display: flex; flex-direction: column; gap: 6px; }
  .zp-ze-punkt { display: grid; grid-template-columns: auto minmax(0, 7em) minmax(0, 6em) auto auto; gap: 6px 8px; align-items: center; }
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
  .zp-tagwahl:focus-visible, .zp-ze-feld:focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  .zp-ze-vorschau .zp-rahmen { --zp-unter: var(--hn-karte); }
  .zp-ze-aktionen { display: flex; justify-content: flex-end; gap: 8px; }
  .zp-ze-loesen { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); text-wrap: pretty; }
  .zp-zeileneditor .zp-meldung { margin-top: 0; min-height: 0; }
  .zp-zeileneditor .zp-meldung:empty { display: none; }
  .zp-abschnitt { margin-top: 4px; font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); }
  .zp-leer { font-size: var(--hn-schrift-12); font-style: italic; }
  .zp-zustand { font-size: var(--hn-schrift-13); opacity: 0.75; margin-bottom: 2px; }
  .zp-warnung { font-size: var(--hn-schrift-13); margin-bottom: 2px; color: var(--hn-warnung); }
  .zp-fuss {
    margin-top: auto; padding-top: 12px; font-size: var(--hn-schrift-12); opacity: 0.6;
    display: flex; flex-direction: column; gap: 3px;
  }
  .zp-gruppe:last-of-type { margin-bottom: 4px; }
  /* margin-top:auto haelt die Leiste am unteren Rand. Die Karten einer Zeile
     sind gleich hoch (.raster steht auf align-items:stretch), und ohne das
     stand die Taste bei einem kurzen Programm irgendwo in der Mitte, weil
     darunter nur Leerraum kam. Links bleibt sie durch flex-start. */
  .zp-karteleiste {
    display: flex; align-items: center; justify-content: flex-start;
    gap: 12px; margin-top: auto; padding-top: 14px;
  }
  .zp-karteleiste.oben { margin-top: 0; padding-top: 0; }
  .zp-karteleiste:empty { display: none; }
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
  /* „Aktivieren“ ist die eine Handlung der Karte und steht deshalb als Haupttaste da. */
  .zp-taste.zp-aktivieren {
    background: var(--hn-haupttaste); border-color: var(--hn-haupttaste-rand); color: var(--hn-haupttaste-text);
  }
  .zp-taste.zp-aktivieren:hover { filter: brightness(1.08); }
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
  .zp-punkt .zp-wert { width: 92px; }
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
