"""Freigabe einer Bedienung nach dem Zustand der Anlage.

Eine Taste ist nur bedienbar, wenn jede ihrer Bedingungen erfüllt ist. Fehlt ein
Wert, gilt die Bedienung als gesperrt: Ohne Zustand darf nichts geschrieben werden.
"""

from __future__ import annotations

import pytest

from .conftest import load_standalone

PRAEFIX = "/1/65/0"


@pytest.fixture(scope="module")
def freigabe():
    return load_standalone("freigabe")


@pytest.fixture(scope="module")
def zuendung():
    # Über das Paket laden: Das Modul bindet beim Import Nachbarn aus `geraete` ein.
    return load_standalone("geraete").automatikkessel


def _werte(**adressen: str) -> dict[str, str]:
    return {f"{PRAEFIX}/{a.replace('_', '/')}/0": w for a, w in adressen.items()}


def test_alle_bedingungen_erfuellt(freigabe):
    regeln = {"12/105": ("1",), "2/1": ("3", "6", "13")}
    werte = _werte(**{"12_105": "1", "2_1": "13"})
    assert freigabe.freigegeben(regeln, PRAEFIX, werte)


def test_eine_bedingung_verfehlt_sperrt(freigabe):
    regeln = {"12/105": ("1",), "2/1": ("3", "6", "13")}
    assert not freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"12_105": "1", "2_1": "8"}))
    assert not freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"12_105": "0", "2_1": "3"}))


def test_fehlender_wert_sperrt(freigabe):
    assert not freigabe.freigegeben({"12/105": ("1",)}, PRAEFIX, {})


def test_kommazahl_zaehlt_wie_ganzzahl(freigabe):
    assert freigabe.freigegeben({"2/1": ("3",)}, PRAEFIX, _werte(**{"2_1": "3.0"}))


def test_ohne_regeln_frei(freigabe):
    assert freigabe.freigegeben(None, PRAEFIX, {})
    assert freigabe.freigegeben({}, PRAEFIX, {})


def test_adressen_der_regeln(freigabe):
    assert freigabe.adressen({"12/105": ("1",)}, PRAEFIX) == [f"{PRAEFIX}/12/105/0"]


def _taste(modul, wert: str) -> dict:
    return next(e for e in modul.ENTITAETEN if e.get("press_value") == wert)


@pytest.mark.parametrize("wert", ["2", "4", "3", "0"])
def test_zuendtasten_nur_am_logwin_2025(zuendung, wert):
    taste = _taste(zuendung, wert)
    assert taste["oid"] == "/46/100/0"
    assert taste["klassen"] == ("2009",)


@pytest.mark.parametrize("wert", ["2", "4", "3", "0"])
def test_zuendtasten_brauchen_eingeschaltete_zuendung(freigabe, zuendung, wert):
    regeln = _taste(zuendung, wert)["freigabe"]
    aus = _werte(**{"12_105": "0", "2_1": "3", "46_104": "1"})
    assert not freigabe.freigegeben(regeln, PRAEFIX, aus)


@pytest.mark.parametrize("phase", ["3", "6", "13"])
def test_zuenden_in_standby_und_zuendphasen(freigabe, zuendung, phase):
    regeln = _taste(zuendung, "2")["freigabe"]
    assert freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"12_105": "1", "2_1": phase}))


@pytest.mark.parametrize("phase", ["8", "17", "4"])
def test_kein_zuenden_waehrend_der_kessel_brennt(freigabe, zuendung, phase):
    regeln = _taste(zuendung, "2")["freigabe"]
    assert not freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"12_105": "1", "2_1": phase}))


def test_abbrechen_nur_bei_laufender_zuendung(freigabe, zuendung):
    regeln = _taste(zuendung, "0")["freigabe"]
    laeuft = _werte(**{"12_105": "1", "2_1": "6", "46_104": "1"})
    keine = _werte(**{"12_105": "1", "2_1": "6", "46_104": "0"})
    assert freigabe.freigegeben(regeln, PRAEFIX, laeuft)
    assert not freigabe.freigegeben(regeln, PRAEFIX, keine)


def test_jede_freigabeadresse_wird_nachgelesen(zuendung):
    for taste in (e for e in zuendung.ENTITAETEN if e.get("platform") == "button"):
        assert set(taste["freigabe"]) <= set(taste["nachlesen"]) | {"12/105"}, taste["name"]


def test_abbrechen_auch_beim_zuenden_per_app(freigabe, zuendung):
    """Der Touch bricht jede gewählte Zündung ab, auch `46/104` Zündmodus = 4 Zünden per App."""
    regeln = _taste(zuendung, "0")["freigabe"]
    assert freigabe.freigegeben(
        regeln, PRAEFIX, _werte(**{"12_105": "1", "2_1": "6", "46_104": "4"})
    )


def test_zuendmodus_4_heisst_wie_am_touch(zuendung):
    assert zuendung.TABELLEN["46/104"][4] == "Zünden per App"


@pytest.fixture(scope="module")
def purowin():
    return load_standalone("geraete").purowin


def _purowin_taste(purowin, name: str) -> dict:
    return next(e for e in purowin.ENTITAETEN if e.get("name") == name)


@pytest.mark.parametrize(("betriebsart", "frei"), [("2", False), ("0", True), ("3", True)])
def test_kaminkehrer_starten_nicht_im_festbrennstoffbetrieb(freigabe, purowin, betriebsart, frei):
    """Wie am Touch: kein Kaminkehrer bei `2/59` Betriebsart = 2 Festbrennstoff-/Pufferbetrieb."""
    regeln = _purowin_taste(purowin, "Kaminkehrer starten")["freigabe"]
    assert freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"2_59": betriebsart})) is frei


def test_kaminkehrer_beenden_geht_immer(purowin):
    assert not _purowin_taste(purowin, "Kaminkehrer beenden").get("freigabe")


def test_eine_regel_kann_einzelne_werte_ausnehmen(freigabe):
    """Alle Werte außer den genannten; ein fehlender Wert sperrt weiterhin."""
    regeln = {"2/59": {"ausser": ("2",)}}
    assert freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"2_59": "40"}))
    assert not freigabe.freigegeben(regeln, PRAEFIX, _werte(**{"2_59": "2"}))
    assert not freigabe.freigegeben(regeln, PRAEFIX, {})


def test_kaminkehrer_nimmt_nur_den_festbrennstoffbetrieb_aus(purowin):
    regeln = _purowin_taste(purowin, "Kaminkehrer starten")["freigabe"]
    assert regeln == {"2/59": {"ausser": ("2",)}}
