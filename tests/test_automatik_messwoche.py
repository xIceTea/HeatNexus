"""Wochen der Messung: Wechsel nach dem Kalender, Rücknahme zu Beginn einer Rechenwoche."""

from __future__ import annotations

import asyncio
from datetime import date, datetime

import pytest

from .conftest import load_standalone


@pytest.fixture(scope="module")
def mw():
    load_standalone("automatik")
    return load_standalone("automatik.messwoche"), load_standalone("automatik.regel")


KONFIG = {"aktiv": True, "modus": "schalten", "messung": True}


def test_block_folgt_dem_kalender(mw):
    m, _ = mw
    assert m.block(date(2026, 1, 12)) == m.SCHREIBT
    assert m.block(date(2026, 1, 18)) == m.SCHREIBT
    assert m.block(date(2026, 1, 19)) == m.HAETTE
    assert m.block(date(2026, 1, 26)) == m.SCHREIBT


@pytest.mark.parametrize(
    "konfig",
    [{**KONFIG, "messung": False}, {**KONFIG, "modus": "beobachten"}, {**KONFIG, "aktiv": False}],
)
def test_ohne_messung_im_schalten_kein_block(mw, konfig):
    m, _ = mw
    assert m.block_heute(konfig, date(2026, 1, 19)) is None


def lauf(mw, gedaechtnis_bleibt=False, messblock=None):
    m, regel = mw

    class Lauf(m.MesswocheMixin):
        def __init__(self):
            self.konfig = dict(KONFIG)
            self.gedaechtnis = regel.Gedaechtnis(saison=regel.NUR_WW)
            self.beobachtet_seit = None
            self.zurueck = 0
            self.geleert = 0
            self._messwoche_laden({"messblock": messblock})

        async def _nachgelesen_zuruecknehmen(self, _jetzt):
            # Wie die Laufzeit: Erfolg leert das Gedächtnis, Ablehnung lässt „Nur Warmwasser“ stehen.
            self.zurueck += 1
            if not gedaechtnis_bleibt:
                self.gedaechtnis = regel.Gedaechtnis()

        def gedaechtnis_leeren(self):
            self.geleert += 1
            self.gedaechtnis = regel.Gedaechtnis()

    return Lauf()


def test_rechenwoche_beginnt_mit_der_ruecknahme(mw):
    m, _ = mw
    lz = lauf(mw, messblock=m.SCHREIBT)
    jetzt = datetime(2026, 1, 19, 0, 5)
    asyncio.run(lz._messwoche_wechseln(jetzt))
    assert (lz.messblock, lz.zurueck, lz.beobachtet_seit) == (m.HAETTE, 1, jetzt)


def test_abgelehnte_ruecknahme_bleibt_beim_schreiben(mw):
    m, _ = mw
    lz = lauf(mw, gedaechtnis_bleibt=True, messblock=m.SCHREIBT)
    asyncio.run(lz._messwoche_wechseln(datetime(2026, 1, 19, 0, 5)))
    assert lz.messblock == m.SCHREIBT


def test_schreibwoche_beginnt_ohne_vorgemerktes(mw):
    m, _ = mw
    lz = lauf(mw, messblock=m.HAETTE)
    asyncio.run(lz._messwoche_wechseln(datetime(2026, 1, 26, 0, 5)))
    assert (lz.messblock, lz.geleert, lz.zurueck) == (m.SCHREIBT, 1, 0)


def test_neustart_in_derselben_woche_aendert_nichts(mw):
    m, _ = mw
    lz = lauf(mw, messblock=m.HAETTE)
    asyncio.run(lz._messwoche_wechseln(datetime(2026, 1, 21, 9, 0)))
    assert (lz.zurueck, lz.geleert) == (0, 0)


def test_eingriff_laeuft_nach_dem_gedaechtnis(mw):
    m, regel = mw
    jetzt = datetime(2026, 1, 19, 0, 5)
    assert m.eingriff_laeuft(regel.Gedaechtnis(saison=regel.NUR_WW), jetzt) is True
    laeuft = regel.Gedaechtnis(absenkung_art="absenken", absenkung_bis=datetime(2026, 1, 19, 2, 0))
    assert m.eingriff_laeuft(laeuft, jetzt) is True
    # Was nur Verlauf ist, hält die Rechenwoche nicht auf.
    assert (
        m.eingriff_laeuft(regel.Gedaechtnis(pause_sperre="2026-01-18", saison_seit=jetzt), jetzt)
        is False
    )
