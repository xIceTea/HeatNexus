"""Rechnung zur Abfragemenge: Anfragen je Durchlauf, Abstand unter dem Budget, erreichbare Laufzeit."""

from __future__ import annotations

from collections import Counter
import math

import pytest

from .anlagenkatalog import HOST, Nachspiel, erkennen
from .conftest import ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus.client import WindhagerHttpClient
    from custom_components.heatnexus.client import abrufumfang as au
    from custom_components.heatnexus.const import (
        POLL_TAKTE_UNTER_BUDGET,
        PROFIL_SCHONGANG,
        PROFIL_STANDARD,
    )
    from custom_components.heatnexus.helpers import poll_takte

TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}


def plan(schnell: int, mittel: int, traege: int) -> dict[str, tuple[str, str]]:
    """Ein Abrufplan mit so vielen Adressen je Klasse, alle an einem Gerät."""
    klassen = ["fast"] * schnell + ["normal"] * mittel + ["slow"] * traege
    return {f"/1/60/0/{i}/1/0": (k, "kessel") for i, k in enumerate(klassen)}


def test_anfragen_je_durchlauf_unter_dem_budget():
    # Aufbau wie eine Anlage mit drei Heizkreisen; Meldungen und Störspeicher je Durchlauf dazu.
    umfang = au.umfang(plan(37, 27, 8), POLL_TAKTE_UNTER_BUDGET, nebenher=2)
    assert umfang["adressen"] == 72
    assert umfang["adressen_je_klasse"] == {"fast": 37, "normal": 27, "slow": 8}
    assert umfang["anfragen_je_durchlauf"] == pytest.approx(46, abs=0.1)
    assert umfang["je_geraet"] == [{"geraet": "kessel", "anfragen_je_durchlauf": 44.02}]


def test_die_reihenfolge_des_plans_aendert_die_summe_nicht():
    # Rechnung „heute“ und Karte „Abruf“ bauen denselben Plan in anderer Reihenfolge.
    takte = {"fast": 1, "normal": 2, "slow": 15, "taeglich": 24}
    folge = [
        ("taeglich", "d"), ("fast", "d"), ("fast", "a"), ("slow", "b"), ("normal", "a"),
        ("taeglich", "c"), ("slow", "c"), ("normal", "b"), ("normal", "a"), ("slow", "b"),
        ("fast", "c"), ("fast", "c"), ("slow", "a"),
    ]  # fmt: skip
    vorwaerts = au.umfang({str(i): e for i, e in enumerate(folge)}, takte, nebenher=2)
    rueckwaerts = au.umfang({str(i): e for i, e in enumerate(reversed(folge))}, takte, nebenher=2)
    assert vorwaerts["anfragen_je_durchlauf"] == rueckwaerts["anfragen_je_durchlauf"]


def test_der_abstand_haengt_nicht_am_intervall():
    bei_60 = au.rechnung(46, 60, POLL_TAKTE_UNTER_BUDGET, 60)
    bei_300 = au.rechnung(46, 300, POLL_TAKTE_UNTER_BUDGET, 60)
    assert bei_60 == {**bei_300, "abstand_s": bei_60["abstand_s"]}
    assert bei_60["abstand_s"] == bei_300["abstand_s"] == math.ceil(46 * au.kosten_s(60))
    assert bei_60["laufzeit_gehalten"] is True
    assert bei_60["tage_bis_hinweis"] == pytest.approx(60, abs=0.1)
    # Befund jeder 10., Einstellwerte jeder 30. Durchlauf.
    assert bei_60["alter_s"]["befund"] == 10 * bei_60["abstand_s"]
    assert bei_60["alter_s"]["slow"] == 30 * bei_60["abstand_s"]


def test_ein_zu_grosser_durchlauf_nennt_die_erreichbare_laufzeit():
    stand = au.rechnung(100, 60, POLL_TAKTE_UNTER_BUDGET, 60)
    assert stand["abstand_s"] == au.ABSTAND_MAX_S
    assert stand["laufzeit_gehalten"] is False
    assert stand["tage_bis_hinweis"] == pytest.approx(55.6, abs=0.1)


def test_ohne_budget_gilt_der_takt_als_abstand():
    assert au.rechnung(53, 60, {"slow": 15}) == {
        "abstand_s": 60,
        "alter_s": {"slow": 900},
        "laufzeit_gehalten": None,
        "tage_bis_hinweis": 1.7,
    }


@pytest.mark.parametrize(
    ("bedarf", "takt", "abstand"), [(0, 60, 60), (60.2, 60, 61), (5000, 60, 3600), (10, 0, 10)]
)
def test_der_abstand_traegt_den_bedarf_ab_und_bleibt_begrenzt(bedarf, takt, abstand):
    assert au.abstand_s(bedarf, takt) == abstand
    assert au.laufzeit_gehalten(bedarf) is (bedarf <= au.ABSTAND_MAX_S)


