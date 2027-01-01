/**
 * Selbst gewählte Anordnung der Karten.
 *
 * Raster, Ziehen, Breite, Spaltenzahl, Verstecktes und das Sichern der Wahl.
 * Der größte zusammenhängende Block der Oberfläche und der einzige, der die
 * Karten nur verwaltet, statt welche zu bauen.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import {
  BREITE_MAX,
  MIT_DEM_REITER,
  REITER,
  SPEICHERN_MS,
  STAPEL_LUECKE,
  ablegen,
  artAblegen,
  artSchritt,
  nachArtOrdnen,
  ordnungAnwenden,
  reihenfolgeMischen,
  schritt,
  stapelHalten,
  stapelWaehlen,
} from "../ordnung.js";

// Zugeklappte Karten sind nur so hoch wie ihr Kopf.
const ZUGEKLAPPT = ".faltkarte:not(.auf), .klappkarte:not([open])";
// Mindestbreite einer Spalte ohne `--raster-spalte`. Deckt sich mit `stil/raster.js`.
const RASTER_SPALTE = 320;
// Die übrigen Reiter zeigen gleich hohe Karten je Zeile.
const GESTAPELTE_REITER = new Set(["uebersicht", "wartung"]);
// Beim Ziehen am Fenster ändert sich die Breite in jedem Bild; gerechnet wird höchstens einmal in dieser Zeit.
const STAPEL_TAKT_MS = 150;

// Auf oder zu, mit „+“ bei offener Klappzeile darin; eine Karte aus mehreren Anlagen nennt den Stand jeder eingebetteten.
const klappstand = (knoten) => {
  const teile = knoten.classList.contains("verschmolzen") ? [...knoten.children].filter((kind) => kind.classList.contains("eingebettet")) : [knoten];
  return teile.map((teil) => (teil.matches(ZUGEKLAPPT) ? "zu" : `auf${teil.querySelector(".kreiskachel-weitere[open]") ? "+" : ""}`)).join();
};
// Schaubilder zeichnen sich je nach Breite in Reihen; zum Messen brauchen sie die Zeichnung der fremden Breite.
const schaubilder = (knoten) => [...knoten.querySelectorAll(".schaubild-strang")].filter((bild) => bild.proben);
// Am Rand ist die gedrückte Taste gesperrt; der Fokus geht dann auf ihre Gegenrichtung.
const GEGENTASTE = { vor: "nach", nach: "vor", schmaler: "breiter", breiter: "schmaler" };

export const AnordnenMixin = (Basis) =>
  class extends Basis {
  // -------------------------------------------------------------------
  // Anordnung: Reihenfolge, Breite, Spaltenzahl, Verstecktes
  // -------------------------------------------------------------------
  /** Die gespeicherte Anordnung des aktuellen Reiters. */
  _reiterAnordnung() {
    return (this._anordnung && this._anordnung[this._reiter]) || {};
  }

  /** Die Einstellungen der Oberfläche – sie gelten über alle Reiter. */
  _einstellungen() {
    return (this._anordnung && this._anordnung.einstellungen) || {};
  }

  /** Reiter in der Reihenfolge des Benutzers; neue stehen an ihrem Standardplatz. */
  _reiterFolge() {
    const standard = REITER.map((reiter) => reiter.schluessel);
    return ordnungAnwenden(standard, this._einstellungen().reiter).map((schluessel) =>
      REITER.find((reiter) => reiter.schluessel === schluessel)
    );
  }

  _reiterVersteckt() {
    return new Set(this._einstellungen().reiter_versteckt || []);
  }

  /** Einen Reiter um eine Stelle nach links (-1) oder rechts (+1) schieben. */
  _reiterVerschieben(schluessel, richtung) {
    const folge = this._reiterFolge().map((reiter) => reiter.schluessel);
    const von = folge.indexOf(schluessel);
    const nach = von + richtung;
    if (von < 0 || nach < 0 || nach >= folge.length) return;
    [folge[von], folge[nach]] = [folge[nach], folge[von]];
    this._reiterSichern(folge, this._reiterVersteckt());
  }

  /** Einen Reiter aus- oder wieder einblenden; einer bleibt immer sichtbar. */
  _reiterAusblenden(schluessel) {
    const versteckt = this._reiterVersteckt();
    if (versteckt.has(schluessel)) versteckt.delete(schluessel);
    else if (REITER.length - versteckt.size > 1) versteckt.add(schluessel);
    this._reiterSichern(
      this._reiterFolge().map((reiter) => reiter.schluessel),
      versteckt
    );
  }

  _reiterSichern(folge, versteckt) {
    const teil = { reiter: folge, reiter_versteckt: folge.filter((schluessel) => versteckt.has(schluessel)) };
    this._einstellungSetzen(teil, "Die Reiterfolge konnte nicht gespeichert werden.");
  }

  /** Der Server ersetzt einen Reiter oder eine Wahl ganz; ohne den geladenen Stand ginge der gespeicherte verloren. */
  _anordnungGesperrt() {
    if (this._anordnungFehlt) this._melden("Die eigene Anordnung konnte nicht geladen werden.");
    return Boolean(this._anordnungFehlt);
  }

  /** Listen und Wahlen je Anlage warten auf den geladenen Stand; ein einzelner Schalter ersetzt nur sich selbst. */
  _einstellungGesperrt(teil) {
    return Object.values(teil).some((wert) => wert && typeof wert === "object") && this._anordnungGesperrt();
  }

  _einstellungSetzen(teil, meldung) {
    if (this._einstellungGesperrt(teil)) return;
    // Ein Klick auf die schon gewählte Kachel baut nichts neu und schreibt nichts.
    const jetzt = this._einstellungen();
    if (Object.entries(teil).every(([schluessel, wert]) => JSON.stringify(jetzt[schluessel]) === JSON.stringify(wert))) return;
    this._anordnung = { ...this._anordnung, einstellungen: { ...this._einstellungen(), ...teil } };
    this._einstellungenMerken();
    this._gebaut = false;
    this._zeichnenAnOrt();
    this._einstellungSenden(teil, meldung);
  }

  /** Einstellungen an den Server geben, ohne etwas neu zu bauen. */
  _einstellungSenden(teil, meldung) {
    this._hass.callWS({ type: "heatnexus/anordnung/einstellungen", einstellungen: teil }).catch((err) => {
      console.warn("HeatNexus: Einstellung konnte nicht gespeichert werden", err);
      this._melden(meldung);
    });
  }

  /** Was einer Kartenkennung vorangestellt wird, damit jede Anlage ihre eigene Anordnung hat. */
  _kartenVorwahl(anlage) {
    return `${anlage.id || anlage.name || ""}|`;
  }

  /** Eine Karte um einen Platz schieben; nach Art geordnet wandert am Gruppenrand die ganze Gruppe. */
  _schritt(reihenfolge, kennung, richtung, nachArt) {
    return (nachArt ? artSchritt : schritt)(reihenfolge, kennung, richtung);
  }

  /**
   * Aus Kartenbeschreibungen das Raster bauen.
   *
   * Karten ohne Knoten gibt es an dieser Anlage nicht; sie fallen weg, bevor
   * die Reihenfolge gebildet wird. Damit verschiebt eine Anlage ohne
   * Warmwasser nichts, und die gespeicherte Reihenfolge bleibt für beide
   * Anlagen dieselbe. Mit `nachArt` stehen Karten gleicher Art beieinander.
   */
  _raster(anlage, karten, leerText, { nachArt = false } = {}) {
    const raster = document.createElement("div");
    raster.className = "raster";

    // Die Kennung trägt die Anlage vorneweg; sonst schöbe, wer die Karten der
    // einen Anlage ordnet, die der anderen mit. Ohne Anlage bringen die Karten ihre Vorwahl mit.
    const vorwahl = anlage ? this._kartenVorwahl(anlage) : "";
    const vorhanden = (karten || [])
      .filter((karte) => karte && karte.knoten)
      .map((karte) => ({ ...karte, id: vorwahl + karte.id }));
    const anordnung = this._reiterAnordnung();
    const spalten = Number(anordnung.spalten) || 0;
    if (spalten > 0) {
      raster.style.setProperty("--raster-spalten", `repeat(${spalten}, minmax(0, 1fr))`);
    }
    // Karten mit breitem Inhalt bringen ihre Mindestspalte mit; das Raster nimmt die größte.
    const spalte = Math.max(0, ...vorhanden.map((karte) => karte.spalte || 0));
    if (spalte) raster.style.setProperty("--raster-spalte", `${spalte}px`);
    this._spaltenMessen(raster);
    const versteckt = new Set(anordnung.versteckt || []);
    const breiten = anordnung.breite || {};

    const folge = ordnungAnwenden(vorhanden.map((karte) => karte.id), anordnung.ordnung || []);
    const jeKennung = new Map(vorhanden.map((karte) => [karte.id, karte]));
    // Eine feste Zeile gilt für alle Karten darunter: Sie steht vorn und lässt sich nicht verschieben.
    const fest = (kennung) => Boolean((jeKennung.get(kennung) || {}).fest);
    const geordnet = nachArt ? nachArtOrdnen(folge) : folge;
    const reihenfolge = geordnet.filter((kennung) => !fest(kennung));
    folge.filter(fest).forEach((kennung) => {
      jeKennung.get(kennung).knoten.classList.add("voll", "fest");
      raster.appendChild(jeKennung.get(kennung).knoten);
    });
    const gelegt = [];

    reihenfolge.forEach((kennung) => {
      const karte = jeKennung.get(kennung);
      if (!karte) return;
      const istVersteckt = versteckt.has(kennung);
      if (istVersteckt && !this._anordnen) return;
      // Breiter als die gewählte Spaltenzahl legte das Raster eine zusätzliche Spalte an.
      const hoechstens = spalten > 0 ? Math.min(BREITE_MAX, spalten) : BREITE_MAX;
      const breite = Math.max(1, Math.min(hoechstens, breiten[kennung] || karte.breite || 1));
      // Daran findet ein Sprung aus der Hilfe die Karte.
      karte.knoten.dataset.kartenkennung = kennung;
      const knoten = this._anordnen
        ? this._anordner(karte, breite, istVersteckt, reihenfolge, nachArt)
        : karte.knoten;
      knoten.style.setProperty("--breite", String(breite));
      // Eine Karte mit `voll` nimmt die ganze Zeile, bis jemand ihre Breite selbst wählt.
      const voll = karte.voll && !breiten[kennung];
      if (voll) knoten.classList.add("voll");
      raster.appendChild(knoten);
      gelegt.push({ id: kennung, knoten, breite: voll ? Infinity : breite, dehnt: !!karte.dehnt, zeitweise: !!karte.zeitweise, hoehen: new Map() });
    });
    // Nur Übersicht und Wartung stapeln; beim Anordnen wirken Ziehen und Pfeile im gleichmäßigen Raster.
    if (GESTAPELTE_REITER.has(this._reiter) && !this._anordnen && this._stapelRaster) {
      this._stapelRaster.push({ raster, karten: gelegt, fest: spalten, spalte: spalte || RASTER_SPALTE });
    }

    // Eine Karte, die nur zeitweise erscheint, ersetzt den Leertext erst, wenn sie zu sehen ist.
    if (gelegt.every((karte) => karte.zeitweise)) {
      const reiter = REITER.find((r) => r.schluessel === this._reiter);
      const leer = this._karte(reiter ? reiter.titel : "HeatNexus");
      leer.appendChild(this._hinweisKnoten(leerText));
      raster.appendChild(leer);
      if (gelegt.length) this._bindungen.push(() => (leer.hidden = gelegt.some((karte) => !karte.knoten.hidden)));
    }
    return raster;
  }

  /** Nach dem Einhängen: die Karten stapeln und beobachten, denn Karten finden ihre Höhe oft erst später. */
  _stapelBeginnen() {
    if (typeof ResizeObserver !== "function" || !this._stapelRaster.length) return;
    const { signal } = this._aufbauAbbruch;
    // Alle Raster des Reiters bekommen dieselbe Spaltenzahl und damit eine gemeinsame Lage.
    const stapel = { teile: this._stapelRaster, lage: null, halten: false };
    let wartet = false;
    let zuletzt = 0;
    const nachsehen = () => {
      wartet = false;
      if (signal.aborted) return;
      zuletzt = Date.now();
      this._stapelNachsehen(stapel);
      beobachten();
    };
    // Gerechnet wird gesammelt im nächsten Bild; im Rückruf selbst entstünde eine Schleife.
    const beobachter = new ResizeObserver(() => {
      if (wartet) return;
      wartet = true;
      const rest = zuletzt + STAPEL_TAKT_MS - Date.now();
      if (rest > 0) this._zeitgeber(() => requestAnimationFrame(nachsehen), rest);
      else requestAnimationFrame(nachsehen);
    });
    // Eine gestreckte Karte bleibt beim Schrumpfen gleich hoch; das zeigen nur ihre Teile.
    const beobachtet = new Set();
    const beobachten = () => stapel.teile
      .flatMap(({ raster, karten }) => [raster, ...karten.flatMap(({ knoten }) => [knoten, ...knoten.children])])
      .filter((element) => !beobachtet.has(element))
      .forEach((element) => {
        beobachtet.add(element);
        beobachter.observe(element);
      });
    signal.addEventListener("abort", () => beobachter.disconnect());
    this._stapelSetzen(stapel);
    beobachten();
  }

  /** Neu stapeln, wenn sich die Breite eines Rasters, die Höhe einer Karte oder ihr Klappstand geändert hat. */
  _stapelNachsehen(stapel) {
    if (stapel.teile.some(({ raster }) => !raster.clientWidth)) return;
    let geaendert = false;
    stapel.teile.forEach((teil) => {
      const neueBreite = teil.raster.clientWidth !== teil.breite;
      teil.raster.classList.add("misst");
      teil.karten.forEach((karte) => {
        const geklappt = klappstand(karte.knoten) !== karte.klappstand;
        if (geklappt && stapel.lage) {
          stapelHalten(stapel.lage, karte.id);
          stapel.halten = true;
        }
        if (!neueBreite && !geklappt && this._stapelHoehe(karte.knoten) === karte.gemessen) return;
        karte.hoehen.clear();
        geaendert = true;
      });
      teil.raster.classList.remove("misst");
    });
    if (geaendert) this._stapelSetzen(stapel);
  }

  /** Eine Lage für alle Raster rechnen und setzen; mit einer Spalte oder ohne messbare Höhe bleibt das Raster, wie es ist. */
  _stapelSetzen(stapel) {
    const { teile } = stapel;
    teile.forEach((teil) => this._stapelVermessen(teil));
    // In der Wartung füllen die zugeklappten Karten die Lücken neben der Pflege.
    const eingereiht = this._reiter === "wartung";
    const gruppen = teile.map(({ raster, karten, innen }) => {
      const pixel = (breite, spalten) => Math.floor(((innen + STAPEL_LUECKE) * breite) / spalten - STAPEL_LUECKE);
      const jeKennung = new Map(karten.map((karte) => [karte.id, karte]));
      const hoeheVon = (id, breite, spalten) => {
        const { knoten, hoehen } = jeKennung.get(id);
        const weite = pixel(breite, spalten);
        if (!hoehen.has(weite)) hoehen.set(weite, this._stapelHoehe(knoten, weite));
        return hoehen.get(weite);
      };
      raster.classList.add("misst");
      return {
        karten: karten
          .filter(({ knoten }) => knoten.getClientRects().length)
          .map(({ id, knoten, breite, dehnt }) => ({ id, breite, dehnt, eingereiht, zu: !klappstand(knoten).includes("auf") })),
        hoeheVon,
      };
    });
    const spalten = Math.min(...teile.map((teil) => teil.spalten));
    // Bis die Auswertung geladen ist, füllt sich „Im Blick“ noch; so lange zählt die stehende Lage nicht.
    const bisher = stapel.vorlaeufig && !stapel.halten ? null : stapel.lage;
    const lage = spalten > 1 && gruppen.some(({ karten }) => karten.length)
      ? stapelWaehlen(gruppen, spalten, { fest: teile[0].fest > 0, bisher, halten: stapel.halten })
      : null;
    const gilt = !!lage && gruppen.every(({ hoeheVon }, nr) =>
      lage.raster[nr].plaetze.every(({ id, breite }) => hoeheVon(id, breite, lage.spalten) > 0));
    // Eine andere Verteilung beginnt ohne die Rücksicht auf eine frühere Klappkarte.
    if (!gilt || !stapel.lage || lage.raster[0].reihen !== stapel.lage.raster[0].reihen) stapel.halten = false;
    stapel.lage = gilt ? lage : null;
    stapel.vorlaeufig = this._befund === undefined;
    teile.forEach(({ raster, karten }, nr) => {
      if (gilt) this._stapelZeichnen(raster, karten, lage.raster[nr].plaetze, lage.spalten);
      raster.classList.toggle("gestapelt", gilt);
      // Was jetzt an seinem Platz steht, ist der Vergleich für das nächste Mal.
      karten.forEach((karte) => {
        schaubilder(karte.knoten).forEach((bild) => bild.einpassen());
        karte.gemessen = this._stapelHoehe(karte.knoten);
        karte.klappstand = klappstand(karte.knoten);
      });
      raster.classList.remove("misst");
      raster.style.minHeight = "";
    });
  }

  /** Breite und mögliche Spalten eines Rasters lesen. Seine Höhe steht bis zum Ende des Messens fest, sonst rollt die Seite nach oben. */
  _stapelVermessen(teil) {
    const { raster } = teil;
    raster.style.minHeight = `${raster.getBoundingClientRect().height}px`;
    const stil = getComputedStyle(raster);
    teil.breite = raster.clientWidth;
    teil.innen = teil.breite - Number.parseFloat(stil.paddingLeft) - Number.parseFloat(stil.paddingRight);
    // Gezählt wird nicht am Raster: Eine breite Karte hängt ihm Spalten an, die nicht hineinpassen.
    const passen = teil.fest || Math.floor((teil.innen + STAPEL_LUECKE) / (teil.spalte + STAPEL_LUECKE));
    teil.spalten = teil.breite > 0 && stil.gridTemplateColumns.includes(" ") ? passen : 1;
  }

  /** Die Plätze als Linien und Flächen an das CSS-Raster geben; die Reihenfolge im Dokument bleibt. */
  _stapelZeichnen(raster, karten, plaetze, spalten) {
    const linien = [...new Set(plaetze.flatMap((platz) => [platz.oben, platz.oben + platz.hoehe]))].sort((a, b) => a - b);
    raster.style.setProperty("--stapel-spalten", String(spalten));
    // Mindesthöhen: Wächst eine Karte, rückt der Rest nach, statt überdeckt zu werden.
    raster.style.setProperty("--stapel-zeilen", linien.slice(1).map((linie, nr) => `minmax(${linie - linien[nr]}px, auto)`).join(" "));
    plaetze.forEach((platz) => {
      const [von, bis] = [platz.oben, platz.oben + platz.hoehe].map((linie) => linien.indexOf(linie) + 1);
      karten.find((karte) => karte.id === platz.id).knoten.style
        .setProperty("--stapel-platz", `${von} / ${platz.spalte + 1} / ${bis} / ${platz.spalte + platz.breite + 1}`);
    });
  }

  /** Die eigene Höhe einer Karte in ganzen Pixeln, auf Wunsch bei einer anderen Breite. */
  _stapelHoehe(knoten, breite = 0) {
    if (breite) Object.assign(knoten.style, { position: "absolute", width: `${breite}px` });
    const zurueck = breite ? schaubilder(knoten).map((bild) => bild.proben()) : [];
    const hoehe = Math.ceil(knoten.getBoundingClientRect().height);
    zurueck.forEach((loesen) => loesen());
    if (breite) Object.assign(knoten.style, { position: "", width: "" });
    return hoehe;
  }

  /** Die Zahl der Spalten, die nebeneinander passen, ans Raster geben; breitere Karten legten sonst eine leere Spalte an. */
  _spaltenMessen(raster) {
    if (typeof ResizeObserver !== "function") return;
    let zuletzt = 0;
    const beobachter = new ResizeObserver(() => {
      if (!raster.clientWidth || raster.clientWidth === zuletzt) return;
      zuletzt = raster.clientWidth;
      raster.style.setProperty("--raster-passt", "1");
      raster.style.setProperty("--raster-passt", String(getComputedStyle(raster).gridTemplateColumns.split(" ").length));
    });
    beobachter.observe(raster);
    this._aufbauAbbruch?.signal.addEventListener("abort", () => beobachter.disconnect());
  }

  /**
   * Eine Karte im Anordnen-Modus: Griffleiste oben, Karte darunter.
   *
   * Gezogen wird mit der Maus, verschoben auch mit den Pfeiltasten – am
   * Tablet vor dem Kessel ist Ziehen unzuverlässig, und ohne Tasten käme man
   * mit der Tastatur gar nicht weiter.
   */
  _anordner(karte, breite, istVersteckt, reihenfolge, nachArt) {
    const huelle = document.createElement("div");
    huelle.className = istVersteckt ? "anordner versteckt" : "anordner";
    huelle.dataset.kennung = karte.id;

    const griff = document.createElement("div");
    griff.className = "anordner-griff";
    griff.appendChild(this._symbolKnoten("mdi:drag"));

    const name = document.createElement("div");
    name.className = "name";
    name.textContent = karte.titel || karte.id;
    griff.appendChild(name);

    // Gesperrt ist eine Richtung, in der ein Schritt nichts verändert.
    const fest = (richtung) => this._schritt(reihenfolge, karte.id, richtung, nachArt) === reihenfolge;
    griff.appendChild(
      this._griffTaste("vor", "mdi:chevron-left", "Nach vorn", karte, fest(-1), () => this._verschieben(karte.id, -1, nachArt))
    );
    griff.appendChild(
      this._griffTaste("nach", "mdi:chevron-right", "Nach hinten", karte, fest(1), () => this._verschieben(karte.id, 1, nachArt))
    );

    // Breite: schmaler, Anzeige, breiter. Vorher lief eine einzige Taste im
    // Kreis – wer einmal zu weit klickte, musste bis 4× durch und wieder von
    // vorn.
    const grenze = Math.min(Number(this._reiterAnordnung().spalten) || BREITE_MAX, BREITE_MAX);
    griff.appendChild(
      this._griffTaste("schmaler", "mdi:minus", "Schmaler", karte, breite <= 1, () =>
        this._breiteAendern(karte.id, breite - 1)
      )
    );
    const breitenwert = document.createElement("div");
    breitenwert.className = "breite";
    breitenwert.textContent = `${breite}×`;
    breitenwert.title = this._t("Breite in Spalten");
    griff.appendChild(breitenwert);
    griff.appendChild(
      this._griffTaste("breiter", "mdi:plus", "Breiter", karte, breite >= grenze, () =>
        this._breiteAendern(karte.id, breite + 1)
      )
    );

    griff.appendChild(
      this._griffTaste(
        "auge",
        istVersteckt ? "mdi:eye-off-outline" : "mdi:eye-outline",
        istVersteckt ? "Wieder einblenden" : "Ausblenden",
        karte,
        false,
        () => this._sichtbarkeitUmschalten(karte.id, karte.umfasst)
      )
    );

    huelle.append(griff, karte.knoten);
    this._ziehenVerdrahten(huelle, griff, karte.id, nachArt);
    return huelle;
  }

  _griffTaste(art, symbol, beschriftung, karte, gesperrt, beiKlick) {
    const taste = document.createElement("button");
    taste.type = "button";
    taste.title = this._t(beschriftung);
    taste.setAttribute("aria-label", `${this._t(beschriftung)}: ${this._t(karte.titel || karte.id)}`);
    taste.dataset.griff = art;
    taste.disabled = !!gesperrt;
    taste.appendChild(this._symbolKnoten(symbol));
    taste.addEventListener("click", (ereignis) => {
      beiKlick();
      if (ereignis.detail === 0) this._griffFokus(karte.id, art);
    });
    return taste;
  }

  /** Nach dem Neuzeichnen folgt der Fokus der Tastatur der Karte oder dem Reiter an die neue Stelle. */
  _griffFokus(kennung, art) {
    const alle = [".anordner", ".rahmen"].flatMap((wahl) => [...this.shadowRoot.querySelectorAll(wahl)]);
    const huelle = alle.find((knoten) => knoten.dataset.kennung === kennung);
    const taste = (gesucht) => huelle && huelle.querySelector(`[data-griff="${gesucht}"]`);
    const ziel = [taste(art), taste(GEGENTASTE[art])].find((knoten) => knoten && !knoten.disabled);
    if (!ziel) return;
    ziel.focus();
    // Der Neuaufbau hat den Fokus womöglich schon ohne Rollen gesetzt. Erst die Karte, dann ihre Taste, ohne Animation.
    [huelle, ziel].forEach((knoten) => knoten.scrollIntoView && knoten.scrollIntoView({ block: "nearest", inline: "nearest" }));
  }

  /** Ziehen und Ablegen: der schnelle Weg für die Maus. */
  _ziehenVerdrahten(huelle, griff, kennung, nachArt) {
    huelle.draggable = true;
    // Nur am Griff anfassen: Sonst startete jeder Klick in der Karte – etwa
    // auf ein Auswahlfeld – einen Ziehvorgang.
    huelle.addEventListener("dragstart", (ereignis) => {
      if (!griff.contains(ereignis.target) && ereignis.target !== huelle) {
        ereignis.preventDefault();
        return;
      }
      this._gezogen = kennung;
      huelle.classList.add("gezogen");
      ereignis.dataTransfer.effectAllowed = "move";
      // Firefox startet ohne gesetzte Nutzlast gar nicht erst.
      ereignis.dataTransfer.setData("text/plain", kennung);
    });
    huelle.addEventListener("dragend", () => {
      this._gezogen = null;
      huelle.classList.remove("gezogen");
    });
    huelle.addEventListener("dragover", (ereignis) => {
      if (!this._gezogen || this._gezogen === kennung) return;
      ereignis.preventDefault();
      ereignis.dataTransfer.dropEffect = "move";
      const feld = huelle.getBoundingClientRect();
      const davor = ereignis.clientX < feld.left + feld.width / 2;
      huelle.classList.toggle("ziel-vor", davor);
      huelle.classList.toggle("ziel-nach", !davor);
    });
    huelle.addEventListener("dragleave", () => {
      huelle.classList.remove("ziel-vor", "ziel-nach");
    });
    huelle.addEventListener("drop", (ereignis) => {
      ereignis.preventDefault();
      const davor = huelle.classList.contains("ziel-vor");
      huelle.classList.remove("ziel-vor", "ziel-nach");
      const gezogen = this._gezogen;
      this._gezogen = null;
      if (gezogen && gezogen !== kennung) this._ablegen(gezogen, kennung, davor, nachArt);
    });
  }

  /** Eine Karte vor oder hinter eine andere setzen. */
  _ablegen(kennung, ziel, davor, nachArt) {
    this._ordnungAendern(
      (reihenfolge) => (nachArt ? artAblegen : ablegen)(reihenfolge, kennung, ziel, davor),
      nachArt
    );
  }

  /** Eine Karte um einen Platz verschieben. */
  _verschieben(kennung, richtung, nachArt) {
    this._ordnungAendern((reihenfolge) => this._schritt(reihenfolge, kennung, richtung, nachArt), nachArt);
  }

  /**
   * Die Reihenfolge ändern.
   *
   * Die sichtbaren Karten bestimmen die neue Reihenfolge, aber sie sind nicht
   * alles: Unter „Alle" zeigt der Reiter nur die Karten *einer* Anlage, und
   * die Kennungen der anderen dürfen dabei nicht aus dem Speicher fallen. Was
   * gerade nicht auf dem Bildschirm steht, wird deshalb wieder eingefügt –
   * dort, wo es vorher stand.
   */
  _ordnungAendern(aenderung, nachArt = false) {
    const anordnung = this._reiterAnordnung();
    const sichtbar = this._sichtbareKennungen();
    const alt = anordnung.ordnung || [];
    // Nach Art geordnet weicht die Anzeige von der gespeicherten Folge ab; geschoben wird, was zu sehen ist.
    const neu = aenderung(nachArt ? sichtbar : ordnungAnwenden(sichtbar, alt));
    this._anordnungSetzen({ ...anordnung, ordnung: reihenfolgeMischen(neu, alt) });
  }

  /**
   * Die Kennungen der Karten, die dieser Reiter gerade zeigt.
   *
   * Unter „Alle" steht jede Kartenart einmal je Anlage auf dem Bildschirm –
   * „Kessel" also zweimal. Die Reihenfolge gilt aber für alle Anlagen
   * gemeinsam, deshalb zählt jede Kennung nur einmal.
   */
  _sichtbareKennungen() {
    const kennungen = [];
    this.shadowRoot.querySelectorAll(".anordner").forEach((knoten) => {
      if (!kennungen.includes(knoten.dataset.kennung)) kennungen.push(knoten.dataset.kennung);
    });
    return kennungen;
  }

  _breiteAendern(kennung, breite) {
    const anordnung = this._reiterAnordnung();
    const grenze = Math.min(Number(anordnung.spalten) || BREITE_MAX, BREITE_MAX);
    const neu = Math.max(1, Math.min(grenze, breite));
    this._anordnungSetzen({
      ...anordnung,
      breite: { ...(anordnung.breite || {}), [kennung]: neu },
    });
  }

  /** Eine Karte aus- oder einblenden; `umfasst` nennt die Kennungen weiterer Karten, die in ihr stehen. */
  _sichtbarkeitUmschalten(kennung, umfasst = []) {
    const anordnung = this._reiterAnordnung();
    const versteckt = new Set(anordnung.versteckt || []);
    const vorwahl = kennung.slice(0, kennung.lastIndexOf("|") + 1);
    const zeigen = versteckt.has(kennung);
    [kennung, ...umfasst.map((id) => vorwahl + id)].forEach((id) => (zeigen ? versteckt.delete(id) : versteckt.add(id)));
    this._anordnungSetzen({ ...anordnung, versteckt: [...versteckt] });
  }

  _spaltenSetzen(spalten) {
    this._anordnungSetzen({ ...this._reiterAnordnung(), spalten });
  }

  /** Eine geänderte Anordnung übernehmen, anzeigen und sichern. */
  _anordnungSetzen(anordnung) {
    if (this._anordnungGesperrt()) return;
    const reiter = this._reiter;
    this._anordnung = { ...this._anordnung, [reiter]: anordnung };
    this._gebaut = false;
    this._zeichnenAnOrt();
    this._anordnungSichern(reiter, anordnung);
  }

  /**
   * Die Anordnung speichern – gesammelt, nicht bei jedem Klick.
   *
   * Beim Ziehen entstehen mehrere Änderungen kurz hintereinander; jede
   * einzeln zu schreiben hieße, die Platte für dieselbe Liste mehrfach
   * anzufassen.
   */
  _anordnungSichern(reiter, anordnung) {
    this._andererReiterZuerst(reiter);
    if (this._speicherAuftrag) this._zeitgeberLoesen(this._speicherAuftrag);
    this._speicherNutzlast = { reiter, anordnung };
    this._speicherAuftrag = this._zeitgeber(() => this._anordnungSchreiben(), SPEICHERN_MS, true);
  }

  /** Wartet noch die Anordnung eines anderen Reiters, geht sie sofort hinaus; sonst verdrängte die neue sie. */
  _andererReiterZuerst(reiter) {
    if (this._speicherNutzlast && this._speicherNutzlast.reiter !== reiter) return this._anordnungSchreiben();
    return null;
  }

  /** Schreibt den wartenden Speicherauftrag sofort; ohne Auftrag geschieht nichts. */
  async _anordnungSchreiben() {
    const nutzlast = this._speicherNutzlast;
    if (this._speicherAuftrag) this._zeitgeberLoesen(this._speicherAuftrag);
    this._speicherAuftrag = null;
    this._speicherNutzlast = null;
    if (!nutzlast || !this._hass) return;
    try {
      await this._hass.callWS({ type: "heatnexus/anordnung/setzen", ...nutzlast });
    } catch (err) {
      console.warn("HeatNexus: Anordnung konnte nicht gespeichert werden", err);
      this._melden("Die Anordnung konnte nicht gespeichert werden.");
    }
  }

  _anordnenUmschalten() {
    this._anordnen = !this._anordnen;
    this._gebaut = false;
    this._zeichnenAnOrt();
  }

  /** Die Leiste, die im Anordnen-Modus über dem Raster steht. */
  _anordnenLeiste() {
    const leiste = document.createElement("div");
    leiste.className = "anordnen-leiste";

    const titel = document.createElement("div");
    titel.className = "titel";
    titel.textContent = this._t("Anordnung");
    leiste.appendChild(titel);

    const hinweis = document.createElement("div");
    hinweis.className = "hinweis";
    hinweis.textContent =
      "Karten am Griff ziehen, in der Breite ändern oder ausblenden; dazu die " +
      "Spaltenzahl. Das gilt nur für dich und nur für diesen Reiter. Farben und " +
      "Kopfzeile stehen unter „Darstellung“ im Werkzeugmenü.";
    leiste.appendChild(hinweis);

    const wahl = document.createElement("div");
    wahl.className = "spaltenwahl";
    wahl.setAttribute("role", "group");
    wahl.setAttribute("aria-label", this._t("Spaltenzahl"));
    const jetzt = Number(this._reiterAnordnung().spalten) || 0;
    [
      { wert: 0, name: "Auto" },
      { wert: 1, name: "1" },
      { wert: 2, name: "2" },
      { wert: 3, name: "3" },
      { wert: 4, name: "4" },
    ].forEach(({ wert, name }) => {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.textContent = name;
      taste.title = [this._t("So viele Spalten, wie nebeneinander passen"), this._t("1 Spalte")][wert] || this._tMit("{n} Spalten", { n: wert });
      taste.setAttribute("aria-pressed", String(wert === jetzt));
      taste.addEventListener("click", () => this._spaltenSetzen(wert));
      wahl.appendChild(taste);
    });
    const spalten = document.createElement("div");
    spalten.className = "spalten-feld";
    const spaltenName = document.createElement("span");
    spaltenName.className = "wahl-name";
    spaltenName.textContent = this._t("Spalten");
    spalten.append(spaltenName, wahl);
    leiste.appendChild(spalten);

    const fertig = document.createElement("button");
    fertig.type = "button";
    fertig.className = "anordnen-taste fertig";
    fertig.appendChild(this._symbolKnoten("mdi:check"));
    const fertigText = document.createElement("span");
    fertigText.textContent = this._t("Fertig");
    fertig.appendChild(fertigText);
    fertig.addEventListener("click", () => this._anordnenUmschalten());
    leiste.appendChild(fertig);

    // Das Zurücksetzen steckt hinter dem Menü und hinter einer Rückfrage.
    // Als Taste in der Leiste läge es neben „Fertig" – und ein Fehlgriff
    // dort wirft eine ganze Anordnung weg, die niemand wiederherstellen kann.
    const mehr = document.createElement("button");
    mehr.type = "button";
    mehr.className = "anordnen-taste mehr";
    mehr.title = this._t("Standard wiederherstellen");
    mehr.setAttribute("aria-label", this._t("Standard wiederherstellen"));
    mehr.appendChild(this._symbolKnoten("mdi:dots-vertical"));
    mehr.addEventListener("click", () => this._anordnenMenue());
    leiste.appendChild(mehr);

    return leiste;
  }

  /** Das Menü hinter „⋮": den Standard für diesen oder alle Reiter wiederherstellen, jeweils mit Rückfrage. */
  _anordnenMenue() {
    const reiterName = this._t((REITER.find((r) => r.schluessel === this._reiter) || {}).titel || "Reiter");
    this._menueDialog("Standard wiederherstellen", [
      {
        titel: this._tMit("Nur „{reiter}“ zurücksetzen", { reiter: reiterName }),
        symbol: "mdi:restore",
        frage: [
          this._tMit("Die eigene Anordnung des Reiters „{reiter}“ verwerfen und zur Standardanordnung zurückgehen?", { reiter: reiterName }),
          ...(MIT_DEM_REITER[this._reiter] || []).includes("schnellzugriff")
            ? [this._t("Schnellzugriff, „Im Blick“ und Systemstatus zeigen danach wieder den Standard.")]
            : [],
        ].join(" "),
        tun: () => this._zuruecksetzen(this._reiter),
      },
      {
        titel: "Alle Reiter zurücksetzen",
        symbol: "mdi:restore-alert",
        frage:
          "Die eigene Anordnung aller Reiter verwerfen? Reihenfolge, Breiten, ausgeblendete Karten, " +
          "Spaltenzahl und die Wahl für Schnellzugriff und „Im Blick“ gehen dabei verloren. Die Darstellung bleibt.",
        tun: () => this._zuruecksetzen(null),
      },
    ]);
  }

  async _zuruecksetzen(reiter) {
    if (reiter) this._andererReiterZuerst(reiter);
    if (this._speicherAuftrag) {
      this._zeitgeberLoesen(this._speicherAuftrag);
      this._speicherAuftrag = null;
      this._speicherNutzlast = null;
    }
    // Wie am Server gehen die Einstellungen eines Reiters mit ihm zurück; die Darstellung bleibt.
    const reiterliste = reiter ? [reiter] : REITER.map((r) => r.schluessel);
    const mitReiter = new Set(reiterliste.flatMap((r) => MIT_DEM_REITER[r] || []));
    const rest = { ...this._anordnung };
    reiterliste.forEach((r) => delete rest[r]);
    if (rest.einstellungen) rest.einstellungen = Object.fromEntries(Object.entries(rest.einstellungen).filter(([k]) => !mitReiter.has(k)));
    this._anordnung = rest;
    this._gebaut = false;
    this._zeichnen();
    try {
      await this._hass.callWS({
        type: "heatnexus/anordnung/zuruecksetzen",
        ...(reiter ? { reiter } : {}),
      });
    } catch (err) {
      console.warn("HeatNexus: Anordnung konnte nicht zurückgesetzt werden", err);
      this._melden("Die Anordnung konnte nicht zurückgesetzt werden.");
    }
  }

  /**
   * Ein kleines Menüfenster; jeder Eintrag stellt vor der Tat seine Rückfrage.
   *
   * Bewusst dieselben Klassen wie die übrigen Fenster – und bewusst nicht
   * `window.confirm`: Der blockiert den Browser und sieht in Home Assistant
   * wie ein Fremdkörper aus.
   */
  _menueDialog(titel, eintraege) {
    const schleier = document.createElement("div");
    schleier.className = "schleier";
    const dialog = document.createElement("div");
    dialog.className = "dialog";

    const ueberschrift = document.createElement("h3");
    ueberschrift.className = "dialog-titel";
    ueberschrift.textContent = titel;
    dialog.appendChild(ueberschrift);

    let weg = () => {};

    eintraege.forEach((eintrag) => {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "anordnen-taste";
      taste.style.width = "100%";
      taste.style.marginTop = "10px";
      taste.appendChild(this._symbolKnoten(eintrag.symbol));
      const text = document.createElement("span");
      text.textContent = eintrag.titel;
      taste.appendChild(text);
      taste.addEventListener("click", async () => {
        // Zweiter Schritt: erst die Rückfrage, dann die Tat.
        if (!(await this._bestaetigen(eintrag.titel, eintrag.frage, null, { art: "verwerfen" }))) return;
        weg();
        eintrag.tun();
      });
      dialog.appendChild(taste);
    });

    const leiste = document.createElement("div");
    leiste.className = "dialog-leiste";
    const schliessen = document.createElement("button");
    schliessen.type = "button";
    schliessen.className = "dialog-taste";
    schliessen.textContent = this._t("Schließen");
    leiste.appendChild(schliessen);
    dialog.appendChild(leiste);

    schleier.appendChild(dialog);
    weg = this._dialogOeffnen(schleier, { fokus: schliessen });
    schliessen.addEventListener("click", weg);
  }
  };
