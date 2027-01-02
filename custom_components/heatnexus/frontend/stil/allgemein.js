/** Stil: Klickbare Elemente, Hinweise, YAML-Feld und Bewertungsfarben. Zusammengesetzt in `stil.js`. */

export const ALLGEMEIN = `
  .klickbar { cursor: pointer; }
  /* Nur die Farbe, nicht die ganze Kurzschreibweise: Sonst verlöre das
     Glutbett beim Überfahren seinen Verlauf. */
  .klickbar:hover { background-color: var(--hn-flaeche); }
  /* Die Marken des Schaubilds bringen ihre eigene Fläche mit; die helle
     Zeilenfarbe darüber ließ sie durchsichtig wirken. Die Sperre gilt für
     alle Marken, nicht je Bauteil – die Werteliste hängt daneben, nicht darin. */
  .schaubild .klickbar:hover { background-color: transparent; }
  /* Die Pumpe behält ihre Scheibe und tritt nur etwas hervor. Farbe und Rand
     bleiben dem Zustand überlassen, sonst sähe eine laufende Pumpe beim
     Überfahren wie eine stehende aus. */
  .schaubild .pumpe.klickbar:hover { background-color: color-mix(in srgb, var(--hn-text) 7%, var(--hn-karte)); }
  .status-zeile.klickbar:hover { background: var(--hn-flaeche); border-radius: var(--hn-radius-feld); }
  /* Ein Ring für jedes Bedienelement mit der Tastatur; Ausnahmen setzen nur einen anderen Abstand. */
  :focus-visible { outline: 2px solid var(--hn-akzent); outline-offset: 2px; }
  /* Was den Fokus bekommt, hält unter der klebenden Leiste; in der Leiste selbst gilt das nicht. */
  :is(button, select, input, summary, [tabindex="0"]) { scroll-margin-top: var(--hn-leiste, 0px); }
  .leiste { --hn-leiste: 0px; }
  /* Gleich breite Ziffern: Ein Wert, der sich bei jedem Abruf ändert, bleibt stehen. */
  .status-zeile .wert, .zeile .wert, .erzeuger-werte, .gross .zahl, .regler .zahl, .befund-wert .zahl { font-variant-numeric: tabular-nums; }
  /* Ein fehlender Wert tritt zurück, auch als große Zahl und in der Farbe der Sonne. */
  :is(.status-zeile, .zeile, .gross, .regler, .automatik-wert) .ohne-wert.ohne-wert { color: var(--hn-gedaempft); font-weight: 400; }
  .hinweis { color: var(--hn-gedaempft); font-size: var(--hn-schrift-14); padding: 6px 0; }
  .yaml-feld {
    width: 100%; min-height: 46vh; resize: vertical;
    margin: 10px 0; padding: 10px; border-radius: var(--hn-radius-feld);
    background: var(--hn-flaeche); color: inherit;
    border: 1px solid var(--hn-linie);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: var(--hn-schrift-12); line-height: 1.45; white-space: pre;
  }
  .gut { color: var(--hn-gut); }
  .schlecht { color: var(--hn-fehler); }
  .warnung { color: var(--hn-warnung); }
  .info-farbe { color: var(--hn-info); }
  .mitte { text-align: center; padding: 18px 0; }
  .mitte ha-icon { --mdc-icon-size: 46px; opacity: 0.8; }
  .bridge-link { display: inline-block; margin-top: 12px; padding: 6px 4px; font-size: var(--hn-schrift-14); }
  .bridge-link[hidden] { display: none; }
  .mitte .haupt { font-size: var(--hn-schrift-17); font-weight: 600; margin-top: 10px; }
  .mitte .neben { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); margin-top: 4px; white-space: pre-line; }
`;
