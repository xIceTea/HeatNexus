"""Einrichtung mit Adresse und Zugang: Schritt `user`, danach der Abschluss `fertig`."""

from __future__ import annotations

import re
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from . import test_einrichtungsablauf as _ablauf
from .conftest import ha_fehlt, requires_frontend, requires_ha, requires_moderne_ha
from .test_einrichtung import AttrappenClient

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

if not ha_fehlt():  # pragma: no branch - ohne HA wird die Datei übersprungen
    from custom_components.heatnexus.const import CONF_SYSTEMS, DOMAIN, MAX_SYSTEMS

_eigene_integration = _ablauf._eigene_integration
_aufraeumen = _ablauf._aufraeumen

A, B = "192.0.2.10", "192.0.2.20"
KENNUNG_A, KENNUNG_B = "0000ABCD1234", "00001111AAAA"
NUMMER = "{}00000000001"
OHNE_TOUCH = {"device": "MB6621", "version": "0.10.8", "serialnumber": NUMMER.format("001006")}
TOUCH_0 = {**OHNE_TOUCH, "serialnumber": NUMMER.format("001009")}
PLUS = {
    "device": "dhcom1bimx6ull_infowin-nand-DH/IWP05",
    "version": "V 2.42",
    "serialnumber": NUMMER.format("011982"),
}
TOUCH_2 = {
    "device": "mb6620-TEM/MB6621",
    "version": "v2.0.11",
    "serialnumber": NUMMER.format("001004"),
}
TOUCH_3 = {**TOUCH_2, "version": "v3.3.0"}
HINWEISE = (
    "server_aus",
    "server_aus_ohne_register",
    "ohne_register",
    "port_zu",
    "weiterleitung",
)


def _struktur(kennung: str = KENNUNG_A, *weitere: dict) -> list[dict]:
    kessel = {"fctId": 0, "fctType": 9, "lock": False, "name": "Kessel"}
    return [{"nodeId": 60, "neuronId": kennung, "functions": [kessel, *weitere]}]


class Netz:
    """Die Steuerungen je Adresse; was der Ablauf fragt, bleibt in dieser Attrappe."""

    def __init__(self, info=None, modbus=(None, None), energy_pilot=None, je_host=None) -> None:
        """Ohne Vorgabe antwortet jede Adresse mit derselben Steuerung."""
        self.info, self.je_host = OHNE_TOUCH if info is None else info, je_host or {}
        self.modbus = AsyncMock(return_value=modbus)
        self.energy_pilot = AsyncMock(return_value=energy_pilot)

    async def verbinden(self, host, *_args, geraeteinfo=None, **_kwargs) -> list:
        antwort = self.je_host.get(host, _struktur())
        if isinstance(antwort, Exception):
            raise antwort
        if geraeteinfo is not None:
            geraeteinfo.update(self.info)
        return antwort

    def __enter__(self) -> Netz:
        """Die Attrappen einsetzen."""
        ziel = "custom_components.heatnexus.config_flow."
        self._patches = [
            patch(ziel + "validate_connection", self.verbinden),
            patch(ziel + "modbus_vorschau", self.modbus, create=True),
            patch(ziel + "wert_lesen", self.energy_pilot),
            patch("custom_components.heatnexus.WindhagerHttpClient", AttrappenClient),
        ]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *_exc) -> None:
        """Die Attrappen wieder herausnehmen."""
        for p in self._patches:
            p.stop()


def _zugang(host: str = A, **zusatz: Any) -> dict:
    return {"host": host, "password": "geheim", **zusatz}


async def _anfang(hass) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})


async def _weiter(hass, ablauf: dict, eingabe: dict) -> dict:
    ablauf = await hass.config_entries.flow.async_configure(ablauf["flow_id"], eingabe)
    await hass.async_block_till_done()
    return ablauf


async def _bis_fertig(hass, **zusatz: Any) -> dict:
    return await _weiter(hass, await _anfang(hass), _zugang(**zusatz))


