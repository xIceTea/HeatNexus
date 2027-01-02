/**
 * Die Bausteine, aus denen jede Karte besteht.
 *
 * Karte, Klappkarte, Symbol, Hinweis und das „?“ mit seinem Erklärfenster.
 * Sie tragen kein Wissen über die Anlage – deshalb stehen sie für sich und
 * nicht zwischen den Karten, die sie benutzen.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { ablegen } from "../ordnung.js";

/** Welche Klappkarten offen sind, für die Browsersitzung: Home Assistant baut das Panel nach jedem Seitenwechsel neu. */
const FALT_SPEICHER = "heatnexus.klappkarten";

// So lange leuchtet ein angesprungenes Element auf, in Millisekunden.
const AUFLEUCHTEN_MS = 1600;

// Diese Methoden laufen immer am Element selbst, auch aus der Sicht einer Anlage heraus:
// Sie zeichnen die ganze Fläche oder wählen die Sprache selbst.
const AM_ELEMENT = new Set(["_zeichnen", "_aufbauen", "_aktualisieren", "_sicht", "_inSprache"]);

/** Ob zwischen `ziel` und `schleier` ein Bereich liegt, der sich in Richtung `schub` noch bewegen lässt. */
function kannScrollen(ziel, schleier, schub) {
  for (let stelle = ziel; stelle && stelle !== schleier; stelle = stelle.parentNode) {
    const hoehe = stelle.scrollHeight || 0;
    const sicht = stelle.clientHeight || 0;
    if (hoehe <= sicht + 1) continue;
    if (schub < 0 && stelle.scrollTop > 0) return true;
    if (schub > 0 && stelle.scrollTop + sicht < hoehe - 1) return true;
  }
  return false;
}

