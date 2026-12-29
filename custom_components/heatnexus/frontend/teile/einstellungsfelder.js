/**
 * Seite „Einstellungen“: ein Feld aus der Liste des Servers zeichnen. Mixin von `heatnexus-panel.js`.
 * Entscheidend sind Art und Angaben eines Felds, nicht seine Kennung: Ein neues Feld erscheint von selbst.
 */

import { mitTasten, zahlHuelle } from "./zahlfeld.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

// Ab so vielen Einträgen klappt eine Mehrfachwahl zu.
const MEHRFACH_OFFEN_BIS = 4;
// So viele kurze Werte stehen als Tasten nebeneinander, mehr als Auswahlliste.
const TASTEN_BIS = 3;
const TASTEN_ZEICHEN = 34;

// Eine Unterzeile nennt Folge oder Gefahr; was ein Feld ist, sagt sein Name.
const FOLGE_AN = {
  ids_anpassen: t("Automationen und Dashboards mit den alten IDs müssen danach angepasst werden."),
  writable_advanced: t("Falsche Werte verstellen die Regelung."),
};
const FOLGE_AUS = { panel: t("Das Panel lässt sich danach nur in Home Assistant wieder einschalten.") };
// Unter so vielen Tagen bis zum Neustart-Hinweis warnt das Profil „Individuell“; kürzer ist keine Laufzeit im Schongang.
const WARNEN_UNTER_TAGEN = 7;
const T_ZUENDDAUER = t("Die Dauer von Zündphase und Ausbrand erscheint nur bei 1\u202fmin.");
const UMFANG_INHALT = {
  alltag: t("Temperaturen, Betriebswahl, Sollwerte und Zeitprogramme."),
  fachparameter: t("Dazu Heizkurve, Grenzwerte und Estrichprogramm."),
  herstellerparameter: t("Dazu Verbrennungsregelung, Zündung und Antriebe."),
  individuell: t("Unter „Erweitert“ einzeln gewählt."),
};
const SPALTEN = [
  ["messwerte", t("Messwerte")],
  ["betriebswerte", t("Betriebswerte")],
  ["einstellwerte", t("Einstellwerte")],
];

export function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Ein Name vom Server; er ist schon übersetzt. */
export function roh(tag, klasse, text) {
  const el = knoten(tag, klasse, text);
  el.dataset.roh = "";
  return el;
}

const hatSpalten = (feld) => (feld.auswahl || []).some((eintrag) => "messwerte" in eintrag);
const hatZahlen = (feld) => feld.art === "auswahl" && Boolean(feld.stand) && feld.auswahl.some(({ wert }) => wert in feld.stand);

/** Die Hauptwahl eines Bereichs: Sie zeigt zu jedem Wert Angaben und steht deshalb zuerst und in voller Breite. */
export const istHauptwahl = (feld) => hatSpalten(feld) || hatZahlen(feld);