def _kennung_des_ablaufs(hass, ablauf: dict) -> str | None:
    return hass.config_entries.flow.async_get(ablauf["flow_id"])["context"].get("unique_id")


def _felder(ablauf: dict) -> list[str]:
    return [str(k) for k in ablauf["data_schema"].schema]


def _abschnitte(ablauf: dict) -> list[str]:
    from homeassistant.data_entry_flow import section

    return [str(k) for k, v in ablauf["data_schema"].schema.items() if isinstance(v, section)]


def _schritt(sprache: str, name: str = "fertig") -> dict:
    return _ablauf_texte()[sprache]["config"]["step"][name]


def _ablauf_texte() -> dict[str, dict]:
    import json

    from .conftest import COMPONENT_DIR

    ordner = COMPONENT_DIR / "translations"
    return {d.stem: json.loads(d.read_text(encoding="utf-8")) for d in ordner.glob("*.json")}


# ---------------------------------------------------------------------------
# Ablauf
# ---------------------------------------------------------------------------
async def test_der_ablauf_hat_genau_zwei_schritte(hass):
    with Netz():
        erster = await _anfang(hass)
        zweiter = await _weiter(hass, erster, _zugang())
        ende = await _weiter(hass, zweiter, {})

    assert (erster["type"], erster["step_id"]) == ("form", "user")
    assert _felder(erster) == ["host", "password", "anschluss"]
    assert (zweiter["type"], zweiter["step_id"]) == ("form", "fertig")
    assert ende["type"] == "create_entry"


async def test_der_neue_eintrag_traegt_die_vorgaben_und_keine_abweichung(hass):
    with Netz(TOUCH_3):
        ablauf = await _weiter(hass, await _bis_fertig(hass), {})

    eintrag = ablauf["result"]
    assert eintrag.options == {
        "update_interval": 60,
        "dashboard": False,
        "panel": True,
        "sprache": "auto",
        "sprache_anlage": "wie_heatnexus",
        "erster_start": True,
        A: {
            "levels": ["info", "operate", "service"],
            "enable_advanced": False,
            "writable_advanced": False,
            "zeitwerte": False,
            "lon_grundumfang": True,
            "lon_schreiben": False,
            "zusatzwerte": [],
            "kesselart": "auto",
            "kesselwert": "leistung",
            "modulpumpe": False,
            "marken": [],
            "marken_status": [],
            "laufzeit_tage": 60,
        },
    }
    assert not {"profil", "lon", "modbus", "modbus_port"} & set(eintrag.options[A])
    assert (eintrag.version, eintrag.minor_version) == (2, 2)
    assert eintrag.data[CONF_SYSTEMS] == [
        {
            "label": eintrag.data[CONF_SYSTEMS][0]["label"],
            "host": A,
            "port": 80,
            "username": "USER",
            "password": "geheim",
            "kennung": "0000ABCD1234",
        }
    ]


async def test_ein_neuer_eintrag_legt_kein_dashboard_an_und_nimmt_keines_weg(hass):
    from homeassistant.components.frontend import DATA_PANELS

    from custom_components.heatnexus.const import DASHBOARD_URL, PANEL_URL

    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        await _weiter(hass, await _bis_fertig(hass), {})
        assert DASHBOARD_URL not in hass.data[DATA_PANELS]
        assert PANEL_URL in hass.data[DATA_PANELS]

        # Dieser Eintrag führt keinen Schlüssel „dashboard“: Er behält es.
        bestand = _ablauf._eintrag_mit_wahl(hass, B, KENNUNG_B, {})
        assert await hass.config_entries.async_setup(bestand.entry_id)
        await hass.async_block_till_done()

    assert DASHBOARD_URL in hass.data[DATA_PANELS]


async def test_die_bezeichnung_steht_am_eintrag_leer_gilt_die_vorgabe(hass):
    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        erste = await _bis_fertig(hass)
        ohne = (await _weiter(hass, erste, {}))["result"]
        mit = await _weiter(hass, await _bis_fertig(hass, host=B), {"label": " Keller "})

    vorgabe = erste["description_placeholders"]["vorgabe"]
    assert "1" in vorgabe and ohne.data[CONF_SYSTEMS][0]["label"] == vorgabe
    assert mit["result"].data[CONF_SYSTEMS][0]["label"] == "Keller"


