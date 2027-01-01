"""Laufliste am Koordinator: Jeder Abruf zählt, zusätzlich angefragt wird nichts."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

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
        self.abstand = timedelta(seconds=30)
        self.client = SimpleNamespace(
            geraeteklasse={"60": klasse},
            abrufplan={f"{KESSEL}/{a}/0" for a in ("2/1", "0/7", "2/0", *im_abruf)},
            schreibvorgaenge=[],
            gelesen={},
            gemeldeter_wert=lambda oid: self.data["oids"].get(oid),
            leseabstand=lambda oid: self.abstand,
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

    def lesen(self, zeit: datetime, **werte: str) -> None:
        """Ein Abruf zu dieser Zeit; ohne Zone gilt die Ortszeit von Home Assistant."""
        from homeassistant.util import dt as dt_util

        self.setzen(**werte)
        ort = zeit if zeit.tzinfo else zeit.replace(tzinfo=dt_util.get_default_time_zone())
        self.client.gelesen |= dict.fromkeys(self.data["oids"], dt_util.as_utc(ort))

    def abruf(self, **werte: str) -> None:
        from homeassistant.util import dt as dt_util

        self.lesen(dt_util.utcnow(), **werte)
        for rueckruf in self.rueckrufe:
            rueckruf()


def lauf(anlage: Anlage, phasen: list[tuple[int, int]], **werte: str) -> list:
    """Die Phasen im Fünf-Minuten-Takt durchfahren; liefert die gespeicherten Läufe."""
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv, verfolger, zeit = Archiv(), {}, START
    anlage.abstand = timedelta(minutes=5)
    for phase, minuten in phasen:
        for _ in range(0, minuten, 5):
            anlage.lesen(zeit, **werte, **{"2_1": str(phase)})
            laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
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


@pytest.mark.parametrize(
    ("fct", "klasse", "im_abruf", "grenze", "erwartet"),
    [
        (9, "1415", ("37/20", "37/46"), "50.0", True),
        (25, "2014", ("37/20", "37/46"), "50.0", True),
        (9, "1403", ("37/20", "37/46"), "50.0", False),
        (9, "1415", (), "50.0", False),
        (9, "1415", ("37/20", "37/46"), "0.0", False),
    ],
    ids=["biowin2", "purowin", "biowin", "nicht_abgerufen", "ohne_wert"],
)
def test_nahe_der_mindesttemperatur_nur_mit_gelesenen_einstellungen(
    fct, klasse, im_abruf, grenze, erwartet
):
    """`37/46` + 5 K und die halbe Zeit aus `37/20`; gelesen wird nur, was ohnehin im Abruf steht."""
    anlage = Anlage(fct, klasse, im_abruf)
    werte = {"0_7": "53.0", "37_20": "120", "37_46": grenze}
    laeufe = lauf(anlage, [(8, 90), (2, 5)], **werte)
    assert ("kalt_min" in (laeufe[-1][3] if len(laeufe[-1]) > 3 else {})) is erwartet


def test_ohne_betriebsphase_zaehlt_wie_bisher_die_leistung():
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    anlage, archiv = Anlage(), Archiv()
    anlage.client.abrufplan = {f"{KESSEL}/0/9/0"}
    for i, leistung in enumerate(["40", "35", "0"]):
        anlage.lesen(START + timedelta(minutes=5 * i), **{"0_9": leistung})
        laufliste.messen(anlage, archiv, {}, [KESSEL], 60.0)
    assert archiv.laeufe(KESSEL) == {"2026-10-01": [["06:00", 10, 60.0]]}


@pytest.mark.parametrize("adresse", ["2/1", "0/9"])
def test_ein_kuerzerer_abstand_danach_zerlegt_keinen_lauf(adresse):
    """Der Client nennt schon den nächsten Abstand; die Pause davor war im Schongang länger."""
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    anlage, archiv, verfolger = Anlage(), Archiv(), {}
    anlage.client.abrufplan = {f"{KESSEL}/{adresse}/0"}
    feld, zeit = adresse.replace("/", "_"), START
    for wert, abstand_min in (("8", 60), ("8", 18), ("8", 18), ("0", 18)):
        anlage.abstand = timedelta(minutes=abstand_min)
        anlage.lesen(zeit, **{feld: wert})
        # Auch ohne neuen Abruf rufen Zuhörer die Auswertung auf.
        for _ in range(2):
            laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
        zeit += anlage.abstand
    assert [lauf[:2] for lauf in archiv.laeufe(KESSEL)["2026-10-01"]] == [["06:00", 96]]


@pytest.mark.parametrize("adresse", ["2/1", "0/9"])
def test_ohne_antwort_der_steuerung_waechst_kein_lauf(adresse):
    """Fällt die Steuerung aus, bleiben ihre letzten Werte stehen; der Lauf endet beim letzten Abruf."""
    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    anlage, archiv, verfolger = Anlage(), Archiv(), {}
    anlage.client.abrufplan = {f"{KESSEL}/{adresse}/0"}
    feld, minute = adresse.replace("/", "_"), timedelta(minutes=1)
    for i in range(61):
        anlage.lesen(START + i * minute, **{feld: "8"})
        laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
    for _ in range(36):
        laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
    anlage.lesen(START + 240 * minute, **{feld: "0"})
    laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
    assert archiv.laeufe(KESSEL) == {"2026-10-01": [["06:00", 60, None]]}


def test_dauern_ueber_die_zeitumstellung():
    """Am 25.10.2026 folgt auf 02:59 wieder 02:00; gezählt wird die vergangene Zeit."""
    from homeassistant.util import dt as dt_util

    from custom_components.heatnexus.befund import laufliste
    from custom_components.heatnexus.befund.archiv import Archiv

    vorher = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(ZoneInfo("Europe/Berlin"))
    try:
        anlage, archiv, verfolger = Anlage(), Archiv(), {}
        beginn = datetime(2026, 10, 25, 0, 50, tzinfo=dt_util.UTC)
        folge = [5] * 2 + [6] * 12 + [8] * 40 + [17] * 10 + [2]
        for i, phase in enumerate(folge):
            anlage.lesen(beginn + timedelta(minutes=i), **{"2_1": str(phase)})
            laufliste.messen(anlage, archiv, verfolger, [KESSEL], None)
    finally:
        dt_util.set_default_time_zone(vorher)
    assert archiv.laeufe(KESSEL) == {
        "2026-10-25": [["02:04", 50, None, {"zuendung": 12.0, "ausbrand": 10.0}]]
    }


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


async def test_ohne_neu_gelesene_phase_gibt_es_keine_dauer(sammler, freezer):
    """Ein Abruf ohne `2/1` Betriebsphase macht die Lücke an ihrem Wechsel nicht kleiner."""
    from homeassistant.util import dt as dt_util

    anlage = sammler.coordinator
    for phase in ("8", "17"):
        anlage.abruf(**{"2_1": phase})
        freezer.tick(60)
    phase_oid = f"{KESSEL}/2/1/0"
    for _ in range(3):
        stand = anlage.client.gelesen[phase_oid]
        anlage.lesen(dt_util.utcnow(), **{"2_1": "17", "0_7": "60"})
        anlage.client.gelesen[phase_oid] = stand
        for rueckruf in anlage.rueckrufe:
            rueckruf()
        freezer.tick(60)
    anlage.abruf(**{"2_1": "2"})
    assert sammler.archiv.laeufe(KESSEL) == {"2026-10-01": [["06:00", 5, None]]}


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


def _anlage_mit_puffer(ausgang: str, modulfunktion: str = "3") -> Anlage:
    """Ein Kessel mit Puffermodul `/1/16/1` und Heizkreis `/1/15/0`, dessen Kesselsoll mitläuft."""
    anlage = Anlage(im_abruf=("2/59", "1/7"))
    puffer, kreis = "/1/16/1", "/1/15/0"
    anlage.data["devices"] += [
        {"type": "sensor", "fct_type": 16, "oid": f"{puffer}/1/15/0", "device_id": "P"},
        {"type": "climate", "fct_type": 14, "oid": f"{kreis}/0/1/0", "device_id": "K"},
    ]
    fest = {
        f"{puffer}/1/100/0": ausgang,
        f"{kreis}/1/2/0": "0.0",
        f"{kreis}/1/7/0": "92.0",
        f"{kreis}/2/9/0": "2",
    }
    anlage.client.abrufplan |= set(fest)
    anlage.client._schaltstand = {"quellen": {f"{puffer}/20/4/0": {"value": modulfunktion}}}
    setzen = anlage.setzen

    def mit_modulen(**werte: str) -> None:
        setzen(**werte)
        anlage.data["oids"] |= fest

    anlage.setzen = mit_modulen
    return anlage


@pytest.mark.parametrize(
    ("ausgang", "modulfunktion", "erwartet"),
    [("1", "3", ["puffer"]), ("0", "3", None), ("1", "1", None)],
    ids=["puffer", "ohne_anforderung", "modul_fuehrt_brenner"],
)
def test_der_puffer_steht_als_anlass_am_lauf(ausgang, modulfunktion, erwartet):
    """`1/7` = 92 °C am Heizkreis folgt dem Puffer und zählt nicht als dessen Bedarf."""
    anlage = _anlage_mit_puffer(ausgang, modulfunktion)
    laeufe = lauf(anlage, [(6, 10), (7, 5), (8, 60), (2, 5)], **{"1_7": "77.0", "2_59": "3"})
    assert (laeufe[0][3] if len(laeufe[0]) > 3 else {}).get("anlass") == erwartet


@pytest.mark.parametrize(
    ("typ", "modul", "erwartet"),
    [(21, "/1/18/0", None), (15, "/1/18/0", None), (15, "/1/16/2", ["puffer"])],
    ids=["pufferspeicher", "umschaltung", "umschaltung_am_puffermodul"],
)
def test_ein_puffer_ohne_ausgang_laesst_den_anlass_offen(typ, modul, erwartet):
    """Fordert vielleicht dieser Puffer an, wäre jede andere Angabe geraten."""
    anlage = _anlage_mit_puffer("1")
    anlage.data["devices"].append(
        {"type": "sensor", "fct_type": typ, "oid": f"{modul}/1/15/0", "device_id": "Q"}
    )
    laeufe = lauf(anlage, [(6, 10), (7, 5), (8, 60), (2, 5)], **{"1_7": "77.0", "2_59": "3"})
    assert (laeufe[0][3] if len(laeufe[0]) > 3 else {}).get("anlass") == erwartet


def test_ein_alter_wert_ist_auch_vor_dem_ersten_lauf_kein_beleg():
    """Ohne vorigen Lauf im Archiv zählt nur, was im Takt der Adresse gelesen wurde."""
    from homeassistant.util import dt as dt_util

    anlage = _anlage_mit_puffer("1")
    lesen = anlage.lesen
    alt = dt_util.as_utc(START.replace(tzinfo=dt_util.get_default_time_zone())) - timedelta(hours=3)

    def ohne_puffer(zeit: datetime, **werte: str) -> None:
        lesen(zeit, **werte)
        anlage.client.gelesen["/1/16/1/1/100/0"] = alt

    anlage.lesen = ohne_puffer
    laeufe = lauf(anlage, [(6, 10), (7, 5), (8, 60), (2, 5)], **{"1_7": "77.0", "2_59": "3"})
    assert "anlass" not in (laeufe[0][3] if len(laeufe[0]) > 3 else {})


@pytest.mark.parametrize(
    ("signal", "erwartet"), [((), ["heizkreis"]), (("0/4",), None)], ids=["ohne", "offen"]
)
def test_ein_zweiter_kreis_hindert_den_heizkreis_nur_mit_offenem_warmwasser(signal, erwartet):
    """Führt der zweite Kreis `0/4` WW-Temperatur ohne Sollwert, ist sein Warmwasser nicht belegt."""
    anlage = Anlage(im_abruf=("2/59", "1/7"))
    erster, zweiter = "/1/15/0", "/1/17/0"
    anlage.data["devices"] += [
        {"type": "climate", "fct_type": 14, "oid": f"{kreis}/0/1/0", "device_id": kreis}
        for kreis in (erster, zweiter)
    ]
    fest = {f"{erster}/1/2/0": "35.0", f"{erster}/2/9/0": "1", f"{zweiter}/1/2/0": "0.0"}
    fest |= {f"{zweiter}/{adresse}/0": "40.0" for adresse in signal}
    anlage.client.abrufplan |= set(fest)
    setzen = anlage.setzen

    def mit_kreisen(**werte: str) -> None:
        setzen(**werte)
        anlage.data["oids"] |= fest

    anlage.setzen = mit_kreisen
    laeufe = lauf(anlage, [(6, 10), (7, 5), (8, 60), (2, 5)], **{"1_7": "70.0", "2_59": "3"})
    assert (laeufe[0][3] if len(laeufe[0]) > 3 else {}).get("anlass") == erwartet


def test_am_holzkessel_gibt_es_keinen_anlass():
    anlage = _anlage_mit_puffer("1")
    anlage.client.geraeteklasse = {"60": "1404"}
    laeufe = lauf(anlage, [(6, 10), (7, 5), (8, 60), (2, 5)], **{"1_7": "77.0"})
    assert "anlass" not in (laeufe[0][3] if len(laeufe[0]) > 3 else {})
