/**
 * Die Editoren der Zeitprogramme: unter einer Tageszeile und im Dialog über alle Blöcke, mit denselben Feldern.
 *
 * Der Zeileneditor arbeitet auf einem Modell, das der Aufrufer hält; so übersteht ein offener Editor das Neuzeichnen.
 */

import { SCHALTPUNKTE_MAX } from "./ordnung.js";
import {
  FORMATBEREICH,
  TAGE,
  WERTRASTER,
  ZEITRASTER,
  abschnitte,
  aufWertraster,
  aufZeitraster,
  minuten,
  neueSchaltzeit,
  skala,
  spaetesterWert,
  tagesbereich,
  tagText,
  uhrzeit,
} from "./zeitprogramm.js";
import { tagesspur } from "./zeitprogrammseite.js";
import { zahlHuelle, zahlTastenBenennen } from "./teile/zahlfeld.js";

const OHNE = (text) => text;

const ERSTER_WERT = 20;

function taste(text, klasse, aktion) {
  const knopf = document.createElement("button");
  knopf.type = "button";
  knopf.className = klasse;
  knopf.textContent = text;
  knopf.addEventListener("click", aktion);
  return knopf;
}

/** Die Felder und Tasten einer Schaltzeit für Vorleser benennen: der Wert und das Entfernen nach der Uhrzeit. */
function zeileBenennen(zeile, punkt, nummer, { zeit, wert, weg }, t) {
  const uhr = uhrzeit(punkt.zeit);
  zeit.setAttribute("aria-label", `${t("Schaltzeit")} ${nummer + 1}`);
  const name = `${t(wert.tagName === "SELECT" ? "Schaltzustand" : "Solltemperatur")} ${t("ab")} ${uhr}`;
  wert.setAttribute("aria-label", name);
  const huelle = zeile.querySelector(".zahl-feld");
  if (huelle) zahlTastenBenennen(huelle, name, t);
  weg.setAttribute("aria-label", `${t("Schaltzeit entfernen")}: ${uhr}`);
}

/**
 * Das Feld der Schaltzeit; es rastet auf die Viertelstunde und meldet die neue Zeit.
 * Chrome meldet `change` nach jeder Ziffer: Solange getippt wird, bleibt der Text im Feld unberührt.
 */
export function zeitFeld(punkt, geaendert) {
  const feld = document.createElement("input");
  feld.type = "time";
  feld.step = String(ZEITRASTER * 60);
  feld.value = uhrzeit(punkt.zeit);
  let imFeld = false;
  const zeigen = () => {
    if (!imFeld) feld.value = uhrzeit(punkt.zeit);
  };
  feld.addEventListener("focus", () => (imFeld = true));
  feld.addEventListener("blur", () => {
    imFeld = false;
    zeigen();
  });
  feld.addEventListener("change", () => {
    const gelesen = minuten(feld.value);
    if (gelesen !== null) geaendert(aufZeitraster(gelesen));
    zeigen();
  });
  return feld;
}

/** Das Feld des Werts: Ein/Aus bei einem Schaltprogramm, sonst eine Temperatur im Raster des Programms. */
export function wertFeld(punkt, grenzen, t, geaendert) {
  if (grenzen.schalt) {
    const auswahl = document.createElement("select");
    [
      ["1", "Ein"],
      ["0", "Aus"],
    ].forEach(([schluessel, text]) => {
      const eintrag = document.createElement("option");
      eintrag.value = schluessel;
      eintrag.textContent = t(text);
      auswahl.appendChild(eintrag);
    });
    auswahl.value = punkt.wert >= 0.5 ? "1" : "0";
    auswahl.addEventListener("change", () => geaendert(Number(auswahl.value)));
    return auswahl;
  }
  const bereich = grenzen.bereich || FORMATBEREICH;
  const feld = document.createElement("input");
  feld.type = "number";
  feld.step = String(WERTRASTER);
  feld.min = String(bereich.min);
  feld.max = String(bereich.max);
  feld.value = String(punkt.wert);
  feld.addEventListener("change", () => {
    const gelesen = feld.value === "" ? NaN : Number(feld.value);
    if (Number.isFinite(gelesen)) {
      const gerastert = aufWertraster(gelesen, bereich);
      feld.value = String(gerastert);
      geaendert(gerastert);
    } else feld.value = String(punkt.wert);
  });
  return feld;
}