# ---------------------------------------------------------------------------
# Kennung des Eintrags
# ---------------------------------------------------------------------------
async def test_nach_einem_fund_gilt_die_kennung_aus_den_seriennummern(hass):
    with Netz():
        fund = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "zeroconf"}, data=_ablauf._mdns(B)
        )
        kennung_des_funds = _kennung_des_ablaufs(hass, fund)
        feld = next(k for k in fund["data_schema"].schema if k == "host")
        assert fund["step_id"] == "user" and feld.default() == B

        ablauf = await _weiter(hass, fund, {"password": "geheim"})
        # Vor dem Anlegen bleibt die Kennung des Funds, sonst griffe „Ignorieren“ ins Leere.
        assert kennung_des_funds and _kennung_des_ablaufs(hass, ablauf) == kennung_des_funds

        ablauf = await _weiter(hass, ablauf, {})

    assert ablauf["result"].unique_id == KENNUNG_A
    assert ablauf["result"].data[CONF_SYSTEMS][0]["host"] == B


async def test_eine_weitere_steuerung_fuehrt_zum_ersten_schritt_zurueck(hass):
    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        ablauf = await _weiter(hass, await _bis_fertig(hass), {"label": "Haus", "weitere": True})
        assert ablauf["step_id"] == "user"
        ablauf = await _weiter(hass, ablauf, _zugang(B))
        assert ablauf["step_id"] == "fertig"
        ablauf = await _weiter(hass, ablauf, {"label": "Stall"})

    eintrag = ablauf["result"]
    assert eintrag.unique_id == f"{KENNUNG_B}-{KENNUNG_A}"
    assert [(s["label"], s["host"]) for s in eintrag.data[CONF_SYSTEMS]] == [
        ("Haus", A),
        ("Stall", B),
    ]
    assert eintrag.options[A] == eintrag.options[B]


async def test_dieselbe_adresse_mit_anderem_port_kommt_nicht_doppelt(hass):
    with Netz() as netz:
        ablauf = await _weiter(hass, await _bis_fertig(hass), {"weitere": True})
        netz.je_host = {A: _struktur(KENNUNG_B)}
        ablauf = await _weiter(hass, ablauf, _zugang(anschluss={"port": 8081}))

    assert (ablauf["step_id"], ablauf["errors"]) == ("user", {"base": "already_configured"})


async def test_ohne_seriennummer_bleibt_die_adresse_die_kennung(hass):
    stumm = [{"nodeId": 60, "functions": []}]
    with Netz(je_host={A: stumm, B: _struktur(KENNUNG_B)}):
        ablauf = await _weiter(hass, await _bis_fertig(hass), {"weitere": True})
        ablauf = await _weiter(hass, ablauf, _zugang(B))
        ablauf = await _weiter(hass, ablauf, {})

    assert ablauf["result"].unique_id == "-".join(sorted((A, KENNUNG_B)))


async def test_die_letzte_moegliche_steuerung_bietet_keine_weitere_an(hass):
    hosts = [f"192.0.2.{30 + i}" for i in range(MAX_SYSTEMS)]
    with Netz(je_host={h: _struktur(f"0000AAAA000{i}") for i, h in enumerate(hosts)}):
        ablauf = await _anfang(hass)
        for i, host in enumerate(hosts):
            ablauf = await _weiter(hass, ablauf, _zugang(host))
            assert ("weitere" in _felder(ablauf)) is (i < MAX_SYSTEMS - 1)
            if i < MAX_SYSTEMS - 1:
                ablauf = await _weiter(hass, ablauf, {"weitere": True})


