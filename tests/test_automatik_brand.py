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
        (MILD, "nur_ww", "nur Warmwasser beginnt nach dem Brennerlauf"),
        (PAUSE, "pause", "Heizpause beginnt nach dem Brennerlauf"),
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


def test_waehrend_die_heizpause_wartet_gilt_die_kleine_absenkung(m, w):
    e = m.entscheiden(lage(m, **{**PAUSE, "sonnenquote": 78.0}, **BRENNT), m.Gedaechtnis(), w)
    assert (e.zustand, arten(e), e.wartet) == (m.Zustand.SONNENTAG, ["absenken"], None)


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


def test_der_wartegrund_ist_die_entscheidende_bewertung(m, w):
    b = load_standalone("automatik.bewertung")
    stand = lage(m, **MILD, **BRENNT)
    kandidat = m.entscheiden(stand, m.Gedaechtnis(), w)
    liste = b.bewerten(stand, m.Gedaechtnis(), w, kandidat.zustand, wartet=True)
    assert [(x.name, x.erfuellt) for x in liste if x.entscheidend] == [("brand", False)]
    ruhig = b.bewerten(stand, m.Gedaechtnis(), w, kandidat.zustand)
    assert next(x for x in ruhig if x.name == "brand").erfuellt is True


# --- Anlage lesen ------------------------------------------------------------
KESSEL = "/1/60/0"
PHASE, ZUSTAND = f"{KESSEL}/2/1/0", f"{KESSEL}/20/108/0"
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
    from custom_components.heatnexus.automatik import brand

    assert brand.brennt(_anlage(**felder), JETZT) is brennt


@requires_ha()
@pytest.mark.parametrize(
    ("adresse", "fct"), [("21/65", 16), ("0/15", 10), ("0/16", 21), ("0/15", 14)]
)
def test_mit_puffer_an_der_steuerung_wartet_nichts(adresse, fct):
    from custom_components.heatnexus.automatik import brand

    puffer = {"oid": f"/1/16/1/{adresse}/0", "fct_type": fct, "type": "temperature"}
    assert brand.seit(_anlage(), None, JETZT) == JETZT
    assert brand.seit(_anlage(puffer=puffer), None, JETZT) is None


@requires_ha()
def test_beginn_des_brands_bleibt_bis_zu_seinem_ende():
    from custom_components.heatnexus.automatik import brand

    frueher = JETZT - timedelta(minutes=40)
    assert brand.seit(_anlage(), frueher, JETZT) == frueher
    assert brand.seit(_anlage("3"), frueher, JETZT) is None


@requires_ha()
def test_ohne_kessel_an_der_steuerung_wartet_nichts():
    """Wärmepumpe oder ein Heizkreis, dessen Kessel an einer anderen Steuerung hängt."""
    from custom_components.heatnexus.automatik import brand

    anlage = _anlage()
    anlage.data["devices"] = [{"oid": PHASE, "zusatz": None, "fct_type": 7}]
    assert brand.seit(anlage, None, JETZT) is None


# --- Ablauf in Home Assistant -------------------------------------------------
def _kessel_anbauen(sz, phase: str) -> list[str]:
    """Ein BioWIN ohne Puffer und ein Raumfühler mit Kompensation; zurück kommen die Anmeldungen."""
    from homeassistant.util import dt as dt_util

    kessel = _anlage(phase)
    client, angemeldet = sz.coordinator.client, []
    client.abrufplan = kessel.client.abrufplan
    client.gelesen = {PHASE: dt_util.utcnow()}
    client.leseabstand = kessel.client.leseabstand
    client.register_poll_oid = angemeldet.append
    client.unregister_poll_oid = lambda oid: angemeldet.remove(oid) if oid in angemeldet else None
    sz.coordinator.data["devices"].append(kessel.data["devices"][0])
    sz.oids.update({PHASE: phase, f"{ha.PREFIX}/0/1/0": "21.0", f"{ha.PREFIX}/3/7/0": "4"})
    return angemeldet


@requires_ha()
async def test_die_automatik_schreibt_erst_nach_dem_brand(szenario):
    sz = await szenario(modus="schalten")
    angemeldet = _kessel_anbauen(sz, "8")

    await sz.takte(sz.laufzeit.werte.beginn_laeufe + 1)
    assert sz.geschrieben == []
    kreis = await sz.kreis()
    assert "burning without a buffer" in str(kreis) or "brennt ohne Puffer" in str(kreis)
    assert [b["name"] for b in kreis["kern"]["bewertungen"]] == ["brand"]
    assert angemeldet == [f"{ha.PREFIX}/3/7/0"]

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
