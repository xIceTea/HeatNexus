"""Die Sonde schwärzt Seriennummer, Netzangaben und Knotenkennungen im fertigen Abzug."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"

STRUKTUR = [
    {"nodeId": 15, "neuronId": "0702bb00a1b2", "functions": []},
    {"nodeId": 16, "neuronId": "0702bb00c3d4", "functions": []},
]
MENUS = {
    "functions": [
        {
            "prefix": "/1/15/0",
            "datapoints": {
                "/1/15/0/39/112/0": {"value": "00:11:22:AA:BB:CC"},
                "/1/15/0/39/115/0": {"value": "W123456789"},
                "/1/15/0/3/50/0": {"value": "1"},
            },
        }
    ]
}


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_kennungen_verschwinden_aus_allen_dateien(probe_modul, tmp_path):
    json_datei = tmp_path / "anlage_menus.json"
    json_datei.write_text(json.dumps({"structure": STRUKTUR, **MENUS}), encoding="utf-8")
    bericht = tmp_path / "anlage_bericht.md"
    bericht.write_text(
        "Knoten 0702BB00A1B2, MAC 001122aabbcc, Seriennummer W123456789\n", encoding="utf-8"
    )

    probe_modul.schwaerzen([json_datei, bericht], STRUKTUR, MENUS)

    for datei in (json_datei, bericht):
        text = datei.read_text(encoding="utf-8").lower()
        for kennung in ("0702bb00a1b2", "0702bb00c3d4", "aa:bb:cc", "aabbcc", "w123456789"):
            assert kennung not in text, (datei.name, kennung)
    assert "SN1-1" in bericht.read_text(encoding="utf-8")


def test_gleiche_kennung_bekommt_gleichen_platzhalter(probe_modul, tmp_path):
    datei = tmp_path / "anlage_structure.json"
    datei.write_text(json.dumps(STRUKTUR), encoding="utf-8")

    probe_modul.schwaerzen([datei], STRUKTUR, MENUS)

    knoten = json.loads(datei.read_text(encoding="utf-8"))
    assert [k["neuronId"] for k in knoten] == ["SN1-1", "SN1-2"]


def test_knoten_nur_in_der_knotenliste_werden_geschwaerzt(probe_modul, tmp_path):
    """Das Touch steht nicht in der Struktur, nur in `/api/1.0/nodes` der Endpunktsuche."""
    endpunkte = tmp_path / "anlage_endpunkte.json"
    endpunkte.write_text(
        json.dumps(
            {
                "vorhanden": [
                    {
                        "pfad": "/api/1.0/nodes",
                        "inhalt": [
                            {"nodeId": 100, "neuronId": "0702bb00e5f6"},
                            {"nodeId": 15, "neuronId": "0702bb00a1b2"},
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    probe_modul.schwaerzen([endpunkte], STRUKTUR, MENUS)
    probe_modul.schwaerzen([endpunkte], STRUKTUR, MENUS)

    knoten = json.loads(endpunkte.read_text(encoding="utf-8"))["vorhanden"][0]["inhalt"]
    assert [k["neuronId"] for k in knoten] == ["SN1-3", "SN1-1"]


def test_geraeteauskunft_und_netz_werden_geschwaerzt(probe_modul, tmp_path):
    """`info/deviceinfo` und `config/network` nennen Seriennummer, Prüfnummer und MAC-Adresse."""
    endpunkte = {
        "vorhanden": [
            {
                "pfad": "/api/1.0/info/deviceinfo",
                "inhalt": {"serialnumber": "00100900000099999", "checknumber": "a1b2c3"},
            },
            {
                "pfad": "/api/1.0/config/network",
                "inhalt": {"MAC": "00:23:43:0a:bc:de", "IP": "192.0.2.10"},
            },
        ]
    }
    datei = tmp_path / "anlage_endpunkte.json"
    datei.write_text(json.dumps(endpunkte), encoding="utf-8")
    bericht = tmp_path / "anlage_bericht.md"
    bericht.write_text("Seriennummer 00100900000099999, MAC 0023430ABCDE\n", encoding="utf-8")

    probe_modul.schwaerzen([datei, bericht], [], None)

    for pfad in (datei, bericht):
        text = pfad.read_text(encoding="utf-8").lower()
        for kennung in ("00100900000099999", "a1b2c3", "0a:bc:de", "0abcde"):
            assert kennung not in text, (pfad.name, kennung)
    inhalt = json.loads(datei.read_text(encoding="utf-8"))["vorhanden"]
    assert inhalt[0]["inhalt"] == {"serialnumber": "<seriennummer>", "checknumber": "<pruefnummer>"}
    assert inhalt[1]["inhalt"]["IP"] == "<ip>"


def test_netzangaben_der_steuerung_werden_geschwaerzt(probe_modul, tmp_path):
    netz = {"DHCP": True, "IP": "192.0.2.100", "SubnetMask": "255.255.255.0"}
    netz |= {"Gateway": "192.0.2.1", "DNS": "198.51.100.53", "MAC": "00:23:43:0a:bc:de"}
    datei = tmp_path / "anlage_endpunkte.json"
    datei.write_text(json.dumps({"inhalt": netz}), encoding="utf-8")
    protokoll = tmp_path / "anlage_bericht.md"
    protokoll.write_text(
        "GET http://192.0.2.100/api, Router 192.0.2.1, Nachbar 192.0.2.15\n", encoding="utf-8"
    )

    probe_modul.schwaerzen([datei, protokoll], [], None)

    inhalt = json.loads(datei.read_text(encoding="utf-8"))["inhalt"]
    assert inhalt == {
        "DHCP": True,
        "IP": "<ip>",
        "SubnetMask": "<netzmaske>",
        "Gateway": "<gateway>",
        "DNS": "<dns>",
        "MAC": "<mac>",
    }
    # Eine kürzere Adresse trifft keine längere, die mit ihr beginnt.
    assert protokoll.read_text(encoding="utf-8") == (
        "GET http://<ip>/api, Router <gateway>, Nachbar <ip>\n"
    )


def test_mehrere_dns_server_werden_geschwaerzt(probe_modul, tmp_path):
    datei = tmp_path / "anlage_endpunkte.json"
    datei.write_text(json.dumps({"dns": ["198.51.100.53", "198.51.100.54"]}), encoding="utf-8")

    probe_modul.schwaerzen([datei], [], None)

    assert json.loads(datei.read_text(encoding="utf-8")) == {"dns": ["<dns>", "<dns>"]}


def test_die_adresse_aus_der_menuedatei_wird_geschwaerzt(probe_modul, tmp_path):
    datei = tmp_path / "anlage_menus.json"
    datei.write_text(json.dumps({"host": "192.0.2.10", **MENUS}), encoding="utf-8")

    probe_modul.schwaerzen([datei], STRUKTUR, {"host": "192.0.2.10", **MENUS})

    assert json.loads(datei.read_text(encoding="utf-8"))["host"] == "<ip>"


def test_kurze_werte_bleiben_stehen(probe_modul, tmp_path):
    menus = {"functions": [{"datapoints": {"/1/15/0/39/115/0": {"value": "0"}}}]}
    datei = tmp_path / "anlage_datenpunkte.csv"
    datei.write_text("oid;wert\n/1/15/0/3/50/0;0\n", encoding="utf-8")

    probe_modul.schwaerzen([datei], [], menus)

    assert datei.read_text(encoding="utf-8") == "oid;wert\n/1/15/0/3/50/0;0\n"


def test_eine_kurze_kennung_trifft_keine_laengere_zahl(probe_modul, tmp_path):
    endpunkte = tmp_path / "anlage_endpunkte.json"
    endpunkte.write_text(json.dumps({"inhalt": {"checknumber": "123456"}}), encoding="utf-8")
    werte = tmp_path / "anlage_datenpunkte.csv"
    werte.write_text("oid;wert\n/1/60/0/20/112/0;1234567\n/1/60/0/9/1/0;123456\n", encoding="utf-8")

    probe_modul.schwaerzen([endpunkte, werte], [], None)

    assert werte.read_text(encoding="utf-8") == (
        "oid;wert\n/1/60/0/20/112/0;1234567\n/1/60/0/9/1/0;<pruefnummer>\n"
    )


def test_das_protokoll_wird_vor_dem_packen_geschwaerzt(probe_modul, tmp_path, monkeypatch):
    import zipfile

    monkeypatch.setattr(probe_modul, "_im_explorer_zeigen", lambda _datei: None)
    ziel = tmp_path / "probe"
    ziel.mkdir()
    menus = ziel / "anlage_menus.json"
    menus.write_text(json.dumps(MENUS), encoding="utf-8")
    log = ziel / "sonde.log"
    log.write_text("Knoten 0702bb00a1b2, Seriennummer W123456789\n", encoding="utf-8")
    ergebnis = {
        "host": "192.0.2.10",
        "ok": True,
        "datapoints": 3,
        "seconds": 1.0,
        "files": [str(menus)],
        "ersatz": probe_modul._ersatzpaare([], STRUKTUR, MENUS),
    }

    assert probe_modul._abschluss([ergebnis], ziel, log) == 0

    with zipfile.ZipFile(next(tmp_path.glob("heatnexus-abzug-*.zip"))) as abzug:
        text = abzug.read("probe/sonde.log").decode("utf-8").lower()
    assert "0702bb00a1b2" not in text and "w123456789" not in text


def test_das_archiv_nennt_die_adresse_nicht_im_dateinamen(probe_modul, tmp_path, monkeypatch):
    import zipfile

    monkeypatch.setattr(probe_modul, "_im_explorer_zeigen", lambda _datei: None)
    ziel = tmp_path / "probe"
    ziel.mkdir()
    menus = ziel / "192.0.2.10_menus.json"
    menus.write_text(json.dumps(MENUS), encoding="utf-8")
    log = ziel / "sonde.log"
    log.write_text("Anlage 192.0.2.10\n", encoding="utf-8")
    ergebnis = {
        "host": "192.0.2.10",
        "ok": True,
        "datapoints": 3,
        "seconds": 1.0,
        "files": [str(menus)],
        "ersatz": probe_modul._ersatzpaare([], STRUKTUR, {"host": "192.0.2.10", **MENUS}),
    }

    assert probe_modul._abschluss([ergebnis], ziel, log) == 0

    with zipfile.ZipFile(next(tmp_path.glob("heatnexus-abzug-*.zip"))) as abzug:
        namen = abzug.namelist()
        protokoll = abzug.read("probe/sonde.log").decode("utf-8")
    assert sorted(namen) == ["probe/anlage1_menus.json", "probe/sonde.log"]
    assert "192.0.2.10" not in protokoll


def test_kennungen_aus_der_objektabfrage_werden_geschwaerzt(probe_modul, tmp_path):
    """Im Menü leer, in der Objektabfrage gefüllt: MAC und Seriennummer verschwinden trotzdem."""
    menus = {
        "functions": [
            {
                "prefix": "/1/60/0",
                "datapoints": {
                    "/1/60/0/39/112/0": {"value": ""},
                    "/1/60/0/39/115/0": {"value": ""},
                },
            }
        ]
    }
    objekte = tmp_path / "anlage_objekte.json"
    objekte.write_text(
        json.dumps(
            {
                "/1/60/0/39/112/0": {
                    "data": {"OID": "/1/60/0/39/112/0", "value": "00-23-43-0A-BC-DE"}
                },
                "/1/60/0/39/115/0": {
                    "data": {"OID": "/1/60/0/39/115/0", "value": "0199999999999999999"}
                },
            }
        ),
        encoding="utf-8",
    )

    probe_modul.schwaerzen([objekte], STRUKTUR, menus)

    text = objekte.read_text(encoding="utf-8")
    assert "00-23-43-0A-BC-DE" not in text
    assert "0199999999999999999" not in text
    assert "<mac>" in text and "<seriennummer>" in text


def test_das_protokoll_nennt_weder_adresse_mit_port_noch_den_ordner(
    probe_modul, tmp_path, monkeypatch
):
    import zipfile

    monkeypatch.setattr(probe_modul, "_im_explorer_zeigen", lambda _datei: None)
    ziel = tmp_path / "probe"
    ziel.mkdir()
    menus = ziel / "192.0.2.10_8080_menus.json"
    menus.write_text(json.dumps(MENUS), encoding="utf-8")
    log = ziel / "sonde.log"
    log.write_text(f"Anlage 192.0.2.10:8080\n      -> {menus}\n", encoding="utf-8")
    ergebnis = {
        "host": "192.0.2.10:8080",
        "ok": True,
        "datapoints": 3,
        "seconds": 1.0,
        "files": [str(menus)],
        "ersatz": probe_modul._ersatzpaare([], STRUKTUR, {"host": "192.0.2.10:8080", **MENUS}),
    }

    assert probe_modul._abschluss([ergebnis], ziel, log) == 0

    with zipfile.ZipFile(next(tmp_path.glob("heatnexus-abzug-*.zip"))) as abzug:
        protokoll = abzug.read("probe/sonde.log").decode("utf-8")
    assert "192.0.2.10" not in protokoll
    assert str(tmp_path) not in protokoll
    assert "anlage1_menus.json" in protokoll


def test_das_protokoll_schwaerzt_auch_die_adresse_einer_gescheiterten_anlage(
    probe_modul, tmp_path, monkeypatch
):
    import zipfile

    monkeypatch.setattr(probe_modul, "_im_explorer_zeigen", lambda _datei: None)
    ziel = tmp_path / "probe"
    ziel.mkdir()
    menus = ziel / "192.0.2.10_menus.json"
    menus.write_text(json.dumps(MENUS), encoding="utf-8")
    log = ziel / "sonde.log"
    log.write_text("Anlage 192.0.2.10\nAnlage 192.0.2.11 antwortet nicht\n", encoding="utf-8")
    gut = {
        "host": "192.0.2.10",
        "ok": True,
        "datapoints": 3,
        "seconds": 1.0,
        "files": [str(menus)],
        "ersatz": probe_modul._ersatzpaare([], STRUKTUR, {"host": "192.0.2.10", **MENUS}),
    }

    assert probe_modul._abschluss([gut, {"host": "192.0.2.11", "ok": False}], ziel, log) == 0

    with zipfile.ZipFile(next(tmp_path.glob("heatnexus-abzug-*.zip"))) as abzug:
        protokoll = abzug.read("probe/sonde.log").decode("utf-8")
    assert "192.0.2.11" not in protokoll and "192.0.2.10" not in protokoll


def test_fremde_adressen_im_freitext_werden_geschwaerzt(probe_modul, tmp_path):
    """Adressen anderer Geräte nennt kein Feld der Anlage; nur das Muster findet sie."""
    protokoll = tmp_path / "sonde.log"
    protokoll.write_text(
        "Antwort von 192.0.2.7:8080, dann 192.0.2.9.\nZugriff 192.0.2.5, MAC 00-11-22-aa-bb-cc\n",
        encoding="utf-8",
    )

    probe_modul.schwaerzen([protokoll], [], None)

    assert protokoll.read_text(encoding="utf-8") == (
        "Antwort von <ip>:8080, dann <ip>.\nZugriff <ip>, MAC <mac>\n"
    )


def test_adressen_nach_einem_umbruch_in_json_werden_geschwaerzt(probe_modul, tmp_path):
    """JSON schreibt den Umbruch als Buchstaben; er darf die Adresse danach nicht verdecken."""
    datei = tmp_path / "anlage_endpunkte.json"
    datei.write_text(
        json.dumps({"inhalt": "Zugriffe\n192.0.2.7\r\n00-11-22-aa-bb-cc\tEnde"}), encoding="utf-8"
    )

    probe_modul.schwaerzen([datei], [], None)

    inhalt = json.loads(datei.read_text(encoding="utf-8"))["inhalt"]
    assert inhalt == "Zugriffe\n<ip>\r\n<mac>\tEnde"


@pytest.mark.parametrize(
    "text",
    [
        '"vsnStack": "1.2.3.0"',
        "Fassung 2.192.0.2.7",
        "255.255.255.0",
        "0.10.5.0",
        "06:00-08:00-12:00",
        "2026-12-23-02-41-36",
    ],
)
def test_versionen_und_zeiten_bleiben_stehen(probe_modul, tmp_path, text):
    datei = tmp_path / "anlage_endpunkte.json"
    datei.write_text(text, encoding="utf-8")

    assert probe_modul.schwaerzen([datei], [], None) == []
    assert datei.read_text(encoding="utf-8") == text
