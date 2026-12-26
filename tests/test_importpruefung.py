"""Die Schichten der Integration: Wer wen importieren darf."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def regel():
    pfad = WURZEL / "tools" / "importpruefung.py"
    spezifikation = importlib.util.spec_from_file_location("importpruefung", pfad)
    modul = importlib.util.module_from_spec(spezifikation)
    spezifikation.loader.exec_module(modul)
    return modul


@pytest.fixture
def paket(regel, tmp_path):
    """Ein kleines Paket; `schreiben` legt eine Datei darin an."""

    def schreiben(name: str, inhalt: str) -> None:
        datei = tmp_path / regel.PAKET / name
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(inhalt, encoding="utf-8")

    schreiben("panel/__init__.py", "KACHEL = 1\n")
    schreiben("automatik/zahlen.py", "zahl = 1\n")
    schreiben("automatik/regel.py", "REGEL = 1\n")
    schreiben("const.py", "DOMAIN = 'x'\n")
    return schreiben


@pytest.mark.parametrize(
    ("datei", "zeile", "modul"),
    [
        ("client/abruf.py", "from ..panel import KACHEL", "panel"),
        ("client/abruf.py", "from .. import panel", "panel"),
        ("client/abruf.py", "def f():\n    from ..panel import KACHEL", "panel"),
        ("client/abruf.py", "from ..automatik.regel import REGEL", "automatik.regel"),
        ("geraete/biowin.py", "from ..const import DOMAIN", "const"),
        ("automatik/lauf.py", "from ..panel import KACHEL", "panel"),
        ("befund/tief/lauf.py", "from ...panel import KACHEL", "panel"),
    ],
)
def test_ein_import_gegen_die_schichten_wird_gemeldet(regel, paket, tmp_path, datei, zeile, modul):
    paket(datei, zeile + "\n")
    befunde = regel.richtung(tmp_path)
    assert len(befunde) == 1
    assert befunde[0].endswith(f"darf {modul} nicht importieren")


@pytest.mark.parametrize(
    ("datei", "zeile"),
    [
        ("client/abruf.py", "from ..const import DOMAIN"),
        ("client/abruf.py", "from ..automatik.zahlen import zahl"),
        ("client/abruf.py", "from .kern import Kern"),
        ("panel/bild.py", "from ..automatik.regel import REGEL"),
    ],
)
def test_ein_import_nach_unten_ist_frei(regel, paket, tmp_path, datei, zeile):
    paket(datei, zeile + "\n")
    assert regel.richtung(tmp_path) == []


def test_die_integration_haelt_die_schichten_ein(regel):
    assert regel.richtung(WURZEL) == []


def test_jede_schicht_gibt_es(regel):
    """Eine umbenannte Schicht fiele sonst still aus der Prüfung."""
    ordner = WURZEL / regel.PAKET
    for schicht in (*regel.NUR, *regel.NICHT):
        assert (ordner / schicht).is_dir(), schicht


def test_jede_ausnahme_ist_noch_noetig(regel):
    assert len(regel.richtung(WURZEL, set())) == len(regel.AUSNAHMEN)
