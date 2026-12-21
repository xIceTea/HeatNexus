"""Constants for the Windhager Heater integration."""

from . import geraete

DOMAIN = "heatnexus"
# Zugang zur Anlage. Ab Werk kennt die Steuerung „USER" und „Service" mit
# demselben Standardkennwort; „Service" sieht zusätzlich die Fachparameter.
DEFAULT_USERNAME = "USER"
SERVICE_USERNAME = "Service"
BEKANNTE_BENUTZER = [DEFAULT_USERNAME, SERVICE_USERNAME]
# Die Weboberfläche der Steuerung liegt auf Port 80. Ein anderer Port kommt
# nur über eine Weiterleitung im Router zustande.
STANDARD_PORT = 80

# Meldung an die Plattformen, sobald nachträglich Entitäten dazugekommen sind
SIGNAL_NEUE_ENTITAETEN = "heatnexus_neue_entitaeten_{}"
# Ein Gesamtzähler wurde nachgetragen: Koordinator, Adresse, Sprung; gespeicherte Stände ziehen mit
SIGNAL_ZAEHLER_NACHGETRAGEN = "heatnexus_zaehler_nachgetragen"

# ---------------------------------------------------------------------------
# Konfiguration (Einrichtungsdialog und Optionen)
# ---------------------------------------------------------------------------
CONF_SYSTEMS = "systems"  # Liste der Anlagen eines Konfigurationseintrags
CONF_LABEL = "label"  # Bezeichnung einer Anlage, z.B. "Kesselhaus"
CONF_COUNT = "count"  # Anzahl der Anlagen im Einrichtungsdialog
MAX_SYSTEMS = 6

CONF_LEVELS = "levels"
CONF_ENABLE_ADVANCED = "enable_advanced"
CONF_WRITABLE_ADVANCED = "writable_advanced"
# Systemuhr und Systemdatum der Steuerung werden deaktiviert angelegt; der
# Haken legt sie aktiv an.
CONF_ZEITWERTE = "zeitwerte"
CONF_ZUSATZWERTE = "zusatzwerte"
CONF_ZUSATZGRUPPEN = "zusatzgruppen"
# Kennungen, die der Nutzer aus der Menüansicht aufgenommen hat; die Erkennung legt sie unabhängig von der Ebene an.
CONF_AUFGENOMMEN = "aufgenommen"

# Abgeleitete Werte nach ihrer Herkunft. Die Gruppe steht im Deskriptor; die
# Auswahl in den Optionen kreuzt Gruppen an, nicht Einzelwerte.
GRUPPE_LAUFZEIT = "laufzeit"
GRUPPE_ZAEHLER = "zaehler"
GRUPPE_INDIVIDUELL = "individuell"
GRUPPE_SCHALTPUNKT = "schaltpunkt"
ZUSATZGRUPPEN = {
    GRUPPE_LAUFZEIT: "Laufzeit",
    GRUPPE_ZAEHLER: "Zähler",
    GRUPPE_SCHALTPUNKT: "Schaltpunkte",
}
# Ob der LON-Adressraum überhaupt gelesen wird. Er lohnt sich, wo der
# OID-Raum dünn ist (BioWIN: 49 Werte ohne Entsprechung) und kaum, wo er
# reich ist (PuroWIN: 12, davon die meisten Bus-Verwaltung).
CONF_LON = "lon"
# Wert der Auswahlfelder, bei dem HeatNexus nach der Erkennung entscheidet; er wird nie gespeichert.
AUTOMATISCH = "automatisch"
LON_AN = "an"
LON_AUS = "aus"
CONF_LON_GRUNDUMFANG = "lon_grundumfang"
# Werte mit Register über Modbus TCP lesen; nur am InfoWIN Touch ab 3.1.0. Gespeichert wird allein
# „aus“: Ein Wahrheitswert stammt aus einer Beta, die ihn bei jedem Speichern schrieb, und gilt nicht.
CONF_MODBUS = "modbus"
MODBUS_AUS = "aus"
# Port für Modbus TCP, etwa hinter einer Weiterleitung; ohne ihn gilt der Port vom Touch.
CONF_MODBUS_PORT = "modbus_port"
# Namen des Auswahlfelds: Jeder trägt in translations/ die Erklärung zu einer Lage.
MODBUS_FELDER = (
    CONF_MODBUS,
    "modbus_laeuft",
    "modbus_zugang",
    "modbus_server_aus",
    "modbus_server_aus_ohne_register",
    "modbus_ohne_register",
    "modbus_port_zu",
    "modbus_weiterleitung",
)

# Labels aus Home Assistant als eigene Karten der Oberfläche. Leer heißt aus.
CONF_MARKEN = "marken"

# Labels, deren Werte in den Systemstatus wandern statt in eine eigene Karte.
CONF_MARKEN_STATUS = "marken_status"

# Die Auswahl trifft der Einrichter; die Decken schützen nur den Abzug, der
# über WebSocket an jede offene Seite geht.
MARKEN_MAX_KARTEN = 12
MARKEN_MAX_ZEILEN = 30

# Wärmequellen, die nicht an der Windhager-Steuerung hängen. Sie werden je
# Anlage angelegt; ein Bedingungssatz entscheidet, wann sie Wärme liefern.
CONF_QUELLEN = "quellen"

# Art des Subeintrags, unter dem eine Wärmequelle steht.
SUBEINTRAG_QUELLE = "waermequelle"
# Art des Subeintrags, der die Geräte der Automatik bündelt.
SUBEINTRAG_AUTOMATIK = "automatik"

# Kennungen der Automatik-Geräte enden so; Panel und Dashboard lassen sie aus.
AUTOMATIK_GERAET_ENDUNG = "-automatik"

QUELLE_SOLAR = "solar"
QUELLE_HEIZSTAB = "heizstab"
QUELLE_FREMD = "fremdquelle"
QUELLE_WAERMEPUMPE = "waermepumpe"
QUELLE_OFEN = "ofen"
# Ein Kessel, den die Steuerung nicht als eigenen Knoten führt, etwa hinter dem Pufferlademodul.
QUELLE_KESSEL = "kessel"
# Temperaturen, die eine Wärmequelle freiwillig ins Schaubild bringt, in dieser Reihenfolge.
QUELLEN_TEMPERATUREN = ("temperatur", "vorlauf", "ruecklauf")
QUELLEN_ARTEN = {
    QUELLE_SOLAR: "Solaranlage",
    QUELLE_HEIZSTAB: "Heizstab",
    QUELLE_WAERMEPUMPE: "Wärmepumpe",
    QUELLE_KESSEL: "Kessel",
    QUELLE_FREMD: "Fernwärme oder sonstige Quelle",
    QUELLE_OFEN: "Ofen",
}

# Der Heizstab sitzt im Puffer und wird auf dessen Zeichnung gelegt; die
# übrigen Arten bekommen einen eigenen Kasten neben der Anlage.
QUELLE_IM_PUFFER = frozenset({QUELLE_HEIZSTAB})

# Ein Ofen heizt den Raum, nicht den Puffer: im Schaubild ohne Leitung, und seine
# Wärme erreicht den Raum, ohne dass der Vorlauf des Heizkreises sie zeigt.
QUELLE_IM_RAUM = frozenset({QUELLE_OFEN})

# Arten, die als eigener Wärmeerzeuger vor dem Puffer gelten und den Kessel ersetzen;
# Solaranlage, Heizstab und Ofen ergänzen ihn nur.
QUELLE_ERZEUGER = frozenset({QUELLE_WAERMEPUMPE, QUELLE_KESSEL, QUELLE_FREMD})

# Deckel gegen eine Liste, die das Schaubild nicht mehr fassen kann.
QUELLEN_MAX = 8

