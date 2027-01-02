/**
 * Reiter „Steuerung“ – die Anlage bedienen.
 *
 * Heizkreis mit Sollwertregler, Eco und Comfort, Warmwasser, Lagerraum,
 * Kessel und Wärmepumpe. Jede Karte hier schreibt an die Anlage; das Muster dafür steht in
 * `bedienen.js`.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { ANNAHME_MS, OHNE_WERT, SOLLWERT_WARTEN_MS, ZAHL_VERZOEGERUNG_MS } from "../ordnung.js";
import { stufe, zahlHuelle } from "./zahlfeld.js";
import { KEIN_WERT, stellenVon, wertZeigen } from "./werte.js";

export const SteuerungMixin = (Basis) =>
  class extends Basis {
  // -------------------------------------------------------------------
  // Reiter „Steuerung"
  // -------------------------------------------------------------------
  _steuerung(anlage) {
    const steuerung = anlage.steuerung || {};
    // Je Heizkreis eine Karte – die Kennung hängt an der Gerätekennung, nicht
    // an der Position: Kommt ein Kreis dazu, behalten die anderen ihren Platz.
    const karten = (steuerung.heizkreise || []).map((kreis) => ({
      id: `heizkreis:${kreis.id || kreis.entity}`,
      titel: kreis.titel,
      knoten: this._heizkreisKarte(kreis),
    }));
    karten.push(
      ...this._kartenJeGeraet("warmwasser", "Warmwasser", [steuerung.warmwasser, ...(steuerung.warmwasser_weitere || [])], (wasser) =>
        this._warmwasserKarte(wasser)
      ),
      // Je Puffermodul eine Karte mit seiner Betriebswahl.
      ...(steuerung.puffer || []).map((puffer) => ({
        id: `puffer:${puffer.id}`,
        titel: puffer.titel,
        knoten: this._pufferKarte(puffer),
      })),
      {
        id: "kessel",
        titel: "Kessel",
        knoten: (steuerung.kessel || []).length ? this._kesselKarte(steuerung.kessel) : null,
      },
      ...this._kartenJeGeraet("lagerraum", "Lagerraum befüllen", [steuerung.lagerraum, ...(steuerung.lagerraum_weitere || [])], (lagerraum) =>
        this._lagerraumKarte(lagerraum)
      ),
      // Je Wärmepumpe mit Silentmode eine Karte, mit oder ohne Hybridmanager.
      ...(steuerung.waermepumpen || []).map((pumpe) => ({
        id: `waermepumpe:${pumpe.id}`,
        titel: pumpe.titel,
        knoten: this._waermepumpeKarte(pumpe),
      })),
      // Nur an der Anlage mit Hybridmanager; sonst bleibt der Knoten leer.
      { id: "hybridmanager", titel: "Hybridmanager", knoten: this._hybridKarte(anlage) }
    );
    karten.unshift(...this._nurLesendKarte(karten.filter((karte) => karte.knoten)));
    return karten;
  }

  /** Karten gleicher Art: Die erste behält ihre gespeicherte Stelle, weitere hängen an ihrem Gerät. */
  _kartenJeGeraet(art, titel, geraete, bauen) {
    return geraete.filter(Boolean).map((geraet, stelle) => ({
      id: stelle ? `${art}:${geraet.id}` : art,
      titel: this._mitAnlagenteil(titel, geraet),
      knoten: bauen(geraet),
    }));
  }

  /** Der Titel samt Gerät, wo es mehrere gibt; der Name der Anlage bleibt unübersetzt. */
  _mitAnlagenteil(titel, geraet) {
    return geraet.anlagenteil ? `${this._t(titel)} · ${geraet.anlagenteil}` : titel;
  }

  /**
   * Eine Taste für Eco bzw. Comfort.
   *
   * Geschrieben wird dieselbe befristete Übersteuerung, die das Bediengerät
   * setzt: Temperatur (3/4) und Dauer (2/10). Die Vorgaben stehen in den
   * Optionen der Integration und gelten für alle Kreise.
   *
   * Der Weg führt bewusst über den Dienst `heatnexus.set_vorgabe` und nicht
   * mehr über die beiden Zahlen-Entitäten. Direkt geschrieben fehlte die
   * Umschaltung aus Standby und WW-Betrieb: Dort ist der Heizkreis aus, die
   * Anlage übernahm nur den Timer, und die Taste wartete auf eine Bestätigung,
   * die nicht kommen konnte.
   */
  _uebersteuerungsTaste(kreis, schluessel, beschriftungText, symbol) {
    const werte = ((this._daten && this._daten.uebersteuerung) || {})[schluessel] || {};
    const taste = document.createElement("button");
    taste.className = "taste";
    taste.type = "button";
    taste.appendChild(this._symbolKnoten(symbol));
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    beschriftung.textContent = beschriftungText;
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    taste.append(beschriftung, rueckmeldung);

    taste.addEventListener("click", async () => {
      if (taste.disabled) return;
      const temperatur = Number(werte.temperatur);
      const dauer = Number(werte.dauer);
      if (!Number.isFinite(temperatur) || !Number.isFinite(dauer)) return;
      taste.disabled = true;
      try {
        await this._uebertragen(
          rueckmeldung,
          () =>
            this._hass.callService("heatnexus", "set_vorgabe", {
              entity_id: kreis.entity,
              temperature: temperatur,
              duration: dauer,
            }),
          () => {
            const jetzt = this._zustand(kreis.entity);
            return !!jetzt && this._stehtAuf(jetzt.attributes.temperature, temperatur);
          },
          kreis.entity
        );
        // Betriebswahl und Restzeit ziehen erst mit dem nächsten Abruf nach –
        // ohne Nachfassen stünde die Karte 30 s lang auf dem alten Stand.
        this._nachfassen({ entity: kreis.entity, betriebswahl: kreis.betriebswahl });
      } finally {
        taste.disabled = false;
      }
    });

    this._bindungen.push(() => {
      if (rueckmeldung.dataset.belegt === "1") return;
      const zustand = this._zustand(kreis.entity);
      const soll = zustand ? Number(zustand.attributes.temperature) : NaN;
      const aktiv =
        !!zustand &&
        zustand.attributes.override_aktiv === true &&
        this._stehtAuf(soll, werte.temperatur);
      taste.classList.toggle("an", aktiv);
      rueckmeldung.className = "rueckmeldung";
      const grad = Number(werte.temperatur);
      rueckmeldung.textContent = Number.isFinite(grad)
        ? `${this._gradText(Math.round(this._vonCelsius(grad) * 10) / 10)} · ${Math.round(Number(werte.dauer) || 0)}\u202fmin`
        : "";
    });
    return taste;
  }

  /** Heizkreis mit Sollwertregler, Betriebswahl und Zeitprogramm. */
  _heizkreisKarte(kreis) {
    const karte = this._karte(kreis.titel, this._hilfe && this._hilfe.Heizkreise);

    // Die Anlage stellt in ihrer Detailansicht die Betriebsart als Klartext
    // ueber den Wert - dort sucht man sie.
    const betriebsart = document.createElement("div");
    betriebsart.className = "betriebsart";
    karte.appendChild(betriebsart);
    this._bindungen.push(() => {
      const zustand = this._zustand(kreis.entity);
      betriebsart.textContent =
        zustand && zustand.attributes.preset_mode ? this._presetName(zustand) : "";
    });

    const gross = document.createElement("div");
    gross.className = "gross";
    const zahl = document.createElement("div");
    zahl.className = "zahl";
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    beschriftung.textContent = this._t("Raumtemperatur");
    gross.append(zahl, beschriftung);
    karte.appendChild(this._klickbar(gross, kreis.entity));

    const laufzeit = document.createElement("div");
    laufzeit.className = "laufzeit";
    laufzeit.appendChild(this._symbolKnoten("mdi:timer-sand"));
    const laufzeitText = document.createElement("span");
    laufzeit.appendChild(laufzeitText);
    // Eine laufende Vorgabe muss sich beenden lassen, ohne dass man den
    // Sollwert zurückdreht. Die Dauer (2/10) auf null zu setzen ist derselbe
    // Weg, den die Anlage beim Wechsel der Betriebswahl selbst geht – danach
    // gilt wieder das Zeitprogramm.
    const abbruch = document.createElement("button");
    abbruch.type = "button";
    abbruch.className = "laufzeit-abbruch";
    abbruch.textContent = this._t("abbrechen");
    abbruch.title = this._t("Vorgabe beenden und zum Programm zurückkehren");
    if (kreis.uebersteuerung_dauer && !this._nurLesend) laufzeit.appendChild(abbruch);
    karte.appendChild(laufzeit);

    // Sollwertregler
    const regler = document.createElement("div");
    regler.className = "regler";
    regler.dataset.stelle = "voruebergehend";
    const runter = document.createElement("button");
    runter.type = "button";
    runter.textContent = this._t("−");
    runter.setAttribute("aria-label", this._t("Sollwert senken"));
    const mitte = document.createElement("div");
    mitte.className = "sollwert";
    const sollZahl = document.createElement("div");
    sollZahl.className = "zahl";
    const sollText = document.createElement("div");
    sollText.className = "beschriftung";
    sollText.textContent = this._t("Sollwert");
    mitte.append(sollZahl, sollText);
    const hoch = document.createElement("button");
    hoch.type = "button";
    hoch.textContent = this._t("+");
    hoch.setAttribute("aria-label", this._t("Sollwert anheben"));
    // Ohne Raumfühler ist der Sollwert die große Zahl der Karte; auch er öffnet den Heizkreis.
    regler.append(runter, this._klickbar(mitte, kreis.entity), hoch);
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    if (this._nurLesend) {
      const soll = () => this._sollwertText(kreis.entity, ((this._zustand(kreis.entity) || {}).attributes || {}).temperature);
      karte.appendChild(this._statuszeile(kreis.entity, "Sollwert", undefined, { text: soll }));
    } else {
      karte.append(regler, rueckmeldung);
    }

    // Ohne gemeldeten Sollwert gibt es nichts, wovon − und + zählen könnten.
    const gemeldeterSollwert = () => {
      const { state, attributes = {} } = this._zustand(kreis.entity) || {};
      const { temperature: soll } = attributes;
      if (state === undefined || OHNE_WERT.includes(state) || soll === undefined || soll === null) return null;
      return Number.isFinite(Number(soll)) ? Number(soll) : null;
    };
    // Ein Sollwert schaltete einen ausgeschalteten Kreis ein; das bleibt der Betriebswahl darunter vorbehalten.
    this._bindungen.push(() => {
      const soll = gemeldeterSollwert();
      const { state, attributes = {} } = this._zustand(kreis.entity) || {};
      const frei = soll !== null && state !== "off";
      runter.disabled = !frei || (Number.isFinite(attributes.min_temp) && soll <= attributes.min_temp);
      hoch.disabled = !frei || (Number.isFinite(attributes.max_temp) && soll >= attributes.max_temp);
    });

    const stellen = async (richtung) => {
      const soll = gemeldeterSollwert();
      if (soll === null || (richtung < 0 ? runter : hoch).disabled) return;
      const schritt = Number(this._zustand(kreis.entity).attributes.target_temp_step) || 0.5;
      const neu = Math.round((soll + richtung * schritt) * 10) / 10;
      await this._uebertragen(
        rueckmeldung,
        () =>
          this._hass.callService("climate", "set_temperature", {
            entity_id: kreis.entity,
            temperature: neu,
          }),
        // Bestätigt ist die Vorgabe erst, wenn die Anlage sie zurückmeldet.
        () => {
          const jetzt = this._zustand(kreis.entity);
          return !!jetzt && Math.abs(Number(jetzt.attributes.temperature) - neu) < 0.3;
        },
        kreis.entity
      );
    };
    runter.addEventListener("click", () => stellen(-1));
    hoch.addEventListener("click", () => stellen(1));

    abbruch.addEventListener("click", async () => {
      if (abbruch.disabled || !kreis.uebersteuerung_dauer) return;
      abbruch.disabled = true;
      try {
        await this._uebertragen(
          rueckmeldung,
          () =>
            this._hass.callService("number", "set_value", {
              entity_id: kreis.uebersteuerung_dauer,
              value: 0,
            }),
          () => {
            const jetzt = this._zustand(kreis.entity);
            return !!jetzt && jetzt.attributes.override_aktiv !== true;
          },
          kreis.entity
        );
        this._nachfassen({
          entity: kreis.uebersteuerung_dauer,
          betriebswahl: kreis.betriebswahl,
        });
      } finally {
        abbruch.disabled = false;
      }
    });

    // Eco und Comfort: dieselbe befristete Übersteuerung, die auch das
    // Bediengerät schreibt. Die Anlage kennt je Kreis nur *einen*
    // Übersteuerungswert – ob er Eco oder Comfort heißt, entscheidet sie
    // daran, ob er unter oder über dem Programmsollwert liegt.
    if (kreis.uebersteuerung_temperatur && kreis.uebersteuerung_dauer && !this._nurLesend) {
      const paar = document.createElement("div");
      paar.className = "gitter";
      paar.style.marginTop = "12px";
      [
        ["eco", "Eco", "mdi:leaf"],
        ["comfort", "Comfort", "mdi:sofa"],
      ].forEach(([schluessel, beschriftung, symbol]) => {
        paar.appendChild(this._uebersteuerungsTaste(kreis, schluessel, beschriftung, symbol));
      });
      karte.appendChild(paar);
    }

    if (kreis.betriebswahl) {
      karte.appendChild(
        this._auswahlFeld("Betriebswahl", kreis.betriebswahl, kreis.betriebswahl_hilfe, {
          entity: kreis.entity,
          zustand_an: kreis.uebersteuerung_dauer,
        })
      );
    }
    if (kreis.dauerhaft) {
      const zeile = this._zahlFeld("Behaglichkeitskorrektur", kreis.dauerhaft, kreis.dauerhaft_hilfe, this._korrekturStellbar);
      zeile.dataset.stelle = "dauerhaft";
      // Nicht jeder Browser kennt die deutsche Silbentrennung; das weiche Trennzeichen setzt den Strich überall.
      const titel = zeile.querySelector(".titel");
      const wort = titel.querySelector("span") || titel;
      wort.textContent = wort.textContent.replace("keitskorrektur", "keits\u00adkorrektur");
      karte.appendChild(zeile);
    }
    if (kreis.programm) {
      const trenner = document.createElement("div");
      trenner.className = "trenner";
      karte.append(trenner, ...this._programmzeilen(kreis));
    }
    if (kreis.vorlauf) {
      karte.appendChild(this._statuszeile(kreis.vorlauf, "Vorlauf"));
    }

    this._bindungen.push(() => {
      const zustand = this._zustand(kreis.entity);
      const ist = zustand && zustand.attributes.current_temperature;
      wertZeigen(zahl, ist !== undefined && ist !== null ? this._gradText(ist) : KEIN_WERT);
      wertZeigen(sollZahl, this._sollwertText(kreis.entity, zustand && zustand.attributes.temperature));
      const rest = this._restzeit(zustand);
      laufzeit.style.display = rest ? "inline-flex" : "none";
      laufzeitText.textContent = rest ? this._tMit("Vorgabe {rest}", { rest }) : "";
      // Ohne laufende Vorgabe gibt es nichts zu beenden.
      laufzeit.hidden = !rest;
    });
    return karte;
  }

  /**
   * Warmwasser mit Ist, Soll und Einmalladung.
   *
   * Die Einmalladung läuft minutenlang. Die Taste bleibt deshalb markiert,
   * solange die Anlage sie als aktiv meldet, und springt von selbst zurück,
   * wenn die Ladung fertig ist – so wie in der Windhager-App.
   */
  _warmwasserKarte(wasser) {
    const karte = this._karte("Warmwasser");
    this._anlagenteilAnhaengen(karte.querySelector("h2"), wasser);

    // Wie bei der Anlage: die Betriebsart im Klartext über dem Wert.
    if (wasser.betriebsart) {
      const betriebsart = document.createElement("div");
      betriebsart.className = "betriebsart";
      karte.appendChild(betriebsart);
      this._bindungen.push(() => {
        betriebsart.textContent = this._text(wasser.betriebsart);
      });
    }

    const gross = document.createElement("div");
    gross.className = "gross";
    const zahl = document.createElement("div");
    zahl.className = "zahl";
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    beschriftung.textContent = this._t("Isttemperatur");
    gross.append(zahl, beschriftung);
    karte.appendChild(wasser.ist ? this._klickbar(gross, wasser.ist) : gross);
    this._bindungen.push(() => {
      wertZeigen(zahl, wasser.ist ? this._text(wasser.ist) : KEIN_WERT);
    });

    if (wasser.sperre) {
      const hinweis = document.createElement("div");
      hinweis.className = "hinweis";
      karte.appendChild(hinweis);
      this._bindungen.push(() => {
        const zustand = this._warmwasserSperre(wasser.sperre, wasser.taste);
        hinweis.hidden = !zustand;
        hinweis.textContent = zustand
          ? this._tMit("Bei „{zustand}“ lädt die Steuerung kein Warmwasser. Die Betriebswahl steht beim Heizkreis.", { zustand })
          : "";
      });
    }

    if (wasser.betriebswahl) {
      karte.appendChild(this._auswahlFeld("Betriebswahl", wasser.betriebswahl, wasser.betriebswahl_hilfe));
    }

    if (wasser.soll) {
      const trenner = document.createElement("div");
      trenner.className = "trenner";
      karte.append(trenner, this._statuszeile(wasser.soll, "Sollwert"));
    }
    if (wasser.programm) {
      karte.appendChild(this._statuszeile(wasser.programm, "Programm"));
    }

    if (wasser.taste) {
      const trenner = document.createElement("div");
      trenner.className = "trenner";
      karte.appendChild(trenner);
      // Die Anlage kennt zur Einmalladung beides: die Temperatur, auf die
      // geladen wird, und das Ausloesen. Die Temperatur ist der
      // Ausschaltpunkt der Ladung - sie nur anzuzeigen hiess, zum Verstellen
      // in die Entitaetsliste zu wechseln.
      if (wasser.laden_temperatur) {
        const feld = this._zahlFeld("Ladetemperatur", wasser.laden_temperatur);
        feld.dataset.stelle = "ladetemperatur";
        karte.appendChild(feld);
      }
      // Die Einschalthysterese: wie weit die Temperatur unter den Sollwert
      // fallen darf, bevor nachgeladen wird. Sie entscheidet mit, ob ein
      // Ladeauftrag angenommen wird - deshalb steht sie neben der Taste.
      //
      // „Nachladen ab" las sich wie eine Temperatur, ab der nachgeladen wird.
      // Gemeint ist der Abstand zum Sollwert, den es zur Freigabe braucht.
      if (wasser.hysterese) {
        karte.appendChild(this._zahlFeld("Freigabe ab Abweichung", wasser.hysterese));
      }
      // **Dieselbe Taste wie im Schnellzugriff der Übersicht.** Vorher stand
      // hier eine eigene, die weder die Ladeschwelle kannte noch abbrechen
      // konnte: In der Übersicht ließ sich eine Ladung beenden, in der
      // Steuerung nicht.
      const titel = this._mitAnlagenteil(wasser.taste.titel, wasser);
      if (!this._nurLesend) {
        const taste = this._bedientaste({ ...wasser.taste, titel }, true);
        taste.dataset.stelle = "laden";
        karte.appendChild(taste);
      }
    }
    return karte;
  }

  /** Puffermodul wie der Heizkreis: Betriebsart, Temperatur oben, Beladegrad, Betriebswahl, Werte. */
  _pufferKarte(puffer) {
    const karte = this._karte(puffer.titel);

    if (puffer.betriebsart || puffer.laedt) {
      const betriebsart = document.createElement("div");
      betriebsart.className = "betriebsart";
      const art = document.createElement("span");
      const laedt = document.createElement("span");
      laedt.className = "puffer-laedt";
      laedt.textContent = this._t("lädt");
      betriebsart.append(art, laedt);
      karte.appendChild(betriebsart);
      this._bindungen.push(() => {
        art.textContent = puffer.betriebsart ? this._text(puffer.betriebsart) : "";
        const zustand = puffer.laedt && this._zustand(puffer.laedt);
        laedt.hidden = !(zustand && zustand.state === "on");
      });
    }

    if (puffer.oben) {
      const gross = document.createElement("div");
      gross.className = "gross";
      const zahl = document.createElement("div");
      zahl.className = "zahl";
      const beschriftung = document.createElement("div");
      beschriftung.className = "beschriftung";
      beschriftung.textContent = this._t("Puffer oben");
      gross.append(zahl, beschriftung);
      karte.appendChild(this._klickbar(gross, puffer.oben));
      this._bindungen.push(() => {
        wertZeigen(zahl, this._text(puffer.oben));
      });
    }

    if (puffer.beladegrad) {
      const zeile = this._statuszeile(puffer.beladegrad, "Beladegrad");
      const spur = document.createElement("div");
      spur.className = "puffer-spur";
      const fuellung = document.createElement("i");
      spur.appendChild(fuellung);
      karte.append(zeile, spur);
      this._bindungen.push(() => {
        const zustand = this._zustand(puffer.beladegrad);
        const anteil = zustand ? Number(zustand.state) : NaN;
        fuellung.style.width = Number.isFinite(anteil) ? `${Math.min(Math.max(anteil, 0), 100)}%` : "0%";
      });
    }

    karte.appendChild(this._auswahlFeld("Betriebswahl", puffer.betriebswahl, puffer.betriebswahl_hilfe));

    if ((puffer.zeilen || []).length) {
      const trenner = document.createElement("div");
      trenner.className = "trenner";
      karte.appendChild(trenner);
      puffer.zeilen.forEach((zeile) => karte.appendChild(this._statuszeile(zeile.entity, zeile.titel)));
    }
    return karte;
  }

  /**
   * Ein Zahlenwert der Anlage, direkt hier einstellbar.
   *
   * Gedacht für die wenigen Werte, die zur Bedienung gehören, aber keine
   * eigene Karte rechtfertigen - die Einschalthysterese der Warmwasserladung
   * etwa. Grenzen und Schrittweite meldet die Anlage selbst; erfunden wird
   * hier nichts. `stellbar` gilt auch hinter einer LON-Bridge.
   */
  _zahlFeld(titel, entity, hilfe, stellbar = false) {
    if (this._nurLesend && !stellbar) return this._statuszeile(entity, this._t(titel));
    const zeile = document.createElement("div");
    zeile.className = "status-zeile";
    const links = document.createElement("div");
    links.className = "titel";
    const wort = document.createElement("span");
    wort.textContent = this._t(titel);
    links.appendChild(wort);
    if (hilfe) {
      links.classList.add("mit-hilfe");
      links.appendChild(this._fragezeichen(titel, () => hilfe));
    }
    const feld = document.createElement("input");
    feld.type = "number";
    feld.setAttribute("aria-label", titel);
    const einheit = document.createElement("span");
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    // Die Tasten laufen in dieselbe Warteschlange wie das Tippen.
    const rechts = zahlHuelle(feld, {
      t: (text) => this._t(text),
      name: this._t(titel),
      einheit,
      schieben: (richtung) => this._stufen(feld, richtung, anstossen, this._zustand(entity)),
    });
    zeile.append(links, rechts, rueckmeldung);

    // **Erst tippen, dann senden.** Jede Zahl einzeln zu übertragen hieß bei
    // „15" zwei Fahrten zur Anlage – erst die 1, dann die 15 –, und wer die
    // Pfeiltaste hielt, schickte jeden Schritt mit. Gesendet wird deshalb
    // eine kurze Weile nach der letzten Eingabe; jede weitere setzt sie neu.
    let warteschlange = null;
    // **Was gesendet wurde, bleibt stehen, bis die Anlage es bestätigt.**
    // Sonst sprang das Feld nach dem Tippen erst auf den alten Wert zurück und
    // zwei Sekunden später auf den neuen - man sah zu, wie die eigene Eingabe
    // verschwand und wiederkam.
    let angenommen = null;
    let zuletztGesendet = null;
    const senden = async () => {
      warteschlange = null;
      // Ein geleertes Feld und ein einzelnes „−“ liefern "", und `Number("")` wäre 0.
      const roh = feld.value === "" ? NaN : Number(feld.value);
      if (!Number.isFinite(roh)) return;
      // Die Anlage rundet ab ihrer unteren Grenze auf die Schrittweite; die Bestätigung wartet auf denselben Wert.
      const schritt = Number(feld.step);
      const basis = Number(feld.min) || 0;
      const stellen = Math.max(stellenVon(schritt), stellenVon(basis));
      const wert = schritt > 0 ? Number((basis + Math.round((roh - basis) / schritt) * schritt).toFixed(stellen)) : roh;
      if (wert !== roh) feld.value = String(wert);
      const gesendet = (angenommen = { wert, seit: Date.now() });
      zuletztGesendet = wert;
      const uebertragen = await this._uebertragen(
        rueckmeldung,
        () => this._stellen("number", "set_value", { entity_id: entity, value: wert }),
        () => {
          const jetzt = this._zustand(entity);
          return !!jetzt && Math.abs(Number(jetzt.state) - wert) < 0.05;
        },
        entity
      );
      // Nach einer Ablehnung steht wieder der Wert der Anlage da, nicht die Eingabe.
      if (!uebertragen && angenommen === gesendet) {
        angenommen = zuletztGesendet = null;
        this._aktualisieren();
      }
    };
    const anstossen = () => {
      if (warteschlange) this._zeitgeberLoesen(warteschlange);
      warteschlange = this._zeitgeber(senden, ZAHL_VERZOEGERUNG_MS, true);
    };
    feld.addEventListener("input", anstossen);
    // Wer das Feld verlässt oder Enter drückt, will nicht warten.
    feld.addEventListener("change", () => {
      if (warteschlange) this._zeitgeberLoesen(warteschlange);
      // `change` folgt auch auf eine Eingabe, die nach der Wartezeit schon gesendet ist.
      else if (Number(feld.value) === zuletztGesendet) return;
      senden();
    });
    // Ein leer verlassenes Feld zeigt gleich wieder den Wert der Anlage.
    feld.addEventListener("blur", () => this._aktualisieren());

    this._bindungen.push(() => {
      const zustand = this._zustand(entity);
      zeile.hidden = !zustand;
      if (!zustand) return;
      const merkmale = zustand.attributes || {};
      if (merkmale.min !== undefined) feld.min = String(merkmale.min);
      if (merkmale.max !== undefined) feld.max = String(merkmale.max);
      if (merkmale.step !== undefined) feld.step = String(merkmale.step);
      einheit.textContent = merkmale.unit_of_measurement || "";
      // Die Annahme ist verbraucht, sobald die Anlage denselben Wert meldet -
      // oder wenn sie ihn nach einem Abrufabstand immer noch nicht meldet.
      if (angenommen) {
        const gemeldet = Number(zustand.state);
        const passt = Number.isFinite(gemeldet) && Math.abs(gemeldet - angenommen.wert) < 0.05;
        if (passt || Date.now() - angenommen.seit >= ANNAHME_MS) angenommen = null;
      }
      // Weder während des Tippens noch während einer laufenden Übertragung
      // überschreiben – sonst springt der Wert unter den Fingern zurück.
      if (this.shadowRoot.activeElement !== feld && !warteschlange && !angenommen) {
        // So viele Nachkommastellen wie die Schrittweite: „60“ statt „60.0“ bei ganzen Minuten.
        const zahl = parseFloat(zustand.state);
        const stellen = Math.max(stellenVon(merkmale.step), stellenVon(zahl));
        feld.value = Number.isFinite(zahl) ? zahl.toFixed(stellen) : zustand.state;
      }
    });
    return zeile;
  }

  /** Einen Schritt in der Schrittweite der Anlage; ein geleertes Feld zählt vom Wert der Anlage weiter. */
  _stufen(feld, richtung, anstossen, zustand) {
    if (stufe(feld, richtung, zustand && zustand.state)) anstossen();
  }

  /** Den Sollwert als „lädt …" zeigen, bis die Steuerung ihn nachgerechnet hat. */
  _sollwertAbwarten(entity) {
    const zustand = this._zustand(entity);
    this._sollwertWartet[entity] = {
      vorher: zustand ? zustand.attributes.temperature : undefined,
      bis: Date.now() + SOLLWERT_WARTEN_MS,
    };
    // Ohne neuen Zustand liefe keine Bindung; die Anzeige kehrte nie zurück.
    this._zeitgeber(() => this._aktualisieren(), SOLLWERT_WARTEN_MS + 100);
  }

  _sollwertText(entity, soll) {
    const warten = this._sollwertWartet[entity];
    if (warten && soll === warten.vorher && Date.now() < warten.bis) return this._t("lädt …");
    if (warten) delete this._sollwertWartet[entity];
    return soll !== undefined && soll !== null ? this._gradText(soll) : KEIN_WERT;
  }

  /** `name` unterscheidet für Vorleser gleichnamige Felder verschiedener Anlagenteile; mit `frage` schreibt es erst nach Bestätigung. */
  _auswahlFeld(titel, entity, hilfe, verwandte, name = titel, frage = "") {
    if (this._nurLesend) return this._statuszeile(entity, this._t(titel));
    const feld = document.createElement("div");
    feld.className = "feld";
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    const wort = document.createElement("span");
    wort.textContent = titel;
    beschriftung.appendChild(wort);
    // Gerade der Brennstoff braucht die Erklärung: Welche der vier
    // Einstellungen richtig ist, sieht man der Auswahlliste nicht an.
    const text = hilfe || (this._hilfe && this._hilfe[titel]);
    if (text) beschriftung.appendChild(this._fragezeichen(titel, () => this._auswahlErklaerung(text, entity), name));
    const auswahl = document.createElement("select");
    auswahl.setAttribute("aria-label", this._t(name));
    // Ein `select` kürzt lange Werte; in schmalen Kacheln zeigt sie dieser Text mit Umbruch darüber.
    const anzeige = document.createElement("span");
    anzeige.className = "auswahl-text";
    anzeige.setAttribute("aria-hidden", "true");
    const huelle = document.createElement("div");
    huelle.className = "auswahl-huelle";
    huelle.append(anzeige, auswahl);
    let gezeigt = "";
    const anzeigen = () => {
      const gewaehlt = [...auswahl.children].find((option) => option.value === auswahl.value);
      const wortlaut = gewaehlt ? gewaehlt.textContent : "";
      if (wortlaut === gezeigt) return;
      gezeigt = wortlaut;
      // Nicht jeder Browser trennt deutsche Wörter; das weiche Trennzeichen setzt die Stelle.
      anzeige.textContent = wortlaut.replace(/(?<=\p{L}{4})(?=funktion|betrieb|programm)/giu, "\u00ad");
    };
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    feld.append(beschriftung, huelle, rueckmeldung);

    auswahl.addEventListener("change", async () => {
      // Gesperrt im Rahmen in der Anordnung schreibt das Feld nichts an die Anlage.
      if (auswahl.closest("[inert]")) return;
      const gewaehlt = auswahl.value;
      anzeigen();
      if (frage && !(await this._bestaetigen(titel, frage, null, { ja: "Umstellen" }))) {
        this._aktualisieren();
        return;
      }
      // Während der Rückfrage kann ein neuer Stand das Feld zurückgestellt haben.
      auswahl.value = gewaehlt;
      anzeigen();
      if (verwandte && verwandte.entity) this._sollwertAbwarten(verwandte.entity);
      const angenommen = await this._uebertragen(
        rueckmeldung,
        () =>
          this._hass.callService("select", "select_option", {
            entity_id: entity,
            option: gewaehlt,
          }),
        () => {
          const zustand = this._zustand(entity);
          return !!zustand && zustand.state === gewaehlt;
        },
        entity
      );
      if (!angenommen && verwandte && verwandte.entity) {
        delete this._sollwertWartet[verwandte.entity];
        this._aktualisieren();
        return;
      }
      // Die Anlage setzt mit der Betriebswahl auch Sollwert und Restzeit neu.
      // Ohne Nachfassen stünden sie bis zum nächsten Abruf auf dem alten Stand.
      if (verwandte) this._nachfassen({ ...verwandte, betriebswahl: entity, geschrieben: entity });
    });

    this._bindungen.push(() => {
      const zustand = this._zustand(entity);
      const gemeldet = this._gemeldeterWert(zustand);
      this._auswahlOptionen(auswahl, entity, zustand, gemeldet);
      this._gemeldetErklaeren(beschriftung, titel, text, entity, name);
      if (rueckmeldung.dataset.belegt === "1") return;
      // Die Rückmeldung gehört ausdrücklich zurückgesetzt. Ohne das blieb
      // „übernommen ✓" für immer stehen: `_freigeben` löscht nur die Sperre
      // und stößt die Bindungen an – den Text löscht niemand.
      rueckmeldung.textContent = "";
      rueckmeldung.className = "rueckmeldung";
      if (zustand) auswahl.value = gemeldet || !this._hatWert(entity) ? "" : zustand.state;
      auswahl.disabled = !!zustand && zustand.state === "unavailable";
      anzeigen();
    });
    return feld;
  }

  /** Ein gemeldeter Wert, den die Liste nicht anbietet: sein Text, wo die Gerätedatenbank ihn kennt, sonst die Zahl. */
  _gemeldeterWert(zustand) {
    const attribute = (zustand && zustand.attributes) || {};
    if (attribute.rohwert === undefined || attribute.rohwert === null) return null;
    return String(attribute.rohwert_text || attribute.rohwert);
  }

  /** Die Optionen der Auswahl; ein gemeldeter Wert außerhalb der Liste steht gesperrt davor. */
  _auswahlOptionen(auswahl, entity, zustand, gemeldet) {
    const optionen = (zustand && zustand.attributes.options) || [];
    // Ohne Wert bliebe das Feld leer; der Strich sagt, dass gerade keiner bekannt ist.
    const ohne = gemeldet === null && !this._hatWert(entity);
    const kennung = [...optionen, gemeldet ?? "", ohne].join("|");
    if (auswahl.dataset.optionen === kennung) return;
    auswahl.dataset.optionen = kennung;
    const knoten = optionen.map((option) => {
      const eintrag = document.createElement("option");
      eintrag.value = option;
      eintrag.textContent = this._optionBeschriftung(entity, option);
      return eintrag;
    });
    if (gemeldet !== null || ohne) {
      const fremd = document.createElement("option");
      fremd.value = "";
      fremd.disabled = true;
      fremd.textContent = ohne ? KEIN_WERT : this._tMit("Gemeldet: {wert} (nicht in der Liste)", { wert: gemeldet });
      knoten.unshift(fremd);
    }
    auswahl.replaceChildren(...knoten);
  }

  /** Die Erklärung am Fragezeichen der Auswahl; ein gemeldeter Wert außerhalb der Liste bekommt einen Satz dazu. */
  _auswahlErklaerung(text, entity) {
    const teile = [text ? this._t(text) : ""];
    if (this._gemeldeterWert(this._zustand(entity)) !== null) {
      teile.push(this._t("Die Steuerung meldet einen Wert, den diese Liste nicht anbietet."));
    }
    return teile.filter(Boolean).join(" ");
  }

  /** Ohne eigene Hilfe erscheint das Fragezeichen nur, solange ein Wert außerhalb der Liste gemeldet ist. */
  _gemeldetErklaeren(beschriftung, titel, text, entity, name) {
    const gemeldet = this._gemeldeterWert(this._zustand(entity)) !== null;
    let frage = beschriftung.querySelector(".fragezeichen");
    if (!frage && !gemeldet) return;
    if (!frage) {
      frage = this._fragezeichen(titel, () => this._auswahlErklaerung(text, entity), name);
      beschriftung.appendChild(frage);
    }
    frage.hidden = !gemeldet && !text;
  }

  /**
   * Lagerraumbefüllung, aufgebaut wie die Seite am Bediengerät.
   *
   * Erst anfordern, dann ablesen: Die Anlage gibt das Befüllen nur frei, wenn
   * ihr Zustand es zulässt – bei pneumatischer Zuführung etwa erst bei leerem
   * Vorratsbehälter. Erst wenn dort „freigegeben" steht, darf weiterbefüllt
   * werden; das ist keine Anzeigefrage, sondern steht so in der Anleitung des
   * Kessels (Beschädigung des Rührwerks).
   */
  _lagerraumKarte(lagerraum) {
    const karte = this._karte("Lagerraum befüllen");
    this._anlagenteilAnhaengen(karte.querySelector("h2"), lagerraum);

    (lagerraum.zeilen || []).forEach((zeile) => {
      karte.appendChild(this._statuszeile(zeile.entity, zeile.titel));
    });

    const trenner = document.createElement("div");
    trenner.className = "trenner";
    karte.appendChild(trenner);
    karte.appendChild(
      this._bedientaste(
        {
          entity: lagerraum.anfordern,
          titel: this._mitAnlagenteil("Befüllung anfordern", lagerraum),
          titel_abbrechen: lagerraum.titel_abbrechen,
          abbrechen: lagerraum.abbrechen,
          zustand_an: lagerraum.zustand_an,
          zustand_wenn: lagerraum.zustand_wenn,
          symbol: "mdi:warehouse",
          frage: lagerraum.frage,
          zuletzt: lagerraum.zuletzt,
        },
        true
      )
    );
    return karte;
  }

  /** Das Programm der Betriebswahl; gilt gerade keines der drei, das erste. */
  _programmzeilen(kreis) {
    const programme = kreis.programme || [];
    const gewaehlt = () => (programme.find((programm) => this._gilt(programm)) || {}).entity || kreis.programm;
    const kennungen = [...new Set([kreis.programm, ...programme.map((programm) => programm.entity)])];
    return kennungen.map((entity) => {
      const zeile = this._statuszeile(entity, "Zeitprogramm");
      this._bindungen.push(() => {
        zeile.style.display = entity === gewaehlt() ? "" : "none";
      });
      return zeile;
    });
  }

  /**
   * Kesselbedienung: Auswahlfelder oben, Tasten darunter im Raster.
   *
   * Untereinander gestapelt wuchs die Karte mit jeder Reinigungstaste weiter
   * in die Länge; nebeneinander bleibt sie überschaubar und sieht aus wie der
   * Schnellzugriff.
   */
  _kesselKarte(eintraege) {
    const karte = this._karte("Kessel");
    const gitter = document.createElement("div");
    gitter.className = "gitter";
    gitter.style.marginTop = "10px";

    eintraege.forEach((eintrag) => {
      const bereich = eintrag.entity.split(".")[0];
      if (bereich === "select") {
        karte.appendChild(this._schnellzugriffKnoten(eintrag, true));
        return;
      }
      gitter.appendChild(this._schnellzugriffKnoten(eintrag, false));
    });

    if (gitter.childElementCount) karte.appendChild(gitter);
    return karte;
  }
  };