@pytest.mark.parametrize(
    ("wahl", "tage"), [(14, 14), ("120", 120), (14.0, 14), (14.5, 60), (15, 60), (None, 60)]
)
def test_nur_eine_angebotene_laufzeit_gilt(wahl, tage):
    assert au.laufzeit_gueltig(wahl) == tage


def budget_am(client):
    """Das Budget, das der Coordinator am Touch anlegt; es liest Profil und Zähler des Clients."""
    from unittest.mock import MagicMock

    from custom_components.heatnexus.protokoll import Protokollbudget

    client.zugriffsprotokoll = Protokollbudget(None, "abc", "192.0.2.10", "", MagicMock(), client)


def test_unter_dem_budget_sind_die_takte_fest():
    client = WindhagerHttpClient("192.0.2.10", "geheim")
    client.geraeteinfo = TOUCH
    assert client._takte() == poll_takte(client.update_interval)
    budget_am(client)
    for intervall in (60, 300):
        client.update_interval = intervall
        takte = client._takte()
        assert {k: v for k, v in takte.items() if k != "taeglich"} == POLL_TAKTE_UNTER_BUDGET
        # Geräteinfo einmal am Tag; vor dem ersten Abstand gilt das Intervall.
        assert takte["taeglich"] == au.TAG_S // intervall
    client.zugriffsprotokoll.abstand_s = 1800
    assert client._takte()["taeglich"] == 48
    client.profil_waehlen(PROFIL_STANDARD)
    assert client._takte()["slow"] == 3


async def test_umfang_einer_testanlage_je_geraet():
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    umfang = client.abrufumfang()
    assert umfang["adressen"] == len(client.abrufplan)
    summe = sum(z["anfragen_je_durchlauf"] for z in umfang["je_geraet"])
    gesamt = summe + umfang["nebenher_je_durchlauf"]
    assert umfang["anfragen_je_durchlauf"] == pytest.approx(gesamt, abs=0.1)
    geraete = {d.get("device_id") for d in client.geraeteliste}
    assert {z["geraet"] for z in umfang["je_geraet"]} <= geraete


async def test_abfragemenge_der_touch_nachbildung_aus_dem_echten_abrufplan():
    # Klassen, Gerät und Nebenher kommen aus dem Planbau, nicht aus einer Vorgabe.
    client, _, _ = await erkennen("biowin-1415-touch2", "betreiber")
    client.geraeteinfo = TOUCH
    client.update_interval = 60
    client.stoerspeicher_vorhanden = True
    budget_am(client)

    schongang = client.abrufumfang()
    assert schongang["adressen"] == 45
    assert schongang["adressen_je_klasse"] == {"fast": 15, "normal": 10, "slow": 19, "taeglich": 1}
    # Meldungen und Störspeicher je Durchlauf, die Textobjekte nur einmal am Tag.
    assert schongang["nebenher_je_durchlauf"] == pytest.approx(2.0)
    assert schongang["anfragen_je_durchlauf"] == pytest.approx(20.1)

    client.profil_waehlen(PROFIL_STANDARD)
    standard = client.abrufumfang()
    assert standard["adressen_je_klasse"] == {"fast": 17, "normal": 20, "slow": 8, "taeglich": 1}
    assert standard["anfragen_je_durchlauf"] == pytest.approx(29.5)


async def test_die_laufzeit_steht_in_den_optionen_der_anlage(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import CONF_LAUFZEIT, CONF_SYSTEMS, DOMAIN
    from custom_components.heatnexus.erkennungsstand import umfang_der_anlage

    andere = "192.0.2.20"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SYSTEMS: [{"host": "192.0.2.10"}, {"host": andere}]},
        options={"192.0.2.10": {CONF_LAUFZEIT: 14}, andere: {CONF_LAUFZEIT: "unsinn"}},
    )
    eintrag.add_to_hass(hass)

    assert umfang_der_anlage(hass, eintrag, "192.0.2.10")["laufzeit_tage"] == 14
    assert umfang_der_anlage(hass, eintrag, andere)["laufzeit_tage"] == 60


