/** Stil: Dialoge. Zusammengesetzt in `stil.js`. */

export const DIALOG = `
  /* --- Dialog ---------------------------------------------------------- */
  .schleier {
    position: fixed; inset: 0; z-index: 20;
    display: flex; align-items: center; justify-content: center;
    background: var(--hn-schleier); padding: 16px;
  }
  .dialog {
    background: var(--hn-karte);
    border: 1px solid var(--hn-linie);
    border-radius: var(--hn-radius-karte); padding: 22px 24px; max-width: 420px; width: 100%;
    box-shadow: var(--hn-schatten-schwebend);
  }
  .dialog-titel { margin: 0 0 10px; font-size: var(--hn-schrift-17); font-weight: 600;
    letter-spacing: 0; color: var(--hn-text); }
  /* pre-line: Die Erklärungen bringen Absätze und Aufzählungen mit; ohne das
     liefen sie zu einem einzigen Block zusammen. */
  .dialog-text { font-size: var(--hn-schrift-14); line-height: 1.5; opacity: 0.8; white-space: pre-line; }
  .dialog.erklaerung { max-width: 520px; }
  .dialog.erklaerung .dialog-text { max-height: 62vh; overflow-y: auto; overscroll-behavior: contain; }
  .dialog-zahl-zeile { display: flex; align-items: center; gap: 10px; margin-top: 18px; font-size: var(--hn-schrift-14); }
  .dialog-zahl { width: 96px; padding: 8px 10px; border-radius: var(--hn-radius-feld);
    border: 1px solid var(--hn-linie); background: var(--hn-flaeche);
    color: var(--hn-text); font-size: var(--hn-schrift-14); }
  .dialog-leiste { display: flex; gap: 10px; justify-content: flex-end; margin-top: 22px; }
  /* Ein Fenster ist höchstens so hoch wie der Bildschirm und scrollt in sich. Die Leiste mit
     Schließen und Übernehmen klebt unten; sie reicht über den Innenabstand bis an den Rand. */
  .dialog { max-height: calc(100vh - 32px); overflow-y: auto; overscroll-behavior: contain;
    max-height: calc(100dvh - var(--hn-rand-oben, 16px) - var(--hn-rand-unten, 16px)); }
  /* Am Handy bleiben Statusleiste und Home-Balken frei. */
  .schleier {
    --hn-rand-oben: max(16px, env(safe-area-inset-top, 0px));
    --hn-rand-unten: max(16px, env(safe-area-inset-bottom, 0px));
    padding-top: var(--hn-rand-oben); padding-bottom: var(--hn-rand-unten);
    /* Mittig über dem Panel, nicht über der Seitenleiste; am Handy setzt Home Assistant keine Breite. */
    padding-left: calc(16px + var(--ha-sidebar-width, 0px));
  }
  .dialog:not(.automatik-dialog) > .dialog-leiste, .dialog > .d-inhalt > .dialog-leiste {
    position: sticky; bottom: -22px; z-index: 1;
    margin: 8px -24px -22px; padding: 14px 24px 22px;
    background: var(--hn-karte);
  }
  /* Der Schatten sagt, dass darüber noch Inhalt liegt. */
  .dialog.scrollt:not(.automatik-dialog) > .dialog-leiste, .dialog.scrollt > .d-inhalt > .dialog-leiste { box-shadow: var(--hn-schatten-leiste); }
  .dialog-taste {
    padding: 9px 16px; border-radius: var(--hn-radius-taste); font: inherit; font-weight: 600;
    cursor: pointer; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .dialog-taste:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .dialog-taste:hover:where(:not(:disabled)) { background: var(--hn-linie); }
  .dialog-taste.verwerfen, .dialog-taste.betont { background: var(--hn-verwerfen); border-color: var(--hn-verwerfen-rand);
    color: var(--hn-verwerfen-text); }
  .dialog-taste.akzent {
    color: var(--hn-haupttaste-text); background: var(--hn-haupttaste);
    border-color: var(--hn-haupttaste-rand);
  }
  .dialog-taste[hidden] { display: none; }
  /* Vergleich vor dem Ändern: links der Begriff, rechts der Wert. */
  .dialog-vergleich {
    display: grid; grid-template-columns: auto 1fr; gap: 6px 16px; margin: 14px 0 0; padding: 10px 12px;
    border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); font-variant-numeric: tabular-nums;
  }
  .dialog-vergleich dt { color: var(--hn-gedaempft); }
  .dialog-vergleich dd { margin: 0; font-weight: 600; text-align: right; }
  /* Zählerstand nachtragen: eine Zeile Ist und neuer Stand; Unplausibles färbt Feld und Zeile in der Fehlerrolle. */
  .zn-feld { width: 132px; font-variant-numeric: tabular-nums; }
  .zn-ergebnis {
    margin-top: 12px; padding: 8px 12px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-flaeche); font-size: var(--hn-schrift-14); font-variant-numeric: tabular-nums;
  }
  :is(.zn-grund, .dialog-hinweis) { margin: 8px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-fehler-schrift); }
  :is(.zn-lage, .zn-endgueltig) { margin: 8px 0 0; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); }
  .zn-dialog.falsch .zn-ergebnis { background: var(--hn-fehler-hauch); color: var(--hn-fehler-schrift); }
  .zn-dialog.falsch .zn-feld { border-color: var(--hn-fehler); box-shadow: 0 0 0 1px var(--hn-fehler); }
`;
