"""Eine Fehlerantwort, deren Rumpf nicht ankommt, beendet keinen Schritt der Sonde."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
import urllib.error

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"
URL = "http://192.0.2.10/api/1.0/object?OID=/1/80/0/2/90/0"


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class HaengenderRumpf:
    """Der Kopf ist da, das Lesen des Rumpfs läuft in die Zeitgrenze."""

    def read(self, *_):
        raise TimeoutError("timed out")

    def close(self):
        pass


class Opener:
    def __init__(self, status: int) -> None:  # noqa: D107
        self.status = status

    def open(self, url, timeout=None):
        raise urllib.error.HTTPError(str(url), self.status, "", {}, HaengenderRumpf())


def _probe(probe_modul, monkeypatch, status: int):
    monkeypatch.setattr(probe_modul.time, "sleep", lambda _s: None)
    probe = probe_modul.Probe("192.0.2.10", "geheim")
    probe._local.opener = Opener(status)
    return probe


@pytest.mark.parametrize("status", [500, 503])
def test_get_meldet_den_status_wenn_der_rumpf_nicht_ankommt(probe_modul, monkeypatch, status):
    probe = _probe(probe_modul, monkeypatch, status)

    data, antwort = probe.get(URL)

    assert antwort == status
    assert "error" in data


def test_post_meldet_den_status_wenn_der_rumpf_nicht_ankommt(probe_modul, monkeypatch):
    probe = _probe(probe_modul, monkeypatch, 500)

    text, antwort = probe.post("http://192.0.2.10/ws", b"<x/>")

    assert antwort == 500
    assert "timed out" in text


class Anlage:
    """Ein Ziel scheitert hart, die übrigen antworten."""

    workers = 1

    def obj(self, oid):
        if "/1/80/" in oid:
            raise TimeoutError("timed out")
        return {"value": "1"}, 200

    def lookup(self, pfad):
        return {}, 409

    def map(self, func, items):
        return [func(i) for i in items]


def test_ein_scheiterndes_objekt_beendet_den_schritt_nicht(probe_modul, monkeypatch):
    monkeypatch.setattr(probe_modul, "statische_navigation", lambda _p: {"2/90/0": "Zeitprogramm"})
    monkeypatch.setattr(probe_modul, "DEVICE_DB", None)
    menus = {
        "functions": [
            {"prefix": "/1/15/0", "datapoints": {}},
            {"prefix": "/1/80/32", "datapoints": {}},
        ]
    }

    objekte = probe_modul.fetch_objects(Anlage(), menus)

    assert objekte["/1/15/0/2/90/0"]["status"] == 200
    assert objekte["/1/80/32/2/90/0"]["status"] == 0
    assert "timed out" in objekte["/1/80/32/2/90/0"]["data"]["error"]


class AbgeschnittenerRumpf(HaengenderRumpf):
    """Die Steuerung kündigt mehr an, als sie schickt."""

    def read(self, *_):
        import http.client

        raise http.client.IncompleteRead(b"{", 99)


def test_ein_abgeschnittener_rumpf_beendet_den_lauf_nicht(probe_modul, monkeypatch):
    class AbgeschnittenOpener(Opener):
        def open(self, url, timeout=None):
            raise urllib.error.HTTPError(str(url), self.status, "", {}, AbgeschnittenerRumpf())

    monkeypatch.setattr(probe_modul.time, "sleep", lambda _s: None)
    probe = probe_modul.Probe("192.0.2.10", "geheim")
    probe._local.opener = AbgeschnittenOpener(500)

    data, antwort = probe.get(URL)

    assert antwort == 500
    assert "IncompleteRead" in data["error"]


@pytest.mark.parametrize("rumpf", [b"", b"<html>InfoWIN</html>"])
def test_eine_antwort_ohne_json_ist_eine_antwort(probe_modul, monkeypatch, rumpf):
    class TextOpener:
        def open(self, url, timeout=None):
            antwort = io.BytesIO(rumpf)
            antwort.status = 200
            return antwort

    probe = _probe(probe_modul, monkeypatch, 200)
    probe._local.opener = TextOpener()

    assert probe.get(URL) == ({"raw": rumpf.decode()}, 200)


def test_ein_vollabzug_ohne_liste_gilt_als_fehlgeschlagen(probe_modul, tmp_path):
    class Seite:
        base = "http://192.0.2.10"

        def get(self, url):
            return {"raw": "<html>"}, 200

    abzug = probe_modul.hole_vollabzug(Seite())

    assert "fehlgeschlagen" in probe_modul.abzugsname(tmp_path, "a", abzug).name
