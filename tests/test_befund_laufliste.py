"""Laufliste am Koordinator: Jeder Abruf zählt, zusätzlich angefragt wird nichts."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0"
START = datetime(2026, 10, 1, 6, 0)


class Anlage:
    """Ein Kessel, dessen Werte je Abruf als neuer Bestand kommen."""

    host = "192.0.2.10"
    label = "Anlage A"

    def __init__(self, fct: int = 25, klasse: str = "2014", im_abruf: tuple[str, ...] = ()) -> None:
        """Ein Kessel; `im_abruf` nennt die Adressen, die über die ersten drei hinaus gelesen werden."""
        self.rueckrufe: list = []
        self.angemeldet: set[str] = set()
        self.client = SimpleNamespace(
            geraeteklasse={"60": klasse},
            abrufplan={f"{KESSEL}/{a}/0" for a in ("2/1", "0/7", "2/0", *im_abruf)},
            schreibvorgaenge=[],
            steuerung_kennung=lambda: "steuerung-SN1",
            register_poll_oid=lambda oid, klasse=None: self.angemeldet.add(oid),
            unregister_poll_oid=lambda oid, klasse=None: None,
        )
        beschreibung = {"type": "sensor", "device_id": "SN1-60-0", "fct_type": fct}
        self.data = {
            "devices": [beschreibung | {"oid": f"{KESSEL}/2/80/0", "id": "SN1-60-0-2-80-0"}],
            "oids": {},
        }

    def async_add_listener(self, rueckruf):
        self.rueckrufe.append(rueckruf)
        return lambda: None

    def setzen(self, **werte: str) -> None:
        oids = {f"{KESSEL}/{a.replace('_', '/')}/0": w for a, w in werte.items()}
        self.data = {**self.data, "oids": oids}

    def abruf(self, **werte: str) -> None:
        self.setzen(**werte)
        for rueckruf in self.rueckrufe:
            rueckruf()


def lauf(anlage: Anlage, phasen: list[tuple[int, int]], **werte: str) -> list:
    """Die Phasen im Fünf-Minuten-Takt durchfahren; liefert die gespeicherten Läufe."""
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv, verfolger, zeit = Archiv(), {}, START
    for phase, minuten in phasen:
        for _ in range(0, minuten, 5):
            anlage.setzen(**werte, **{"2_1": str(phase)})
            laufliste.messen(anlage, archiv, verfolger, [KESSEL], zeit, True, None)
            zeit += timedelta(minutes=5)
    return [x for tag in archiv.laeufe(KESSEL).values() for x in tag]


@pytest.mark.parametrize(
    ("fct", "klasse", "im_abruf", "minuten", "ursache"),
    [
        (25, "2014", ("38/81",), 480, "hoechstlaufzeit"),
        (25, "2014", ("38/81",), 300, None),
        (25, "2014", (), 480, None),
        (9, "1415", ("14/76", "41/79", "41/80", "41/81", "41/82"), 180, "hoechstlaufzeit"),
        (9, "1415", ("41/79", "41/80", "41/81", "41/82"), 180, None),
        (9, "1403", ("14/76", "41/82"), 180, None),
    ],
    ids=["purowin", "purowin_kuerzer", "nicht_abgerufen", "biowin2", "ohne_profil", "alte_biowin"],
)
def test_hoechstlaufzeit_je_baureihe(fct, klasse, im_abruf, minuten, ursache):
    """Die Grenze kommt aus den gelesenen Einstellungen der Baureihe, nie aus einem festen Wert."""
    grenzen = {"38_81": "480", "14_76": "3", "41_79": "360", "41_80": "360", "41_81": "300"}
    anlage = Anlage(fct, klasse, im_abruf)
    laeufe = lauf(anlage, [(8, minuten), (17, 10), (2, 5)], **grenzen, **{"41_82": "180"})
    merkmale = laeufe[0][3] if len(laeufe[0]) > 3 else {}
    assert merkmale.get("ursache") == ursache


def test_ohne_betriebsphase_zaehlt_wie_bisher_die_leistung():
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    anlage, archiv = Anlage(), Archiv()
    anlage.client.abrufplan = {f"{KESSEL}/0/9/0"}
    for i, leistung in enumerate(["40", "35", "0"]):
        anlage.setzen(**{"0_9": leistung})
        laufliste.messen(anlage, archiv, {}, [KESSEL], START + timedelta(minutes=5 * i), True, 60.0)
    assert archiv.laeufe(KESSEL) == {"2026-10-01": [["06:00", 10, 60.0]]}


@pytest.fixture
async def sammler(hass, freezer):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.befund.laufzeit import befund_holen
    from custom_components.heatnexus.const import DOMAIN

    freezer.move_to(START.replace(tzinfo=dt_util.get_default_time_zone()))
    anlage = Anlage()
    eintrag = MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED)
    eintrag.add_to_hass(hass)
    eintrag.runtime_data = {"coordinators": {anlage.host: anlage}}
    verwaltung = befund_holen(hass)
    await verwaltung.eintrag_starten(eintrag)
    yield next(s for s in verwaltung.sammler.values() if s.entry is eintrag)
    await verwaltung.eintrag_stoppen(eintrag)


async def test_jeder_abruf_schreibt_die_laufliste_fort(sammler, freezer):
    """Zwischen zwei Takten des Befunds beginnt und endet ein Lauf auf den Abruf genau."""
    for phase in ("7", "8", "17", "2"):
        sammler.coordinator.abruf(**{"2_1": phase})
        freezer.tick(60)
    assert sammler.archiv.laeufe(KESSEL) == {"2026-10-01": [["06:00", 3, None, {"ausbrand": 1.0}]]}


async def test_die_laufliste_meldet_keine_adresse_zum_abruf_an(sammler):
    from homeassistant.util import dt as dt_util

    sammler.coordinator.abruf(**{"2_1": "8", "2_81": "100"})
    await sammler.messen(dt_util.now())
    for gnmn in ("38/81", "20/108", "40/44", "40/45", "40/53", "40/60", "40/61", "37/8"):
        assert f"{KESSEL}/{gnmn}/0" not in sammler.coordinator.angemeldet


@pytest.mark.parametrize(
    ("fct", "klasse", "im_abruf", "gemessen"),
    [
        (25, "2014", ("40/44", "37/8", "43/31"), {"/40/44/0": 3.0, "/37/8/0": 1.0}),
        (9, "1415", ("40/44", "37/8", "43/31"), {"/40/44/0": 3.0, "/43/31/0": 2.0}),
        (9, "1403", ("40/44", "43/31"), None),
        (25, "2014", (), None),
    ],
    ids=["purowin", "biowin2", "ohne_zaehler", "nicht_abgerufen"],
)
def test_zaehlerstand_je_tag_nur_aus_abgerufenen_werten(fct, klasse, im_abruf, gemessen):
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    anlage, archiv = Anlage(fct, klasse, im_abruf), Archiv()
    anlage.setzen(**{"40_44": "3", "37_8": "1", "43_31": "2"})
    laufliste.zaehler_messen(anlage, archiv, [KESSEL], "2026-10-01")
    wieder = Archiv.aus_dict(archiv.als_dict())
    assert wieder.kesselzaehler.get(KESSEL, {}).get("2026-10-01") == gemessen
