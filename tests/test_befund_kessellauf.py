"""Laufliste des Kessels: Läufe aus der Betriebsphase und die Ursache ihres Endes."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from .conftest import load_standalone

START = datetime(2026, 10, 1, 6, 0)
K = "/1/60/0"
STANDBY, VORSPUELEN, ZUENDUNG, STABIL, MODULATION, AUSBRAND = 2, 5, 6, 7, 8, 17


@pytest.fixture(scope="module")
def module():
    load_standalone("befund")
    archiv = load_standalone("befund.archiv")
    return archiv, load_standalone("befund.kessellauf")


class Ablauf:
    """Fährt eine Folge von Phasen durch, jede eine Zahl von Minuten lang."""

    def __init__(self, module, abruf_s: int = 30) -> None:
        """Ein leeres Archiv und ein Kessel, dessen Phase alle `abruf_s` Sekunden gelesen wird."""
        self.archivmodul, self.kl = module
        self.archiv = self.archivmodul.Archiv()
        self.verfolger = self.kl.Verfolger()
        self.zeit = START
        self.abruf = timedelta(seconds=abruf_s)

    def phase(self, phase: int, minuten: float, **angaben) -> Ablauf:
        ende = self.zeit + timedelta(minutes=minuten)
        while self.zeit < ende:
            takt = self.kl.Takt(zeit=self.zeit, phase=phase, **angaben)
            self.verfolger.takt(self.archiv, K, takt)
            self.zeit += self.abruf
        return self

    def neustart(self, minuten: float = 0) -> Ablauf:
        self.verfolger = self.kl.Verfolger()
        self.archiv = self.archivmodul.Archiv.aus_dict(self.archiv.als_dict())
        self.zeit += timedelta(minutes=minuten)
        return self

    def laeufe(self) -> list:
        return [lauf for tag in self.archiv.laeufe(K).values() for lauf in tag]

    def merkmale(self) -> dict:
        return self.kl.merkmale(self.laeufe()[-1])


@pytest.fixture
def ablauf(module):
    return Ablauf(module)


def test_ein_lauf_ist_die_flamme_von_der_stabilisierung_bis_zum_ausbrand(ablauf):
    ablauf.phase(ZUENDUNG, 6).phase(STABIL, 4).phase(MODULATION, 60).phase(AUSBRAND, 10)
    ablauf.phase(STANDBY, 1)
    assert [lauf[:3] for lauf in ablauf.laeufe()] == [["06:06", 74, None]]
    assert "ursache" not in ablauf.merkmale()


@pytest.mark.parametrize(
    ("minuten", "grenze", "ursache"),
    [(181, 180.0, "hoechstlaufzeit"), (100, 180.0, None), (300, None, None)],
)
def test_hoechstlaufzeit_nur_an_der_gelesenen_grenze(ablauf, minuten, grenze, ursache):
    ablauf.phase(MODULATION, minuten, grenze_min=grenze).phase(AUSBRAND, 10, grenze_min=grenze)
    ablauf.phase(STANDBY, 1, grenze_min=grenze)
    assert ablauf.merkmale().get("ursache") == ursache


def test_ohne_ausbrand_ist_es_keine_hoechstlaufzeit(ablauf):
    ablauf.phase(MODULATION, 200, grenze_min=180.0).phase(STANDBY, 1, grenze_min=180.0)
    assert ablauf.merkmale().get("ursache") is None


def test_reinigungsausbrand_aus_der_brennerphase(ablauf):
    ablauf.phase(MODULATION, 60, brennerphase=0x0420).phase(AUSBRAND, 10, brennerphase=0x0513)
    ablauf.phase(STANDBY, 1, brennerphase=0x0210)
    assert ablauf.merkmale()["ursache"] == "reinigungsausbrand"


@pytest.mark.parametrize("code", [320, 321, 322, 323, 325, 326])
def test_notbetrieb_gilt_auch_wenn_die_meldung_schon_anstand(ablauf, code):
    ablauf.phase(MODULATION, 30, alarm=code).phase(STANDBY, 1, alarm=code)
    assert ablauf.merkmale()["ursache"] == "notbetrieb"


def test_stoerung_am_ende_des_laufs(ablauf):
    ablauf.phase(MODULATION, 30).phase(STANDBY, 1, alarm=129)
    assert ablauf.merkmale()["ursache"] == "stoerung"


def test_stoerung_aus_der_brennerphase(ablauf):
    ablauf.phase(MODULATION, 30).phase(STANDBY, 1, brennerphase=0x9901)
    assert ablauf.merkmale()["ursache"] == "stoerung"


@pytest.mark.parametrize(("spaeter", "ursache"), [(5, "stoerung"), (15, None)])
def test_der_alarmcode_kommt_spaeter_als_die_phase(ablauf, spaeter, ursache):
    ablauf.phase(MODULATION, 30).phase(STANDBY, spaeter).phase(STANDBY, 5, alarm=129)
    assert ablauf.merkmale().get("ursache") == ursache


def test_eine_meldung_von_vor_dem_lauf_hat_ihn_nicht_beendet(ablauf):
    ablauf.phase(MODULATION, 30, alarm=175).phase(STANDBY, 5, alarm=175)
    assert ablauf.merkmale().get("ursache") is None


@pytest.mark.parametrize(("vor", "ursache"), [(2, "umstellung"), (30, None)])
def test_umstellung_kurz_vor_dem_ende_der_modulation(ablauf, vor, ursache):
    gestellt = timedelta(minutes=vor)
    ablauf.phase(MODULATION, 30).phase(AUSBRAND, 0.5, gestellt_vor=gestellt)
    ablauf.phase(AUSBRAND, 15, gestellt_vor=timedelta(hours=1)).phase(STANDBY, 1)
    assert ablauf.merkmale().get("ursache") == ursache


def test_ein_unbeobachtetes_ende_hat_keine_ursache(ablauf):
    ablauf.phase(MODULATION, 30).neustart(minuten=60).phase(STANDBY, 1, alarm=129)
    assert ablauf.laeufe() == [["06:00", 30, None]]


def test_der_offene_lauf_uebersteht_einen_neustart(ablauf):
    ablauf.phase(MODULATION, 100, grenze_min=180.0).neustart(minuten=5)
    ablauf.phase(MODULATION, 80, grenze_min=180.0).phase(AUSBRAND, 5, grenze_min=180.0)
    ablauf.phase(STANDBY, 1)
    assert ablauf.laeufe()[0][1] == 190
    assert ablauf.merkmale()["ursache"] == "hoechstlaufzeit"


def test_ein_altes_archiv_laedt_ohne_merkmale(module):
    archiv, kl = module
    alt = archiv.Archiv.aus_dict(
        {"kessellauf": {K: {"2026-09-01": {"laeufe": [["05:00", 40, 60.0], ["09:00", 20]]}}}}
    )
    kessel = load_standalone("befund.kessel")
    laeufe = alt.laeufe(K)
    assert [kl.merkmale(lauf) for lauf in laeufe["2026-09-01"]] == [{}, {}]
    assert kessel.laeufe_je_tag(laeufe) == [["2026-09-01", 2, 60, 1.0]]


def test_kurze_laeufe_mit_ursache_zaehlen_nicht_in_den_anteil(module):
    kessel = load_standalone("befund.kessel")
    laeufe = {
        "2026-10-01": [["05:00", 40, 60.0], ["09:00", 20, 60.0, {"ursache": "stoerung"}]],
        "2026-10-02": [["05:00", 90, 60.0], ["12:00", 10, 60.0, {"ursache": "umstellung"}]],
    }
    assert [z[3] for z in kessel.laeufe_je_tag(laeufe)] == [1.0, 0.0]
    befund = kessel.laufzeit([], (10.0, 20.0), laeufe)
    assert befund.angaben["anteil_kurz"] == 0.5


def test_laufliste_neueste_zuerst_und_begrenzt(module):
    kessel = load_standalone("befund.kessel")
    laeufe = {
        "2026-10-02": [["05:00", 90, None, {"ursache": "notbetrieb"}]],
        "2026-10-01": [[f"{h:02d}:00", 30, None] for h in range(24)] * 2,
    }
    liste = kessel.laufliste(laeufe)
    assert liste[0] == ["2026-10-02", "05:00", 90, {"ursache": "notbetrieb"}]
    assert liste[1] == ["2026-10-01", "23:00", 30, {}]
    assert len(liste) == kessel.LISTE_MAX


def folge(ablauf) -> None:
    ablauf.phase(VORSPUELEN, 3).phase(ZUENDUNG, 6).phase(STABIL, 4).phase(MODULATION, 60)
    ablauf.phase(AUSBRAND, 12).phase(STANDBY, 2)


def test_dauer_von_zuendung_und_ausbrand(ablauf):
    folge(ablauf)
    assert ablauf.merkmale() == {"zuendung": 6.0, "ausbrand": 12.0}


def test_bei_groben_abrufen_bleibt_die_dauer_offen(module):
    """Im Schongang liegen Minuten zwischen zwei Abrufen; dann fehlt die Dauer, statt geraten zu werden."""
    ablauf = Ablauf(module, abruf_s=120)
    folge(ablauf)
    assert ablauf.merkmale() == {}


def test_eine_luecke_an_einem_wechsel_kostet_nur_diese_dauer(ablauf):
    ablauf.phase(VORSPUELEN, 3).phase(ZUENDUNG, 6)
    ablauf.zeit += timedelta(minutes=2)
    ablauf.phase(MODULATION, 60).phase(AUSBRAND, 12).phase(STANDBY, 2)
    assert ablauf.merkmale() == {"ausbrand": 12.0}


def test_der_takt_des_befunds_ist_kein_neuer_abruf(module):
    """Zwischen den Abrufen sieht der Befund alte Werte; sie machen die Lücke nicht kleiner."""
    ablauf = Ablauf(module)
    ablauf.phase(VORSPUELEN, 3).phase(ZUENDUNG, 6).phase(ZUENDUNG, 4, frisch=False)
    ablauf.phase(MODULATION, 60).phase(STANDBY, 1)
    assert ablauf.merkmale() == {}


def test_ein_neustart_im_ausbrand_ergibt_keine_dauer(ablauf):
    ablauf.phase(MODULATION, 60).phase(AUSBRAND, 5).neustart()
    ablauf.phase(AUSBRAND, 7).phase(STANDBY, 2)
    assert ablauf.merkmale() == {}


def test_am_holzkessel_zaehlt_keine_zuenddauer(ablauf):
    ablauf.phase(VORSPUELEN, 3, zuendet_selbst=False).phase(ZUENDUNG, 6, zuendet_selbst=False)
    ablauf.phase(MODULATION, 60, zuendet_selbst=False).phase(STANDBY, 1, zuendet_selbst=False)
    assert ablauf.merkmale() == {}


def test_median_der_zuenddauer_ab_drei_laeufen(module):
    kessel = load_standalone("befund.kessel")
    laeufe = {
        f"2026-10-0{i}": [["05:00", 90, None, {"zuendung": m}]] for i, m in ((1, 5.0), (2, 9.0))
    }
    assert kessel.dauer_median(laeufe, "zuendung") is None
    laeufe["2026-10-03"] = [["05:00", 90, None, {"zuendung": 6.0}], ["09:00", 30, None]]
    assert kessel.dauer_median(laeufe, "zuendung") == 6.0
    assert kessel.dauer_median(laeufe, "ausbrand") is None


@pytest.mark.parametrize(
    ("grad", "frost"), [(5.0, True), (11.0, True), (12.0, False), (40.0, False), (None, False)]
)
def test_frostschutzstart_nach_der_temperatur_beim_zuenden(ablauf, grad, frost):
    """Während der Zündung steigt die Temperatur; es zählt der Wert an ihrem Beginn."""
    ablauf.phase(ZUENDUNG, 1, temperatur=grad).phase(ZUENDUNG, 5, temperatur=30.0)
    ablauf.phase(MODULATION, 60, temperatur=60.0).phase(STANDBY, 1)
    assert ablauf.merkmale().get("frost", False) is frost


def test_der_naechste_lauf_ist_kein_frostschutzstart_mehr(ablauf):
    ablauf.phase(ZUENDUNG, 5, temperatur=5.0).phase(MODULATION, 30).phase(STANDBY, 30)
    ablauf.phase(ZUENDUNG, 5, temperatur=45.0).phase(MODULATION, 30).phase(STANDBY, 1)
    assert [ablauf.kl.merkmale(x).get("frost") for x in ablauf.laeufe()] == [True, None]


def test_hoechste_kesseltemperatur_nur_in_der_modulation(ablauf):
    ablauf.phase(STABIL, 4, temperatur=70.0).phase(MODULATION, 20, temperatur=52.0)
    ablauf.phase(MODULATION, 20, temperatur=58.5).phase(MODULATION, 20, temperatur=55.0)
    ablauf.phase(AUSBRAND, 10, temperatur=61.0).phase(STANDBY, 1)
    assert ablauf.merkmale()["tk_max"] == 58.5