export const BausteineMixin = (Basis) =>
  class extends Basis {
    /**
     * Ein Text in der eingestellten Sprache.
     *
     * Der deutsche Text ist der Schlüssel; ohne Eintrag bleibt er stehen. Das
     * Wörterbuch kommt vom Server (`texte.py`), hier wird nichts übersetzt.
     */
    _t(text) {
      return (this._texte && this._texte[text]) || text;
    }

    /** Übersetzen und Platzhalter wie `{von}` einsetzen. */
    _tMit(text, werte) {
      return this._tRoh(text, Object.fromEntries(Object.entries(werte).map(([name, wert]) => [name, this._dezimal(String(wert))])));
    }

    /** Wie `_tMit`, aber wörtlich: Der Punkt einer Softwarefassung ist kein Dezimalzeichen. */
    _tRoh(text, werte) {
      return Object.entries(werte).reduce((satz, [schluessel, wert]) => satz.split(`{${schluessel}}`).join(wert), this._t(text));
    }

    /** Ob überhaupt etwas zu übersetzen ist. */
    get _uebersetzt() {
      return Boolean(this._texte && Object.keys(this._texte).length);
    }

    /**
     * Dieselbe Oberfläche mit dem Wörterbuch einer Anlage, die eine eigene Sprache spricht.
     * Was über die Sicht entsteht, hält sie fest: Bindungen, Klicks und Rückfragen übersetzen
     * später mit demselben Wörterbuch. Zustand und eingebaute Methoden bleiben am Element.
     */
    _sicht(anlage) {
      const texte = anlage && anlage.texte;
      if (!texte) return this;
      if (!this._sichten) this._sichten = new WeakMap();
      if (!this._sichten.has(anlage)) {
        const sicht = new Proxy(this, {
          get(ziel, name) {
            if (name === "_texte") return texte;
            if (name === "_sprache") return anlage.sprache;
            if (name === "_zustaende" && anlage.zustaende) return anlage.zustaende;
            const amElement = AM_ELEMENT.has(name) || name in HTMLElement.prototype;
            const wert = Reflect.get(ziel, name, amElement ? ziel : sicht);
            return amElement && typeof wert === "function" ? wert.bind(ziel) : wert;
          },
          set: (ziel, name, wert) => Reflect.set(ziel, name, wert, ziel),
        });
        this._sichten.set(anlage, sicht);
      }
      return this._sichten.get(anlage);
    }

    /** Einen Teil der Anlage in ihrer Sprache bauen; `lang` hält den Rahmen davon fern. */
    _inSprache(anlage, bauen) {
      const sicht = this._sicht(anlage);
      const knoten = bauen(sicht);
      if (sicht !== this && knoten) {
        sicht._uebersetzen(knoten);
        knoten.setAttribute("lang", anlage.sprache || "");
      }
      return knoten;
    }

    /** Wie `_inSprache`, nur für eine Kartenliste: Jede Karte mit Knoten trägt die Sprache ihrer Anlage. */
    _kartenInSprache(anlage, bauen) {
      const karten = (bauen(this._sicht(anlage)) || []).filter((karte) => karte && karte.knoten);
      karten.forEach((karte) => this._inSprache(anlage, () => karte.knoten));
      return karten;
    }

    /**
     * Den fertigen Baum in die eingestellte Sprache bringen.
     *
     * Fängt, was beim Aufbau entsteht; später gesetzte Texte gehen einzeln
     * durch `_t`. Auf Deutsch kehrt die Methode sofort zurück.
     */
    _uebersetzen(wurzel) {
      if (!wurzel || !this._uebersetzt) return;
      const merkmale = ["title", "aria-label", "placeholder"];
      const gehe = (knoten) => {
        // Das Stylesheet ist ein Textknoten von zigtausend Zeichen und trägt
        // nichts zum Lesen bei.
        if (knoten.tagName === "STYLE" || knoten.tagName === "SCRIPT") return;
        // Namen aus der Anlage (`data-roh`) bleiben, wie sie sind.
        if (knoten.dataset && knoten.dataset.roh !== undefined) return;
        // Ein Teil mit eigener Sprache ist schon übersetzt.
        if (knoten !== wurzel && knoten.getAttribute && knoten.getAttribute("lang")) return;
        if (knoten.getAttribute) {
          merkmale.forEach((merkmal) => {
            const wert = knoten.getAttribute(merkmal);
            const ersatz = wert && this._t(wert);
            if (ersatz && ersatz !== wert) knoten.setAttribute(merkmal, ersatz);
          });
        }
        // Ein Knoten ohne Kinder trägt seinen Text selbst.
        const kinder = knoten.childNodes;
        if (!kinder || !kinder.length) {
          // Geschrieben wird nur bei einem Treffer: Sonst ginge der Abstand
          // um den Text verloren, den `trim` hier abschneidet.
          // Zwei Zeichen sind kein Wort: Wochentagskürzel setzen ihre Erbauer
          // selbst um, ein fremdes „So" oder „Do" bleibt stehen.
          const text = (knoten.textContent || "").trim();
          const ersatz = text.length > 2 && this._t(text);
          if (ersatz && ersatz !== text) knoten.textContent = ersatz;
          return;
        }
        Array.from(kinder).forEach(gehe);
      };
      gehe(wurzel);
    }

    /**
     * Eine Karte zuklappbar machen.
     *
     * Der Kartenkopf wird zur Zusammenfassung, der Rest verschwindet, bis man
     * daraufdrückt. Gebaut wird der Inhalt trotzdem – nur so stimmen die
     * Bindungen, wenn jemand aufklappt, ohne dass die Ansicht neu entsteht.
     */
    _klappbar(karte) {
      if (!karte) return null;
      const kopf = karte.querySelector(".kartenkopf");
      const details = document.createElement("details");
      details.className = "karte klappkarte";
      const zusammenfassung = document.createElement("summary");
      if (kopf) {
        while (kopf.firstChild) zusammenfassung.appendChild(kopf.firstChild);
        kopf.remove();
      }
      zusammenfassung.appendChild(this._symbolKnoten("mdi:chevron-down", "pfeil"));
      details.appendChild(zusammenfassung);
      while (karte.firstChild) details.appendChild(karte.firstChild);
      return details;
    }

    /**
     * Eine Karte mit Stand im Kopf, die ein Tipp auf den Kopf auf- und zuklappt; der Zustand bleibt je `kennung` gemerkt.
     * `kopf` sind Knoten für den Stand; mit der Klasse `falt-leise` stehen sie nur an der zugeklappten Karte.
     * Ein neuer `anlass` öffnet die Karte einmal; `null` heißt: noch nicht bekannt.
     * `offen` gilt, bis jemand die Karte auf- oder zuklappt.
     */
    _faltkarte(karte, { kennung, titel, kopf = [], anlass = "", offen = false }) {
      const zeile = karte.querySelector(".kartenkopf");
      const inhalt = document.createElement("div");
      inhalt.className = "falt-inhalt";
      [...karte.children].filter((kind) => kind !== zeile).forEach((kind) => inhalt.appendChild(kind));
      this._faltZaehler = (this._faltZaehler || 0) + 1;
      inhalt.id = `falt-inhalt-${this._faltZaehler}`;
      const stand = document.createElement("span");
      stand.className = "falt-stand";
      stand.id = `falt-stand-${this._faltZaehler}`;
      stand.append(...kopf);
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "falt-taste";
      taste.setAttribute("aria-label", this._t(titel));
      taste.setAttribute("aria-controls", inhalt.id);
      taste.setAttribute("aria-describedby", stand.id);
      taste.appendChild(this._symbolKnoten("mdi:chevron-down", "pfeil"));
      zeile.insertBefore(stand, zeile.querySelector(".fragezeichen"));
      zeile.appendChild(taste);
      karte.classList.add("faltkarte");
      karte.appendChild(inhalt);
      const zeigen = (auf) => {
        karte.classList.toggle("auf", auf);
        inhalt.hidden = !auf;
        taste.setAttribute("aria-expanded", String(auf));
      };
      zeigen(this._faltOffen(kennung, anlass, offen));
      taste.addEventListener("click", () => {
        const auf = inhalt.hidden;
        zeigen(auf);
        this._faltMerken(kennung, { ...this._faltStaende()[kennung], auf });
      });
      return karte;
    }

    /** Ob eine Klappkarte offen steht. Endet der Anlass, bleibt sie offen, damit sich beim Lesen nichts schließt. */
    _faltOffen(kennung, anlass, offen) {
      const alt = this._faltStaende()[kennung] || { auf: offen, anlass: "" };
      if (anlass === null || anlass === alt.anlass) return alt.auf;
      const neu = { auf: alt.auf || Boolean(anlass), anlass };
      this._faltMerken(kennung, neu);
      return neu.auf;
    }

    _faltStaende() {
      if (!this._faltStand) {
        try {
          this._faltStand = JSON.parse(window.sessionStorage.getItem(FALT_SPEICHER) || "{}") || {};
        } catch (err) {
          // Ohne Sitzungsspeicher gilt der Zustand bis zum nächsten Seitenwechsel.
          this._faltStand = {};
        }
      }
      return this._faltStand;
    }

    _faltMerken(kennung, stand) {
      this._faltStand = { ...this._faltStaende(), [kennung]: stand };
      try {
        window.sessionStorage.setItem(FALT_SPEICHER, JSON.stringify(this._faltStand));
      } catch (err) {
        // Siehe `_faltStaende`.
      }
    }

    /** Text für den Stand im Kopf einer Klappkarte, nur an der zugeklappten Karte. */
    _faltText(text) {
      const el = document.createElement("span");
      el.className = "falt-text falt-leise";
      el.textContent = text;
      return el;
    }

    /** Eine Karte mit Überschrift; Vorleser hören sie als Gruppe und damit, wozu eine Taste darin gehört. */
    _karte(titel, hilfe) {
      const karte = document.createElement("div");
      karte.className = "karte";
      if (titel) {
        const kopf = document.createElement("div");
        kopf.className = "kartenkopf";
        const ueberschrift = document.createElement("h2");
        ueberschrift.textContent = titel;
        this._kartenZaehler = (this._kartenZaehler || 0) + 1;
        ueberschrift.id = `karten-titel-${this._kartenZaehler}`;
        karte.setAttribute("role", "group");
        karte.setAttribute("aria-labelledby", ueberschrift.id);
        kopf.appendChild(ueberschrift);
        const text = hilfe || (this._hilfe && this._hilfe[titel]);
        if (text) kopf.appendChild(this._fragezeichen(titel, text));
        karte.appendChild(kopf);
      }
      return karte;
    }

    /**
     * Ein „?", das erklärt, was hier eigentlich passiert.
     *
     * Die Anlage bringt zu jeder Einstellung eine Erklärung mit – nur liegt die
     * Anleitung beim Heizen selten daneben. Der Text kommt aus der Integration;
     * abschalten lässt er sich in den Optionen. `name` steht für Vorleser anstelle des Titels.
     */
    _fragezeichen(titel, text, name = titel) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "fragezeichen";
      taste.textContent = this._t("?");
      taste.title = this._t("Erklärung");
      taste.setAttribute("aria-label", this._tMit("Erklärung zu {titel}", { titel: this._t(name) }));
      taste.addEventListener("click", (ereignis) => {
        ereignis.stopPropagation();
        // Eine Funktion liefert den Text erst beim Öffnen, für Erklärungen, die vom Zustand abhängen.
        this._erklaeren(titel, typeof text === "function" ? text() : text);
      });
      return taste;
    }

    /** Erklärung als Hinweisfenster – bewusst dieselbe Form wie die Rückfrage. */
    _erklaeren(titel, text) {
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = "dialog erklaerung";

      const ueberschrift = document.createElement("h3");
      ueberschrift.className = "dialog-titel";
      // Das Fenster entsteht nach dem Aufbau; `_uebersetzen` erreicht es nicht mehr.
      ueberschrift.textContent = this._t(titel);
      const inhalt = document.createElement("div");
      inhalt.className = "dialog-text";
      inhalt.textContent = this._t(text);

      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const schliessen = document.createElement("button");
      schliessen.type = "button";
      schliessen.className = "dialog-taste";
      schliessen.textContent = this._t("Schließen");
      leiste.appendChild(schliessen);

      dialog.append(ueberschrift, inhalt, leiste);
      schleier.appendChild(dialog);
      const weg = this._dialogOeffnen(schleier, { fokus: schliessen });
      schliessen.addEventListener("click", weg);
    }

    /**
     * Hängt ein fertig gebautes Fenster (Schleier mit `.dialog`) in die Oberfläche.
     *
     * Es sorgt für Rolle und Beschriftung, Escape, Klick daneben, eine Fokusfalle
     * und den Fokus zurück an den Auslöser. Alle Hörer hängen an einem
     * AbortController, den das Schließen und der Abbau der Oberfläche auslösen.
     * Das Ergebnis ist die Funktion zum Schließen; `beiAbbruch` läuft, wenn
     * Escape, ein Klick daneben oder der Abbau das Fenster schließen.
     */
    _dialogOeffnen(schleier, { fokus = null, beiAbbruch = null } = {}) {
      // Dialoge entstehen nach dem Übersetzungsdurchlauf; feste Texte holt er hier nach.
      this._uebersetzen(schleier);
      const dialog = schleier.querySelector(".dialog");
      const titel = dialog.querySelector(".dialog-titel");
      if (!dialog.getAttribute("role")) dialog.setAttribute("role", "dialog");
      dialog.setAttribute("aria-modal", "true");
      if (titel) {
        this._dialogZaehler = (this._dialogZaehler || 0) + 1;
        titel.id = titel.id || `dialog-titel-${this._dialogZaehler}`;
        dialog.setAttribute("aria-labelledby", titel.id);
      }
      const frage = dialog.querySelector(".dialog-text");
      if (frage) {
        frage.id = frage.id || `dialog-text-${(this._dialogZaehler = (this._dialogZaehler || 0) + 1)}`;
        dialog.setAttribute("aria-describedby", frage.id);
      }
      const ausloeser = this.shadowRoot.activeElement || null;
      const ausloeserFinden = ausloeser && this._fokusStelle(ausloeser);
      const abbruch = new AbortController();
      const stapel = this._dialogStapel || (this._dialogStapel = []);
      let offen = true;
      const zu = () => {
        if (!offen) return;
        offen = false;
        abbruch.abort();
        schleier.remove();
        const stelle = stapel.indexOf(abbrechen);
        if (stelle >= 0) stapel.splice(stelle, 1);
        if (ausloeser && this.shadowRoot.contains(ausloeser)) ausloeser.focus();
        else if (ausloeser && !this.shadowRoot.querySelector(".schleier")) ausloeserFinden()?.focus({ preventScroll: true });
      };
      const abbrechen = () => {
        if (!offen) return;
        zu();
        if (beiAbbruch) beiAbbruch();
      };
      const beiTaste = (ereignis) => {
        if (stapel[stapel.length - 1] !== abbrechen) return;
        if (ereignis.key === "Escape") abbrechen();
        else if (ereignis.key === "Tab") this._fokusHalten(dialog, ereignis);
        // Wer Enter gedrückt hält, öffnet das Fenster und bestätigte es sonst im selben Zug.
        else if (ereignis.key === "Enter" && ereignis.repeat) ereignis.preventDefault();
      };
      document.addEventListener("keydown", beiTaste, { signal: abbruch.signal });
      schleier.addEventListener(
        "click",
        (ereignis) => {
          if (ereignis.target === schleier) abbrechen();
        },
        { signal: abbruch.signal }
      );
      this._radImFensterHalten(schleier, abbruch.signal);
      this._scrollbarMerken(dialog, abbruch.signal);
      stapel.push(abbrechen);
      this.shadowRoot.appendChild(schleier);
      // Ein Fenster beginnt oben; der Fokus auf einer Taste der unteren Leiste scrollt es nicht dorthin.
      if (fokus) fokus.focus({ preventScroll: true });
      dialog.scrollTop = 0;
      return zu;
    }

    /** `scrollt` am Fenster, solange sein Inhalt nicht ganz hineinpasst; dann trägt die Leiste unten einen Schatten. */
    _scrollbarMerken(dialog, signal) {
      if (typeof ResizeObserver === "undefined") return;
      const beobachter = new ResizeObserver(() => dialog.classList.toggle("scrollt", dialog.scrollHeight > dialog.clientHeight + 1));
      beobachter.observe(dialog);
      signal.addEventListener("abort", () => beobachter.disconnect());
    }

    /**
     * Findet ein Bedienelement nach einem Neuaufbau wieder: gleiche Art, gleicher Text, gleiche Stelle.
     * Zahlen zählen nicht, sie ändern sich. Ist es weg, kommt der gewählte Reiter.
     */
    _fokusStelle(knoten) {
      const merkmal = (e) =>
        (e.textContent || e.getAttribute("aria-label") || e.title || "").replace(/[\d.,−-]+/g, "");
      const [rolle, text] = [knoten.getAttribute("role"), merkmal(knoten)];
      const gleiche = () =>
        [...this.shadowRoot.querySelectorAll(knoten.tagName)].filter(
          (e) => e.getAttribute("role") === rolle && merkmal(e) === text && !e.closest(".schleier")
        );
      const stelle = gleiche().indexOf(knoten);
      return () => gleiche()[stelle] || this.shadowRoot.querySelector(".reiter")?.querySelector('[aria-selected="true"]');
    }

    /** Mausrad und Wischen bewegen nur das Fenster; die Seite dahinter bleibt stehen, auch am Ende der Liste. */
    _radImFensterHalten(schleier, signal) {
      const anhalten = (ereignis, schub) => {
        if (!kannScrollen(ereignis.target, schleier, schub)) ereignis.preventDefault();
      };
      let wischY = 0;
      const optionen = { passive: false, signal };
      schleier.addEventListener("wheel", (ereignis) => anhalten(ereignis, ereignis.deltaY), optionen);
      schleier.addEventListener("touchstart", (ereignis) => (wischY = ereignis.touches[0].clientY), { passive: true, signal });
      schleier.addEventListener(
        "touchmove",
        (ereignis) => {
          const y = ereignis.touches[0].clientY;
          anhalten(ereignis, wischY - y);
          wischY = y;
        },
        optionen
      );
    }

    /** Tab bleibt im Fenster: vom letzten Bedienelement zurück zum ersten und umgekehrt. */
    _fokusHalten(dialog, ereignis) {
      const ziele = [...dialog.querySelectorAll("button, input, select, textarea, [tabindex]")].filter(
        (knoten) => !knoten.disabled && knoten.getAttribute("tabindex") !== "-1"
      );
      if (!ziele.length) return;
      const aktiv = this.shadowRoot.activeElement;
      const erstes = ziele[0];
      const letztes = ziele[ziele.length - 1];
      if (ereignis.shiftKey && (aktiv === erstes || !dialog.contains(aktiv))) {
        ereignis.preventDefault();
        letztes.focus();
      } else if (!ereignis.shiftKey && (aktiv === letztes || !dialog.contains(aktiv))) {
        ereignis.preventDefault();
        erstes.focus();
      }
    }

    /** Neu zeichnen; der Neuaufbau leert die Seite kurz, ohne Merken spränge sie nach oben. */
    _zeichnenAnOrt() {
      const lagen = this._scrollLagen();
      this._zeichnen();
      lagen.forEach(([element, oben]) => {
        element.scrollTop = oben;
      });
    }

    /** Alle gescrollten Vorfahren, auch über Shadow-Grenzen, mit ihrer Lage. */
    _scrollLagen() {
      const lagen = [];
      let element = this;
      while (element) {
        if (element.scrollTop > 0) lagen.push([element, element.scrollTop]);
        element = element.parentElement || (element.getRootNode && element.getRootNode().host) || null;
      }
      const seite = typeof document !== "undefined" ? document.scrollingElement : null;
      if (seite && seite.scrollTop > 0 && !lagen.some(([e]) => e === seite)) lagen.push([seite, seite.scrollTop]);
      return lagen;
    }

    /** Rollt die Seite an den Anfang; `false`, wenn sie schon oben steht. */
    _nachOben() {
      const lagen = this._scrollLagen();
      const ruhig = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
      lagen.forEach(([element]) => element.scrollTo({ top: 0, behavior: ruhig ? "auto" : "smooth" }));
      return lagen.length > 0;
    }

    /** Rollt ein Element ins Bild, gibt ihm den Fokus und lässt es kurz aufleuchten. */
    _anspringen(ziel) {
      if (ziel.tagName !== "BUTTON" && !ziel.getAttribute("tabindex")) ziel.setAttribute("tabindex", "-1");
      ziel.focus({ preventScroll: true });
      ziel.classList.add("angesprungen");
      setTimeout(() => ziel.classList.remove("angesprungen"), AUFLEUCHTEN_MS);
      const ruhig = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
      // Ein Bild später: Ein Aufbau an Ort und Stelle setzt danach noch die alte Lage der Seite.
      requestAnimationFrame(() => {
        // Was fast das Bild füllt, beginnt oben; mittig stünde sein Titel außerhalb.
        const block = ziel.offsetHeight > window.innerHeight / 2 ? "start" : "center";
        if (ziel.scrollIntoView) ziel.scrollIntoView({ block, behavior: ruhig ? "auto" : "smooth" });
      });
    }

    /** Schließt alle offenen Fenster, zuletzt geöffnetes zuerst; der Abbau der Oberfläche ruft es. */
    _dialogeSchliessen() {
      const stapel = this._dialogStapel || [];
      while (stapel.length) stapel[stapel.length - 1]();
    }

    _symbolKnoten(symbol, klasse) {
      const ikone = document.createElement("ha-icon");
      ikone.setAttribute("icon", symbol);
      if (klasse) ikone.className = klasse;
      return ikone;
    }

    /**
     * Ein Eintrag zum Umsortieren in der Anordnung: Der Rahmen umschließt den Inhalt und eine Leiste
     * mit „Nach vorn“, „Nach hinten“, Trenner und „Entfernen“, wie am Rahmen eines Reiters (`_reiterGriffe`).
     * `sichtbar` ist die Reihenfolge der gezeigten Kennungen; am Rand ist der Pfeil gesperrt. Mit `senkrecht`
     * zeigen die Pfeile nach oben und unten; ohne `entfernen` fehlen Trenner und „Entfernen“.
     * `name` nennt Vorlesern den Eintrag, zu dem die Tasten gehören.
     */
    _schieberahmen(inhalt, { kennung, name = "", sichtbar = [], schieben, entfernen, senkrecht = false }) {
      const stelle = sichtbar.indexOf(kennung);
      const griff = (symbol, titel, gesperrt, aktion) => {
        const taste = document.createElement("button");
        taste.type = "button";
        taste.className = "reiter-griff";
        taste.title = this._t(titel);
        taste.setAttribute("aria-label", [this._t(titel), name].filter(Boolean).join(": "));
        taste.disabled = gesperrt;
        taste.appendChild(this._symbolKnoten(symbol));
        taste.addEventListener("click", aktion);
        return taste;
      };
      const pfeil = (symbol, titel, richtung) => {
        const taste = griff(symbol, titel, !sichtbar[stelle + richtung], () => {
          // Nach dem Neuzeichnen bleibt der Fokus am Eintrag; am Rand an seiner anderen Taste.
          const weiter = sichtbar[stelle + 2 * richtung] ? richtung : -richtung;
          this._tastaturFokus = `[data-schieben="${kennung}|${weiter}"]`;
          schieben(richtung);
        });
        taste.dataset.schieben = `${kennung}|${richtung}`;
        return taste;
      };
      const trenner = document.createElement("span");
      trenner.className = "trenner";
      const leiste = document.createElement("div");
      leiste.className = "schiebeleiste";
      if (schieben) leiste.append(
        senkrecht ? pfeil("mdi:chevron-up", "Nach oben", -1) : pfeil("mdi:chevron-left", "Nach vorn", -1),
        senkrecht ? pfeil("mdi:chevron-down", "Nach unten", 1) : pfeil("mdi:chevron-right", "Nach hinten", 1)
      );
      if (schieben && entfernen) leiste.append(trenner);
      if (entfernen) leiste.append(griff("mdi:close", "Entfernen", false, entfernen));
      const rahmen = document.createElement("div");
      rahmen.className = "schieberahmen";
      rahmen.setAttribute("role", "group");
      if (name) rahmen.setAttribute("aria-label", name);
      rahmen.append(inhalt, leiste);
      return rahmen;
    }

    /** Eine beschriftete Taste „+ …“ im Kopf einer Karte in der Anordnung; `karte` nennt Vorlesern die Karte. */
    _plusTaste(beschriftung, titel, aktion, karte) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "befund-plus";
      taste.title = this._t(titel);
      taste.setAttribute("aria-label", [this._t(titel), karte && this._t(karte)].filter(Boolean).join(": "));
      taste.textContent = this._t(beschriftung);
      taste.addEventListener("click", aktion);
      return taste;
    }

    /**
     * Ziehen und Ablegen innerhalb einer Reihe: `setzen` bekommt die neue Folge der Kennungen.
     * Die Karte darum zieht nur an ihrem Griff; ein Eintrag aus einer anderen Reihe wird nicht angenommen.
     * Mit `senkrecht` entscheidet die obere oder untere Hälfte, ob davor oder dahinter abgelegt wird.
     */
    _ziehenInReihe(eintrag, kennung, kennungen, setzen, { senkrecht = false } = {}) {
      eintrag.draggable = true;
      const meins = () => this._gezogenInReihe && kennungen.includes(this._gezogenInReihe);
      eintrag.addEventListener("dragstart", (ereignis) => {
        ereignis.stopPropagation();
        this._gezogenInReihe = kennung;
        ereignis.dataTransfer.effectAllowed = "move";
        ereignis.dataTransfer.setData("text/plain", kennung);
      });
      eintrag.addEventListener("dragend", () => (this._gezogenInReihe = null));
      eintrag.addEventListener("dragover", (ereignis) => {
        if (!meins() || this._gezogenInReihe === kennung) return;
        ereignis.preventDefault();
        ereignis.stopPropagation();
        const feld = eintrag.getBoundingClientRect();
        const davor = senkrecht ? ereignis.clientY < feld.top + feld.height / 2 : ereignis.clientX < feld.left + feld.width / 2;
        eintrag.classList.toggle("ziel-vor", davor);
        eintrag.classList.toggle("ziel-nach", !davor);
      });
      eintrag.addEventListener("dragleave", () => eintrag.classList.remove("ziel-vor", "ziel-nach"));
      eintrag.addEventListener("drop", (ereignis) => {
        const davor = eintrag.classList.contains("ziel-vor");
        eintrag.classList.remove("ziel-vor", "ziel-nach");
        if (!meins()) return;
        ereignis.preventDefault();
        ereignis.stopPropagation();
        const gezogen = this._gezogenInReihe;
        this._gezogenInReihe = null;
        if (gezogen !== kennung) setzen(ablegen(kennungen, gezogen, kennung, davor));
      });
    }

    /**
     * Ein Fenster zum An- und Abwählen, nach Gruppen gegliedert: `gruppen` ist eine Liste aus
     * `{ titel, zeilen: [[knoten, wahl]] }`; Antippen ruft `umschalten(wahl)`, die Häkchen folgen der Menge `gewaehlt()`.
     * Eine Gruppe mit `zu` ist eingeklappt und nennt ihre Anzahl; steht sonst nichts im Fenster, ist sie offen.
     * Mit `standard: { eigen, tun }` steht „Standard wiederherstellen“ in der Leiste, bedienbar bei eigener Wahl.
     */
    _wahlfenster({ klasse, titel, ort, hinweis, gruppen, gewaehlt, umschalten, standard }) {
      const knoten = (tag, name, text) => {
        const el = document.createElement(tag);
        el.className = name;
        if (text !== undefined) el.textContent = text;
        return el;
      };
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", `dialog befund-fenster imblick-auswahl ${klasse || ""}`.trim());
      const wo = knoten("div", "befund-leise befund-ort", ort || "");
      wo.dataset.roh = "";
      const liste = knoten("div", "imblick-liste");
      liste.appendChild(knoten("div", "befund-leise", this._t(hinweis)));
      const alle = [];
      gruppen.forEach((gruppe) => {
        if (!gruppe.zeilen.length) return;
        const kopf = knoten(gruppe.zu ? "summary" : "div", "imblick-gruppe");
        const name = knoten("span", "", gruppe.titel);
        name.dataset.roh = "";
        kopf.appendChild(name);
        const bereich = gruppe.zu ? knoten("details", "imblick-weitere") : liste;
        if (gruppe.zu) {
          kopf.append(knoten("span", "imblick-anzahl", String(gruppe.zeilen.length)), this._symbolKnoten("mdi:chevron-down", "pfeil"));
          bereich.open = !gruppen.some((andere) => !andere.zu && andere.zeilen.length);
          liste.appendChild(bereich);
        }
        bereich.appendChild(kopf);
        gruppe.zeilen.forEach(([zeile, wahl]) => {
          alle.push([zeile, wahl]);
          bereich.appendChild(zeile);
        });
      });
      const zurueck = standard ? knoten("button", "dialog-taste wahl-standard", this._t("Standard wiederherstellen")) : null;
      const auffrischen = () => {
        const an = gewaehlt();
        alle.forEach(([zeile, wahl]) => zeile.setAttribute("aria-pressed", String(an.has(wahl))));
        if (zurueck) zurueck.disabled = !standard.eigen();
      };
      alle.forEach(([zeile, wahl]) =>
        zeile.addEventListener("click", () => {
          umschalten(wahl);
          auffrischen();
        })
      );
      auffrischen();
      const leiste = knoten("div", "dialog-leiste");
      if (zurueck) {
        zurueck.type = "button";
        zurueck.addEventListener("click", () => {
          standard.tun();
          auffrischen();
        });
        leiste.appendChild(zurueck);
      }
      const schliessen = knoten("button", "dialog-taste", this._t("Schließen"));
      schliessen.type = "button";
      leiste.appendChild(schliessen);
      dialog.append(knoten("h3", "dialog-titel", this._t(titel)), wo, liste, leiste);
      schleier.appendChild(dialog);
      const zu = this._dialogOeffnen(schleier, { fokus: schliessen });
      schliessen.addEventListener("click", zu);
    }

    /**
     * Eine Meldung in die Leiste von Home Assistant geben.
     *
     * Ohne sie bleibt ein misslungenes Speichern in der Entwicklerkonsole
     * stehen: Die Karte springt zurück, beim nächsten Laden ist sie weg.
     */
    _melden(text) {
      this.dispatchEvent(
        new CustomEvent("hass-notification", {
          detail: { message: this._t(text) },
          bubbles: true,
          composed: true,
        })
      );
    }

    /** Die Zeile über den Karten einer Anlage hinter der LON-Bridge; ohne Karten oder mit Bedienung keine. */
    _nurLesendKarte(karten) {
      if (!this._nurLesend || !(karten || []).length) return [];
      const knoten = this._hinweisKnoten(this._t(this._korrekturStellbar
        ? "Über die LON-Bridge lässt sich nur die Behaglichkeitskorrektur verstellen. Alles andere stellst du am Bediengerät ein."
        : "Über die LON-Bridge liest HeatNexus nur. Verstellen lässt sich die Anlage am Bediengerät."));
      knoten.classList.add("nur-lesend");
      return [{ id: "nur-lesend", titel: "LON-Bridge", knoten, fest: true }];
    }

    _hinweisKnoten(text) {
      const hinweis = document.createElement("div");
      hinweis.className = "hinweis";
      hinweis.textContent = text;
      return hinweis;
    }
  };