async def test_ein_liegen_gebliebener_ablauf_sperrt_den_naechsten_nicht(hass):
    """Ohne „Abbrechen“ geschlossen bleibt ein Ablauf offen; die Seriennummer gehört noch niemandem."""
    with Netz():
        liegen = await _bis_fertig(hass)
        ablauf = await _bis_fertig(hass)
        assert (liegen["step_id"], ablauf["step_id"]) == ("fertig", "fertig")
        assert (await _weiter(hass, ablauf, {}))["type"] == "create_entry"
        spaeter = await _weiter(hass, liegen, {})
        assert (spaeter["type"], spaeter["reason"]) == ("abort", "already_configured")

    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_eine_inzwischen_eingerichtete_steuerung_kommt_in_keinen_zweiten_eintrag(hass):
    """Der andere Eintrag führt zwei Steuerungen und damit eine andere Kennung."""
    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        liegen = await _bis_fertig(hass)
        beide = await _weiter(hass, await _bis_fertig(hass), {"weitere": True})
        beide = await _weiter(hass, await _weiter(hass, beide, _zugang(B)), {})
        assert beide["type"] == "create_entry"

        spaeter = await _weiter(hass, liegen, {})

    assert (spaeter["type"], spaeter["reason"]) == ("abort", "already_configured")


@pytest.mark.parametrize(
    ("sprache", "titel", "name"), [("de", "Heizung", "Anlage 1"), ("en", "Heating", "System 1")]
)
async def test_der_erste_eintrag_heisst_in_der_sprache_von_home_assistant(
    hass, sprache, titel, name
):
    hass.config.language = sprache
    with Netz():
        eintrag = (await _weiter(hass, await _bis_fertig(hass), {}))["result"]

    assert (eintrag.title, eintrag.data[CONF_SYSTEMS][0]["label"]) == (titel, name)


async def test_ein_zweiter_eintrag_traegt_den_namen_der_steuerung_im_titel(hass):
    with Netz(je_host={B: _struktur(KENNUNG_B)}):
        erster = (await _weiter(hass, await _bis_fertig(hass), {"label": "Haus"}))["result"]
        ablauf = await _bis_fertig(hass, host=B)
        zweiter = (await _weiter(hass, ablauf, {"label": "Stall"}))["result"]

    assert zweiter.title == f"{erster.title} · Stall"


async def test_der_name_steht_oben_und_ist_vorbelegt(hass):
    with Netz():
        ablauf = await _bis_fertig(hass)

    erstes = next(iter(ablauf["data_schema"].schema))
    vorgabe = ablauf["description_placeholders"]["vorgabe"]
    assert erstes == "label" and erstes.description == {"suggested_value": vorgabe}


# ---------------------------------------------------------------------------
# Fehler im ersten Schritt
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
async def test_der_erste_schritt_sagt_woher_das_passwort_kommt(hass, sprache):
    ablauf = await _anfang(hass)

    text = _schritt(sprache, "user")["data_description"]["password"]
    assert "123" in text and "{anleitung}" in text
    assert ablauf["description_placeholders"]["anleitung"].endswith("#passwort-herausfinden")


# ---------------------------------------------------------------------------
# Zusammenfassung
# ---------------------------------------------------------------------------
LON = {"fctId": 1, "fctType": -1, "lock": False, "name": "NV's"}


@pytest.mark.parametrize("name", ["-", " - ", "", None])
def test_eine_funktion_ohne_namen_erscheint_mit_ihrer_bauart(name):
    from custom_components.heatnexus.formulare import beschreibe

    knoten = {
        "nodeId": 60,
        "functions": [
            {"fctId": 0, "fctType": 6, "lock": False, "name": name},
            {"fctId": 1, "fctType": 999, "lock": False, "name": name},
        ],
    }
    assert beschreibe([knoten]) == "Gas-/Ölkessel"
    assert beschreibe([knoten], lambda _: "Boiler") == "Boiler"


def test_der_kessel_steht_vor_den_modulen():
    from custom_components.heatnexus.formulare import beschreibe

    def knoten(nummer, art, name):
        funktion = {"fctId": 0, "fctType": art, "lock": False, "name": name}
        return {"nodeId": nummer, "functions": [funktion]}

    struktur = [knoten(15, 15, "Wohnung"), knoten(60, 9, "Hackgut"), knoten(70, 10, "Puffer")]
    assert beschreibe(struktur) == "Hackgut, Wohnung, Puffer"


