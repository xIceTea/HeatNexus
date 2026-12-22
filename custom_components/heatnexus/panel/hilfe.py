"""Die Erklärungen hinter dem Fragezeichen.

Was ein Wert bedeutet und was eine Bedienung auslöst, steht in den Anleitungen
der Anlage – nur hat die beim Heizen niemand zur Hand. Die Texte hier sind
eigene, knappe Zusammenfassungen dessen, was dort erklärt wird; übernommen
wird kein Wortlaut.

Sie stehen bewusst in einer eigenen Datei: Es ist der Teil, der am häufigsten
wächst, und er hat mit der Aufbereitung der Daten nichts zu tun.
"""

from __future__ import annotations

import re
from typing import Any

from ..helpers import enum_texte, mustername

# ---------------------------------------------------------------------------
# Erklärungen („?")
#
# Was ein Wert bedeutet und was eine Bedienung auslöst, steht in den
# Anleitungen der Anlage – nur hat die beim Heizen niemand zur Hand. Die Texte
# hier sind eigene, knappe Zusammenfassungen dessen, was dort erklärt wird;
# übernommen wird kein Wortlaut.
# ---------------------------------------------------------------------------
HILFE: tuple[tuple[str, str] | tuple[str, str, tuple[str, ...]], ...] = (
    (
        r"gew(ä|ae)hlter brennstoff|^brennstoff$",
        "Womit der Kessel rechnet. Die Anlage kennt vier Einstellungen:\n\n• Hackgut normal — Wassergehalt 15 bis 30 %, Aschegehalt bis 1,5 %\n• Hackgut feucht — über 30 %, höchstens 35 % Wassergehalt\n• Hackgut normal schlackend — 15 bis 30 % Wasser, Aschegehalt über 1,5 bis etwa 3 %\n• Hackgut feucht schlackend — über 30 % Wasser, Aschegehalt über 1,5 bis etwa 3 %\n\n„Schlackend“ erkennt man an festen Klumpen in der Asche; die Anlage verlängert dann die Entaschungsintervalle. Bei unter 25 % Wassergehalt rät der Hersteller von „feucht“ ab. Nach einem Brennstoffwechsel lohnt ein Blick in die Asche: zu viele Holzkohlereste sprechen wieder für „normal“ oder „feucht“.\n\nDie Umstellung wirkt erst, nachdem der Kessel am Hauptschalter aus- und wieder eingeschaltet wurde.",
    ),
    (
        r"^silentmode$",
        "Macht die Wärmepumpe im Zeitfenster des Zeitprogramms Silentmode leiser, etwa in der Nacht.\n\n• Aus — kein Silentmode\n• Mode 1 — Lüfter und Verdichter werden mit dem Silentmode Faktor begrenzt; die Wärmepumpe liefert weniger Leistung und ist leiser. 100 % ist volle Leistung, 50 % halbe; je kleiner, desto leiser\n• Mode 2 — die Wärmepumpe ist im Zeitfenster gesperrt\n\nAußerhalb des Zeitfensters läuft die Wärmepumpe normal.",
    ),
    (
        r"serviceausbrand",
        "Brennt den Kessel gezielt aus, bis weder Glut noch unverbrannter Brennstoff im Brenner liegt — danach ist er zur Reinigung bereit. Vor Reinigungs-, Wartungs- und Servicearbeiten schaltet man den Kessel so ab. Der Vorgang dauert und lässt sich nicht abbrechen.",
    ),
    (
        r"kaminkehrer",
        "Fährt den Kessel auf eine feste Leistung und hält sie, damit die Abgasmessung unter gleichbleibenden Bedingungen läuft. Ohne diese Funktion moduliert der Kessel während der Messung, und das Ergebnis taugt nichts.\n\nDie Leistung wird vor dem Start abgefragt; welcher Wert gilt, sagt der Kaminkehrer. Wie lange die Funktion noch läuft, steht unter „Kaminkehrer“ — null heißt, sie läuft nicht.\n\nNach der eingestellten Kaminkehrer-Laufzeit kehrt der Kessel von selbst in den normalen Betrieb zurück; wer früher aufhören will, schaltet den Kaminkehrerbetrieb wieder aus.",
    ),
    (
        r"bef(ü|ue)llgrad lagerraum",
        "Die Steuerung errechnet den Wert aus dem Verbrauch. Er kann um etwa 15 % vom tatsächlichen Füllstand abweichen. Wird nach einer Lieferung der „Warnlevel Lagerraum“ eingestellt, beginnt er wieder bei 100 %.",
    ),
    (
        r"bef(ü|ue)llgrad",
        "Die Steuerung errechnet den Wert aus dem Verbrauch. Er kann um etwa 15 % vom tatsächlichen Füllstand abweichen.",
    ),
    (
        r"warnlevel lagerraum",
        "Die Pelletsmenge, die nach dem Befüllen im Lagerraum liegt. Ist sie verbraucht, meldet die Anlage „Lagerraum wird leer“.\n\nWird der Wert nach einer Lieferung eingestellt, beginnt der Befüllgrad des Lagerraums wieder bei 100 %.",
    ),
    (
        r"lagerraum|bef(ü|ue)llung anfordern",
        "Nimmt Kessel und Rührwerk in Betrieb, damit sich das Rührwerk beim Befüllen dreht.\n\nOhne drehendes Rührwerk darf der Lagerraum nur bis etwa einen Meter Schütthöhe befüllt werden — darüber kann das Rührwerk Schaden nehmen, und dafür besteht keine Garantie. Erst wenn hier „freigegeben“ steht, darf weiter eingeblasen werden.\n\nBei pneumatischer Zuführung wird erst freigegeben, wenn der Vorratsbehälter leer ist; er muss also zuerst leergefahren werden.",
    ),
    (
        r"durchgef(ü|ue)hrt|reinigung best|erledigt|aschetonnen",
        "Meldet der Anlage, dass die Arbeit erledigt ist, und setzt die zugehörige Reinigungsaufforderung zurück.\n\nVor Reinigungsarbeiten den Kessel über den Serviceausbrand ausschalten. Nur bestätigen, wenn wirklich gereinigt wurde — sonst meldet sich die Anlage beim nächsten Mal zu spät.",
    ),
    (
        r"einmalladung|ww[- ]ladung|ww-ladefreigabe",
        "Lädt den Warmwasserspeicher einmalig auf, auch während einer Sperrzeit des Warmwasserprogramms.\n\nDie Anlage startet erst, wenn die Warmwassertemperatur um die Einschalthysterese unter dem eingestellten Wert liegt. Die Hysterese ist unter „Freigabe ab Abweichung“ einstellbar, ab Werk 5 K. Die eingestellte Temperatur ist der Ausschaltpunkt.",
        ("2/16", "5/51"),
    ),
    (
        r"betriebswahl",
        "Wie der Heizkreis gefahren wird:\n\n• Standby — Heizung aus, nur Frostschutz\n• Programm 1 bis 3 — Betrieb nach dem jeweiligen Zeitprogramm\n• Heizbetrieb — dauerhaft auf dem Sollwert Heizbetrieb\n• Absenkbetrieb — dauerhaft auf dem Absenk-Sollwert\n• Handbetrieb — Regelung von Hand\n\nAm Kessel bedeutet die Betriebswahl etwas anderes: dort schaltet sie zwischen Aus, Ein und den Sonderbetriebsarten um.",
        ("3/50",),
    ),
    (
        r"^kessel$",
        "Schaltet den Kessel ein oder aus. Ausgeschaltet versorgt er weder Heizkreise noch Warmwasser. Auch sein Frostschutz und der tägliche Blockierschutz der Reinigung sind dann nicht aktiv; bei Frost kann die Anlage Schaden nehmen.\n\nSoll nur die Heizung aus sein, die Betriebswahl der Heizkreise auf Standby stellen und den Kessel eingeschaltet lassen.",
    ),
    (
        r"^kesseltemperatur$",
        "Der eigene Fühlereingang des Pumpen-/Relaismoduls — nicht der Kessel selbst.\n\nDas Modul misst hier die Temperatur der Leitung, an der es sitzt, und regelt danach: Kommt an seinem Eingang eine externe Wärmeanforderung an, fordert es Wärme an, bis dieser Wert die eingestellte Solltemperatur erreicht.\n\nWas der Fühler physisch misst, legt die Verdrahtung fest; die Anlage kann es nicht melden. Welche Aufgabe das Modul hat — Pumpensteuerung, externe Wärmeanforderung oder Sammelstörmeldung — steht in den Datenpunkten der Gruppe 29 auf der Serviceebene.",
    ),
    (
        r"stellwert|^mischer$",
        "Wie weit der Mischer geöffnet ist. 0 % heißt: Es wird nur Rücklauf umgewälzt, der Kreis bekommt keine Wärme vom Kessel. 100 % heißt: voller Durchgang.\n\nDazwischen mischt das Ventil kühleren Rücklauf in den Vorlauf, bis die Vorlauftemperatur zur Heizkurve passt. Im Schaubild schwenkt der Zeiger im Ventil entsprechend, und das Stück Leitung darüber färbt sich von Blau nach Rot.",
        ("1/21", "58/49"),
    ),
    (
        r"vorratsbeh",
        "Der Zwischenbehälter am Kessel, nicht der Lagerraum. Meldet die Anlage „Brennstoff nachfüllen“, heizt sie weiter, bis der Rest verbraucht ist; bei „Vorratsbehälter leer“ sperrt sie den Brenner.",
    ),
    (
        r"betriebsphase|betriebszustand",
        "Was der Kessel gerade tut — von Standby über Vorspülen, Zündphase und Stabilisierung bis Modulation und Ausbrand.\n\nBei „Brenner gesperrt“ heizt der Kessel nicht, auch wenn Wärme gebraucht wird. Mögliche Gründe sind eine Alarm-Meldung, der Festbrennstoff- oder Pufferbetrieb, eine laufende Brennstoffzuführung oder die Einstellung „Brenner sperren“ in der Serviceebene. Meldungen der Anlage stehen im Reiter Übersicht.",
        ("2/1",),
    ),
    (
        r"laufzeit bis",
        "Verbleibende Betriebsstunden bis zur nächsten Arbeit. Läuft der Wert ab, fordert die Anlage sie an; bestätigt wird sie mit der zugehörigen Taste im Reiter Steuerung.",
    ),
    (
        r"restlaufzeit",
        "Wie lange die aktuelle Freigabe noch gilt. Danach stellt die Anlage von selbst zurück.",
    ),
    (
        r"behaglichkeit",
        "Verschiebt alle Raumtemperatur-Sollwerte dieses Heizkreises — Zeitprogramme, Heiz- und Absenkbetrieb — um denselben Betrag, ohne die Grundeinstellungen zu ändern. Bereich −3,0 bis +3,0 K.",
    ),
    (
        r"^(eco/comfort )?(temperatur|dauer)$",
        "Ein hier gesetzter Wert gilt befristet und stellt danach von selbst auf die Betriebswahl zurück; die Zeitprogramme bleiben unverändert. Die Anlage nennt das „Eco / Comfort“ — gedacht zum Absenken beim Lüften oder zum Aufheizen für ein paar Stunden. Dauer 0 bis 400 Minuten, Temperatur 6 bis 30\u202f°C.",
        ("3/4", "2/10"),
    ),
    (
        r"zeitprogramm|^programm [0-9]",
        "Wochenprogramm von Montag bis Sonntag. Tage lassen sich einzeln verwenden oder zu Blöcken zusammenfassen; je Tag oder Block sind bis zu sechs Schaltzeiten mit je einem Temperaturwert möglich.",
    ),
    (
        r"au(ß|ss)entemperatur",
        "Grundlage der Heizkurve: Die Anlage errechnet daraus die Vorlauftemperatur. Welcher Sensor hier gilt, lässt sich unter Konfigurieren → Allgemein festlegen.",
        ("0/0",),
    ),
)

