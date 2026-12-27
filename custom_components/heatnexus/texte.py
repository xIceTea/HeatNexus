"""Oberflächentexte in der gewählten Sprache.

Der deutsche Text ist zugleich der Schlüssel; ein fehlender Eintrag fällt auf
Deutsch zurück. Die Datenpunktnamen kommen aus `geraetetexte.py`.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
import json
import logging
from pathlib import Path
import re

from .const import CONF_SPRACHE, CONF_SPRACHE_ANLAGE, DOMAIN, SPRACHE_WIE_HEATNEXUS
from .geraetetexte import SPRACHE_AUTO, SPRACHEN, sprache_aufloesen

_LOGGER = logging.getLogger(__name__)

ORDNER = Path(__file__).parent / "sprachen"
UEBERSETZUNGEN = Path(__file__).parent / "translations"
QUELLSPRACHE = "de"
RUECKFALL = "en"


@lru_cache(maxsize=4)
def _laden(sprache: str) -> dict[str, str]:
    """Wörterbuch einer Sprache; unlesbares oder fehlendes ergibt nichts.

    `vorladen` füllt den Zwischenspeicher im Executor; danach liest die
    Ereignisschleife nur noch aus dem Speicher.
    """
    datei = ORDNER / f"{sprache}.json"
    try:
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        _LOGGER.warning("Wörterbuch %s ist unlesbar; Texte bleiben deutsch", datei.name)
        return {}
    return inhalt if isinstance(inhalt, dict) else {}


@lru_cache(maxsize=4)
def _zustaende_laden(sprache: str) -> dict[str, dict[str, str]]:
    """Zustandstexte je `translation_key` aus `translations/`; fehlt die Sprache, die englischen."""
    datei = UEBERSETZUNGEN / f"{sprache}.json"
    if not datei.is_file():
        datei = UEBERSETZUNGEN / f"{RUECKFALL}.json"
    try:
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _LOGGER.warning("Übersetzung %s ist unlesbar; Zustände folgen Home Assistant", datei.name)
        return {}
    arten = inhalt.get("entity", {}) if isinstance(inhalt, dict) else {}
    return {
        schluessel: dict(eintrag["state"])
        for art in arten.values()
        for schluessel, eintrag in art.items()
        if isinstance(eintrag, dict) and isinstance(eintrag.get("state"), dict)
    }


# `39/76` Vorratsbehälter: Im Panel steht der Name schon daneben, der Zustand der Entität nennt ihn noch einmal.
BEHAELTERSTAND = {
    "fehler": "Fehler",
    "leer": "Leer",
    "teilgefuellt": "Teilgefüllt",
    "voll": "Voll",
}


@lru_cache(maxsize=4)
def _namen_laden(sprache: str) -> dict[tuple[str, str], str]:
    """Entitätsnamen je Plattform und `translation_key` aus `translations/`, ohne Rückfall."""
    datei = UEBERSETZUNGEN / f"{sprache}.json"
    try:
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        _LOGGER.warning("Übersetzung %s ist unlesbar; Namen folgen Home Assistant", datei.name)
        return {}
    arten = inhalt.get("entity", {}) if isinstance(inhalt, dict) else {}
    return {
        (art, schluessel): eintrag["name"]
        for art, eintraege in arten.items()
        for schluessel, eintrag in eintraege.items()
        if isinstance(eintrag, dict) and isinstance(eintrag.get("name"), str)
    }


def vorladen() -> None:
    """Alle Wörterbücher und Zustandstexte einlesen; blockiert, gehört in den Executor."""
    for sprache in SPRACHEN:
        if sprache != QUELLSPRACHE:
            _laden(sprache)
        _zustaende_laden(sprache)
        _namen_laden(sprache)


class NameInSpracheDesEintrags:
    """Eigene Entitäten mit `translation_key` heißen in der Sprache ihres Eintrags wie die Datenpunkte.

    Home Assistant nähme die Systemsprache; ein eigener `_attr_name` geht vor.
    """

    @property
    def name(self):
        plattform = getattr(self, "platform", None)
        hass = getattr(self, "hass", None)
        schluessel = getattr(self, "translation_key", None)
        if hasattr(self, "_attr_name") or None in (plattform, hass, schluessel):
            return super().name
        sprache = sprache_des_eintrags(hass, getattr(plattform, "config_entry", None))
        return _namen_laden(sprache).get((plattform.domain, schluessel)) or super().name

    @property
    def suggested_object_id(self):
        """Die entity_id entsteht wie bei `Entity` aus der englischen Übersetzung, nicht aus `name`."""
        daten = getattr(self, "platform_data", None) or getattr(self, "platform", None)
        uebersetzungen = getattr(daten, "object_id_platform_translations", None)
        if uebersetzungen is None:
            return super().suggested_object_id
        from homeassistant.helpers import typing as ha_typing

        # HA 2026.12 benennt die Marke in `Undefined` um; `UNDEFINED` bleibt nur als Altname.
        leer = ha_typing.Undefined if hasattr(ha_typing, "Undefined") else ha_typing.UNDEFINED
        name = self._name_internal(self._object_id_device_class_name, uebersetzungen)
        return None if name is leer else name


def eigene_fassung(sprache: str, text: str) -> str | None:
    """Die Fassung eines Textes im Wörterbuch genau dieser Sprache, ohne Rückfall."""
    return _laden(sprache).get(text) if sprache != QUELLSPRACHE else None


def fuellen(vorlage: str, **werte: object) -> str:
    """Die Platzhalter `{name}` einer Vorlage in einem Durchlauf füllen; unbekannte bleiben stehen."""
    return _PLATZHALTER.sub(lambda t: str(werte[t[1]]) if t[1] in werte else t[0], vorlage)


class Woerterbuch:
    """Übersetzt Oberflächentexte, oder gibt den deutschen zurück."""

    def __init__(self, sprache: str | None) -> None:
        self.sprache = sprache or QUELLSPRACHE
        self._eintraege = {} if self.sprache == QUELLSPRACHE else self._waehlen(self.sprache)

    @staticmethod
    def _waehlen(sprache: str) -> dict[str, str]:
        """Das Wörterbuch der Sprache, über das englische gelegt.

        Wer eine fremde Sprache wählt, versteht die deutsche Quelle in aller
        Regel nicht; was die Sprache nicht führt, erscheint englisch.
        """
        if sprache == RUECKFALL:
            return _laden(RUECKFALL)
        return {**_laden(RUECKFALL), **_laden(sprache)}

    def __call__(self, text: str) -> str:
        """Kurzform für die Übersetzung eines Textes."""
        return self._eintraege.get(text, text)

    def satz(self, text: str) -> str:
        """Einen fertigen Satz übersetzen, auch mit Werten darin; Unbekanntes bleibt deutsch.

        Die Werte eines Musters werden selbst nachgeschlagen: „{grund} Pausiert bis {zeit}.“
        """
        if not self._eintraege or not text:
            return text
        if text in self._eintraege:
            return self._eintraege[text]
        for suche, namen, fremd in _muster(self.sprache):
            if (treffer := suche.match(text)) is None:
                continue
            werte = zip(namen, treffer.groups(), strict=True)
            return fuellen(fremd, **{name: self._wert(name, wert) for name, wert in werte})
        return text

    def _wert(self, name: str, wert: str) -> str:
        """Ein Wert im Satz, übersetzt und mit dem Dezimalzeichen der Sprache."""
        if name in EIGENNAMEN and not _DEZIMALZAHL.fullmatch(wert):
            return wert
        wert = self.satz(wert)
        if self.sprache in DEZIMALPUNKT:
            wert = _DEZIMALKOMMA.sub(".", wert)
        return wert

    def __bool__(self) -> bool:
        """Wahr, sobald es etwas zu übersetzen gibt."""
        return bool(self._eintraege)

    @property
    def zustaende(self) -> dict[str, dict[str, str]]:
        """Zustandstexte eigener Entitäten in dieser Sprache, je `translation_key`.

        Home Assistant beschriftet Zustände in der Sprache des Nutzers; das Panel folgt dieser hier.
        """
        behaelter = {zustand: self.satz(text) for zustand, text in BEHAELTERSTAND.items()}
        return {**_zustaende_laden(self.sprache), "vorratsbehaelter": behaelter}

    @property
    def fuer_frontend(self) -> dict[str, str]:
        """Was die Oberfläche im Browser selbst übersetzen muss.

        Eine Kopie: Das Wörterbuch liegt im Zwischenspeicher und darf von
        keinem Aufrufer verändert werden.
        """
        return dict(self._eintraege)


# Sprachen, die Dezimalzahlen mit Punkt schreiben; die übrigen behalten das Komma.
DEZIMALPUNKT = frozenset({"en"})
_DEZIMALKOMMA = re.compile(r"(?<=\d),(?=\d)")
# Platzhalter mit eigenen Namen des Nutzers; ein Raum „Heizung“ bleibt so stehen. `raum` trägt auch Temperaturen.
EIGENNAMEN = frozenset({"namen", "raum"})
_DEZIMALZAHL = re.compile(r"[−-]?\d+,\d+")

# Sätze mit Zahlen stehen als Muster im Wörterbuch: „Sonnentag – {soll} °C bis {zeit}.“
_PLATZHALTER = re.compile(r"\{(\w+)\}")
# Kürzere feste Anteile trügen zu wenig, um einen Satz sicher zu erkennen.
MUSTER_MIN_ZEICHEN = 6
SCHMAL = chr(0x202F)


def als_daten(text: str | None) -> str | None:
    """Ein Anzeigetext für Zustand, Attribut oder Ereignis: vor der Einheit ein normales Leerzeichen.

    Vorlagen und Automationen vergleichen solche Texte; das schmale Leerzeichen bleibt der Anzeige.
    """
    return text.replace(SCHMAL, " ") if text else text


@lru_cache(maxsize=4)
def _muster(sprache: str) -> tuple[tuple[re.Pattern[str], tuple[str, ...], str], ...]:
    """Die Einträge mit Platzhaltern als Suchmuster, der längste feste Anteil zuerst."""
    gefunden = []
    for deutsch, fremd in Woerterbuch._waehlen(sprache).items():
        teile = _PLATZHALTER.split(deutsch)
        namen = tuple(teile[1::2])
        fest = "".join(teile[0::2])
        if not namen or len(fest.strip()) < MUSTER_MIN_ZEICHEN:
            continue
        suche = "".join(re.escape(t) if i % 2 == 0 else "(.+?)" for i, t in enumerate(teile))
        # Gespeicherte Protokolleinträge können vor der Einheit ein normales Leerzeichen tragen.
        suche = suche.replace(SCHMAL, f"[ {SCHMAL}]")
        gefunden.append((len(fest), re.compile(suche + r"\Z", re.DOTALL), namen, fremd))
    gefunden.sort(key=lambda eintrag: -eintrag[0])
    return tuple((suche, namen, fremd) for _, suche, namen, fremd in gefunden)


# Felder der Nutzlast, die Klartext für den Betrachter tragen. Was nicht im
# Wörterbuch steht – Namen von Anlagenteilen etwa – bleibt unverändert.
TEXTFELDER = frozenset(
    {
        "titel",
        "untertitel",
        "frage",
        "titel_abbrechen",
        "frage_abbrechen",
        "hilfe",
        "hinweis",
        "beschriftung",
        "suchwoerter",
    }
)

# Dieselben Felder in der Lovelace-Konfiguration des Dashboards.
LOVELACE_FELDER = frozenset(
    {
        "title",
        "name",
        "heading",
        "text",
        "confirmation_text",
        "content",
        "titel_bild",
        "titel_liste",
    }
)


def uebersetze_baum(daten, woerterbuch: Woerterbuch, felder=TEXTFELDER):
    """Die Textfelder einer fertigen Nutzlast übersetzen.

    Läuft einmal über das Ergebnis statt die Sprache durch jede Funktion zu
    reichen. Unbekannte Texte bleiben stehen.
    """
    if not woerterbuch:
        return daten
    if isinstance(daten, dict):
        return {
            k: woerterbuch.satz(v)
            if k in felder and isinstance(v, str)
            else uebersetze_baum(v, woerterbuch, felder)
            for k, v in daten.items()
        }
    if isinstance(daten, list):
        return [uebersetze_baum(e, woerterbuch, felder) for e in daten]
    return daten


def _wahl(eintrag, schluessel: str) -> str | None:
    """Eine gespeicherte Sprachwahl; nur echte Zeichenketten zählen."""
    wert = (getattr(eintrag, "options", None) or {}).get(schluessel)
    return wert if isinstance(wert, str) and wert else None


def _ha_sprache(hass) -> str | None:
    """Die Systemsprache von Home Assistant, sofern bekannt."""
    sprache = getattr(getattr(hass, "config", None), "language", None)
    return sprache if isinstance(sprache, str) else None


def gemeinsame_sprache(hass) -> str:
    """Die Sprache von HeatNexus: Rahmen der Oberfläche, Dashboard, Automatik.

    Gelesen aus den Optionen, nicht aus den Laufzeitdaten: Die Oberfläche
    entsteht auch, während ein Eintrag noch lädt.
    """
    if not hass.config_entries.async_entries(DOMAIN):
        return QUELLSPRACHE
    return sprache_aufloesen(gemeinsame_wahl(hass), _ha_sprache(hass))


def woerterbuch_der_einrichtung(hass) -> Woerterbuch:
    """Das Wörterbuch, bevor es einen Eintrag gibt: Dann gilt die Sprache von Home Assistant."""
    return Woerterbuch(sprache_aufloesen(gemeinsame_wahl(hass), _ha_sprache(hass)))


def gemeinsame_wahl(hass) -> str:
    """Die gespeicherte gemeinsame Wahl („auto", „de" …).

    Sie steht in jedem Eintrag gleich; es zählt der erste, der eine trägt.
    """
    eintraege = hass.config_entries.async_entries(DOMAIN)
    return _bisherige_wahl(next((w for e in eintraege if (w := _wahl(e, CONF_SPRACHE))), None))


def sprache_des_eintrags(hass, eintrag) -> str:
    """Die wirksame Sprache eines Eintrags: seine eigene Wahl, sonst die gemeinsame."""
    eigene = _wahl(eintrag, CONF_SPRACHE_ANLAGE)
    if eigene and eigene != SPRACHE_WIE_HEATNEXUS:
        return sprache_aufloesen(eigene, _ha_sprache(hass))
    return gemeinsame_sprache(hass)


def woerterbuch_des_eintrags(hass, eintrag) -> Woerterbuch:
    """Das Wörterbuch eines Eintrags; `eintrag` darf auch seine Kennung sein."""
    if isinstance(eintrag, str):
        eintrag = hass.config_entries.async_get_entry(eintrag)
    return Woerterbuch(sprache_des_eintrags(hass, eintrag))


def sprache_der_oberflaeche(hass) -> str:
    """Die gemeinsame Sprache; der Name bleibt für bestehende Aufrufer."""
    return gemeinsame_sprache(hass)


def woerterbuch(hass) -> Woerterbuch:
    """Das Wörterbuch für die gemeinsame Sprache."""
    return Woerterbuch(gemeinsame_sprache(hass))


def woerterbuch_zu(objekt) -> Woerterbuch:
    """Das Wörterbuch zum Home Assistant eines Objekts; ohne eines bleibt es deutsch."""
    hass = getattr(objekt, "hass", None)
    return woerterbuch(hass) if hass is not None else Woerterbuch(None)


def woerterbuch_des_koordinators(koordinator) -> Woerterbuch:
    """Das Wörterbuch des Eintrags, zu dem ein Koordinator gehört; ohne Home Assistant deutsch."""
    hass = getattr(koordinator, "hass", None)
    if hass is None:
        return Woerterbuch(None)
    return woerterbuch_des_eintrags(hass, getattr(koordinator, "config_entry", None))


def _bisherige_wahl(wahl) -> str:
    """Eine alte Wahl in heutiger Form: ohne Wahl „auto", entfallene Sprachen englisch."""
    if not isinstance(wahl, str) or not wahl or wahl == SPRACHE_AUTO:
        return SPRACHE_AUTO
    return sprache_aufloesen(wahl, None)