@pytest.mark.parametrize(
    ("info", "struktur", "modbus", "erwartet"),
    [
        pytest.param(OHNE_TOUCH, _struktur(), None, ["verbindung", "abruf"], id="http"),
        pytest.param(
            OHNE_TOUCH, _struktur(KENNUNG_A, LON), None, ["verbindung_lon", "abruf"], id="lon"
        ),
        pytest.param(TOUCH_0, _struktur(), None, ["verbindung", "abruf"], id="touch-0"),
        pytest.param(PLUS, _struktur(), None, ["verbindung", "abruf"], id="plus"),
        pytest.param({}, _struktur(), None, ["verbindung"], id="ohne-auskunft"),
        pytest.param(TOUCH_2, _struktur(), None, ["verbindung", "abruf_touch_2x"], id="touch-2"),
        pytest.param(TOUCH_3, _struktur(), None, ["verbindung", "abruf_touch"], id="touch-3"),
        pytest.param(
            TOUCH_3, _struktur(), "laeuft", ["modbus_laeuft", "abruf_touch"], id="modbus-laeuft"
        ),
        *(
            pytest.param(TOUCH_3, _struktur(), g, [f"modbus_{g}", "abruf_touch"], id=g)
            for g in HINWEISE
        ),
    ],
)
async def test_die_zusammenfassung_nennt_weg_und_abruf(hass, info, struktur, modbus, erwartet):
    with Netz(info, (modbus, 502 if modbus else None), je_host={A: struktur}):
        ablauf = await _bis_fertig(hass)
        platzhalter = ablauf["description_placeholders"]
        assert _abschnitte(ablauf) == erwartet
        # Der Nutzer liest nur; das Formular sendet zu einem Abschnitt nichts.
        assert (await _weiter(hass, ablauf, {}))["type"] == "create_entry"

    assert A in platzhalter["steuerung"] and "Kessel" in platzhalter["gefunden"]
    assert "NV's" not in platzhalter["gefunden"]
    if info:
        name = {"001006": "Webserver Touch", "011982": "InfoWIN Plus"}.get(
            info["serialnumber"][:6], "InfoWIN Touch"
        )
        software = info["version"].lstrip("vV ")
        assert platzhalter["steuerung"] == f"{A}, {name}, Software {software}"
    else:
        assert platzhalter["steuerung"] == A
    for sprache in _ablauf_texte():
        texte = _schritt(sprache)
        teile = [texte["description"], *texte["data_description"].values()]
        teile += [texte["sections"][name]["description"] for name in erwartet]
        genutzt = {p for t in teile for p in re.findall(r"\{(\w+)\}", t)}
        assert genutzt <= set(platzhalter), sprache


async def test_am_touch_steht_die_rechnung_im_schongang(hass):
    with Netz(TOUCH_2):
        ablauf = await _bis_fertig(hass)

    platzhalter = ablauf["description_placeholders"]
    assert float(platzhalter["schongang"]) > 0
    assert platzhalter["tage"] == "60"
    # Zahlen mit Einheit lesen sich in jeder Sprache gleich.
    for name in ("schongang", "mess", "einstell", "tage"):
        assert re.fullmatch(r"\d+( (s|min|h))?", platzhalter[name]), name
    for sprache in _ablauf_texte():
        for abschnitt in ("abruf_touch", "abruf_touch_2x"):
            text = _schritt(sprache)["sections"][abschnitt]["description"]
            assert {"schongang", "mess", "einstell", "tage"} == set(re.findall(r"\{(\w+)\}", text))
            assert ("2.x" in text) is (abschnitt == "abruf_touch_2x"), sprache


async def test_jeder_abschnitt_hat_namen_und_text_in_jeder_sprache(hass):
    from custom_components.heatnexus.formulare import ABSCHNITTE

    for sprache in _ablauf_texte():
        texte = _schritt(sprache)["sections"]
        assert set(texte) == set(ABSCHNITTE), sprache
        assert all(t["name"] and t["description"] for t in texte.values()), sprache