# Erklärungen für ganze Karten der Oberfläche.
HILFE_KARTEN = {
    "Anordnung": (
        "Mit „Anordnung“ im Werkzeugmenü oben rechts ordnest du die Karten "
        "des Reiters. Karten lassen sich am Griff ziehen oder mit den Pfeilen "
        "verschieben. Am Griff stellst du auch ihre Breite ein oder blendest "
        "sie aus. In der Leiste wählst du die Zahl der Spalten. Reiter und "
        "Gruppen der Auswertung lassen sich ebenso ausblenden. Kacheln der "
        "Auswertung machst du mit der runden Taste an ihrer Ecke breiter. "
        "Unter „Im Blick“"
        " fügt „+ Kennwert“ weitere Kennwerte hinzu, im Schnellzugriff „+ Taste“ weitere"
        " Tasten. Die Anordnung gilt nur für dich. „Standard wiederherstellen“ im Menü der Leiste"
        " setzt einen Reiter zurück, im Fenster von „+ Kennwert“ und „+ Taste“ die Wahl der Anlage."
    ),
    "Darstellung": (
        "Im Werkzeugmenü oben rechts legt „Darstellung“ fest, wie HeatNexus "
        "aussieht. Dort wählst du Farbsatz, Helligkeit, Kopfzeile und "
        "Seitenleiste. Für das Schaubild wählst du „Bei wenig Platz“, Werte und "
        "Beschriftung. Unter „Übersicht“ legst du fest, wo die Plaketten "
        "stehen und wann die Plakette der Verbindung erscheint. Bei mehreren Anlagen wählst du dort auch, ob "
        "der Reiter „Alle“ sie getrennt oder zusammen zeigt. Bei den "
        "Zeitprogrammen wählst du Schaltzeiten, Karten und die Farben der "
        "Balken. Die Wahl gilt für alle Reiter und nur für dich. Die Karte "
        "„HeatNexus Anlagenschaubild“ im Dashboard übernimmt „Bei wenig Platz“, "
        "Werte und Beschriftung des Benutzers, der sie ansieht."
    ),
    "Anlagenübersicht": (
        "Der hydraulische Aufbau, gezeichnet aus dem, was die Anlage meldet. "
        "Rot ist der Vorlauf, blau der Rücklauf; eine Pumpe dreht sich, "
        "solange sie läuft. Nach Wahl in „Darstellung“ stehen oben die "
        "Plaketten für Meldungen, Sonderbetrieb und Verbindung."
    ),
    "Systemstatus": (
        "Die Werte, die den Zustand der ganzen Anlage beschreiben. Vorbild ist "
        "die Infoebene des Bediengeräts. Was das Schaubild zeigt, steht nur "
        "dort. Oben stehen die Plaketten für Meldungen, Sonderbetrieb und "
        "Verbindung, sofern „Darstellung“ nichts anderes festlegt. Sobald das "
        "Schaubild ausgeblendet ist, stehen alle Werte hier. Unter „Anordnung“ "
        "verschiebst du die Einträge mit den Pfeilen oder durch Ziehen."
    ),
    "Heizkreise": (
        "Je Kreis die gemessene Raumtemperatur, die aktuelle Betriebsart und "
        "der Sollwert. Ein am Thermostat gesetzter Wert gilt 3 Stunden und "
        "stellt danach von selbst zurück; die Zeitprogramme bleiben unberührt."
    ),
    "Warmwasser": (
        "Die eingestellte Warmwassertemperatur ist der Ausschaltpunkt. Geladen "
        "wird, sobald die Temperatur um die Einschalthysterese darunter fällt; "
        "ab Werk sind das 5 K."
    ),
    "Automatik": (
        "Die Automatik verschiebt, was die Anlage ohnehin tut. An einem sonnigen "
        "Tag senkt sie den Sollwert befristet ab; die Absenkung endet an der "
        "Steuerung von selbst. In der Übergangszeit schaltet sie den Heizkreis "
        "auf nur Warmwasser und bei kühlerem Wetter zurück. "
        "Jeder Raum zählt gegen sein eigenes Ziel; Thermostate liefern es selbst. "
        "Der Modus legt fest, wie weit sie eingreift:\n\n"
        "• Aus — die Automatik greift nicht ein\n"
        "• Beobachten — sie schreibt nichts und zeigt im Protokoll, was sie "
        "getan hätte\n"
        "• Manuell mit Empfehlung — Eingriffe, die weniger heizen, schlägt sie "
        "vor; du übernimmst oder verwirfst sie\n"
        "• Automatisch — sie greift selbst ein\n\n"
        "Eine Bedienung von Hand pausiert sie bis 05:00. Unter 16\u202f°C "
        "im Raum nimmt sie jeden eigenen Eingriff sofort zurück. Bei mehreren "
        "Heizkreisen wählst du oben den Kreis; die Wahl bleibt für deinen "
        "Benutzer gespeichert."
    ),
    "Lagerraum befüllen": (
        "Erst anfordern, dann warten, bis „freigegeben“ angezeigt wird. Vorher darf "
        "nur bis etwa einen Meter Schütthöhe befüllt werden, sonst kann das "
        "Rührwerk Schaden nehmen."
    ),
    "Meldungen": (
        "Meldungen der Anlage im Klartext. Eine neue Meldung setzt du in der "
        "Liste zurück; sie schließt sich dann auch am Bediengerät. Eine Störung "
        "am Kessel setzt du am Bediengerät zurück. Mit der Option „Störungen am "
        "Kessel zurücksetzen erlauben“ geht das auch hier. Erledigte Einträge "
        "lassen sich löschen."
    ),
    # Ein Feld der Pufferkarte; nicht in HILFE, weil die Kaskade `20/15` mit anderer Bedeutung führt.
    "Betriebswahl Puffer": (
        "Legt fest, wie das Puffermodul arbeitet. Die Auswahl zeigt nur die Betriebsarten, "
        "die zum Aufbau der Anlage passen.\n\n"
        "• Standby — das Puffermodul ist aus\n"
        "• Automatikbetrieb — die Regelung schaltet selbst zwischen Automatikkessel und "
        "Festbrennstoff- oder Pufferbetrieb um\n"
        "• Festbrennstoffbetrieb — die Wärme kommt vom Festbrennstoffkessel; der "
        "Automatikkessel stellt die Verbrennung ein und bleibt gesperrt\n"
        "• Pufferbetrieb — die Wärme kommt aus dem Puffer; der Automatikkessel bleibt gesperrt\n"
        "• Auto mit Zeitprogramm — nur hier gilt das Zeitprogramm des Puffers\n"
        "• Handbetrieb — Betrieb von Hand, etwa beim Service\n"
        "• Kaminkehrerfunktion — für die Abgasmessung des Kaminkehrers"
    ),
    "Schnellzugriff": (
        "Die Bedienungen, die im Alltag am häufigsten gebraucht werden. Ohne eigene Wahl "
        "stehen hier die Tasten, die keine andere Karte zeigt. Unter „Anordnung“ "
        "wählst du mit „+ Taste“ selbst aus."
    ),
    "Im Blick": (
        "Ausgewählte Kennwerte aus Auswertung und Wartung. Ohne eigene Wahl "
        "stehen hier der Vorrat, die nächste Pflege und jeder Kennwert mit "
        "Hinweis. Im Fenster eines Kennwerts legt „In Übersicht anzeigen“ "
        "fest, was hier steht."
    ),
    "Kessel": (
        "Die Eingriffe am Kessel. Die Bestätigungstasten setzen Wartungszähler "
        "zurück – bitte erst drücken, wenn die Arbeit erledigt ist."
    ),
    "Wartung": (
        "Pflege, Brennstoff und Zählerstände. Erreicht eine Restlaufzeit "
        "null, fordert die Anlage die Arbeit an."
    ),
    "Pflege": (
        "Wann Reinigung, Wartung und Entleerung fällig sind. Die Spur reicht "
        "vom erledigten Tag bis zur Fälligkeit, der Strich ist heute. Ein "
        "Tipp auf eine Kachel zeigt die erledigten Tage; dort lässt sich ein "
        "Datum nachtragen."
    ),
    "Restlaufzeiten": (
        "Verbleibende Betriebsstunden bis Ascheentleerung, Hauptreinigung und "
        "Wartung. Erledigt wird die Arbeit am Kessel, bestätigt im Reiter "
        "Steuerung."
    ),
    "Brennstoff": (
        "Der Vorrat im Lager mit seinen Lieferungen. Dazu steht hier, was "
        "gerade verheizt wird und wie voll der Vorratsbehälter am Kessel ist. "
        "Der Vorrat stimmt, wenn jede Lieferung eingetragen ist."
    ),
    "Zählerstände": (
        "Werte, die nur steigen. Home Assistant führt daraus eine "
        "Langzeitstatistik. Wie viel heute und in diesem Monat dazukam, zeigt "
        "das Dashboard „Heizung“ in der Ansicht „Statistik“."
    ),
    "Menüansicht": (
        "Die Menüansicht zeigt die Bedienebenen eines Geräts wie das "
        "Bediengerät. Eine Zeile je Gerät öffnet Info- und Betreiberebene, "
        "Service- und Werksebene sehen nur Administratoren. Du öffnest die "
        "Serviceebene auch direkt, indem du den Reiter „Wartung“ drei Sekunden "
        "gedrückt hältst. „Neu lesen“ holt die Werte des gezeigten Menüs sofort "
        "von der Anlage; danach ruht die Taste zehn Sekunden. Mit „Aufnehmen“ "
        "übernehmen Administratoren einzelne Werte als Entität in Home "
        "Assistant. Neben jedem Wert steht, wie viele Abfragen je Durchlauf er "
        "kostet. Die Sitzung endet 15 Minuten nach dem Verlassen der Ansicht "
        "und spätestens 60 Minuten nach dem Öffnen. „Verlängern“ setzt diese 60 "
        "Minuten neu."
    ),
    "Verlauf (24 Stunden)": (
        "Jede Linie lässt sich an- und abschalten. Vorausgewählt sind die "
        "Temperaturen der Anlage, die Außentemperatur und die Kesselleistung."
    ),
    "Verlauf (48 Stunden)": (
        "Jede Linie lässt sich an- und abschalten. Vorausgewählt sind die "
        "Temperaturen der Anlage, die Außentemperatur und die Kesselleistung."
    ),
}


