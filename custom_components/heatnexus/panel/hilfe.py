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
        "Auf diesen Brennstoff ist der Kessel eingestellt:\n"
        "\n"
        "• Hackgut normal — Wassergehalt 15 bis 30 %, Aschegehalt bis 1,5 %\n"
        "• Hackgut feucht — über 30 %, höchstens 35 % Wassergehalt\n"
        "• Hackgut normal schlackend — 15 bis 30 % Wasser, Aschegehalt über 1,5 bis etwa 3 %\n"
        "• Hackgut feucht schlackend — über 30 % Wasser, Aschegehalt über 1,5 bis etwa 3 %\n"
        "\n"
        "„Schlackend“ ist richtig, wenn feste Klumpen in der Asche liegen. Bei unter 25 % "
        "Wassergehalt rät der Hersteller von „feucht“ ab. Prüfe nach einem Wechsel die Asche:"
        " Viele Holzkohlereste sprechen für eine Einstellung ohne „schlackend“.\n"
        "\n"
        "Die Umstellung wirkt erst, nachdem der Kessel am Hauptschalter aus- und wieder "
        "eingeschaltet wurde.",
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
        "Hält den Kessel für die Abgasmessung auf einer festen Leistung. Welcher Wert gilt, "
        "sagt der Kaminkehrer; HeatNexus fragt ihn vor dem Start ab.\n"
        "\n"
        "Nach der eingestellten Laufzeit läuft der Kessel von selbst wieder normal. Die "
        "Restzeit steht unter „Kaminkehrer“. Du kannst die Funktion auch vorher ausschalten.",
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
        "Startet Kessel und Rührwerk, damit sich das Rührwerk beim Befüllen dreht.\n"
        "\n"
        "Ohne drehendes Rührwerk darf der Lagerraum nur bis etwa einen Meter Schütthöhe "
        "befüllt werden. Darüber kann es Schaden nehmen, und dafür besteht keine Garantie. "
        "Erst weiter einblasen, wenn hier „freigegeben“ steht.\n"
        "\n"
        "Bei pneumatischer Zuführung muss dafür zuerst der Vorratsbehälter leer sein.",
    ),
    (
        r"durchgef(ü|ue)hrt|reinigung best|erledigt|aschetonnen",
        "Meldet der Anlage, dass die Arbeit erledigt ist, und setzt die zugehörige Reinigungsaufforderung zurück.\n\nVor Reinigungsarbeiten den Kessel ausschalten, das Ende des Ausbrands abwarten und ihn auskühlen lassen. An der PuroWIN gibt es dafür den Serviceausbrand. Nur bestätigen, wenn wirklich gereinigt wurde — sonst meldet sich die Anlage beim nächsten Mal zu spät.",
    ),
    (
        r"einmalladung|ww[- ]ladung|ww-ladefreigabe",
        "Lädt den Warmwasserspeicher einmalig auf, auch während einer Sperrzeit des Warmwasserprogramms.\n\nDie Anlage startet erst, wenn die Warmwassertemperatur um die Einschalthysterese unter dem eingestellten Wert liegt. Die Hysterese ist unter „Freigabe ab Abweichung“ einstellbar, ab Werk 5 K. Die eingestellte Temperatur ist der Ausschaltpunkt.",
        ("2/16", "5/51"),
    ),
    (
        r"betriebswahl",
        "Wie der Heizkreis gefahren wird:\n\n• Standby — Heizung aus, nur Frostschutz\n• Programm 1 bis 3 — Betrieb nach dem jeweiligen Zeitprogramm\n• Heizbetrieb — dauerhaft auf dem Sollwert Heizbetrieb\n• Absenkbetrieb — dauerhaft auf dem Absenk-Sollwert\n• Handbetrieb — Regelung von Hand. Achte bei Fußbodenheizung selbst auf die Vorlauftemperatur\n\nAm Kessel bedeutet die Betriebswahl etwas anderes: dort schaltet sie zwischen Aus, Ein und den Sonderbetriebsarten um.",
        ("3/50",),
    ),
    (
        r"^brenner sperren$",
        "Solange die Sperre gesetzt ist, startet der Brenner nicht. Der Kessel liefert dann weder Heizwärme noch Warmwasser, auch nicht bei Frost.\n\nBei Frostgefahr die Sperre aufheben und den Kessel über die Betriebswahl der Heizkreise steuern.",
        ("39/90",),
    ),
    (
        r"^kessel$",
        "Schaltet den Kessel ein oder aus. Ausgeschaltet versorgt er weder Heizkreise noch Warmwasser. Auch sein Frostschutz und der tägliche Blockierschutz der Reinigung sind dann nicht aktiv; bei Frost kann die Anlage Schaden nehmen.\n\nSoll nur die Heizung aus sein, die Betriebswahl der Heizkreise auf Standby stellen und den Kessel eingeschaltet lassen.",
    ),
    (
        r"^kesseltemperatur$",
        "Am Gas- und Ölkessel und am Puffermodul die Temperatur des Kessels. Am Pumpen- oder "
        "Relaismodul die Temperatur an dessen Fühler; wo er sitzt, hängt von der Verdrahtung ab.\n"
        "\n"
        "Bei einer externen Wärmeanforderung fordert dieses Modul Wärme an, bis dieser Wert die "
        "Solltemperatur erreicht. Die Aufgabe des Moduls steht auf der Serviceebene in Gruppe"
        " 29.",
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
        "Verbleibende Betriebsstunden bis zur nächsten Arbeit. Läuft der Wert ab, fordert die Anlage sie an; bestätigt wird sie mit „Erledigt“ an der Kachel oder mit der Taste im Reiter Steuerung.",
    ),
    (
        r"restlaufzeit",
        "Wie lange die aktuelle Freigabe noch gilt. Danach stellt die Anlage von selbst zurück.",
    ),
    (
        r"behaglichkeit",
        "Plus heizt den Heizkreis dauerhaft wärmer, Minus kälter. Heizbetrieb, Absenkbetrieb und Zeitprogramme verschieben sich um denselben Betrag, höchstens um 3 K. Die eingestellten Solltemperaturen bleiben stehen. Der Wert gilt, bis du ihn zurückstellst.",
    ),
    (
        r"^(eco/comfort )?(temperatur|dauer)$",
        "Ändert die Raumtemperatur für eine begrenzte Zeit, zum Beispiel beim Lüften. Danach "
        "gilt wieder die Betriebswahl, die Zeitprogramme bleiben unverändert. Möglich sind "
        "bis zu 400 Minuten und 6 bis 30 °C. An der Anlage heißt das „Eco / Comfort“.",
        ("3/4", "2/10"),
    ),
    (
        r"zeitprogramm|^programm [0-9]",
        "Wochenprogramm von Montag bis Sonntag. Tage lassen sich einzeln verwenden oder zu Blöcken zusammenfassen; je Tag oder Block sind bis zu sechs Schaltzeiten mit je einem Temperaturwert möglich.",
    ),
    (
        r"au(ß|ss)entemperatur",
        "Grundlage der Heizkurve: Die Anlage errechnet daraus die Vorlauftemperatur. Welcher Sensor hier gilt, lässt sich unter „Einstellungen → Oberfläche“ festlegen.",
        ("0/0",),
    ),
)

