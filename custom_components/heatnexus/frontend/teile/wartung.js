/**
 * Reiter „Wartung“.
 *
 * Pflege und Brennstoff als Kacheln aus dem Stand der Auswertung, dazu
 * Zählerstände und weitere Werte als Listen, die die Integration fertig
 * zusammenstellt. Was die Auswertung für einen Kessel nicht kennt, bleibt Liste.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

// `43/78` Befüllgrad Lagerraum: rechnet die Steuerung selbst, unabhängig vom Vorrat der Auswertung.
const BEFUELLGRAD_LAGERRAUM = "43/78";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const WartungMixin = (Basis) =>
  class extends Basis {
    // -------------------------------------------------------------------
    // Reiter „Wartung"
    // -------------------------------------------------------------------
    _wartung(anlage) {
      const wartung = anlage.wartung || {};
      const pflege = this._befundGruppenVon(anlage, ["pflege"]);
      const lager = this._befundGruppenVon(anlage, ["brennstoff"]);
      // Wo die Auswertung die Pflege eines Kessels kennt, steht sein Restwert im Fenster der Kachel.
      const mitPflege = new Set(pflege.map((gruppe) => gruppe.stellen[0].abschnitt.kennung));
      const rest = (wartung.restlaufzeiten || []).filter((zeile) => !mitPflege.has(zeile.geraet));
      return [
        { id: "pflege", titel: "Pflege", knoten: this._wartungPflege(pflege) },
        { id: "restlaufzeiten", titel: "Restlaufzeiten", knoten: this._wartungListe("Restlaufzeiten", rest) },
        { id: "brennstoff", titel: "Brennstoff", knoten: this._wartungBrennstoff(lager, wartung) },
        { id: "zaehler", titel: "Zählerstände", knoten: this._wartungListe("Zählerstände", wartung.zaehler) },
        { id: "weiteres", titel: "Weiteres", knoten: this._wartungListe("Weiteres", wartung.weitere) },
        { id: "abruf", titel: "Abruf", knoten: this._abrufKarte(anlage) },
        { id: "ebene", titel: "Service- und Werksebene", knoten: this._ebeneKarte(anlage) },
      ];
    }

    /** Eine Karte mit Wertzeilen; ohne Zeilen keine Karte. */
    _wartungListe(titel, zeilen) {
      if (!zeilen || !zeilen.length) return null;
      const karte = this._karte(titel);
      this._wartungZeilen(karte, zeilen);
      return karte;
    }

    _wartungZeilen(karte, zeilen) {
      // Mischt eine Karte mehrere Anlagenteile, trennt sie eine Zwischenzeile
      // mit dem Namen – sonst bliebe offen, ob ein Zähler zum Kessel oder zur
      // Wärmepumpe gehört.
      const gemischt = new Set(zeilen.map((zeile) => zeile.teil)).size > 1;
      let vorher = null;
      zeilen.forEach((zeile) => {
        if (gemischt && zeile.teil !== vorher) {
          const kopf = document.createElement("div");
          kopf.className = "status-abschnitt";
          kopf.textContent = zeile.teil;
          karte.appendChild(kopf);
          vorher = zeile.teil;
        }
        karte.appendChild(this._statuszeile(zeile.entity, zeile.titel));
      });
    }

    /**
     * Wie viele Kacheln einer Karte einen Hinweis tragen; ohne Hinweis „unauffällig“.
     * Fehlt einer Kachel der Wert, nennt `ohneWert` das statt „unauffällig“.
     */
    _wartungKopfzahl(karte, stellen, ohneWert = null) {
      const hinweise = stellen.filter((s) => s.b.status === "hinweis" && !this._befundLeer(s.b)).length;
      const offen = !hinweise && ohneWert !== null && stellen.some((s) => this._befundLeer(s.b));
      const marke = knoten("span", "befund-kopfzahl");
      const text = hinweise
        ? this._tMit(hinweise === 1 ? "{n} Hinweis" : "{n} Hinweise", { n: hinweise })
        : offen ? ohneWert : this._t("unauffällig");
      const stand = hinweise ? "hinweis" : offen ? "offen" : "unauffaellig";
      marke.append(knoten("i", `befund-punkt st-${stand}`), knoten("span", null, text));
      const kopf = karte.querySelector(".kartenkopf");
      kopf.insertBefore(marke, kopf.querySelector(".fragezeichen"));
    }

    /** Der Gerätename über den Kacheln, wenn eine Karte mehrere Kessel zeigt. */
    _wartungGeraet(karte, gruppe, mehrere) {
      if (!mehrere || !gruppe.name) return;
      const name = knoten("div", "befund-gruppenname", gruppe.name);
      name.dataset.roh = "";
      karte.appendChild(name);
    }

    /** Karte „Pflege“: je Pflege eine Kachel mit der Frist als Spur. */
    _wartungPflege(gruppen) {
      if (!gruppen.length) return null;
      const karte = this._karte("Pflege");
      karte.classList.add("befund-karte");
      this._wartungKopfzahl(karte, gruppen.flatMap((gruppe) => gruppe.stellen));
      gruppen.forEach((gruppe) => {
        this._wartungGeraet(karte, gruppe, gruppen.length > 1);
        karte.appendChild(this._befundGruppenteile(gruppe)[1]);
      });
      return karte;
    }

    /**
     * Karte „Brennstoff“: je Kessel der Vorrat im Lager als Kachel, daneben seine Werte von
     * der Steuerung, am Fuß die Eingaben. Ohne Lager in der Auswertung bleibt die Liste.
     */
    _wartungBrennstoff(gruppen, wartung) {
      const zeilen = wartung.brennstoff || [];
      if (!gruppen.length) return this._wartungListe("Brennstoff", zeilen);
      const karte = this._karte("Brennstoff");
      karte.classList.add("befund-karte");
      this._wartungKopfzahl(karte, gruppen.flatMap((gruppe) => gruppe.stellen), this._t("Vorrat fehlt"));
      const geraete = new Set();
      gruppen.forEach((gruppe) => {
        const [stelle] = gruppe.stellen;
        const geraet = stelle.abschnitt.kennung;
        geraete.add(geraet);
        this._wartungGeraet(karte, gruppe, gruppen.length > 1);
        const kacheln = knoten("div", "befund-kacheln");
        kacheln.appendChild(this._befundKachel(stelle));
        // Vorrat und Reichweite rechnet die Auswertung selbst; die Kachel zeigt sie schon.
        const eigene = [stelle.b.entity, (stelle.b.eingabe || {}).entity];
        const werte = zeilen.filter((zeile) => zeile.geraet === geraet && !eigene.includes(zeile.entity));
        werte.forEach((zeile) => kacheln.appendChild(this._wartungWertkachel(zeile)));
        // Vorrat und Befüllgrad weichen voneinander ab; der Satz sagt, woher jeder stammt.
        const satz = werte.some((zeile) => zeile.adresse === BEFUELLGRAD_LAGERRAUM)
          ? knoten("div", "befund-leise befund-lagersatz", this._t("Der Vorrat im Lager folgt den eingetragenen Lieferungen. Die Steuerung rechnet den Befüllgrad Lagerraum ab dem letzten Warnlevel Lagerraum."))
          : null;
        const tasten = (wartung.tasten || []).filter((taste) => taste.geraet === geraet);
        karte.append(...[kacheln, satz, this._wartungLagertasten(stelle.b, tasten)].filter(Boolean));
      });
      const uebrige = zeilen.filter((zeile) => !geraete.has(zeile.geraet));
      if (uebrige.length) this._wartungZeilen(karte, uebrige);
      return karte;
    }

    /** Ein Wert der Steuerung als Kachel; ein Tipp öffnet seinen Verlauf. */
    _wartungWertkachel(zeile) {
      const kachel = knoten("div", "befund-kachel wert");
      const name = knoten("span", "befund-kachelname", zeile.titel);
      name.dataset.roh = "";
      const kopf = knoten("span", "befund-kachelkopf");
      kopf.appendChild(name);
      const wert = knoten("span", "befund-kachelwert");
      kachel.append(kopf, wert);
      this._bindungen.push(() => {
        wert.textContent = this._text(zeile.entity);
      });
      return this._klickbar(kachel, zeile.entity);
    }

    /** Die Tasten am Lager stehen immer da, auch bevor ein Vorrat bekannt ist. */
    _wartungLagertasten(b, tasten) {
      const leiste = knoten("div", "zp-karteleiste befund-lagertasten");
      const eingabe = b.eingabe && b.eingabe.entity ? b.eingabe : null;
      if (eingabe) {
        leiste.append(
          this._wartungTaste(this._t("Lieferung eintragen"), () => this._befundBefuellung(eingabe.entity, b), true),
          this._wartungTaste(this._t("Vorrat zählen"), () => this._befundBestand(eingabe.entity, b))
        );
      }
      tasten.forEach((taste) => leiste.appendChild(this._wartungBehaelter(taste)));
      return leiste.children.length ? leiste : null;
    }

    _wartungTaste(text, beiKlick, betont = false) {
      const taste = knoten("button", `zp-taste${betont ? " betont" : ""}`, text);
      taste.type = "button";
      taste.addEventListener("click", beiKlick);
      return taste;
    }

    /** „Vorratsbehälter befüllt“ der BioWIN: Rückfrage, dann die Taste der Steuerung drücken. */
    _wartungBehaelter(eintrag) {
      const taste = this._wartungTaste(eintrag.titel, async () => {
        const frage = this._t("Den Vorratsbehälter als befüllt bestätigen? Die Steuerung zählt den Verbrauch ab jetzt neu.");
        if (!(await this._bestaetigen(eintrag.titel, frage))) return;
        try {
          await this._hass.callService("button", "press", { entity_id: eintrag.entity });
          this._melden(this._t("An die Steuerung übertragen."));
        } catch (err) {
          console.warn("HeatNexus: Vorratsbehälter nicht bestätigt", err);
          this._melden(this._t("Die Steuerung hat die Eingabe nicht angenommen."));
        }
      });
      taste.dataset.roh = "";
      // Mit Saugturbine sperrt die Integration die Taste; dann ist sie auch hier nicht bedienbar.
      this._bindungen.push(() => {
        const zustand = this._zustand(eintrag.entity);
        taste.disabled = !zustand || zustand.state === "unavailable";
      });
      return taste;
    }
  };
