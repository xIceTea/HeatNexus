/** Stil: Grundlage: verborgene Elemente, Farbsätze und das Wirtselement. Zusammengesetzt in `stil.js`. */

// Auf heller Karte (Leuchtdichte über 0,18) dunkelt ein Ton im linearen sRGB ab, auf dunkler bleibt er.
const HELL = "clamp(0, (0.2126 * r + 0.7152 * g + 0.0722 * b - 0.18) * 100000, 1)";
const linear = (kanal) => (kanal <= 0.04045 ? kanal / 12.92 : ((kanal + 0.055) / 1.055) ** 2.4);

const kanaeleVon = (hex) => [1, 3, 5].map((stelle) => linear(parseInt(hex.slice(stelle, stelle + 2), 16) / 255));

/** Zwei Töne für Balken und Punkte: `dunkel` auf dunkler Karte, `hell` auf heller. */
function jeKarte(dunkel, hell) {
  const ziel = kanaeleVon(hell);
  const ausdruck = (kanal, i) => `calc(${kanal.toFixed(4)} + (${(ziel[i] - kanal).toFixed(4)}) * ${HELL})`;
  return `color(from var(--hn-karte) srgb-linear ${kanaeleVon(dunkel).map(ausdruck).join(" ")})`;
}

/** Ein Ton, der auf heller Karte mit dem Faktor abdunkelt und so 4,5:1 hält. */
function aufKarte(hex, faktor) {
  const kanaele = kanaeleVon(hex);
  const ausdruck = (kanal) => `calc(${kanal.toFixed(4)} * (1 - ${(1 - faktor).toFixed(3)} * ${HELL}))`;
  return `color(from var(--hn-karte) srgb-linear ${kanaele.map(ausdruck).join(" ")})`;
}

