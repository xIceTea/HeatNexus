/**
 * Fortschritt eines Kennwerts ohne Ergebnis: ein Balken und der Stand in Worten, etwa „5 von 7 Heiztagen“.
 *
 * Teil der Oberfläche `heatnexus-panel.js`. Stand, Ziel und Art kommen vom Server (`befund/form.py`);
 * ohne Tagesziel steht statt des Balkens der Grund.
 */

// Sommertage fehlen den ganzen Winter über; der Text nennt deshalb, worauf der Kennwert wartet.
const TEXTE = {
  tage: "{n} von {m} Tagen",
  heiztage: "{n} von {m} Heiztagen",
  sommertage: "Braucht Sommertage: {n} von {m}",
  vergleichstage: "{n} von {m} Vergleichstagen",
};

/** Kurze Gründe für die Kachel, wenn ein Kennwert auf etwas anderes wartet als auf eine Zahl von Tagen. */
export const GRUND_KURZ = {
  heiztage: "Braucht Heiztage",
  naechte: "Braucht Nächte mit 5 bis 15\u202f°C",
  schaltpunkte: "Wartet auf Ein- und Ausschalten",
  volltag: "Braucht einen vollen Tag",
  nennleistung: "Nennleistung fehlt",
  verbrauch: "Noch kein Verbrauch gemessen",
  messungen: "Braucht mehr Messungen",
  sockel: "Zuletzt kaum geheizt",
  ungenau: "Modell noch zu ungenau",
};

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  el.className = klasse;
  if (text !== undefined) el.textContent = text;
  return el;
}

/** Der Stand in Worten; `t` übersetzt den Text, die Zahlen setzt diese Funktion ein. */
function fortschrittText({ stand, ziel, art }, t) {
  return t(TEXTE[art] || TEXTE.tage).replace("{n}", stand).replace("{m}", ziel);
}

/** Text und Balken für die Kachel; ohne Fortschritt `null`. Vorleser lesen den Text, der Balken bleibt stumm. */
export function fortschrittKnoten(fortschritt, t) {
  if (!fortschritt || !(fortschritt.ziel > 0)) return null;
  const huelle = knoten("span", "fortschritt");
  const balken = knoten("span", "fortschritt-balken");
  balken.setAttribute("aria-hidden", "true");
  const fuellung = knoten("i", "");
  fuellung.style.width = `${Math.round(Math.max(0, Math.min(1, fortschritt.stand / fortschritt.ziel)) * 100)}%`;
  balken.appendChild(fuellung);
  huelle.append(knoten("span", "fortschritt-text", fortschrittText(fortschritt, t)), balken);
  return huelle;
}