@pytest.mark.parametrize(
    ("anlage", "mit_meldungen"),
    [("biowin-1415-touch2", True), ("purowin-uml-puffer", True), ("purowin-uml-puffer", False)],
)
async def test_die_rechnung_sagt_die_nebenanfragen_der_durchlaeufe_voraus(anlage, mit_meldungen):
    # Zwei träge Takte nach dem ersten Abruf; danach zählt jede Anfrage, die keinen Planwert liest.
    from custom_components.heatnexus.client.gemeinsam import MELDUNGS_SENSOREN

    client, spiel, _ = await erkennen(anlage, "betreiber")
    client.update_interval = 60
    if not mit_meldungen:
        # Ohne Meldungssensor liest die Strukturprüfung `/1` selbst.
        typen = {typ for _, typ, _, _ in MELDUNGS_SENSOREN}
        client.devices = [d for d in client.devices if d.get("type") not in typen]
    vorher, gelesen = client.request_count, len(spiel.anfragen)
    for _ in range(30):
        await client.fetch_all()
    werte = sum(
        1
        for pfad, _ in spiel.anfragen[gelesen:]
        if pfad.removeprefix("/api/1.0/datapoint") in client.abrufplan
    )
    nebenher = (client.request_count - vorher - werte) / 30
    assert nebenher == pytest.approx(client.abrufumfang()["nebenher_je_durchlauf"], abs=0.05)


async def test_eine_testanlage_als_touch_liest_im_schongang_jede_klasse_in_ihrem_takt():
    """Die Testanlagen melden `MB66xx` und liefen sonst nur im Standard durch den Abruf."""
    client = WindhagerHttpClient(HOST, "x")
    spiel = Nachspiel("biowin-1415-touch2")
    spiel.daten["endpunkte"]["/api/1.0/info/deviceinfo"] = [dict(TOUCH), 200]
    spiel.einsetzen(client)
    await client.async_init_basic()
    await client.async_init()
    client.update_interval = 60
    budget_am(client)
    assert client.ist_touch and client.profil == PROFIL_SCHONGANG
    # Erst nach einem trägen Takt ist abgemeldet, was die Anlage nicht führt.
    runden = POLL_TAKTE_UNTER_BUDGET["slow"]
    for _ in range(runden):
        await client.fetch_all()

    plan = {oid: client.abrufklasse(oid) for oid in client.abrufplan}
    assert {"fast", "normal", "slow"} <= set(plan.values())
    beginn = len(spiel.anfragen)
    for _ in range(runden):
        await client.fetch_all()

    gelesen = Counter(p.removeprefix("/api/1.0/datapoint") for p, _ in spiel.anfragen[beginn:])
    for oid, klasse in plan.items():
        if klasse in POLL_TAKTE_UNTER_BUDGET:
            assert gelesen[oid] == runden // POLL_TAKTE_UNTER_BUDGET[klasse], (oid, klasse)


async def test_frisch_gelesene_gesamtzaehler_kosten_keine_zusaetzliche_anfrage():
    """An einer Steuerung mit Zwischenspeicher lesen nur sie am Speicher vorbei, im trägen Takt."""
    from custom_components.heatnexus.client.gemeinsam import gnmn_aus_oid
    from custom_components.heatnexus.client.schreibsperre import NUR_AUFWAERTS

    gelesen = {}
    for geraet in ("MB66xx", "MB6621"):
        client = WindhagerHttpClient(HOST, "x")
        spiel = Nachspiel("biowin-1415-puffer")
        spiel.daten["endpunkte"]["/api/1.0/info/deviceinfo"] = [{"device": geraet}, 200]
        spiel.einsetzen(client)
        await client.async_init_basic()
        await client.async_init()
        client.update_interval = 60
        urls, holen = [], client._get

        async def merken(url, semaphore=None, frist=None, urls=urls, holen=holen):
            urls.append(url.split(HOST, 1)[1])
            return await holen(url, semaphore)

        client._get = merken
        for _ in range(client._takte()["slow"]):
            await client.fetch_all()
        zaehler = [oid for oid in client.abrufplan if gnmn_aus_oid(oid) in NUR_AUFWAERTS]
        assert zaehler and {client.abrufklasse(oid) for oid in zaehler} == {"slow"}
        gelesen[geraet] = urls

    frisch = [u for u in gelesen["MB6621"] if u.endswith("?cacheCtl=0")]
    assert sorted(frisch) == sorted(f"/api/1.0/datapoint{oid}?cacheCtl=0" for oid in zaehler)
    assert Counter(u.removesuffix("?cacheCtl=0") for u in gelesen["MB6621"]) == Counter(
        gelesen["MB66xx"]
    )


def test_die_texte_rechnen_mit_dem_abstand_unter_dem_budget():
    from types import SimpleNamespace

    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "x")
    client.update_interval = 60
    client.objekt_texte = [{"oid": f"/1/60/0/4/{n}/0", "type": "string_sensor"} for n in range(8)]
    ohne = client.nebenanfragen()["texte"][1]
    client.zugriffsprotokoll = SimpleNamespace(unter_budget=True, abstand_s=600)
    assert client.nebenanfragen()["texte"][1] == pytest.approx(ohne * 10)
    # Im Standard zählt das Budget nur; es gilt das Intervall.
    client.zugriffsprotokoll = SimpleNamespace(unter_budget=False, abstand_s=600)
    assert client.nebenanfragen()["texte"][1] == pytest.approx(ohne)