# Platz im Schaubild und in der Geräteliste. Die Solaranlage steht neben der
# gleichnamigen Windhager-Funktion, der Heizstab beim Puffer, alles Übrige
# hinter dem Kessel. Der Ofen steht ganz hinten, abseits der Leitungen.
QUELLEN_RANG = {
    QUELLE_SOLAR: 44,
    QUELLE_HEIZSTAB: 22,
    QUELLE_WAERMEPUMPE: 16,
    QUELLE_KESSEL: 16,
    QUELLE_FREMD: 16,
    QUELLE_OFEN: 90,
}

QUELLEN_SYMBOLE = {
    QUELLE_SOLAR: "mdi:solar-power-variant",
    QUELLE_HEIZSTAB: "mdi:heating-coil",
    QUELLE_WAERMEPUMPE: "mdi:heat-pump",
    QUELLE_KESSEL: "mdi:fire",
    QUELLE_FREMD: "mdi:heat-wave",
    QUELLE_OFEN: "mdi:fireplace",
}

# Genau die beiden Datenpunkte, die die Steuerung selbst stellt (2/70 und
# 2/72). Erkannt wird am Namen, nicht an der Adresse: Ein Feld mit Datum darin
# ist noch lange kein Systemdatum – „Urlaubsprogramm bis" und die
# Zirkulationszeiten sind Betriebswerte und bleiben sichtbar.
SYSTEMZEIT_NAMEN = frozenset({"Uhrzeit", "Datum"})
# Frist für Datum und Uhrzeit der Steuerung zusammen. Reicht sie nicht,
# wird das Alter der Startwerte gegen die Serverzeit gerechnet.
UHR_TIMEOUT = 3
# Frist für das Lesen der Moduluhren nach dem Abruf, außerhalb seines Zeitfensters.
MODULUHR_FRIST = 20

# Wie alt ein Wert aus dem Lesespeicher der Anlage höchstens sein darf, um
# beim Start übernommen zu werden. 0 schaltet die Übernahme ab.
CONF_STARTWERTE = "startwerte"
STARTWERTE_VORGABE = 15
STARTWERTE_WAHL = ("0", "5", "15", "60")

CONF_UPDATE_INTERVAL = "update_interval"
CONF_DASHBOARD = "dashboard"

# Mitgeliefertes Dashboard
DASHBOARD_URL = "heatnexus"
DASHBOARD_TITEL = "Heizung"

# Eigene Oberfläche (Panel) mit dem Anlagenschaubild
CONF_PANEL = "panel"
# Benachrichtigung, während die Anlage eingelesen wird. Standardmäßig aus:
# Wer nicht gerade zusieht, will keine Meldung, und beim zweiten Start steht
# ohnehin alles sofort da.
CONF_MELDUNG_EINLESEN = "meldung_einlesen"
# Entität, die in der Kopfzeile der eigenen Oberfläche als Außentemperatur
# gilt. Leer heißt: HeatNexus sucht sie sich in der Anlage selbst. Nötig,
# weil der Außenfühler oft woanders hängt als bei der Anlage, die ihn meldet.
CONF_AUSSENTEMPERATUR = "aussentemperatur"
# Temperaturfühler im Heizraum; der Abgaswächter rechnet den Abgasverlust damit statt mit 20 °C.
CONF_HEIZRAUM = "heizraum"
# Beim Umbenennen einer Steuerung die Entitäts-IDs mitziehen (nur im Optionsdialog).
CONF_IDS_ANPASSEN = "ids_anpassen"
# Erklärungen („?") in der eigenen Oberfläche. Standardmäßig an – wer die
# Anlage kennt, schaltet sie ab.
CONF_HILFE = "hilfe"
# Ob HeatNexus eine Störung am Kessel zurücksetzen darf (Störspeicher, wie die Taste am Bediengerät).
CONF_STOERUNG_ZURUECKSETZEN = "stoerung_zuruecksetzen"
# Welche Automations-Vorlagen mitgeliefert werden. Fehlt die Angabe, kommen
# alle mit – eine Aktualisierung ändert an einer bestehenden Anlage nichts.
CONF_VORLAGEN = "vorlagen"
# Sprache von HeatNexus, in jedem Eintrag gleich; „auto" folgt Home Assistant.
CONF_SPRACHE = "sprache"
# Eigene Sprache eines Eintrags für Namen, Zustände und seine Ansichten.
CONF_SPRACHE_ANLAGE = "sprache_anlage"
SPRACHE_WIE_HEATNEXUS = "wie_heatnexus"
SPRACHE_BESCHRIFTUNG: dict[str, str] = {
    "auto": "Automatisch",
    SPRACHE_WIE_HEATNEXUS: "Wie HeatNexus",
    "de": "Deutsch",
    "en": "Englisch",
    "nl": "Niederländisch",
}
# Art des Wärmeerzeugers. Wirkt **nur auf die Zeichnung im Schaubild** – keine
# Entität, keine Einheit, kein Datenpunkt hängt davon ab. „auto" leitet sie aus
# dem gemeldeten Brennstoff und dem Funktionsnamen ab; die Auswahl ist dafür
# da, dass eine falsch erkannte Anlage trotzdem richtig aussieht.
CONF_KESSELART = "kesselart"

# Welchen zweiten Wert der Kessel im Schaubild zeigt. Die Leistung sagt am
# meisten über den Betrieb aus und bleibt Vorgabe; wer lieber die Temperatur
# im Brennraum sieht, stellt hier um. Die Bewegung des Glutbetts richtet sich
# davon unabhaengig weiter nach der Leistung - erst wenn die fehlt, springt
# sie auf die Brennkammertemperatur um.
CONF_KESSELWERT = "kesselwert"
# Ob am Pumpen-/Relaismodul wirklich eine Pumpe hängt. Das Modul rechnet seine
# Drehzahl auch ohne angeschlossene Pumpe; ohne Bestätigung bleibt sie deshalb
# aus dem Schaubild draußen.
CONF_MODULPUMPE = "modulpumpe"
# Strompreise aus einer Preis-Entität an den Energy Pilot der Wärmepumpe liefern; ab Werk aus.
CONF_STROMTARIF = "stromtarif"
CONF_STROMTARIF_QUELLE = "stromtarif_quelle"
KESSELWERT_LEISTUNG = "leistung"
KESSELWERT_BRENNKAMMER = "brennkammer"
KESSELWERTE = (KESSELWERT_LEISTUNG, KESSELWERT_BRENNKAMMER)
KESSELWERT_BESCHRIFTUNG = {
    KESSELWERT_LEISTUNG: "Kesselleistung",
    KESSELWERT_BRENNKAMMER: "Brennkammertemperatur",
}

# Ersatzskala für das Glutbett, wenn keine Leistung gemeldet wird: Unter 100 °C
# im Brennraum glimmt nichts, ab 500 °C laeuft der Kessel voll. Darueber bleibt
# es bei voller Helligkeit - heisser heisst nicht mehr Leistung.
BRENNKAMMER_KALT = 100
BRENNKAMMER_HEISS = 500

# Eco und Comfort: dieselbe befristete Uebersteuerung, die auch das Bediengeraet
# schreibt (3/4 Temperatur + 2/10 Dauer). Die Anlage kennt nur *einen*
# Uebersteuerungswert; ob er Eco oder Comfort heisst, entscheidet sie daran, ob
# er unter oder ueber dem Programmsollwert liegt.
CONF_ECO_TEMP = "eco_temperatur"
CONF_ECO_DAUER = "eco_dauer"
CONF_COMFORT_TEMP = "comfort_temperatur"
CONF_COMFORT_DAUER = "comfort_dauer"
ECO_TEMP_STANDARD = 10.0
COMFORT_TEMP_STANDARD = 22.0
UEBERSTEUERUNG_DAUER_STANDARD = 180
# Dauer einer Vorgabe am Thermostat in Minuten, wie die Windhager-App sie schreibt (`2/10`).
OVERRIDE_DURATION_MIN = 180
PANEL_URL = "heatnexus-anlage"
PANEL_TITEL = "HeatNexus"
PANEL_ELEMENT = "heatnexus-panel"


def panel_fassung(version: str) -> str:
    """Fassungsnummer so, wie sie in Pfad und Elementnamen stehen darf."""
    return "".join(z if z.isalnum() else "-" for z in (version or "0"))


