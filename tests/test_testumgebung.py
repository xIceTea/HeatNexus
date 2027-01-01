"""Ein fehlender Baustein der Testumgebung macht die CI rot statt still zu überspringen."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pytest

from .conftest import BAUSTEIN_FEHLT

TESTS = Path(__file__).parent


def _lauf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, grund: str, schalter: str) -> str:
    monkeypatch.setenv("HEATNEXUS_ALLES_PRUEFEN", schalter)
    (tmp_path / "conftest.py").write_text(
        "import importlib.util, sys\n"
        f"spec = importlib.util.spec_from_file_location('grundlage', {str(TESTS / 'conftest.py')!r})\n"
        "grundlage = importlib.util.module_from_spec(spec)\n"
        "sys.modules['grundlage'] = grundlage\n"
        "spec.loader.exec_module(grundlage)\n"
        "pytest_runtest_makereport = grundlage.pytest_runtest_makereport\n",
        encoding="utf-8",
    )
    (tmp_path / "test_probe.py").write_text(
        "import pytest\n"
        f"@pytest.mark.skipif(True, reason={grund!r})\n"
        "def test_marke():\n    pass\n"
        f"def test_aufruf():\n    pytest.skip({grund!r})\n",
        encoding="utf-8",
    )
    (tmp_path / "pytest.ini").write_text("[pytest]\nasyncio_mode = auto\n", encoding="utf-8")
    ergebnis = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:warnings",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=tmp_path,
        check=False,
    )
    return ergebnis.stdout


def test_fehlender_baustein_ist_in_der_ci_ein_fehler(tmp_path, monkeypatch):
    ausgabe = _lauf(tmp_path, monkeypatch, "node nicht vorhanden", "1")
    # Eine Marke greift beim Aufbau (error), ein Aufruf im Test selbst (failed).
    assert "1 failed, 1 error" in ausgabe, ausgabe
    assert "Baustein der Testumgebung fehlt: node nicht vorhanden" in ausgabe


def test_ohne_schalter_bleibt_es_ein_skip(tmp_path, monkeypatch):
    assert "2 skipped" in _lauf(tmp_path, monkeypatch, "node nicht vorhanden", "0")


def test_andere_gruende_bleiben_ein_skip(tmp_path, monkeypatch):
    assert "2 skipped" in _lauf(tmp_path, monkeypatch, "Diese Fassung kennt das nicht", "1")


def test_jeder_grund_kommt_in_den_tests_vor():
    """Ein umformulierter Skip-Grund fiele sonst unbemerkt aus der Liste."""
    text = "".join(
        datei.read_text(encoding="utf-8")
        for datei in TESTS.glob("*.py")
        if datei.name != Path(__file__).name
    )
    for grund in BAUSTEIN_FEHLT:
        # Einmal in der Liste selbst, mindestens einmal als Grund.
        assert text.count(f'"{grund}') >= 2, grund
