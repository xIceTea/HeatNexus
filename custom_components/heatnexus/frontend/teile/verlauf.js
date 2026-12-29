/**
 * Reiter „Verlauf“ und die Verlaufskarte der Übersicht.
 *
 * Gezeichnet wird mit der Verlaufskarte von Home Assistant. Sie kommt über
 * `loadCardHelpers` und muss deshalb nachgeladen werden, wenn die Ansicht
 * schon steht.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { LINIEN_SPEICHER } from "../ordnung.js";

// Mehr Vorschläge passen nicht sinnvoll unter das Suchfeld; die Suche grenzt ein.
const LINIEN_VORSCHLAEGE = 12;
// Unter diesem Pfad wird das Dashboard-Modul geladen; eine Seite entsteht dabei nicht.
const KARTEN_WEG = "heatnexus-kartenhelfer";
const KARTEN_WARTEN_MS = 5000;
// So weit vor dem Bildrand beginnt ein Diagramm zu laden.
const SICHTNAEHE = "400px 0px";
// Danach laden auch die übrigen aufgeklappten Diagramme; ein Ausdruck zeigt sonst leere Karten.
const NACHLADEN_MS = 3000;
// Je Suchfeld eine eigene Kennung: Bei „Alle“ stehen mehrere Verlaufskarten auf einer Seite.
let listenZaehler = 0;

/**
 * Die Kartenhelfer von Home Assistant. Home Assistant setzt sie erst mit dem Dashboard-Modul;
 * ohne ein vorher geöffnetes Dashboard wird es über die Routen der Seitenleiste nachgeladen.
 */
export async function kartenhelfer() {
  if (!window.loadCardHelpers) {
    let uhr;
    try {
      const frist = new Promise((_, nein) => {
        uhr = setTimeout(() => nein(new Error("frist")), KARTEN_WARTEN_MS);
      });
      await Promise.race([customElements.whenDefined("partial-panel-resolver"), frist]);
      const aufloeser = document.createElement("partial-panel-resolver");
      const wege = aufloeser._getRoutes([{ component_name: "lovelace", url_path: KARTEN_WEG }]);
      await wege.routes[KARTEN_WEG].load();
    } catch (err) {
      // Ohne Kartenhelfer bleiben die Diagramme leer; die übrige Oberfläche läuft weiter.
    } finally {
      clearTimeout(uhr);
    }
  }
  return window.loadCardHelpers ? window.loadCardHelpers() : null;
}

/** Ob ein Platz etwas zu zeichnen hat; ohne gewählte Linie bleibt er leer. */
const belegt = (platz) => platz.dataset.karte || JSON.parse(platz.dataset.entities).length;