def panel_js_pfad(version: str) -> str:
    """Adresse der Oberflächendatei für genau diese Fassung.

    Die Fassungsnummer steckt im Pfad, nicht in einem Anhang dahinter: Home
    Assistants Service Worker gleicht zwischengespeicherte Antworten ohne
    Suchteil ab, ein „?v=…“ wurde also übergangen und weiterhin die alte Datei
    ausgeliefert. Ein anderer Pfad ist für den Zwischenspeicher eine andere
    Datei – damit genügt ein gewöhnliches Neuladen statt Strg+Umschalt+R.
    """
    return f"{panel_verzeichnis(version)}/heatnexus-panel.js"


# Die Karte liegt unter einem **festen** Pfad, anders als das Panel.
KARTE_VERZEICHNIS = "/heatnexus-karte"


def karte_verzeichnis(version: str) -> str:
    """Ordner der Kartendateien für genau diese Fassung."""
    return f"{KARTE_VERZEICHNIS}-{panel_fassung(version)}"


# Der Name der eigenen Lovelace-Karte. Das Dashboard setzt ihn in den Text zum
# Kopieren ein, die Karte meldet sich unter demselben Namen an.
KARTE_ELEMENT = "heatnexus-schaubild"

# Stand des Vertrags zwischen Hülle und Umsetzung der Karten, wie in `frontend/kartenhuelle.js`.
# Erhöhen, wenn eine Umsetzung mit einer älteren Hülle nicht läuft: Diese zeigt dann den Hinweis.
KARTE_VERTRAG = 1


def karte_js_pfad(version: str) -> str:
    """Adresse des Kartenmoduls, Fassung im Pfad.

    Editor und Bausteine lädt die Karte über relative Adressen nach; ein
    Anhang `?v=` erreichte die nicht. Der feste Pfad bleibt daneben bestehen.
    """
    return f"{karte_verzeichnis(version)}/heatnexus-schaubild-karte.js"


def panel_verzeichnis(version: str) -> str:
    """Adresse des Ordners, in dem die Oberflächendateien liegen.

    Ausgeliefert wird der ganze Ordner, nicht die einzelne Datei: Die
    Oberfläche besteht aus mehreren ES-Modulen, die einander über relative
    Adressen laden (``./stil.js``). Die Fassung bleibt im Pfad – aus demselben
    Grund wie bei der Datei.
    """
    return f"/heatnexus-frontend/{panel_fassung(version)}"


def panel_element(version: str) -> str:
    """Name des Anzeigeelements für genau diese Fassung.

    Der neue *Pfad* allein genügt nicht. Ein Anzeigeelement lässt sich im
    Browser nur **einmal je Seitensitzung** anmelden; ein zweiter Aufruf von
    ``customElements.define`` mit demselben Namen scheitert. Die neue Datei
    wurde also geladen, übersprang die Anmeldung – und die **alte Klasse
    zeichnete weiter**, bis jemand mit Strg+Umschalt+R eine neue Seitensitzung
    erzwang. Mit der Fassung im Namen ist jede Fassung ein eigenes Element.

    Die Datei im Browser leitet denselben Namen aus ihrer eigenen Adresse ab;
    beide müssen also zusammenpassen (siehe `tests/test_panel.py`).
    """
    return f"{PANEL_ELEMENT}-{panel_fassung(version)}"


# Bedienebenen der Anlage, wie sie auch das InfoWIN Touch kennt
LEVEL_INFO = "info"  # Messwerte und Zustände
LEVEL_OPERATE = "operate"  # Betreiberebene: Betriebswahl, Sollwerte, Programme
LEVEL_SERVICE = "service"  # Serviceebene: Heizkurve, Grenzwerte, Estrich
LEVEL_OEM = "oem"  # Werksebene: Verbrennungsregelung, Zündung, Antriebe

ALL_LEVELS = [LEVEL_INFO, LEVEL_OPERATE, LEVEL_SERVICE, LEVEL_OEM]
# Beschriftung der Bedienebenen im Einrichtungsdialog. Sie steht hier und
# nicht nur in den Übersetzungsdateien, weil Home Assistant die
# Übersetzungen von Auswahlfeldern im Einrichtungsdialog einer eigenen
# Integration nicht zuverlässig lädt – dort stünden sonst „info", „operate",
# „service" und „oem".
LEVEL_BESCHRIFTUNG = {
    LEVEL_INFO: "Infoebene (Messwerte)",
    LEVEL_OPERATE: "Betreiberebene (Bedienung)",
    LEVEL_SERVICE: "Serviceebene (Fachparameter)",
    LEVEL_OEM: "Werksebene (Herstellerparameter)",
}
# Info und Betreiberebene sind der sinnvolle Standard; die Serviceebene wird
# mitgelesen, ihre Entities sind aber zunächst deaktiviert.
DEFAULT_LEVELS = [LEVEL_INFO, LEVEL_OPERATE, LEVEL_SERVICE]
# Diese Ebenen gelten als "fortgeschritten": Entities werden nur auf Wunsch
# aktiviert und nur auf Wunsch bedienbar gemacht.
ADVANCED_LEVELS = {LEVEL_SERVICE, LEVEL_OEM}

# Art des Wärmeerzeugers für das Schaubild. Die Schlüssel sind zugleich die
# Namenszusätze der Bauteildateien: `kessel-<art>.svg`. Wer eine weitere Art
# zeichnen will, legt die Datei ab und trägt den Schlüssel hier ein – im Code
# ist sonst nichts zu ändern.
KESSELART_AUTO = "auto"
KESSELART_STANDARD = "standard"
KESSELARTEN = [
    KESSELART_AUTO,
    "hackgut",
    "pellets",
    "scheitholz",
    "waermepumpe",
    "gas_oel",
    KESSELART_STANDARD,
]
# Beschriftung wie bei den Bedienebenen: im Einrichtungsdialog lädt Home
# Assistant die Übersetzung der Auswahlfelder nicht zuverlässig mit.
KESSELART_BESCHRIFTUNG = {
    KESSELART_AUTO: "Automatisch erkennen",
    "hackgut": "Hackgutkessel",
    "pellets": "Pelletskessel",
    "scheitholz": "Scheitholzkessel",
    "waermepumpe": "Wärmepumpe",
    "gas_oel": "Gas- oder Ölkessel",
    KESSELART_STANDARD: "Neutral (ohne Brennstoffbezug)",
}

# Schneller als einmal je Minute fragt HeatNexus keine Steuerung; ein gespeicherter
# kleinerer Wert wird beim Laden des Eintrags auf diese Grenze gehoben.
MIN_UPDATE_INTERVAL = 60
MAX_UPDATE_INTERVAL = 300

# Poll-Klassen: nicht jeder Datenpunkt gehört in denselben Takt.
POLL_FAST = "fast"
POLL_NORMAL = "normal"
POLL_SLOW = "slow"
# Werte, die nur der Befund in seinem Fünf-Minuten-Takt braucht.
POLL_BEFUND = "befund"
# Geräteinfo wie Versionen und Kennungen ändert sich nur mit einem Firmware-Update.
POLL_TAEGLICH = "taeglich"
POLL_KLASSEN = frozenset({POLL_FAST, POLL_NORMAL, POLL_BEFUND, POLL_SLOW, POLL_TAEGLICH})
# Angestrebter Abstand zweier Abrufe je Klasse, in Sekunden. Daraus wird der
# Takt am tatsächlich eingestellten Intervall berechnet – eine feste Vielfache
# stimmte nur bei den voreingestellten 30 s: Bei 300 s wären aus den 15 Minuten
# der langsamen Klasse zweieinhalb Stunden geworden.
POLL_ZIEL_SEKUNDEN = {
    POLL_FAST: 30,
    POLL_NORMAL: 120,
    POLL_BEFUND: 300,
    POLL_SLOW: 900,
    POLL_TAEGLICH: 86400,
}
# Unter dem Budget des InfoWIN Touch fest je Durchlauf, unabhängig vom Intervall.
POLL_TAKTE_UNTER_BUDGET = {POLL_FAST: 1, POLL_NORMAL: 4, POLL_BEFUND: 10, POLL_SLOW: 30}

