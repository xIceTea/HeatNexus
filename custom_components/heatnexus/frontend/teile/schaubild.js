/**
 * Das Anlagenschaubild in der Übersicht.
 *
 * Die Zeichnung kommt fertig als SVG aus der Integration (`schema.py`); hier
 * werden die Live-Werte daraufgesetzt und die Pumpen in Bewegung gebracht.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { BESCHRIFTUNG, STRANGGROESSEN, farbenUmstellen, schaubildAdresse, schaubildSchluessel } from "../ordnung.js";
import { SchaubildAutomatikMixin } from "./schaubildautomatik.js";
import { SchaubildWerteMixin } from "./schaubildwerte.js";
import { HOEHE, MODUL, RAND, nurNamen, ohneNamen, reihenPlanen, teilAn, teileAus } from "./strang.js";
import { mitBindestrich } from "./werte.js";

/** Wo eine Temperatur auf der Skala `kalt` bis `heiss` steht, 0 bis 1. */
const waermeanteil = (grad, { kalt, heiss }) => {
  const spanne = Number(heiss) - Number(kalt);
  return spanne > 0 ? Math.max(0, Math.min(1, (grad - Number(kalt)) / spanne)) : 0;
};

export const SchaubildMixin = (Basis) =>
  class extends SchaubildAutomatikMixin(SchaubildWerteMixin(Basis)) {
  // -------------------------------------------------------------------
  // Schaubild
  // -------------------------------------------------------------------
  /**
   * Welcher Farbsatz gezeigt wird.
   *
   * `auto` folgt Home Assistant; ohne dessen Auskunft bleibt es beim dunklen
   * Satz, denn ein falsch geratenes Hell fiele stärker auf.
   */
  _schemaBild(anlage, svg = anlage.schema_svg) {
    const farben = anlage.schema_farben || {};
    let bild = farbenUmstellen(svg, farben[this._farbsatzGilt()]);
    // Eine eigene Schriftfarbe gilt auch für die Namen der Anlagenteile in der Zeichnung.
    const schrift = this._beschriftung().schrift;
    if (schrift && bild) bild = bild.replace(/(<text data-teil="\d+"[^>]*? fill=")[^"]*/g, `$1${schrift}`);
    return schaubildAdresse(bild);
  }

  /**
   * Die Farben der Beschriftung, soweit sie vom ausgelieferten Stand abweichen.
   * Ohne Darstellung zeichnet das Bild wie ausgeliefert.
   */
  _beschriftung() {
    if (typeof this._stilwahl !== "function") return {};
    const wahl = (schluessel) => this._stilwahl(schluessel);
    const abweichend = (schluessel) => wahl(schluessel) !== BESCHRIFTUNG[schluessel];
    const ergebnis = {};
    if (abweichend("beschriftung_grund") || abweichend("beschriftung_deckkraft")) {
      ergebnis.grund = `color-mix(in srgb, ${wahl("beschriftung_grund")} ${wahl("beschriftung_deckkraft")}%, transparent)`;
    }
    if (abweichend("beschriftung_schrift")) ergebnis.schrift = wahl("beschriftung_schrift");
    return ergebnis;
  }

  /** Wie groß die Marken im Schaubild stehen: nach der Darstellung. Die Karte überschreibt das. */
  _schriftmass() {
    return this._werteFaktor();
  }

  /** Ob die Pumpen als Marke im Bild stehen. Die Karte darf sie abwählen. */
  _zeigtPumpen() {
    return true;
  }

  /** Ob der Mischer im Bild steht. Die Karte darf ihn abwählen. */
  _zeigtMischer() {
    return true;
  }

  /** Überschrift über dem Bild. Die Karte setzt eine eigene oder gar keine. */
  _bildtitel() {
    return "Anlagenübersicht";
  }

  /** Satz und Fassung, die gerade gelten; „Automatisch“ folgt dem Erscheinungsbild. */
  _farbsatzGilt() {
    return schaubildSchluessel(this._farbsatz(), this._helligkeit(), this._dunkelModus());
  }

  /** Ob Home Assistant dunkel steht; ohne Auskunft bleibt es offen, und es gilt Dunkel. */
  _dunkelModus() {
    const themen = this._hass && this._hass.themes;
    return themen ? themen.darkMode : undefined;
  }

  /**
   * Eine Grundfarbe im gerade geltenden Satz.
   *
   * Die Überlagerungen liegen über dem Bild und erben dessen Farben nicht;
   * sie müssen denselben Austausch mitmachen.
   */
  _farbe(anlage, rolle) {
    const dunkel = (anlage.schema_grundfarben || {})[rolle];
    if (!dunkel) return null;
    const tabelle = (anlage.schema_farben || {})[this._farbsatzGilt()];
    return (tabelle && tabelle[dunkel]) || dunkel;
  }

  /** Die Schichtung des Puffers aus seinen Fühlern färben; der Tooltip nennt die Werte. */
  _pufferFaerben(anlage, eintrag, koerper) {
    const oben = this._zahl(eintrag.oben);
    // Der Boiler meldet nur einen Istwert – dann bleibt `unten` leer und
    // der Inhalt wird gleichmäßig eingefärbt.
    const unten = eintrag.unten ? this._zahl(eintrag.unten) : null;
    const geschichtet = eintrag.unten !== null && eintrag.unten !== undefined;
    const da = oben !== null && (!geschichtet || unten !== null);
    koerper.classList.toggle("da", da);
    if (!da) {
      // Zurück auf den neutralen Verlauf. Ohne das bliebe die letzte
      // Färbung stehen und behauptete Messwerte, die es nicht gibt.
      koerper.style.background = eintrag.grund;
      koerper.title = this._tMit("{titel} – kein Fühlerwert", { titel: eintrag.titel });
      return;
    }
    const farbe = (grad) => {
      const anteil = waermeanteil(grad, eintrag);
      return `color-mix(in oklab, ${this._farbe(anlage, "warm")} ${Math.round(
        anteil * 100
      )}%, ${this._farbe(anlage, "kalt")})`;
    };
    if (!geschichtet) {
      koerper.style.background = farbe(oben);
      koerper.title = `${eintrag.titel} – ${mitBindestrich(this._text(eintrag.oben))}`;
      return;
    }
    // Die Haltepunkte liegen auf den gezeichneten Dämmnähten: Der
    // Speicherkörper reicht von y=116 bis y=296, die drei Nähte sitzen
    // bei 168, 206 und 244 – also bei 29 %, 50 % und 71 %. Der obere
    // Fühler beherrscht alles bis zur ersten Naht, der untere alles ab
    // der dritten, dazwischen liegt die Sprungschicht mittig auf der
    // mittleren. Vorher endete der obere Bereich bei 30 % und die
    // Mischfarbe saß bei 62 % – beides zwischen den Nähten, und genau
    // das ließ die Färbung gegenüber der Zeichnung verrutscht aussehen.
    // Ein gemessener mittlerer Fühler ersetzt den Mittelwert auf der mittleren Naht.
    const mitte = eintrag.mitte ? this._zahl(eintrag.mitte) : null;
    koerper.style.background =
      `linear-gradient(to bottom, ${farbe(oben)} 0%, ${farbe(oben)} 29%, ` +
      `${farbe(mitte ?? (oben + unten) / 2)} 50%, ${farbe(unten)} 71%, ${farbe(unten)} 100%)`;
    koerper.title = this._pufferTitel(eintrag, mitte !== null);
  }

  /** Der Tooltip des Puffers: seine Fühler und, wo gemeldet, der Beladegrad. */
  _pufferTitel(eintrag, mitMitte) {
    const werte = {
      titel: eintrag.titel,
      oben: mitBindestrich(this._text(eintrag.oben)),
      mitte: mitMitte ? mitBindestrich(this._text(eintrag.mitte)) : "",
      unten: mitBindestrich(this._text(eintrag.unten)),
    };
    const titel = mitMitte
      ? this._tMit("{titel}: oben {oben}, Mitte {mitte}, unten {unten}", werte)
      : this._tMit("{titel}: oben {oben}, unten {unten}", werte);
    if (!eintrag.beladegrad || !this._hatWert(eintrag.beladegrad)) return titel;
    return `${titel}, ${this._tMit("Beladegrad {wert}", { wert: mitBindestrich(this._text(eintrag.beladegrad)) })}`;
  }

  /**
   * Ob ein Speicher gerade geladen oder entnommen wird.
   *
   * Die Ladepumpe allein genügt nicht: Sie läuft auch, wenn der Kessel direkt
   * in einen Heizkreis fährt. Maßgeblich ist der untere Fühler – dort holt die
   * Pumpe ihr Wasser, und alles darüber trägt Wärme in den Speicher ein.
   */
  _speicherzustand(eintrag) {
    // Bei mehreren Erzeugern genügt einer, der wärmer ist. Bis 1.17 steht im gemerkten Aufbau ein einzelner Text.
    const erzeuger = [eintrag.kessel].flat();
    // Der untere Fühler ist der Bezug; ohne ihn bleibt der obere als Rückfall.
    const bezug = eintrag.unten
      ? this._zahl(eintrag.unten)
      : eintrag.oben
        ? this._zahl(eintrag.oben)
        : null;
    const waermer = (fuehler) => {
      const werte = fuehler.filter(Boolean).map((e) => this._zahl(e)).filter((wert) => wert !== null);
      return !werte.length || bezug === null || Math.max(...werte) > bezug + (Number(eintrag.toleranz) || 0);
    };
    const pumpe = eintrag.laden
      ? this._foerdert(eintrag.laden) && waermer(erzeuger)
      : (eintrag.kesselpumpen || []).some(([entity, kessel]) => this._foerdert(entity) && waermer([kessel]));
    // Eine Wärmequelle ohne Anschluss an die Steuerung führt Wärme zu, ohne
    // dass die Ladepumpe läuft. Liefert sie, lädt der Speicher.
    const quelle = (eintrag.quellen || []).some((e) => this._istAn(e));
    const laedt = pumpe || quelle;
    return { laedt, zieht: (eintrag.entnahme || []).some((e) => this._foerdert(e)) };
  }

  /**
   * Ein Laufrad als eigene Zeichnung statt eines Symbols.
   *
   * Der Kasten liegt symmetrisch um den Nullpunkt, und die drei Schaufeln
   * stehen exakt 120 Grad auseinander – so dreht es sich rund statt zu eiern.
   */
  _laufrad() {
    // Der Kasten aus HTML trägt die Drehung, das SVG nur die Zeichnung.
    const huelle = document.createElement("span");
    huelle.className = "rad";
    const rad = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    rad.setAttribute("viewBox", "-12 -12 24 24");
    rad.setAttribute("aria-hidden", "true");
    rad.innerHTML =
      '<g fill="currentColor">' +
      '<path d="M 0 0 L -1.74 -9.85 A 10 10 0 0 1 7.88 -6.16 Z"/>' +
      '<path d="M 0 0 L 9.40 3.42 A 10 10 0 0 1 1.39 9.90 Z"/>' +
      '<path d="M 0 0 L -7.66 6.43 A 10 10 0 0 1 -9.27 -3.75 Z"/>' +
      '<circle r="2.4"/></g>';
    huelle.appendChild(rad);
    return huelle;
  }

  /** Wie der Strang steht; null zeigt das Bild über die ganze Breite. */
  _strangWahl() {
    if (typeof this._stilwahl !== "function") return null;
    const stufe = STRANGGROESSEN.find((eintrag) => eintrag.schluessel === this._stilwahl("strang_groesse"));
    return { modus: this._stilwahl("strang"), groesse: stufe.pixel };
  }

  _schaubild(anlage) {
    if (!anlage.schema_svg) return null;
    const karte = this._karte(this._bildtitel());
    const wahl = this._strangWahl();
    karte.appendChild(wahl ? this._strang(anlage, karte, wahl) : this._schaubildHuelle(anlage));
    this._automatikImBild(anlage, karte);
    return karte;
  }

  /**
   * Der Strang in Reihen nach der Breite der Karte. Jede Reihe hat ihre eigene Hülle
   * mit eigenen Bindungen; neu gebaut wird nur, wenn sich die Aufteilung ändert.
   */
  _strang(anlage, karte, wahl) {
    const rahmen = document.createElement("div");
    rahmen.className = "schaubild-strang";
    const breite = Number(anlage.schema_breite) || 0;
    let bindungen = [];
    let gebaut;
    const planen = (verfuegbar) => {
      const plan = breite && verfuegbar > 0
        ? reihenPlanen({ teile: teileAus(breite), breite, verfuegbar, ...wahl })
        : null;
      return { plan, unter: Boolean(plan) && this._werteUnter(plan.massstab) };
    };
    const bauen = (ziel, { plan, unter }) => {
      const neu = [];
      const reihen = plan ? plan.reihen : [null];
      ziel.replaceChildren(...reihen.map((reihe) => this._strangReihe(anlage, reihe, neu, unter)));
      if (this._hass) neu.forEach((binden) => binden());
      return neu;
    };
    const stellen = (ziel, { plan }) => {
      if (plan) [...ziel.children].forEach((fenster, nr) => this._strangStellen(fenster, plan.reihen[nr], plan.massstab, breite));
    };
    const ordnen = (verfuegbar) => {
      const entwurf = planen(verfuegbar);
      const kennung = JSON.stringify([entwurf.plan && entwurf.plan.reihen, entwurf.unter]);
      if (kennung !== gebaut) {
        gebaut = kennung;
        bindungen = bauen(rahmen, entwurf);
      }
      stellen(rahmen, entwurf);
    };
    this._bindungen.push(() => bindungen.forEach((binden) => binden()));
    // Mit der zuletzt gemessenen Breite beginnen: Sonst hat die Seite bis zur ersten Messung eine andere Höhe.
    const breiten = (this._strangBreiten ||= new Map());
    const merkname = anlage.name || "";
    ordnen(breiten.get(merkname) || 0);
    const einordnen = (verfuegbar) => {
      breiten.set(merkname, verfuegbar);
      ordnen(verfuegbar);
    };
    const innen = () => {
      const stil = getComputedStyle(rahmen);
      return rahmen.getBoundingClientRect().width - Number.parseFloat(stil.paddingLeft) - Number.parseFloat(stil.paddingRight);
    };
    /** Sofort für die jetzige Breite zeichnen, statt auf die nächste Messung zu warten. */
    rahmen.einpassen = () => {
      const verfuegbar = innen();
      if (verfuegbar > 0) einordnen(verfuegbar);
    };
    /** Zum Messen die Zeichnung der jetzigen Breite daneben stellen; das Bild selbst und sein Fokus bleiben. Gibt das Aufräumen zurück. */
    rahmen.proben = () => {
      const entwurf = planen(innen());
      const probe = rahmen.cloneNode(false);
      bauen(probe, entwurf);
      stellen(probe, entwurf);
      rahmen.before(probe);
      rahmen.style.position = "absolute";
      return () => {
        probe.remove();
        rahmen.style.position = "";
      };
    };
    if (typeof ResizeObserver === "function") {
      // Gebaut wird im nächsten Bild: Ein Umbau im Rückruf löst sonst die Meldung über eine Schleife aus.
      const signal = this._aufbauAbbruch?.signal;
      let zuletzt = -1;
      const beobachter = new ResizeObserver(([eintrag]) => {
        const verfuegbar = eintrag.contentRect.width;
        if (verfuegbar === zuletzt) return;
        zuletzt = verfuegbar;
        requestAnimationFrame(() => {
          if (signal?.aborted) return;
          einordnen(verfuegbar);
        });
      });
      beobachter.observe(karte);
      signal?.addEventListener("abort", () => beobachter.disconnect());
    }
    return rahmen;
  }

  /** Eine Hülle ohne `reihe`, sonst Ausschnitt, Schrift und mit `unter` die Wertleiste; ihre Bindungen wandern aus `_bindungen` in die der Reihen. */
  _strangReihe(anlage, reihe, bindungen, unter) {
    const anfang = this._bindungen.length;
    const huelle = this._schaubildHuelle(anlage, Boolean(reihe), unter);
    const schrift = reihe ? this._strangSchrift(anlage, reihe, unter) : null;
    const leiste = unter ? this._wertleiste(anlage, reihe) : null;
    bindungen.push(...this._bindungen.splice(anfang));
    if (!reihe) return huelle;
    const fenster = document.createElement("div");
    fenster.className = "strang-reihe";
    const ausschnitt = document.createElement("div");
    ausschnitt.className = "strang-ausschnitt";
    ausschnitt.appendChild(huelle);
    fenster.append(ausschnitt, schrift);
    if (leiste) fenster.appendChild(leiste);
    return fenster;
  }

  /** Die Schrift einer Reihe: Sie liegt über dem Ausschnitt und ragt ungeschnitten über dessen Kante. */
  _strangSchrift(anlage, [erstes, anzahl], unter) {
    const schrift = this._bildflaeche(anlage);
    schrift.className = "schaubild strang-schrift";
    schrift.appendChild(this._zeichnung(anlage, nurNamen(anlage.schema_svg, erstes, anzahl), ""));
    if (!unter) this._wertmarken(schrift, anlage, this._werteDerReihe(anlage, erstes, anzahl));
    return schrift;
  }

  /** Der Ausschnitt schneidet die Zeichnung an den Kanten der Anlagenteile, die Schrift steht deckungsgleich darüber. */
  _strangStellen(fenster, [erstes, anzahl], massstab, breite) {
    fenster.style.width = `${anzahl * MODUL * massstab}px`;
    // Mit Wertleiste wächst das Fenster um sie; die Leiste beginnt unter der Zeichnung.
    const [ausschnitt, schrift, leiste] = fenster.children;
    const hoehe = `${HOEHE * massstab}px`;
    fenster.style.height = leiste ? "" : hoehe;
    ausschnitt.style.height = hoehe;
    schrift.style.height = hoehe;
    if (leiste) leiste.style.marginTop = hoehe;
    const huelle = ausschnitt.firstChild;
    [huelle, schrift].forEach((flaeche) => {
      flaeche.style.width = `${breite * massstab}px`;
      flaeche.style.left = `${-(RAND + erstes * MODUL) * massstab}px`;
    });
    this._strangMarken(huelle, erstes, anzahl, breite);
    const bild = huelle.querySelector("img");
    if (bild && erstes > 0) bild.alt = "";
  }

  /** Marken außerhalb des Ausschnitts verlassen Tab-Reihenfolge und Vorlesebaum; `data-strang-tab` hält den Ausgangszustand. */
  _strangMarken(huelle, erstes, anzahl, breite) {
    const marken = new Set([...huelle.querySelectorAll("[tabindex]"), ...huelle.querySelectorAll('[role="button"]')]);
    marken.forEach((marke) => {
      const links = String(marke.style.left || "");
      if (!links.endsWith("%")) return;
      const teil = teilAn(links, breite);
      if (!("strangTab" in marke.dataset)) marke.dataset.strangTab = marke.getAttribute("tabindex") ?? "";
      if (teil >= erstes && teil < erstes + anzahl) {
        if (marke.dataset.strangTab) marke.setAttribute("tabindex", marke.dataset.strangTab);
        else marke.removeAttribute("tabindex");
        marke.removeAttribute("aria-hidden");
      } else {
        marke.setAttribute("tabindex", "-1");
        marke.setAttribute("aria-hidden", "true");
      }
    });
  }

  /** Eine leere Fläche im Maß der Zeichnung; alles darauf rechnet mit ihrer Einheit. */
  _bildflaeche(anlage) {
    const flaeche = document.createElement("div");
    flaeche.className = "schaubild";
    // Eine Einheit der Zeichnung, ausgedrückt in der Breite der Karte. Alles
    // Aufgesetzte rechnet damit und wächst mit dem Bild – in der schmalen
    // Vorschau wie im breiten Dashboard.
    if (anlage.schema_breite) {
      flaeche.style.setProperty("--hn-einheit", `${(100 / anlage.schema_breite).toFixed(4)}cqw`);
    }
    // Das Schriftmaß der Marken: in der Karte aus dem Editor, in der Oberfläche aus der Darstellung.
    flaeche.style.setProperty("--hn-schrift", String(this._schriftmass()));
    const { grund, schrift } = this._beschriftung();
    if (grund) flaeche.style.setProperty("--hn-marke-grund", grund);
    if (schrift) flaeche.style.setProperty("--hn-marke-schrift", schrift);
    return flaeche;
  }

  /** Das Bild aus `svg`, das dem Farbsatz folgt. */
  _zeichnung(anlage, svg, alt) {
    const bild = document.createElement("img");
    const anfangsbild = this._schemaBild(anlage, svg);
    bild.src = anfangsbild;
    bild.alt = alt;

    // **Der Farbsatz wird hier gewählt, nicht serverseitig.** Die Zeichnung
    // kommt einmal und wird hier eingefärbt; die Aufteilung entsteht in
    // Python, lange bevor jemand das Erscheinungsbild umschaltet. Die Auswahl
    // hängt deshalb an einer Bindung, die bei jedem Abgleich mitläuft.
    if (anlage.schema_farben) {
      // Gemerkt statt am Bild abgelesen: Ein `<img>` macht aus der Daten-URL
      // beim Zurücklesen nicht zwingend dieselbe Zeichenfolge, und ein
      // vermeintlicher Unterschied setzte die Quelle bei jedem Abgleich neu.
      let gezeigt = anfangsbild;
      this._bindungen.push(() => {
        const gewuenscht = this._schemaBild(anlage, svg);
        if (gewuenscht !== gezeigt) {
          gezeigt = gewuenscht;
          bild.src = gewuenscht;
        }
      });
    }
    return bild;
  }

  /** Die Zeichnung mit ihren Marken; `inReihe` lässt Namen und Zahlen für die Schrift der Reihe weg, `unter` stellt sie unter das Bild. */
  _schaubildHuelle(anlage, inReihe = false, unter = false) {
    const huelle = this._bildflaeche(anlage);
    huelle.appendChild(
      this._zeichnung(anlage, inReihe ? ohneNamen(anlage.schema_svg) : anlage.schema_svg, "Anlagenschaubild")
    );

    // Strömung: zwei Bänder auf Vor- und Rücklauf. Sie laufen, solange
    // irgendeine Pumpe der Anlage fördert – steht alles, steht auch das Bild.
    const leitungen = anlage.schema_leitungen;
    if (leitungen) {
      ["vorlauf", "ruecklauf"].forEach((richtung) => {
        const band = document.createElement("div");
        band.className = `fluss ${richtung}`;
        band.style.left = leitungen.left;
        band.style.width = leitungen.width;
        band.style.top = leitungen[`${richtung}_top`];
        huelle.appendChild(band);
        this._bindungen.push(() => {
          band.classList.toggle("laeuft", this._foerdertEtwas(anlage));
        });
      });
    }

    // Glutbett im Kessel. Die Helligkeit folgt der Leistung: Bei 30 % glimmt
    // es, bei Volllast leuchtet es.
    (anlage.schema_brenner || []).forEach((eintrag) => {
      const glut = document.createElement("div");
      glut.className = "glut";
      glut.style.left = eintrag.left;
      glut.style.top = eintrag.top;
      glut.style.width = eintrag.breite;
      huelle.appendChild(this._klickbar(glut, eintrag.entity || eintrag.ersatz));
      this._bindungen.push(() => {
        // Die Leistung ist der beste Massstab. Meldet die Anlage keine, dient
        // die Brennkammertemperatur als Ersatz: unter 100 Grad glimmt nichts,
        // ab 500 laeuft der Kessel voll, darueber bleibt es bei voll - heisser
        // heisst nicht mehr Leistung.
        const leistung = eintrag.entity ? this._zahl(eintrag.entity) : null;
        let anteil = null;
        let text = "";
        if (leistung !== null) {
          anteil = Math.max(0, Math.min(100, leistung)) / 100;
          text = `${Math.round(leistung)}\u202f%`;
        } else if (eintrag.ersatz) {
          const grad = this._zahl(eintrag.ersatz);
          if (grad !== null) {
            const kalt = Number(eintrag.ersatz_min) || 100;
            const heiss = Number(eintrag.ersatz_max) || 500;
            anteil = Math.max(0, Math.min(1, (grad - kalt) / (heiss - kalt)));
            text = `${Math.round(grad)}\u202f°C`;
          }
        }
        const brennt = anteil !== null && anteil > 0;
        glut.classList.toggle("brennt", brennt);
        glut.style.opacity = brennt ? String(0.35 + anteil * 0.65) : "0";
        glut.title = `${eintrag.titel} – ${brennt ? text : this._t(anteil === null && !this._hatWert(eintrag.entity) ? "kein Wert" : "aus")}`;
      });
    });

    // Mischerstellung. Bewusst keine Dauerbewegung: Eine Mischerstellung ist
    // ein Zustand, kein Vorgang – ein sich drehendes Ventil läse sich wie eine
    // Pumpe, und die dreht sich daneben schon. Der Anzeiger schwenkt zwischen
    // Rücklauf (0 %) und Vorlauf (100 %), das Stück Leitung darüber färbt sich
    // wie der Heizkörper nach der Vorlauftemperatur, ohne sie nach der Stellung. Bewegt wird nur der Übergang.
    (this._zeigtMischer() ? anlage.schema_mischer || [] : []).forEach((eintrag) => {
      const stutzen = document.createElement("div");
      stutzen.className = "mischer-stutzen";
      stutzen.style.left = eintrag.left;
      stutzen.style.top = eintrag.stutzen_top;
      stutzen.style.height = eintrag.stutzen_hoehe;
      huelle.appendChild(stutzen);

      const marke = document.createElement("div");
      marke.className = "mischer";
      marke.style.left = eintrag.left;
      marke.style.top = eintrag.top;
      marke.style.width = eintrag.groesse;
      marke.style.height = eintrag.groesse;
      const zeiger = document.createElement("div");
      zeiger.className = "zeiger";
      marke.appendChild(zeiger);
      huelle.appendChild(this._klickbar(marke, eintrag.entity));

      this._bindungen.push(() => {
        const stellwert = this._zahl(eintrag.entity);
        const da = stellwert !== null;
        marke.hidden = !da;
        stutzen.hidden = !da;
        if (!da) return;
        const anteil = Math.max(0, Math.min(100, stellwert)) / 100;
        // −60° steht auf dem Rücklaufschenkel, +60° auf dem Vorlauf.
        zeiger.style.transform = `rotate(${-60 + anteil * 120}deg)`;
        const grad = eintrag.vorlauf ? this._zahl(eintrag.vorlauf) : null;
        const warm = grad === null ? anteil : waermeanteil(grad, eintrag);
        stutzen.style.background = `color-mix(in oklab, ${this._farbe(
          anlage,
          "vorlauf"
        )} ${Math.round(warm * 100)}%, ${this._farbe(anlage, "ruecklauf")})`;
        marke.title = this._tMit("{titel} – Mischer {wert}\u202f%", { titel: eintrag.titel, wert: Math.round(stellwert) });
      });
    });

    // Der Heizkörper nimmt die Farbe dessen an, was durch ihn fließt: kalt in
    // der Farbe des Rücklaufs, heiß in der des Vorlaufs – dieselben beiden
    // Farben wie die waagrechten Leitungen. Ab zwei Dritteln der Skala pulsiert
    // er leicht; dann arbeitet der Kreis wirklich.
    (anlage.schema_heizkoerper || []).forEach((eintrag) => {
      const koerper = document.createElement("div");
      koerper.className = "heizkoerper";
      koerper.style.left = eintrag.left;
      koerper.style.top = eintrag.top;
      koerper.style.width = eintrag.breite;
      koerper.style.height = eintrag.hoehe;
      // Ein Element je Glied, gesetzt in **Anteilen der Ebenenbreite**. Die
      // Karte skaliert das Bild auf ihre eigene Breite; feste Bildpunkte
      // säßen danach neben den gezeichneten Gliedern.
      const glieder = [];
      const raster = Number.parseFloat(eintrag.raster);
      for (let i = 0; i < (eintrag.anzahl || 0); i++) {
        const glied = document.createElement("div");
        glied.className = "glied";
        glied.style.left = `${(raster * i).toFixed(4)}%`;
        glied.style.width = eintrag.glied;
        koerper.appendChild(glied);
        glieder.push(glied);
      }
      huelle.appendChild(koerper);
      this._automatikMarke(anlage, eintrag, huelle);

      this._bindungen.push(() => {
        const grad = this._zahl(eintrag.entity);
        koerper.classList.toggle("da", grad !== null);
        if (grad === null) return;
        const anteil = waermeanteil(grad, eintrag);
        // Oben etwas wärmer als unten – so wirkt das Glied rund, wie in der
        // Zeichnung, und der Übergang bleibt an derselben Stelle.
        const teil = Math.round(anteil * 100);
        const vor = this._farbe(anlage, "vorlauf");
        const rueck = this._farbe(anlage, "ruecklauf");
        const warm = `color-mix(in oklab, ${vor} ${teil}%, ${rueck})`;
        const kuehl = `color-mix(in oklab, ${this._farbe(anlage, "warm")} ${teil}%, ${this._farbe(
          anlage,
          "kalt"
        )})`;
        // Zwei Lagen je Glied: links die Glanzkante, die das Glied rund
        // wirken lässt, darunter der Verlauf von warm nach kühl.
        const glanz =
          "linear-gradient(to right, transparent 0 18%, " +
          "rgba(255, 255, 255, 0.18) 18% 46%, transparent 46%)";
        const fuellung = `${glanz}, linear-gradient(to bottom, ${warm}, ${kuehl})`;
        glieder.forEach((glied) => {
          glied.style.background = fuellung;
        });
        koerper.classList.toggle("heiss", anteil > 0.66);
        koerper.title = this._tMit("{titel} – Vorlauf {wert}", { titel: eintrag.titel, wert: mitBindestrich(this._text(eintrag.entity)) });
      });
    });

    // Die Schichtung des Puffers. Oben und unten sind zwei echte Fühler
    // (21/65 TPE, 21/66 TPA) – die Grenze dazwischen wandert also mit, statt
    // eine feste Zeichnung zu sein. Durchgeladen heißt: beide gleich warm,
    // also durchgehend eine Farbe.
    (anlage.schema_schichtung || []).forEach((eintrag) => {
      const koerper = document.createElement("div");
      koerper.className = "schichtung";
      koerper.style.left = eintrag.left;
      koerper.style.top = eintrag.top;
      koerper.style.width = eintrag.breite;
      koerper.style.height = eintrag.hoehe;
      koerper.style.borderRadius = eintrag.ecke;
      // Ohne Messwerte derselbe Verlauf, den die Zeichnung sonst selbst
      // gemalt hätte – er kommt vom Server, damit die Farben nicht an zwei
      // Stellen gepflegt werden müssen.
      koerper.style.background = eintrag.grund;
      // **Vor** das Bild, nicht dahinter. Die Zeichnung lässt den
      // Speicherkörper frei, wenn ein Fühlerwert da ist; die Farbe scheint
      // durch das Loch, und Kontur, Dämmnähte, Stutzen und Register bleiben
      // darüber sichtbar. Lag die Farbe oben, deckte sie all das zu und der
      // Speicher sah aus wie ein Klotz.
      huelle.insertBefore(koerper, huelle.firstChild);
      // Die Farbe liegt unter dem Bild und erreicht keine Maus; Tooltip und Klick trägt eine Fläche darüber.
      const ziel = this._klickbar(document.createElement("div"), eintrag.beladegrad || eintrag.oben);
      ziel.className = `${ziel.className} schichtung-ziel`.trim();
      ["left", "top", "width", "height", "borderRadius"].forEach((feld) => {
        ziel.style[feld] = koerper.style[feld];
      });
      // Gleich hinter dem Bild: Pumpen und Wertmarken folgen später und bleiben darüber.
      huelle.insertBefore(ziel, huelle.querySelector("img")?.nextSibling || null);

      this._bindungen.push(() => {
        this._pufferFaerben(anlage, eintrag, koerper);
        ziel.title = koerper.title;
      });
    });


    // Betriebslampen: am Pumpen-/Relaismodul die Klemmen und die Lampe des
    // Gehäuses, am Wärmeerzeuger der Punkt in seiner Zeichnung. Sie liegen als
    // eigene Ebene über dem Bild – die Zeichnung im <img> kennt keine Zustände.
    (anlage.schema_lampen || []).forEach((eintrag) => {
      const lampe = document.createElement("div");
      lampe.className = ["lampe", eintrag.art, eintrag.zweck].filter(Boolean).join(" ");
      lampe.style.left = eintrag.left;
      lampe.style.top = eintrag.top;
      // Nur die Breite setzen: „groesse" ist ein Anteil der Bild*breite*.
      // Auf die Höhe angewandt ergäbe derselbe Prozentsatz einen anderen
      // Bildpunktwert – die Lampe wurde oval. `aspect-ratio` hält sie rund.
      lampe.style.width = eintrag.groesse;
      huelle.appendChild(lampe);
      this._bindungen.push(() => {
        // Am Modul zählt der Analog-Sollwert, am Erzeuger die Leistung. Fehlt
        // sie, dient die Brennkammertemperatur als Ersatz.
        let wert = eintrag.entity ? this._zahl(eintrag.entity) : null;
        let schwelle = 0;
        if (wert === null && eintrag.ersatz) {
          wert = this._zahl(eintrag.ersatz);
          schwelle = Number(eintrag.ersatz_min) || 0;
        }
        // Eine Wärmequelle meldet keinen Messwert, sondern ihren Zustand.
        const an =
          wert !== null ? wert > schwelle : eintrag.entity ? this._istAn(eintrag.entity) : false;
        lampe.classList.toggle("an", an);
        if (wert === null && eintrag.entity && !this._hatWert(eintrag.entity)) {
          lampe.title = `${eintrag.titel} – ${this._t("kein Wert")}`;
        } else if (eintrag.zweck === "quelle") {
          lampe.title = `${eintrag.titel} – ${this._t(an ? "liefert Wärme" : "liefert nicht")}`;
        } else if (eintrag.zweck === "erzeuger") {
          lampe.title = `${eintrag.titel} – ${this._t(an ? "in Betrieb" : "aus")}`;
        } else {
          lampe.title = an
            ? `${eintrag.titel} – ${this._tMit("fordert {grad}\u202f°C", { grad: Math.round(wert) })}`
            : `${eintrag.titel} – ${this._t("keine Anforderung")}`;
        }
      });
    });

    // Die Übergabe selbst: Solange die Pumpe fördert, glimmt es im Gehäuse, das Laufrad
    // dreht sich und die Wärme geht nach außen ab; ohne Drehzahl zählt die Anforderung.
    // Das gezeichnete Rad steht still, deshalb liegt hier ein eigenes darüber.
    (anlage.schema_uebergabe || []).forEach((eintrag) => {
      const feld = document.createElement("div");
      feld.className = "uebergabe";
      feld.style.left = eintrag.left;
      feld.style.top = eintrag.top;
      feld.style.width = eintrag.breite;
      feld.style.height = eintrag.hoehe;
      feld.style.borderRadius = eintrag.ecke;
      feld.innerHTML =
        '<span class="glut"></span><span class="glut zwei"></span>' +
        '<span class="welle"></span><span class="welle"></span><span class="welle"></span>';
      huelle.appendChild(feld);

      const rad = document.createElement("div");
      rad.className = "uebergabe-rad";
      rad.style.left = eintrag.rad_left;
      rad.style.top = eintrag.rad_top;
      rad.style.width = eintrag.rad_groesse;
      rad.appendChild(this._laufrad());
      huelle.appendChild(this._klickbar(rad, eintrag.entity));

      this._bindungen.push(() => {
        const antrieb = this._zahl(eintrag.entity);
        const an = antrieb !== null && antrieb > 0;
        const soll = eintrag.soll ? this._zahl(eintrag.soll) : antrieb;
        feld.classList.toggle("an", an);
        rad.classList.toggle("an", an);
        if (eintrag.soll && antrieb === null) {
          rad.title = `${eintrag.titel} – ${this._t("kein Wert")}`;
        } else if (an && !(soll > 0)) {
          // Im Nachlauf fördert die Pumpe noch, ohne dass eine Temperatur gefordert ist.
          rad.title = `${eintrag.titel} – ${this._t("Pumpe läuft")}`;
        } else {
          rad.title = an
            ? this._tMit("{titel} – gibt Wärme ab, {wert}\u202f°C", { titel: eintrag.titel, wert: Math.round(soll) })
            : this._tMit("{titel} – keine Übergabe", { titel: eintrag.titel });
        }
      });
    });

    // Der Lüfter der Wärmepumpe: dieselbe Glut und dasselbe Laufrad wie an der
    // Übergabe, rund über dem Gitter und schneller, solange sie Leistung bringt.
    (anlage.schema_luefter || []).forEach((eintrag) => {
      const feld = document.createElement("div");
      feld.className = "uebergabe luefter";
      feld.style.left = eintrag.left;
      feld.style.top = eintrag.top;
      feld.style.width = eintrag.breite;
      feld.style.height = eintrag.hoehe;
      feld.innerHTML = '<span class="glut"></span><span class="glut zwei"></span>';
      huelle.appendChild(feld);

      const rad = document.createElement("div");
      rad.className = "uebergabe-rad luefter";
      rad.style.left = eintrag.rad_left;
      rad.style.top = eintrag.rad_top;
      rad.style.width = eintrag.rad_groesse;
      rad.appendChild(this._laufrad());
      huelle.appendChild(this._klickbar(rad, eintrag.entity));

      this._bindungen.push(() => {
        // Eine fremde Wärmepumpe meldet keine Leistung, sondern ihre Wärmelieferung.
        const leistung = this._zahl(eintrag.entity);
        const an = leistung !== null ? leistung > 0 : this._istAn(eintrag.entity);
        feld.classList.toggle("an", an);
        rad.classList.toggle("an", an);
        rad.title = `${eintrag.titel} – ${this._t(an ? "in Betrieb" : this._hatWert(eintrag.entity) ? "aus" : "kein Wert")}`;
      });
    });

    // Das Ventil des Hybridmanagers leuchtet zu dem Erzeuger hin, der gerade
    // Leistung bringt; laufen beide, leuchten beide Eingänge.
    // Ein Klick aufs Ventil öffnet die Betriebsart, einer auf eine Lampe die
    // Leistung ihres Erzeugers.
    (anlage.schema_hybrid || []).forEach((eintrag) => {
      eintrag.teile.forEach((teil) => {
        const feld = document.createElement("div");
        feld.className = `hybrid-teil ${teil.form}`;
        feld.style.left = teil.left;
        feld.style.top = teil.top;
        feld.style.width = teil.breite;
        if (teil.hoehe) feld.style.height = teil.hoehe;
        if (teil.form === "lampe") feld.setAttribute("aria-label", this._name(teil.entities[0]));
        huelle.appendChild(teil.form === "lampe" ? this._klickbar(feld, teil.entities[0]) : feld);
        this._bindungen.push(() => {
          feld.classList.toggle("an", teil.entities.some((entity) => this._foerdert(entity)));
        });
      });
      if (!eintrag.entity) return;
      const ventil = document.createElement("div");
      ventil.className = "hybrid-ventil";
      Object.assign(ventil.style, {
        left: eintrag.ventil.left,
        top: eintrag.ventil.top,
        width: eintrag.ventil.breite,
        height: eintrag.ventil.hoehe,
      });
      huelle.appendChild(this._klickbar(ventil, eintrag.entity));
      this._bindungen.push(() => {
        ventil.title = `${eintrag.titel} – ${mitBindestrich(this._text(eintrag.entity))}`;
      });
    });

    // Eine Wärmequelle wärmt ihr Bauteil, solange sie liefert: dieselbe Glut
    // wie am Pumpen-/Relaismodul, aber ohne Abgabe nach außen und ohne Laufrad.
    (anlage.schema_waerme || []).forEach((eintrag) => {
      const feld = document.createElement("div");
      feld.className = "uebergabe";
      feld.style.left = eintrag.left;
      feld.style.top = eintrag.top;
      feld.style.width = eintrag.breite;
      feld.style.height = eintrag.hoehe;
      feld.style.borderRadius = eintrag.ecke;
      if (eintrag.dreh) feld.style.transform = `rotate(${eintrag.dreh}deg)`;
      feld.innerHTML = '<span class="glut"></span><span class="glut zwei"></span>';
      huelle.appendChild(feld);
      this._bindungen.push(() => {
        feld.classList.toggle("an", this._istAn(eintrag.entity));
      });
    });

    // Puffer: lädt, entlädt oder steht. Zwei Temperaturen allein sagen keine
    // Richtung – maßgeblich ist, welche Pumpe fördert.
    (anlage.schema_speicher || []).forEach((eintrag) => {
      const marke = document.createElement("div");
      marke.className = "speicher";
      marke.style.left = eintrag.left;
      marke.style.top = eintrag.top;
      huelle.appendChild(marke);
      this._bindungen.push(() => {
        // Steht die Puffermitte als Zahl im Bild, rückt das Wort in die Kuppel.
        const drei = !unter && this._pufferDrei() && eintrag.mitte && this._hatWert(eintrag.mitte);
        marke.style.top = drei ? eintrag.top_drei : eintrag.top;
        const { laedt, zieht } = this._speicherzustand(eintrag);
        marke.classList.toggle("laedt", laedt);
        marke.classList.toggle("entlaedt", !laedt && zieht);
        marke.textContent = laedt ? this._t("lädt") : zieht ? this._t("entlädt") : "";
        const ladepumpen = eintrag.laden ? [eintrag.laden] : (eintrag.kesselpumpen || []).map(([entity]) => entity);
        const offen = ladepumpen.length > 0 && !ladepumpen.some((entity) => this._hatWert(entity));
        marke.title = `${eintrag.titel} – ${marke.textContent || this._t(offen ? "kein Wert" : "keine Förderung")}`;
      });
    });

    this._vorratsbehaelter(huelle, anlage);
    if (!inReihe) this._wertmarken(huelle, anlage);

    // Pumpen liegen als eigene Marken auf dem Bild: Ein Standbild kann sich
    // nicht drehen, und ohne Bewegung sieht man der Anlage nicht an, ob
    // gerade etwas fließt.
    // Die senkrechten Stichleitungen: Sie strömen nur, solange die Pumpe
    // dieses Anlagenteils fördert. Erst daran sieht man, wohin die Wärme
    // gerade geht – die waagrechten Leitungen allein zeigen nur, dass
    // überhaupt etwas läuft.
    (anlage.schema_pumpen || []).forEach((eintrag) => {
      ["vorlauf", "ruecklauf"].forEach((richtung) => {
        const hoehe = eintrag[`${richtung}_hoehe`];
        if (!hoehe) return;
        const band = document.createElement("div");
        band.className = `fluss senkrecht ${richtung}`;
        band.dataset.teil = eintrag.titel;
        band.style.left = eintrag.left;
        band.style.top = eintrag[`${richtung}_top`];
        band.style.height = hoehe;
        huelle.appendChild(band);
        const speicher = (anlage.schema_speicher || []).find((s) => s.titel === eintrag.titel);
        this._bindungen.push(() => {
          // Am Speicher zählen beide Richtungen: Seine eigene Pumpe lädt ihn,
          // die Pumpen der Verbraucher entnehmen ihm – und dabei steht die
          // Ladepumpe.
          const stroemt =
            this._foerdert(eintrag.entity) ||
            (eintrag.entnahme || []).some((e) => this._foerdert(e)) ||
            (eintrag.quellen || []).some((e) => this._istAn(e));
          band.classList.toggle("laeuft", stroemt);
          // Ein Wärmeerzeuger strömt andersherum als ein Verbraucher: Das kalte
          // Wasser kommt von unten herauf, das heiße verlässt ihn nach oben in
          // den Vorlauf. Beim Speicher hängt es davon ab, ob er gerade lädt.
          const zustand = speicher && this._speicherzustand(speicher);
          const entnimmt = !!zustand && !zustand.laedt && zustand.zieht;
          band.classList.toggle("rueckwaerts", !!eintrag.erzeuger || entnimmt);
        });
      });
    });

    (this._zeigtPumpen() ? anlage.schema_pumpen || [] : []).forEach((eintrag) => {
      // Der Kessel führt die Pufferladepumpe nur für seine Stichleitung. Eine
      // Pumpenmarke gehört dort nicht hin: An der Stelle sitzt keine.
      if (eintrag.nur_strang) return;
      const marke = document.createElement("div");
      marke.className = "pumpe";
      marke.title = this._tMit("{titel} – Pumpe", { titel: eintrag.titel });
      marke.style.left = eintrag.left;
      marke.style.top = eintrag.top;
      marke.appendChild(this._laufrad());
      if (eintrag.entity) {
        const flaeche = document.createElement("div");
        flaeche.className = "pumpenflaeche";
        flaeche.style.left = eintrag.left;
        flaeche.style.top = eintrag.top;
        flaeche.addEventListener("click", () => marke.click());
        huelle.appendChild(flaeche);
      }
      huelle.appendChild(this._klickbar(marke, eintrag.entity));
      this._bindungen.push(() => {
        // Manche Pumpen melden keinen Zustand, sondern ihre Drehzahl.
        const zahl = this._zahl(eintrag.entity);
        const laeuft = zahl !== null ? zahl > 0 : this._istAn(eintrag.entity);
        marke.classList.toggle("laeuft", laeuft);
        const steht = this._hatWert(eintrag.entity) ? "Pumpe steht" : "kein Wert";
        marke.title = `${eintrag.titel} – ${this._t(laeuft ? "Pumpe läuft" : steht)}`;
      });
    });

    return huelle;
  }
  };
