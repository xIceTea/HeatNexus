"""Suchmuster und Tabellen der Oberfläche.

Hier steht, **woran** die Oberfläche einen Datenpunkt erkennt – nicht, was sie
daraus macht. Die Namen der Anlage sind nicht stabil genug für feste
Zeichenketten: Die kuratierte Tabelle nennt einen Wert anders als die
Geräte-Datenbank, und zwei Baureihen nennen ihn wieder anders. Deshalb Muster,
und deshalb an einer Stelle statt verstreut über die Aufbereitung.
"""

from __future__ import annotations

from ..dashboard.muster import ZEITPROGRAMM, namensmuster  # noqa: F401
from ..schema import ANALOG_SOLLWERT

# Aufbau einer Zeile: **Muster, Beschriftung, Symbol, kanonische Schlüssel.**
#
# Der Schlüssel steht hinten, weil er der Zusatz ist und nicht die Regel: Es
# gibt ihn längst nicht für jeden Datenpunkt (`kanonisch.KANONISCH`), und wo er
# fehlt, bleibt das Muster die einzige Auskunft. Wo er steht, gewinnt er – das
# ist der Weg zu den übrigen Sprachen der Anlage, denn die Adresse eines
# Datenpunkts ändert sich mit der Sprache nicht, sein Name schon.
Zeile = tuple[str, str, str, tuple[str, ...]]

# Der wichtigste Wert eines Anlagenteils, für die Liste links.
#
# Die Anlage selbst zeigt je Funktion **einen** Leitwert: am Kessel die
# Kesseltemperatur, am Heizkreis die Raumtemperatur, am Puffer die obere
# Temperatur. Ohne diese Trennung gewann bisher die Kesseltemperatur auch am
# Heizkreis – der meldet sie nämlich ebenfalls.
KENNWERT_HEIZKREIS: tuple[Zeile, ...] = (
    (r"raumtemperatur ist", "Raumtemperatur", "mdi:home-thermometer", ("room_temperature",)),
    (r"vorlauftemperatur ist", "Vorlauf", "mdi:radiator", ("flow_temperature",)),
)

KENNWERT_JE_FCT: dict[int, tuple[Zeile, ...]] = {
    14: KENNWERT_HEIZKREIS,  # UML/UMLZ
    1: KENNWERT_HEIZKREIS,  # Infinity PLUS
    16: (  # Puffer
        (r"puffer oben", "Puffer oben", "mdi:storage-tank", ("buffer_top",)),
        # „Temperatur ist" ohne Zusatz: Welche Adresse dahintersteht, hängt an
        # der Baureihe. Ohne Beleg kein Schlüssel.
        (r"^temperatur ist$", "Temperatur", "mdi:thermometer", ()),
    ),
    # Das Puffermodul mit Kesselumschaltung führt auch die Kesseltemperatur;
    # sie gehört in die Zeile des Kessels, nicht in die des Puffers.
    15: ((r"puffer oben", "Puffer oben", "mdi:storage-tank", ("buffer_top",)),),
    # Das Pumpen-/Relaismodul zeigt seine **Anforderung**, nicht seinen Fühler.
    # Dessen Kesseltemperatur (0/7) misst bei einer Fernwärmeübergabe den
    # Speicher auf der anderen Seite – in der Übersicht sagt sie nichts. Der
    # Sollwert erscheint erst über null; darunter liegt keine Anforderung an.
    20: (  # ZSP Pumpen-/Relaismodul
        (ANALOG_SOLLWERT, "Anforderung", "mdi:thermometer-alert", ("analog_setpoint",)),
    ),
    25: (  # PuroWIN Hackgutkessel
        (r"kesseltemperatur ist", "Kesseltemperatur", "mdi:fire", ("boiler_temperature",)),
    ),
    9: (  # BioWIN Pelletskessel – derselbe Leitwert, andere Baureihe
        (r"kesseltemperatur ist", "Kesseltemperatur", "mdi:fire", ("boiler_temperature",)),
    ),
}

# Rückfall für Funktionstypen ohne eigene Liste.
# Eine Wärmequelle meldet keinen Messwert, sondern ob sie gerade liefert.
KENNWERT_QUELLE: Zeile = (r"wärmelieferung", "Wärme", "mdi:heat-wave", ("heat_delivery",))

