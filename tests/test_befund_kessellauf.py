"""Laufliste des Kessels: Läufe aus der Betriebsphase und die Ursache ihres Endes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re

import pytest

from .conftest import COMPONENT_DIR, load_standalone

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


@pytest.mark.parametrize("code", [320, 321, 322, 323, 325, 326, 390])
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


@pytest.mark.parametrize("code", [298, 324, 327, 520, 524, 581, 4999])
def test_ein_hinweis_am_ende_ist_keine_stoerung(ablauf, code):
    """Wartung, Reinigung oder ein unbekannter Code sperren den Brenner nicht."""
    ablauf.phase(MODULATION, 30).phase(MODULATION, 30, alarm=code).phase(AUSBRAND, 10, alarm=code)
    ablauf.phase(STANDBY, 1, alarm=code)
    assert "ursache" not in ablauf.merkmale()


@pytest.mark.parametrize("code", [18, 133, 346, 582])
def test_eine_meldung_die_den_brenner_sperrt_ist_eine_stoerung(ablauf, code):
    ablauf.phase(MODULATION, 30).phase(AUSBRAND, 10, alarm=code).phase(STANDBY, 1, alarm=code)
    assert ablauf.merkmale()["ursache"] == "stoerung"


def test_die_sperrenden_meldungen_stehen_so_in_den_texten_der_steuerung(module):
    """Fehler und Infos zählen nur, wenn ihr Text den Brenner sperrt oder den Ausbrand nennt."""
    pfad = COMPONENT_DIR / "error_texts_de.json"
    tabelle = json.loads(pfad.read_text(encoding="utf-8"))
    sperrt = re.compile(r"Brenner (?:wird )?gesperrt|Kessel geht in den Ausbrand")
    gefunden = {
        int(code[2:])
        for code, texte in tabelle.items()
        if not code.startswith("AL") and sperrt.search(" ".join(texte.values()))
    }
    assert gefunden == module[1].BRENNER_GESPERRT


@pytest.mark.parametrize("minuten", [0, 10])
def test_eine_meldung_von_vor_dem_neustart_ist_keine_stoerung(ablauf, minuten):
    """Ob sie schon im Lauf anstand, ist nach dem Neustart unbekannt."""
    ablauf.phase(MODULATION, 30).neustart(minuten=minuten).phase(STANDBY, 5, alarm=129)
    assert "ursache" not in ablauf.merkmale()


def test_eine_meldung_nach_dem_neustart_ist_eine_stoerung(ablauf):
    ablauf.phase(MODULATION, 30).neustart(minuten=5).phase(STANDBY, 1).phase(STANDBY, 5, alarm=129)
    assert ablauf.merkmale()["ursache"] == "stoerung"


def test_eine_meldung_von_vor_dem_lauf_hat_ihn_nicht_beendet(ablauf):
    ablauf.phase(MODULATION, 30, alarm=175).phase(STANDBY, 5, alarm=175)
    assert ablauf.merkmale().get("ursache") is None


@pytest.mark.parametrize(("vor", "ursache"), [(2, "umstellung"), (30, None)])
def test_umstellung_kurz_vor_dem_ende_der_modulation(ablauf, vor, ursache):
    gestellt = timedelta(minutes=vor)
    ablauf.phase(MODULATION, 30).phase(AUSBRAND, 0.5, gestellt_vor=gestellt)
    ablauf.phase(AUSBRAND, 15, gestellt_vor=timedelta(hours=1)).phase(STANDBY, 1)
    assert ablauf.merkmale().get("ursache") == ursache


def test_nach_ausgefallenen_abrufen_zaehlt_keine_aeltere_umstellung(ablauf):
    ablauf.phase(MODULATION, 30)
    ablauf.zeit += timedelta(minutes=12)
    ablauf.phase(AUSBRAND, 10, gestellt_vor=timedelta(minutes=16)).phase(STANDBY, 1)
    assert "ursache" not in ablauf.merkmale()


def test_seltene_abrufe_zerlegen_keinen_lauf(module):
    """Im Schongang liegen über 20 Minuten zwischen zwei Abrufen; das ist kein Ausfall."""
    ablauf = Ablauf(module, abruf_s=1260)
    abstand = timedelta(seconds=1260)
    ablauf.phase(MODULATION, 126, abstand=abstand).phase(STANDBY, 21, abstand=abstand)
    assert [lauf[1] for lauf in ablauf.laeufe()] == [126]


def test_ein_offener_lauf_aus_einem_alten_archiv_laeuft_weiter(module):
    """Ältere Archive führen Ortszeit ohne Zone."""
    archiv, kl = module
    offen = {K: {"beginn": "2026-10-01T06:00:00", "zuletzt": "2026-10-01T06:30:00"}}
    alt = archiv.Archiv.aus_dict({"lauf_offen": offen})
    verfolger, sommer = kl.Verfolger(), timezone(timedelta(hours=2))
    for minute, phase in ((35, MODULATION), (40, STANDBY)):
        zeit = START.replace(minute=minute, tzinfo=sommer)
        verfolger.takt(alt, K, kl.Takt(zeit=zeit, phase=phase))
    assert alt.laeufe(K) == {"2026-10-01": [["06:00", 40, None]]}


def test_eine_aeltere_fassung_findet_keinen_offenen_lauf_mit_zone(ablauf):
    """Bis 1.17 rechnet sie ohne Zone und bräche daran bei jedem Takt ab."""
    ablauf.phase(MODULATION, 10)
    assert "lauf_offen" not in ablauf.archiv.als_dict()


def test_ein_alter_lauf_mit_negativer_dauer_faellt_weg(module):
    tag = {"laeufe": [["02:30", -20, None], ["09:00", 45, None]]}
    alt = module[0].Archiv.aus_dict({"kessellauf": {K: {"2026-10-25": tag}}})
    assert alt.laeufe(K) == {"2026-10-25": [["09:00", 45, None]]}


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


KALT = {"kalt_unter": 55.0, "kalt_ab_min": 60.0}


@pytest.mark.parametrize(
    ("minuten", "grad", "angaben", "erwartet"),
    [
        (90, 52.0, KALT, 90),
        (55, 52.0, KALT, None),
        (90, 56.0, KALT, None),
        (90, None, KALT, None),
        (90, 52.0, {}, None),
    ],
    ids=["zu_lange", "kurz", "warm", "ohne_temperatur", "ohne_einstellung"],
)
def test_lange_nahe_der_mindesttemperatur(ablauf, minuten, grad, angaben, erwartet):
    ablauf.phase(MODULATION, minuten, temperatur=grad, **angaben).phase(STANDBY, 1)
    assert ablauf.merkmale().get("kalt_min") == erwartet


def test_die_zeit_nahe_der_mindesttemperatur_zaehlt_am_stueck(ablauf):
    """Erwärmt sich der Kessel zwischendurch oder fehlt die Phase länger, beginnt die Zeit neu."""
    ablauf.phase(MODULATION, 40, temperatur=52.0, **KALT)
    ablauf.phase(MODULATION, 5, temperatur=58.0, **KALT)
    ablauf.phase(MODULATION, 40, temperatur=52.0, **KALT)
    ablauf.zeit += timedelta(hours=1)
    ablauf.phase(MODULATION, 40, temperatur=52.0, **KALT).phase(STANDBY, 1)
    assert not any("kalt_min" in ablauf.kl.merkmale(lauf) for lauf in ablauf.laeufe())


def test_vor_der_modulation_ist_der_kessel_noch_kalt(ablauf):
    ablauf.phase(STABIL, 90, temperatur=30.0, **KALT).phase(MODULATION, 30, temperatur=52.0, **KALT)
    ablauf.phase(STANDBY, 1)
    assert "kalt_min" not in ablauf.merkmale()


def test_der_laufende_lauf_ist_lesbar_bis_die_steuerung_schweigt(ablauf):
    luecke = timedelta(minutes=15)
    ablauf.phase(ZUENDUNG, 6).phase(STABIL, 4).phase(MODULATION, 30)
    datum, beginn, minuten, _ = ablauf.archiv.laufender(K, ablauf.zeit, luecke)
    assert (datum, beginn, minuten) == (START.date().isoformat(), "06:06", 34)
    assert ablauf.archiv.laufender(K, ablauf.zeit + timedelta(hours=1), luecke) is None
    ablauf.phase(AUSBRAND, 5).phase(STANDBY, 1)
    assert ablauf.archiv.laufender(K, ablauf.zeit, luecke) is None


@pytest.mark.parametrize(
    ("code", "erwartet"),
    [(None, False), (0, False), (65535, False), (324.0, False), (320.0, True), (129.0, True)],
)
def test_nur_sperrende_meldungen_halten_den_brenner_auf(module, code, erwartet):
    """Ein Tag mit der Meldung „Wartung“ zählt zur Laufzeit je Start."""
    assert module[1].haelt_den_brenner_auf(code) is erwartet


def test_der_anlass_der_zuendung_steht_am_lauf(ablauf):
    ablauf.phase(ZUENDUNG, 6, anlass=("puffer",)).phase(STABIL, 4).phase(MODULATION, 60)
    ablauf.phase(STANDBY, 5).phase(ZUENDUNG, 6).phase(STABIL, 4).phase(MODULATION, 60)
    ablauf.phase(STANDBY, 1)
    erster, zweiter = (ablauf.kl.merkmale(lauf) for lauf in ablauf.laeufe())
    assert erster["anlass"] == ["puffer"]
    assert "anlass" not in zweiter


def test_ohne_gelesene_zuendphase_bleibt_der_anlass_des_vorigen_laufs_weg(ablauf):
    ablauf.phase(ZUENDUNG, 6, anlass=("puffer",)).phase(STABIL, 4).phase(MODULATION, 60)
    ablauf.phase(STANDBY, 5).phase(STABIL, 4).phase(MODULATION, 60).phase(STANDBY, 1)
    erster, zweiter = (ablauf.kl.merkmale(lauf) for lauf in ablauf.laeufe())
    assert erster["anlass"] == ["puffer"]
    assert "anlass" not in zweiter


def test_wer_zuerst_anfordert_bleibt_der_anlass(ablauf):
    """Mit warmem Kessel lädt oft auch das Warmwasser; angefordert hat es den Lauf nicht."""
    ablauf.phase(ZUENDUNG, 6, anlass=("puffer",)).phase(STABIL, 4, anlass=("warmwasser",))
    ablauf.phase(MODULATION, 30).phase(STANDBY, 1)
    assert ablauf.merkmale()["anlass"] == ["puffer"]


def test_nach_einer_abrufluecke_gibt_es_keinen_anlass(ablauf):
    ablauf.phase(ZUENDUNG, 3, anlass=("puffer",))
    ablauf.zeit += timedelta(hours=2)
    ablauf.phase(MODULATION, 60).phase(STANDBY, 1)
    assert "anlass" not in ablauf.merkmale()


def test_der_anlass_uebersteht_das_archiv(ablauf):
    ablauf.phase(ZUENDUNG, 6, anlass=("heizkreis",)).phase(MODULATION, 30).phase(STANDBY, 1)
    assert ablauf.neustart().merkmale()["anlass"] == ["heizkreis"]


@pytest.mark.parametrize("abruf_s", [30, 300, 1260])
@pytest.mark.parametrize("dauer", [33, 120])
def test_ein_langsamer_abruf_macht_keinen_lauf_zu_kurz(module, abruf_s, dauer):
    """Beginn und Ende sind nur auf einen Abruf genau; `20/28` Minimale Laufzeit steht auf 30 min."""
    kessel = load_standalone("befund.kessel")
    ablauf = Ablauf(module, abruf_s)
    abstand = timedelta(seconds=abruf_s)
    ende = START + timedelta(days=2)
    zyklus = timedelta(minutes=dauer + 64)
    while ablauf.zeit < ende:
        brennt = (ablauf.zeit - START) % zyklus < timedelta(minutes=dauer)
        phase = MODULATION if brennt else STANDBY
        takt = ablauf.kl.Takt(zeit=ablauf.zeit, phase=phase, abstand=abstand, mindest=30.0)
        ablauf.verfolger.takt(ablauf.archiv, K, takt)
        ablauf.zeit += abstand

    zeilen = kessel.laeufe_je_tag(ablauf.archiv.laeufe(K))

    assert sum(z[1] for z in zeilen) > 10
    assert not any(z[3] for z in zeilen)


def test_ein_sicher_zu_kurzer_lauf_zaehlt_auch_bei_langsamem_abruf(module):
    kessel = load_standalone("befund.kessel")
    ablauf = Ablauf(module, 300)
    angaben = {"abstand": timedelta(minutes=5), "mindest": 30.0}
    ablauf.phase(STANDBY, 30, **angaben).phase(MODULATION, 15, **angaben)
    ablauf.phase(STANDBY, 30, **angaben)

    assert kessel.laeufe_je_tag(ablauf.archiv.laeufe(K)) == [["2026-10-01", 1, 15, 1.0]]
