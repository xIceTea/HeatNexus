/**
 * Abschnitt „Sparbestand“ in der Karte „Abruf“: Funktionen je Anlage abwählen, die Wirkung rechnet der Server bei
 * jedem Häkchen neu (`heatnexus/sparbestand`). Ansehen darf jeder, übernehmen nur ein Administrator.
 */

// Kennzeichnet Texte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

// Reihenfolge und Schlüssel wie `sparbestand.FUNKTIONEN` am Server.
const FUNKTIONEN = [
  ["thermostat", t("Thermostat")],
  ["automatik", t("Automatik")],
  ["befund", t("Auswertung")],
  ["brennstoff", t("Brennstoff")],
];
// Die Automatik liest über die Adressen des Thermostats (`sparbestand.BRAUCHT`).
const BRAUCHT = { automatik: "thermostat" };
const LAEUFT = "…";

const T_ERKLAERUNG = t("Abgewählte Funktionen fragt HeatNexus nicht mehr ab. Ihre Entitäten werden deaktiviert, nicht gelöscht. Schaubild, Anlagenzustand, Störungen, Laufzeiten und Wartung bleiben immer.");
const T_OHNE_ANGEBOT = t("Der Sparbestand hilft nur am InfoWIN Touch mit Software 2.x. Abgewählte Funktionen lassen sich hier wieder anwählen.");
const T_NUR_ADMIN = t("Ändern können nur Administratoren.");
const T_RECHNET = t("Die Wirkung wird berechnet …");
const T_RECHNUNG_FEHLT = t("Die Wirkung ließ sich nicht berechnen.");
const T_WIRD_UEBERNOMMEN = t("Wird übernommen …");
const T_UEBERNOMMEN = t("Übernommen.");
const T_NEULADEN = t("Übernommen. Home Assistant lädt die Integration gleich neu, die Werte fehlen dabei kurz.");
const T_NICHT_UEBERNOMMEN = t("Die Wahl konnte nicht übernommen werden.");
const T_BRAUCHT = t("braucht den Thermostat");
const ZEILEN = [
  [t("Abfragen je Durchlauf im Schongang"), (r, p) => p._abrufZahl(r.schongang.anfragen_je_durchlauf)],
  [t("Abstand der Werte im Schongang"), (r, p) => p._abrufDauer(r.schongang.abstand_s)],
  [t("Abfragen je Durchlauf im Standard"), (r, p) => p._abrufZahl(r.standard.anfragen_je_durchlauf)],
  [t("Tage bis zum Neustart-Hinweis im Standard"), (r, p) => p._sparbestandTage(r.standard.tage_bis_hinweis)],
  [t("Vom Sparbestand deaktivierte Entitäten"), (r, p) => p._abrufZahl(r.abgeschaltet)],
];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Die gültigen Funktionen einer Wahl in fester Reihenfolge, wie `sparbestand.wahl`. */
const geordnet = (aus) => FUNKTIONEN.map(([f]) => f).filter((f) => aus.includes(f));
const gleich = (a, b) => JSON.stringify(geordnet(a)) === JSON.stringify(geordnet(b));

