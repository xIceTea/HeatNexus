"""Die Sonde wiederholt nur vorübergehende Fehlerantworten, endgültige gehen sofort zurück."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
import urllib.error

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"
URL = "http://192.0.2.10/api/1.0/recorder"


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class Opener:
    """Antwortet auf jede Anfrage mit demselben HTTP-Fehler."""

    def __init__(self, status: int, rumpf: str) -> None:  # noqa: D107
        self.status = status
        self.rumpf = rumpf.encode()
        self.aufrufe = 0

    def open(self, url, timeout=None):
        self.aufrufe += 1
        raise urllib.error.HTTPError(url, self.status, "", {}, io.BytesIO(self.rumpf))


def _abrufen(probe_modul, monkeypatch, status: int, rumpf: str):
    pausen: list[float] = []
    monkeypatch.setattr(probe_modul.time, "sleep", pausen.append)
    probe = probe_modul.Probe("192.0.2.10", "geheim")
    opener = Opener(status, rumpf)
    probe._local.opener = opener
    data, antwort = probe.get(URL)
    return opener.aufrufe, pausen, data, antwort


@pytest.mark.parametrize(
    ("status", "rumpf"),
    [
        (503, '{"reason": "endpoint <recorder> does not exist."}'),
        (500, '{"reason": "Wrong formatted OID"}'),
        (501, '{"reason": "Not Implemented"}'),
    ],
)
def test_eine_endgueltige_fehlerantwort_wird_nicht_wiederholt(
    probe_modul, monkeypatch, status, rumpf
):
    aufrufe, pausen, data, antwort = _abrufen(probe_modul, monkeypatch, status, rumpf)

    assert aufrufe == 1
    assert pausen == []
    assert antwort == status
    assert "reason" in data


@pytest.mark.parametrize(
    ("status", "rumpf"),
    [(502, "Bad Gateway"), (504, "Gateway Timeout"), (503, '{"reason": "busy"}')],
)
def test_eine_ueberlastung_wird_mit_pause_wiederholt(probe_modul, monkeypatch, status, rumpf):
    aufrufe, pausen, _, antwort = _abrufen(probe_modul, monkeypatch, status, rumpf)

    assert aufrufe == probe_modul.GATEWAY_RETRIES + 1
    assert len(pausen) == probe_modul.GATEWAY_RETRIES
    assert antwort == status


class StummerOpener:
    """Antwortet nicht; die Struktur gibt es, solange `struktur` gesetzt ist."""

    def __init__(self, struktur: bool) -> None:  # noqa: D107
        self.struktur = struktur
        self.gefragt: list[str] = []

    def open(self, url, timeout=None):
        self.gefragt.append(url)
        if self.struktur and url.endswith("/lookup/1"):
            return io.BytesIO(b"[]")
        raise TimeoutError("timed out")


def _stumme_probe(probe_modul, monkeypatch, struktur: bool):
    pausen: list[float] = []
    monkeypatch.setattr(probe_modul.time, "sleep", pausen.append)
    probe = probe_modul.Probe("192.0.2.10", "geheim")
    probe._local.opener = StummerOpener(struktur)
    return probe, probe._local.opener, pausen


def test_eine_verstummte_steuerung_wird_nicht_weiter_gefragt(probe_modul, monkeypatch):
    probe, opener, pausen = _stumme_probe(probe_modul, monkeypatch, struktur=False)

    for _ in range(probe_modul.STUMM_GRENZE):
        assert not probe.stumm
        probe.get(URL)

    assert probe.stumm
    assert [u for u in opener.gefragt if u.endswith("/lookup/1")] == [
        "http://192.0.2.10/api/1.0/lookup/1"
    ] * 2
    assert pausen[-1] > probe_modul.RETRY_PAUSE, "vor der zweiten Kontrollfrage liegt eine Pause"
    bisher = len(opener.gefragt)
    assert probe.get(URL)[1] == 0
    assert probe.ressource("xml/StaticNav.xml") == (None, 0)
    assert len(opener.gefragt) == bisher


def test_stumme_adressen_beenden_den_lauf_an_einer_gesunden_steuerung_nicht(
    probe_modul, monkeypatch
):
    probe, _, _ = _stumme_probe(probe_modul, monkeypatch, struktur=True)

    for _ in range(3 * probe_modul.STUMM_GRENZE):
        probe.get(URL)

    assert not probe.stumm


class AnmeldeOpener:
    """Lehnt mit 401 ab oder liefert den Rumpf."""

    def __init__(self, rumpf: bytes | None) -> None:  # noqa: D107
        self.rumpf = rumpf

    def open(self, url, timeout=None):
        if self.rumpf is None:
            raise urllib.error.HTTPError(url, 401, "", {}, io.BytesIO(b""))
        antwort = io.BytesIO(self.rumpf)
        antwort.status = 200
        return antwort


def test_ein_verbrauchter_nonce_bekommt_eine_neue_anmeldung(probe_modul, monkeypatch, tmp_path):
    """Nach dem ersten 401 lehnt derselbe Opener alles ab, auch Ressourcen und Namensdateien."""
    rumpf = b"<x>" + b"n" * 300 + b"</x>"
    monkeypatch.setattr(probe_modul.urllib.request, "build_opener", lambda *_: AnmeldeOpener(rumpf))
    probe = probe_modul.Probe("192.0.2.10", "geheim")

    probe._local.opener = AnmeldeOpener(None)
    assert probe.ressource("xml/StaticNav.xml") == (rumpf.decode(), 200)
    probe._local.opener = AnmeldeOpener(None)
    assert len(probe_modul.run_texte(probe, tmp_path, "a")) == len(probe_modul.TEXTDATEIEN)
