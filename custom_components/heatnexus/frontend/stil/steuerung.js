/** Stil: Die Steuerung (teile/steuerung.js). Zusammengesetzt in `stil.js`. */

export const STEUERUNG = `
  /* --- Steuerung ------------------------------------------------------- */
  .regler { display: flex; align-items: center; gap: 12px; margin-top: 12px; }
  .regler button {
    width: 44px; height: 44px; flex: none; border-radius: var(--hn-radius-pille); font: inherit;
    font-size: var(--hn-zahl-20); font-weight: 400; cursor: pointer; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .regler button:hover { background: var(--hn-linie); }
  .regler button:disabled { opacity: var(--hn-gesperrt); cursor: default; background: var(--hn-flaeche); }
  .regler .sollwert { flex: 1; text-align: center; }
  .regler .sollwert .zahl { font-size: var(--hn-zahl-30); font-weight: 700; line-height: 1.1; }
  .regler .sollwert .beschriftung { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); }
  .betriebsart {
    font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-wert);
    margin-bottom: 4px; min-height: 16px;
  }
  .gross { display: flex; align-items: baseline; gap: 10px; }
  .gross .zahl { font-size: var(--hn-zahl-30); font-weight: 700; }
  .gross .beschriftung { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .trenner { height: 1px; background: var(--hn-flaeche); margin: 14px 0; }
  .laufzeit-abbruch {
    position: relative; margin-left: 4px; padding: 2px 8px; border-radius: var(--hn-radius-pille);
    font: inherit; font-size: var(--hn-schrift-11); font-weight: 700; cursor: pointer;
    color: var(--hn-verwerfen-text);
    background: var(--hn-verwerfen);
    border: 1px solid var(--hn-verwerfen-rand);
  }
  .laufzeit-abbruch::after { content: ""; position: absolute; inset: -4px 0; }
  .laufzeit-abbruch:hover { background: color-mix(in srgb, var(--hn-verwerfen-rand) 60%, transparent); }
  .laufzeit-abbruch:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .laufzeit {
    display: inline-flex; align-items: center; gap: 6px; margin-top: 10px;
    padding: 5px 10px; border-radius: var(--hn-radius-pille); font-size: var(--hn-schrift-12); font-weight: 600;
    background: var(--hn-warm-hauch); color: var(--hn-warm);
  }
  .betriebsart .puffer-laedt {
    margin-left: 8px; padding: 2px 9px; border-radius: var(--hn-radius-pille);
    font-size: var(--hn-schrift-12); font-weight: 600;
    color: color-mix(in srgb, var(--hn-warm) 70%, var(--hn-text));
    background: color-mix(in srgb, var(--hn-warm) 12%, transparent);
  }
  .betriebsart .puffer-laedt[hidden] { display: none; }
  .puffer-spur {
    position: relative; height: 8px; margin: 2px 0 4px; overflow: hidden;
    border-radius: var(--hn-radius-pille); background: var(--hn-flaeche);
  }
  .puffer-spur i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--hn-akzent); }
  .feld { margin-top: 12px; }
  /* Die Blässe sitzt auf dem Wort, nicht auf der Zeile: Ein durchsichtiger
     Kasten färbt auch das „?" darin blass, und das soll auffallen. */
  .feld > .beschriftung {
    display: flex; align-items: center; gap: 6px;
    font-size: var(--hn-schrift-11); margin-bottom: 6px;
  }
  .feld > .beschriftung > span { color: var(--hn-gedaempft); }
  .feld > .beschriftung .fragezeichen { width: 18px; height: 18px; font-size: var(--hn-schrift-11); }
`;