KENNWERT: tuple[Zeile, ...] = (
    (r"kesseltemperatur ist", "Kesseltemperatur", "mdi:fire", ("boiler_temperature",)),
    (r"puffer oben", "Puffer oben", "mdi:storage-tank", ("buffer_top",)),
    (r"warmwassertemperatur", "Warmwasser", "mdi:water-boiler", ("dhw_temperature",)),
    (r"raumtemperatur ist", "Raumtemperatur", "mdi:home-thermometer", ("room_temperature",)),
    (r"vorlauftemperatur ist", "Vorlauf", "mdi:radiator", ("flow_temperature",)),
    (r"^temperatur ist$", "Temperatur", "mdi:thermometer", ()),
    (r"r(ü|ue)cklauf temperatur", "Rücklauf", "mdi:pipe", ("return_temperature",)),
    # Zuletzt: Ein Solarmodul mit Pufferfühler zeigt weiter den Puffer.
    (
        r"^kollektortemperatur$",
        "Kollektor",
        "mdi:solar-power-variant",
        ("collector_temperature",),
    ),
)

# Warmwasser hat keine eigene Funktion: Die Datenpunkte hängen am Heizkreis.
# Die Wortgrenze ist nötig – ohne sie zählte auch die Abgas-Re*zirkulation* des
# Kessels als Warmwasserwert.
WARMWASSER = namensmuster(
    r"\bwarmwasser",
    r"\bww[- ]",
    r"\bzirkulation",
)
WARMWASSER_SCHLUESSEL = (
    "dhw_temperature",
    "dhw_temperature_target",
    "dhw_charge_pump",
    "dhw_circulation_pump",
    "dhw_circulation_mode",
    "dhw_circulation_temperature",
)

# Ob überhaupt Warmwasser bereitet wird, verraten diese beiden: eine gemessene
# Warmwassertemperatur (0/4) oder der ausdrücklich gemeldete Kreis (5/76).
#
# Die Parameter allein beweisen nichts: „WW-Überhöhung", „WW-Ladepumpe" und
# „WW-Ladung max. Ladevorrang" stehen auch an einem Heizkreis ohne
# Warmwasserspeicher in der Liste; eine Warmwasserkarte wäre dort falsch.
# Kuratiert heißt der Datenpunkt „Warmwasser Ist-Temperatur", aus der
# Menü-Erkennung „WW-Temperatur Aktueller Wert" – beide Schreibweisen zählen.
WARMWASSER_IST = namensmuster(
    r"\bww[- ]temperatur",
    r"\bwarmwasser[- ]?(ist|soll)?[- ]?temperatur",
)
WARMWASSER_KREIS = namensmuster(r"\bww-kreis\b")

# Eigene Leitwerte der Übersicht. Warmwasser und Zirkulation hängen als
# Datenpunkte am Heizkreis, liest man aber täglich – sie gehören in die Liste
# der Kennwerte. Beide Schreibweisen zählen, weil die kuratierte Tabelle anders
# benennt als die Geräte-Datenbank; der Sollwert darf nicht mitgehen, sonst
# stünde er statt des Messwerts da.
WARMWASSER_IST_KENNWERT = r"\bww[- ]temperatur aktueller|\bwarmwasser ist[- ]?temperatur"
ZIRKULATION_IST_KENNWERT = r"\bww-zirkulations?[- ]?(ist[- ])?temperatur(?!.*soll)"

# Verlauf: Was standardmäßig als Linie erscheint. Der Nutzer kann in der
# Ansicht jede Linie ab- und weitere dazuwählen; das hier ist nur der Start.
# Reichen die `VERLAUF_MAX` Plätze nicht, gilt je Anlagenteil diese Reihenfolge.
# Ohne Puffermitte: Der Verlauf gilt der ganzen Anlage.
VERLAUF = namensmuster(
    r"vorlauftemperatur ist",
    r"raumtemperatur ist",
    r"kesseltemperatur ist",
    r"puffer oben",
    r"puffer unten",
    r"abgastemperatur",
    r"brenn(er)?kammertemperatur",
    r"kesselleistung",
    r"r(ü|ue)cklauf temperatur",
    r"au(ß|ss)entemperatur",
)
# Gleiche Reihenfolge wie `VERLAUF`.
VERLAUF_SCHLUESSEL = (
    "flow_temperature",
    "room_temperature",
    "boiler_temperature",
    "buffer_top",
    "buffer_bottom",
    "flue_gas_temperature",
    "combustion_chamber_temperature",
    "boiler_power",
    "return_temperature",
    "outdoor_temperature",
)

# Wie viele Linien der Verlauf höchstens von allein anschaltet.
VERLAUF_MAX = 8

