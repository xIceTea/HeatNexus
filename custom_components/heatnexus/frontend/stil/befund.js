/** Stil: Auswertung als Kacheln, Fenster eines Kennwerts, Eingaben (teile/befund*.js). Zusammengesetzt in `stil.js`. */

import { gegenpol } from "./zeitprogramme.js";

export const BEFUND = `
  /* --- Auswertung: Kennwerte als Kacheln, Einzelheiten im Fenster --- */
  /* Bewertung in den Farben des Zustandspunkts: Grün am Ziel, Warnfarbe daneben, Blau zu kalt, Orange zu warm.
     Mengen stehen in --hn-menge; Rot bleibt Störungen vorbehalten. Jeder Ton hält 3:1 zur Karte. */
  :host {
    --bk-gut: var(--hn-spur-gut);
    --bk-hinweis: var(--hn-spur-hinweis);
    --bk-kalt: var(--hn-spur-kalt);
    --bk-warm: var(--hn-spur-warm);
  }
  .befund-karte .kartenkopf { flex-wrap: wrap; }
  .befund-karte.mit-seit .kartenkopf h2 { flex: none; }
  .befund-seit {
    flex: 1 1 0; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    color: var(--hn-gedaempft); font-size: var(--hn-schrift-13); font-weight: normal;
  }
  .befund-kopfzahl {
    display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;
    font-size: var(--hn-schrift-13); font-weight: 600; font-variant-numeric: tabular-nums;
  }
  /* Am Handy steht „Daten seit“ in einer eigenen Zeile unter dem Kopf. */
  @media (max-width: 700px) {
    .befund-karte.mit-seit .kartenkopf h2 { flex: 1; }
    .befund-seit { order: 9; flex-basis: 100%; }
  }
  /* Band mit den Hinweisen über den Gruppen, nach dem Muster der Reparaturen in Home Assistant. */
  .befund-band { display: grid; gap: 2px; margin: 0 0 16px; padding: 4px; border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); }
  .befund-band-liste, .befund-band-ausliste { display: grid; gap: 2px; }
  .befund-band-zeile { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .befund-band-sprung {
    flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px; padding: 8px 10px;
    border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); background: transparent; font: inherit; color: inherit; text-align: left; cursor: pointer;
  }
  .befund-band-sprung:hover { background: var(--hn-karte); }
  .befund-band-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .befund-band-titel { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; font-size: var(--hn-schrift-14); font-weight: 600; }
  .befund-band-angabe { font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); overflow-wrap: anywhere; }
  .befund-band-weg {
    flex: none; display: grid; place-items: center; width: 34px; height: 34px; padding: 0;
    border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); background: transparent; color: var(--hn-gedaempft); cursor: pointer;
  }
  .befund-band-weg:hover { background: var(--hn-karte); color: var(--hn-text); }
  .befund-band-weg ha-icon { --mdc-icon-size: 18px; }
  .befund-band-fuss { display: flex; flex-wrap: wrap; gap: 4px 12px; padding: 2px 6px 4px; }
  .befund-band-taste {
    display: inline-flex; align-items: center; gap: 4px; padding: 6px 4px; border: 0; background: none;
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 600; color: var(--hn-akzent-schrift); cursor: pointer;
  }
  .befund-band-taste.leise { color: var(--hn-gedaempft); font-weight: 500; }
  .befund-band-taste ha-icon { --mdc-icon-size: 16px; }
  .befund-band-zeile.aus { justify-content: space-between; gap: 10px; padding: 6px 6px 6px 28px; }
  .befund-band-zeile.aus .befund-band-name { font-size: var(--hn-schrift-14); }
  .befund-band-zeile.aus .befund-sprung { margin: 0; flex: none; }
  .angesprungen { animation: befund-aufleuchten 1.6s ease-out; scroll-margin-top: var(--hn-leiste, 0px); outline: none; }
  :is(.status-zeile, .regler, .zp-gruppe).angesprungen { border-radius: var(--hn-radius-feld); }
  @keyframes befund-aufleuchten {
    from { box-shadow: 0 0 0 3px var(--hn-akzent); }
    to { box-shadow: 0 0 0 3px transparent; }
  }
  @media (prefers-reduced-motion: reduce) {
    .angesprungen { animation: none; outline: 2px solid var(--hn-akzent); outline-offset: 1px; }
  }
  /* Karte „Zu tun“ in der Wartung: je Punkt eine Zeile, die Taste rechts, am Handy unter dem Text. */
  .zutun-liste { display: grid; gap: 8px; }
  .zutun-zeile { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 8px 12px; }
  .zutun-zeile { padding: 10px 12px; border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); }
  .zutun-zeile.dringend > .befund-punkt { background: var(--hn-fehler); }
  .zutun-zeile > .zp-taste { background: var(--hn-karte); }
  .zutun-zeile > .zp-taste:hover { background: var(--hn-linie); }
  @media (max-width: 700px) {
    .zutun-zeile > .zp-taste, .zutun-zeile > .ab-link { grid-column: 2; justify-self: start; }
  }
  .befund-punkt { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: var(--hn-radius-kreis); }
  /* Der Stand trägt einen Vorsatz: „hinweis“ allein ist die allgemeine Hinweisklasse mit eigenem Abstand. */
  .befund-punkt.st-unauffaellig { background: var(--bk-gut); }
  .befund-punkt.st-hinweis { background: var(--bk-hinweis); }
  .befund-punkt.st-sammelt, .befund-punkt.st-braucht_daten, .befund-punkt.st-offen { box-shadow: inset 0 0 0 1.5px var(--hn-gedaempft); }
  .befund-gruppenname {
    display: flex; flex-wrap: wrap; align-items: center; gap: 4px 6px; margin: 14px 0 6px;
    font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft);
  }
  .kartenkopf + .befund-gruppenname { margin-top: 0; }
  /* Die Gruppen der Auswertung stehen nebeneinander, sobald zwei Platz haben; am Handy untereinander. */
  .befund-gruppen { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); gap: 14px 28px; align-items: start; grid-auto-flow: dense; }
  .befund-karte.mit-seit { container-type: inline-size; }
  @container (min-width: 620px) { .befund-gruppe.weit { grid-column: span 2; } }
  .befund-gruppen + .befund-ohneliste { margin-top: 16px; }
  .befund-ohneliste > .befund-gruppen { padding-top: 12px; }
  .befund-gruppe { min-width: 0; }
  .befund-ganz { grid-column: 1 / -1; }
  .befund-gruppe > .befund-gruppenname, .befund-gruppe > .befund-verweis { margin-top: 0; }
  .befund-kacheln { display: grid; grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); gap: 8px; container-type: inline-size; }
  .befund-kacheln + .status-zeile { margin-top: 8px; }
  /* Eine breite Kachel belegt zwei Spalten, sobald zwei Platz haben; darunter bliebe sonst eine Spalte außerhalb. */
  @container (min-width: 284px) { .befund-kacheln > .breit { grid-column: span 2; } }
  /* Bei genau zwei Spalten geht eine einzelne letzte Kachel über beide. */
  @container (min-width: 284px) and (max-width: 429px) {
    .befund-kacheln:not(:has(> .breit)) > .kachel-rahmen:last-child:nth-child(odd) { grid-column: 1 / -1; }
  }
  .befund-kachel .befund-achse { display: block; margin: -2px 2px 0; }
  .befund-kachelhuelle { position: relative; display: flex; flex-direction: column; min-width: 0; }
  .befund-plus ha-icon { --mdc-icon-size: 16px; margin-right: 6px; }
  /* Beim Bearbeiten: Gruppenname im Rahmen wie ein Reiter; eine ausgeblendete Gruppe bleibt blass stehen. */
  .befund-gruppenkopf { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; margin-bottom: 8px; }
  .befund-gruppenrahmen {
    display: inline-flex; align-items: center; gap: 2px; padding: 3px; max-width: 100%;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: var(--hn-karte);
  }
  .befund-gruppenrahmen .befund-gruppenname { margin: 0; padding: 4px 4px 4px 9px; min-width: 0; }
  .befund-gruppenrahmen .trenner { width: 1px; height: 18px; margin: 0 3px; background: var(--hn-linie); }
  .befund-gruppenauge {
    display: inline-grid; place-items: center; width: 30px; height: 30px; padding: 0; flex: none;
    border: none; border-radius: calc(var(--hn-radius-zeile) - 3px); background: transparent; color: var(--hn-gedaempft); cursor: pointer;
  }
  .befund-gruppenauge:hover { background: var(--hn-flaeche); color: var(--hn-text); }
  .befund-gruppenauge ha-icon { --mdc-icon-size: 18px; }
  .befund-gruppe.versteckt .befund-gruppenrahmen { border-style: dashed; background: transparent; }
  .befund-gruppe.versteckt .befund-gruppenrahmen .befund-gruppenname { text-decoration: line-through; }
  .befund-gruppe.versteckt .befund-kacheln { opacity: 0.35; filter: grayscale(1); }
  @media (max-width: 700px) { .befund-gruppenauge { width: 36px; height: 36px; } }
  .befund-kachel {
    display: flex; flex-direction: column; gap: 6px; min-width: 0; padding: 10px 12px;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-zeile); background: transparent;
    font: inherit; color: inherit; text-align: left; cursor: pointer;
  }
  .befund-kachel:hover { background: var(--hn-flaeche); }
  .befund-kachelkopf {
    display: flex; align-items: flex-start; gap: 6px; min-height: 2.6em;
    font-size: var(--hn-schrift-12); line-height: 1.3; color: var(--hn-gedaempft);
  }
  .befund-kachelname { flex: 1; min-width: 0; hyphens: auto; overflow-wrap: anywhere; text-wrap: balance; }
  .befund-kachelkopf .befund-punkt { margin-top: 4px; }
  /* Namen mit Ort sind lang: Der Punkt nimmt nur der ersten Zeile Platz, die übrigen nutzen die ganze Breite. */
  .befund-kachelkopf.mit-ort { position: relative; }
  .befund-kachelkopf.mit-ort .befund-punkt { position: absolute; top: 0; right: 0; }
  .befund-kachelkopf.mit-ort .befund-kachelname::before { content: ""; float: right; width: 14px; height: 1.3em; }
  .befund-kachelzeile { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 6px; }
  .befund-kachelzahl { font-size: var(--hn-zahl-20); font-weight: 600; line-height: 1.15; font-variant-numeric: tabular-nums; }
  .befund-kachelstufe { font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); }
  .befund-kachel.leer:not(:has(.fortschritt)) { border-style: dashed; }
  .befund-kachelgrund { font-size: var(--hn-schrift-12); line-height: 1.35; color: var(--hn-gedaempft); }
  /* Ein Wert der Steuerung neben dem Vorrat: dieselbe Kachel, die Zahl eine Stufe kleiner. */
  .befund-kachelwert { font-size: var(--hn-schrift-14); font-weight: 600; line-height: 1.3; overflow-wrap: anywhere; }
  /* Kachelform der Übersicht: ruhige Fläche ohne Rand um Kachel und Fuß. Der Fuß ist eine Taste (.kachel-fuss)
     oder stellt mit − und + (.kachel-stell); beide sind mindestens 44 px hoch. */
  .kachel-rahmen {
    display: flex; flex-direction: column; min-width: 0; padding: 12px;
    border-radius: var(--hn-radius-karte); background: var(--hn-flaeche);
  }
  .befund-kachelhuelle > .kachel-rahmen { flex: 1; }
  .kachel-rahmen > .befund-kachel { flex: 1; padding: 0 2px; border: 0; border-radius: var(--hn-radius-feld); background: none; }
  .kachel-rahmen > .befund-kachel + * { margin-top: 10px; }
  .kachel-rahmen .befund-kachelkopf { font-size: var(--hn-schrift-14); }
  .kachel-rahmen .befund-kachelname { font-weight: 600; color: var(--hn-text); }
  .kachel-rahmen .befund-kachelkopf .befund-punkt { margin-top: 5px; }
  .kachel-rahmen .befund-kachelkopf.mit-ort .befund-punkt { margin-top: 0; top: 5px; }
  .befund-imblick .kachel-rahmen .befund-kachelkopf { min-height: 1.3em; }
  .kachel-rahmen .befund-kachelzahl { font-size: var(--hn-zahl-32); font-weight: 500; line-height: 1.1; letter-spacing: -0.02em; }
  .kachel-rahmen .befund-kachelzahl > small { font-size: var(--hn-schrift-14); letter-spacing: 0; }
  /* Ein Datum oder ein Wort statt einer Zahl passt in der großen Schrift nicht in die Kachel. */
  .kachel-rahmen .befund-kachelzahl.wort { font-size: var(--hn-zahl-20); font-weight: 600; line-height: 1.75; letter-spacing: 0; }
  .kachel-fuss, .kachel-stell {
    box-sizing: border-box; display: flex; align-items: center; width: 100%; min-height: 44px; padding: 0; border: 0;
    border-radius: var(--hn-radius-zeile); background: var(--hn-karte); font: inherit; font-size: var(--hn-schrift-13); font-weight: 600;
  }
  .kachel-fuss { justify-content: center; padding: 6px 10px; color: var(--hn-akzent-schrift); cursor: pointer; }
  .kachel-fuss:hover { background: color-mix(in srgb, var(--hn-text) 5%, var(--hn-karte)); }
  .kachel-fuss:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  /* Laufende Rückmeldung an der Taste: gesperrt, aber gut lesbar. */
  .kachel-fuss:is(.laeuft, .erfolg) { opacity: 1; color: var(--hn-gedaempft); }
  .kachel-fuss.erfolg { color: var(--hn-gut); }
  .kachel-stell { justify-content: space-between; color: var(--hn-text); }
  .kachel-stell.nur-lesend { justify-content: center; }
  .kachel-stell > span { min-width: 0; line-height: 1.15; text-align: center; font-variant-numeric: tabular-nums; }
  .kachel-stell small { display: block; font-size: var(--hn-schrift-11); font-weight: 500; color: var(--hn-gedaempft); }
  .kachel-stell button {
    flex: none; width: 44px; height: 44px; padding: 0; border: 0; border-radius: var(--hn-radius-zeile);
    background: none; color: inherit; font: inherit; font-size: var(--hn-zahl-20); font-weight: 400; cursor: pointer;
  }
  .kachel-stell button:hover { background: var(--hn-flaeche); }
  .kachel-stell button:disabled { opacity: var(--hn-gesperrt); cursor: default; }
  .befund-lagertasten { flex-wrap: wrap; gap: 8px; margin-top: 0; padding-top: 12px; }
  /* Sacktasten einer Wärmequelle: Buchen und Rücknahme als ein Paar, die Rücknahme leise. */
  .befund-saecke { display: flex; flex-wrap: wrap; gap: 8px; padding-top: 12px; }
  .befund-sack { display: inline-flex; min-width: 0; }
  .befund-sack > .zp-taste:first-child { border-top-right-radius: 0; border-bottom-right-radius: 0; }
  .zp-taste.befund-sackzurueck {
    padding: 7px 10px; border-left: 0; border-top-left-radius: 0; border-bottom-left-radius: 0; color: var(--hn-gedaempft);
  }
  .zp-taste.befund-sackzurueck:hover { color: var(--hn-text); }
  /* „Läuft von selbst“: eine Zeile ohne Rahmen unter den Kacheln, hoch genug für den Finger. */
  .befund-vonselbst {
    display: flex; flex-wrap: wrap; align-items: center; gap: 0 10px; width: 100%; min-height: 40px; margin-top: 4px; padding: 4px 2px;
    border: none; border-radius: var(--hn-radius-feld); background: transparent; font: inherit; font-size: var(--hn-schrift-12);
    color: var(--hn-gedaempft); text-align: left; cursor: pointer;
  }
  .befund-vonselbst > :last-child { margin-left: auto; font-variant-numeric: tabular-nums; }
  .befund-vonselbst:hover { color: var(--hn-text); }
  /* Die Spur der Kachel: flach und ohne Rahmen. */
  .zp-rahmen.befund-klein { --zp-flaeche: var(--hn-flaeche); display: block; margin-top: auto; }
  .zp-rahmen.befund-klein .zp-spur { height: 10px; }
  .zp-stueck.fehlt { background: repeating-linear-gradient(135deg, var(--zp-aus) 0 4px, transparent 4px 8px); }
  .befund-ohne { flex-wrap: wrap; justify-content: flex-start; align-items: center; gap: 4px 10px; text-wrap: pretty; }
  .befund-verweis { margin-top: 14px; }
  .kartenkopf + .befund-verweis { margin-top: 0; }

  /* Fenster eines Kennwerts: Zahl, Satz, Bild, höchstens eine Haupttaste, darunter Zeilen in Gruppen. Rahmen und
     Kopf teilt es mit .hilfe-fenster, am Handy steht es unten. */
  .dialog.befund-fenster { max-width: 520px; }
  @media (max-width: 600px) { .dialog.befund-fenster.hilfe-fenster { max-width: none; } }
  .dialog.befund-fenster:is(.breit, .imblick-auswahl) { max-width: clamp(640px, 55vw, 960px); }
  .befund-fenster .dialog-titel { font-size: var(--hn-zahl-20); }
  .befund-detail { display: flex; flex-direction: column; gap: 16px; }
  .befund-detail .befund-feld { margin: 0; padding: 0; background: none; }
  .befund-ort { margin-top: -10px; }
  .befund-detail .befund-wert { display: block; margin: 0; }
  .befund-detail .befund-wert .zahl { letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
  .befund-detail .befund-wert .zahl > small { font-size: var(--hn-zahl-20); letter-spacing: 0; }
  .befund-detail .befund-wert .zahl.wort { font-size: var(--hn-zahl-30); letter-spacing: 0; }
  .bf-satz { display: flex; align-items: baseline; gap: 8px; margin-top: 8px; }
  .bf-satz .befund-punkt { width: 10px; height: 10px; }
  .bf-haupt {
    width: 100%; min-height: 50px; padding: 8px 16px; border: 0; border-radius: var(--hn-radius-karte);
    background: var(--hn-flaeche); color: var(--hn-akzent-schrift); font: inherit; font-weight: 600; cursor: pointer;
  }
  .bf-haupt:hover { background: var(--hn-linie); }
  .bf-haupt:disabled { cursor: default; color: var(--hn-gedaempft); }
  .bf-haupt.erfolg { color: var(--hn-gut); }
  .bf-gruppe { padding: 0 14px; border-radius: var(--hn-radius-karte); background: var(--hn-flaeche); }
  .bf-gruppe > :not(:first-child) { border-top: 1px solid var(--hn-linie); }
  .bf-zeile {
    box-sizing: border-box; display: flex; align-items: center; gap: 10px; width: 100%; min-height: 50px; padding: 6px 0;
    border: 0; background: none; color: inherit; font: inherit; font-size: var(--hn-schrift-14); text-align: left; list-style: none;
  }
  .bf-zeile::-webkit-details-marker { display: none; }
  .bf-zeile:is(button, summary) { cursor: pointer; }
  .bf-zeile > span:first-child { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .bf-zeile > b { font-weight: 500; color: var(--hn-gedaempft); text-align: right; font-variant-numeric: tabular-nums; }
  .bf-zeile > ha-icon { flex: none; --mdc-icon-size: 20px; color: var(--hn-gedaempft); transition: transform var(--hn-dauer); }
  .bf-klappe[open] > .bf-zeile > ha-icon { transform: rotate(180deg); }
  .bf-innen { display: flex; flex-direction: column; gap: 10px; padding: 0 0 14px; }
  .bf-innen > * { margin-top: 0; }
  @media (prefers-reduced-motion: reduce) { .bf-zeile > ha-icon { transition: none; } }
  .befund-spur { display: flex; flex-direction: column; gap: 6px; }
  .befund-achse {
    position: relative; height: 14px; margin: 0 3px;
    font-size: var(--hn-schrift-11); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums;
  }
  .befund-achse span { position: absolute; white-space: nowrap; transform: translateX(-50%); }
  .befund-achse span.li { transform: none; }
  .befund-achse span.re { transform: translateX(-100%); }
  .befund-quelle { color: var(--hn-akzent-schrift); text-align: right; cursor: pointer; }

  /* Kachel „Auswertung“ im Reiter Automatik. */
  .automatik-wert.befund-kompakt { grid-column: 1 / -1; }
  .befund-kompakt-kopf { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; }
  .automatik-wert .befund-kompakt-kopf .titel {
    margin: 0; font-size: var(--hn-schrift-17); font-weight: 600; letter-spacing: 0.2px; color: var(--hn-text);
  }
  .befund-kompakt-kopf .befund-sprung { margin: 0 0 0 auto; }
  .befund-kompakt .befund-kacheln { margin-top: 12px; }
  .befund-leise { color: var(--hn-gedaempft); font-size: var(--hn-schrift-13); }
  .befund-wert { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin: 6px 0 4px; }
  .befund-wert .zahl { font-size: var(--hn-zahl-44); font-weight: 600; line-height: 1; color: var(--hn-text); }
  .befund-wert .neben { color: var(--hn-gedaempft); font-size: var(--hn-schrift-14); }
  .befund-feld { background: var(--hn-flaeche); border-radius: var(--hn-radius-zeile); padding: 10px 12px; margin-top: 10px; }
  .befund-feld svg { display: block; width: 100%; height: auto; overflow: visible; }
  .befund-feld svg text { fill: var(--hn-gedaempft); font-size: var(--hn-schrift-11); }
  .befund-feld .linie { fill: none; stroke: var(--hn-menge); stroke-width: 2.5; }
  .befund-feld .punkt { fill: var(--hn-gedaempft); }
  .befund-feld .punkt.an { fill: var(--bk-gut); }
  .befund-feld .punkt.menge { fill: var(--hn-menge); }
  .befund-feld circle.punkt:not(.an) { stroke: var(--hn-text); stroke-width: 2; fill: var(--hn-karte); }
  .befund-feld circle.punkt.kalt { stroke: var(--bk-kalt); fill: var(--bk-kalt); }
  .befund-feld circle.punkt.warm { stroke: var(--bk-warm); fill: var(--bk-warm); }
  .befund-feld .balken { fill: var(--hn-linie); }
  .befund-feld .balken.menge { fill: var(--hn-menge); }
  .befund-feld .marke { stroke: var(--hn-text); stroke-dasharray: 4 3; }
  .befund-feld .achse { stroke: var(--hn-linie); }
  .befund-feld .zone { fill: var(--bk-gut); opacity: 0.12; }
  .befund-raum { display: grid; grid-template-columns: minmax(80px, 30%) 1fr auto; gap: 10px; align-items: center; margin: 6px 0; font-size: var(--hn-schrift-14); }
  .befund-stapel { display: flex; height: 22px; border-radius: var(--hn-radius-pille); overflow: hidden; background: var(--hn-linie); color: var(--hn-dunkle-schrift); }
  /* Der Anteil steht im Stück, sobald er hineinpasst; schmalere nennt der Tipp. */
  .zp-rahmen.beschriftet .zp-spur { height: 26px; }
  .befund-stueck { container: anteil / inline-size; display: grid; place-items: center; overflow: hidden; }
  .befund-anteil { display: none; font-size: var(--hn-schrift-12); font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
  @container anteil (min-width: 38px) { .befund-anteil { display: block; } }
  .befund-stapel > .unter { color: ${gegenpol("var(--bk-kalt)")}; }
  .befund-stapel > .am { color: ${gegenpol("var(--bk-gut)")}; }
  .befund-stapel > .leicht { color: ${gegenpol("var(--bk-hinweis)")}; }
  .befund-stapel > .ueber { color: ${gegenpol("var(--bk-warm)")}; }
  .befund-stapel .unter, .befund-legende i.unter { background: var(--bk-kalt); }
  .befund-stapel .am, .befund-legende i.am { background: var(--bk-gut); }
  .befund-stapel .leicht, .befund-legende i.leicht { background: var(--bk-hinweis); }
  .befund-stapel .ueber, .befund-legende i.ueber { background: var(--bk-warm); }
  .befund-legende { display: flex; flex-wrap: wrap; gap: 4px 14px; color: var(--hn-gedaempft); font-size: var(--hn-schrift-12); margin-top: 8px; }
  .befund-legende i { display: inline-block; width: 10px; height: 10px; border-radius: var(--hn-radius-klein); margin-right: 5px; vertical-align: -1px; }
  .befund-vergleich { display: grid; grid-template-columns: minmax(50%, 1fr) auto; gap: 4px 16px; font-size: var(--hn-schrift-14); margin-top: 12px; }
  .befund-vergleich > span:nth-child(odd) { color: var(--hn-gedaempft); }
  .befund-vergleich > span:nth-child(even) { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
  .befund-vergleich .befund-leise { font-weight: normal; }
  .befund-erledigt { margin-top: 12px; }
  .befund-erledigt-liste { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 2px 12px; margin-top: 4px; font-size: var(--hn-schrift-14); }
  .befund-erledigt-zeile { display: contents; }
  .befund-erledigt-zeile > :last-child { justify-self: end; white-space: nowrap; font-variant-numeric: tabular-nums; }
  /* Fenster „Brennerläufe“: je Tag eine Kopfzeile, je Lauf Beginn, Balken, Dauer und Merkmale. */
  .befund-laufliste { display: flex; flex-direction: column; gap: 4px; }
  .befund-lauftag {
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; margin: 10px 0 2px;
    font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); font-variant-numeric: tabular-nums;
  }
  .befund-lauf {
    display: grid; grid-template-columns: minmax(44px, max-content) minmax(0, 1fr) minmax(76px, max-content); align-items: center; gap: 4px 10px;
    padding: 8px 10px; border-radius: var(--hn-radius-zeile); font-size: var(--hn-schrift-14); font-variant-numeric: tabular-nums;
  }
  .befund-lauf:nth-child(odd of .befund-lauf) { background: var(--hn-karte); }
  .befund-laufbahn { display: block; height: 8px; }
  .befund-laufbahn i { display: block; height: 100%; border-radius: var(--hn-radius-pille); background: var(--hn-menge); }
  .befund-laufbahn i.kurz { background: var(--bk-hinweis); }
  .befund-laufdauer { font-weight: 600; text-align: right; white-space: nowrap; }
  .befund-laufmerkmale { grid-column: 2 / -1; display: flex; flex-wrap: wrap; gap: 2px 12px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .befund-software { flex-basis: 100%; }
  /* Karte „An der Anlage geändert“: Uhrzeit, Name und Wechsel, darunter das Gerät; am Handy der Wechsel in eigener Zeile. */
  .befund-aenderung {
    display: grid; grid-template-columns: minmax(44px, max-content) minmax(0, 1fr) auto; gap: 2px 10px;
    padding: 8px 10px; border-radius: var(--hn-radius-zeile); font-size: var(--hn-schrift-14); font-variant-numeric: tabular-nums;
  }
  .befund-aenderung:nth-child(odd of .befund-aenderung) { background: var(--hn-flaeche); }
  .befund-aenderungsname { font-weight: 600; overflow-wrap: anywhere; }
  .befund-aenderungswert { text-align: right; }
  @media (max-width: 700px) { .befund-aenderungswert { grid-column: 2 / -1; text-align: left; } }
  .befund-lieferungen { margin-top: 12px; display: grid; gap: 4px; }
  .befund-lieferliste { display: grid; gap: 2px; font-size: var(--hn-schrift-14); }
  .befund-lieferzeile { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 2px 10px; padding: 4px 0; border-bottom: 1px solid var(--hn-linie); }
  .befund-liefertasten { display: inline-flex; gap: 6px; }
  .befund-felder .befund-text { min-width: 0; }
  .befund-aeltere { grid-column: 1 / -1; }
  .befund-aeltere > summary { cursor: pointer; color: var(--hn-gedaempft); font-size: var(--hn-schrift-13); padding: 4px 0; }
  .befund-sprung {
    align-self: flex-start; min-height: 24px; margin-top: 10px; padding: 6px 12px; border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-taste);
    background: none; color: var(--hn-akzent-schrift); font: inherit; font-size: var(--hn-schrift-13); font-weight: 600; cursor: pointer;
  }
  /* In einer Zeile und im Kopf der Meldungsliste schmaler. */
  :is(.befund-erledigt-zeile, .befund-liefertasten, .stoerspeicher-kopf) .befund-sprung { margin-top: 0; padding: 3px 10px; font-size: var(--hn-schrift-12); }
  .befund-feld .treffer { fill: transparent; }
  .befund-feld .stelle { fill: transparent; }
  .befund-feld .gewaehlt .treffer { fill: var(--hn-akzent); opacity: 0.14; }
  .befund-feld .gewaehlt .stelle { fill: var(--hn-akzent); }
  .befund-stapel span.gewaehlt { box-shadow: inset 0 0 0 2px var(--hn-text); }

  /* Der Strich in einer Spur: in Textfarbe, damit er auf hellem und dunklem Grund steht; die Blase darüber.
     Nichts daran bewegt sich von selbst; er springt mit dem Zeiger. Waagerechtes Ziehen rollt die Seite nicht. */
  .befund-strichflaeche { touch-action: pan-y; }
  .befund-strichflaeche[role="slider"] { cursor: crosshair; }
  .befund-strichflaeche[role="slider"] { border-radius: var(--hn-radius-klein); }
  .befund-bildflaeche, .befund-stapelflaeche { position: relative; display: block; }
  .befund-strich {
    position: absolute; width: 2px; margin-left: -1px; border-radius: var(--hn-radius-pille);
    background: var(--hn-text); pointer-events: none; visibility: hidden;
  }
  .befund-blase {
    position: absolute; z-index: 3; margin-bottom: 6px; transform: translateX(-50%);
    width: max-content; max-width: 220px; padding: 4px 8px; border-radius: var(--hn-radius-feld);
    background: var(--hn-text); color: var(--hn-grund); text-align: center; box-shadow: var(--hn-schatten-schwebend);
    font-size: var(--hn-schrift-12); font-weight: 600; line-height: 1.3; font-style: normal; font-variant-numeric: tabular-nums;
    pointer-events: none; visibility: hidden;
  }
  .mit-strich > .befund-strich, .mit-strich > .befund-blase { visibility: visible; }
  .befund-felder { display: grid; grid-template-columns: fit-content(50%) auto minmax(0, 1fr); align-items: center; gap: 12px 10px; margin-top: 18px; }
  .befund-felder .dialog-zahl-zeile { display: contents; }
  .befund-felder .dialog-zahl-zeile[hidden] { display: none; }
  .befund-felder .zahl-feld { grid-column: 2 / -1; }
  .befund-felder .zahl-feld + span { display: none; }
  .befund-felder .zahl-wert { flex: 1; justify-content: center; }
  .befund-felder .zahl-wert input { flex: none; width: 4ch; }
  /* Alle Felder gleich breit; der Liefertag passt hinein, ein Lieferant mit üblicher Länge auch. */
  .befund-felder .dialog-zahl { box-sizing: border-box; width: 150px; }
  .befund-felder .befund-datum { grid-column: 2 / 4; justify-self: start; }
  .befund-felder .befund-datum + span { display: none; }
  @media (max-width: 700px) {
    .befund-felder .dialog-zahl { width: 116px; }
    .befund-felder .befund-datum { padding: 8px 4px; font: inherit; font-size: var(--hn-schrift-13); }
  }
  .befund-felder .dialog-zahl:disabled { opacity: var(--hn-gesperrt); cursor: not-allowed; }
  /* Ein gesperrtes Feld nennt im Platzhalter den Grund und nimmt dafür die Spalte der Einheit dazu. */
  .befund-felder .dialog-zahl:disabled:not(.befund-datum) { grid-column: 2 / 4; width: 100%; text-overflow: ellipsis; }
  .befund-felder .dialog-zahl:disabled:not(.befund-datum) + span { display: none; }
  .befund-felder .dialog-zahl:disabled::placeholder { font-size: var(--hn-schrift-13); }
  /* Eingabefenster: Umschalter über die ganze Breite, Felder rechts, das Ergebnis als ruhige Zeile. */
  .befund-form .befund-felder { grid-template-columns: minmax(0, 1fr) auto auto; margin-top: 12px; }
  .befund-form .befund-felder .befund-datum, .befund-form .befund-felder .befund-text { grid-column: 2 / 4; justify-self: end; }
  .befund-form .befund-felder .befund-text + span { display: none; }
  .befund-form .dialog-zahl:not(.befund-text, select) { text-align: right; }
  .befund-form > .befund-umschalter { display: flex; margin: 0 0 12px; }
  .befund-modus > .befund-umschalter { display: flex; margin: 12px 0 0; }
  .befund-form .befund-umschalt { flex: 1; font-weight: 600; }
  .befund-mehr > summary {
    display: flex; align-items: center; gap: 6px; min-height: 44px; margin-top: 6px; list-style: none;
    font-size: var(--hn-schrift-14); color: var(--hn-gedaempft); cursor: pointer;
  }
  .befund-mehr > summary::-webkit-details-marker { display: none; }
  .befund-mehr[open] > summary .pfeil { transform: rotate(180deg); }
  .befund-mehr > .befund-felder { margin-top: 0; }
  .befund-danach {
    display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-top: 14px; padding: 10px 12px;
    border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); font-size: var(--hn-schrift-14);
  }
  .befund-danach > b { font-size: var(--hn-zahl-20); font-variant-numeric: tabular-nums; }
  /* Eine Angabe zur Frage, kein Ergebnis: so groß wie der Text daneben. */
  .befund-danach.angabe > b { font-size: var(--hn-schrift-14); font-weight: 600; }
  .befund-modus > .befund-warnlevel { margin-top: 12px; font-size: var(--hn-schrift-14); line-height: 1.45; }
  .befund-umschalter { display: inline-flex; margin-top: 16px; padding: 3px; gap: 3px; background: var(--hn-flaeche); border-radius: var(--hn-radius-zeile); }
  .befund-umschalt { font: inherit; font-size: var(--hn-schrift-13); color: var(--hn-gedaempft); background: none; border: 0; border-radius: calc(var(--hn-radius-zeile) - 3px); padding: 6px 16px; cursor: pointer; }
  .befund-umschalt.aktiv {
    color: var(--hn-text); background: var(--hn-gewaehlt-flaeche);
    box-shadow: inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben);
  }
  .befund-fehler { margin-top: 12px; color: var(--hn-fehler-schrift); }

  /* Karte „Strompreis“: Preis jetzt, je Stunde ein Balken, darunter Zeilen. Zwei Tage stehen nebeneinander, sobald Platz ist. */
  .kosten-karte { container-type: inline-size; }
  .kosten-teile { display: grid; gap: 20px 32px; }
  .kosten-teil { min-width: 0; }
  .kosten-teil > .befund-gruppenname { margin: 0 0 8px; }
  @container (min-width: 820px) { .kosten-teile:has(> :nth-child(2)) { grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr); } }
  .sp-inhalt { container-type: inline-size; display: grid; gap: 8px; }
  .sp-kopf { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; color: var(--hn-gedaempft); }
  .sp-kopf > b { font-size: var(--hn-zahl-30); line-height: 1.1; color: var(--hn-text); font-variant-numeric: tabular-nums; }
  .sp-marke { padding: 2px 10px; border-radius: var(--hn-radius-pille); background: var(--hn-flaeche); color: var(--hn-text); font-size: var(--hn-schrift-13); font-weight: 600; }
  .sp-umschalter { margin: 0 0 0 auto; }
  .sp-tage { display: grid; gap: 8px 20px; margin-top: 12px; }
  .sp-tagname { display: none; margin-bottom: 14px; font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); }
  .sp-tag.abgewaehlt { display: none; }
  @container (min-width: 640px) {
    .sp-tage.zwei { grid-template-columns: 1fr 1fr; }
    .sp-tag.abgewaehlt, .sp-tagname { display: block; }
    .sp-umschalter { display: none; }
  }
  .sp-flaeche { position: relative; display: flex; gap: 2px; height: 128px; border-bottom: 1px solid var(--hn-linie); }
  .sp-stunde { position: relative; flex: 1 1 0; min-width: 0; }
  .sp-stunde > i { position: absolute; left: 0; right: 0; border-radius: var(--hn-radius-klein); background: var(--hn-gedaempft); }
  .sp-stunde.vorbei > i { opacity: 0.4; }
  .sp-stunde > i.guenstig, .sp-legende i.guenstig { background: var(--bk-gut); }
  .sp-stunde > i.teuer, .sp-stunde > i.pellets, .sp-legende i.teuer, .sp-legende i.pellets { background: var(--bk-warm); }
  .sp-stunde > i.wp, .sp-legende i.wp { background: var(--bk-kalt); }
  .sp-stunde > i.sp-pfeil {
    left: 50%; right: auto; width: 0; height: 0; margin: 0 0 3px -5px; border: 5px solid transparent; border-bottom: 0;
    border-top: 7px solid var(--hn-text); border-radius: 0; background: none;
  }
  .sp-gleichstand { position: absolute; left: 0; right: 0; border-top: 2px dashed var(--hn-text); pointer-events: none; }
  .sp-achse { display: flex; gap: 2px; height: 18px; margin-top: 4px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); font-variant-numeric: tabular-nums; }
  .sp-achse > span { flex: 1 1 0; width: 0; white-space: nowrap; }
  .sp-legende { display: flex; flex-wrap: wrap; gap: 2px 14px; font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .sp-legende > span { display: inline-flex; align-items: center; gap: 6px; }
  .sp-legende i { width: 10px; height: 10px; border-radius: var(--hn-radius-klein); background: var(--hn-gedaempft); }
  .sp-legende i.sp-linie { width: 14px; height: 0; border-top: 2px dashed var(--hn-text); border-radius: 0; background: none; }
  .sp-hinweis {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; padding: 10px 12px;
    border-radius: var(--hn-radius-zeile); background: var(--hn-flaeche); font-size: var(--hn-schrift-14);
  }
  .sp-hinweis > span { flex: 1 1 220px; }
  .sp-hinweis > .zp-taste { background: var(--hn-karte); }
  .sp-zeile { display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 40px; border-top: 1px solid var(--hn-linie); font-size: var(--hn-schrift-14); }
  .sp-zeile + .sp-zeile { margin-top: -8px; }
  .hk-umschalter { display: flex; margin: 0 0 14px; }
  .hk-umschalter > .befund-umschalt { flex: 1; padding-inline: 8px; }
  .hk-schnitt { margin-left: auto; font-size: var(--hn-schrift-13); }
  .hk-liste { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 14px 28px; margin-top: 8px; }
  .hk-erzeuger { display: grid; gap: 6px; }
  .hk-zeile { display: flex; justify-content: space-between; gap: 12px; font-size: var(--hn-schrift-14); }
  .hk-zeile > b { font-variant-numeric: tabular-nums; }
  .hk-spur { height: 8px; border-radius: var(--hn-radius-pille); background: var(--hn-flaeche); overflow: hidden; }
  .hk-spur > i { display: block; height: 100%; border-radius: var(--hn-radius-pille); background: var(--bk-warm); }
  .hk-spur > i.wp { background: var(--bk-kalt); }
  .hk-erzeuger > small { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); }
  .sp-zeile > b { text-align: right; text-wrap: balance; font-variant-numeric: tabular-nums; }

  /* „Im Blick“ in der Anordnung: „+ Wert“ im Kopf, Pfeile und Entfernen im Rahmen jeder Kachel, die Auswahl als Liste. */
  .befund-plus {
    flex: none; display: inline-flex; align-items: center; height: 32px; padding: 0 12px;
    border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-pille); background: transparent; color: var(--hn-akzent-schrift);
    font: inherit; font-size: var(--hn-schrift-13); font-weight: 500; white-space: nowrap; cursor: pointer;
  }
  .befund-plus[hidden] { display: none; }
  .befund-plus:hover { background: var(--hn-flaeche); }
  .befund-imblick-eintrag { cursor: grab; }
  /* Im Rahmen trägt die Kachel keinen eigenen Rand; der Rahmen gehört zu ihr. */
  .befund-imblick-eintrag > .befund-kachel { flex: 1; min-width: 0; border-color: transparent; border-radius: calc(var(--hn-radius-zeile) - 3px); }
  .befund-kachel.plus {
    align-items: center; justify-content: center; gap: 8px; min-height: 92px; border-style: dashed;
    border-color: color-mix(in srgb, var(--hn-akzent) 45%, var(--hn-linie)); color: var(--hn-akzent-schrift); text-align: center;
  }
  .befund-kachel.plus:hover { background: color-mix(in srgb, var(--hn-akzent) 8%, transparent); }
  .befund-kachel.plus .plus-kreis {
    display: grid; place-items: center; width: 34px; height: 34px; border-radius: var(--hn-radius-kreis);
    background: var(--hn-akzent-hauch);
  }
  .befund-kachel.plus .plus-text { font-size: var(--hn-schrift-12); font-weight: 600; }
  .befund-imblick-eintrag.ziel-vor { box-shadow: -3px 0 0 0 var(--hn-akzent); }
  .befund-imblick-eintrag.ziel-nach { box-shadow: 3px 0 0 0 var(--hn-akzent); }
  .befund-weg {
    position: absolute; top: -8px; right: -8px; z-index: 1; display: grid; place-items: center;
    width: 24px; height: 24px; padding: 0; border: 0; border-radius: var(--hn-radius-kreis);
    background: var(--hn-text); color: var(--hn-grund); cursor: pointer;
  }
  .befund-weg ha-icon { --mdc-icon-size: 14px; }
  .imblick-liste { display: grid; gap: 2px; }
  .imblick-gruppe { margin: 12px 0 2px; font-size: var(--hn-schrift-12); font-weight: 600; color: var(--hn-gedaempft); }
  .imblick-zeile {
    display: grid; grid-template-columns: 22px minmax(min-content, 1fr) fit-content(55%); align-items: center; gap: 10px;
    padding: 8px 6px; border: 0; border-radius: var(--hn-radius-taste); background: transparent;
    font: inherit; color: inherit; text-align: left; cursor: pointer;
  }
  .imblick-zeile:hover { background: var(--hn-flaeche); }
  .imblick-haken {
    display: grid; place-items: center; width: 20px; height: 20px; box-sizing: border-box;
    border: 1.5px solid var(--hn-linie); border-radius: var(--hn-radius-kreis); color: transparent;
  }
  .imblick-haken ha-icon { --mdc-icon-size: 14px; }
  .imblick-zeile[aria-pressed="true"] .imblick-haken { background: var(--hn-akzent); border-color: var(--hn-akzent); color: var(--hn-grund); }
  .imblick-wert { font-weight: 600; font-variant-numeric: tabular-nums; text-align: right; overflow-wrap: anywhere; }
  .imblick-wert.befund-leise { font-weight: normal; }
  /* „Standard wiederherstellen“ links, Schließen rechts; am schmalen Handy untereinander. */
  .imblick-auswahl > .dialog-leiste { flex-wrap: wrap; }
  .wahl-standard { margin-right: auto; }
  .wahl-standard:disabled { opacity: var(--hn-gesperrt); cursor: default; pointer-events: none; }
`;