# Entitätsarten, die die Anlage bedienen oder ihren Zustand zeigen: immer schnell.
POLL_TYPEN_SCHNELL = frozenset(
    {"climate", "temperature", "device_status", "message_text", "binary_sensor"}
)
# Geräteklassen von Augenblickswerten: schnell, auch wenn der Name einen Zähler nennt.
POLL_GERAETEKLASSEN_SCHNELL = frozenset({"power"})
# Stellwerte ändern sich nur, wenn jemand sie ändert – im Haus oder am
# Bediengerät. Sie laufen deshalb höchstens im mittleren Takt, auch wenn ihr
# Name nach Messwert klingt („Raumtemperatur Heizbetrieb").
POLL_TYPEN_STELLWERT = frozenset({"number", "select", "switch", "date", "time"})

# Profil des Abrufs je Anlage. Im Schongang laufen Einstellwerte träge; der Schreibweg
# liest sie nach. Ohne Wahl gilt am InfoWIN Touch der Schongang, sonst der Standard.
CONF_PROFIL = "profil"
PROFIL_STANDARD = "standard"
PROFIL_SCHONGANG = "schongang"
PROFILE = (PROFIL_STANDARD, PROFIL_SCHONGANG)
# Am InfoWIN Touch im Schongang: Tage bis zum Hinweis auf das Zugriffsprotokoll, je Anlage.
CONF_LAUFZEIT = "laufzeit_tage"
LAUFZEITEN_TAGE = (7, 14, 30, 60, 120)
LAUFZEIT_VORGABE = 60
# Feld der Einrichtung am InfoWIN Touch (Profil und Laufzeit) und der Optionen sonst (Profil).
CONF_ABRUF = "abruf"
# Feld der Optionen am InfoWIN Touch; eigener Name, weil seine Erklärung die Tabelle trägt.
CONF_ABRUF_TOUCH = "abruf_touch"
# Je Lage ein Feldname, damit translations/ den passenden Erklärtext wählt; gespeichert wird keiner.
ABRUF_FELDER = (
    CONF_ABRUF,
    f"{CONF_ABRUF}_ohne_ersparnis",
    *(
        f"{CONF_ABRUF_TOUCH}{zaehlung}{fassung}"
        for zaehlung in ("", "_ohne_zaehlung")
        for fassung in ("", "_2x")
    ),
)
# Was die Automatik je Heizkreis liest, auch ohne Entität; dort bleibt es im Schongang schnell.
AUTOMATIK_ABRUF = ("2/9", "0/0", "1/2", "3/21", "3/2", "0/2", "3/58")
# Einstellwerte, die auch die Steuerung oder ihr Programm umstellt; sie bleiben im mittleren Takt.
BETRIEBSWERTE = frozenset(
    {
        "3/50",  # Betriebswahl Heizkreis
        "20/15",  # Betriebswahl Pumpensteuerung
        "2/16",  # WW-Ladefreigabe starten
        "3/78",  # Urlaubsprogramm bis Datum
        "3/4",  # Eco/Comfort Temperatur
        "5/6",  # WW-Zirkulationspumpe Modus
        *(f"43/{mn}" for mn in range(34, 42)),  # Sonde 1 bis 8, die Steuerung schaltet sie selbst
    }
)
# Schreiben auf die Adresse links bewegt die Werte rechts, wo keine kuratierte Taste sie nennt.
FOLGEWERTE = {
    "43/77": ("43/78",),  # Warnlevel Lagerraum -> Befüllgrad Lagerraum
    "3/50": ("1/1",),  # Betriebswahl Heizkreis -> Raumtemperatur Soll
    "3/4": ("1/1",),  # Eco/Comfort Temperatur -> Raumtemperatur Soll
    "3/58": ("1/1", "1/2"),  # Behaglichkeitskorrektur -> Raum- und Vorlaufsoll
}
# Namensbestandteile träger Werte (Zählerstände, Wartungsfristen, Kennungen).
POLL_WOERTER_TRAEGE = (
    "betriebsstunden",
    "laufzeit bis",
    "brennerstarts",
    "wärmemenge",
    "waermemenge",
    "energie",
    "verbrauch",
    "zähler",
    "zaehler",
    "software",
    "seriennummer",
    "version",
    "gesamt",
)
# Einheiten, die es nur bei Zählerständen gibt.
POLL_EINHEITEN_TRAEGE = frozenset({"h", "kWh", "MWh", "d"})
# Namensbestandteile, die einen laufenden Betriebswert kennzeichnen.
POLL_WOERTER_SCHNELL = (
    "temperatur",
    "betriebsphase",
    "betriebsart",
    # Die Betriebswahl sagt, was die Anlage gerade tut, und der Kaminkehrer
    # zählt seine Restlaufzeit in Minuten herunter.
    "betriebswahl",
    "kaminkehrer",
    "pumpe",
    "leistung",
    "meldung",
    "störung",
    "stoerung",
    "brenner",
    "vorlauf",
    "rücklauf",
    "ruecklauf",
)
# Namensbestandteile vom Regler gerechneter Sollwerte; im Schongang laufen sie im mittleren Takt.
POLL_WOERTER_SOLL = ("soll",)
# Vorgabe für neue Einrichtungen (s). Das Bediengerät protokolliert jede
# Anfrage im Arbeitsspeicher; seltener fragen hält es länger bedienbar.
UPDATE_INTERVAL = 60


# Datenpunkte, die jedes Modul über sich selbst führt.
OID_SOFTWAREVERSION = "4/92"
OID_HARDWAREVERSION = "4/93"

# Währung der Anlage, ISO-Code wie in Home Assistant; der Wert 0 ist der Platzhalter „¤“.
OID_WAEHRUNG = "20/107"

# Zeitprogramme, deren Werte nicht Temperaturen sind oder nicht nach Ein/Aus aussehen dürfen.
# „schalt“: 0 Aus, 1 Ein · „tarif“: 0–4 für Tarif 1–5 · „wasser“: 0–60 °C, auch 0 ist eine Temperatur.
PROGRAMMART = {
    "5/65": "schalt",
    "50/14": "schalt",
    "59/95": "schalt",
    "54/7": "tarif",
    "54/15": "wasser",
}

# Wertebereich je Zeitprogramm, wie ihn das Bediengerät der Anlage zulässt; die Anlage meldet keinen.
# Ohne Eintrag gilt der Bereich des Speicherformats. Zeiten liegen im Raster von 15 min, Werte von 0,5.
PROGRAMMGRENZEN = {
    **dict.fromkeys(("3/61", "3/62", "3/63", "59/48"), (5.0, 30.0)),
    **dict.fromkeys(("58/78", "58/79", "58/80", "4/82"), (0.0, 90.0)),
    **dict.fromkeys(("5/61", "5/62", "5/63", "5/64"), (10.0, 75.0)),
    "54/15": (0.0, 60.0),
    **dict.fromkeys(("5/65", "50/14", "59/95"), (0.0, 1.0)),
}
PROGRAMMGRENZEN_FORMAT = (0.0, 127.5)
ZEITRASTER_MINUTEN = 15
WERTRASTER = 0.5

# Ab wie vielen abgewiesenen Anfragen in Folge nach dem Passwort gefragt wird.
#
# Ein einzelner `401` heißt hier nichts: Die Steuerung vergibt ihre Nonce nur
# einmal, und ein verbrauchter kostet einen Anlauf. Drei hintereinander sind
# etwas anderes - dann stimmt das Passwort nicht mehr.
AUTH_FEHLER_GRENZE = 3