# Schnellzugriff: bedienbare Datenpunkte, Rückfrage aus `dashboard.muster.rueckfrage`, Tasten auf
# derselben Adresse trennt `kanonisch.GESCHWISTER`. Der Schlüssel ist die Art in der Kennung einer
# Taste („<teil-kennung>|<art>“) und bleibt fest, auch wenn sich die Beschriftung ändert.
SCHNELLZUGRIFF: dict[str, Zeile] = {
    "warmwasser_laden": (r"ww einmalladung", "Warmwasser laden", "mdi:water-boiler", ()),
    "reinigung": (
        r"^reinigung (durchgef|best(ä|ae)tigen)",
        "Reinigung erledigt",
        "mdi:broom",
        ("cleaning_done",),
    ),
    "hauptreinigung": (
        r"hauptreinigung durchgef(?!.*aschetonnen)",
        "Hauptreinigung erledigt",
        "mdi:vacuum",
        ("main_cleaning_done",),
    ),
    "serviceausbrand": (
        r"serviceausbrand",
        "Serviceausbrand",
        "mdi:fire-off",
        ("service_burnout",),
    ),
    "kaminkehrer": (
        r"kaminkehrer starten",
        "Kaminkehrer",
        "mdi:account-hard-hat",
        ("chimney_sweep",),
    ),
    "betriebswahl": (r"betriebswahl", "Betriebswahl", "mdi:tune", ("mode_selection",)),
    "brennstoff": (
        r"gew(ä|ae)hlter brennstoff",
        "Brennstoff wählen",
        "mdi:sack",
        ("fuel_selected",),
    ),
}

# Eingriffe, deren Rückfrage rot bestätigt wird: Sie setzen Zähler zurück oder legen den Kessel still.
ROTE_RUECKFRAGE = namensmuster(r"reinigung", r"wartung durchgef", r"serviceausbrand")

# Die Leistung, mit der die Kaminkehrerfunktion fährt. Sie wird vor dem
# Auslösen abgefragt, weil die Messung an genau diesem Wert hängt.
KAMINKEHRER = namensmuster(r"kaminkehrer starten")
KAMINKEHRER_BEENDEN = namensmuster(r"kaminkehrer beenden")
# Ob ein Eingriff läuft, steht in der Betriebsart des Kessels (`2/59`).
# Die Betriebswahl `9/75` ist ein Befehlsregister.
BETRIEBSART_KESSEL = "2/59"
KAMINKEHRER_LEISTUNG = namensmuster(r"kaminkehrer leistung")
KAMINKEHRER_LAUFZEIT = namensmuster(r"kaminkehrer laufzeit")

# Höchstzahl der Zeilen je Warmwasserkreis; mehr sprengt die Karte.
WARMWASSER_MAX = 6

# ---------------------------------------------------------------------------
# Reiter „Steuerung": die Anlage bedienen statt nur ablesen
# ---------------------------------------------------------------------------
# Betriebswahl eines Heizkreises bzw. des Kessels.
BETRIEBSWAHL = namensmuster(r"\bbetriebswahl\b")
# Die beiden Einsteller der befristeten Vorgabe. Die Erkennung benennt `3/4`
# und `2/10` in „Eco/Comfort …" um, die Herstellertabelle nennt sie nur
# „Temperatur" und „Dauer". Beide Schreibweisen gelten.
UEBERSTEUERUNG_TEMPERATUR = namensmuster(r"^(eco/comfort )?temperatur$")
UEBERSTEUERUNG_DAUER = namensmuster(r"^(eco/comfort )?dauer$")
# Der dauerhafte Zuschlag `3/58`: Er gilt für alle Sollwerte, bis man ihn zurückstellt.
BEHAGLICHKEIT = namensmuster(r"^behaglichkeit")
# Das Zirkulationsprogramm und der Datenpunkt, der darüber entscheidet, ob es
# überhaupt etwas tut: `5/6` „WW-Zirkulationspumpe" mit den Werten Aus, Mit
# Zeitsteuerung, Mit Temperatursteuerung, Mit Impulssteuerung, EIN. Welches
# der beiden Programme gilt, steht in `programme.py`.
ZIRKULATIONSPROGRAMM = namensmuster(r"zirkulations?programm")
# Programme ohne bekannte Adresse: das eigene Kürzel, nicht „WW-Zirkulationsprogramm“.
HEIZPROGRAMM = namensmuster(r"programm\s*\d")
WARMWASSERPROGRAMM = namensmuster(r"\bww[- ]programm")
ZIRKULATIONSPUMPE = namensmuster(r"zirkulationspumpe")
# Die Einmalladung: der einzige Warmwasser-Eingriff, den man täglich anfasst.
EINMALLADUNG = namensmuster(r"einmalladung")
# Die Anlage kennt zur Einmalladung zwei Einstellungen: auslösen und die
# Temperatur, auf die dabei geladen wird.
EINMALLADUNG_TEMPERATUR = namensmuster(r"einmalladung temperatur", r"ww-ladefreigabe temperatur")
WARMWASSER_SOLL = namensmuster(r"\bww[- ]temperatur sollwert", r"\bwarmwasser soll")
# Die ehrliche Rückmeldung der Einmalladung.
#
# Die Anlage trennt sauber zwischen dreierlei:
#   2/16 „Freigabe starten"  Nein/Ja – bleibt auf Ja, solange die Ladung
#                            läuft.
#   3/50 „Betriebswahl"      die dauerhafte Wahl (Standby, Programm 1–3,
#                            Heizbetrieb, Absenkbetrieb, WW-Betrieb …).
#   2/9  „Betriebsart"       was die Anlage **gerade tut**. Dort stehen die
#                            vorübergehenden Zustände: „WW-Ladung",
#                            „Warmwasser Einmalladung", „Eco / Comfort",
#                            „Urlaubsprogramm", „Frostschutz".
#
# Eine Einmalladung überstimmt die Betriebswahl also nur vorübergehend; wer
# die Betriebswahl neu setzt, stellt den Grundzustand wieder her und bricht
# damit ab. Angezeigt wird deshalb die Betriebsart; die Ladepumpe ist nur der
# Rückfall für Anlagen ohne Betriebsart und ohne Schalter `2/16`.
BETRIEBSART = namensmuster(r"^betriebsart$")
WARMWASSER_LADEPUMPE = namensmuster(r"\bww-ladepumpe")