def test_die_modbus_hinweise_lauten_wie_in_den_optionen():
    for sprache, daten in _ablauf_texte().items():
        optionen = daten["options"]["step"]["system"]["data_description"]
        for grund in HINWEISE:
            hinweis = _schritt(sprache)["sections"][f"modbus_{grund}"]["description"]
            assert hinweis == optionen[f"modbus_{grund}"], (sprache, grund)


@pytest.mark.parametrize(
    ("sprache", "wort"), [("de", "Benachricht"), ("en", "notif"), ("nl", "melding")]
)
def test_der_abschluss_verspricht_keine_benachrichtigung(sprache, wort):
    """Die Meldung beim Einlesen ist ab Werk aus; der Text darf sie nicht ankündigen."""
    assert wort not in _schritt(sprache)["description"].lower()


# ---------------------------------------------------------------------------
# Auskunft zu Modbus TCP
# ---------------------------------------------------------------------------
BEKANNTE_KLASSE = "90010020160a0501"


@pytest.mark.parametrize(
    ("info", "programm", "antworten", "erwartet"),
    [
        (TOUCH_3, BEKANNTE_KLASSE, {"enabled": ({"enabled": False}, 200)}, "server_aus"),
        (TOUCH_3, BEKANNTE_KLASSE, {"enabled": (None, 401), "registry": (None, 401)}, None),
        (TOUCH_3, BEKANNTE_KLASSE, {"enabled": (None, 404), "registry": (None, 404)}, None),
        (TOUCH_3, BEKANNTE_KLASSE, {}, "laeuft"),
        # Ohne Touch ab 3.1.0 oder ohne Modul mit Registern fragt niemand.
        (TOUCH_2, BEKANNTE_KLASSE, "keine", None),
        (OHNE_TOUCH, BEKANNTE_KLASSE, "keine", None),
        (TOUCH_3, "90010099990a0501", "keine", None),
    ],
)
async def test_die_einrichtung_fragt_modbus_einmal_und_liest_nur(
    monkeypatch, info, programm, antworten, erwartet
):
    from custom_components.heatnexus import formulare

    gefragt: list[str] = []
    zuordnung = {
        str(int(KENNUNG_A, 16)): {"RegisterBase": 2000, "ProgramID": int(programm, 16)},
    }

    class Verbindung:
        verbunden = False
        geschlossen = 0

        def __init__(self, *_ziel) -> None: ...

        async def verbinden(self) -> None:
            self.verbunden = True

        async def schliessen(self) -> None:
            type(self).geschlossen += 1

    async def _get(_self, url, *_args, **_kwargs):
        route = url.rsplit("/", 1)[1]
        gefragt.append(route)
        vorgabe = {"enabled": ({"enabled": True}, 200), "port": (502, 200)}
        return {**vorgabe, "registry": (zuordnung, 200), **antworten}[route]

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", _get)
    monkeypatch.setattr(formulare.WindhagerHttpClient, "modbus_verbindung_bauen", Verbindung)
    struktur = _struktur()
    struktur[0]["programId"] = programm

    lage, port = await formulare.modbus_vorschau(A, "geheim", "USER", 80, struktur, info)

    assert lage == erwartet
    assert (gefragt == []) is (antworten == "keine")
    assert len(gefragt) == len(set(gefragt))
    if erwartet == "laeuft":
        assert port == 502 and Verbindung.geschlossen == 1


async def test_eine_gescheiterte_auskunft_haelt_die_einrichtung_nicht_auf(monkeypatch):
    from custom_components.heatnexus import formulare

    async def _get(*_args, **_kwargs):
        raise RuntimeError("unerwartet")

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", _get)
    struktur = _struktur()
    struktur[0]["programId"] = BEKANNTE_KLASSE

    assert await formulare.modbus_vorschau(A, "geheim", "USER", 80, struktur, TOUCH_3) == (
        None,
        None,
    )
