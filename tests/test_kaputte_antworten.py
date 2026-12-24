"""Veränderte Antworten der Steuerung: Einrichtung, Erkennung und Abruf halten sie aus.

Eine Testanlage wird nachgespielt und je Art der Anfrage jede Antwort verändert. Geprüft wird:
keine unbehandelte Ausnahme, kein stiller Verlust, kein neuer Name für einen bekannten Datenpunkt.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging

import pytest

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha

pytestmark = requires_ha()

ANLAGE, UMFANG, KNOTEN = "uml-puffer", "betreiber", "15"
# Dieselbe Anlage, die Funktion /1/16/1 als Energiezähler: Ihre Adressen nennt nur das Menü.
NUR_MENUE = "nur-menue"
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
    """Ein Nachspiel, das die Antworten einer Art verändert, auf Wunsch nur an einem Knoten."""

    def __init__(self, name: str) -> None:
        """Ohne Störung antwortet es wie das Nachspiel, dazu mit einer Knotenliste."""
        super().__init__(ANLAGE if name == NUR_MENUE else name)
        self.stoerung: tuple | None = None
        if name == NUR_MENUE:
            knoten = next(k for k in self.daten["struktur"] if str(k["nodeId"]) == "16")
            next(f for f in knoten["functions"] if f["fctId"] == 1)["fctType"] = 12
        self.daten["endpunkte"]["/api/1.0/nodes"] = [NODES, 200]

    def _veraendert(self, pfad: str, daten, status: int):
        if self.stoerung is None:
            return daten, status
        art, veraendern, knoten = self.stoerung
        if art_von(pfad) != art or (knoten and f"/1/{knoten}/" not in f"{pfad}/"):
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


def _mehrfach(anzahl: int):
    return lambda d, s: (d * anzahl if isinstance(d, list) else d, s)


_409 = "409 ohne Kennungsgrund"
# Antworten, die nichts über die Anlage sagen: Fehler, Unlesbares, falsche Form.
OHNE_AUSKUNFT = {
    "401": lambda d, s: (None, 401),
    "403": lambda d, s: (None, 403),
    "500": lambda d, s: (None, 500),
    "502": lambda d, s: (None, 502),
    _409: lambda d, s: ({"code": 409, "reason": "busy"}, 409),
    "HTML oder abgeschnitten": lambda d, s: (None, 200),
    "Fehlerrumpf mit 200": lambda d, s: ({"code": 500, "message": "Internal"}, 200),
    "Zeitüberschreitung": _zeit,
    "Text": lambda d, s: ("Fehler", s),
    "Zahl": lambda d, s: (7, s),
    "leeres Objekt": lambda d, s: ({}, s),
    "Objekt statt Liste": lambda d, s: (
        ({"0": d[0]} if d else {}) if isinstance(d, list) else [d],
        s,
    ),
    "Eintrag null": _erster(None),
    "Eintrag Text": _erster("x"),
    "Eintrag Liste": _erster([]),
}
# Antworten, die die Anlage so geben darf; sie ändern das Ergebnis zu Recht.
MIT_AUSKUNFT = {
    "404": lambda d, s: (None, 404),
    "leere Liste": lambda d, s: ([], s),
    "doppelt": _mehrfach(2),
    "sehr lang": _mehrfach(50),
    "Eintrag leer": _erster({}),
}
FELDER = {
    "struktur": ("nodeId", "functions", "fctId", "fctType", "lock", "name", "programId", "FE01msg"),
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
    return OHNE_AUSKUNFT | MIT_AUSKUNFT | felder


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


def _sagt_nichts(art: str, veraendern) -> bool:
    """Ob die Antwort nichts über die Anlage sagt; am object-Endpunkt gilt jedes 409 als Absage."""
    ohne = veraendern in OHNE_AUSKUNFT.values()
    return ohne and (art, veraendern) != ("objekt", OHNE_AUSKUNFT[_409])


async def _abgleich(
    art: str, veraendern, knoten: str | None = None, anlage: str = ANLAGE
) -> list[str]:
    """Ein voller Erkennungslauf mit veränderten Antworten über einem guten Stand."""
    client, spiel, _daten = await _guter_stand(anlage)
    vorher = _kennungen(client)
    spiel.stoerung = (art, veraendern, knoten)
    fehler = await _erlaubt(client.async_init(erzwingen=True))
    jetzt = _kennungen(client)
    maengel = []
    if fehler is not None and (jetzt != vorher or client.erkennung_unvollstaendig):
        maengel.append("nach dem Abbruch gilt nicht der alte Stand")
    # Dieselbe Adresse unter anderer Kennung hieße: die Entität verwaist, eine neue entsteht.
    if {(k, a) for k, a in jetzt.items() if a in vorher.values()} - set(vorher.items()):
        maengel.append("ein bekannter Datenpunkt hat eine neue Kennung")
    verloren = [k for k in vorher if k not in jetzt]
    if knoten and any(not vorher[k].startswith((f"/1/{knoten}/", k)) for k in verloren):
        maengel.append("ein anderer Knoten hat Datenpunkte verloren")
    if _sagt_nichts(art, veraendern) and verloren:
        maengel.append(f"{len(verloren)} Datenpunkte fehlen: {verloren[:3]}")
    return maengel


async def _abruf(art: str, veraendern, _knoten=None) -> list[str]:
    """Abrufe mit veränderten Antworten, der zweite im langsamen Takt."""
    from custom_components.heatnexus.const import POLL_SLOW

    client, spiel, gut = await _guter_stand()
    vorher = _kennungen(client)
    spiel.stoerung = (art, veraendern, None)
    daten = gut
    for takt in (client._tick, client._takte()[POLL_SLOW]):
        client._tick = takt
        ergebnis: dict = {}

        async def abrufen(ergebnis=ergebnis):
            ergebnis.update(await client.fetch_all())

        if await _erlaubt(abrufen()) is None:
            daten = ergebnis
    maengel = [] if _kennungen(client) == vorher else ["die Geräteliste hat sich geändert"]
    if _sagt_nichts(art, veraendern):
        maengel += [
            f"{name} ging verloren"
            for name in ("oids", "status", "objects")
            if any(wert is not None and daten[name].get(k) is None for k, wert in gut[name].items())
        ]
    return maengel


async def _neu(art: str, veraendern, _knoten=None) -> list[str]:
    """Einrichtung, Erkennung und erster Abruf, von Anfang an mit veränderten Antworten."""
    client, spiel = _client()
    spiel.stoerung = (art, veraendern, None)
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


@pytest.mark.parametrize("art", ["menuewurzel", "menueseite", "metadaten", "wert"])
async def test_ein_knoten_mit_fehler_nimmt_die_uebrigen_nicht_mit(art):
    maengel = {}
    for name, veraendern in OHNE_AUSKUNFT.items():
        if gefunden := await _abgleich(art, veraendern, KNOTEN):
            maengel[name] = gefunden
    assert not maengel, json.dumps(maengel, ensure_ascii=False, indent=1)


async def test_eine_funktion_nur_mit_menue_behaelt_ihre_datenpunkte():
    """Die Adressen eines Energiezählers nennt nur das Menü; schweigt es, bleibt das Bekannte."""
    client, _spiel, _daten = await _guter_stand(NUR_MENUE)
    assert any((d.get("oid") or "").startswith("/1/16/1/") for d in client.devices)
    maengel = {}
    for name, veraendern in OHNE_AUSKUNFT.items():
        if gefunden := await _abgleich("menuewurzel", veraendern, None, NUR_MENUE):
            maengel[name] = gefunden
    assert not maengel, json.dumps(maengel, ensure_ascii=False, indent=1)


@pytest.mark.parametrize("name", ["404", "leere Liste"])
async def test_eine_absage_der_menuewurzel_ist_keine_luecke(name):
    client, spiel, _daten = await _guter_stand(NUR_MENUE)
    spiel.stoerung = ("menuewurzel", MIT_AUSKUNFT[name], None)
    await client.async_init(erzwingen=True)
    assert not client.erkennung_unvollstaendig


def test_die_einrichtung_liest_jede_struktur():
    """Was die Einrichtung aus `/1` ableitet, hält jede veränderte Struktur aus."""
    from custom_components.heatnexus import formulare
    from custom_components.heatnexus.client.erkennung import struktur_bereinigen

    gut = Nachspiel(ANLAGE).daten["struktur"]
    for name, veraendern in veraenderungen("struktur").items():
        if name == "Zeitüberschreitung":
            continue
        struktur, _unlesbar = struktur_bereinigen(veraendern(copy.deepcopy(gut), 200)[0])
        for lesen in (
            formulare.energy_pilot_praefix,
            formulare.funktionstypen,
            formulare.anlagenkennung,
            formulare.beschreibe,
        ):
            lesen(struktur)


async def test_eine_leere_struktur_laesst_den_bekannten_stand_stehen():
    """Nach dem Einschalten nennt `/1` kurz keine Knoten; das ist kein Umbau der Anlage."""
    client, spiel, _daten = await _guter_stand()
    vorher = _kennungen(client)
    spiel.stoerung = ("struktur", MIT_AUSKUNFT["leere Liste"], None)

    assert await _erlaubt(client.async_init(erzwingen=True)) is not None
    assert _kennungen(client) == vorher
    assert (await client._meldungen_lesen())[0] == client._letzte_meldungen != {}


async def test_eine_unlesbare_seriennummer_aendert_keine_kennung():
    client, spiel, _daten = await _guter_stand()
    vorher = _kennungen(client)
    spiel.stoerung = ("struktur", _feld("neuronId", FELDWERTE["Liste"]), None)

    await client.async_init(erzwingen=True)

    assert _kennungen(client) == vorher
    assert client.erkennung_unvollstaendig


async def test_ein_gescheiterter_lauf_nimmt_seine_luecken_zurueck():
    client, spiel, _daten = await _guter_stand()
    spiel.stoerung = ("metadaten", OHNE_AUSKUNFT["500"], None)
    client._teilnamen = {"/1/15/0": "Puffer"}

    async def abbruch():
        client._wurzel_ohne_antwort.add("/1/15/0")
        client._metadaten_luecken.add("/1/15/0/0/1/0")
        raise TimeoutError

    client._apply_metadata = abbruch
    assert await _erlaubt(client.async_init(erzwingen=True)) is not None
    assert not client.erkennung_unvollstaendig
    assert client.stumme_teile == []
    assert client._teilnamen == {"/1/15/0": "Puffer"}


async def test_zwei_erkennungslaeufe_laufen_nacheinander():
    client, _spiel, _daten = await _guter_stand()
    laeuft = hoechstens = 0
    erkennen = client._discover

    async def gezaehlt(**kw):
        nonlocal laeuft, hoechstens
        laeuft += 1
        hoechstens = max(hoechstens, laeuft)
        await asyncio.sleep(0)
        try:
            await erkennen(**kw)
        finally:
            laeuft -= 1

    client._discover = gezaehlt
    await asyncio.gather(client.async_init(erzwingen=True), client.async_init(erzwingen=True))
    assert hoechstens == 1


async def _lesungen(client, anzahl: int) -> dict:
    daten: dict = {}
    for _ in range(anzahl):
        client._tick = 1
        client._rest |= client.abrufplan
        daten = await client.fetch_all()
    return daten


@pytest.mark.parametrize("name", [_409, "500", "502", "Fehlerrumpf mit 200", "leeres Objekt"])
async def test_ein_wert_mit_dauerfehler_gilt_nicht_endlos(name):
    """Einige Fehlantworten übersteht der Wert; danach ist er unbekannt, bis die Adresse antwortet."""
    from custom_components.heatnexus.const import FEHLSCHLAEGE_BIS_LEER

    client, spiel, gut = await _guter_stand()
    oid = next(o for o in sorted(client.abrufplan) if gut["oids"].get(o) is not None)
    spiel.stoerung = ("wert", OHNE_AUSKUNFT[name], oid.removeprefix("/1/"))

    assert (await _lesungen(client, FEHLSCHLAEGE_BIS_LEER - 1))["oids"][oid] == gut["oids"][oid]
    leer = await _lesungen(client, 1)
    assert leer["oids"][oid] is None
    assert [k for k, w in gut["oids"].items() if w is not None and leer["oids"][k] is None] == [oid]

    spiel.stoerung = None
    assert (await _lesungen(client, 1))["oids"][oid] == gut["oids"][oid]


def _meldungsclient(antworten: list):
    client, _spiel = _client()

    async def fetch(_pfad, semaphore=None):
        return antworten.pop(0) if len(antworten) > 1 else antworten[0]

    client.fetch = fetch
    client._letzte_meldungen = {"15": "Stoerung 7"}
    return client


@pytest.fixture
def _mit_meldungen(monkeypatch):
    from custom_components.heatnexus.client import WindhagerHttpClient

    monkeypatch.setattr(WindhagerHttpClient, "meldungen_gelesen", property(lambda self: True))


@pytest.mark.parametrize(("wert", "erwartet"), [(327, "327"), (["x"], "Stoerung 7"), ("", None)])
async def test_eine_meldung_in_anderer_form(_mit_meldungen, wert, erwartet):
    """Eine Zahl ist eine Meldung, eine Liste sagt nichts, leer heißt: keine Störung."""
    client = _meldungsclient([[{"nodeId": 15, "FE01msg": wert}]])
    assert (await client._meldungen_lesen())[0].get("15") == erwartet


async def test_unlesbares_haelt_die_meldung_eines_entfernten_knotens_nicht_endlos(_mit_meldungen):
    from custom_components.heatnexus.const import FEHLSCHLAEGE_BIS_LEER

    client = _meldungsclient([[{"nodeId": 60}, None]])
    for _ in range(FEHLSCHLAEGE_BIS_LEER - 1):
        assert (await client._meldungen_lesen())[0] == {"15": "Stoerung 7"}
    assert (await client._meldungen_lesen())[0] == {}


async def test_eine_unlesbare_knotennummer_ist_kein_genannter_knoten(_mit_meldungen):
    client = _meldungsclient([[{"nodeId": 60}, {"nodeId": [15]}]])
    for _ in range(3):
        assert (await client._meldungen_lesen())[0] == {"15": "Stoerung 7"}


@pytest.mark.parametrize("antwort", [[None], [{"nodeId": [1]}], [{}], []])
async def test_eine_struktur_ohne_knoten_richtet_nichts_ein(monkeypatch, antwort):
    from custom_components.heatnexus import formulare
    from custom_components.heatnexus.exceptions import CannotConnect

    async def _get(self, url, semaphore=None, frist=None):
        return antwort, 200

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", _get)
    with pytest.raises(CannotConnect):
        await formulare.validate_connection(HOST, "x")
