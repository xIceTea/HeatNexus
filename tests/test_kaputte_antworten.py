"""Veränderte Antworten der Steuerung: Einrichtung, Erkennung und Abruf halten sie aus.

Eine Testanlage wird nachgespielt und je Art der Anfrage jede Antwort verändert. Geprüft wird: keine
unbehandelte Ausnahme, und ein Lauf mit Übersprungenem gelingt nur über einem Stand, den er wiederfindet.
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
            return []
    return ["trotz Übersprungenem ohne Stand gelungen"] if client.uebersprungen else []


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
    """Verdeckt dauerhaft Unlesbares in `/1` nichts Bekanntes, gelingt jeder weitere Lauf."""
    client, spiel, _daten = await _guter_stand(anlage)
    vorher = _merkmale(client)
    spiel.stoerung = ("struktur", _dazu(None))
    await client.async_init(erzwingen=True)
    assert client.uebersprungen
    assert _merkmale(client) == vorher


def _merkmale(client) -> dict[str, tuple]:
    return {d["id"]: (d["type"], d.get("unit"), d["device_name"]) for d in client.devices}


@pytest.mark.parametrize("eintrag", [None, "x", {"nodeId": 99, "functions": [None]}])
async def test_ohne_stand_scheitert_ein_lauf_mit_uebersprungenem(eintrag):
    """Was hinter dem Eintrag steckt, weiß niemand; das Laden scheitert und wird wiederholt."""
    from custom_components.heatnexus.exceptions import CannotConnect

    client, spiel = _client()
    spiel.stoerung = ("struktur", _dazu(eintrag))
    with pytest.raises(CannotConnect) as fehler:
        await client.async_init_basic()
    assert fehler.value.translation_key == "angaben_unlesbar"


@pytest.mark.parametrize("wert", [["m"], {"x": 1}, 7])
async def test_ohne_stand_entsteht_keine_entitaet_ohne_ihre_einheit(wert):
    """Nach den Grunddaten sind die Einheiten der Menüseiten unlesbar; gespeichert würde das bleiben."""
    from custom_components.heatnexus.exceptions import CannotConnect

    ungestoert, _spiel, _daten = await _guter_stand()
    client, spiel = _client()
    await client.async_init_basic()
    grunddaten = _merkmale(client)
    spiel.stoerung = ("menueseite", _feld("unit", lambda _alt: wert))
    with pytest.raises(CannotConnect):
        await client.async_init()
    assert not client.export_discovery()["vollstaendig"]
    assert _merkmale(client) == grunddaten
    spiel.stoerung = None
    await client.async_init(erzwingen=True)
    assert _merkmale(client) == _merkmale(ungestoert)


async def test_neues_mit_unlesbarer_einheit_entsteht_nicht():
    """Kommt mit einer neuen Fassung ein Wert dazu, dessen Einheit unlesbar ist, bleibt er weg."""
    client, spiel, _daten = await _guter_stand()
    neu = next(d for d in client.devices if d["type"] == "sensor" and d.get("unit") == "%")
    client.devices.remove(neu)
    vorher = _merkmale(client)

    def _einheit(d, s):
        return [{**e, "unit": ["%"]} if e.get("OID") == neu["oid"] else e for e in d], s

    spiel.stoerung = ("menueseite", _einheit)
    await client.async_init(erzwingen=True)
    assert client.uebersprungen
    assert _merkmale(client) == vorher


UNGEWERTET = {
    "gesperrt ohne Namen": {"fctId": 9, "fctType": 16, "lock": True},
    "gesperrt ohne Nummer": {"fctType": 16, "lock": True},
    "gesperrt mit Liste": {"fctId": [9], "fctType": [16], "name": 7, "lock": True},
    "unbekannt ohne Namen": {"fctId": 9, "fctType": 999, "lock": False},
    "unbekannt ohne Nummer": {"fctType": 999, "lock": False},
    "Adressraum ohne Namen": {"fctId": 9, "fctType": -1, "lock": False},
}


@pytest.mark.parametrize("funktion", UNGEWERTET.values(), ids=UNGEWERTET)
async def test_an_einer_ungewerteten_funktion_fehlt_nichts(funktion):
    """Sie gilt nie als übersprungen: Einrichtung und Umbau laufen wie ohne sie."""

    def _mit_funktion(d, s):
        return [{**k, "functions": [*k["functions"], funktion]} for k in d], s

    client, spiel = _client()
    spiel.stoerung = ("struktur", _mit_funktion)
    await client.async_init_basic()
    await client.async_init()
    assert not client.uebersprungen
    ungestoert, _spiel, _daten = await _guter_stand()
    assert _merkmale(client) == _merkmale(ungestoert)

    umbau = {"nodeId": 77, "neuronId": "NEU", "functions": []}
    for _takt in range(2):
        await client._struktur_pruefen(_mit_funktion([*spiel.daten["struktur"], umbau], 200)[0])
    assert client.strukturaenderung_abholen()


async def test_eine_null_als_adresse_verdeckt_nichts():
    """Die Erkennung liest die Datenpunkte einzeln; auch eine neue Anlage wird vollständig."""
    ungestoert, _spiel, _daten = await _guter_stand()
    client, spiel = _client()
    spiel.stoerung = ("menueseite", _feld("OID", lambda _alt: 0))
    await client.async_init_basic()
    await client.async_init()
    assert not client.uebersprungen
    assert _merkmale(client) == _merkmale(ungestoert)


@pytest.mark.parametrize("einheit", [["¤/kWh"], {"x": 1}, 7])
async def test_eine_gepflegte_einheit_haelt_eine_unlesbare_aus(einheit):
    """Bei eigener Einheit der Baureihe zählt die der Anlage nicht, auch nicht beim Schreibschutz."""
    from custom_components.heatnexus.geraete import waermepumpe_direkt

    client, _spiel, _daten = await _guter_stand()
    gnmn, erwartet = next(iter(waermepumpe_direkt.EINHEITEN.items()))
    d = client._deskriptor(
        name="Preis", type="number", oid=f"/1/15/0/{gnmn}/0", fct_type=waermepumpe_direkt.FCT_TYPE
    )
    assert client._metadaten_anwenden(d, {"value": "1", "unit": einheit, "writeProt": True})
    assert (d["type"], d["unit"]) == ("sensor", erwartet)
    assert not client.uebersprungen


@pytest.mark.parametrize("einheit", [["°C"], {"x": 1}, 7])
async def test_eine_schreibgeschuetzte_zahl_mit_unlesbarer_einheit_wird_uebersprungen(einheit):
    client, _spiel, _daten = await _guter_stand()
    d = client._deskriptor(name="Soll", type="number", unit="°C", oid="/1/15/0/3/50/0")
    assert not client._metadaten_anwenden(d, {"value": "1", "unit": einheit, "writeProt": True})
    assert client.uebersprungen


async def test_ein_unlesbarer_bausteinname_wird_beim_naechsten_lauf_wieder_gelesen():
    """Auch halb Gelesenes gilt nicht als gelesen, sonst fehlte der Name dauerhaft."""
    client, spiel, _daten = await _guter_stand()
    client.werksbezeichnung = {}
    spiel.daten["endpunkte"]["/api/1.0/nodes"] = [[*NODES, {"nodeId": 16, "device": "x"}], 200]
    for _lauf in range(2):
        await client.async_init(erzwingen=True)
        assert client.uebersprungen
    spiel.daten["endpunkte"]["/api/1.0/nodes"] = [NODES, 200]
    await client.async_init(erzwingen=True)
    assert not client.uebersprungen
    assert client.werksbezeichnung == {"15": "Modul"}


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


@pytest.mark.parametrize("unlesbar", [None, "x", {"nodeId": 16, "neuronId": ["x"]}])
async def test_die_einrichtung_lehnt_einen_unlesbaren_knoten_ab(monkeypatch, unlesbar):
    """Sonst rechnete sie mit der falschen Seriennummer, und die Steuerung entstünde später doppelt."""
    from custom_components.heatnexus import config_flow, formulare

    struktur = Nachspiel(ANLAGE).daten["struktur"]
    antwort = struktur

    async def _get(self, url, semaphore=None):
        return antwort, 200

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", _get)
    gelesen, fehler, _benutzer = await config_flow._anmelden(HOST, "x", 80)
    assert not fehler
    assert formulare.anlagenkennung(gelesen) == formulare.anlagenkennung(struktur)
    antwort = [unlesbar, *struktur[1:]]
    assert (await config_flow._anmelden(HOST, "x", 80))[:2] == (None, "aufbau_unlesbar")


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_die_neuen_meldungen_stehen_in_jeder_sprache(sprache):
    from pathlib import Path

    from custom_components import heatnexus

    datei = Path(heatnexus.__file__).parent / "translations" / f"{sprache}.json"
    texte = json.loads(datei.read_text(encoding="utf-8"))
    assert "{anlage}" in texte["exceptions"]["angaben_unlesbar"]["message"]
    for bereich in ("config", "options"):
        assert "{adresse}" in texte[bereich]["error"]["aufbau_unlesbar"]