export const EinstellungsfelderMixin = (Basis) =>
  class extends Basis {
    /** Eine Zeile: Name und Unterzeile links, Bedienung rechts; `breit` stellt die Bedienung darunter. */
    _esZeile(name, unter, bedienung, breit = false) {
      const zeile = knoten("div", breit ? "es-zeile breit" : "es-zeile");
      const text = knoten("div", "es-text");
      text.append(name, ...unter);
      zeile.append(text, ...(bedienung ? [bedienung] : []));
      return zeile;
    }

    /** Ein Feld samt Kennzeichen „geändert“ und Fehler vom Server. */
    _esFeld(feld, zugriff) {
      const punkt = this._esPunkt();
      const name = knoten("div", "es-name");
      name.append(punkt, roh("span", "", feld.name), ...this._neuWort(feld));
      const stand = this._esStandzeile(feld);
      const folge = knoten("div", "es-unter");
      const fehler = knoten("div", "es-unter es-fehler");
      fehler.id = `es-fehler-${zugriff.schluessel}`;
      const { teil, breit, stellen } = this._esBedienteil(feld, zugriff);
      const eingabe = teil.querySelector("input") || teil.querySelector("select") || teil;
      eingabe.setAttribute("aria-describedby", fehler.id);
      this._esBinden(() => {
        punkt.hidden = !zugriff.geaendert();
        const text = this._esFolgezeile(feld, zugriff, folge);
        folge.textContent = text;
        folge.hidden = !text;
        fehler.textContent = zugriff.fehler();
        fehler.hidden = !zugriff.fehler();
        eingabe.setAttribute("aria-invalid", String(Boolean(zugriff.fehler())));
        stellen();
      });
      const erklaerung = feld.erklaerung ? [roh("div", "es-unter", feld.erklaerung)] : [];
      return this._esZeile(name, [...erklaerung, ...(stand ? [stand] : []), folge, fehler], teil, breit);
    }

    /** Was der Wert eines Felds nach sich zieht; am InfoWIN Touch auch die Tage bis zum Neustart-Hinweis. */
    _esFolgezeile(feld, zugriff, zeile) {
      if (feld.kennung === "abruf_messwerte") return Number(zugriff.wert()) > 1 ? this._t(T_ZUENDDAUER) : "";
      if (feld.kennung === "abruf_einstellwerte") {
        const tage = this._esHinweisTage(zugriff.adresse, feld);
        const wenig = Boolean(tage) && (tage.startsWith("<") || Number(tage) < WARNEN_UNTER_TAGEN);
        zeile.classList.toggle("es-warnung", wenig);
        if (!wenig) return "";
        const satz = this._t("Hinweis zum Neustart nach {tage}.").replace("{tage}", this._esTage(tage));
        return `${satz} ${this._t("Ohne Neustart kann die Anzeige des InfoWIN Touch ausfallen.")}`;
      }
      const text = (zugriff.wert() ? FOLGE_AN : FOLGE_AUS)[feld.kennung];
      return text ? this._t(text) : "";
    }

    /** Tage bis zum Neustart-Hinweis mit den eigenen Minuten: aus der letzten Prüfung, sonst der gespeicherte Stand. */
    _esHinweisTage(adresse, feld) {
      return ((this._es || {}).hinweisTage || {})[adresse] || ((feld && feld.stand) || {}).tage;
    }

    /** Die Zeile „Individuell“ mit den eingestellten Minuten; ein kürzerer Wert als links davon wird angehoben. */
    _esEigeneZeile(zugriff) {
      let minuten = 0;
      const zeile = {};
      for (const [spalte] of SPALTEN) {
        minuten = Math.max(minuten, Number(zugriff.nachbar(`abruf_${spalte}`).wert) || 0);
        zeile[spalte] = minuten ? `${minuten}\u202fmin` : "–";
      }
      return { ...zeile, tage: this._esHinweisTage(zugriff.adresse, zugriff.nachbar("abruf_einstellwerte").feld) };
    }

    _esPunkt() {
      const punkt = knoten("i", "es-punkt");
      punkt.setAttribute("role", "img");
      punkt.setAttribute("aria-label", this._t("Geändert"));
      return punkt;
    }

    _esBedienteil(feld, zugriff) {
      const bauer = {
        schalter: () => this._esSchalter(feld, zugriff),
        auswahl: () => this._esAuswahl(feld, zugriff),
        mehrfach: () => this._esMehrfach(feld, zugriff),
        label: () => this._esMehrfach(feld, zugriff),
        zahl: () => this._esEingabe(feld, zugriff, "number"),
        text: () => this._esEingabe(feld, zugriff, "text"),
        entitaet: () => this._esEntitaet(feld, zugriff),
      }[feld.art];
      if (bauer) return bauer();
      // Eine Art, die diese Fassung nicht kennt, steht nur zum Lesen da.
      const wert = feld.wert !== null && typeof feld.wert !== "object" ? String(feld.wert) : "–";
      return { teil: roh("div", "es-wert", wert), breit: false, stellen: () => {} };
    }

    /** Was gerade gilt, soweit der Server es weiß. */
    _esStandzeile(feld) {
      const stand = feld.stand;
      let text = "";
      if (stand && "ausfall" in stand) text = this._esModbus(stand);
      else if (stand && "liest" in stand) text = this._t(stand.liest ? "Derzeit an." : "Derzeit aus.");
      else if (hatSpalten(feld) && feld.auswahl.some(({ tage }) => tage)) {
        text = this._t("Das InfoWIN Touch protokolliert jede Abfrage. Wenn das Protokoll zu groß wird, fällt die Anzeige aus, bis das Touch kurz stromlos war.");
      }
      return text ? knoten("div", "es-unter", text) : null;
    }

    _esModbus({ ausfall, liest, werte, port }) {
      if (ausfall) return this._t("Ausfall, Abruf über HTTP");
      if (!liest || !werte) return this._t("Derzeit aus.");
      return this._tRoh("{n} Werte kommen über Modbus TCP, Port {port}.", { n: werte, port });
    }

    _esSchalter(feld, zugriff) {
      const teil = knoten("button", "automatik-schalter es-schalter");
      teil.type = "button";
      teil.dataset.feld = zugriff.schluessel;
      teil.setAttribute("role", "switch");
      teil.setAttribute("aria-label", feld.name);
      teil.appendChild(document.createElement("i"));
      teil.addEventListener("click", () => zugriff.setzen(!zugriff.wert()));
      const stellen = () => {
        teil.setAttribute("aria-checked", String(Boolean(zugriff.wert())));
        teil.classList.toggle("an", Boolean(zugriff.wert()));
      };
      return { teil, breit: false, stellen };
    }

    _esAuswahl(feld, zugriff) {
      if (istHauptwahl(feld)) return this._esHauptwahl(feld, zugriff);
      const zeichen = feld.auswahl.reduce((summe, { name }) => summe + String(name).length, 0);
      if (feld.auswahl.length <= TASTEN_BIS && zeichen <= TASTEN_ZEICHEN) return this._esTasten(feld, zugriff);
      const teil = document.createElement("select");
      teil.className = "es-eingabe";
      teil.dataset.feld = zugriff.schluessel;
      teil.setAttribute("aria-label", feld.name);
      feld.auswahl.forEach(({ wert, name }) => {
        const option = roh("option", "", name);
        option.value = wert;
        teil.appendChild(option);
      });
      teil.addEventListener("change", () => zugriff.setzen(teil.value));
      return { teil, breit: false, stellen: () => (teil.value = zugriff.wert()) };
    }

    /** Wenige kurze Werte als Tasten nebeneinander. */
    _esTasten(feld, zugriff) {
      const teil = knoten("div", "automatik-segment es-segment");
      const tasten = feld.auswahl.map(({ wert, name }) => [roh("button", "", name), wert]);
      const stellen = this._esWahlgruppe(teil, feld, zugriff, tasten);
      return { teil, breit: false, stellen };
    }

    /** Profile mit ihren Abständen oder der Umfang mit der Zahl seiner Werte, untereinander zum Antippen. */
    _esHauptwahl(feld, zugriff) {
      const huelle = knoten("div", "es-wahlhuelle");
      const liste = knoten("div", "es-wahl");
      const mitTagen = feld.auswahl.some(({ tage }) => tage);
      const tabelle = hatSpalten(feld);
      if (tabelle) {
        huelle.classList.add("tabelle");
        huelle.classList.toggle("ohne-tage", !mitTagen);
        const kopf = knoten("div", "es-wahlkopf");
        kopf.setAttribute("aria-hidden", "true");
        const spalten = [...SPALTEN.map(([, titel]) => titel), ...(mitTagen ? ["Hinweis nach"] : [])];
        kopf.append(knoten("span"), knoten("span"), ...spalten.map((titel) => knoten("span", "", this._t(titel))));
        huelle.appendChild(kopf);
      }
      const warnungen = [];
      const eigene = [];
      const tasten = feld.auswahl.map((eintrag) => {
        const taste = knoten("button");
        const text = knoten("span", "es-wahltext");
        text.append(roh("b", "", eintrag.name), ...this._esWahlzeilen(feld, eintrag));
        taste.append(knoten("span", "es-knopf"), text);
        if (tabelle) {
          const zahlen = [...SPALTEN, ...(mitTagen ? ["tage"] : [])].map(() => knoten("span", "es-zahl"));
          const eng = (mitTagen ? ["abstand", "tage"] : ["abstand"]).map(() => knoten("small", "eng"));
          const fuellen = (angaben) => {
            const texte = [...SPALTEN.map(([spalte]) => angaben[spalte]), this._esTage(angaben.tage)];
            zahlen.forEach((zahl, i) => (zahl.textContent = texte[i]));
            this._esEngzeilen(angaben).forEach((zeile, i) => eng[i] && (eng[i].textContent = zeile));
          };
          text.append(...eng);
          taste.append(...zahlen);
          if (eintrag.messwerte) fuellen(eintrag);
          else eigene.push(() => fuellen(this._esEigeneZeile(zugriff)));
          const warnung = this._esProfilwarnung(eintrag);
          if (warnung) {
            taste.appendChild(warnung);
            warnungen.push([warnung, eintrag.wert]);
          }
        }
        return [taste, eintrag.wert];
      });
      const gewaehlt = this._esWahlgruppe(liste, feld, zugriff, tasten);
      huelle.appendChild(liste);
      const stellen = () => {
        gewaehlt();
        eigene.forEach((fuellen) => fuellen());
        warnungen.forEach(([warnung, wert]) => (warnung.hidden = zugriff.wert() !== wert));
      };
      return { teil: huelle, breit: true, stellen };
    }

    /** Die kleinen Zeilen unter einem Eintrag der Hauptwahl. */
    _esWahlzeilen(feld, eintrag) {
      const stand = feld.stand || {};
      const zeilen = [];
      const klein = (text, klasse = "") => zeilen.push(knoten("small", klasse, text));
      if (!hatSpalten(feld)) {
        if (UMFANG_INHALT[eintrag.wert]) klein(this._t(UMFANG_INHALT[eintrag.wert]));
        const anzahl = stand[eintrag.wert];
        const erster = eintrag === feld.auswahl[0];
        if (anzahl === 1) klein(this._t(erster ? "1 Wert" : "1 Wert mehr"));
        else if (anzahl) klein(this._tMit(erster ? "{n} Werte" : "{n} Werte mehr", { n: anzahl }));
        else if (anzahl === null) klein(this._t("HeatNexus liest diese Werte nach dem Speichern ein."));
        return zeilen;
      }
      const entspricht = eintrag.wert === "automatisch" && feld.auswahl.find(({ wert }) => wert === stand.automatisch);
      if (entspricht) zeilen.push(roh("small", "", entspricht.name));
      if (stand.ersparnis && eintrag.wert === "schongang") klein(this._tMit("Rund {n}\u202f% weniger Abfragen", { n: stand.ersparnis }));
      if (!eintrag.messwerte) klein(this._t("Eigene Minuten für jede Art von Werten"));
      return zeilen;
    }

    /** Die Spalten als Text für schmale Bildschirme, die keine Tabelle zeigen. */
    _esEngzeilen({ messwerte, einstellwerte, tage }) {
      const abstand = this._t("Messwerte alle {mess}, Einstellwerte alle {einstell}");
      return [abstand.replace("{mess}", messwerte).replace("{einstell}", einstellwerte), this._t("Hinweis nach {tage}").replace("{tage}", this._esTage(tage))];
    }

    /** „60 Tagen“, wie es hinter „Hinweis nach“ steht; unter einem Tag kommt „< 1“ vom Server. */
    _esTage(tage) {
      if (!tage) return "–";
      if (tage === "1") return this._t("1 Tag");
      return tage.startsWith("<") ? this._t("unter 1 Tag") : this._tMit("{n} Tagen", { n: tage });
    }

    /** Gefahr eines Profils, dessen Hinweis schon nach höchstens einem Tag kommt. */
    _esProfilwarnung({ tage }) {
      if (!tage || !(tage === "1" || tage.startsWith("<"))) return null;
      return knoten("small", "es-warnung", this._t("Der Hinweis zum Neustart kommt etwa täglich. Ohne Neustart kann die Anzeige des InfoWIN Touch ausfallen."));
    }

    /** Eine Gruppe, aus der genau ein Wert gilt; Pfeiltasten wechseln wie bei Optionsfeldern. */
    _esWahlgruppe(gruppe, feld, zugriff, tasten) {
      gruppe.setAttribute("role", "radiogroup");
      gruppe.setAttribute("aria-label", feld.name);
      const alle = tasten.map(([taste]) => taste);
      tasten.forEach(([taste, wert]) => {
        taste.type = "button";
        taste.setAttribute("role", "radio");
        taste.dataset.feld = `${zugriff.schluessel}|${wert}`;
        taste.addEventListener("click", () => zugriff.setzen(wert));
        gruppe.appendChild(taste);
      });
      gruppe.addEventListener("keydown", (ereignis) => {
        const stelle = alle.findIndex((taste) => taste === ereignis.target);
        const ziel = stelle >= 0 && (this._pfeilZiel(alle, stelle, ereignis.key, true) || this._pfeilZiel(alle, stelle, ereignis.key, false));
        if (!ziel) return;
        ereignis.preventDefault();
        zugriff.setzen(tasten[alle.indexOf(ziel)][1]);
        ziel.focus();
      });
      return () => {
        const gilt = tasten.some(([, wert]) => wert === zugriff.wert());
        tasten.forEach(([taste, wert], stelle) => {
          const an = wert === zugriff.wert();
          taste.setAttribute("aria-checked", String(an));
          taste.setAttribute("tabindex", an || (!gilt && !stelle) ? "0" : "-1");
        });
      };
    }

    /** Mehrere Werte zum Anhaken, nach Gruppe gegliedert; eine lange Liste klappt zu und zählt im Kopf. */
    _esMehrfach(feld, zugriff) {
      const bekannt = new Set(feld.auswahl.map(({ wert }) => wert));
      // Ein gewählter Wert, den es nicht mehr gibt, bleibt sichtbar und lässt sich abwählen.
      const auswahl = [...feld.auswahl, ...feld.wert.filter((wert) => !bekannt.has(wert)).map((wert) => ({ wert, name: wert }))];
      if (!auswahl.length) return { teil: knoten("div", "es-wert leise", this._t("Keine vorhanden")), breit: false, stellen: () => {} };
      const liste = knoten("div", "es-haken");
      const felder = [];
      const gruppen = new Map();
      auswahl.forEach((eintrag) => gruppen.set(eintrag.gruppe, [...(gruppen.get(eintrag.gruppe) || []), eintrag]));
      gruppen.forEach((eintraege, gruppe) => {
        if (gruppe) liste.appendChild(roh("div", "es-gruppe", gruppe));
        eintraege.forEach(({ wert, name }) => {
          const zeile = knoten("label", "es-hakenzeile");
          const haken = document.createElement("input");
          haken.type = "checkbox";
          haken.dataset.feld = `${zugriff.schluessel}|${wert}`;
          haken.addEventListener("change", () => {
            const bisher = zugriff.wert();
            zugriff.setzen(haken.checked ? [...bisher, wert] : bisher.filter((w) => w !== wert));
          });
          zeile.append(haken, roh("span", "", name));
          felder.push([haken, wert]);
          liste.appendChild(zeile);
        });
      });
      const hoechstens = (feld.grenzen || {}).hoechstens || Infinity;
      const stellenListe = () => {
        const gewaehlt = new Set(zugriff.wert());
        felder.forEach(([haken, wert]) => {
          haken.checked = gewaehlt.has(wert);
          haken.disabled = !haken.checked && gewaehlt.size >= hoechstens;
        });
      };
      if (auswahl.length <= MEHRFACH_OFFEN_BIS) {
        liste.setAttribute("role", "group");
        liste.setAttribute("aria-label", feld.name);
        return { teil: liste, breit: true, stellen: stellenListe };
      }
      return this._esKlappliste(feld, zugriff, liste, auswahl.length, stellenListe);
    }

    _esKlappliste(feld, zugriff, liste, gesamt, stellenListe) {
      const teil = knoten("details", "es-klappliste");
      const kopf = document.createElement("summary");
      kopf.setAttribute("aria-label", feld.name);
      kopf.dataset.feld = zugriff.schluessel;
      const anzahl = knoten("span");
      kopf.append(anzahl, this._symbolKnoten("mdi:chevron-down", "pfeil"));
      teil.append(kopf, liste);
      this._esAufklappen(teil, zugriff.schluessel);
      const stellen = () => {
        anzahl.textContent = this._tMit("{n} von {gesamt} gewählt", { n: zugriff.wert().length, gesamt });
        stellenListe();
      };
      return { teil, breit: true, stellen };
    }

    /** Aufgeklapptes bleibt über einen Neuaufbau der Seite offen. */
    _esAufklappen(details, schluessel) {
      const { offen } = this._es;
      details.open = offen.has(schluessel);
      details.addEventListener("toggle", () => (details.open ? offen.add(schluessel) : offen.delete(schluessel)));
    }

    _esEingabe(feld, zugriff, typ) {
      const huelle = knoten("div", "es-eingabehuelle");
      const teil = knoten("input", "es-eingabe");
      teil.type = typ;
      teil.dataset.feld = zugriff.schluessel;
      teil.setAttribute("aria-label", feld.name);
      const zahl = typ === "number";
      const { min, max, schritt, einheit } = feld.grenzen || {};
      if (zahl) {
        teil.setAttribute("inputmode", "decimal");
        [["min", min], ["max", max], ["step", schritt]].forEach(([merkmal, wert]) => wert != null && teil.setAttribute(merkmal, wert));
        huelle.classList.add("zahl");
      }
      // Unlesbares meldet der Browser als leeren Text. Es bleibt Text, den der Server ablehnt; nur ein geleertes Feld entfernt den Wert.
      const gelesen = () => (teil.value !== "" ? Number(teil.value) : (teil.validity || {}).badInput ? "" : null);
      teil.addEventListener("input", () => zugriff.setzen(zahl ? gelesen() : teil.value));
      if (zahl && mitTasten(feld.grenzen)) {
        const tasten = zahlHuelle(teil, { t: (text) => this._t(text), name: feld.name, einheit: einheit || null, start: min });
        return { teil: tasten, breit: false, stellen: () => this._esWertSetzen(teil, zugriff.wert()) };
      }
      huelle.append(teil, ...(einheit ? [roh("span", "es-einheit", einheit)] : []));
      const stellen = () => this._esWertSetzen(teil, zugriff.wert());
      return { teil: huelle, breit: false, stellen };
    }

    /** Beim Tippen bleibt der Text stehen, sonst spränge die Schreibmarke. */
    _esWertSetzen(teil, wert) {
      const text = wert === null || wert === undefined ? "" : String(wert);
      if (this.shadowRoot.activeElement !== teil && teil.value !== text) teil.value = text;
    }

    /** Eine Entität zum Suchen nach Name oder Kennung; darunter steht, welche gerade gewählt ist. */
    _esEntitaet(feld, zugriff) {
      const huelle = knoten("div", "es-eingabehuelle entitaet");
      const teil = knoten("input", "es-eingabe");
      const liste = document.createElement("datalist");
      liste.id = `es-liste-${zugriff.schluessel}`;
      const zustaende = this._hass.states || {};
      const { domain, device_class: klasse } = feld.grenzen || {};
      Object.values(zustaende)
        .filter((z) => !domain || domain.includes(z.entity_id.split(".")[0]))
        .filter((z) => !klasse || klasse.includes((z.attributes || {}).device_class))
        .forEach((z) => {
          const option = roh("option", "", (z.attributes || {}).friendly_name || z.entity_id);
          option.value = z.entity_id;
          liste.appendChild(option);
        });
      teil.type = "text";
      teil.setAttribute("list", liste.id);
      teil.setAttribute("autocomplete", "off");
      teil.setAttribute("aria-label", feld.name);
      teil.placeholder = this._t("Entität suchen …");
      teil.dataset.feld = zugriff.schluessel;
      const setzen = () => zugriff.setzen(teil.value.trim() || null);
      // Halb getippte Kennungen gehen nicht an den Server; beim Verlassen des Felds gilt der Text.
      teil.addEventListener("input", () => (!teil.value || zustaende[teil.value]) && setzen());
      // Beim Neuzeichnen verliert das alte Feld den Fokus; sein Text zieht um und gilt noch nicht.
      teil.addEventListener("change", () => (this._es || {}).getippt || setzen());
      const name = roh("div", "es-unter");
      const vorschlag = this._esVorschlagtaste(feld, zugriff);
      huelle.append(teil, liste, name, ...(vorschlag ? [vorschlag] : []));
      const stellen = () => {
        this._esWertSetzen(teil, zugriff.wert());
        const zustand = zustaende[zugriff.wert()];
        name.textContent = (zustand && zustand.attributes.friendly_name) || "";
        name.hidden = !name.textContent;
        if (vorschlag) vorschlag.hidden = Boolean(zugriff.wert());
      };
      return { teil: huelle, breit: false, stellen };
    }
  };