function punktZeile(modell, nummer, { grenzen, t, neu }) {
  const punkt = modell.punkte[nummer];
  const zeile = document.createElement("div");
  zeile.className = "zp-ze-punkt";
  const ab = document.createElement("span");
  ab.className = "zp-ze-ab";
  ab.textContent = t("ab");
  const zeit = zeitFeld(punkt, (gelesen) => {
    punkt.zeit = gelesen;
    benennen();
    neu(false);
  });
  zeit.className = "zp-ze-feld";
  zeit.dataset.fokus = `zeit:${nummer}`;
  const wert = wertFeld(punkt, grenzen, t, (gelesen) => {
    punkt.wert = gelesen;
    neu(false);
  });
  if (grenzen.schalt) wert.classList.add("zp-ze-feld");
  wert.classList.add("zp-wert");
  wert.dataset.fokus = `wert:${nummer}`;
  const einheit = document.createElement("span");
  einheit.className = "zp-einheit";
  const werte = grenzen.schalt ? [wert, einheit] : [zahlHuelle(wert, { t, name: t("Solltemperatur"), einheit: "°C" })];
  const weg = taste("✕", "zp-ze-weg", () => {
    modell.punkte.splice(nummer, 1);
    neu(true);
  });
  weg.title = t("Schaltzeit entfernen");
  weg.dataset.fokus = `weg:${nummer}`;
  zeile.append(ab, zeit, ...werte, weg);
  const benennen = () => zeileBenennen(zeile, punkt, nummer, { zeit, wert, weg }, t);
  benennen();
  return zeile;
}

function tagLeiste(modell, t, neu) {
  const leiste = document.createElement("div");
  leiste.className = "zp-ze-tage";
  TAGE.forEach((tag) => {
    const knopf = taste(tagText(tag, t), "zp-tagwahl", () => {
      modell.tage = modell.tage.includes(tag)
        ? modell.tage.filter((eintrag) => eintrag !== tag)
        : TAGE.filter((code) => code === tag || modell.tage.includes(code));
      neu(true);
    });
    knopf.dataset.tag = tag;
    knopf.dataset.fokus = `tag:${tag}`;
    knopf.setAttribute("aria-pressed", String(modell.tage.includes(tag)));
    leiste.appendChild(knopf);
  });
  return leiste;
}

/** Der Schlüssel des Bedienelements im Editor, das gerade den Fokus hat. */
function fokusSchluessel(knoten) {
  const wurzel = knoten.getRootNode ? knoten.getRootNode() : document;
  const aktiv = wurzel.activeElement;
  return aktiv && knoten.contains(aktiv) ? aktiv.dataset.fokus || null : null;
}

/** Den Fokus nach dem Neuaufbau zurückgeben; eine entfernte Schaltzeit gibt ihn an die vorige ab. */
function fokusZurueck(knoten, schluessel) {
  if (!schluessel) return;
  const [art, stelle] = schluessel.split(":");
  const kandidaten = [schluessel];
  if (art === "weg") kandidaten.push(`weg:${Number(stelle) - 1}`);
  kandidaten.push("mehr", "zeit:0");
  const ziel = kandidaten
    .map((eintrag) => knoten.querySelector(`[data-fokus="${eintrag}"]`))
    .find((element) => element && !element.disabled);
  if (ziel) ziel.focus({ preventScroll: true });
}

function ueberschrift(text) {
  const kopf = document.createElement("div");
  kopf.className = "zp-ze-kopf";
  kopf.textContent = text;
  return kopf;
}

