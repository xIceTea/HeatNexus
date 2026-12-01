"""Die Sonde an einem InfoWIN Touch mit comWin-Stack (ab Fassung 2.x).

Dieses Bediengerät beantwortet Einzeladressen nur über `datapoint`, kennt die
Dienste `/RestApiRC7030/` und `/DcmRC7030/` nicht und führt den Störspeicher
unter `fehlerlog` statt unter `2/96`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"
PRAEFIX = "/1/15/0"
NICHT_DA = ({"code": 404, "message": "Not Found"}, 404)


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe_touch", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class EinzelAttrappe:
    """Kennt `lookup` nur für Struktur und Menüs; Einzeladressen gehen über `datapoint`."""

    def __init__(self) -> None:
        """Ohne gestellte Anfragen beginnen."""
        self.gefragt: list[tuple[str, str]] = []

    def lookup(self, pfad):
        self.gefragt.append(("lookup", pfad))
        return NICHT_DA

    def datapoint(self, pfad):
        self.gefragt.append(("datapoint", pfad))
        if pfad == f"{PRAEFIX}/39/112/0":
            return {"OID": pfad, "value": "00-23-43-0A-BC-DE"}, 200
        return NICHT_DA

    def map(self, ruf, eintraege):
        return [ruf(eintrag) for eintrag in eintraege]


def test_einzelabruf_liest_nach_404_ueber_datapoint(probe_modul):
    oid = f"{PRAEFIX}/39/112/0"
    steuerung = EinzelAttrappe()

    ergebnis = probe_modul.hole_einzelwerte(steuerung, [{"oid": oid, "quelle": "hersteller"}])

    assert ergebnis["lesbar"] == 1
    wert = ergebnis["werte"][oid]
    assert (wert["status"], wert["endpunkt"]) == (200, "datapoint")
    assert wert["antworten"] == {"lookup": 404, "datapoint": 200}


class EndpunktAttrappe:
    """Zwei Dienste antworten gar nicht; sonst kennt die Steuerung nur `lookup`."""

    base = "http://192.0.2.10"
    STUMM = ("/RestApiRC7030/", "/DcmRC7030/")

    def __init__(self) -> None:
        """Ohne gestellte Anfragen beginnen."""
        self.gefragt: list[str] = []
        self._local = SimpleNamespace(opener=None)

    def get(self, url):
        pfad = url.removeprefix(self.base)
        self.gefragt.append(pfad)
        if pfad.startswith(self.STUMM):
            return {"error": "Remote end closed connection without response"}, 0
        if pfad == "/api/1.0/lookup":
            return [{"nodeId": 60}], 200
        return NICHT_DA


def test_endpunkt_ohne_antwort_ist_kein_fund(probe_modul):
    ergebnis = probe_modul.suche_endpunkte(EndpunktAttrappe())

    assert [e["pfad"] for e in ergebnis["vorhanden"]] == ["/api/1.0/lookup"]
    stumm = {f"/RestApiRC7030/api/1.0/{name}" for name in probe_modul.ENDPUNKT_KANDIDATEN}
    assert stumm <= set(ergebnis["ohne_antwort"])


def test_dienst_ohne_antwort_wird_nicht_ganz_abgefragt(probe_modul):
    steuerung = EndpunktAttrappe()

    probe_modul.suche_endpunkte(steuerung)

    for dienst in EndpunktAttrappe.STUMM:
        gefragt = [p for p in steuerung.gefragt if p.startswith(dienst)]
        assert len(gefragt) <= probe_modul.ENDPUNKT_STUMM_GRENZE, dienst
    gefragt_lookup = [p for p in steuerung.gefragt if p.startswith("/api/1.0/")]
    assert len(gefragt_lookup) == len(probe_modul.ENDPUNKT_KANDIDATEN)


class MenueAttrappe:
    """Heizkreis mit zwei Menüs, die eine Adresse gemeinsam führen."""

    host = "192.0.2.10"
    base = f"http://{host}"
    page_strategy = None
    workers = 1

    def __init__(self, ebenen: dict[str, tuple[int, list[str]]]) -> None:
        """`ebenen`: je Menü die gemeldete Anzahl und die gelieferten Adressen."""
        self.ebenen = ebenen

    def lookup(self, pfad):
        return [{"id": int(m), "count": n} for m, (n, _) in self.ebenen.items()], 200

    def get(self, url):
        _, adressen = self.ebenen[url.rsplit("/", 1)[1]]
        return [{"OID": f"{PRAEFIX}/{a}/0", "value": "1"} for a in adressen], 200

    def map(self, ruf, eintraege):
        return [ruf(eintrag) for eintrag in eintraege]


STRUKTUR_HEIZKREIS = [
    {"nodeId": 15, "functions": [{"fctId": 0, "fctType": 1, "name": "Heizkreis 1"}]}
]


def _menues_lesen(probe_modul, ebenen, tmp_path) -> tuple[str, str]:
    menus = probe_modul.fetch_menus(MenueAttrappe(ebenen), STRUKTUR_HEIZKREIS)
    pfad = tmp_path / "bericht.md"
    probe_modul.write_report(pfad, menus, {}, {"requests": 2, "seconds": 1.0})
    return pfad.read_text(encoding="utf-8"), menus


def test_adresse_in_zwei_menues_fehlt_nicht(probe_modul, capsys, tmp_path):
    ebenen = {"1": (2, ["3/50", "3/51"]), "2": (2, ["3/51", "3/52"])}

    bericht, _ = _menues_lesen(probe_modul, ebenen, tmp_path)

    assert "fehlen" not in capsys.readouterr().out
    assert "Unvollständig" not in bericht
    assert "| `/1/15/0` | 1 | Heizkreis 1 | 2 | 3 | 3 |" in bericht


def test_ein_menue_mit_weniger_eintraegen_fehlt_weiterhin(probe_modul, capsys, tmp_path):
    ebenen = {"1": (3, ["3/50", "3/51"]), "2": (1, ["3/51"])}

    bericht, _ = _menues_lesen(probe_modul, ebenen, tmp_path)

    assert "(1 fehlen)" in capsys.readouterr().out
    assert "Unvollständig" in bericht


class StoerspeicherAttrappe:
    """Antwortet auf jede Einzeladresse über `lookup` mit `status`."""

    def __init__(self, status: int) -> None:
        """Mit der Antwort beginnen, die jede Adresse bekommt."""
        self.status = status
        self.gefragt: list[str] = []

    def lookup(self, pfad):
        self.gefragt.append(pfad)
        return {"code": self.status}, self.status


STRUKTUR_TOUCH = [
    {"nodeId": 90, "functions": [{"fctId": 32, "fctType": -1, "name": "NV's"}]},
    {"nodeId": 60, "functions": [{"fctId": 0, "fctType": 27, "name": "AeroWIN"}]},
    {
        "nodeId": 15,
        "functions": [
            {"fctId": 0, "fctType": 1, "name": "Heizkreis 1"},
            {"fctId": 3, "fctType": 2, "name": "Warmwasser"},
        ],
    },
]


def test_stoerspeichersuche_endet_am_touch_nach_der_ersten_anfrage(probe_modul):
    steuerung = StoerspeicherAttrappe(404)

    ergebnis = probe_modul.suche_stoerspeicher(steuerung, STRUKTUR_TOUCH)

    assert steuerung.gefragt == ["/1/60/0/2/96/0"]
    assert ergebnis["treffer"] == []
    assert "fehlerlog" in ergebnis["uebersprungen"]


def test_stoerspeichersuche_fragt_an_der_klassischen_steuerung_jede_funktion(probe_modul):
    steuerung = StoerspeicherAttrappe(409)

    ergebnis = probe_modul.suche_stoerspeicher(steuerung, STRUKTUR_TOUCH)

    assert steuerung.gefragt == ["/1/60/0/2/96/0", "/1/15/0/2/96/0", "/1/15/3/2/96/0"]
    assert "uebersprungen" not in ergebnis