# Obergrenze, wenn die Anlage nicht antwortet.
#
# Nach jedem Fehlschlag verdoppelt sich der Abstand, höchstens aber bis hierhin.
# Eine Anlage, die gerade neu startet oder überlastet ist, bekommt sonst alle
# dreißig Sekunden eine volle Runde Anfragen und kommt nicht zur Ruhe. Fünf
# Minuten sind lang genug, um sie in Frieden zu lassen, und kurz genug, dass
# niemand auf eine Rückkehr wartet.
BACKOFF_MAX = 300

# Nachfassen nach einer Bedienung.
#
# Die Anlage übernimmt einen geschriebenen Wert nicht sofort: Sie quittiert den
# Auftrag und arbeitet ihn ab. Ein einzelner Abruf direkt danach liest deshalb
# oft noch den alten Stand, und bis zum nächsten Takt vergehen 30 Sekunden – in
# denen die Oberfläche behauptet, nichts sei passiert.
#
# Nachgefasst wird nur der **eine** geschriebene Datenpunkt, nicht das ganze
# Poll-Set: Das kostet sechs Anfragen statt sechsmal siebzig.
NACHFASS_ANZAHL = 6
NACHFASS_INTERVALL = 3

# Wie lange ein geschriebener Wert angezeigt wird, bevor die Anlage ihn
# bestätigt hat. Bestätigt sie früher, endet die Vormerkung sofort.
VORMERK_MAX_ALTER_S = 60

# ---------------------------------------------------------------------------
# Einheiten der Anlage -> Home-Assistant-Konvention
#
# Die Steuerung meldet ihre Einheiten so, wie sie am Display stehen ("U/min",
# "m^3/h"). Home Assistant erwartet eigene Schreibweisen und leitet aus der
# Geräteklasse ab, ob ein Wert umgerechnet, in der Statistik geführt und mit
# wie vielen Nachkommastellen angezeigt wird. Ohne diese Tabelle lief alles
# außer den °C-Werten als namenloser Zahlensensor ohne Langzeitverlauf.
#
# Aufbau: Geräteeinheit -> (HA-Einheit, device_class, state_class, Stellen)
# ---------------------------------------------------------------------------
EINHEITEN: dict[str, tuple[str, str | None, str, int]] = {
    "°C": ("°C", "temperature", "measurement", 1),
    # Kelvin steht hier immer für eine Differenz (Überhöhung, Spreizung) und
    # nicht für eine absolute Temperatur – deshalb ohne Geräteklasse.
    "K": ("K", None, "measurement", 1),
    "%": ("%", None, "measurement", 0),
    "kW": ("kW", "power", "measurement", 1),
    "W": ("W", "power", "measurement", 0),
    "kWh": ("kWh", "energy", "total_increasing", 1),
    "MWh": ("MWh", "energy", "total_increasing", 2),
    "A": ("A", "current", "measurement", 2),
    "mA": ("mA", "current", "measurement", 0),
    "V": ("V", "voltage", "measurement", 1),
    "mV": ("mV", "voltage", "measurement", 0),
    "Hz": ("Hz", "frequency", "measurement", 1),
    "U/min": ("rpm", None, "measurement", 0),
    "m^3/h": ("m³/h", "volume_flow_rate", "measurement", 1),
    "m³/h": ("m³/h", "volume_flow_rate", "measurement", 1),
    # Liter je Stunde ohne Geräteklasse: Home Assistant kennt für den
    # Volumenstrom nur L/min, mL/s, m³/h, ft³/min und gal/min. Die Anlage
    # meldet L/h; umgerechnet stünde eine andere Zahl da als am InfoWIN.
    "l/h": ("L/h", None, "measurement", 1),
    "s": ("s", "duration", "measurement", 0),
    "min": ("min", "duration", "measurement", 0),
    "h": ("h", "duration", "measurement", 0),
    "d": ("d", "duration", "measurement", 0),
    # Tonnen ohne Geräteklasse: Home Assistant lässt für `weight` nur bis
    # Kilogramm zu und weist `t` mit einer Warnung ab. Die Anlage meldet den
    # Brennstoffverbrauch aber in Tonnen; umgerechnet stünde in der Anzeige
    # eine andere Zahl als am InfoWIN. Der Langzeitverlauf hängt an der
    # Statistikklasse, nicht an der Geräteklasse, und bleibt erhalten.
    "t": ("t", None, "total_increasing", 2),
    "kg": ("kg", "weight", "total_increasing", 1),
    "bar": ("bar", "pressure", "measurement", 2),
    "mbar": ("mbar", "pressure", "measurement", 1),
    "Pa": ("Pa", "pressure", "measurement", 0),
    "g": ("g", "weight", "measurement", 0),
    "ms": ("ms", "duration", "measurement", 0),
}

# Dieselben Größen in der Schreibweise des LON-Adressraums. Als Verweis statt
# als zweiter Eintrag: Ändert sich die Umrechnung, ändert sie sich für beide.
EINHEITEN["rpm"] = EINHEITEN["U/min"]
EINHEITEN["Std"] = EINHEITEN["h"]
# BioWIN meldet den Volumenstrom mit großem L.
EINHEITEN["L/h"] = EINHEITEN["l/h"]

# Namensbestandteile, die einen Zählerstand kennzeichnen: Sie laufen nur nach
# oben und gehören damit in die Langzeitstatistik als Summe, nicht als Messwert.
ZAEHLER_WOERTER = (
    "betriebsstunden",
    "brennerstarts",
    "anzahl starts",
    "verbrauch",
    "zähler",
    "zaehler",
    "wärmemenge",
    "waermemenge",
    "gesamt",
)

# Namensbestandteile, die trotz Zählerwort keinen Zählerstand meinen: Restzeiten
# („Betriebsstunden bis …") zählen herunter, die übrigen sind Raten oder Einstellwerte.
# „kwh/kg“: der Heizwert der Pellets am Hybridmanager heißt „Wärmemenge Pellets (kWh/kg)“.
ZAEHLER_AUSNAHMEN = (" bis ", "durchfluss", "bitmuster", "offset", "länge", "temperatur", "kwh/kg")

# Datenpunkte, die das Gerät beschreiben statt seinen Zustand: Typ, Versionen,
# Kennungen. Sie gehören in die Diagnose, nicht zwischen die Messwerte.
GERAETEINFO_ADRESSEN = frozenset(
    {
        "4/5",  # Modulinfo Funktionsbezeichnung
        "4/90",  # Geräteidentifikation
        "4/92",  # Softwareversion
        "4/93",  # Hardwareversion
        "4/94",  # SW ID Nr.
        "11/27",  # WEZ-Nummer
        "12/38",  # Gerätetyp
        "20/127",  # IOP Softwareversion
        "39/61",  # Nennleistung
        "39/82",  # Softwareversion EWM
        "39/112",  # MAC-Adresse
        "39/115",  # Seriennummer
        "44/78",  # Staubabscheider Softwareversion
    }
)

# Feste Deskriptorfelder einzelner Adressen. Die MAC-Adresse ist Diagnose und ab Werk aus;
# der Diagnose-Export schwärzt sie über das Muster in `diagnostics.py`.
ADRESSFELDER: dict[str, dict] = {"39/112": {"category": "diagnostic", "enabled_default": False}}

# Namensbestandteile von Differenzen: Die Anlage gibt sie in °C an, gemeint ist Kelvin.
DIFFERENZ_WOERTER = ("hysterese", "differenz", "spreizung")

# Messwerte ohne Einheit: die Leistungszahl der Wärmepumpe ist ein Verhältnis.
MESSWERT_OHNE_EINHEIT = r"\bcop\b"

# Einheiten, in denen ein Zählerstand vorkommt; Raten und Temperaturen zählen nie.
ZAEHLER_EINHEITEN = frozenset({"h", "min", "s", "d", "kWh", "MWh", "t", "kg"})

# Gleichzeitige Anfragen an die Anlage. Die Steuerung arbeitet Anfragen nacheinander
# ab; mehr Parallelität verkürzt keinen Durchlauf und belastet sie nur stärker.
# Der wirksame Hebel ist, weniger zu fragen.
FETCH_CONCURRENCY = 3
POLL_CONCURRENCY = 3