def _bisherige_sprache(wahl) -> str:
    """Die Sprache der Namen vor der gemeinsamen Wahl: ohne Wahl deutsch, „fr"/„it" englisch."""
    if wahl in SPRACHEN:
        return wahl
    return "en" if wahl in ("fr", "it") else QUELLSPRACHE


def sprachwahl_umstellen(
    optionen: list[Mapping], ha_sprache: str | None = None
) -> list[dict | None] | None:
    """Neue Optionen je Eintrag, `None` wo nichts zu schreiben ist; schon umgestellt: `None`.

    Die Wahl des ersten Eintrags wird gemeinsam. Wer anders gewählt hatte, behält es als eigene.
    """
    if not optionen or any(CONF_SPRACHE_ANLAGE in o for o in optionen):
        return None
    gemeinsam = _bisherige_wahl(optionen[0].get(CONF_SPRACHE))
    kuenftig = sprache_aufloesen(gemeinsam, ha_sprache)
    neu = [_umgestellt(alt, gemeinsam, kuenftig) for alt in optionen]
    if all(n is None for n in neu):
        # Die Marke im ersten Eintrag hält einen späteren Start von der Umstellung ab.
        neu[0] = {
            **optionen[0],
            CONF_SPRACHE: gemeinsam,
            CONF_SPRACHE_ANLAGE: SPRACHE_WIE_HEATNEXUS,
        }
    return neu


def _umgestellt(alt: Mapping, gemeinsam: str, kuenftig: str) -> dict | None:
    """Die Optionen eines Eintrags mit eigener Sprache; `None`, wenn sie dasselbe bedeuten.

    Eine eigene Sprache entsteht aus einer abweichenden Wahl oder wenn `kuenftig` umbenennen würde.
    """
    bisher = _bisherige_wahl(alt.get(CONF_SPRACHE))
    sprache = _bisherige_sprache(alt.get(CONF_SPRACHE))
    abweichend = bisher not in (gemeinsam, SPRACHE_AUTO) or sprache != kuenftig
    eigene = sprache if abweichend else SPRACHE_WIE_HEATNEXUS
    if eigene == SPRACHE_WIE_HEATNEXUS and (CONF_SPRACHE not in alt or bisher == gemeinsam):
        return None
    return {**alt, CONF_SPRACHE: gemeinsam, CONF_SPRACHE_ANLAGE: eigene}