def hilfe(name: str, adresse: str | None = None) -> str:
    """Erklärung zu einem Datenpunkt – leer, wenn es keine gibt.

    Ein Eintrag mit Adressen gilt nur dort; derselbe Name meint an einer anderen
    Funktion etwas anderes, etwa die Betriebswahl am Puffer oder am Kessel.
    """
    for muster, text, *grenze in HILFE:
        if grenze and adresse not in grenze[0]:
            continue
        if re.search(muster, name or "", re.IGNORECASE):
            return text
    return ""


# Adressen, deren Aufzählung nur die angebotenen Stufen nennt; jede Kürzung steht im Wörterbuch.
NUR_ANGEBOTENE = frozenset({"50/11"})
AUFZAEHLUNG = re.compile(r"^• (.+?) — ")


def hilfe_zu(eintrag: dict[str, Any], name: str | None = None) -> str:
    """Erklärung zu einer Entität, gesucht an ihrem deutschen Namen oder an `name`."""
    text = hilfe(name or mustername(eintrag), eintrag.get("adresse"))
    if eintrag.get("adresse") in NUR_ANGEBOTENE:
        text = nur_angebotene(text, eintrag)
    return text


def nur_angebotene(text: str, eintrag: dict[str, Any]) -> str:
    """Streicht die Punkte einer Aufzählung, deren Stufe die Entität nicht anbietet."""
    werte = eintrag.get("angeboten") or eintrag.get("optionen") or ()
    angeboten = {int(w) for w in werte if str(w).isdigit()}
    if not angeboten:
        return text
    stufen = enum_texte({"enum": eintrag["adresse"]})
    fehlen = {t.casefold() for w, t in stufen.items() if w not in angeboten}
    zeilen = text.split("\n")
    return "\n".join(
        z for z in zeilen if not ((m := AUFZAEHLUNG.match(z)) and m[1].casefold() in fehlen)
    )


