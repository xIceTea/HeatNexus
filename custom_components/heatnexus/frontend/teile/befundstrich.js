/**
 * Der Strich in einer Spur der Auswertung: Er folgt Maus, Finger und Pfeiltasten und zeigt den
 * Wert des Teils darunter in einer Blase über dem Strich.
 *
 * Gilt für die Spur der Kachel, die Spur im Fenster und die Bilder darunter. Die Fläche ist ein
 * Element mit `position: relative`; Strich und Blase hängen an ihr und bleiben in ihren Grenzen.
 */

import { mitBindestrich } from "./werte.js";

// Ab dieser Strecke in Pixeln gilt ein Finger als gezogen, nicht als getippt.
const ZIEHEN_PX = 6;

function knoten(tag, klasse) {
  const el = document.createElement(tag);
  el.className = klasse;
  return el;
}

/** Das Teil unter `x`; zwischen zwei Teilen das mit der nächsten Mitte. */
function teilBei(ziele, x) {
  let bestes = 0;
  let abstand = Infinity;
  ziele.forEach(([element], i) => {
    const r = element.getBoundingClientRect();
    const weg = x >= r.left && x <= r.right ? 0 : Math.abs(r.left + r.width / 2 - x);
    if (weg < abstand) {
      abstand = weg;
      bestes = i;
    }
  });
  return bestes;
}

/**
 * Den Strich an eine Fläche hängen. `ziele` sind Paare aus Element und Text. Mit `taste` nimmt die Kachel
 * die Pfeiltasten an, ohne `tasten` niemand; sonst ist die Fläche fokussierbar und heißt `beschriftung`.
 * `bereich` begrenzt den Strich in Prozent der Fläche.
 */
export function strichAnbringen(flaeche, ziele, { taste = null, tasten = true, beschriftung = "", bereich = {} } = {}) {
  if (!ziele.length) return;
  const { links = 0, rechts = 0, oben = 0, unten = 0 } = bereich;
  const linie = knoten("i", "befund-strich");
  linie.style.top = `${oben}%`;
  linie.style.bottom = `${unten}%`;
  const blase = knoten("span", "befund-blase");
  blase.style.bottom = `${100 - oben}%`;
  flaeche.classList.add("befund-strichflaeche");
  flaeche.append(linie, blase);
  const eigen = !taste;
  if (eigen) {
    flaeche.setAttribute("tabindex", "0");
    flaeche.setAttribute("role", "slider");
    if (beschriftung) flaeche.setAttribute("aria-label", beschriftung);
    flaeche.setAttribute("aria-valuemin", "1");
    flaeche.setAttribute("aria-valuemax", String(ziele.length));
    flaeche.setAttribute("aria-valuenow", "1");
    flaeche.setAttribute("aria-valuetext", mitBindestrich(ziele[0][1]));
  }
  let stelle = -1;
  let finger = null;

  const zeigen = (x, i) => {
    const r = flaeche.getBoundingClientRect();
    const von = (r.width * links) / 100;
    const bis = r.width - (r.width * rechts) / 100;
    const lage = Math.max(von, Math.min(bis, x - r.left));
    const neu = i === undefined ? teilBei(ziele, r.left + lage) : i;
    if (neu !== stelle && stelle >= 0) ziele[stelle][0].classList.remove("gewaehlt");
    stelle = neu;
    const [element, text] = ziele[stelle];
    element.classList.add("gewaehlt");
    linie.style.left = `${lage}px`;
    blase.textContent = text;
    // Die Blase steht mittig über dem Strich, so weit verschoben, dass sie die Fläche nicht verlässt.
    const halb = (blase.offsetWidth || 0) / 2;
    blase.style.left = `${halb * 2 >= r.width ? r.width / 2 : Math.max(halb, Math.min(r.width - halb, lage))}px`;
    flaeche.classList.add("mit-strich");
    if (eigen) {
      flaeche.setAttribute("aria-valuenow", String(stelle + 1));
      flaeche.setAttribute("aria-valuetext", mitBindestrich(text));
    }
  };
  const verbergen = () => {
    if (stelle >= 0) ziele[stelle][0].classList.remove("gewaehlt");
    stelle = -1;
    flaeche.classList.remove("mit-strich");
  };

  flaeche.addEventListener("pointermove", (ereignis) => {
    if (ereignis.pointerType === "mouse" || ereignis.pointerType === "pen") zeigen(ereignis.clientX);
    else if (finger && finger.kennung === ereignis.pointerId) {
      if (Math.abs(ereignis.clientX - finger.x) > ZIEHEN_PX) finger.gezogen = true;
      zeigen(ereignis.clientX);
    }
  });
  flaeche.addEventListener("pointerleave", (ereignis) => {
    if (ereignis.pointerType === "mouse" || ereignis.pointerType === "pen") verbergen();
  });
  // Der Finger hält die Fläche fest; `touch-action: pan-y` lässt nur das senkrechte Rollen der Seite zu.
  flaeche.addEventListener("pointerdown", (ereignis) => {
    finger = null;
    if (ereignis.pointerType === "mouse") return;
    finger = { kennung: ereignis.pointerId, x: ereignis.clientX, gezogen: false };
    if (flaeche.setPointerCapture) flaeche.setPointerCapture(ereignis.pointerId);
    zeigen(ereignis.clientX);
  });
  const loslassen = (ereignis) => {
    if (ereignis.pointerType === "mouse") return;
    verbergen();
    if (finger && !finger.gezogen) finger = null;
  };
  flaeche.addEventListener("pointerup", loslassen);
  flaeche.addEventListener("pointercancel", loslassen);
  // Wer gezogen hat, wollte ablesen; der Klick danach öffnet nicht das Fenster der Kachel.
  flaeche.addEventListener("click", (ereignis) => {
    if (!finger || !finger.gezogen) return;
    finger = null;
    ereignis.stopPropagation();
    if (ereignis.preventDefault) ereignis.preventDefault();
  });

  const fokus = taste || flaeche;
  fokus.addEventListener("blur", verbergen);
  if (!tasten) return;
  fokus.addEventListener("keydown", (ereignis) => {
    if (ereignis.key === "Escape" && stelle >= 0) {
      // Escape schließt hier nur den Strich, nicht das Fenster darum.
      ereignis.stopPropagation();
      verbergen();
      return;
    }
    const letzte = ziele.length - 1;
    const ziel = {
      ArrowLeft: stelle < 0 ? letzte : stelle - 1,
      ArrowRight: stelle + 1,
      Home: 0,
      End: letzte,
    }[ereignis.key];
    if (ziel === undefined) return;
    ereignis.preventDefault();
    const i = Math.max(0, Math.min(letzte, ziel));
    const r = ziele[i][0].getBoundingClientRect();
    zeigen(r.left + r.width / 2, i);
  });
}