# Wie weit die Warmwassertemperatur unter dem eingestellten Wert liegen muss,
# damit die Anlage eine Einmalladung überhaupt annimmt. Der eingestellte Wert
# ist der Ausschaltpunkt; darüber startet sie nicht. Die Anleitung nennt dafür
# den Serviceparameter „Hysterese EIN" (5/0, Werk 5 K, Bereich 1–20 K).
WARMWASSER_ABSTAND = 5.0
# Genau dieser Serviceparameter, falls die Anlage ihn hergibt. Er steht auf der
# Serviceebene und ist standardmäßig abgeschaltet; dann bleibt es beim
# Werkswert oben.
WARMWASSER_HYSTERESE = r"^hysterese ein$"
# Dieselbe Adresse als Mustertupel, für die Suche nach der bedienbaren
# Entität (`kennung_suchen` erwartet ein Tupel, `erster` eine Zeichenkette).
WARMWASSER_HYSTERESE_MUSTER = namensmuster(WARMWASSER_HYSTERESE)

# Betriebsart (2/9) einer laufenden Einmalladung. Eine Ladung nach Programm
# („WW-Ladung") zählt nicht: Währenddessen soll die Taste eine Einmalladung
# mit eigener Temperatur starten können, nicht eine fremde Ladung abbrechen.
WARMWASSER_LAEDT = ("Warmwasser Einmalladung",)
WARMWASSER_LAEDT_WERTE = (18,)

# Betriebswahl-Einträge (3/50), die bei der Warmwasserladung eine Rolle
# spielen. Es sind Muster, keine festen Namen: Welche Einträge eine Anlage
# anbietet, meldet sie selbst, und „Programm 1" heißt nicht überall gleich.
BETRIEBSWAHL_STANDBY = r"^standby$"
BETRIEBSWAHL_WW = r"^ww[- ]betrieb$|^warmwasserbetrieb$"
BETRIEBSWAHL_ZURUECK = r"^programm"
# Dieselben Einträge als Wert: Ihr Text hängt an der Sprache der Anlage.
BETRIEBSWAHL_STANDBY_WERT = 0
BETRIEBSWAHL_WW_WERT = 6
# Das Urlaubsprogramm steht **nicht** in der Betriebswahl: `3/50` kennt
# Standby, Programm 1–3, Heiz-, Absenk-, WW-, Handbetrieb und Kühlen – mehr
# nicht. Der Urlaub entsteht aus dem Datum (`3/78`) und meldet sich nur in der
# Betriebsart (`2/9` = 5). Für die Warmwasserladung zählt er wie Standby: Der
# Kreis nimmt den Auftrag nicht an, es muss vorher umgeschaltet werden.
BETRIEBSART_URLAUB = r"^urlaub"
# Heizkreismodule laden in Standby (0) und Absenkbetrieb (5) kein Warmwasser; „Nur Warmwasser“ und die
# Programme laden. Urlaubsprogramm (5) und Estrich (6) meldet nur die Betriebsart, sie sperren ebenso.
WARMWASSER_GESPERRT_WAHL = (0, 5)
# Betriebswahl des Warmwassermoduls: 0 Aus, 1 Standby, 2 Automatik.
WW_BETRIEBSWAHL = "58/38"
WARMWASSER_GESPERRT_ART = (5, 6)
# Während einer Ladung stellt die Anlage die Betriebswahl selbst um; bei Eco/Comfort (4) ist die Sperre unbekannt.
WARMWASSER_NICHT_GESPERRT_ART = (3, 4, 17, 18)