export const SparbestandMixin = (Basis) =>
  class extends Basis {
    /** Die wirksam abgewählten Funktionen einer Anlage, wie der Server sie meldet. */
    _sparbestandAus(anlage) {
      const stand = (((anlage || {}).wartung || {}).abruf || {}).sparbestand;
      return (stand && stand.aus) || [];
    }

    /** Der Abschnitt; nur am Touch mit Software 2.x oder solange dort eine Funktion abgewählt ist. */
    _sparbestandAbschnitt(abruf) {
      const server = abruf.sparbestand;
      if (!server || !abruf.geraet || !(server.angebot || (server.aus || []).length)) return null;
      const zustand = this._sparbestandZustand(abruf);
      const abschnitt = knoten("div", "ab-spar");
      zustand.zeichnen = () => {
        // Der Neubau nähme dem Häkchen den Tastaturfokus.
        const aktiv = this.shadowRoot && this.shadowRoot.activeElement;
        const funktion = aktiv && abschnitt.contains(aktiv) ? aktiv.dataset.funktion : undefined;
        abschnitt.replaceChildren(...this._sparbestandTeile(abruf, zustand));
        const wieder = funktion && [...abschnitt.querySelectorAll("input")].find((e) => e.dataset.funktion === funktion);
        if (wieder) wieder.focus();
      };
      zustand.zeichnen();
      if (!zustand.antwort && !zustand.laeuft && !zustand.fehler && !zustand.neuladen) this._sparbestandRechnen(abruf, zustand);
      return abschnitt;
    }

    /** Die Wahl im Panel je Steuerung; eine neue Lage vom Server setzt sie zurück, die letzte Meldung bleibt. */
    _sparbestandZustand(abruf) {
      this._sparbestand = this._sparbestand || {};
      const signatur = JSON.stringify(abruf.sparbestand);
      const alt = this._sparbestand[abruf.geraet];
      if (alt && alt.signatur === signatur) return alt;
      const gespeichert = abruf.sparbestand.gespeichert;
      const neu = { signatur, gespeichert, aus: [...(gespeichert || [])], meldung: alt ? alt.meldung : "" };
      this._sparbestand[abruf.geraet] = neu;
      return neu;
    }

    _sparbestandTeile(abruf, zustand) {
      const darf = this._abrufDarf();
      const teile = [
        knoten("h3", null, this._t("Sparbestand")),
        knoten("p", "ab-neben", this._t(abruf.sparbestand.angebot ? T_ERKLAERUNG : T_OHNE_ANGEBOT)),
        this._sparbestandHaken(abruf, zustand, darf),
        this._sparbestandRechnung(zustand),
      ];
      if (darf) teile.push(this._sparbestandFuss(abruf, zustand));
      else teile.push(knoten("p", "ab-neben", this._t(T_NUR_ADMIN)));
      return teile;
    }

    /** Ein Häkchen je Funktion: gesetzt heißt, sie bleibt im Abruf. Ohne Angebot lässt sich nur wieder anwählen. */
    _sparbestandHaken(abruf, zustand, darf) {
      const liste = knoten("div", "ab-spar-haken");
      FUNKTIONEN.forEach(([funktion, name]) => {
        const noetig = BRAUCHT[funktion];
        const mitgefallen = Boolean(noetig) && zustand.aus.includes(noetig);
        const eingabe = knoten("input");
        eingabe.type = "checkbox";
        eingabe.dataset.funktion = funktion;
        eingabe.checked = !zustand.aus.includes(funktion) && !mitgefallen;
        const neuAbwaehlen = !abruf.sparbestand.angebot && eingabe.checked;
        eingabe.disabled = !darf || mitgefallen || zustand.speichert || neuAbwaehlen;
        eingabe.addEventListener("change", () => this._sparbestandUmschalten(abruf, zustand, funktion, eingabe.checked));
        const zeile = knoten("label", eingabe.disabled ? "ab-spar-zeile gesperrt" : "ab-spar-zeile");
        zeile.append(eingabe, knoten("span", null, this._t(name)));
        if (mitgefallen) zeile.appendChild(knoten("span", "ab-spar-grund", this._t(T_BRAUCHT)));
        liste.appendChild(zeile);
      });
      return liste;
    }

    _sparbestandUmschalten(abruf, zustand, funktion, an) {
      zustand.aus = an ? zustand.aus.filter((f) => f !== funktion) : geordnet([...zustand.aus, funktion]);
      zustand.meldung = "";
      this._sparbestandRechnen(abruf, zustand);
    }

    /** Heute und mit der Wahl nebeneinander; die jüngste Anfrage gilt, eine überholte Antwort fällt weg. */
    _sparbestandRechnen(abruf, zustand) {
      const nummer = (zustand.nummer || 0) + 1;
      Object.assign(zustand, { nummer, laeuft: true, fehler: false });
      zustand.zeichnen();
      Promise.resolve()
        .then(() => this._hass.callWS({ type: "heatnexus/sparbestand", geraet: abruf.geraet, aus: geordnet(zustand.aus) }))
        .then((antwort) => {
          if (zustand.nummer === nummer) zustand.antwort = antwort;
        })
        .catch((fehler) => {
          console.warn("HeatNexus: Sparbestand ließ sich nicht rechnen", fehler);
          if (zustand.nummer === nummer) zustand.fehler = true;
        })
        .finally(() => {
          if (zustand.nummer !== nummer) return;
          zustand.laeuft = false;
          zustand.zeichnen();
        });
    }

    /** Unter zehn Tagen mit einer Stelle, sonst verschluckt das Runden die Wirkung eines Häkchens. */
    _sparbestandTage(wert) {
      const zahl = Number(wert);
      if (wert === null || wert === undefined || !Number.isFinite(zahl) || zahl >= 10) return this._abrufZahl(wert);
      return zahl.toLocaleString(this._zahlSprache(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    }

    _sparbestandRechnung(zustand) {
      if (zustand.neuladen) return knoten("p", "ab-neben", this._t(T_WIRD_UEBERNOMMEN));
      if (zustand.fehler) return knoten("p", "ab-neben", this._t(T_RECHNUNG_FEHLT));
      if (!zustand.antwort) return knoten("p", "ab-neben", this._t(T_RECHNET));
      const { heute, wahl } = zustand.antwort;
      const tabelle = knoten("table", "tabelle ab-tabelle ab-spar-tabelle");
      const kopf = knoten("tr");
      kopf.append(knoten("th"), knoten("th", "zahl", this._t("Heute")), knoten("th", "zahl", this._t("Mit dieser Wahl")));
      const thead = knoten("thead");
      thead.appendChild(kopf);
      const koerper = knoten("tbody");
      ZEILEN.forEach(([name, wert]) => {
        const zeile = knoten("tr");
        zeile.append(
          knoten("td", null, this._t(name)),
          knoten("td", "zahl", wert(heute, this)),
          knoten("td", "zahl", zustand.laeuft ? LAEUFT : wert(wahl, this))
        );
        koerper.appendChild(zeile);
      });
      tabelle.append(thead, koerper);
      return tabelle;
    }

    /** „Übernehmen“, solange die Wahl von der gespeicherten abweicht oder noch keine gespeichert ist. */
    _sparbestandFuss(abruf, zustand) {
      const fuss = knoten("div", "ab-spar-fuss");
      const taste = knoten("button", "dialog-taste akzent", this._t("Übernehmen"));
      taste.type = "button";
      const unveraendert = zustand.gespeichert !== null && zustand.gespeichert !== undefined && gleich(zustand.aus, zustand.gespeichert);
      taste.disabled = unveraendert || Boolean(zustand.speichert);
      taste.addEventListener("click", () => this._sparbestandUebernehmen(abruf, zustand));
      fuss.appendChild(taste);
      if (zustand.meldung) fuss.appendChild(knoten("span", "ab-neben ab-spar-meldung", this._t(zustand.meldung)));
      return fuss;
    }

    async _sparbestandUebernehmen(abruf, zustand) {
      zustand.speichert = true;
      zustand.meldung = "";
      zustand.zeichnen();
      try {
        const antwort = await this._hass.callWS({ type: "heatnexus/sparbestand/uebernehmen", geraet: abruf.geraet, aus: geordnet(zustand.aus) });
        zustand.gespeichert = antwort.aus;
        zustand.meldung = antwort.neuladen ? T_NEULADEN : T_UEBERNOMMEN;
        // Der Eintrag lädt neu und kennt das Gerät bis dahin nicht; gerechnet wird erst mit der nächsten Lage.
        zustand.neuladen = Boolean(antwort.neuladen);
      } catch (fehler) {
        console.warn("HeatNexus: Sparbestand ließ sich nicht übernehmen", fehler);
        zustand.meldung = T_NICHT_UEBERNOMMEN;
      }
      zustand.speichert = false;
      if (zustand.neuladen) return zustand.zeichnen();
      // „Heute“ ist jetzt die übernommene Wahl.
      this._sparbestandRechnen(abruf, zustand);
    }
  };
