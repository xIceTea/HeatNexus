"""Häufigkeit je Störung: im Archiv gezählt, unabhängig von der Liste am Bediengerät."""

from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

KESSEL = "/1/60/0"
JETZT = datetime(2026, 12, 22, 12, 0)
HEUTE = JETZT.date()


def _anlage(speicher=None, vorhanden=True, code=None) -> SimpleNamespace:
    oids = {} if code is None else {f"{KESSEL}/2/0/0": code}
    return SimpleNamespace(
        client=SimpleNamespace(stoerspeicher_vorhanden=vorhanden, sprache="de", devices=[]),
        data={"stoerspeicher": speicher, "oids": oids},
    )


def _eintrag(zuerst: str, code: int = 346, symbol: str = "E", aktiv: bool = False) -> dict:
    return {"code": code, "symbol": symbol, "knoten": 60, "zuerst": zuerst, "aktiv": aktiv}


def _archiv():
    from custom_components.heatnexus.befund.archiv import Archiv

    return Archiv()


def _messen(anlage, archiv, zeit=JETZT) -> bool:
    from custom_components.heatnexus.befund import meldungszahl

    return meldungszahl.messen(anlage, archiv, [KESSEL], zeit)


def _liste(anlage, archiv, heute=HEUTE):
    from custom_components.heatnexus.befund import meldungszahl

    return meldungszahl.liste(anlage, archiv, heute)


def test_je_code_anzahl_und_letzter_tag():
    archiv = _archiv()
    anlage = _anlage(
        [
            _eintrag("2026-12-19 08:00:00"),
            _eintrag("2026-11-02 08:00:00"),
            _eintrag("2026-12-20 08:00:00", 255, "A"),
        ]
    )
    assert _messen(anlage, archiv)
    stand = _liste(anlage, archiv)
    assert [(z["code"], z["anzahl"], z["zuletzt"]) for z in stand["zeilen"]] == [
        ("Fehler 346", 2, "2026-12-19"),
        ("Alarm 255", 1, "2026-12-20"),
    ]
    assert stand["zeilen"][0]["text"] == "Verkleidungstür offen"
    assert stand["seit"] == "2026-11-02"


def test_meldung_und_ruecknahme_zaehlen_einmal():
    archiv = _archiv()
    _messen(_anlage([_eintrag("2026-12-19 08:00:00", aktiv=True)]), archiv)
    fertig = _anlage([_eintrag("2026-12-19 08:00:00")])
    assert not _messen(fertig, archiv)
    assert _liste(fertig, archiv)["zeilen"][0]["anzahl"] == 1


def test_am_geraet_geloeschte_eintraege_bleiben_gezaehlt():
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv = _archiv()
    _messen(_anlage([_eintrag("2026-12-19 08:00:00")]), archiv)
    archiv = Archiv.aus_dict(archiv.als_dict())
    leer = _anlage([])
    _messen(leer, archiv)
    assert _liste(leer, archiv)["zeilen"][0]["anzahl"] == 1


def test_leerer_stoerspeicher_nennt_den_beginn_der_zaehlung():
    archiv, anlage = _archiv(), _anlage([])
    assert _liste(anlage, archiv) is None
    assert _messen(anlage, archiv)
    assert _liste(anlage, archiv) == {"zeilen": [], "seit": "2026-12-22"}
    assert _liste(anlage, archiv, date(2028, 1, 1)) == {"zeilen": [], "seit": None}


def test_infos_und_eintraege_vor_einem_jahr_zaehlen_nicht():
    archiv = _archiv()
    anlage = _anlage([_eintrag("2026-12-19 08:00:00", 500, "I"), _eintrag("2025-12-01 08:00:00")])
    _messen(anlage, archiv)
    assert _liste(anlage, archiv)["zeilen"] == []


def test_die_verbindung_zum_bediengeraet_steht_zusammen_am_ende():
    archiv = _archiv()
    anlage = _anlage(
        [
            _eintrag("2026-12-01 08:00:00", 187, "A"),
            _eintrag("2026-12-02 08:00:00", 387, "E"),
            _eintrag("2026-12-03 08:00:00"),
        ]
    )
    _messen(anlage, archiv)
    zeilen = _liste(anlage, archiv)["zeilen"]
    assert [(z["code"], z["anzahl"], z["verbindung"]) for z in zeilen] == [
        ("Fehler 346", 1, False),
        ("Alarm 187 · Fehler 387", 2, True),
    ]


def test_ohne_stoerspeicher_zaehlt_jeder_neue_alarmcode():
    from custom_components.heatnexus.befund.archiv import Archiv

    archiv = _archiv()
    for code in ("346", "346", None, "0", "346"):
        _messen(_anlage(vorhanden=False, code=code), archiv)
        # Ein Neustart dazwischen zählt dieselbe Störung nicht noch einmal.
        archiv = Archiv.aus_dict(archiv.als_dict())
    anlage = _anlage(vorhanden=False)
    # Beide Meldungen tragen hier dieselbe Uhrzeit; erst eine spätere zählt als neue.
    assert _liste(anlage, archiv)["zeilen"][0]["anzahl"] == 1
    _messen(_anlage(vorhanden=False, code="0"), archiv)
    _messen(_anlage(vorhanden=False, code="346"), archiv, JETZT.replace(hour=13))
    assert _liste(anlage, archiv)["zeilen"][0]["anzahl"] == 2


@pytest.mark.parametrize("vorhanden", [None, True])
def test_ohne_antwort_des_stoerspeichers_wird_nicht_gezaehlt(vorhanden):
    archiv = _archiv()
    assert not _messen(_anlage(vorhanden=vorhanden, code="346"), archiv)
    assert archiv.meldungen_seit is None


def test_eine_info_ohne_kennbuchstaben_zaehlt_nicht_als_stoerung():
    """Fehlt im Störspeicher die Art, entscheidet der Code: 524 ist „Wartung“, 346 ein Fehler."""
    archiv = _archiv()
    eintraege = [_eintrag("2026-12-19 08:00:00", code, "") for code in (524, 346)]
    anlage = _anlage(eintraege)
    _messen(anlage, archiv)
    assert [z["code"] for z in _liste(anlage, archiv)["zeilen"]] == ["Fehler 346"]


def test_eine_info_im_alarmcode_zaehlt_nicht_als_stoerung():
    """`2/0` Alarmcode 524 ist „Wartung“, eine Info; der Störspeicher zählt sie auch nicht."""
    archiv = _archiv()
    _messen(_anlage(vorhanden=False, code="524"), archiv)
    assert archiv.meldungen == {}
    _messen(_anlage(vorhanden=False, code="346"), archiv)
    assert [e[1:3] for e in archiv.meldungen[HEUTE.isoformat()]] == [["E", 346]]