/**
 * Den Editor bauen. `modell` ({tage, punkte}) ändert er selbst; `speichern` bekommt es sortiert zurück
 * und liefert Fehlertexte oder nichts. `vortag` liefert zum Stand den Wert vor der ersten Schaltzeit.
 * `hinweis` steht beim Öffnen in der Meldungszeile; `loesen` nennt zu den gewählten Tagen, was Speichern am Block ändert.
 */
export function zeileneditorKnoten(
  modell,
  { grenzen, t = OHNE, sprache, speichern, abbrechen, vortag = () => null, hinweis = "", loesen = () => "" }
) {
  const knoten = document.createElement("div");
  knoten.className = "zp-zeileneditor";
  const vorschau = document.createElement("div");
  vorschau.className = "zp-ze-vorschau";
  const meldung = document.createElement("div");
  meldung.className = "zp-meldung";
  meldung.setAttribute("role", "status");
  meldung.textContent = hinweis;

  const spurZeichnen = () => {
    const sortiert = [...modell.punkte].sort((a, b) => a.zeit - b.zeit);
    const morgen = vortag({ tage: [...modell.tage], punkte: sortiert });
    vorschau.replaceChildren(tagesspur(abschnitte(sortiert, morgen), grenzen, { t, sprache }));
  };
  const zeichnen = () => {
    const fokus = fokusSchluessel(knoten);
    const punkte = document.createElement("div");
    punkte.className = "zp-ze-punkte";
    modell.punkte.forEach((_, nummer) => punkte.appendChild(punktZeile(modell, nummer, { grenzen, t, neu })));
    const mehr = taste(t("+ Schaltzeit"), "zp-ze-mehr", () => {
      const zeit = neueSchaltzeit(modell.punkte);
      if (zeit === null) return;
      const wert = spaetesterWert(modell.punkte);
      modell.punkte.push({ zeit, wert: wert !== null ? wert : grenzen.schalt ? 1 : ERSTER_WERT });
      neu(true);
    });
    mehr.disabled = modell.punkte.length >= SCHALTPUNKTE_MAX || neueSchaltzeit(modell.punkte) === null;
    mehr.dataset.fokus = "mehr";
    const aktionen = document.createElement("div");
    aktionen.className = "zp-ze-aktionen";
    aktionen.append(
      taste(t("Abbrechen"), "zp-taste zp-abbrechen", abbrechen),
      taste(t("Speichern"), "zp-taste betont zp-speichern", () => {
        const fehler = speichern({
          tage: [...modell.tage],
          punkte: [...modell.punkte].sort((a, b) => a.zeit - b.zeit),
        });
        meldung.className = fehler && fehler.length ? "zp-meldung fehler" : "zp-meldung";
        meldung.textContent = fehler && fehler.length ? fehler.join(" ") : "";
      })
    );
    const geloest = document.createElement("div");
    geloest.className = "zp-ze-loesen";
    geloest.textContent = loesen([...modell.tage]);
    geloest.hidden = !geloest.textContent;
    knoten.replaceChildren(
      ueberschrift(t("Schaltzeiten · jeder Wert gilt ab seiner Uhrzeit bis zur nächsten")),
      punkte,
      mehr,
      ueberschrift(t("Gilt für")),
      tagLeiste(modell, t, neu),
      geloest,
      vorschau,
      meldung,
      aktionen
    );
    spurZeichnen();
    fokusZurueck(knoten, fokus);
  };
  // Neue oder entfernte Zeilen bauen den Editor neu; ein geänderter Wert zeichnet nur die Spur.
  function neu(ganz) {
    if (ganz) zeichnen();
    else spurZeichnen();
  }
  knoten.addEventListener("keydown", (ereignis) => {
    if (ereignis.key !== "Escape") return;
    ereignis.preventDefault();
    ereignis.stopPropagation();
    abbrechen();
  });
  zeichnen();
  return knoten;
}

/**
 * Der Dialog-Editor: je Block die Wochentage und eine Tabelle der Schaltzeiten.
 *
 * Zurück kommt der Knoten und ein `lesen()`, das den aktuellen Stand als
 * Blöcke liefert. Der Zustand liegt in einem eigenen Modell und nicht in den
 * Eingabefeldern: Beim Hinzufügen einer Zeile entstehen die Felder neu, und
 * was nur im DOM stünde, wäre dann weg.
 */