export const GRUND = `
  /* Klassen mit eigenem display schlagen sonst die Browserregel für hidden. */
  [hidden] { display: none !important; }

  /* Farbsätze der Oberfläche.

     Die Vorgabe folgt Home Assistant; wählt jemand einen festen Satz, setzt
     die Oberfläche dieselben Variablen am Wirtselement neu. */
  :host {
    --hn-grund: var(--primary-background-color, #0e1419);
    --hn-karte: var(--card-background-color, #151d26);
    --hn-text: var(--primary-text-color, #e6edf3);
    --hn-gedaempft: color-mix(in srgb, var(--hn-text) 72%, transparent);
    /* Der Akzent mischt etwas Textfarbe zu: Im hellen Erscheinungsbild wird
       er dunkler, im dunklen heller; beide erreichen so 4,5:1 zum Grund. */
    --hn-akzent: color-mix(in srgb, var(--primary-color, #6fb2f5) 60%, var(--hn-text));
    --hn-akzent-text: var(--hn-grund);
    /* Rollen, die ein Farbsatz einzeln umfärben kann. Schrift im Akzent nimmt etwas Textfarbe dazu
       und hält so 4,5:1 auch auf einem Hauch Akzent (Chips, „?“, Linien). */
    --hn-akzent-schrift: color-mix(in srgb, var(--hn-akzent) 70%, var(--hn-text));
    /* Werte stehen in Textfarbe, Marken gedämpft; kein Farbsatz färbt sie um. */
    --hn-wert: var(--hn-text);
    --hn-marke: var(--hn-gedaempft);
    --hn-haupttaste: var(--hn-akzent);
    --hn-haupttaste-rand: var(--hn-akzent);
    --hn-haupttaste-text: var(--hn-akzent-text);
    /* Spuren und Balken für „wenig bis viel“; Grün und Gelb bleiben der Bewertung. */
    --hn-menge: var(--hn-akzent);
    --hn-verwerfen: rgba(229, 57, 53, 0.2);
    --hn-verwerfen-rand: rgba(229, 57, 53, 0.5);
    --hn-verwerfen-text: var(--hn-fehler-schrift);
    /* Schleier hinter Dialogen, Vertiefung unter Symbolen, Schatten am Rand einer rollenden Leiste. */
    --hn-schleier: rgba(0, 0, 0, 0.55);
    --hn-vertiefung: rgba(0, 0, 0, 0.18);
    --hn-rollschatten: rgba(0, 0, 0, 0.22);
    /* Dunkle Schrift auf hellen Spuren, solange der Browser keine relativen Farben kennt. */
    --hn-dunkle-schrift: rgba(10, 15, 20, 0.82);
    /* Marke im Schaubild unter dem Mauszeiger, wenn sie ein Fenster öffnet. */
    --hn-marke-grund-hover: rgba(10, 14, 19, 0.92);
    /* Farbrad der Taste für eine eigene Farbe; bunt in jedem Farbsatz. */
    --hn-farbrad: conic-gradient(#ef5350, #ffca28, #66bb6a, #29b6f6, #ab47bc, #ef5350);
    --hn-farbrad-symbol: #fff;
    --hn-linie: color-mix(in srgb, var(--hn-text) 14%, transparent);
    --hn-flaeche: color-mix(in srgb, var(--hn-text) 7%, transparent);
    --hn-ww: #5aa9e6;
    --hn-at: #4fd1b5;
    /* Zustände, Fehler und Warnung für Schrift; ohne relative Farben gilt die Schriftfarbe.
       Die Farbsätze setzen Grün und Gelb selbst, Orange und Blau folgen ihrer Karte. */
    --hn-sonne: ${aufKarte("#f5c451", 0.2)};
    --hn-gut: ${aufKarte("#7bd88f", 0.21)};
    --hn-warm: ${aufKarte("#ffab6f", 0.22)};
    --hn-info: ${aufKarte("#64b5f6", 0.27)};
    /* Bewertung in Balken und Punkten: Blau, Grün, Gelb und Orange liegen auch bei Rot-Grün-Schwäche auseinander. */
    --hn-spur-kalt: ${jeKarte("#4a94f0", "#1158b5")};
    --hn-spur-gut: ${jeKarte("#66cc80", "#208a58")};
    --hn-spur-hinweis: ${jeKarte("#ffd54f", "#b08200")};
    --hn-spur-warm: ${jeKarte("#f5803c", "#b23c0a")};
    --hn-fehler: ${aufKarte("#ff8a80", 0.28)};
    /* Fehler als Schrift auf rotem Hauch („Löschen“). */
    --hn-fehler-schrift: color-mix(in srgb, var(--hn-fehler) 70%, var(--hn-text));
    --hn-warnung: ${aufKarte("#ffd54f", 0.16)};
    /* Ein Hauch hinter Statusschrift; die Schrift hält darauf 4,5:1, auf der Karte und auf einer Fläche. */
    --hn-hauch-anteil: 12%;
    --hn-gut-hauch: color-mix(in srgb, var(--hn-gut) var(--hn-hauch-anteil), transparent);
    --hn-warnung-hauch: color-mix(in srgb, var(--hn-warnung) var(--hn-hauch-anteil), transparent);
    --hn-fehler-hauch: color-mix(in srgb, var(--hn-fehler) var(--hn-hauch-anteil), transparent);
    --hn-info-hauch: color-mix(in srgb, var(--hn-info) var(--hn-hauch-anteil), transparent);
    --hn-warm-hauch: color-mix(in srgb, var(--hn-warm) var(--hn-hauch-anteil), transparent);
    --hn-sonne-hauch: color-mix(in srgb, var(--hn-sonne) var(--hn-hauch-anteil), transparent);
    --hn-akzent-hauch: color-mix(in srgb, var(--hn-akzent) var(--hn-hauch-anteil), transparent);
    --hn-marke-hauch: color-mix(in srgb, var(--hn-marke) var(--hn-hauch-anteil), transparent);
    /* Außen und Warmwasser tragen auf ihrem Hauch nur den Punkt; die Schrift bleibt Text. */
    --hn-at-hauch: color-mix(in srgb, var(--hn-at) var(--hn-hauch-anteil), transparent);
    --hn-ww-hauch: color-mix(in srgb, var(--hn-ww) var(--hn-hauch-anteil), transparent);
    /* Gewählt: angehobene Fläche oder Hauch, immer mit Akzentrand, der 3:1 zur Umgebung hält. */
    --hn-gewaehlt-flaeche: var(--hn-karte);
    --hn-gewaehlt-rand: color-mix(in srgb, var(--hn-akzent) 90%, var(--hn-karte));
    --hn-gewaehlt-hauch: color-mix(in srgb, var(--hn-akzent) 18%, transparent);
    /* Was gerade gilt: Punkt im Akzent, Fläche mit einem Hauch Akzent. */
    --hn-gilt: var(--hn-akzent);
    --hn-gilt-flaeche: color-mix(in srgb, var(--hn-akzent) 14%, var(--hn-karte));
    --hn-aus: var(--hn-gedaempft);
    /* Grund der Skalen mit einem Ton: Grau, das sich von der Karte abhebt. */
    --hn-skala-ruhe: color-mix(in srgb, var(--hn-text) 17%, var(--hn-karte));
    --hn-glut: oklch(0.71 0.17 50);
    /* Blau bis Kupfer: Blau wird zur Mitte hin grau, Kupfer zum Ende hin kräftig. */
    --hn-kupfer0: oklch(0.58 0.09 248);
    --hn-kupfer1: oklch(0.66 0.025 250);
    --hn-kupfer2: oklch(0.72 0.08 62);
    --hn-kupfer3: oklch(0.63 0.17 44);
    /* Stufen der Zeitprogramme. Wärmeskala: kühles Grau-Blau über Sand und Orange zu Orange-Rot. */
    --hn-waerme0: oklch(0.91 0.03 240);
    --hn-waerme1: oklch(0.83 0.08 92);
    --hn-waerme2: oklch(0.75 0.12 76);
    --hn-waerme3: oklch(0.66 0.16 56);
    --hn-waerme4: oklch(0.56 0.19 38);
    /* Blau bis Rot in drei Tonfamilien: Blau von kräftig nach hell, Orange von hell nach kräftig, Rot von hell nach tief. */
    --hn-blau0: oklch(0.55 0.16 252);
    --hn-blau1: oklch(0.67 0.15 242);
    --hn-blau2: oklch(0.8 0.11 232);
    --hn-orange0: oklch(0.89 0.09 78);
    --hn-orange1: oklch(0.81 0.14 64);
    --hn-orange2: oklch(0.74 0.17 52);
    --hn-rot0: oklch(0.66 0.21 32);
    --hn-rot1: oklch(0.57 0.21 28);
    --hn-rot2: oklch(0.47 0.18 24);
    /* Tarife tragen feste Töne ohne Rangfolge; ihre Helligkeit hält hell wie dunkel 3:1 zu jeder Fläche. */
    --hn-tarif1: oklch(0.618 0.12 258);
    --hn-tarif2: oklch(0.62 0.11 80);
    --hn-tarif3: oklch(0.632 0.13 320);
    --hn-tarif4: oklch(0.608 0.09 205);
    --hn-tarif5: oklch(0.616 0.015 260);
    /* Neue Einstellung; der Rand hält den gelben Punkt auch auf heller Karte erkennbar. */
    --hn-neu: #ffc107;
    --hn-neu-rand: color-mix(in srgb, var(--hn-neu) 60%, var(--hn-dunkle-schrift));
    --hn-gesperrt: 0.38;
    /* Kleinste Tippfläche: 24 px für die Maus, 44 px für den Finger; sichtbar wird sie nicht. */
    --hn-tippziel: 24px;
    /* Eingabefeld, Zahlenfeld und Segment sind überall so hoch. */
    --hn-hoehe-feld: 44px;
    --hn-radius-karte: 16px;
    --hn-radius-zeile: 12px;
    --hn-radius-taste: 10px;
    --hn-radius-feld: 8px;
    --hn-radius-pille: 999px;
    --hn-radius-kreis: 50%;
    /* Marken bis etwa 14 px: Legendenfelder, kleine Stücke, Fokus um Text. */
    --hn-radius-klein: 4px;
    --hn-abstand-karte-y: 14px;
    --hn-abstand-karte-x: 16px;
    --hn-abstand-karte: var(--hn-abstand-karte-y) var(--hn-abstand-karte-x);
    /* Karte aus Tippzeilen; die Zeilen bringen ihre Höhe selbst mit. */
    --hn-abstand-tippkarte: 8px var(--hn-abstand-karte-x);
    /* Schriftstufen wachsen mit der Schriftgröße von Home Assistant. */
    --hn-schrift-11: calc(11px * var(--ha-font-size-scale, 1));
    --hn-schrift-12: calc(12px * var(--ha-font-size-scale, 1));
    --hn-schrift-13: calc(13px * var(--ha-font-size-scale, 1));
    --hn-schrift-14: calc(14px * var(--ha-font-size-scale, 1));
    --hn-schrift-17: calc(17px * var(--ha-font-size-scale, 1));
    --hn-zahl-20: calc(20px * var(--ha-font-size-scale, 1));
    --hn-zahl-30: calc(30px * var(--ha-font-size-scale, 1));
    --hn-zahl-32: calc(32px * var(--ha-font-size-scale, 1));
    --hn-zahl-44: calc(44px * var(--ha-font-size-scale, 1));
    /* Dauer einer Antwort auf Zeiger und Druck; Home Assistant kürzt sie bei reduzierter Bewegung. */
    --hn-dauer: var(--ha-animation-duration-fast, 150ms);
    /* Schatten von Home Assistant; der Rückfall gilt nur außerhalb davon. */
    --hn-schatten-angehoben: var(--ha-box-shadow-s, 0 1px 2px 0 rgba(0, 0, 0, 0.08), 0 1px 3px 0 rgba(0, 0, 0, 0.12));
    --hn-schatten-schwebend: var(--ha-box-shadow-l, 0 6px 12px -3px rgba(0, 0, 0, 0.12), 0 16px 32px -6px rgba(0, 0, 0, 0.2));
    /* Kante einer festen Leiste über blätterndem Inhalt; Umriss eines Symbols auf jeder Farbe. */
    --hn-schatten-leiste: 0 -10px 12px -10px rgba(0, 0, 0, 0.45);
    --hn-schatten-kontur: 0 0 1px rgba(0, 0, 0, 0.9);
  }

  :host {
    display: block;
    /* iOS-Safari hebt die Schrift langer Zeilen sonst eigenmächtig an. */
    -webkit-text-size-adjust: 100%;
    text-size-adjust: 100%;
    background: var(--hn-grund);
    color: var(--hn-text);
    min-height: 100%;
    box-sizing: border-box;
  }
  * { box-sizing: border-box; }
  @media (pointer: coarse) { :host { --hn-tippziel: 44px; } }
  @media (prefers-reduced-motion: reduce) { :host { --hn-dauer: 0ms; } }
`;
