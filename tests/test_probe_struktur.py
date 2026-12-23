"""Das Probe-Werkzeug beim ersten Kontakt mit der Anlage.

Die Sonde muss dieselbe Steuerung erreichen wie die Integration und klar
sagen, wenn unter der Adresse etwas anderes antwortet.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import urllib.request

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_sonde_umgeht_den_proxy_des_systems(probe_modul, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("http_proxy", "http://proxy.invalid:3128")
    probe = probe_modul.Probe("192.0.2.10", "geheim", 1)

    proxies = [
        h.proxies for h in probe.opener.handlers if isinstance(h, urllib.request.ProxyHandler)
    ]

    assert not any(proxies)


def test_falsches_passwort_nennt_das_passwort(probe_modul):
    assert "Passwort" in probe_modul.struktur_hinweis(401, {"raw": ""})


def test_404_nennt_fremden_webserver(probe_modul):
    seite = "<html><head><title>FRITZ!Box</title></head><body>…</body></html>"

    hinweis = probe_modul.struktur_hinweis(404, {"raw": seite})

    assert "keine Windhager-Steuerung" in hinweis
    assert "FRITZ!Box" in hinweis


def test_404_ohne_seitentitel_zeigt_textanfang(probe_modul):
    hinweis = probe_modul.struktur_hinweis(404, {"raw": "<h1>Not Found</h1><p>nginx</p>"})

    assert "Not Found nginx" in hinweis


def test_fremde_antwort_ohne_json_nennt_fremden_webserver(probe_modul):
    assert "keine Windhager-Steuerung" in probe_modul.struktur_hinweis(400, {"raw": ""})


def test_fremde_json_antwort_zeigt_ihren_text(probe_modul):
    antwort = {"errors": [{"message": "unknown endpoint"}]}

    hinweis = probe_modul.struktur_hinweis(400, antwort)

    assert "keine Windhager-Steuerung" in hinweis
    assert "unknown endpoint" in hinweis


def test_verbindungsfehler_nennt_die_ursache(probe_modul):
    assert "timed out" in probe_modul.struktur_hinweis(0, {"error": "timed out"})


def test_gegenprobe_zeigt_funktion_ohne_funktionstyp(probe_modul):
    zeile = {
        "prefix": "/1/90/0",
        "fct_type": None,
        "found": {"1/1"},
        "known": set(),
        "only_device": ["1/1"],
        "only_db": [],
    }

    assert "fctType None" in probe_modul.vergleichszeile(zeile)


@pytest.mark.parametrize(
    ("knoten", "funktionen"),
    [
        (1, None),
        ({"nodeId": 15, "functions": None}, []),
        ({"nodeId": 15, "functions": [1, {"fctId": 0, "fctType": None}]}, [{"fctId": 0}]),
        (
            {"nodeId": 15, "functions": [{"fctId": 0, "fctType": 1}]},
            [{"fctId": 0, "fctType": 1}],
        ),
    ],
)
def test_unbrauchbares_in_der_struktur_faellt_heraus(probe_modul, knoten, funktionen):
    struktur = probe_modul._brauchbare_struktur([knoten])

    assert [k["functions"] for k in struktur] == ([] if funktionen is None else [funktionen])


@pytest.mark.parametrize("wurzel", [[1], [None, 2], {"raw": ""}])
def test_eine_funktion_ohne_menueliste_beendet_das_lesen_nicht(probe_modul, monkeypatch, wurzel):
    probe = probe_modul.Probe("192.0.2.10", "geheim", 1)
    monkeypatch.setattr(probe, "get", lambda _url: (wurzel, 200))

    menus = probe_modul.fetch_menus(probe, [{"nodeId": 15, "functions": [{"fctId": 0}]}])

    assert menus["functions"][0]["menus"] == {}


def test_ein_einzelner_fehler_verhindert_das_nachladen_nicht(probe_modul, monkeypatch):
    """Nur `offset` lädt nach, und der erste Versuch damit scheitert an einer Überlastung."""
    probe = probe_modul.Probe("192.0.2.10", "geheim", 1)
    fehler = [500]

    def get(url):
        if url.endswith("/lookup/1/15/0"):
            return [{"id": 0, "count": 30}], 200
        _, _, frage = url.partition("?")
        if frage and (not frage.startswith("offset=") or fehler):
            if frage.startswith("offset="):
                fehler.pop()
            return {"reason": "busy"}, 500
        ab = int(frage.partition("=")[2] or 0)
        return [{"OID": f"/1/15/0/0/{n}/0"} for n in range(ab, min(ab + 10, 30))], 200

    monkeypatch.setattr(probe, "get", get)

    menus = probe_modul.fetch_menus(probe, [{"nodeId": 15, "functions": [{"fctId": 0}]}])

    assert menus["seitenmodus"] == "offset"
    assert len(menus["functions"][0]["datapoints"]) == 30