# So viele Datenpunkte liest der Abruf höchstens am Stück. Vor jedem Block
# schätzt er nach der gemessenen Dauer je Wert, wie viele noch in sein
# Zeitfenster passen. Groß genug, dass die Warteschlange nicht leerläuft.
POLL_BLOCK = POLL_CONCURRENCY * 5

# Ein Menü-Abruf liefert höchstens so viele Datenpunkte; der Rest kommt über
# ?offset=<n> nach.
MENU_PAGE_SIZE = 10
# Obergrenze der Seiten je Menü, weit über dem längsten bekannten Menü.
MENU_SEITEN_MAX = 50

# Antworten, mit denen eine Steuerung einen Abruf abbricht, der kurz danach gelingt.
GATEWAY_FEHLER = frozenset({502, 503, 504})
MENU_WIEDERHOLUNGEN = 3
MENU_WIEDERHOLPAUSE_S = 2.0
# Ein Schreibvorgang mit Gateway-Fehler wird mit wachsender Pause wiederholt.
SCHREIB_WIEDERHOLUNGEN = 2
SCHREIB_WIEDERHOLPAUSE_S = 3.0
# Zeitfenster (s) je Schreibversuch. Ein Schreiben trägt einen Wert, nicht hundert wie ein
# Menü; das Fenster der Sitzung (`ANFRAGE_TIMEOUT`) hielte Dienstaufrufe zwei Minuten auf.
SCHREIB_TIMEOUT = 20
# Höchste Pause in langsamen Takten, bevor eine Strukturänderung erneut einliest.
STRUKTUR_WARTETAKTE_MAX = 16
# Ein gelesener Wert mit Gateway-Fehler wird einmal nachgefragt; die kurze Pause hält den Takt.
# Nicht nach 504: Das Gerät antwortete nicht, und der Webserver sucht dann selbst nach Geräten.
LESE_WIEDERHOLBAR = frozenset({502, 503})
LESE_WIEDERHOLUNGEN = 1
LESE_WIEDERHOLPAUSE_S = 1.0

# Nach einem Adresswechsel: je (Eintrag, neue Adresse) die alte, deren Befund-Archiv umzieht.
BEFUND_UMZUG = f"{DOMAIN}_befund_umzug"


# Timeout (s) für die einmalige Erstinitialisierung (Discovery + Metadaten
# aller Datenpunkte inkl. Serviceebene). Bewusst großzügig, da getrennt vom
# schnellen zyklischen Poll-Timeout.
INIT_TIMEOUT = 240

# Zeitfenster (s) für einen zyklischen Abruf. Der erste nach dem Start ist der
# größte: Ohne Werte ist jede Poll-Klasse fällig, auch die trägen. Auf einer
# langsamen Anlage braucht er deshalb ein weiteres Fenster als der Takt danach.
ABRUF_TIMEOUT = 30
ERSTABRUF_TIMEOUT = 180

# Zeitfenster (s) für eine einzelne Anfrage. Ohne eigene Grenze wartet aiohttp
# fünf Minuten auf einen Knoten, der annimmt und dann schweigt. Großzügig
# bemessen: Eine Menü-Ebene liefert bis zu hundert Datenpunkte auf einmal.
ANFRAGE_TIMEOUT = 120
VERBINDUNG_TIMEOUT = 10

# Abstand, den der Abruf zum Zeitfenster hält. Er hört von selbst auf, sobald
# das Budget aufgebraucht ist, und nimmt den Rest in den nächsten Durchlauf
# mit. Ein abgebrochener Abruf dagegen verliert alles Gelesene und stellt
# denselben Durchlauf unverändert wieder an.
ABRUF_RESERVE = 5

# Persistenter Discovery-Cache (überlebt HA-Neustart -> schneller Start).
DISCOVERY_STORE_VERSION = 1
# Cache nach dieser Zeit verwerfen und neu erkennen (fängt geänderte Anlagen ab).
DISCOVERY_MAX_AGE_DAYS = 30

# Wann ein Erkennungslauf als misslungen gilt: Findet er deutlich weniger als
# der bekannte Stand, schwächelt die Steuerung – der alte Stand bleibt stehen.
# Unterhalb der Mindestzahl ist der Vergleich sinnlos, dort zählt jeder Wert.
ERKENNUNG_MIN_ANTEIL = 0.8
ERKENNUNG_MIN_DATENPUNKTE = 20

# Function types (fctType) as reported by /api/1.0/lookup/1
FCT_CLIMATE = 14  # Heizkreis (UML+ / UMLZ)
FCT_HEIZKREIS_INFINITY = 1  # Heizkreis (Infinity PLUS)
# Heizkreise, die ein Thermostat bekommen: Beide Baureihen führen dieselben
# Adressen für Raumtemperatur, Sollwert, Betriebswahl und befristete Vorgabe.
FCT_CLIMATE_TYPES = frozenset({FCT_CLIMATE, FCT_HEIZKREIS_INFINITY})
# Der LON-Adressraum eines Knotens. Er meldet sich als Funktion `NV's` ohne
# Funktionstyp; die Steuerung deutet dort die Adresse um (der Member ist der
# `nvIndex`, die Gruppe fällt weg). Deshalb läuft er nicht durch die
# gewöhnliche Erkennung, sondern über einen eigenen Weg.
FCT_NV = -1
FCT_BOILER_SWITCH = 15  # Umschaltung Automatikkessel/Festbrennstoff/Puffer
FCT_BUFFER = 16  # B-PLMi Pufferspeicher
FCT_ZSP = 20  # ZSP Pumpen-/Relaismodul (Pumpe, ext. Wärmeanforderung, Sammelalarm)
FCT_PUROWIN = 25  # PuroWIN Hackgutkessel
FCT_BIOWIN = 9  # BioWIN Pelletskessel

# Legacy names kept for compatibility
CLIMATE_FUNCTION_TYPE = FCT_CLIMATE
HEATER_FUNCTION_TYPE = 9

# ---------------------------------------------------------------------------
# Auswahltabellen, die von der Geräte-Datenbank abweichen
#
# **Normalerweise steht hier nichts.** Die Tabellen kommen aus
# `device_db.json`, erzeugt aus den offiziellen Windhager-Dateien. Eine
# Tabelle zusätzlich von Hand hier zu führen heißt zwei Quellen für dieselbe
# Auskunft; die laufen irgendwann auseinander, und welche dann gilt, sieht man
# dem Code nicht an.
#
# Was hier einzutragen ist: eine Tabelle, deren Text an der **echten Anlage**
# nachweislich anders lautet als in der Herstellerdatei. Sie geht der
# erzeugten dann vor (`entity._enum_map`, `client._apply_metadata`). Mit
# Begründung, sonst wandert sie beim nächsten Aufräumen wieder hinaus.
#
# Schlüssel sind "gn/mn", die Werte ganzzahlig: Echte Auswahllisten haben
# Lücken (Betriebswahl Puffer `20/15` kennt keine 5).
# ---------------------------------------------------------------------------
ENUMS: dict[str, dict[int, str]] = {}

# Zustände mit festem Schlüssel statt Text; Home Assistant übersetzt sie über `translation_key`.
# Automationen greifen so in jeder Sprache.
ZUSTANDSSCHLUESSEL: dict[str, tuple[str, dict[int, str]]] = {
    "39/59": (
        "zufuehrsystem",
        {0: "direktschnecke", 1: "saugzufuehrung_hackgut", 2: "saugzufuehrung_pellets"},
    ),
    "39/76": ("vorratsbehaelter", {0: "fehler", 1: "leer", 2: "teilgefuellt", 3: "voll"}),
    # Das erste Byte setzt der Kessel; es wählt die Hauptanzeige des Bediengeräts.
    "20/108": (
        "betriebszustand",
        {
            0x00: "ausgeschaltet",
            0x01: "abschaltvorgang",
            0x10: "kein_sonderbetrieb",
            0x20: "handbetrieb",
            0x30: "kaminkehrer",
            0x40: "aktorentest",
            0x41: "aktorentest_vorbereitung",
            0x50: "inbetriebnahme",
            0x51: "inbetriebnahme_vorbereitung",
            0x80: "grundeinstellungen",
        },
    ),
}
# Zustände, die als Hexadezimaltext gemeldet werden und deren erstes Byte zählt.
ZUSTAND_IM_ERSTEN_BYTE: frozenset[str] = frozenset({"20/108"})