export const VerlaufMixin = (Basis) =>
  class extends Basis {
  // -------------------------------------------------------------------
  // Verlauf
  // -------------------------------------------------------------------
  /**
   * Verlaufskarte mit frei wählbaren Linien: Chips über dem Diagramm, Suche zum
   * Hinzufügen, „Standard“ für die Vorauswahl. Die Wahl gilt je Anlage und
   * Zeitraum und bleibt über das Neuladen der Seite erhalten.
   */
  _verlauf(anlage, stunden) {
    if (!(anlage.verlauf || []).length) return null;
    const moeglich = (anlage.verlauf_moeglich || anlage.verlauf).map((eintrag) => ({
      entity: eintrag.entity || eintrag,
      // Der Anlagenteil steht nur dabei, wo der Titel mehrfach vorkommt.
      titel: [eintrag.titel, eintrag.anlagenteil].filter(Boolean).join(" · "),
    }));
    const wahl = {
      schluessel: `${anlage.name || ""}|${stunden}`,
      vorauswahl: anlage.verlauf,
      moeglich,
      titel: (kennung) => {
        const eintrag = moeglich.find((e) => e.entity === kennung);
        return (eintrag && eintrag.titel) || this._name(kennung);
      },
    };
    wahl.gewaehlt = new Set(
      this._linienGewaehlt(wahl.schluessel, anlage.verlauf, moeglich.map((e) => e.entity))
    );

    const karte = this._karte(`Verlauf (${stunden} Stunden)`);
    wahl.chips = document.createElement("div");
    wahl.chips.className = "linienwahl";
    karte.appendChild(wahl.chips);

    const werkzeuge = document.createElement("div");
    werkzeuge.className = "linien-werkzeuge";
    werkzeuge.appendChild(this._linienSuche(wahl));
    wahl.standard = document.createElement("button");
    wahl.standard.type = "button";
    wahl.standard.className = "linien-standard";
    wahl.standard.textContent = this._t("Standard");
    wahl.standard.title = this._t("Vorauswahl der Integration wiederherstellen");
    wahl.standard.addEventListener("click", (ereignis) => {
      wahl.gewaehlt = new Set(wahl.vorauswahl);
      this._linienGeaendert(wahl, null);
      if (ereignis.detail === 0) this._linienFokus(wahl);
    });
    werkzeuge.appendChild(wahl.standard);
    karte.appendChild(werkzeuge);

    wahl.platz = document.createElement("div");
    wahl.platz.dataset.verlauf = "1";
    wahl.platz.dataset.stunden = String(stunden);
    wahl.platz.dataset.sprache = this._panelSprache();
    wahl.platz.dataset.entities = JSON.stringify([...wahl.gewaehlt]);
    this._diagrammPlatz(wahl.platz, [...wahl.gewaehlt]);
    wahl.platz.dataset.namen = JSON.stringify(Object.fromEntries(moeglich.map((e) => [e.entity, e.titel])));
    karte.appendChild(wahl.platz);
    this._linienChips(wahl);
    return karte;
  }

  /** Chips der gewählten Linien und den Standard-Knopf auf den Stand bringen. */
  _linienChips(wahl) {
    const chips = [...wahl.gewaehlt].map((kennung) => {
      const chip = document.createElement("span");
      chip.className = "linie";
      chip.dataset.entity = kennung;
      const name = document.createElement("span");
      name.dataset.roh = "";
      name.textContent = wahl.titel(kennung);
      const weg = document.createElement("button");
      weg.type = "button";
      weg.className = "linie-weg";
      weg.textContent = "×";
      weg.setAttribute("aria-label", this._tMit("{name} entfernen", { name: wahl.titel(kennung) }));
      weg.addEventListener("click", (ereignis) => {
        const stelle = [...wahl.gewaehlt].indexOf(kennung);
        wahl.gewaehlt.delete(kennung);
        this._linienGeaendert(wahl, [...wahl.gewaehlt]);
        if (ereignis.detail === 0) this._linienFokus(wahl, stelle);
      });
      chip.append(name, weg);
      return chip;
    });
    if (!chips.length) {
      const leer = document.createElement("span");
      leer.className = "linien-leer";
      leer.textContent = this._t("Keine Linie gewählt.");
      chips.push(leer);
    }
    wahl.chips.replaceChildren(...chips);
    const vorauswahl = new Set(wahl.vorauswahl);
    wahl.standard.hidden =
      vorauswahl.size === wahl.gewaehlt.size && [...vorauswahl].every((k) => wahl.gewaehlt.has(k));
  }

  /** Mit der Tastatur bedient: Der Fokus geht an das nächste ×, ohne eines ins Suchfeld. */
  _linienFokus(wahl, stelle = -1) {
    const kreuze = wahl.chips.querySelectorAll(".linie-weg");
    (kreuze[Math.min(stelle, kreuze.length - 1)] || wahl.suchfeld).focus();
  }

  /** Nach jeder Änderung: merken, Chips und Diagramm neu. `null` vergisst die Wahl. */
  _linienGeaendert(wahl, kennungen) {
    this._linienMerken(wahl.schluessel, kennungen);
    this._linienChips(wahl);
    this._verlaufNeuLaden(wahl.platz, wahl.gewaehlt);
  }

  /**
   * Suchfeld mit Vorschlagsliste. Ein Klick, die Taste daneben oder Pfeil nach unten zeigen alle
   * freien Linien; Tippen filtert, Enter übernimmt den markierten Treffer, Escape schließt.
   */
  _linienSuche(wahl) {
    const huelle = document.createElement("div");
    huelle.className = "linien-suche-huelle";
    const feld = document.createElement("input");
    feld.type = "search";
    feld.className = "linien-suche";
    feld.placeholder = this._t("Linie hinzufügen …");
    feld.setAttribute("aria-label", this._t("Sensor für den Verlauf suchen"));
    feld.setAttribute("role", "combobox");
    feld.setAttribute("aria-expanded", "false");
    feld.setAttribute("aria-autocomplete", "list");
    wahl.suchfeld = feld;
    const liste = document.createElement("ul");
    liste.className = "linien-vorschlaege";
    liste.id = `linien-vorschlaege-${++listenZaehler}`;
    liste.setAttribute("role", "listbox");
    liste.setAttribute("aria-label", this._t("Sensor für den Verlauf suchen"));
    feld.setAttribute("aria-controls", liste.id);
    liste.hidden = true;
    const aufklappen = document.createElement("button");
    aufklappen.type = "button";
    aufklappen.className = "linien-aufklappen";
    aufklappen.tabIndex = -1;
    aufklappen.title = this._t("Alle Linien zeigen");
    aufklappen.setAttribute("aria-label", this._t("Alle Linien zeigen"));
    aufklappen.appendChild(this._symbolKnoten("mdi:menu-down"));
    huelle.append(feld, aufklappen, liste);

    const suche = { feld, liste, treffer: [], aktiv: -1 };
    suche.waehlen = (kennung) => {
      wahl.gewaehlt.add(kennung);
      feld.value = "";
      this._linienVorschlaegeZeigen(wahl, suche, false);
      this._linienGeaendert(wahl, [...wahl.gewaehlt]);
      feld.focus();
    };
    feld.addEventListener("input", () => this._linienVorschlaegeZeigen(wahl, suche, true));
    feld.addEventListener("click", () => this._linienVorschlaegeZeigen(wahl, suche, true));
    // `mousedown` hält den Fokus im Feld; sonst schlösse `blur` die Liste gleich wieder.
    aufklappen.addEventListener("mousedown", (ereignis) => {
      ereignis.preventDefault();
      const zu = liste.hidden;
      if (zu) feld.focus();
      this._linienVorschlaegeZeigen(wahl, suche, zu);
    });
    feld.addEventListener("blur", () => this._linienVorschlaegeZeigen(wahl, suche, false));
    feld.addEventListener("keydown", (ereignis) => this._linienTaste(wahl, suche, ereignis));
    return huelle;
  }

  _linienTaste(wahl, suche, ereignis) {
    const offen = !suche.liste.hidden && suche.treffer.length > 0;
    if (ereignis.key === "Escape" && !suche.liste.hidden) {
      ereignis.stopPropagation();
      this._linienVorschlaegeZeigen(wahl, suche, false);
    } else if (offen && (ereignis.key === "ArrowDown" || ereignis.key === "ArrowUp")) {
      ereignis.preventDefault();
      const schritt = ereignis.key === "ArrowDown" ? 1 : -1;
      suche.aktiv = (suche.aktiv + schritt + suche.treffer.length) % suche.treffer.length;
      this._linienVorschlaegeMarkieren(suche);
      const zeile = suche.liste.children[suche.aktiv];
      if (zeile.scrollIntoView) zeile.scrollIntoView({ block: "nearest" });
    } else if (offen && ereignis.key === "Enter") {
      ereignis.preventDefault();
      suche.waehlen(suche.treffer[Math.max(suche.aktiv, 0)].entity);
    } else if (!offen && ereignis.key === "ArrowDown") {
      ereignis.preventDefault();
      this._linienVorschlaegeZeigen(wahl, suche, true);
    }
  }

  /** Ohne Begriff alle freien Linien, sonst Treffer auf Titel und Entitäts-ID; `offen` false schließt. */
  _linienVorschlaegeZeigen(wahl, suche, offen) {
    const begriff = String(suche.feld.value || "").trim().toLowerCase();
    const frei = offen ? wahl.moeglich.filter((e) => !wahl.gewaehlt.has(e.entity)) : [];
    suche.treffer = begriff
      ? frei.filter((e) => `${e.titel} ${e.entity}`.toLowerCase().includes(begriff)).slice(0, LINIEN_VORSCHLAEGE)
      : frei;
    suche.aktiv = suche.treffer.length ? 0 : -1;
    const eintraege = suche.treffer.map((eintrag) => {
      const zeile = document.createElement("li");
      zeile.className = "linien-vorschlag";
      zeile.setAttribute("role", "option");
      zeile.dataset.roh = "";
      zeile.dataset.entity = eintrag.entity;
      const titel = document.createElement("span");
      titel.textContent = wahl.titel(eintrag.entity);
      const kennung = document.createElement("small");
      kennung.textContent = eintrag.entity;
      zeile.append(titel, kennung);
      // `mousedown` statt `click`: Sonst schließt der Fokusverlust des Felds
      // die Liste, bevor der Klick ankommt.
      zeile.addEventListener("mousedown", (ereignis) => {
        ereignis.preventDefault();
        suche.waehlen(eintrag.entity);
      });
      return zeile;
    });
    if (offen && !eintraege.length) {
      const leer = document.createElement("li");
      leer.className = "linien-vorschlag leer";
      leer.setAttribute("role", "option");
      leer.setAttribute("aria-disabled", "true");
      leer.textContent = this._t(begriff ? "Kein Sensor passt zu dieser Suche." : "Alle Linien sind gewählt.");
      eintraege.push(leer);
    }
    suche.liste.replaceChildren(...eintraege);
    suche.liste.hidden = !eintraege.length;
    suche.feld.setAttribute("aria-expanded", String(!suche.liste.hidden));
    this._linienVorschlaegeMarkieren(suche);
  }

  /** Der Fokus bleibt im Feld; `aria-activedescendant` nennt dem Vorleser die markierte Zeile. */
  _linienVorschlaegeMarkieren(suche) {
    const zeilen = Array.from(suche.liste.children);
    zeilen.forEach((zeile, stelle) => {
      zeile.id = `${suche.liste.id}-${stelle}`;
      zeile.setAttribute("aria-selected", String(stelle === suche.aktiv));
    });
    if (zeilen.length) suche.feld.setAttribute("aria-activedescendant", zeilen[Math.max(suche.aktiv, 0)].id);
    else suche.feld.removeAttribute("aria-activedescendant");
  }

  /**
   * Die gemerkte Wahl, beschränkt auf Linien, die es an der Anlage noch gibt.
   * Bleibt davon nichts übrig, gilt wieder die Vorauswahl der Integration.
   */
  _linienGewaehlt(schluessel, vorauswahl, kennungen) {
    const gemerkt = (this._linien || {})[schluessel];
    if (!Array.isArray(gemerkt)) return vorauswahl;
    const vorhanden = gemerkt.filter((kennung) => kennungen.includes(kennung));
    return vorhanden.length || !gemerkt.length ? vorhanden : vorauswahl;
  }

  /** Die Linienwahl aus den Nutzerdaten holen, ohne sie aus dem Browser. */
  async _linienHolen() {
    let gemerkt;
    try {
      const antwort = await this._hass.callWS({ type: "frontend/get_user_data", key: LINIEN_SPEICHER });
      gemerkt = (antwort && antwort.value) || this._linienAusBrowser();
    } catch (err) {
      gemerkt = this._linienAusBrowser();
    }
    if (!gemerkt || typeof gemerkt !== "object" || !Object.keys(gemerkt).length) return;
    // Was der Nutzer bis hierher schon umgestellt hat, gilt vor dem Gemerkten.
    this._linien = { ...gemerkt, ...(this._linien || {}) };
    this._gebaut = false;
    this._zeichnen();
  }

  /** Eine Wahl merken, `null` vergisst sie; scheitern die Nutzerdaten, hält sie der Browser. */
  _linienMerken(schluessel, kennungen) {
    const linien = { ...(this._linien || {}) };
    if (kennungen) linien[schluessel] = kennungen;
    else delete linien[schluessel];
    this._linien = linien;
    this._hass
      .callWS({ type: "frontend/set_user_data", key: LINIEN_SPEICHER, value: linien })
      .catch((err) => {
        console.warn("HeatNexus: Linienwahl liegt nur im Browser", err);
        try {
          window.localStorage.setItem(LINIEN_SPEICHER, JSON.stringify(linien));
        } catch (fehler) {
          /* Ohne Speicher gilt die Wahl bis zum Neuladen. */
        }
      });
  }

  _linienAusBrowser() {
    try {
      return JSON.parse(window.localStorage.getItem(LINIEN_SPEICHER) || "null");
    } catch (err) {
      return null;
    }
  }

  /** Hält die Höhe des Diagramms frei, bis es geladen ist. Home Assistant zeichnet je Einheit eines. */
  _diagrammPlatz(platz, kennungen) {
    const zustaende = (this._hass && this._hass.states) || {};
    const einheiten = kennungen.map((kennung) => zustaende[kennung]?.attributes?.unit_of_measurement).filter(Boolean);
    platz.classList.add("diagrammplatz");
    platz.style.setProperty("--diagramme", String(new Set(einheiten).size));
  }

  async _verlaufNeuLaden(platz, gewaehlt) {
    platz.dataset.entities = JSON.stringify([...gewaehlt]);
    this._diagrammPlatz(platz, [...gewaehlt]);
    // Home Assistant zeichnet ohne Linie eine Fehlerkarte; der Hinweis steht schon bei den Chips.
    if (!gewaehlt.size) {
      this._verlaufskarteTauschen(platz, null);
      return;
    }
    const helfer = await kartenhelfer();
    if (!helfer || !this.shadowRoot.contains(platz)) return;
    const karte = helfer.createCardElement(this._verlaufskonfig(platz));
    karte.dataset.sprache = platz.dataset.sprache || "";
    karte.hass = this._kartenHass(karte);
    this._verlaufskarteTauschen(platz, karte);
  }

  /** Die Legende nennt den Titel wie der Chip; der volle Name mit Anlage und Gerät ist am Handy zu lang. */
  _verlaufskonfig(platz) {
    const namen = JSON.parse(platz.dataset.namen || "{}");
    return {
      type: "history-graph",
      hours_to_show: Number(platz.dataset.stunden) || 24,
      entities: JSON.parse(platz.dataset.entities).map((entity) => (namen[entity] ? { entity, name: namen[entity] } : entity)),
    };
  }

  /** Die Karte eines Platzes ersetzen; die alte bekommt danach keine Werte mehr. */
  _verlaufskarteTauschen(platz, karte) {
    this._verlaufskarten = this._verlaufskarten.filter((alt) => alt.parentElement !== platz);
    platz.replaceChildren(...(karte ? [karte] : []));
    if (karte) this._verlaufskarten.push(karte);
  }

  _verlaufReiter(anlage) {
    return [
      {
        id: "verlauf48",
        titel: "Verlauf (48 Stunden)",
        knoten: this._verlauf(anlage, 48),
        // Ein Diagramm über die halbe Breite liest sich schlechter als eines
        // über zwei Spalten; schmaler machen kann man es im Anordnen-Modus.
        breite: 2,
      },
      ...this._hybridDiagramme(anlage),
    ];
  }

  async _verlaufKarteLaden() {
    // `data-karte` trägt eine fertige Kartenkonfiguration (Hybridmanager),
    // `data-verlauf` den Verlauf mit wählbaren Linien.
    const plaetze = [...this.shadowRoot.querySelectorAll("[data-verlauf], [data-karte]")].filter(belegt);
    this._verlaufskarten = [];
    if (!plaetze.length) return;
    if (typeof IntersectionObserver === "function") this._diagrammeBeobachten(plaetze);
    else await this._diagrammeBauen(plaetze);
  }

  /** Baut ein Diagramm erst in der Nähe des Bildrands; in einer zugeklappten Karte erst beim Aufklappen. */
  _diagrammeBeobachten(plaetze) {
    const offen = new Set(plaetze);
    const bauen = (faellig) => {
      faellig.forEach((platz) => {
        offen.delete(platz);
        waechter.unobserve(platz);
      });
      // Wer schon eine Linie umgestellt hat, hat sein Diagramm bereits.
      const leer = faellig.filter((platz) => !platz.children.length);
      if (leer.length) this._diagrammeBauen(leer);
    };
    const waechter = new IntersectionObserver(
      (treffer) => bauen(treffer.filter((t) => t.isIntersecting).map((t) => t.target)),
      { rootMargin: SICHTNAEHE }
    );
    plaetze.forEach((platz) => waechter.observe(platz));
    const uhr = this._zeitgeber(
      () => bauen([...offen].filter((platz) => !platz.closest("details:not([open])"))),
      NACHLADEN_MS
    );
    this._aufbauAbbruch.signal.addEventListener("abort", () => {
      waechter.disconnect();
      this._zeitgeberLoesen(uhr);
    });
  }

  async _diagrammeBauen(plaetze) {
    const helfer = await kartenhelfer();
    if (!helfer) return;
    // Beim Warten kann die Seite gewechselt haben; eine Karte ohne Platz bekäme sonst weiter Werte.
    plaetze.filter((platz) => this.shadowRoot.contains(platz) && belegt(platz)).forEach((platz) => {
      const karte = helfer.createCardElement(
        platz.dataset.karte
          ? JSON.parse(platz.dataset.karte)
          : this._verlaufskonfig(platz)
      );
      karte.dataset.sprache = platz.dataset.sprache || "";
      karte.hass = this._kartenHass(karte);
      this._verlaufskarteTauschen(platz, karte);
    });
  }

  /**
   * Diagramme von Home Assistant formatieren nach `hass.locale` und `formatEntityState`.
   * Beide bekommen die Sprache der Anlage; im Profil gewählte Formate bleiben.
   */
  _kartenHass(karte) {
    const hass = this._hass;
    const sprache = (karte && karte.dataset && karte.dataset.sprache) || this._panelSprache();
    if (!hass || !hass.locale || hass.locale.language === sprache) return hass;
    if (!this._kartenHassMerker || this._kartenHassMerker.hass !== hass) this._kartenHassMerker = { hass, je: {} };
    const je = this._kartenHassMerker.je;
    if (!je[sprache]) {
      const zustandText = (zustand, wert) => {
        // Eine Zahl (kein Text) zeigt wie bei Home Assistant höchstens drei Nachkommastellen.
        const roh = typeof wert === "number" ? String(Number(wert.toFixed(3))) : wert;
        const mitWert = roh === undefined ? zustand : { ...zustand, state: String(roh) };
        return (zustand && this._zahlZustand(zustand.entity_id, mitWert, sprache)) || hass.formatEntityState(zustand, wert);
      };
      je[sprache] = { ...hass, locale: { ...hass.locale, language: sprache }, formatEntityState: zustandText };
    }
    return je[sprache];
  }
  };
