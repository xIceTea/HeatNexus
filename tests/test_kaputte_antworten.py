"""Veränderte Antworten der Steuerung: Einrichtung, Erkennung und Abruf halten sie aus.

Eine Testanlage wird nachgespielt und je Art der Anfrage jede Antwort verändert. Geprüft wird: keine
unbehandelte Ausnahme, und ein Lauf mit Übersprungenem verliert nichts Bekanntes oder scheitert.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging

import pytest

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel, anlagen
from .conftest import requires_ha

pytestmark = requires_ha()

ANLAGE, UMFANG = "uml-puffer", "betreiber"
NODES = [{"nodeId": 15, "device": {"name": "Modul"}}]


def art_von(pfad: str) -> str:
    """Welche Art Anfrage ein Pfad ist; danach richtet sich, welche Antworten verändert werden."""
    pfad = pfad.partition("?")[0]
    if pfad.startswith("/api/1.0/lookup"):
        tiefe = len(pfad[len("/api/1.0/lookup") :].strip("/").split("/"))
        return {1: "struktur", 3: "menuewurzel", 4: "menueseite"}.get(tiefe, "metadaten")
    for anfang, art in (("/api/1.0/datapoint", "wert"), ("/api/1.0/object", "objekt")):
        if pfad.startswith(anfang):
            return art
    return {"deviceinfo": "geraeteinfo", "nodes": "knoten"}.get(pfad.rsplit("/", 1)[-1], "sonst")


class Stoerspiel(Nachspiel):
    """Ein Nachspiel, das die Antworten einer Art verändert."""

    def __init__(self, name: str) -> None:
        """Ohne Störung antwortet es wie das Nachspiel, dazu mit einer Knotenliste."""
        super().__init__(name)
        self.stoerung: tuple | None = None
        self.daten["endpunkte"]["/api/1.0/nodes"] = [NODES, 200]

    def _veraendert(self, pfad: str, daten, status: int):
        if self.stoerung is None:
            return daten, status
        art, veraendern = self.stoerung
        if art_von(pfad) != art:
            return daten, status
        return veraendern(copy.deepcopy(daten), status)

    def antwort(self, url: str):
        return self._veraendert(url.split(HOST, 1)[1], *super().antwort(url))

    def einsetzen(self, client) -> None:
        super().einsetzen(client)

        async def fetch_object(full_oid):
            eintrag = self.daten["objekte"].get(full_oid) or {"data": None, "status": 404}
            pfad = f"/api/1.0/object/{full_oid.strip('/')}"
            try:
                return self._veraendert(pfad, eintrag.get("data"), eintrag["status"])
            except TimeoutError:
                return None, 0

        client.fetch_object = fetch_object


def _zeit(_daten, _status):
    raise TimeoutError


def _erster(wert):
    return lambda d, s: ([wert, *d[1:]] if isinstance(d, list) and d else d, s)


def _dazu(wert):
    return lambda d, s: ([*d, wert] if isinstance(d, list) else d, s)


def _mehrfach(anzahl: int):
    return lambda d, s: (d * anzahl if isinstance(d, list) else d, s)


ANTWORTEN = {
    "401": lambda d, s: (None, 401),
    "404": lambda d, s: (None, 404),
    "409": lambda d, s: ({"code": 409, "reason": "busy"}, 409),
    "502": lambda d, s: (None, 502),
    "HTML oder abgeschnitten": lambda d, s: (None, 200),
    "Fehlerrumpf mit 200": lambda d, s: ({"code": 500, "message": "Internal"}, 200),
    "Zeitüberschreitung": _zeit,
    "Text": lambda d, s: ("Fehler", s),
    "Zahl": lambda d, s: (7, s),
    "leeres Objekt": lambda d, s: ({}, s),
    "leere Liste": lambda d, s: ([], s),
    "Objekt statt Liste": lambda d, s: (
        ({"0": d[0]} if d else {}) if isinstance(d, list) else [d],
        s,
    ),
    "Eintrag null": _erster(None),
    "Eintrag Text": _erster("x"),
    "Eintrag Liste": _erster([]),
    "Eintrag leer": _erster({}),
    "null dazu": _dazu(None),
    "doppelt": _mehrfach(2),
    "sehr lang": _mehrfach(50),
}
FELDER = {
    "struktur": (
        "nodeId",
        "neuronId",
        "functions",
        "fctId",
        "fctType",
        "lock",
        "name",
        "programId",
        "FE01msg",
    ),
    "geraeteinfo": ("device", "version"),
    "knoten": ("nodeId", "device", "name"),
    "menuewurzel": ("id", "count"),
    "menueseite": ("OID", "value", "typeId", "unit", "enum", "minValue", "maxValue", "step"),
    "metadaten": ("OID", "value", "typeId", "unit", "enum", "minValue", "maxValue", "writeProt"),
    "wert": ("OID", "value"),
    "objekt": ("value", "typeId", "weekdays", "switchPoints", "time"),
}
_FEHLT = object()


def _getauscht(wert):
    """Zahl als Text, Text als Zahl, Liste als Objekt und umgekehrt."""
    if isinstance(wert, bool | int | float):
        return str(wert).lower()
    if isinstance(wert, str):
        return int(wert) if wert.lstrip("-").isdigit() else 0
    return {"0": wert} if isinstance(wert, list) else [wert]


FELDWERTE = {
    "fehlt": lambda w: _FEHLT,
    "null": lambda w: None,
    "anderer Typ": _getauscht,
    "Liste": lambda w: [w],
    "Objekt": lambda w: {"x": w},
    "leer": lambda w: "",
    "negativ": lambda w: -1,
    "Unsinn": lambda w: "abc",
}


def _feld(name: str, wie):
    """Das Feld `name` überall in der Antwort verändern, auch in verschachtelten Einträgen."""

    def gehe(d):
        if isinstance(d, list):
            return [gehe(e) for e in d]
        if not isinstance(d, dict):
            return d
        neu = {k: wie(v) if k == name else gehe(v) for k, v in d.items()}
        return {k: v for k, v in neu.items() if v is not _FEHLT}

    return lambda d, s: (gehe(d), s)


def veraenderungen(art: str) -> dict:
    felder = {
        f"{feld} {wie}": _feld(feld, fkt) for feld in FELDER[art] for wie, fkt in FELDWERTE.items()
    }
    return ANTWORTEN | felder


@pytest.fixture(autouse=True)
async def _ohne_pausen(monkeypatch):
    from custom_components.heatnexus.client import menues, transport

    monkeypatch.setattr(menues, "MENU_WIEDERHOLPAUSE_S", 0)
    monkeypatch.setattr(transport, "LESE_WIEDERHOLPAUSE_S", 0)
    # Protokoll und Fehlersuche der Ereignisschleife kosten bei tausenden Läufen die meiste Zeit.
    schleife = asyncio.get_running_loop()
    fehlersuche = schleife.get_debug()
    schleife.set_debug(False)
    logging.disable(logging.WARNING)
    yield
    logging.disable(logging.NOTSET)
    schleife.set_debug(fehlersuche)


def _client(anlage: str = ANLAGE):
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **UMFAENGE[UMFANG])
    spiel = Stoerspiel(anlage)
    spiel.einsetzen(client)
    return client, spiel


async def _guter_stand(anlage: str = ANLAGE):
    """Eine vollständig eingelesene Anlage nach dem ersten Abruf."""
    client, spiel = _client(anlage)
    await client.async_init_basic()
    await client.async_init()
    assert not client.erkennung_unvollstaendig
    return client, spiel, await client.fetch_all()


def _kennungen(client) -> dict[str, str]:
    """Je Kennung die Adresse des Datenpunkts; ohne Adresse steht die Kennung für sich."""
    return {d["id"]: d.get("oid") or d["id"] for d in client.devices}


async def _erlaubt(lauf) -> Exception | None:
    """Einen Lauf abwarten; zurück kommt der Fehler, den der Aufrufer der Integration behandelt."""
    from custom_components.heatnexus.exceptions import CannotConnect, InvalidAuth

    try:
        await lauf
    except (CannotConnect, InvalidAuth, TimeoutError) as fehler:
        return fehler
    return None


async def _abgleich(art: str, veraendern) -> list[str]:
    """Ein voller Erkennungslauf mit veränderten Antworten über einem guten Stand."""
    client, spiel, _daten = await _guter_stand()
    vorher = _kennungen(client)
    spiel.stoerung = (art, veraendern)
    fehler = await _erlaubt(client.async_init(erzwingen=True))
    jetzt = _kennungen(client)
    if fehler is not None:
        return [] if jetzt == vorher else ["nach dem Abbruch gilt nicht der alte Stand"]
    if client.uebersprungen and not vorher.items() <= jetzt.items():
        return [f"verloren: {sorted(vorher.keys() - jetzt.keys())[:3]}"]
    return []


async def _abruf(art: str, veraendern) -> list[str]:
    """Abrufe mit veränderten Antworten, der zweite im langsamen Takt."""
    from custom_components.heatnexus.const import POLL_SLOW

    client, spiel, _daten = await _guter_stand()
    vorher = _kennungen(client)
    spiel.stoerung = (art, veraendern)
    for takt in (client._tick, client._takte()[POLL_SLOW]):
        client._tick = takt
        await _erlaubt(client.fetch_all())
    return [] if _kennungen(client) == vorher else ["die Geräteliste hat sich geändert"]


async def _neu(art: str, veraendern) -> list[str]:
    """Einrichtung, Erkennung und erster Abruf, von Anfang an mit veränderten Antworten."""
    client, spiel = _client()
    spiel.stoerung = (art, veraendern)
    for schritt in (client.async_init_basic, client.async_init, client.fetch_all):
        if await _erlaubt(schritt()) is not None:
            break
    return []


@pytest.mark.parametrize("art", sorted(FELDER))
@pytest.mark.parametrize("ablauf", [_neu, _abgleich, _abruf])
async def test_veraenderte_antworten(ablauf, art):
    maengel = {}
    for name, veraendern in veraenderungen(art).items():
        try:
            if gefunden := await ablauf(art, veraendern):
                maengel[name] = gefunden
        except Exception as fehler:
            maengel[name] = [f"unbehandelt: {fehler!r}"]
    assert not maengel, json.dumps(maengel, ensure_ascii=False, indent=1)


@pytest.mark.parametrize("anlage", anlagen())
async def test_ein_unlesbarer_eintrag_kostet_nur_sich_selbst(anlage):
    """Steht dauerhaft Unlesbares in `/1`, gelingen Einrichtung und jeder weitere Lauf vollständig."""
    ungestoert, _spiel, _daten = await _guter_stand(anlage)
    client, spiel = _client(anlage)
    spiel.stoerung = ("struktur", _dazu(None))
    for lauf in (client.async_init_basic(), client.async_init(), client.async_init(erzwingen=True)):
        await lauf
        assert client.uebersprungen
    assert _kennungen(client) == _kennungen(ungestoert)


@pytest.mark.parametrize("wert", [["m"], {"x": 1}, 7])
async def test_eine_unlesbare_einheit_nimmt_dem_bekannten_nicht_seine(wert):
    client, spiel, _daten = await _guter_stand()
    vorher = {d["id"]: d.get("unit") for d in client.devices}
    spiel.stoerung = ("menueseite", _feld("unit", lambda _alt: wert))
    assert await _erlaubt(client.async_init(erzwingen=True)) is not None
    assert {d["id"]: d.get("unit") for d in client.devices} == vorher


def test_die_einrichtung_liest_jede_struktur():
    """Was der Dialog aus `/1` ableitet, hält jede veränderte Struktur aus."""
    from custom_components.heatnexus import formulare
    from custom_components.heatnexus.client.gemeinsam import struktur_bereinigen

    gut = Nachspiel(ANLAGE).daten["struktur"]
    for name, veraendern in veraenderungen("struktur").items():
        if name == "Zeitüberschreitung":
            continue
        struktur, _uebersprungen = struktur_bereinigen(veraendern(copy.deepcopy(gut), 200)[0])
        for lesen in (
            formulare.energy_pilot_praefix,
            formulare.funktionstypen,
            formulare.anlagenkennung,
            formulare.beschreibe,
        ):
            lesen(struktur)


OHNE_KNOTEN = [[None], [{"nodeId": [1]}], [{"nodeId": 1, "neuronId": ["x"]}], [{}], []]


@pytest.mark.parametrize("antwort", OHNE_KNOTEN)
async def test_eine_struktur_ohne_lesbaren_knoten_richtet_nichts_ein(monkeypatch, antwort):
    from custom_components.heatnexus import formulare
    from custom_components.heatnexus.exceptions import CannotConnect

    async def _get(self, url, semaphore=None):
        return antwort, 200

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", _get)
    with pytest.raises(CannotConnect):
        await formulare.validate_connection(HOST, "x")
    client, spiel = _client()
    spiel.stoerung = ("struktur", lambda _d, s: (antwort, s))
    with pytest.raises(CannotConnect):
        await client.async_init_basic()
