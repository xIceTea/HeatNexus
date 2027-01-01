/**
 * Gesamtzähler nachtragen: Endstand rechnen und prüfen wie der Server, bevor der Dienst `zaehler_nachtragen` läuft.
 *
 * Keine Abhängigkeit vom Panel; Fenster und Menüansicht nehmen die Texte und die Prüfung von hier.
 */

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

// Warum ein Gesamtzähler einen Wert abweist; dieselben Gründe nennt der Dienst `zaehler_nachtragen`.
export const ZAEHLER = {
  zaehler_nur_aufwaerts: t("Dieser Zähler läuft nur vorwärts. Der neue Wert {wert} muss über dem aktuellen Stand {stand} liegen."),
  zaehler_stand_unbekannt: t("Der aktuelle Stand dieses Zählers ist nicht bekannt. Ein neuer Wert lässt sich erst eintragen, wenn die Anlage den Stand meldet."),
  zaehler_zu_langsam: t("Die Steuerung antwortet gerade zu langsam, deshalb wurde nichts geschrieben. Bitte versuche es in einigen Minuten erneut."),
  zaehler_schreibgeschuetzt: t("Die Anlage meldet diesen Zähler als schreibgeschützt."),
  zaehler_schritt: t("Dieser Zähler läuft in Schritten von {schritt}. Der Wert {wert} passt nicht dazu."),
  zaehler_ueber_hoechstwert: t("Der Wert {wert} liegt über {max}. Weiter lässt sich dieser Zähler nicht erhöhen, sonst läuft er über."),
  nachtrag_passt_nicht: t("Der Zähler stand schon auf {wert} und steht jetzt auf {stand}. Dieser Nachtrag lässt sich nicht mehr rückgängig machen."),
  nachtrag_nicht_offen: t("Dieser Nachtrag lässt sich nicht mehr rückgängig machen."),
  nachtrag_nicht_bestaetigt: t("Die Anlage hat den alten Zählerstand noch nicht bestätigt. HeatNexus prüft weiter."),
  nachtrag_ungeklaert: t("Ein Nachtrag wird gerade rückgängig gemacht. Bis die Anlage das bestätigt, lässt sich der Zählerstand nicht ändern."),
  nachtrag_nicht_gesichert: t("Home Assistant konnte die Rücknahme nicht speichern. An die Anlage wurde nichts geschrieben."),
  keine_zahl: t("Der Wert ist keine Zahl."),
  zahl_mehrdeutig: t("Das Trennzeichen ist nicht eindeutig. Bitte lass das Tausendertrennzeichen weg, zum Beispiel {beispiel}."),
  zuschlag_positiv: t("Der Betrag muss über null liegen."),
};

// Anteil des gemeldeten Bereichs, bis zu dem der Dienst einen Nachtrag annimmt; `NACHTRAG_ANTEIL` am Server.
const ANTEIL = 0.9;
const ZAHL = /^[+-]?\d+(\.\d+)?$/;
export const stellen = (text) => (String(text).split(".")[1] || "").length;
// Nachkommastellen ohne Nullen am Ende: `1500.0` liegt im Schritt 1, `2.5` nicht.
const genau = (text) => stellen(String(text).replace(/(\.\d*?)0+$/, "$1"));

// Dreiergruppen mit gleichem Trennzeichen, danach höchstens ein anderes Zeichen mit Nachkommastellen.
const GRUPPEN = /^([+-]?)([1-9]\d{0,2}(?:([.,\s'’])\d{3})(?:\3\d{3})*)(?:([.,])(\d+))?$/;

/**
 * Eine getippte Zahl als Text mit Dezimalpunkt; `null`, wenn ein einzelnes Trennzeichen vor drei Ziffern beides heißen kann.
 * `dezimal` ist das Dezimalzeichen der Anzeige; das andere trennt nur bei Zählern ohne Nachkommastellen sicher Tausender.
 */
export function zahlLesen(eingabe, nachkomma, dezimal = ",") {
  const text = String(eingabe ?? "").trim();
  const [, zeichen, ganz, trenner, komma, rest] = GRUPPEN.exec(text) || [];
  if (!ganz || trenner === komma) return text.replace(",", ".");
  if (/[.,]/.test(trenner) && !komma && ganz.split(trenner).length === 2) {
    if (trenner === dezimal) return nachkomma ? text.replace(",", ".") : null;
    if (nachkomma) return null;
  }
  return `${zeichen}${ganz.split(trenner).join("")}${komma ? `.${rest}` : ""}`;
}

/**
 * Endstand `{ neu, text, stellen, schritt, grund }` aus Stand (Zustandstext) und Eingabe, `text` ist die gelesene Eingabe; `grund` ist ein Schlüssel aus `ZAEHLER` oder "leer".
 * Wie am Server zählt der Stand in Schritten seiner Nachkommastellen; ein Höchstwert gilt, solange der Stand im gemeldeten Bereich liegt.
 */
export function zaehlerPruefen({ stand, eingabe, modus, hoechst = null, beschreibbar = true, dezimal }) {
  const ist = ZAHL.test(String(stand ?? "").trim()) ? Number(stand) : null;
  const nachkomma = ist === null ? 0 : stellen(stand);
  const text = zahlLesen(eingabe, nachkomma, dezimal);
  const zahl = ZAHL.test(text) ? Number(text) : null;
  const imSchritt = zahl !== null && genau(text) <= nachkomma;
  let neu = null;
  if (imSchritt && ist !== null) neu = modus === "zuschlag" ? Number((ist + zahl).toFixed(nachkomma)) : zahl;
  const ergebnis = (grund) => ({ neu, text, stellen: nachkomma, schritt: 10 ** -nachkomma, grund });
  if (beschreibbar === false) return ergebnis("zaehler_schreibgeschuetzt");
  if (ist === null) return ergebnis("zaehler_stand_unbekannt");
  if (text === null) return ergebnis("zahl_mehrdeutig");
  if (!text) return ergebnis("leer");
  if (zahl === null) return ergebnis("keine_zahl");
  if (modus === "zuschlag" && zahl <= 0) return ergebnis("zuschlag_positiv");
  if (!imSchritt) return ergebnis("zaehler_schritt");
  if (neu <= ist) return ergebnis("zaehler_nur_aufwaerts");
  const oben = Number.isFinite(hoechst) ? hoechst : null;
  if (oben !== null && ist < oben / ANTEIL && neu > oben) return ergebnis("zaehler_ueber_hoechstwert");
  return ergebnis(null);
}