# Byte 1 von `20/108`: Das untere Halbbyte nennt die Betriebsweise, Bit 0x10 die laufende
# Brennstoffzuführung. Andere Werte des Halbbytes haben keinen Text.
BETRIEBSWEISE: dict[int, str] = {
    0: "mit_lastkorrektur",
    1: "ohne_lastkorrektur",
    6: "festbrennstoff_pufferbetrieb",
}
BRENNSTOFFZUFUEHRUNG = 0x10

# Byte 2 und 3 von `20/108`: die Brennerphase.
BRENNERPHASEN: dict[int, str] = {
    0x0000: "gesperrt_standby",
    0x0001: "gesperrt_bediengeraet",
    0x0002: "gesperrt_streikbetrieb",
    0x0003: "gesperrt_in_phase",
    0x0004: "brennraumtuer_offen",
    0x0010: "ausgeschaltet_in_phase",
    0x0020: "aktorentest_in_phase",
    0x0030: "inbetriebnahme_in_phase",
    0x0100: "waermeerzeuger_einschalten",
    0x0110: "selbsttest",
    0x0111: "referenzfahrt",
    0x0120: "waermeerzeuger_ausschalten",
    0x0130: "warten_auf_lambdasonde",
    0x0210: "standby",
    0x0220: "standby_mit_anforderung",
    0x0230: "verkleidungstuer_offen",
    0x0300: "brenner_einschalten",
    0x0310: "vorwaermen",
    0x0320: "vorspuelen",
    0x0330: "zuendung",
    0x0331: "primaerzuendung",
    0x0332: "sekundaerzuendung",
    0x0340: "anheizen",
    0x0341: "anheizabbruch",
    0x0350: "flammenstabilisierung",
    0x0400: "brenner_in_betrieb",
    0x0410: "zwangskleinlast",
    0x0420: "modulationsbetrieb",
    0x0421: "modulation_feste_leistung",
    0x0422: "modulation_entaschung",
    0x0430: "zwangsgrosslast",
    0x0510: "ausbrand",
    0x0511: "primaerausbrand",
    0x0512: "sekundaerausbrand",
    0x0513: "reinigungsausbrand",
    0x9900: "stoerung",
    0x9901: "stoerabschaltung",
    0x9902: "notabschaltung",
    0x9903: "stoerabschaltung_stb",
    0x9904: "stoerabschaltung_schieber",
}

# ---------------------------------------------------------------------------
# Declarative entity definitions per function type.
#
# Each entry:
#   oid:    OID suffix relative to "/1/<node>/<fct>" (always starts with /)
#   name:   Display name (German, like the InfoWIN Touch display)
#   platform: temperature | sensor | enum_sensor | string_sensor |
#             binary_sensor | select | number | switch
# Optional keys:
#   unit, state_class, device_class, enum (key into ENUMS),
#   min/max/step (number), category ("diagnostic"/"config"), icon
#
# min/max/step values originate from the Windhager Betreiberebene
# (verified against connect.windhager.com and the local device).
# ---------------------------------------------------------------------------

# Zähler, die Läufe zählen – Bezugspunkt für „seit Start" –, und die Betriebsart
# ihrer Läufe nach dem Herstellernamen; None zählt jeden Lauf. Angegeben als
# Datenpunktkennung des Herstellers (`gn/mn`), nicht als Baureihe.
STARTZAEHLER: dict[str, str | None] = {
    "2/80": None,  # Anzahl der Brennerstarts
    "52/56": None,  # Anzahl Starts (Wärmepumpe)
    "52/49": "heizen",  # Anzahl Starts Heizen
    "52/57": "kuehlen",  # Anzahl Starts Kühlen
}

# Betriebsart der Zählerstände der Wärmepumpe, wie der Herstellername sie nennt.
ZAEHLER_BETRIEBSART: dict[str, str] = {
    "52/50": "heizen",  # Betriebsstunden Heizen
    "52/59": "heizen",  # Wärmemenge Heizen
    "52/52": "warmwasser",  # Betriebsstunden Warmwasser
    "52/61": "warmwasser",  # Wärmemenge Warmwasser
    "52/54": "kuehlen",  # Betriebsstunden Kühlen
    "52/63": "kuehlen",  # Energiemenge Kühlen
}

# Tageswerte, die die Anlage selbst führt. Sie bekommen keine Ableitung, und
# ihr Gesamtzähler bekommt kein zweites „heute" daneben.
TAGESZAEHLER: dict[str, str] = {
    "52/50": "52/51",  # Betriebsstunden Heizen -> … heute
    "52/52": "52/53",  # Betriebsstunden Warmwasser -> … heute
    "52/54": "52/55",  # Betriebsstunden Kühlen -> … heute
    "52/59": "52/60",  # Wärmemenge Heizen -> … heute
    "52/61": "52/62",  # Wärmemenge Warmwasser -> … heute
    "52/63": "52/64",  # Energiemenge Kühlen -> … heute
}
# Dieselbe Auskunft als Menge: Ist dieser Datenpunkt selbst schon ein Tageswert?
TAGESWERTE = frozenset(TAGESZAEHLER.values())

# Welche Betriebszustände als Lauf gelten, je Zustandstabelle und als
# **Zahlen**: Beschriftungen wechseln mit Sprache und Baureihe, die Codes
# nicht. Ohne Eintrag entsteht keine Betriebsdauer – geraten wird nichts.
_WP_LAUF = frozenset({4, 5, 6, 7, 8, 9})

LAUFPHASEN: dict[str, frozenset[int]] = {
    # Kessel: Vorspülen bis Modulation, Anheizen, Schichtladung, Ausbrand.
    "2/1": frozenset({5, 6, 7, 8, 15, 16, 17}),
    # Wärmepumpe und Kaskadenstufe: Heizen, Kühlen, Abtauen, Silentmode.
    "50/6": _WP_LAUF,
    # E-Heizung der AeroWIN DELUXE: Sie läuft nur bei 4, so wertet es auch der Touch.
    "56/6": frozenset({4}),
    # Wärmepumpenmodul: Vorwärmen zählt zum Lauf, Pausenzeit nicht.
    "50/70": frozenset({3, 4, 5, 6}),
    "59/17": frozenset({1}),
}

# Welchen Stundenzähler die Laufzeit aus dem Zustand ersetzt, je
# Zustandstabelle. Nur diesen: Ein Wartungszähler auf demselben Gerät zählt
# etwas anderes und behält seine Ableitung.
_WP_STUNDEN = frozenset({"52/50", "52/52", "52/54"})

LAUFZEIT_ERSETZT: dict[str, frozenset[str]] = {
    "2/1": frozenset({"2/81"}),
    "50/6": _WP_STUNDEN,
}

# Eigene Namen der Laufzeit, wo die Phase nicht die Wärmepumpe selbst beschreibt.
LAUFZEIT_NAMEN: dict[str, dict[str, str]] = {
    "56/6": {"laufzeit": "Laufzeit E-Heizung Zyklus", "laufzeit-heute": "Laufzeit E-Heizung heute"},
}


# Gerätewissen je Baureihe steht in `geraete/`, ein Modul je Funktionstyp.
# Hier stehen nur die Namen, unter denen der Rest der Integration es liest.
EXTRA_OIDS_BY_FCT: dict[int, tuple[str, ...]] = geraete.EXTRA_OIDS
FCT_ENTITY_MAP: dict[int, list[dict]] = geraete.ENTITAETEN
SCHALTPUNKTE: tuple[dict[str, object], ...] = geraete.SCHALTPUNKTE
VERBRAUCHER_ABSTAND: tuple[dict[str, object], ...] = geraete.VERBRAUCHER_ABSTAND
ROLLEN_FILTER: dict[int, dict[str, object]] = geraete.ROLLEN_FILTER
NUR_BUS_JE_FCT: dict[int, tuple[str, ...]] = geraete.NUR_BUS


