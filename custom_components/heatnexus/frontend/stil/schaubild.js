/** Stil: Das Anlagenschaubild und seine Bewegung (teile/schaubild.js). Zusammengesetzt in `stil.js`. */

export const SCHAUBILD = `
  /* --- Schaubild ------------------------------------------------------- */
  /* Die Isolation macht die Huelle zum Stapelkontext. Ohne sie wuerde
     die Farbflaeche des Speichers mit ihrem negativen z-index nicht nur
     hinter das Bild rutschen, sondern hinter die ganze Karte - und waere
     verschwunden. */
  /* Die Hülle ist der Bezug für Behälterbreiten. Die Oberfläche setzt darauf
     eine Einheit der Zeichnung, in Kartenbreite ausgedrückt; alles Aufgesetzte
     rechnet damit und wächst mit dem Bild statt in Bildpunkten zu verharren. */
  .schaubild {
    width: 100%; position: relative; isolation: isolate;
    container-type: inline-size;
    --hn-einheit: 0.1cqw;
    /* Pumpenmarke und Leitung teilen sich eine Begrenzung, damit ihr
       Größenverhältnis in jeder Breite dasselbe bleibt. Ohne sie steht die
       Marke auf schmalen Anzeigen als Klecks auf einem Haarstrich. */
    --hn-markengroesse: clamp(min(16px, calc(var(--hn-einheit) * 34)), calc(var(--hn-einheit) * 28), 40px);
    --hn-strang: clamp(min(3.43px, calc(var(--hn-einheit) * 7.3)), calc(var(--hn-einheit) * 6), 8.57px);
    /* Farbe der Wärmeübergabe. Dieselbe, in der die Vorlaufbänder strömen.
       Ein Laufrad sind drei Schaufeln um eine Nabe; in Signalgelb liest sich
       diese Form als Warnzeichen für Strahlung. */
    --hn-uebergabe: #ffd9c2;
    /* Schriftmaß der Marken. Die Karte stellt es ein; die Zeichnung selbst
       bleibt davon unberührt. */
    --hn-schrift: 1;
  }
  /* Strang in Reihen: Jede Reihe zeigt durch ein Fenster ihren Ausschnitt derselben Zeichnung.
     Geschnitten wird nur die Zeichnung. Namen und Zahlen liegen in einer eigenen Ebene darüber
     und dürfen über die Kante ragen. Die Ebene ist so breit wie die ganze Zeichnung; der Rahmen
     reicht deshalb bis an den Kartenrand und endet dort. */
  .schaubild-strang {
    display: flex; flex-direction: column; align-items: center; gap: 6px;
    margin-inline: -16px; padding-inline: 16px; overflow-x: clip;
  }
  .schaubild-strang > .schaubild { align-self: stretch; }
  .strang-reihe { position: relative; flex: none; }
  .strang-ausschnitt { position: absolute; top: 0; left: 0; right: 0; overflow: hidden; }
  .strang-ausschnitt > .schaubild, .strang-reihe > .schaubild { position: absolute; top: 0; }
  .strang-schrift { pointer-events: none; }
  .strang-schrift .marke-wert { pointer-events: auto; }
  .schaubild img { width: 100%; display: block; border-radius: var(--hn-radius-zeile); }

  /* --- Bewegung im Schaubild ------------------------------------------- */
  /* Das Bild selbst ist eine Daten-URL in einem <img> und kennt keine
     Zustände aus Home Assistant. Bewegung entsteht deshalb als eigene Ebene
     darüber, genau wie schon bei den Pumpen.

     Bewegt wird ausschließlich die Hintergrundposition – das läuft im
     Compositor und kostet kein Neuzeichnen. */
  .schaubild .fluss {
    position: absolute;
    height: var(--hn-strang);
    transform: translateY(-50%);
    border-radius: var(--hn-radius-pille); pointer-events: none;
    opacity: 0; transition: opacity 0.4s ease;
    background-repeat: repeat-x;
    background-size: calc(var(--hn-einheit) * 26) 100%;
  }
  .schaubild .fluss.laeuft { opacity: 1; animation: stroemen 1.1s linear infinite; }
  .schaubild .fluss.vorlauf {
    background-image: linear-gradient(
      90deg, rgba(255, 214, 194, 0) 0%, rgba(255, 214, 194, 0.85) 45%,
      rgba(255, 214, 194, 0) 70%);
  }
  .schaubild .fluss.ruecklauf {
    background-image: linear-gradient(
      90deg, rgba(198, 224, 255, 0) 0%, rgba(198, 224, 255, 0.85) 45%,
      rgba(198, 224, 255, 0) 70%);
  }
  /* Der Rücklauf fließt zum Kessel zurück, also andersherum. Das gilt für die
     **waagrechte** Leitung. Die senkrechte Stichleitung führt vom Anlagenteil
     hinunter *in* den Rücklauf – dort ist die Grundrichtung schon richtig, und
     ein zweites Umdrehen ließ sie in das Bauteil hineinfließen. */
  .schaubild .fluss.ruecklauf.laeuft { animation-direction: reverse; }
  .schaubild .fluss.senkrecht.ruecklauf.laeuft { animation-direction: normal; }
  /* Wird dem Speicher entnommen, dreht sich beides um: Oben verlässt die Wärme
     ihn, unten kommt sie zurück. */
  .schaubild .fluss.senkrecht.rueckwaerts.laeuft { animation-direction: reverse; }
  .schaubild .fluss.senkrecht.ruecklauf.rueckwaerts.laeuft { animation-direction: reverse; }
  @keyframes stroemen {
    from { background-position: 0 0; }
    to { background-position: calc(var(--hn-einheit) * 26) 0; }
  }

  /* Die Stichleitung hinunter zum Anlagenteil: dieselben Bänder, gekippt.
     Der Vorlauf läuft hinunter zum Verbraucher, der Rücklauf hinauf. */
  /* So breit wie das gezeichnete Rohr und der Stutzen am Mischer; sonst säßen die Bänder daneben. */
  .schaubild .fluss.senkrecht {
    width: calc(var(--hn-einheit) * 4); height: auto;
    transform: translateX(-50%);
    background-repeat: repeat-y;
    background-size: 100% calc(var(--hn-einheit) * 26);
  }
  .schaubild .fluss.senkrecht.vorlauf {
    background-image: linear-gradient(
      180deg, rgba(255, 214, 194, 0) 0%, rgba(255, 214, 194, 0.85) 45%,
      rgba(255, 214, 194, 0) 70%);
  }
  .schaubild .fluss.senkrecht.ruecklauf {
    background-image: linear-gradient(
      180deg, rgba(198, 224, 255, 0) 0%, rgba(198, 224, 255, 0.85) 45%,
      rgba(198, 224, 255, 0) 70%);
  }
  .schaubild .fluss.senkrecht.laeuft { animation-name: stroemen-senkrecht; }
  @keyframes stroemen-senkrecht {
    from { background-position: 0 0; }
    to { background-position: 0 calc(var(--hn-einheit) * 26); }
  }

  .schaubild .glut {
    position: absolute;
    height: calc(var(--hn-einheit) * 26);
    transform: translate(-50%, -50%);
    border-radius: var(--hn-radius-pille); pointer-events: auto; cursor: pointer;
    opacity: 0; transition: opacity 0.6s ease;
    background: radial-gradient(
      ellipse at center, #ffb347 0%, #e2543a 45%, rgba(226, 84, 58, 0) 75%);
  }
  .schaubild .glut.brennt { animation: glimmen 2.6s ease-in-out infinite; }

  /* Mischer: Stellung, nicht Bewegung. Der Zeiger schwenkt beim Wechsel des
     Werts an seine neue Stelle und bleibt dort stehen. */
  .schaubild .mischer-stutzen {
    position: absolute;
    width: calc(var(--hn-einheit) * 4);
    transform: translateX(-50%);
    pointer-events: none; border-radius: var(--hn-radius-pille); opacity: 0.85;
    transition: background 0.8s ease;
  }
  .schaubild .mischer {
    position: absolute; transform: translate(-50%, -50%);
    display: flex; align-items: center; justify-content: center;
    cursor: pointer;
  }
  .schaubild .mischer .zeiger {
    width: calc(var(--hn-einheit) * 3); height: 62%; border-radius: var(--hn-radius-pille);
    background: #f2f6fa;
    box-shadow: 0 0 4px rgba(0, 0, 0, 0.6);
    transform-origin: 50% 50%;
    transition: transform 0.6s cubic-bezier(0.16, 1, 0.3, 1);
  }
  .schaubild .mischer:hover .zeiger { background: var(--hn-akzent); }
  /* Tippflächen wachsen mit der Zeichnung nur so weit, dass sie an keine Nachbarmarke stoßen. */
  .schaubild .mischer::after {
    content: ""; position: absolute; left: 50%; transform: translateX(-50%);
    bottom: calc(50% - min(var(--hn-tippziel) / 2, var(--hn-einheit) * 30));
    width: min(var(--hn-tippziel), calc(var(--hn-einheit) * 82)); aspect-ratio: 1;
  }
  /* Die Pumpe schneidet ihren Inhalt ab, deshalb liegt ihre Tippfläche als eigenes Element dahinter.
     Sie beginnt an der Oberkante der Marke und reicht nach unten; darüber stehen Kessel und Speicher. */
  .schaubild .pumpenflaeche {
    position: absolute; cursor: pointer;
    transform: translate(-50%, calc(var(--hn-markengroesse) * -0.59));
    width: min(var(--hn-tippziel), calc(var(--hn-einheit) * 82)); aspect-ratio: 1;
  }

  /* Der Heizkörper, eingefärbt nach seiner Vorlauftemperatur.

     Die Zeichnung füllt die fünf Glieder mit einem festen Verlauf – ein
     Heizkörper, der auch bei 27 Grad glüht. Darüber liegt deshalb diese Ebene
     und malt sie neu: unten die Farbe des Rücklaufs, oben die des Vorlaufs.

     Die Glieder entstehen als wiederholter Verlauf, nicht als fünf Kästen:
     "repeating-linear-gradient" trifft dieselben Abstände wie die Zeichnung
     (Glied 14 breit, Lücke 8, Raster 22), und die Ebene bleibt ein Element.
     Die weiße Kante links in jedem Glied ist der Glanz aus der Zeichnung. */
  .schaubild .heizkoerper {
    position: absolute; pointer-events: none;
    opacity: 0; transition: opacity 0.6s ease;
  }
  /* Ein Element je Glied statt einer Maske über der ganzen Fläche.
     Eine Maske aus einem Streifenverlauf hat harte Ecken; die gezeichneten
     Glieder sind an den Enden rund – Radius 7 bei Breite 14, also genau ein
     Halbkreis. An den vier Ecken jedes Glieds blieb deshalb ein Rest der
     Zeichnung sichtbar. Ein voller Eckradius ergibt dieselbe Rundung, und
     zwar mitskalierend. */
  .schaubild .heizkoerper .glied {
    position: absolute; top: 0; bottom: 0;
    border-radius: var(--hn-radius-pille);
    transition: background 1.2s ease;
  }
  .schaubild .heizkoerper.da { opacity: 1; }
  /* Karte: Schaubild und Werteliste nebeneinander, am Handy untereinander. */
  /* Die Karte richtet sich nach ihrer **eigenen** Breite, nicht nach dem
     Fenster: In der Editor-Vorschau steht sie schmal in einem breiten Fenster,
     und feste Schriftgrößen liefen dort ineinander. */
  .karte-zweispaltig { display: grid; gap: 12px; }
  /* **Jede Spalte ist ihr eigener Bezug.** Die Werteliste steht in einem
     Drittel der Kartenbreite; nach der ganzen Karte gemessen blieb sie groß
     und Titel und Wert liefen ineinander. */
  .karte-zweispaltig > * { container-type: inline-size; min-width: 0; }
  /* Gleich hohe Zeilen, auch wo Anlagenteil oder Wert fehlen. Die kompakte
     Ansicht ist durchgehend flacher, nicht einzelne Zeilen darin. */
  .karte-zweispaltig .zeile { min-height: 56px; }
  .karte-zweispaltig .zeile.knapp { min-height: 40px; }
  @container (max-width: 340px) {
    .karte-zweispaltig .zeile .wert { font-size: var(--hn-schrift-17); }
    .karte-zweispaltig .zeile .wert.lang { font-size: var(--hn-schrift-12); }
    .karte-zweispaltig .zeile .titel { font-size: var(--hn-schrift-12); }
    .karte-zweispaltig .zeile .bezeichnung { font-size: var(--hn-schrift-11); }
    .karte-zweispaltig .zeile { gap: 8px; padding: 8px 10px; min-height: 48px; }
    .karte-zweispaltig .zeile.knapp { min-height: 36px; }
    .karte-zweispaltig .kartenkopf h2 { font-size: var(--hn-schrift-14); }
  }
  /* Noch schmaler passen Titel und Wert nicht mehr nebeneinander. Dann
     untereinander statt in immer kleinerer Schrift. */
  @container (max-width: 230px) {
    .karte-zweispaltig .zeile {
      flex-direction: column; align-items: flex-start; gap: 2px; min-height: 0;
    }
    .karte-zweispaltig .zeile.knapp { min-height: 0; }
    .karte-zweispaltig .zeile .rechts { text-align: left; }
    .karte-zweispaltig .zeile .wert { font-size: var(--hn-schrift-14); }
    .karte-zweispaltig .zeile .wert.lang { font-size: var(--hn-schrift-12); }
  }
  .karte-zweispaltig.lage-rechts { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); }
  .karte-zweispaltig.lage-unten { grid-template-columns: minmax(0, 1fr); }
  @media (max-width: 700px) {
    .karte-zweispaltig.lage-rechts { grid-template-columns: minmax(0, 1fr); }
  }
  /* Die Karte kann die Bewegung abschalten; die Zustände bleiben sichtbar. */
  .schaubild.ruhig * { animation: none !important; }
  .schaubild.ruhig .uebergabe .glut { opacity: 0.3; }
  /* Heiß genug, um zu arbeiten: ein ruhiges Pulsieren, dieselbe Geste wie am
     Glutbett des Kessels. Nichts blinkt – es soll auffallen, nicht nerven. */
  .schaubild .heizkoerper.heiss { animation: glimmen 3.2s ease-in-out infinite; }
  @media (prefers-reduced-motion: reduce) {
    .schaubild .heizkoerper.heiss { animation: none; }
  }

  /* Die Schichtung des Puffers: oben die Farbe der oberen Temperatur, unten
     die der unteren. Beide sind gemessen, hier wird nichts angedeutet. Ist
     der Speicher durchgeladen, steht er durchgehend in einer Farbe. */
  .schaubild .schichtung {
    position: absolute; pointer-events: none;
    /* Unter das Bild. Das muss ein *negativer* Wert sein: Ein absolut
       gesetztes Element malt sonst ueber jeden in-flow-Inhalt, auch wenn es
       im DOM davor steht. Mit z-index 0 lag die Farbe wieder ueber der
       Zeichnung und verdeckte Naehte, Deckel, Glanz und beim Boiler das
       Register - genau der Zustand, der behoben werden sollte. */
    z-index: -1;
    /* Nicht ausblendbar: Die Zeichnung laesst den Speicherkoerper frei,
       sobald ein Fuehlerwert bekannt ist. Stuende diese Flaeche auf
       Deckkraft null, sae man beim Laden durch den Speicher hindurch. Fehlen
       die Messwerte, setzt die Oberflaeche den neutralen Verlauf des
       Bauteils - er kommt mit den Daten vom Server, damit die Farben nicht
       hier und in schema.py getrennt gepflegt werden muessen. */
    transition: background 1.5s ease;
  }
  /* Durchsichtig über dem Bild: trägt Tooltip und Klick der Schichtung. */
  .schaubild .schichtung-ziel { position: absolute; background: transparent; }

  /* Ladezustand des Puffers, zwischen seinen beiden Temperaturen. */
  .schaubild .speicher {
    position: absolute; transform: translate(-50%, -50%);
    padding: 0.2em 0.7em; border-radius: var(--hn-radius-pille);
    font-size: clamp(
      min(calc(9px * var(--hn-schrift)), calc(var(--hn-einheit) * 18 * var(--hn-schrift))),
      calc(var(--hn-einheit) * 12 * var(--hn-schrift)),
      calc(18px * var(--hn-schrift))
    );
    font-weight: 700; letter-spacing: 0.3px;
    /* Fest dunkel: „lädt“ und „entlädt“ wären auf einer eigenen hellen Marke kaum lesbar. */
    background: rgba(10, 14, 19, 0.78);
    pointer-events: none; white-space: nowrap;
    opacity: 0; transition: opacity 0.4s ease;
  }
  .schaubild .speicher.laedt { opacity: 1; color: #ffab6f; }
  .schaubild .speicher.entlaedt { opacity: 1; color: #7fc1f7; }

  /* Lampen des Pumpen-/Relaismoduls. Ohne Anforderung unsichtbar – dann steht
     im Bild die gezeichnete Lampe. Mit Anforderung liegt Grün darüber; die
     Betriebslampe deckt das gezeichnete Rot vollständig ab. */
  .schaubild .lampe {
    position: absolute; transform: translate(-50%, -50%);
    aspect-ratio: 1; border-radius: var(--hn-radius-kreis); pointer-events: none;
    opacity: 0; transition: opacity 0.4s ease;
    /* Innen fast weiß, außen grün: So leuchtet die Lampe, statt nur grün zu
       sein – auf dem dunklen Gehäuse sonst kaum zu sehen. */
    background: radial-gradient(circle at 50% 40%, #d6ffe2 0%, #4ade6a 55%, #2f9e46 100%);
  }
  /* Die Betriebslampe muss die gezeichnete rote vollständig verdecken. */
  .schaubild .lampe.betrieb { box-shadow: 0 0 10px 3px rgba(74, 222, 106, 0.75); }
  .schaubild .lampe.klemme { box-shadow: 0 0 7px 2px rgba(74, 222, 106, 0.7); }
  .schaubild .lampe.an { opacity: 1; }
  .schaubild .lampe.klemme.an { animation: lampe-blinken 1.8s ease-in-out infinite; }
  /* Am Wärmeerzeuger pulst die Lampe langsamer: Sie steht für den laufenden
     Betrieb, nicht für eine anliegende Anforderung. */
  .schaubild .lampe.erzeuger.an { animation: lampe-blinken 2.6s ease-in-out infinite; }
  /* Eine Wärmequelle pulst wie ein Erzeuger: Sie liefert, sie fordert nicht an. */
  .schaubild .lampe.quelle.an { animation: lampe-blinken 2.6s ease-in-out infinite; }
  @keyframes lampe-blinken {
    0%, 100% { opacity: 0.45; }
    50% { opacity: 1; }
  }
  @media (prefers-reduced-motion: reduce) {
    .schaubild .lampe.klemme.an,
    .schaubild .lampe.quelle.an,
    .schaubild .lampe.erzeuger.an { animation: none; opacity: 1; }
  }
  @keyframes glimmen {
    0%, 100% { filter: brightness(0.85); }
    50% { filter: brightness(1.25); }
  }

  /* Wer Bewegung abbestellt hat, bekommt den Zustand als ruhige Farbe. */
  @media (prefers-reduced-motion: reduce) {
    .schaubild .fluss.laeuft, .schaubild .glut.brennt { animation: none; }
  }
  /* Der Wärmeübergabepunkt in Betrieb: Glut im Gehäuse, Abgabe nach außen,
     dazu das drehende Laufrad darunter. Ohne Anforderung ist alles
     unsichtbar, dann steht im Bild das gezeichnete Modul. */
  .schaubild .uebergabe {
    position: absolute; pointer-events: none; overflow: hidden;
    opacity: 0; transition: opacity 0.8s ease;
  }
  .schaubild .uebergabe.an { opacity: 1; }
  /* „height: auto“ hebt die feste Höhe des Glutbetts auf; sonst läge statt
     eines runden Scheins ein flaches Band hinter der Scheibe. */
  .schaubild .uebergabe .glut {
    position: absolute; left: 50%; top: 53%; width: 112%; height: auto; aspect-ratio: 1.15;
    transform: translate(-50%, -50%); border-radius: var(--hn-radius-kreis);
    background: radial-gradient(circle, var(--hn-uebergabe) 0%,
      color-mix(in srgb, var(--hn-uebergabe) 55%, transparent) 45%,
      transparent 72%);
    animation: uebergabe-glimmen 3.4s ease-in-out infinite;
  }
  /* Der zweite Schein liegt mittig wie das Rad; versetzt wanderte das Licht beim Pulsieren um die Scheibe. */
  .schaubild .uebergabe .glut.zwei {
    width: 74%;
    animation-duration: 2.1s; animation-direction: reverse;
  }
  @keyframes uebergabe-glimmen {
    0%, 100% { opacity: 0.12; }
    45% { opacity: 0.40; }
    70% { opacity: 0.22; }
  }
  /* Drei feste Ringe um die Scheibe leuchten nacheinander von innen nach außen auf.
     Wachsende Ringe neben dem drehenden Rad hinterließen in Firefox Bruchstücke auf dem Rad. */
  .schaubild .uebergabe .welle {
    position: absolute; left: 50%; top: 53%; width: 62%; aspect-ratio: 1;
    transform: translate(-50%, -50%); border-radius: var(--hn-radius-kreis);
    border: 2px solid var(--hn-uebergabe); opacity: 0;
    animation: uebergabe-abgabe 3s ease-out infinite;
  }
  .schaubild .uebergabe .welle:nth-child(4) { width: 86%; animation-delay: 1s; }
  .schaubild .uebergabe .welle:nth-child(5) { width: 110%; animation-delay: 2s; }
  @keyframes uebergabe-abgabe {
    0%, 100% { opacity: 0; }
    25% { opacity: 0.55; }
    55% { opacity: 0; }
  }
  /* Das eigene Laufrad über dem gezeichneten. Es dreht sich viel langsamer
     als eine Pumpe: Hier fließt keine Fördermenge, hier geht Wärme über. */
  .schaubild .uebergabe-rad {
    position: absolute; transform: translate(-50%, -50%);
    aspect-ratio: 1; border-radius: var(--hn-radius-kreis); cursor: pointer;
    display: flex; align-items: center; justify-content: center;
    background: var(--hn-karte, #151d26);
    color: var(--hn-gedaempft);
    opacity: 0; transition: opacity 0.8s ease, color 0.6s ease;
    /* Gedreht reicht der Kasten des Rads über die Scheibe; ohne Beschnitt
       bleiben dort Reste früherer Bilder stehen. */
    overflow: hidden; contain: paint;
  }
  .schaubild .uebergabe-rad.an { opacity: 1; color: var(--hn-uebergabe); }
  .schaubild .uebergabe-rad .rad {
    display: block; width: 78%; aspect-ratio: 1; transform-origin: 50% 50%;
  }
  .schaubild .uebergabe-rad .rad svg { display: block; width: 100%; height: 100%; }
  .schaubild .uebergabe-rad.an .rad { animation: dreht 16s linear infinite; will-change: transform; }
  /* Das Ventil des Hybridmanagers: Licht über dem Dreieck des liefernden Erzeugers. */
  .schaubild .hybrid-teil {
    position: absolute; pointer-events: none;
    background: var(--hn-uebergabe);
    opacity: 0; transition: opacity 0.8s ease;
  }
  .schaubild .hybrid-teil.an { opacity: 0.9; }
  .schaubild .hybrid-teil.rechts { clip-path: polygon(0 0, 0 100%, 100% 50%); }
  .schaubild .hybrid-teil.links { clip-path: polygon(100% 0, 100% 100%, 0 50%); }
  .schaubild .hybrid-teil.oben { clip-path: polygon(0 100%, 100% 100%, 50% 0); }
  /* Die Lampe des liefernden Erzeugers pulst grün wie die Lampe am Erzeuger selbst. */
  .schaubild .hybrid-teil.lampe {
    aspect-ratio: 1; border-radius: var(--hn-radius-kreis); transform: translate(-50%, -50%);
    background: radial-gradient(circle at 50% 40%, #d6ffe2 0%, #4ade6a 55%, #2f9e46 100%);
    box-shadow: 0 0 7px 2px rgba(74, 222, 106, 0.7);
  }
  .schaubild .hybrid-teil.lampe.an { animation: lampe-blinken 2.6s ease-in-out infinite; }
  .schaubild .hybrid-teil.lampe.klickbar { pointer-events: auto; cursor: pointer; }
  .schaubild .hybrid-ventil { position: absolute; cursor: pointer; border-radius: var(--hn-radius-feld); }
  .schaubild .hybrid-ventil:focus-visible { outline-color: var(--hn-uebergabe); }
  /* Am Lüfter ist die Glut rund wie das Gitter, und das Rad dreht schneller. */
  .schaubild .uebergabe.luefter { border-radius: var(--hn-radius-kreis); }
  .schaubild .uebergabe.luefter .glut { top: 50%; }
  .schaubild .uebergabe-rad.luefter.an .rad { animation-duration: 3s; }
  @media (prefers-reduced-motion: reduce) {
    .schaubild .uebergabe .glut,
    .schaubild .uebergabe .welle,
    .schaubild .uebergabe-rad.an .rad { animation: none; }
    .schaubild .hybrid-teil.lampe.an { animation: none; opacity: 1; }
    .schaubild .uebergabe .glut { opacity: 0.3; }
    .schaubild .uebergabe .welle { opacity: 0; }
  }

  .schaubild .pumpe {
    position: absolute; transform: translate(-50%, -50%);
    width: var(--hn-markengroesse);
    aspect-ratio: 1; border-radius: var(--hn-radius-kreis);
    display: flex; align-items: center; justify-content: center;
    /* Die stehende Pumpe nimmt den Grund der Karte an. Eine feste dunkle
       Scheibe wirkt im hellen Farbsatz wie ein Loch in der Leitung. */
    background: var(--hn-karte, #151d26);
    overflow: hidden; contain: paint;
    border: 1px solid color-mix(in srgb, var(--hn-gedaempft) 45%, transparent);
    color: var(--hn-gedaempft);
    transition: transform 0.5s ease, color 0.4s ease, border-color 0.4s ease,
      box-shadow 0.4s ease;
  }
  /* Das Laufrad ist eine eigene Zeichnung mit dem Nullpunkt in der Mitte des
     Kastens. Ein Symbolzeichensatz gibt diese Mitte nicht her: Die Nabe lag
     neben dem Drehpunkt, und das Rad eierte beim Drehen. */
  /* Gedreht wird der Kasten aus HTML, nicht das SVG selbst: WebKit legt den
     Drehpunkt eines SVG sonst an die Ecke seiner viewBox, und das Rad eiert. */
  .schaubild .pumpe .rad {
    display: block; width: 62%; aspect-ratio: 1;
    transform-origin: 50% 50%;
  }
  .schaubild .pumpe .rad svg { display: block; width: 100%; height: 100%; }
  /* Kasten und Rad stehen auf geraden Pixelmaßen. So bleibt der Abstand dazwischen
     ganzzahlig, und beide runden beim Zeichnen in dieselbe Richtung. Bei krummen Maßen,
     wie sie eine schmale Reihe ergibt, sitzt das Rad am Handy sonst neben der Mitte. */
  @supports (width: round(1px, 2px)) {
    .schaubild .pumpe { width: round(var(--hn-markengroesse), 2px); }
    .schaubild .pumpe .rad { width: round(calc((var(--hn-markengroesse) - 2px) * 0.62), 2px); }
  }
  /* Die laufende Pumpe tritt hervor. Der Faktor bleibt klein: Eine Marke, die
     doppelt so groß wird, ragte in Kessel und Speicher hinein. */
  .schaubild .pumpe.laeuft {
    color: var(--hn-akzent-schrift); border-color: color-mix(in srgb, var(--hn-akzent) 60%, transparent);
    box-shadow: 0 0 10px color-mix(in srgb, var(--hn-akzent) 35%, transparent);
    transform: translate(-50%, -50%) scale(1.18);
  }
  /* Das drehende Rad bekommt eine eigene Ebene. Ohne sie rastert WebKit es in
     den mit 1.18 skalierten Elternkasten hinein und rundet dabei je Bild auf
     ganze Pixel – das Rad eiert dann, je nach Position der Pumpe. */
  .schaubild .pumpe.laeuft .rad {
    animation: dreht 1.6s linear infinite;
    will-change: transform;
  }
  @keyframes dreht { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) {
    .schaubild .pumpe.laeuft .rad { animation: none; }
    .schaubild .pumpe, .schaubild .mischer .zeiger { transition: none; }
  }
  /* Die Untergrenze der Schrift gilt bis zur halben Größe der Zeichnung; darunter schrumpfen
     die Marken mit ihr, damit sie am Handy nicht über die Nachbarteile reichen. */
  .schaubild .marke-wert {
    font-variant-numeric: tabular-nums;
    position: absolute; transform: translate(-50%, -50%);
    background: var(--hn-marke-grund, rgba(10, 14, 19, 0.72)); color: var(--hn-marke-schrift, #fff);
    font-size: clamp(
      min(calc(10px * var(--hn-schrift)), calc(var(--hn-einheit) * 20 * var(--hn-schrift))),
      calc(var(--hn-einheit) * 15 * var(--hn-schrift)),
      calc(22px * var(--hn-schrift))
    );
    font-weight: 600;
    padding: 0.22em 0.6em;
    border-radius: 0.55em; white-space: nowrap;
  }
  /* Eine selbst gewählte Fläche bleibt; das dunkle Hervorheben passte nicht zu dunkler Schrift. */
  .schaubild .marke-wert.klickbar:hover { background: var(--hn-marke-grund, var(--hn-marke-grund-hover)); }
  .schaubild .marke-wert .marke-name { font-weight: 400; opacity: 0.75; font-size: 0.8em; }
  /* Am Handy und in einer schmalen Karte steht an einer Wärmequelle nur die Temperatur;
     Vorlauf und Rücklauf nennt ihr Tooltip. */
  @media (max-width: 700px) {
    .schaubild .marke-wert.quelle-neben { display: none; }
    .schaubild .marke-wert.quelle-haupt .marke-name { display: none; }
  }
  @container (max-width: 660px) {
    .schaubild .marke-wert.quelle-neben { display: none; }
    .schaubild .marke-wert.quelle-haupt .marke-name { display: none; }
  }
  /* Nur die Zahl, mittig über dem Behälter und schmal genug für ihn. */
  .schaubild .marke-wert.fuellgrad {
    background: none; padding: 0; color: var(--hn-marke-schrift, var(--hn-text));
    text-shadow: 0 1px 2px var(--hn-karte), 0 0 3px var(--hn-karte);
    font-size: clamp(
      min(calc(9px * var(--hn-schrift)), calc(var(--hn-einheit) * 18 * var(--hn-schrift))),
      calc(var(--hn-einheit) * 13 * var(--hn-schrift)),
      calc(17px * var(--hn-schrift))
    );
  }
  /* Füllstand des Vorratsbehälters: dieselbe Körnung wie in der Zeichnung, von unten bis zur Stufe.
     Ein Fehler lässt ihn leer, umrandet ihn orange und setzt ein „!“; die Meldung steht in den Plaketten. */
  .schaubild .vorrat { position: absolute; pointer-events: auto; }
  .schaubild .vorrat > div { position: absolute; inset: 0; }
  .schaubild .vorrat svg { display: block; width: 100%; height: 100%; overflow: visible; }
  .schaubild .vorrat .koerner .umriss-linie, .schaubild .vorrat .umriss .koerner-flaeche { display: none; }
  .schaubild .vorrat .koerner { clip-path: inset(100% 0 0 0); transition: clip-path 0.4s ease; }
  .schaubild .vorrat[data-stufe="voll"] .koerner { clip-path: inset(0); }
  .schaubild .vorrat[data-stufe="anteil"] .koerner { clip-path: inset(var(--hn-leer, 50%) 0 0 0); }
  .schaubild .vorrat[data-stufe="teil"] .koerner { clip-path: inset(50% 0 0 0); }
  .schaubild .vorrat .umriss { visibility: hidden; }
  .schaubild .vorrat[data-stufe="fehler"] .umriss { visibility: visible; }
  .schaubild .vorrat[data-stufe="fehler"]::after {
    content: "!"; position: absolute; left: 50%; top: 45%; transform: translate(-50%, -50%);
    width: 1.4em; height: 1.4em; border-radius: var(--hn-radius-kreis); display: grid; place-items: center;
    background: #f59e0b; color: #1a1205; font-weight: 800; line-height: 1;
    font-size: clamp(8px, calc(var(--hn-einheit) * 13), 15px);
  }
  /* Werte unter dem Bild: je Anlagenteil eine Spalte, jede Zahl mit ihrem Namen. */
  .wertleiste { display: grid; gap: 4px; padding: 6px 0 2px; font-size: calc(11px * var(--hn-schrift)); }
  .wertleiste > div { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 0; }
  /* Jedes Anlagenteil mit Werten bekommt einen Kasten in den Farben des Themas. */
  .wertleiste > div:has(> .leiste-wert:not([hidden])) {
    background: var(--hn-flaeche); border: 1px solid var(--hn-linie); border-radius: var(--hn-radius-feld); padding: 5px 4px;
  }
  .leiste-wert { display: flex; flex-direction: column; align-items: center; max-width: 100%; line-height: 1.2; text-align: center; }
  .leiste-name { font-size: 0.85em; opacity: 0.7; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .leiste-zahl { font-weight: 600; white-space: nowrap; }

  /* Freigehaltene Höhe, wie Home Assistant sie für ein Diagramm je Einheit braucht. */
  .diagrammplatz { display: grid; grid-template-columns: minmax(0, 1fr); }
  .diagrammplatz > *, .diagrammplatz::before { grid-area: 1 / 1; }
  .diagrammplatz::before {
    content: "";
    padding-top: calc(var(--diagramme, 0) * clamp(262px, 50% + 45px, 412px) + min(var(--diagramme, 0) * 24px, 24px));
  }
  .linienwahl { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
  .linie {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 3px 4px 3px 10px; border-radius: var(--hn-radius-pille); font-size: var(--hn-schrift-12); font-weight: 600;
    color: var(--hn-akzent-schrift);
    background: color-mix(in srgb, var(--hn-akzent) 15%, transparent);
    border: 1px solid color-mix(in srgb, var(--hn-akzent) 45%, transparent);
  }
  .linie-weg {
    position: relative; width: 20px; height: 20px; padding: 0; border: none; border-radius: var(--hn-radius-kreis);
    font: inherit; font-size: var(--hn-schrift-14); line-height: 1; cursor: pointer;
    color: inherit; background: transparent;
  }
  .linie-weg:hover { color: var(--hn-text); background: color-mix(in srgb, var(--hn-akzent) 25%, transparent); }
  .linie-weg::after {
    content: ""; position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
    width: var(--hn-tippziel); height: var(--hn-tippziel);
  }
  /* Mit mehr Abstand zwischen den Zeilen überlappen die Tippflächen am Finger nicht. */
  @media (pointer: coarse) { .linienwahl { row-gap: 16px; } }
  .linien-leer { font-size: var(--hn-schrift-12); color: var(--hn-gedaempft); padding: 4px 0; }
  .linien-werkzeuge { display: flex; gap: 8px; align-items: flex-start; margin-bottom: 12px; }
  .linien-suche-huelle { position: relative; flex: 1; min-width: 0; }
  .linien-suche {
    width: 100%; padding-right: 34px;
  }
  .linien-aufklappen {
    position: absolute; right: 2px; top: 50%; transform: translateY(-50%);
    display: inline-flex; padding: 3px; border: none; border-radius: var(--hn-radius-feld); cursor: pointer;
    background: none; color: var(--hn-gedaempft); --mdc-icon-size: 22px;
  }
  .linien-aufklappen:hover { color: var(--hn-text); }
  .linien-vorschlaege {
    position: absolute; z-index: 3; left: 0; right: 0; top: calc(100% + 4px);
    margin: 0; padding: 4px 0; list-style: none; max-height: 280px; overflow-y: auto;
    border-radius: var(--hn-radius-feld); border: 1px solid var(--hn-linie);
    background: var(--hn-karte);
    box-shadow: var(--hn-schatten-schwebend);
  }
  .linien-vorschlaege[hidden], .linien-standard[hidden] { display: none; }
  .linien-vorschlag { display: flex; flex-direction: column; padding: 6px 10px; cursor: pointer; }
  .linien-vorschlag small { color: var(--hn-gedaempft); font-size: var(--hn-schrift-11); overflow-wrap: anywhere; }
  .linien-vorschlag[aria-selected="true"], .linien-vorschlag:hover {
    background: color-mix(in srgb, var(--hn-akzent) 15%, transparent);
  }
  .linien-vorschlag.leer { cursor: default; color: var(--hn-gedaempft); background: none; }
  .linien-standard {
    padding: 6px 12px; border-radius: var(--hn-radius-feld); font: inherit; font-size: var(--hn-schrift-12); font-weight: 600;
    cursor: pointer; color: inherit; background: var(--hn-flaeche); border: 1px solid var(--hn-linie);
  }
  .linien-standard:hover { border-color: var(--hn-akzent); }
  .gitter { display: grid; gap: 10px; grid-template-columns: 1fr 1fr; }
`;