# Die Außentemperatur gehört an der Anlage in die Kopfzeile und nicht in eine
# Kachel – sie gilt für die ganze Anlage, nicht für einen Anlagenteil.
AUSSENTEMPERATUR = namensmuster(r"au(ß|ss)entemperatur")

# Der Ja/Nein-Sensor neben dem Klartext. Ob eine Störung ansteht, sagt er;
# der Klartext sagt, welche.
STOERUNGSMELDER = namensmuster(r"st(ö|oe)rung gemeldet")

# Lagerraumbefüllung. Die Anlage zeigt dazu eine eigene Seite mit
# Kesseltemperatur bzw. Vorratsbehälter-Status, Restlaufzeit, der Freigabe
# („freigegeben"/„gesperrt") und der Betriebsphase – in dieser Reihenfolge.
LAGERRAUM_ANFORDERN = namensmuster(r"lagerraumbef(ü|ue)llung anfordern")
LAGERRAUM_BEENDEN = namensmuster(r"lagerraumbef(ü|ue)llung beenden")
LAGERRAUM_ZEILEN: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (r"kesseltemperatur ist", "Kesseltemperatur", ("boiler_temperature",)),
    (r"vorratsbeh", "Vorratsbehälter", ("fuel_storage_status",)),
    (r"lagerraumbef(ü|ue)llung restlaufzeit", "Restlaufzeit", ()),
    (r"lagerraum bef(ü|ue)llen freigabe", "Lagerraum befüllen", ("storage_fill",)),
    (r"betriebsphase", "Betriebsphase", ("operating_phase",)),
)

# Bedienbares am Kessel, in dieser Reihenfolge.
# Wie beim Schnellzugriff: Vier dieser Tasten teilen sich `39/94`, der
# Serviceausbrand liegt auf `9/75`. Der Kennungszusatz trennt sie.
KESSEL_BEDIENUNG: tuple[Zeile, ...] = (
    (r"gew(ä|ae)hlter brennstoff", "Brennstoff", "mdi:sack", ("fuel_selected",)),
    # Dieselbe Quittung, zwei Schreibweisen: Wo der Kessel keine Auswahl je
    # Arbeit führt, steht dafür ein Ja/Nein-Wert unter „Reinigung bestätigen".
    (
        r"^reinigung (durchgef|best(ä|ae)tigen)",
        "Reinigung erledigt",
        "mdi:broom",
        ("cleaning_done",),
    ),
    (
        r"hauptreinigung durchgef(?!.*aschetonnen)",
        "Hauptreinigung erledigt",
        "mdi:vacuum",
        ("main_cleaning_done",),
    ),
    (
        r"hauptreinigung und aschetonnen durchgef",
        "Hauptreinigung + Aschetonnen",
        "mdi:delete-empty-outline",
        ("main_cleaning_ash_done",),
    ),
    (
        r"wartung durchgef",
        "Wartung erledigt",
        "mdi:wrench-check-outline",
        ("maintenance_done",),
    ),
    (r"serviceausbrand", "Serviceausbrand", "mdi:fire-off", ("service_burnout",)),
    (r"kaminkehrer starten", "Kaminkehrer", "mdi:account-hard-hat", ("chimney_sweep",)),
)

# Wärmepumpe: Silentmode (50/11), sein Faktor (50/32) und sein Zeitprogramm (50/14).
SILENTMODE = namensmuster(r"^silentmode$")
SILENTMODE_FAKTOR = namensmuster(r"^silentmode faktor$")
SILENTMODE_PROGRAMM = namensmuster(r"^zeitprogramm silentmode$")

# ---------------------------------------------------------------------------
# Reiter „Wartung"
# ---------------------------------------------------------------------------
WARTUNG_BRENNSTOFF = namensmuster(r"vorratsbeh", r"aktueller brennstoff", r"brennstoff")
WARTUNG_BRENNSTOFF_SCHLUESSEL = ("fuel_storage_status", "fuel_current", "fuel_selected")