# Welche Funktions-Ids an einem Knoten geprüft werden, der in `GET /1` keine
# gewöhnliche Funktion meldet. Bei einem Kessel ist es die 0; mehr zu prüfen
# hieße raten, und jeder Versuch kostet eine Anfrage an eine träge Steuerung.
FCT_IDS_UNGEMELDET: tuple[int, ...] = (0,)

# Wieviele Adressen einer kuratierten Tabelle mindestens zutreffen müssen,
# damit sie als Fingerabdruck zählt.
#
# **Ohne diese Schwelle gewinnt die kleinste Tabelle.** Der Typ einer nicht
# gemeldeten Funktion wird über den Anteil ihrer Adressen bestimmt, die sich
# wiederfinden. Eine Tabelle mit drei Einträgen erreicht schon bei zwei
# Treffern zwei Drittel – mehr als eine große Tabelle je erreicht, und ein
# Heizkreis wäre als Pumpenmodul erkannt worden. Umgekehrt reicht die reine
# Trefferzahl nicht: An einem BioWIN treffen mehr PuroWIN-Adressen zu als
# BioWIN-Adressen, weil die PuroWIN-Tabelle dreimal so groß ist.
FINGERABDRUCK_MIN_TREFFER = 5

# Fehler-/Meldetexte (aus Windhager ErrorTexte, lang=de)
ERROR_TEXTS: dict[int, str] = {
    1: "Primärluftklappe blockiert oder defekt.",
    3: "Sekundärluftklappe blockiert oder defekt.",
    5: "Entaschung / Rostrüttelung defekt oder steckt. Brennertopf reinigen.",
    6: "Motor Förderschnecke defekt",
    8: "Heizflächenreinigung defekt. Heizflächenreinigung überprüfen.",
    15: "Netzspannung nicht vorhanden",
    16: "Saugzuggebläse defekt. Gebläserad und Gebläsekasten reinigen.",
    17: "Saugzuggebläse steckt. Gebläserad reinigen.",
    18: "Saugzuggebläse instabil",
    37: "Klappe Pelletszuführung öffnet nicht. Klappe in Zuführeinheit überprüfen.",
    40: "Absperreinheit defekt. Absperreinheit der Pelletszuführung öffnet oder schließt nicht.",
    41: "Schalter Deckel Vorratsbehälter defekt",
    42: "Relais Saugturbine defekt. Netzstecker am Kessel abstecken.",
    57: "Brennerstörung",
    62: "Zuluftklappe defekt bzw. öffnet nicht. Klappe überprüfen.",
    71: "Sicherheits-/Notschalter offen",
    76: "Kesselfühler defekt. Kesselfühler und Anschlüsse prüfen.",
    78: "Thermocontrolfühler defekt",
    88: "O2-Sonde defekt. O2-Sonde und Anschlüsse überprüfen.",
    89: "O2-Sonde Heizung defekt",
    101: "TWE-Fühler defekt",
    103: "Kessel-Fühler defekt",
    104: "TPE-Fühler defekt",
    105: "TPA-Fühler defekt",
    107: "Saugzuggebläse steckt. Gebläserad reinigen.",
    114: "Weichen-/Pufferfühler defekt",
    115: "ZSK Kesselfühler defekt",
    128: "Keine Flammenbildung im Regelbetrieb. Kessel und Brenner reinigen.",
    129: "Maximale Ausbrandzeit überschritten",
    130: "Brennraumtemperatur zu gering",
    133: "Sicherheitstemperatur Abschaltung. Anlage und Fülldruck überprüfen.",
    135: "Übertemperatur am Schneckenrohr",
    144: "Sicherheitseinrichtung unterbrochen",
    155: "Wassermangelsicherung hat angesprochen. Anlagendruck überprüfen.",
    156: "Kein Unterdruck im Brennraum bzw. Sensor defekt.",
    171: "Maximale Anheizzeit überschritten. Brennertopf reinigen.",
    186: "Keine Kommunikation mit MES Modul",
    187: "Keine Kommunikation mit Feuerungsautomat",
    188: "Interner Fehler",
    189: "Keine Kommunikation mit Zusatzprint",
    191: "GAS-FA meldet Störung",
    194: "Keine Kommunikation mit einem Wärmeerzeuger",
    195: "Brennraumtür im Betrieb geöffnet",
    206: "Überwachung der Förderschnecke defekt",
    208: "Heizflächenreinigung defekt",
    226: "Keine Flammenbildung beim Zünden. Zündvorgang nicht erfolgreich",
    238: "Zuführung saugt keine Pellets an. Vorrat im Lagerraum und Zuführschlauch überprüfen.",
    239: "Sondenumschaltung defekt. Umschalteinheit überprüfen.",
    240: "Absperreinheit Pelletszuführung offen. Absperreinheit schließt nicht.",
    241: "Deckel Vorratsbehälter offen. Deckel schließen.",
    266: "Fülltürschalter schaltet nicht. Nicht mehr einheizen.",
    268: "Verkleidungstürschalter defekt",
    281: "Abgastemperaturfühler defekt",
    296: "Vorlauffühler defekt",
    297: "Sollwert wird nicht erreicht",
    299: "RT-Fühler defekt",
    300: "WW-Fühler defekt",
    320: "Notbetrieb! Reinigung",
    321: "Notbetrieb! Hauptreinigung",
    322: "Aschebox entleeren, Brennraum und Brennertopf reinigen.",
    324: "Wartung. Die Wartung ist Voraussetzung für die Gerätegarantie.",
    330: "Brennraumtemperatur zu gering. Hauptreinigung durchführen.",
    345: "Brennraumtür offen. Brenner gesperrt.",
    356: "Brennraumdruck nicht stabil",
    372: "Anheizauswertung: zu geringe Brennkammertemperatur beim Anheizen.",
    373: "Zu geringe Leistungsabnahme beim Anheizen.",
    374: "Anheizabbruch",
    375: "Anheizen bei zu hoher Kesseltemperatur",
    381: "Vorratsbehälter leer. Zeitprogramm sperrt Zuführung. Freigabezeit in Betreiberebene ändern.",
    382: "Klappe oder Schalter im Vorratsbehälter defekt.",
    387: "Fehler Kommunikation Feuerungsautomat. Reset-Taste mind. 5 s drücken.",
    390: "Notbetrieb! Kessel und Brenner reinigen. Reinigung bestätigen.",
    393: "Fehlermeldung E1",
    395: "Brennraum- oder Aschetür offen.",
    396: "Verkleidungstür schließen.",
    438: "Eine Zone im Lagerraum ist leer. Vorrat im Lagerraum überprüfen.",
    496: "Anlagen-Frostschutz aktiv",
    499: "Raum-Frostschutz aktiv",
    500: "WW-Frostschutz aktiv",
    504: "TP/TW Frostschutz aktiv",
    520: "Reinigung: Aschelade entleeren, Asche unter Nachheizfläche entfernen. Thermocontrolfühler reinigen.",
    521: "Hauptreinigung entsprechend der Bedienungsanleitung durchführen.",
    522: "Reinigung: Aschebox entleeren, Brennraum und Brennertopf reinigen.",
    523: "Hauptreinigung entsprechend der Bedienungsanleitung durchführen.",
    524: "Wartung. Die Wartung ist Voraussetzung für die Gerätegarantie.",
    581: "Vorratsbehälter ist fast leer. Pellets/Brennstoff nachfüllen.",
    582: "Vorratsbehälter ist leer. Nachfüllen. Brenner wird gesperrt.",
    590: "Kessel und Brenner reinigen. Reinigung bestätigen.",
    591: "Vorsicht beim Öffnen der Fülltür. Fülltür mind. 15 s anlüften.",
    595: "Tür offen",
}