# Erklärungen für ganze Karten der Oberfläche.
HILFE_KARTEN = {
    "Anordnung": (
        "Mit „Anordnung“ im Werkzeugmenü oben rechts ordnest du die Karten des Reiters. Am "
        "Griff verschiebst du sie, änderst die Breite oder blendest sie aus. Die Zahl der Spalten wählst du in der Leiste. „+ Wert“ und"
        " „+ Taste“ fügen weitere Einträge hinzu. Die Anordnung gilt nur für dich. „Standard "
        "wiederherstellen“ setzt sie zurück."
    ),
    "Darstellung": (
        "Unter „Darstellung“ im Werkzeugmenü oben rechts wählst du Farbsatz, Helligkeit, "
        "Kopfzeile und Seitenleiste. Auch Schaubild, Plaketten und Zeitprogramme stellst du "
        "dort ein. Die Wahl gilt für alle Reiter und nur für dich. Das Schaubild im Dashboard"
        " übernimmt deine Einstellungen zum Schaubild."
    ),
    "Anlagenübersicht": (
        "Der hydraulische Aufbau, gezeichnet aus dem, was die Anlage meldet. "
        "Rot ist der Vorlauf, blau der Rücklauf; eine Pumpe dreht sich, "
        "solange sie läuft. Nach Wahl in „Darstellung“ stehen oben die "
        "Plaketten für Meldungen, Sonderbetrieb und Verbindung."
    ),
    "Systemstatus": (
        "Hier stehen die wichtigsten Werte der ganzen Anlage. Was das Schaubild zeigt, steht "
        "hier nur, wenn es ausgeblendet ist. Pflege und Vorrat stehen in „Im Blick“. Unter "
        "„Anordnung“ fügt „+ Wert“ weitere Werte hinzu. Die Plaketten oben melden Störungen, "
        "Sonderbetrieb und Verbindung."
    ),
    "Heizkreise": (
        "Je Kreis die gemessene Raumtemperatur, ohne Raumfühler die "
        "Vorlauftemperatur, dazu die aktuelle Betriebsart und der Sollwert. "
        "Mit − und + verstellst du den Sollwert. Der neue Wert gilt 3 Stunden, "
        "danach gilt wieder das Zeitprogramm. Unter „Anordnung“ fügt "
        "„+ Wert“ weitere Werte hinzu."
    ),
    "Warmwasser": (
        "Die eingestellte Warmwassertemperatur ist der Ausschaltpunkt. Geladen "
        "wird, sobald die Temperatur um die Einschalthysterese darunter fällt; "
        "ab Werk sind das 5 K. „Jetzt laden“ startet eine Ladung, „Laden beenden“ "
        "bricht sie ab."
    ),
    "Automatik": (
        "Die Automatik heizt weniger, wenn Sonne oder mildes Wetter das Haus warm halten. Der"
        " Modus legt fest, wie weit sie eingreift:\n"
        "\n"
        "• Aus — die Automatik greift nicht ein\n"
        "• Beobachten — sie schreibt nichts und zeigt im Protokoll, was sie getan hätte\n"
        "• Manuell mit Empfehlung — Eingriffe, die weniger heizen, schlägt sie vor; du "
        "übernimmst oder verwirfst sie\n"
        "• Automatisch — sie greift selbst ein\n"
        "\n"
        "Eine Bedienung von Hand pausiert die Automatik bis 05:00 Uhr. Unter 16 °C im Raum "
        "nimmt sie ihre Eingriffe sofort zurück."
    ),
    "Lagerraum befüllen": (
        "Erst anfordern, dann warten, bis „freigegeben“ angezeigt wird. Vorher darf "
        "nur bis etwa einen Meter Schütthöhe befüllt werden, sonst kann das "
        "Rührwerk Schaden nehmen."
    ),
    "Meldungen": (
        "Hier stehen Meldungen im Klartext. Ein Tipp darauf zeigt die Abhilfe. Eine neue "
        "Meldung setzt du in der Liste zurück, am InfoWIN Touch schließt sie sich auch am "
        "Bediengerät. Störungen am Kessel setzt du am Bediengerät zurück, mit „Störungen am "
        "Kessel zurücksetzen erlauben“ auch hier."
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
    # Ein Feld der Warmwasserkarte; nicht in HILFE, weil „Betriebswahl“ dort den Heizkreis erklärt.
    "Betriebswahl Warmwasser": (
        "• Automatik — Warmwasser nach dem Zeitprogramm\n"
        "• Standby — Warmwasser aus, nur Frostschutz\n\n"
        "„Warmwasser laden“ geht auch in Standby."
    ),
    "Schnellzugriff": (
        "Die Bedienungen, die im Alltag am häufigsten gebraucht werden. Ohne eigene Wahl "
        "stehen hier die Tasten, die keine andere Karte zeigt. Unter „Anordnung“ "
        "wählst du mit „+ Taste“ selbst aus."
    ),
    "Im Blick": (
        "Ausgewählte Kennwerte aus Auswertung und Wartung. Ohne eigene Wahl "
        "stehen hier der Vorrat, die Pflege mit Restlaufzeit, jeder Kennwert mit "
        "Hinweis und die Grenzwerte der Wärmepumpe. Weitere fügst du unter "
        "„Anordnung“ mit „+ Wert“ hinzu oder im Fenster eines Kennwerts mit "
        "„In Übersicht zeigen“."
    ),
    "Kessel": (
        "Die Eingriffe am Kessel. Die Bestätigungstasten setzen Wartungszähler "
        "zurück – drücke sie erst, wenn die Arbeit erledigt ist."
    ),
    "Wartung": (
        "Pflege, Brennstoff und Zählerstände. Erreicht eine Restlaufzeit "
        "null, fordert die Anlage die Arbeit an."
    ),
    "Pflege": (
        "Wann Reinigung, Wartung und Entleerung fällig sind. Der farbige "
        "Teil des Balkens zeigt, wie viel Zeit noch bleibt. Ein "
        "Tipp auf eine Kachel zeigt die erledigten Tage; dort lässt sich ein "
        "Datum nachtragen.\n\n„Läuft von selbst“ nennt, was der Kessel "
        "ohne Zutun erledigt."
    ),
    "Restlaufzeiten": (
        "Verbleibende Betriebsstunden bis Ascheentleerung, Hauptreinigung und "
        "Wartung. Erledigt wird die Arbeit am Kessel, bestätigt mit „Erledigt“ "
        "an der Kachel oder im Reiter Steuerung."
    ),
    "Brennstoff": (
        "Der Vorrat im Lager mit seinen Lieferungen. Dazu steht hier, was "
        "gerade verheizt wird und wie voll der Vorratsbehälter am Kessel ist. "
        "Der Vorrat stimmt, wenn jede Lieferung eingetragen ist.\n\n"
        "Den Befüllgrad Lagerraum rechnet die Steuerung selbst, ab dem "
        "letzten Warnlevel Lagerraum. Er steht im Fenster der Kachel, sobald "
        "ein Vorrat bekannt ist."
    ),
    "Zählerstände": (
        "Werte, die nur steigen. Home Assistant führt daraus eine "
        "Langzeitstatistik. Wie viel heute und in diesem Monat dazukam, zeigt "
        "das Dashboard „Heizung“ in der Ansicht „Statistik“. Einen verlorenen "
        "Stand trägst du in den Einstellungen unter „Sondereinstellungen“ nach."
    ),
    "Menüansicht": (
        "Hier siehst du die Menüs eines Geräts wie am Bediengerät. Service- und Werksebene "
        "sehen nur Administratoren. „Neu lesen“ holt die Werte sofort von der Anlage. Mit "
        "„Aufnehmen“ wird ein Wert zur Entität. Die Sitzung endet 15 Minuten nach dem "
        "Verlassen, spätestens nach 60 Minuten. „Verlängern“ setzt die Zeit neu."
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


# Wörter, die jemand eintippt, der den Fachbegriff nicht kennt; der Reiter „Hilfe“ sucht auch darin.
SUCHWOERTER: tuple[tuple[str, str], ...] = (
    (
        r"eco/comfort",
        "wärmer, kälter, zu warm, zu kalt, heiß, Raum, Heizkörper, Fußbodenheizung, Party, Besuch, länger warm, früher kalt",
    ),
    (
        r"^heizkreise$|behaglichkeit",
        "wärmer, kälter, zu warm, zu kalt, heiß, Raum, Heizkörper, Fußbodenheizung",
    ),
    (
        r"^betriebswahl( heizkreis)?$",
        "Urlaub, Ferien, verreist, Sommer, Nacht, ausschalten, wärmer, kälter",
    ),
    (
        r"^automatik$",
        "sparen, Sonne, Solar, Sommer, Frühling",
    ),
    (
        r"^zeitprogramm|^programm \d",
        "Uhrzeit, Schaltzeiten, Nacht, Wochenende, früher, später",
    ),
    (
        r"^warmwasser$|^ww\b",
        "duschen, Dusche, baden, Boiler, Speicher, heißes Wasser",
    ),
    (
        r"^brennstoff$|befüllgrad|warnlevel|vorratsbehälter",
        "Pellets, Hackgut, Holz, nachfüllen, bestellen, Lieferung, leer, Verbrauch, Kosten",
    ),
    (
        r"^wartung$|^pflege$|^restlaufzeiten$|laufzeit bis|(durchgeführt|erledigt)$",
        "putzen, reinigen, sauber, Asche, entleeren, Service",
    ),
    (
        r"kaminkehrer",
        "Schornsteinfeger, Rauchfangkehrer, Abgasmessung",
    ),
    (
        r"^meldungen$",
        "Fehler, Störung, Alarm, Code, quittieren",
    ),
    (
        r"^kessel$",
        "ausschalten, einschalten",
    ),
    (
        r"^betriebsphase$",
        "Brenner, Flamme, Zündung, startet",
    ),
    (
        r"^silentmode$",
        "laut, leise, Geräusch, Lärm",
    ),
    (
        r"^zählerstände$",
        "Verbrauch, Energie, Statistik, Zählerstand, nachtragen, rückgängig, Sondereinstellungen",
    ),
    (
        r"^verlauf \(",
        "Diagramm, Grafik, Kurve",
    ),
    (
        r"^darstellung$",
        "Farbe, dunkel, hell, Schrift",
    ),
    (
        r"^anordnung$",
        "Karte, verschieben, sortieren, ausblenden",
    ),
    (
        r"^menüansicht$",
        "Einstellung, Parameter, Service",
    ),
)


def suchwoerter(name: str) -> str:
    """Alltagswörter zu einer Erklärung; ohne passenden Eintrag leer."""
    return next((w for m, w in SUCHWOERTER if re.search(m, name, re.IGNORECASE)), "")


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
    """Wie im Panel: Je Speicher eine Kachel, dazu die Werte, die das Schaubild nicht zeigt."""
    steuerung = nutzdaten.get("steuerung") or {}
    speicher = (steuerung.get("warmwasser"), *(steuerung.get("warmwasser_weitere") or ()))
    if any(s and (s.get("ist") or s.get("taste")) for s in speicher):
        return True
    im_bild = {wert["entity"] for wert in nutzdaten.get("schema_werte") or ()}
    if not nutzdaten.get("schema_svg"):
        im_bild = set()
    return any(zeile["entity"] not in im_bild for zeile in nutzdaten.get("warmwasser") or ())


def _warmwasser_betriebswahl(nutzdaten: dict[str, Any]) -> bool:
    """Ob eine der Warmwasserkarten im Reiter „Steuerung“ eine eigene Betriebswahl führt."""
    steuerung = nutzdaten.get("steuerung") or {}
    karten = (steuerung.get("warmwasser"), *(steuerung.get("warmwasser_weitere") or ()))
    return any(karte and karte.get("betriebswahl") for karte in karten)


# Welche Karte an welchem Feld der Nutzdaten hängt: Pfad mit Punkten oder eine Prüfung wie im
# Panel. Karten ohne Eintrag gibt es an jeder Anlage. Die Titel sind die Schlüssel von HILFE_KARTEN.
KARTE_BEDINGUNG: dict[str, Any] = {
    "Heizkreise": "heizkreise",
    "Warmwasser": _warmwasserkarte,
    "Kessel": "steuerung.kessel",
    "Lagerraum befüllen": "steuerung.lagerraum",
    "Betriebswahl Puffer": "steuerung.puffer",
    "Betriebswahl Warmwasser": _warmwasser_betriebswahl,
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