export function editorKnoten(bloecke, optionen = {}) {
  const t = optionen.t || OHNE;
  const grenzen = optionen.grenzen || skala(bloecke);
  // Eine eigene Kopie – solange nicht gespeichert ist, bleibt der Stand der
  // Anlage unangetastet.
  const modell = (bloecke || []).map((block) => ({
    tage: [...block.tage],
    punkte: block.punkte.map((punkt) => ({ ...punkt })),
  }));

  const knoten = document.createElement("div");
  knoten.className = "zp-editor";

  const zeichnen = () => {
    const fokus = fokusSchluessel(knoten);
    knoten.textContent = "";
    modell.forEach((block, stelle) => knoten.appendChild(blockKnoten(block, stelle)));

    const anfuegen = document.createElement("button");
    anfuegen.type = "button";
    anfuegen.className = "zp-taste";
    anfuegen.textContent = t("+ Block");
    anfuegen.title = t("Ein eigener Wochenplan für weitere Tage");
    anfuegen.addEventListener("click", () => {
      const belegt = new Set(modell.flatMap((block) => block.tage));
      modell.push({
        tage: TAGE.filter((tag) => !belegt.has(tag)),
        punkte: [{ zeit: 6 * 60, wert: grenzen.schalt ? 1 : ERSTER_WERT }],
      });
      zeichnen();
    });
    anfuegen.dataset.fokus = "anfuegen";
    knoten.appendChild(anfuegen);
    if (!fokus) return;
    // Verschwindet das Element, etwa eine entfernte Schaltzeit, geht der Fokus an das nächste passende.
    const elemente = [...knoten.querySelectorAll("[data-fokus]")].filter((element) => !element.disabled);
    const block = fokus.split(":")[0];
    const ziel =
      elemente.find((element) => element.dataset.fokus === fokus) ||
      elemente.find((element) => element.dataset.fokus === `${block}:mehr`) ||
      elemente.at(-1);
    if (ziel) ziel.focus({ preventScroll: true });
  };

  // Ein Symbol aus dem Vorrat von Home Assistant. Ein „x" sah nach
  // „Fenster schließen" aus; der Mülleimer sagt, was wirklich passiert.
  const symbol = (name) => {
    const ikone = document.createElement("ha-icon");
    ikone.setAttribute("icon", name);
    return ikone;
  };

  const blockKnoten = (block, stelle) => {
    const kasten = document.createElement("div");
    kasten.className = "zp-block";
    kasten.setAttribute("role", "group");

    const kopf = document.createElement("div");
    kopf.className = "zp-blockkopf";
    kopf.textContent = `${t("Block")} ${stelle + 1} · ${tagesbereich(block.tage, t)}`;
    kasten.setAttribute("aria-label", kopf.textContent);
    kasten.appendChild(kopf);

    const tage = document.createElement("div");
    tage.className = "zp-tage";
    TAGE.forEach((tag) => {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "zp-tag";
      taste.textContent = tagText(tag, t);
      const gewaehlt = block.tage.includes(tag);
      taste.setAttribute("aria-pressed", String(gewaehlt));
      taste.dataset.fokus = `${stelle}:tag:${tag}`;
      taste.addEventListener("click", () => {
        if (block.tage.includes(tag)) {
          block.tage = block.tage.filter((eintrag) => eintrag !== tag);
        } else {
          // Ein Tag gehört immer nur einem Block; sonst stünden für denselben
          // Tag zwei Programme im Gerät.
          modell.forEach((anderer) => {
            if (anderer !== block) anderer.tage = anderer.tage.filter((e) => e !== tag);
          });
          block.tage = TAGE.filter((code) => code === tag || block.tage.includes(code));
        }
        zeichnen();
      });
      tage.appendChild(taste);
    });
    kasten.appendChild(tage);

    // **Was hier eingestellt wird, ist der Startpunkt, nicht die Spanne.**
    // Ein Punkt gilt, bis der nächste kommt; das Ende einer Spanne ist der
    // Anfang der nächsten. Ohne diese Überschrift liest man die Zeilen wie
    // die „von – bis" der Leseansicht und stellt das Falsche ein.
    const wozu = document.createElement("div");
    wozu.className = "zp-punktekopf";
    wozu.textContent = t("Startpunkt");
    kasten.appendChild(wozu);

    const tabelle = document.createElement("div");
    tabelle.className = "zp-punkte";
    block.punkte.forEach((punkt, nummer) => {
      tabelle.appendChild(punktZeile(block, punkt, nummer));
    });
    kasten.appendChild(tabelle);

    const leiste = document.createElement("div");
    leiste.className = "zp-blockleiste";

    const mehr = document.createElement("button");
    mehr.type = "button";
    mehr.className = "zp-taste";
    mehr.textContent = t("+ Schaltzeit");
    mehr.dataset.fokus = `${stelle}:mehr`;
    mehr.disabled = block.punkte.length >= SCHALTPUNKTE_MAX || neueSchaltzeit(block.punkte) === null;
    mehr.addEventListener("click", () => {
      const zeit = neueSchaltzeit(block.punkte);
      if (zeit === null) return;
      const wert = spaetesterWert(block.punkte);
      block.punkte.push({ zeit, wert: wert !== null ? wert : grenzen.schalt ? 1 : ERSTER_WERT });
      zeichnen();
    });

    const weg = document.createElement("button");
    weg.type = "button";
    weg.className = "zp-taste";
    weg.append(symbol("mdi:trash-can-outline"));
    const wegText = document.createElement("span");
    wegText.textContent = t("Block entfernen");
    weg.appendChild(wegText);
    weg.dataset.fokus = `${stelle}:block`;
    weg.disabled = modell.length <= 1;
    weg.addEventListener("click", () => {
      modell.splice(stelle, 1);
      zeichnen();
    });

    leiste.append(mehr, weg);
    kasten.appendChild(leiste);
    return kasten;
  };

  const punktZeile = (block, punkt, nummer) => {
    const zeile = document.createElement("div");
    zeile.className = "zp-punkt";

    const zeit = zeitFeld(punkt, (gelesen) => {
      punkt.zeit = gelesen;
      benennen();
    });

    // Die Einheit hinter der Uhrzeit. Ohne sie steht im Editor eine nackte
    // Zeit neben einer nackten Zahl, und beim ersten Hinsehen ist nicht klar,
    // welches Feld was ist.
    const zeitEinheit = document.createElement("span");
    zeitEinheit.className = "zp-einheit";
    zeitEinheit.textContent = t("Uhr");

    const wert = wertFeld(punkt, grenzen, t, (gelesen) => {
      punkt.wert = gelesen;
    });
    wert.className = "zp-wert";

    const werte = grenzen.schalt ? wert : zahlHuelle(wert, { t, name: t("Solltemperatur"), einheit: "°C" });

    const weg = document.createElement("button");
    weg.type = "button";
    weg.className = "zp-weg";
    weg.appendChild(symbol("mdi:trash-can-outline"));
    weg.title = t("Schaltzeit entfernen");
    weg.dataset.fokus = `${modell.indexOf(block)}:weg:${nummer}`;
    weg.addEventListener("click", () => {
      block.punkte.splice(nummer, 1);
      zeichnen();
    });

    zeile.append(zeit, zeitEinheit, werte, weg);
    const benennen = () => zeileBenennen(zeile, punkt, nummer, { zeit, wert, weg }, t);
    benennen();
    return zeile;
  };

  zeichnen();

  return {
    knoten,
    lesen: () =>
      modell.map((block) => ({
        tage: TAGE.filter((tag) => block.tage.includes(tag)),
        punkte: [...block.punkte].sort((a, b) => a.zeit - b.zeit),
      })),
  };
}
