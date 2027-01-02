"""Was auf der Geräteseite in Home Assistant steht.

Modell, Software- und Hardwarestand und Seriennummer liefert die Anlage selbst;
die Seriennummer bildet ohnehin schon jede Entitätskennung. Als Modell darf
deshalb nicht der von Hand vergebene Name stehen, sondern die Art des Geräts.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from .conftest import felder, ha_fehlt, requires_ha

pytestmark = requires_ha()

if not ha_fehlt():
    from custom_components.heatnexus import entity


def geraet_info(*angaben) -> dict:
    return felder(entity.geraet_info(*angaben))


def steuerung_info(*angaben) -> dict:
    return felder(entity.steuerung_info(*angaben))


PREFIX = "/1/15/0"


def _coordinator(oids: dict | None = None, neuronen: dict | None = None):
    coordinator = MagicMock()
    coordinator.label = "Heizhaus"
    coordinator.host = "192.0.2.10"
    coordinator.client.port = 80
    coordinator.data = {"oids": oids or {}}
    coordinator.client.neuron_by_node = neuronen or {}
    coordinator.client.steuerung_kennung = lambda: "steuerung-0702"
    return coordinator


def _beschreibung(**rest):
    eintrag = {
        "device_id": "0702-15-0",
        "device_name": "Nebengebäude",
        "prefix": PREFIX,
        "fct_type": 14,
    }
    eintrag.update(rest)
    return eintrag


def test_modell_sagt_was_das_geraet_ist():
    """Nicht, wie der Nutzer es genannt hat – das steht schon im Namen."""
    info = geraet_info(_coordinator(), _beschreibung())
    assert info["model"] == "Heizkreis (UML/UMLZ)"
    assert info["name"] == "Heizhaus · Nebengebäude"


def test_unbekannter_funktionstyp_nimmt_die_werksbezeichnung():
    """Was die Anlage über den Baustein sagt, schlägt jeden vergebenen Namen.

    Für Baureihen, die hier nicht stehen, ist das die einzige belastbare
    Angabe – die kuratierte Tabelle kennt sie nicht.
    """
    coordinator = _coordinator()
    coordinator.client.werksbezeichnung = {"15": "UMUMLZ"}
    assert geraet_info(coordinator, _beschreibung(fct_type=99))["model"] == "UMUMLZ"


def test_ohne_werksbezeichnung_bleibt_der_anlagenname():
    coordinator = _coordinator()
    coordinator.client.werksbezeichnung = {}
    assert geraet_info(coordinator, _beschreibung(fct_type=99))["model"] == "Nebengebäude"


def test_die_kuratierte_bezeichnung_geht_vor():
    """Sie sagt, was das Gerät *tut*; die Werksbezeichnung nur, wie es heißt."""
    coordinator = _coordinator()
    coordinator.client.werksbezeichnung = {"15": "UMUMLZ"}
    assert geraet_info(coordinator, _beschreibung())["model"] == "Heizkreis (UML/UMLZ)"


def test_seriennummer_kommt_vom_knoten():
    info = geraet_info(_coordinator(neuronen={"15": "0702ab12cd34"}), _beschreibung())
    assert info["serial_number"] == "0702ab12cd34"


def test_die_seriennummer_steht_an_jedem_geraet():
    """Nicht nur an Heizkreisen.

    Das Feld ``prefix`` führt nur die Thermostat-Beschreibung; alle übrigen
    tragen ihre Adresse allein in der OID. Ohne den Rückgriff darauf bliebe die
    Geräteseite von Kessel, Puffer und Modulen leer.
    """
    beschreibung = _beschreibung(oid="/1/15/0/0/7/0")
    beschreibung.pop("prefix")
    info = geraet_info(_coordinator(neuronen={"15": "0702ab12cd34"}), beschreibung)
    assert info["serial_number"] == "0702ab12cd34"


def test_der_softwarestand_steht_an_jedem_geraet():
    coordinator = _coordinator(oids={f"{PREFIX}/4/92/0": "V 1.11"})
    beschreibung = _beschreibung(oid=f"{PREFIX}/0/7/0")
    beschreibung.pop("prefix")
    assert geraet_info(coordinator, beschreibung)["sw_version"] == "V 1.11"


def test_software_und_hardwarestand_stehen_am_geraet():
    coordinator = _coordinator(
        oids={f"{PREFIX}/4/92/0": "V 1.11", f"{PREFIX}/4/93/0": "E1"},
    )
    info = geraet_info(coordinator, _beschreibung())
    assert info["sw_version"] == "V 1.11"
    assert info["hw_version"] == "E1"


@pytest.mark.parametrize("wert", [None, "", "   "])
def test_ohne_wert_bleibt_das_feld_leer(wert):
    """Ein leeres Feld ist ehrlich; „unbekannt" wäre eine Behauptung.

    Beim ersten Start ist die Anlage noch nicht fertig eingelesen – dann gibt
    es die Stände schlicht noch nicht.
    """
    coordinator = _coordinator(oids={f"{PREFIX}/4/92/0": wert})
    assert "sw_version" not in geraet_info(coordinator, _beschreibung())


# ---------------------------------------------------------------------------
# Die Steuerung selbst
# ---------------------------------------------------------------------------
def test_steuerung_nennt_modell_und_firmwarestand():
    """Die Steuerung kennt sich selbst – sie muss nur gefragt werden."""
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = {
        "device": "MB6621",
        "version": "0.10.1",
        "serialnumber": "00100918030106159",
    }
    info = steuerung_info(coordinator)
    assert info["model"] == "InfoWIN Touch"
    assert info["model_id"] == "MB6621"
    assert info["sw_version"] == "0.10.1"


def test_der_touch_heisst_infowin_touch():
    """Die Gerätekennung bleibt als Modellkennung erhalten."""
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = {
        "device": "mb6620-TEM/MB6621",
        "version": "v2.0.11",
        "serialnumber": "00100400000000001",
    }

    info = steuerung_info(coordinator)

    assert info["model"] == "InfoWIN Touch"
    assert info["model_id"] == "mb6620-TEM/MB6621"


@pytest.mark.parametrize(
    ("geraet", "seriennummer", "name"),
    [
        ("mb6620-TEM/MB6621", "00100400000000001", "InfoWIN Touch"),
        ("MB6621", "00100900000000001", "InfoWIN Touch"),
        ("MB6621", "00100600000000001", "Webserver Touch"),
        ("dhcom1bimx6ull_infowin-nand-DH/IWP05", "01198200000000001", "InfoWIN Plus"),
        ("", "00100900000000001", "InfoWIN Touch"),
        ("MB6621", "99999900000000001", None),
        ("MB6621", "001009", None),
        # Eine unbekannte oder fehlende Produktkennung nimmt dem Gerät den Namen nicht.
        ("mb6620-TEM/MB6621", "00100500000000001", "InfoWIN Touch"),
        ("mb6620-TEM/MB6621", "", "InfoWIN Touch"),
        ("dhcom1bimx6ull/IWP05", "01198100000000001", "InfoWIN Plus"),
        ("dhcom1bimx6ull/IWP05", "", "InfoWIN Plus"),
        ("MB6621", "<seriennummer>", None),
        ("MB6621", None, None),
        ("", None, None),
    ],
)
def test_die_produktkennung_entscheidet_ueber_den_namen(geraet, seriennummer, name):
    """`MB6621` melden zwei Produkte; ohne lesbare Seriennummer bleibt die Kennung der Steuerung."""
    from custom_components.heatnexus.client.gemeinsam import steuerung_name

    auskunft = {"device": geraet, "serialnumber": seriennummer}
    assert steuerung_name(auskunft) == name
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = auskunft
    info = steuerung_info(coordinator)
    assert info["model"] == (name or geraet or "Steuerung")
    assert info.get("model_id") == ((geraet or None) if name else None)
    assert not seriennummer or seriennummer not in str(info)


@pytest.mark.parametrize(
    ("version", "erwartet"), [("V 2.42", "2.42"), ("v2.0.11", "2.0.11"), ("0.10.8", "0.10.8")]
)
def test_die_fassung_steht_ohne_v_und_ohne_leerzeichen(version, erwartet):
    from custom_components.heatnexus.abrufwahl import fassung

    assert fassung({"version": version}) == erwartet


@pytest.mark.parametrize(
    ("auskunft", "erwartet"),
    [
        ({"version": "0.10.1", "lonapp": "V 1.02"}, "0.10.1 (LON V 1.02)"),
        (
            {"version": "V 2.42", "vsnGui": "V 2.42", "vsnStack": "1.2.1.1"},
            "V 2.42 (Stack 1.2.1.1)",
        ),
    ],
)
def test_steuerung_nennt_ihre_bausteine(auskunft, erwartet):
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = {"device": "MB6621", **auskunft}
    assert steuerung_info(coordinator)["sw_version"] == erwartet


def test_steuerung_zeigt_keine_seriennummer():
    """Die Seriennummer bleibt von der Geräteseite fern.

    Sie identifiziert die Anlage, und von dieser Seite wandern Bildschirmabzüge
    in Fehlerberichte.
    """
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = {"device": "MB6621", "serialnumber": "00100918030106159"}
    assert "serial_number" not in steuerung_info(coordinator)


@pytest.mark.parametrize(
    ("host", "port", "url"),
    [
        ("192.0.2.10", 80, "http://192.0.2.10"),
        ("192.0.2.10", 8080, "http://192.0.2.10:8080"),
        ("2001:db8::1", 8080, "http://[2001:db8::1]:8080"),
        ("192.0.2.29:8080", 80, "http://192.0.2.29:8080"),
    ],
)
def test_der_verweis_fuehrt_ueber_den_eingetragenen_port(host, port, url):
    """Hinter einer Weiterleitung landete Port 80 beim Router, nicht beim Bediengerät."""
    from yarl import URL

    coordinator = _coordinator()
    coordinator.host = host
    coordinator.client.port = port
    coordinator.client.nur_lesend = False
    coordinator.client.geraeteinfo = {}

    verweis = steuerung_info(coordinator)["configuration_url"]

    assert verweis == url
    assert URL(verweis).host


def test_steuerung_ohne_auskunft_bleibt_benutzbar():
    """Ältere Steuerungen beantworten den Endpunkt nicht."""
    coordinator = _coordinator()
    coordinator.client.geraeteinfo = {}
    info = steuerung_info(coordinator)
    assert info["model"] == "Steuerung"
    assert "sw_version" not in info


@pytest.mark.parametrize("ohne_adresse", [{"node_id": "62"}, {"type": "refresh", "node_id": "62"}])
def test_entitaeten_ohne_adresse_nennen_dasselbe_modell(ohne_adresse):
    """Status, Meldung und Abfragetaste tragen keine Adresse; die Klasse kommt vom Knoten."""
    coordinator = _coordinator()
    coordinator.client.geraeteklasse = {"62": "1417"}
    mit = _beschreibung(fct_type=7, oid="/1/62/0/50/5/0")
    mit.pop("prefix")
    ohne = _beschreibung(fct_type=7, **ohne_adresse)
    ohne.pop("prefix")
    assert geraet_info(coordinator, ohne)["model"] == geraet_info(coordinator, mit)["model"]
    assert geraet_info(coordinator, mit)["model"] == "AeroWIN EVO Wärmepumpe"


class _Datenklasse(dict):
    """Wie DeviceInfo ab HA 2026.12: Felder nur beim Anlegen, kein Setzen per Schlüssel."""

    def __setitem__(self, schluessel, wert):
        raise AssertionError(f"DeviceInfo['{schluessel}'] nachträglich gesetzt")


def test_geraeteangaben_entstehen_in_einem_aufruf(monkeypatch):
    import custom_components.heatnexus.entity as entity

    monkeypatch.setattr(entity, "DeviceInfo", _Datenklasse)
    coordinator = _coordinator(
        oids={f"{PREFIX}/4/92/0": "V 1.11", f"{PREFIX}/4/93/0": "E1"},
        neuronen={"15": "0702ab12cd34"},
    )
    info = geraet_info(coordinator, _beschreibung())
    assert info["serial_number"] == "0702ab12cd34"
    assert info["sw_version"] == "V 1.11"