def _warmwasserkarte(nutzdaten: dict[str, Any]) -> bool:
    """Wie im Panel: Die Karte entfällt, sobald das Schaubild jeden ihrer Werte zeigt."""
    im_bild = {wert["entity"] for wert in nutzdaten.get("schema_werte") or ()}
    if not nutzdaten.get("schema_svg"):
        im_bild = set()
    return any(zeile["entity"] not in im_bild for zeile in nutzdaten.get("warmwasser") or ())


# Welche Karte an welchem Feld der Nutzdaten hängt: Pfad mit Punkten oder eine Prüfung wie im
# Panel. Karten ohne Eintrag gibt es an jeder Anlage. Die Titel sind die Schlüssel von HILFE_KARTEN.
KARTE_BEDINGUNG: dict[str, Any] = {
    "Heizkreise": "heizkreise",
    "Warmwasser": _warmwasserkarte,
    "Kessel": "steuerung.kessel",
    "Lagerraum befüllen": "steuerung.lagerraum",
    "Betriebswahl Puffer": "steuerung.puffer",
    "Meldungen": "stoerungen",
    # Jede angebotene Taste lässt sich unter „+ Taste“ wählen, auch ohne Vorgabe.
    "Schnellzugriff": "schnellzugriff",
    "Wartung": "wartung.restlaufzeiten",
    "Restlaufzeiten": "wartung.restlaufzeiten",
    "Pflege": "wartung.restlaufzeiten",
    "Brennstoff": "wartung.brennstoff",
    "Zählerstände": "wartung.zaehler",
}


def karte_vorhanden(titel: str, nutzdaten: dict[str, Any]) -> bool:
    """Ob die Karte `titel` an dieser Anlage gebaut wird; siehe `KARTE_BEDINGUNG`."""
    pfad = KARTE_BEDINGUNG.get(titel)
    if pfad is None:
        return True
    if callable(pfad):
        return bool(pfad(nutzdaten))
    wert: Any = nutzdaten
    for schluessel in pfad.split("."):
        wert = wert.get(schluessel) if isinstance(wert, dict) else None
    return bool(wert)
