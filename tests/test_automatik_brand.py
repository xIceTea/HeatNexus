"""Ohne Puffer beginnt im laufenden Brand kein Eingriff, der die Wärmeanforderung wegnimmt."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from . import test_automatik_ha as ha
from .conftest import load_standalone, requires_ha
from .test_automatik_regel import MORGEN, UNTERGANG, lage, nur_ww, sonnentag

anlage = ha.anlage
szenario = ha.szenario
BRENNT = {"brand_seit": MORGEN - timedelta(minutes=20)}
# Lagen, in denen die Regel ohne Brand sofort beginnt.
MILD = {"at": 19.0, "at_gedaempft": 19.5, "vl_soll": 35.0, "sonnenquote": 0.0}
PAUSE = {
    "at": 18.5,
    "at_steuerung": 18.5,
    "mittel_heute": 17.5,
    "ruhig": True,
    "sonnenquote": 0.0,
    "vl_soll": 30.0,
}


@pytest.fixture(scope="module")
def m():
    load_standalone("automatik")
    load_standalone("automatik.profile")
    return load_standalone("automatik.regel")


@pytest.fixture(scope="module")
def d(m):
    return load_standalone("automatik.dynamik")


@pytest.fixture(scope="module")
def w():
    return load_standalone("automatik.profile").werte("standard")


def arten(e):
    return [a.art for a in e.aktionen]


# --- Beginn ------------------------------------------------------------------
@pytest.mark.parametrize(
    ("felder", "art", "text"),
    [
        (MILD, "nur_ww", "nur Warmwasser kommt erst nach dem Brennerlauf in Frage"),
        (PAUSE, "pause", "Heizpause kommt erst nach dem Brennerlauf in Frage"),
    ],
)
def test_im_brand_ohne_puffer_wartet_der_beginn(m, w, felder, art, text):
    alt = m.Gedaechtnis()
    ohne = m.entscheiden(lage(m, **felder), alt, w)
    assert art in arten(ohne)
    assert ohne.wartet is None

    e = m.entscheiden(lage(m, **felder, **BRENNT), alt, w)

    assert e.aktionen == ()
    assert e.zustand == m.Zustand.PROGRAMM
    assert text in e.begruendung
    assert e.wartet == ohne.zustand
    assert e.gedaechtnis == alt


def test_starker_sonnentag_wartet_wie_nur_warmwasser(m, w):
    felder = {"raum": 23.0, "sonnenquote": 90.0, "at": 16.0, "vl_soll": 35.0}
    stark = replace(w, stark=True)
    assert arten(m.entscheiden(lage(m, **felder), m.Gedaechtnis(), stark)) == ["nur_ww"]
    e = m.entscheiden(lage(m, **felder, **BRENNT), m.Gedaechtnis(), stark)
    assert (e.aktionen, e.wartet) == ((), m.Zustand.NUR_WW)


def test_kleine_absenkung_beginnt_auch_im_brand(m, w):
    e = m.entscheiden(lage(m, **BRENNT), m.Gedaechtnis(), w)
    assert (e.zustand, arten(e)) == (m.Zustand.SONNENTAG, ["absenken"])


@pytest.mark.parametrize(
    ("felder", "wartet"),
    [
        ({**PAUSE, "sonnenquote": 78.0}, "HEIZPAUSE"),
        ({**MILD, "sonnenquote": 78.0}, "NUR_WW"),
        ({**MILD, "abwesend": True}, "NUR_WW"),
    ],
)
def test_waehrend_einer_wartet_beginnt_kein_anderer_eingriff(m, w, felder, wartet):
    """Sonst wechselte der Kandidat mit jedem Brennerlauf."""
    e = m.entscheiden(lage(m, **felder, **BRENNT), m.Gedaechtnis(), w)
    assert (e.zustand, e.aktionen) == (m.Zustand.PROGRAMM, ())
    assert e.wartet == m.Zustand[wartet]


def _abgelaufen(m, art, **felder):
    """Eine eigene Absenkung, deren Vorgabe gerade ablief."""
    return m.Gedaechtnis(
        absenkung_art=art,
        absenkung_von=MORGEN - timedelta(hours=6),
        absenkung_bis=MORGEN - timedelta(minutes=1),
        absenkung_basis=21.0,
        absenkung_soll=19.5,
        **felder,
    )


def test_verlaengern_laeuft_neben_einem_wartenden_eingriff(m, d, w):
    """Die Vorgabe wird erneuert, und die Takte des wartenden Eingriffs zählen weiter."""
    sonne = _abgelaufen(m, m.SONNE, absenkung_ziel=UNTERGANG)
    for alt, felder in ((sonne, PAUSE), (_abgelaufen(m, m.ABWESEND), {**MILD, "abwesend": True})):
        stand = lage(m, **felder, **BRENNT)
        kandidat = m.entscheiden(stand, alt, w)
        assert arten(kandidat) == ["absenken"]
        assert kandidat.wartet in (m.Zustand.HEIZPAUSE, m.Zustand.NUR_WW)
        ergebnis = d.stabilisieren(kandidat, alt, d.Verlauf(), stand, w, takt=True)
        assert arten(ergebnis.entscheidung) == ["absenken"]
        assert (ergebnis.verlauf.kandidat, ergebnis.verlauf.zaehler) == (kandidat.wartet, 1)


def test_ende_ohne_fremdwaerme_gilt_neben_einem_wartenden_eingriff_sofort(m, d, w):
    alt = m.Gedaechtnis(
        absenkung_art=m.SONNE,
        absenkung_von=MORGEN - timedelta(hours=5),
        absenkung_bis=MORGEN + timedelta(hours=1),
        absenkung_basis=21.0,
        absenkung_soll=19.5,
        absenkung_anlass=m.ANLASS_VORRANG,
    )
    stand = lage(m, **PAUSE, **BRENNT, vorrang_minuten=0.0)
    kandidat = m.entscheiden(stand, alt, w)
    assert (arten(kandidat), kandidat.wartet) == (["absenkung_ende"], m.Zustand.HEIZPAUSE)
    ergebnis = d.stabilisieren(kandidat, alt, d.Verlauf(), stand, w, takt=True)
    assert arten(ergebnis.entscheidung) == ["absenkung_ende"]


@pytest.mark.parametrize("anlass", [{}, {"vorrang_laeuft": True, "sonnenquote": 0.0}])
@pytest.mark.parametrize(
    ("absenkung", "raumeinfluss", "wartet"),
    [(1.5, True, True), (4.5, False, True), (4.0, False, False)],
)
def test_sonnentag_und_fremdwaerme_warten_nur_bei_grosser_wirkung(
    m, w, anlass, absenkung, raumeinfluss, wartet
):
    werte = replace(w, absenkung_k=absenkung, sonne_voll_at=5.0)
    e = m.entscheiden(
        lage(m, **anlass, **BRENNT, raumeinfluss=raumeinfluss), m.Gedaechtnis(), werte
    )
    assert (e.wartet == m.Zustand.SONNENTAG) is wartet
    assert (e.aktionen == ()) is wartet


def test_nach_drei_stunden_brand_wartet_nichts_mehr(m, w):
    """Sonst hielte ein Dauerbrand, etwa für einen zweiten Heizkreis, den Eingriff den ganzen Tag auf."""
    for minuten, beginnt in ((179, False), (180, True)):
        seit = MORGEN - timedelta(minutes=minuten)
        e = m.entscheiden(lage(m, **MILD, brand_seit=seit), m.Gedaechtnis(), w)
        assert ("nur_ww" in arten(e)) is beginnt


def test_ohne_vorlauf_soll_gibt_es_nichts_zu_kuerzen(m, w):
    """Hat die Steuerung den Kreis schon abgeschaltet, fällt mit dem Beginn keine Anforderung weg."""
    e = m.entscheiden(lage(m, **{**MILD, "vl_soll": 0.0}, **BRENNT), m.Gedaechtnis(), w)
    assert arten(e) == ["nur_ww"]


# --- Laufendes und Rückkehr --------------------------------------------------
def test_laufende_eingriffe_enden_nicht_wegen_des_brands(m, w):
    spaeter = MORGEN + timedelta(hours=1)
    brand = {"brand_seit": spaeter - timedelta(minutes=20), "jetzt": spaeter}
    ww = nur_ww(m, timedelta(days=2))
    sonne = sonnentag(m, absenkung_soll=16.0)
    for alt, felder in ((ww, {**MILD, "betriebswahl": 6}), (sonne, {"raumeinfluss": True})):
        mit = m.entscheiden(lage(m, **felder, **brand), alt, w)
        ohne = m.entscheiden(lage(m, **felder, **{**brand, "brand_seit": None}), alt, w)
        assert mit == ohne
        assert mit.aktionen == ()


def test_laufender_sonnentag_bleibt_waehrend_die_heizpause_wartet(m, w):
    alt = sonnentag(m, absenkung_soll=19.5, absenkung_ziel=UNTERGANG)
    ohne = m.entscheiden(lage(m, **PAUSE), alt, w)
    assert arten(ohne) == ["pause"]
    e = m.entscheiden(lage(m, **PAUSE, **BRENNT), alt, w)
    assert (e.zustand, e.aktionen) == (m.Zustand.SONNENTAG, ())
    assert e.wartet == m.Zustand.HEIZPAUSE


@pytest.mark.parametrize(
    ("felder", "wahl"),
    [
        ({"at": 2.0}, "zurueck"),
        ({"at": 10.0, "at_vor_einer_stunde": 10.0, "at_gedaempft": 9.0}, "zurueck"),
        ({"raum": 19.5}, "zurueck"),
    ],
)
def test_rueckkehr_aus_nur_warmwasser_gilt_auch_im_brand(m, w, felder, wahl):
    alt = nur_ww(m, timedelta(days=2))
    e = m.entscheiden(lage(m, betriebswahl=6, **felder, **BRENNT), alt, w)
    assert arten(e)[0] == wahl
    assert e.wartet is None


def test_wartende_heizpause_haelt_die_heimkehr_nicht_auf(m, w):
    """Ohne Brand ersetzt die Heizpause die Abwesenheit; im Brand endet die Abwesenheit für sich."""
    alt = replace(sonnentag(m, absenkung_soll=18.0), absenkung_art=m.ABWESEND)
    e = m.entscheiden(lage(m, **PAUSE, **BRENNT), alt, w)
    assert arten(e) == ["absenkung_ende"]
    assert "zu Hause" in e.begruendung


# --- Zählen ------------------------------------------------------------------
def test_die_ruhe_zaehlt_im_brand_weiter(m, d, w):
    """Zwischen zwei kurzen Läufen bliebe sonst zu wenig Zeit für die Takte bis zum Beginn."""
    alt, verlauf = m.Gedaechtnis(), d.Verlauf()
    for nr in range(w.beginn_laeufe + 2):
        stand = lage(m, **MILD, jetzt=MORGEN + timedelta(minutes=5 * nr), brand_seit=MORGEN)
        ergebnis = d.stabilisieren(m.entscheiden(stand, alt, w), alt, verlauf, stand, w, takt=True)
        verlauf = ergebnis.verlauf
        assert ergebnis.entscheidung.aktionen == ()
    stand = lage(m, **MILD, jetzt=MORGEN + timedelta(minutes=30))
    ergebnis = d.stabilisieren(m.entscheiden(stand, alt, w), alt, verlauf, stand, w, takt=True)
    assert arten(ergebnis.entscheidung) == ["nur_ww"]


@pytest.mark.parametrize("beginn_im_brand", [True, False])
def test_kurze_laeufe_und_kurze_pausen_halten_nichts_dauerhaft_auf(m, d, w, beginn_im_brand):
    """10 min Brand, 10 min Pause, Takt 5 min: Nur Warmwasser beginnt, und zwar in einer Pause."""
    alt, verlauf, brand = m.Gedaechtnis(), d.Verlauf(), None
    for nr in range(12):
        jetzt = MORGEN + timedelta(minutes=5 * nr)
        brennt = (nr // 2 % 2 == 0) is beginn_im_brand
        brand = (brand or jetzt) if brennt else None
        stand = lage(m, **{**MILD, "sonnenquote": 78.0}, jetzt=jetzt, brand_seit=brand)
        ergebnis = d.stabilisieren(m.entscheiden(stand, alt, w), alt, verlauf, stand, w, takt=True)
        verlauf = ergebnis.verlauf
        if ergebnis.entscheidung.aktionen:
            break
    assert arten(ergebnis.entscheidung) == ["nur_ww"]
    assert not brennt
    assert nr <= 5


def test_der_wartegrund_ist_die_entscheidende_bewertung(m, w):
    b = load_standalone("automatik.bewertung")
    stand = lage(m, **MILD, **BRENNT)
    kandidat = m.entscheiden(stand, m.Gedaechtnis(), w)
    liste = b.bewerten(stand, m.Gedaechtnis(), w, kandidat.zustand, wartet=True)
    assert [(x.name, x.erfuellt) for x in liste if x.entscheidend] == [("brand", False)]
    ruhig = b.bewerten(stand, m.Gedaechtnis(), w, kandidat.zustand)
    assert next(x for x in ruhig if x.name == "brand").erfuellt is True


def test_ohne_brand_gibt_es_keine_bewertung_dazu(m, w):
    b = load_standalone("automatik.bewertung")
    stand = lage(m, **MILD)
    assert "brand" not in {
        x.name for x in b.bewerten(stand, m.Gedaechtnis(), w, m.Zustand.PROGRAMM)
    }


def test_der_regellauf_vermerkt_das_warten_aber_nicht_jeden_brand(m, w):
    b, r = load_standalone("automatik.bewertung"), load_standalone("automatik.regellauf")
    lauf = r.Regellauf()

    def takt(brand, wartet):
        stand = lage(m, **MILD, **brand)
        liste = b.bewerten(stand, m.Gedaechtnis(), w, m.Zustand.PROGRAMM, wartet=wartet)
        p = m.Zustand.PROGRAMM
        return lauf.eintragen(r.eintrag(MORGEN, p, p, None, "bleibt", liste))

    assert takt({}, False)
    assert not takt(BRENNT, False)
    assert not takt({}, False)
    assert takt(BRENNT, True)
    (marke,) = lauf.liste(MORGEN)[0]["bewertungen"]
    assert (marke["name"], marke["erfuellt"]) == ("brand", False)


# --- Anlage lesen ------------------------------------------------------------
KESSEL = "/1/60/0"
PHASE, ZUSTAND = f"{KESSEL}/2/1/0", f"{KESSEL}/20/108/0"
KOMPENSATION = f"{ha.PREFIX}/3/7/0"
NUR_WW_AN = (f"{ha.PREFIX}/3/50/0", "6")
JETZT = datetime(2026, 10, 16, 9, 0, tzinfo=UTC)


def _anlage(phase="8", *, zustand=None, alter=timedelta(minutes=1), puffer=None, plan=None):
    """Eine Steuerung mit BioWIN; `puffer` ist eine zusätzliche Beschreibung."""
    from custom_components.heatnexus.geraete.brenner import sensor

    werte = {PHASE: phase} | ({ZUSTAND: zustand} if zustand else {})
    client = SimpleNamespace(
        abrufplan=frozenset(werte) if plan is None else frozenset(plan),
        gelesen=dict.fromkeys(werte, JETZT - alter),
        leseabstand=lambda _oid: timedelta(minutes=1),
    )
    kessel = {**sensor(), "oid": PHASE, "zusatz": "brenner", "fct_type": 9}
    geraete = [kessel, *([puffer] if puffer else [])]
    return SimpleNamespace(client=client, data={"devices": geraete, "oids": werte})


@requires_ha()
@pytest.mark.parametrize(
    ("felder", "brennt"),
    [
        ({"phase": "8"}, True),
        ({"phase": "17"}, True),
        ({"phase": "3"}, False),
        ({"phase": None}, None),
        ({"phase": "8", "plan": ()}, None),
        ({"phase": "8", "alter": timedelta(hours=1)}, None),
        # `20/108` Betriebszustand geht vor `2/1` Betriebsphase.
        ({"phase": "8", "zustand": "05000300"}, False),
        ({"phase": "3", "zustand": "05000420"}, True),
    ],
)
def test_brand_aus_der_quelle_von_brenner_in_betrieb(felder, brennt):
    """Brennt er, beginnt ein Brand; aus endet er; ungelesen bleibt der bisherige."""
    from custom_components.heatnexus.automatik import brand

    anlage = _anlage(**felder)
    bisher = brand.Brand(JETZT - timedelta(minutes=40), JETZT + timedelta(minutes=10))
    assert (brand.verfolgen(anlage, None, JETZT) is not None) is (brennt is True)
    assert (brand.verfolgen(anlage, bisher, JETZT) is not None) is (brennt is not False)


@requires_ha()
@pytest.mark.parametrize(
    ("adresse", "fct"), [("21/65", 16), ("0/15", 10), ("0/16", 21), ("0/15", 14)]
)
def test_mit_puffer_an_der_steuerung_wartet_nichts(adresse, fct):
    from custom_components.heatnexus.automatik import brand

    puffer = {"oid": f"/1/16/1/{adresse}/0", "fct_type": fct, "type": "temperature"}
    laeuft = brand.verfolgen(_anlage(), None, JETZT)
    assert laeuft.seit == JETZT
    assert brand.verfolgen(_anlage(puffer=puffer), laeuft, JETZT) is None


@requires_ha()
def test_beginn_des_brands_bleibt_bis_zu_seinem_ende():
    from custom_components.heatnexus.automatik import brand

    bisher = brand.Brand(JETZT - timedelta(minutes=40), JETZT)
    assert brand.verfolgen(_anlage(), bisher, JETZT).seit == bisher.seit
    assert brand.verfolgen(_anlage("3"), bisher, JETZT) is None


@requires_ha()
def test_ein_ungelesener_wert_beendet_den_brand_erst_nach_der_luecke():
    """Der Abruf antwortet, aber ohne Wert; die Frist zählt ab dem letzten Abruf mit Flamme."""
    from custom_components.heatnexus.automatik import brand
    from custom_components.heatnexus.befund.kessellauf import lauf_luecke

    stand = beginn = brand.verfolgen(_anlage(), None, JETZT)
    luecke = lauf_luecke(timedelta(minutes=1)) - timedelta(minutes=1)
    for minuten in range(5, 30, 5):
        jetzt = JETZT + timedelta(minutes=minuten)
        ohne = _anlage(None, alter=JETZT - jetzt)
        stand = brand.verfolgen(ohne, stand, jetzt)
        assert (stand == beginn) if jetzt <= JETZT + luecke else (stand is None)

    # Kommt der Wert in der Frist wieder, zählt der Brand ab seinem ersten Beginn weiter.
    spaeter = JETZT + timedelta(minutes=10)
    wieder = brand.verfolgen(_anlage(alter=JETZT - spaeter), beginn, spaeter)
    assert wieder.seit == JETZT


@requires_ha()
def test_ohne_kessel_an_der_steuerung_wartet_nichts():
    """Wärmepumpe oder ein Heizkreis, dessen Kessel an einer anderen Steuerung hängt."""
    from custom_components.heatnexus.automatik import brand

    anlage = _anlage()
    anlage.data["devices"] = [{"oid": PHASE, "zusatz": None, "fct_type": 7}]
    assert brand.verfolgen(anlage, None, JETZT) is None


# --- Ablauf in Home Assistant -------------------------------------------------
def _kessel_anbauen(sz, phase: str) -> list[str]:
    """Ein BioWIN ohne Puffer und ein Raumfühler mit Kompensation; zurück kommen die Anmeldungen."""
    from homeassistant.util import dt as dt_util

    kessel = _anlage(phase)
    client, angemeldet = sz.coordinator.client, []
    client.abrufplan = kessel.client.abrufplan
    client.gelesen = {PHASE: dt_util.utcnow()}
    client.leseabstand = kessel.client.leseabstand
    client.register_poll_oid = lambda oid, klasse=None: angemeldet.append(oid)
    client.unregister_poll_oid = lambda oid, klasse=None: (
        angemeldet.remove(oid) if oid in angemeldet else None
    )
    sz.coordinator.data["devices"].append(kessel.data["devices"][0])
    sz.oids.update({PHASE: phase, f"{ha.PREFIX}/0/1/0": "21.0", KOMPENSATION: "4"})
    return angemeldet


def _mildes_wetter(sz, monkeypatch) -> None:
    """Warm genug für nur Warmwasser, sonnig genug für den Sonnentag; Brand und Räume bleiben echt."""
    # Ohne Kompensation dürfte der Sonnentag im Brand beginnen.
    sz.oids[KOMPENSATION] = "0"
    echt = sz.laufzeit._lage
    felder = {**MILD, "sonnenquote": 78.0}
    monkeypatch.setattr(sz.laufzeit, "_lage", lambda jetzt: replace(echt(jetzt), **felder))


async def _abrufe(sz, freezer, phasen) -> None:
    """Je Phase fünf Minuten weiter, `2/1` Betriebsphase neu gelesen und ein Takt der Automatik."""
    from homeassistant.util import dt as dt_util

    for phase in phasen:
        freezer.tick(timedelta(minutes=5))
        sz.oids[PHASE] = phase
        sz.coordinator.client.gelesen[PHASE] = dt_util.utcnow()
        await sz.takte(1)


@requires_ha()
async def test_die_automatik_schreibt_erst_nach_dem_brand(szenario):
    sz = await szenario(modus="schalten")
    angemeldet = _kessel_anbauen(sz, "8")

    await sz.takte(sz.laufzeit.werte.beginn_laeufe + 1)
    assert sz.geschrieben == []
    kreis = await sz.kreis()
    assert "burning without a buffer" in str(kreis) or "brennt ohne Puffer" in str(kreis)
    assert [b["name"] for b in kreis["kern"]["bewertungen"]] == ["brand"]
    assert angemeldet == [KOMPENSATION]

    sz.oids[PHASE] = "3"
    await sz.takte(1)
    assert sz.geschrieben == ha.ABSENKUNG
    sz.laufzeit.stoppen()
    assert angemeldet == []


@requires_ha()
async def test_eine_bestaetigte_empfehlung_wartet_nicht(szenario):
    sz = await szenario(modus="empfehlen", takte=True)
    assert sz.laufzeit.empfehlung["zustand"] == "sonnentag"
    _kessel_anbauen(sz, "8")

    await sz.takte(sz.laufzeit.werte.ende_laeufe + 1)
    assert sz.geschrieben == []
    assert sz.laufzeit.empfehlung["zustand"] == "sonnentag"

    await sz.laufzeit.empfehlung_uebernehmen()
    assert sz.geschrieben == ha.ABSENKUNG


@requires_ha()
async def test_ungelesene_kompensation_gilt_als_wirksam(szenario):
    """`3/7` wird erst im Brand angemeldet; bis zum ersten Wert darf nichts beginnen."""
    sz = await szenario(modus="schalten")
    _kessel_anbauen(sz, "8")
    del sz.oids[KOMPENSATION]

    await sz.takte(sz.laufzeit.werte.beginn_laeufe + 1)
    assert sz.geschrieben == []

    sz.oids[KOMPENSATION] = "0"
    await sz.takte(sz.laufzeit.werte.beginn_laeufe)
    assert sz.geschrieben == ha.ABSENKUNG


@requires_ha()
async def test_kurze_laeufe_ergeben_eine_einzige_empfehlung(hass, szenario, freezer, monkeypatch):
    """10 min Brand und 10 min Pause im Wechsel: ein Ereignis, und die Zustimmung im Brand schreibt."""
    ereignisse = []
    hass.bus.async_listen("heatnexus_automatik_empfehlung", ereignisse.append)
    sz = await szenario(modus="empfehlen")
    _kessel_anbauen(sz, "8")
    _mildes_wetter(sz, monkeypatch)

    await _abrufe(sz, freezer, ["8", "8", "3", "3"] * 6 + ["8"])
    await hass.async_block_till_done()
    assert [e.data["zustand"] for e in ereignisse] == ["nur_ww"]
    assert sz.laufzeit.empfehlung["zustand"] == "nur_ww"
    assert sz.laufzeit.begruendung.startswith("Empfehlung: ")
    assert sz.geschrieben == []

    await sz.laufzeit.empfehlung_uebernehmen()
    assert sz.geschrieben == [NUR_WW_AN]


@requires_ha()
async def test_kurze_laeufe_halten_das_schalten_nicht_auf(szenario, freezer, monkeypatch):
    sz = await szenario(modus="schalten")
    _kessel_anbauen(sz, "8")
    _mildes_wetter(sz, monkeypatch)

    await _abrufe(sz, freezer, ["8", "8"])
    assert sz.geschrieben == []
    await _abrufe(sz, freezer, ["3", "3"])
    assert sz.geschrieben == [NUR_WW_AN]


@requires_ha()
async def test_verworfenes_kuendigt_im_brand_keinen_beginn_an(szenario, freezer, monkeypatch):
    sz = await szenario(modus="empfehlen")
    _kessel_anbauen(sz, "3")
    _mildes_wetter(sz, monkeypatch)
    await _abrufe(sz, freezer, ["3"] * sz.laufzeit.werte.beginn_laeufe)
    assert sz.laufzeit.empfehlung["zustand"] == "nur_ww"
    await sz.laufzeit.empfehlung_verwerfen()

    await _abrufe(sz, freezer, ["8", "8"])
    assert "Brennerlauf" not in sz.laufzeit.begruendung
    assert sz.laufzeit.begruendung.startswith("Verworfen: ")
    assert sz.laufzeit.empfehlung is None


@requires_ha()
@pytest.mark.parametrize("modus", ["beobachten", "empfehlen", "schalten"])
async def test_der_wartesatz_verspricht_keinen_beginn(szenario, freezer, monkeypatch, modus):
    """Beobachten und Empfehlen beginnen nach dem Brand nichts von selbst."""
    sz = await szenario(modus=modus)
    _kessel_anbauen(sz, "8")
    _mildes_wetter(sz, monkeypatch)
    await _abrufe(sz, freezer, ["8"])
    satz = (
        "Der Kessel brennt ohne Puffer – nur Warmwasser kommt erst nach dem Brennerlauf in Frage."
    )
    assert sz.laufzeit.begruendung == satz
