/** Stil: Kopfleiste mit Menütaste, Marke, Anlagenwahl und Reitern. Zusammengesetzt in `stil.js`. */

import { VERLAUF_HEAT, VERLAUF_NEXUS } from "../zeichen.js";

export const KOPFLEISTE = `
  /* --- Kopfleiste: Menütaste, Marke, Anlagenwahl, Reiter --------------- */
  /* Kopfleiste und Reiter bleiben beim Blättern stehen; nur die Karten
     darunter laufen durch. Beide stecken dafür in einem gemeinsamen Kasten:
     Zwei getrennt klebende Elemente würden übereinander rutschen, weil jedes
     für sich am oberen Rand hängen bliebe.

     Der Hintergrund ist Pflicht – ohne ihn scheinen die Karten durch die
     Leiste hindurch. Der Farbwert ist derselbe wie am Wirtselement, damit die
     Leiste im hellen wie im dunklen Erscheinungsbild nicht auffällt. */
  /* Quer gehört der Finger dem Reiterwechsel; sonst blättert der Browser in seinem Verlauf zurück. */
  .wischbar { touch-action: pan-y pinch-zoom; }
  .leiste {
    position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5;
    background: var(--hn-grund);
    border-bottom: 1px solid var(--hn-flaeche);
    /* Am iPhone klebt die Leiste unter der Statusleiste; der Schatten deckt den Streifen darüber. */
    box-shadow: 0 calc(-1 * env(safe-area-inset-top, 0px)) 0 0 var(--hn-grund);
  }
  .kopfleiste {
    display: flex; align-items: center; gap: 12px;
    padding: 12px 16px 0;
    flex-wrap: wrap;
  }
  /* Runde Tasten ohne Rahmen wie in den Ansichten von Home Assistant. */
  .menue-taste {
    display: inline-flex;
    align-items: center; justify-content: center;
    width: 44px; height: 44px; flex: none;
    border-radius: var(--hn-radius-kreis); cursor: pointer;
    background: none; border: none; padding: 0;
    color: inherit;
  }
  .menue-taste:hover { background: var(--hn-flaeche); }
  .menue-taste ha-icon { --mdc-icon-size: 24px; }
  .seitenleiste-taste { margin: 0 -8px 0 -6px; }
  .zeichen-taste { margin: 0 -4px 0 -7px; }
  .markenblock { display: flex; align-items: center; gap: 10px; }
  .markenblock .zeichen { width: 30px; height: 30px; flex: none; }
  .markenblock.kurz { gap: 8px; }
  .markenblock.kurz .zeichen { width: 26px; height: 26px; }
  .zeichen .knoten { fill: var(--hn-grund); }
  .wortmarke .marke { font-size: var(--hn-schrift-17); font-weight: 500; line-height: 1.15; }
  .wortmarke .unterzeile { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .wortmarke.farbig .marke { font-size: var(--hn-schrift-17); font-weight: 700; letter-spacing: -0.4px; line-height: 1.15; }
  .wortmarke.farbig .heat, .wortmarke.farbig .nexus {
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }
  .wortmarke.farbig .heat { background-image: ${VERLAUF_HEAT}; }
  .wortmarke.farbig .nexus { background-image: ${VERLAUF_NEXUS}; }
  /* Werkzeuge der Kopfzeile: ein Knopf, darunter die Liste. */
  /* Ganz nach rechts, auch wenn die Kopfzeile umbricht: Sonst klebt der
     Knopf an der letzten Anlagentaste statt am Rand. */
  .werkzeuge { position: relative; flex: none; margin-left: auto; }
  .werkzeugliste {
    position: absolute; right: 0; top: calc(100% + 6px); z-index: 20;
    min-width: 220px; padding: 6px; border-radius: var(--hn-radius-zeile);
    background: var(--hn-karte);
    border: 1px solid var(--hn-linie);
    box-shadow: var(--hn-schatten-schwebend);
  }
  .werkzeugliste[hidden] { display: none; }
  .werkzeugliste button {
    display: flex; align-items: center; gap: 10px; width: 100%;
    padding: 9px 10px; border-radius: calc(var(--hn-radius-zeile) - 3px); cursor: pointer;
    background: none; border: none; color: inherit; text-align: left;
    font: inherit; font-size: var(--hn-schrift-14); font-weight: 600;
  }
  .werkzeugliste button:hover { background: var(--hn-flaeche); }
  .werkzeugliste ha-icon { --mdc-icon-size: 20px; }
  .kopfleiste .abstand { flex: 1; }
  .aussen {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 12px; border-radius: var(--hn-radius-pille); font-size: var(--hn-schrift-14); font-weight: 600;
    background: var(--hn-flaeche);
  }
  .aussen ha-icon { --mdc-icon-size: 18px; }
  .waehler { display: flex; gap: 6px; flex-wrap: wrap; }
  .waehler button {
    padding: 8px 14px; border-radius: var(--hn-radius-pille); font: inherit; font-size: var(--hn-schrift-13);
    font-weight: 600; cursor: pointer; color: inherit;
    background: var(--hn-flaeche);
    border: 1px solid var(--hn-linie);
  }
  .waehler button:hover { background: var(--hn-linie); }
  .waehler button[aria-selected="true"] {
    background: var(--hn-gewaehlt-hauch); border-color: var(--hn-gewaehlt-rand); color: var(--hn-text);
  }
  /* Am Telefon steht die Anlagenwahl in eigenen Zeilen; das Menü bleibt oben neben der Marke. */
  @media (max-width: 700px) {
    .kopfleiste > .waehler { order: 1; flex-basis: 100%; }
  }
  .reiter { display: flex; gap: 4px; padding: 12px 16px 0; overflow-x: auto; }
  /* Am Handy rollt die Leiste; ein Schatten am Rand zeigt, dass dort noch Reiter folgen.
     Die Deckflächen rollen mit und verbergen den Schatten an dem Ende, das schon erreicht ist. */
  @media (max-width: 700px) {
    .reiter {
      background:
        linear-gradient(to right, var(--hn-grund) 40%, transparent) left / 28px 100% no-repeat local,
        linear-gradient(to left, var(--hn-grund) 40%, transparent) right / 28px 100% no-repeat local,
        radial-gradient(farthest-side at 0 50%, var(--hn-rollschatten), transparent) left / 14px 100% no-repeat scroll,
        radial-gradient(farthest-side at 100% 50%, var(--hn-rollschatten), transparent) right / 14px 100% no-repeat scroll;
    }
  }
  .reiter button {
    display: inline-flex; align-items: center; gap: 8px; white-space: nowrap;
    padding: 10px 16px; border: none; border-bottom: 2px solid transparent;
    background: none; font: inherit; font-size: var(--hn-schrift-14);
    font-weight: 600; cursor: pointer; color: var(--hn-gedaempft);
  }
  .reiter button:hover { color: var(--hn-text); }
  /* Die rollende Leiste schnitte einen Ring außerhalb des Reiters unten ab. */
  .reiter button:focus-visible { outline-offset: -2px; }
  .reiter button[aria-selected="true"] {
    color: var(--hn-akzent-schrift); border-bottom-color: var(--hn-akzent);
  }
  .reiter button.punkt { position: relative; }
  .reiter button.punkt::after {
    content: ""; position: absolute; top: 6px; right: 6px; width: 8px; height: 8px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-akzent); box-shadow: 0 0 0 2px var(--hn-grund);
  }
  .reiter button.versteckt { text-decoration: line-through; color: var(--hn-gedaempft); }
  /* Beim Bearbeiten: Name, Pfeile und Auge eines Reiters in einem Rahmen, wie am Griff der Karten. */
  .reiter.bearbeiten { gap: 8px; padding-bottom: 12px; }
  .reiter .rahmen {
    display: inline-flex; align-items: center; gap: 2px; flex: none; padding: 3px;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--hn-karte);
  }
  .reiter .rahmen button[role="tab"] { padding: 5px 8px 5px 10px; border-bottom: none; }
  .reiter .rahmen .reiter-griff {
    display: inline-grid; place-items: center; width: 30px; height: 30px; padding: 0;
    border: none; border-radius: calc(var(--hn-radius-zeile) - 3px); color: var(--hn-gedaempft);
  }
  .reiter .rahmen .reiter-griff:hover { background: var(--hn-flaeche); color: var(--hn-text); }
  .reiter .rahmen .reiter-griff:disabled { opacity: var(--hn-gesperrt); cursor: default; background: none; }
  .reiter .rahmen .reiter-griff ha-icon { --mdc-icon-size: 18px; }
  .reiter .rahmen .trenner { width: 1px; height: 18px; margin: 0 3px; background: var(--hn-linie); }
  .reiter .rahmen.an { border-color: color-mix(in srgb, var(--hn-akzent) 60%, transparent); }
  .reiter .rahmen.versteckt { border-style: dashed; background: transparent; }
  .reiter .rahmen.versteckt button[role="tab"] { opacity: 0.65; }
  @media (max-width: 700px) {
    .reiter .rahmen .reiter-griff { width: 36px; height: 36px; }
  }
  .anlagen-trenner {
    display: flex; align-items: center; gap: 12px;
    margin: 8px 16px 0; padding-top: 16px;
    font-size: var(--hn-schrift-14); font-weight: 700; letter-spacing: 0.3px;
    border-top: 1px solid var(--hn-linie);
  }
  .anlagen-trenner:first-of-type { border-top: none; padding-top: 4px; }
`;
