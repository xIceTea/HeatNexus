"""Einrichtungsdialog: Adressbereinigung und Optionsprüfung."""

from __future__ import annotations

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def flow():
    from custom_components.heatnexus import config_flow

    return config_flow


@pytest.fixture(scope="module")
def formulare():
    from custom_components.heatnexus import formulare

    return formulare


@pytest.fixture(scope="module")
def quellenflow():
    from custom_components.heatnexus import waermequelle_flow

    return waermequelle_flow


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [
        ("192.0.2.10", ("192.0.2.10", None, "")),
        (" 192.0.2.10 ", ("192.0.2.10", None, "")),
        ("http://192.0.2.10/", ("192.0.2.10", None, "")),
        ("192.0.2.10/api/1.0", ("192.0.2.10", None, "")),
        ("heizung.local", ("heizung.local", None, "")),
        # Die Schreibweise bleibt; sonst gälte derselbe Host beim Nachtragen des Ports als neu.
        ("Heizung.local:8080", ("Heizung.local", 8080, "")),
        # Ein Port im Adressfeld wird abgetrennt, nicht verworfen.
        ("192.0.2.10:8080", ("192.0.2.10", 8080, "")),
        ("http://192.0.2.10:8080/api", ("192.0.2.10", 8080, "")),
        # IPv6 steht in der Eingabe in eckigen Klammern, gespeichert ohne.
        ("[2001:db8::1]", ("2001:db8::1", None, "")),
        ("[2001:db8::1]:8080", ("2001:db8::1", 8080, "")),
        # Ohne Klammern ist eine IPv6-Adresse eindeutig, solange kein Port folgt.
        ("2001:db8::5", ("2001:db8::5", None, "")),
        ("[foo]", ("", None, "ungueltige_adresse")),
        ("http://[2001:db8::1", ("", None, "ungueltige_adresse")),
        ("192.0.2.10:0", ("", None, "ungueltiger_port")),
        ("192.0.2.10:70000", ("", None, "ungueltiger_port")),
        ("192.0.2.10:abc", ("", None, "ungueltiger_port")),
        ("", ("", None, "ungueltige_adresse")),
    ],
)
def test_clean_host(formulare, eingabe, erwartet):
    assert formulare.clean_host(eingabe) == erwartet


@pytest.mark.parametrize(
    ("eingabe", "erwartet"),
    [
        ({"host": "192.0.2.10"}, ("192.0.2.10", 80, "")),
        ({"host": "192.0.2.10", "port": 80}, ("192.0.2.10", 80, "")),
        ({"host": "192.0.2.10", "port": 8080.0}, ("192.0.2.10", 8080, "")),
        # Ein Port im Adressfeld gilt, solange das Feld „Port“ auf 80 steht.
        ({"host": "192.0.2.10:8080", "port": 80}, ("192.0.2.10", 8080, "")),
        ({"host": "192.0.2.10:8080", "port": 9000}, ("192.0.2.10", 9000, "")),
        ({"host": "192.0.2.10", "port": 0}, ("", 0, "ungueltiger_port")),
        ({"host": "192.0.2.10", "port": 65536}, ("", 0, "ungueltiger_port")),
        ({"host": ""}, ("", 0, "ungueltige_adresse")),
    ],
)
def test_adresse_lesen(formulare, eingabe, erwartet):
    assert formulare.adresse_lesen(eingabe) == erwartet


@pytest.mark.parametrize("ausnahme", ["abgewiesen", "zeitueberschreitung"])
async def test_ein_falscher_port_meldet_keine_verbindung(formulare, monkeypatch, ausnahme):
    """Nimmt unter Adresse und Port niemand an, meldet das Formular keine Verbindung."""
    import aiohttp

    from custom_components.heatnexus.exceptions import CannotConnect

    fehler = {
        "abgewiesen": aiohttp.ClientConnectionError("Verbindung abgewiesen"),
        "zeitueberschreitung": TimeoutError(),
    }[ausnahme]

    async def probe(self):
        raise fehler

    monkeypatch.setattr(formulare.WindhagerHttpClient, "probe", probe)
    with pytest.raises(CannotConnect):
        await formulare.validate_connection("192.0.2.10", "geheim", port=8080)


async def test_die_pruefung_fragt_am_angegebenen_port(formulare, monkeypatch):
    gefragt: list[str] = []

    async def get(self, url, semaphore=None):
        gefragt.append(url)
        return [{"neuronId": "k", "functions": []}], 200

    monkeypatch.setattr(formulare.WindhagerHttpClient, "_get", get)
    await formulare.validate_connection("192.0.2.10", "geheim", port=8080)

    assert gefragt == ["http://192.0.2.10:8080/api/1.0/lookup/1"]


def test_info_und_betreiberebene_sind_pflicht(formulare):
    from custom_components.heatnexus.const import (
        CONF_LEVELS,
        LEVEL_INFO,
        LEVEL_OPERATE,
    )

    options = formulare.normalize_options({CONF_LEVELS: ["service"]})
    assert LEVEL_INFO in options[CONF_LEVELS]
    assert LEVEL_OPERATE in options[CONF_LEVELS]


def test_unbekannte_ebene_wird_verworfen(formulare):
    from custom_components.heatnexus.const import CONF_LEVELS

    options = formulare.normalize_options({CONF_LEVELS: ["info", "quatsch", "oem"]})
    assert options[CONF_LEVELS] == ["info", "operate", "oem"]


def test_anlagenkennung_kommt_aus_der_seriennummer(formulare):
    """Die Kennung darf nicht an der Adresse hängen."""
    struktur = [
        {"nodeId": 60, "neuronId": "0702bb000002"},
        {"nodeId": 14, "neuronId": "0702cc000003"},
        {"nodeId": 15, "neuronId": "0702aa000001"},
    ]
    # Immer die kleinste Seriennummer – unabhängig von der Reihenfolge, in der
    # die Anlage ihre Knoten meldet.
    assert formulare.anlagenkennung(struktur) == "0702aa000001"
    assert formulare.anlagenkennung(list(reversed(struktur))) == "0702aa000001"


def test_anlagenkennung_ohne_seriennummer(formulare):
    assert formulare.anlagenkennung([{"nodeId": 1}]) == ""
    assert formulare.anlagenkennung([]) == ""


def test_menueschritt_fuer_jede_anlage(flow):
    """Auch die siebte Anlage muss einen Schritt bekommen."""
    optionen = flow.WindhagerOptionsFlow()
    assert callable(optionen.async_step_anlage_0)
    assert callable(optionen.async_step_anlage_9)
    for unbekannt in ("async_step_anlage_x", "irgendwas_anderes"):
        with pytest.raises(AttributeError):
            getattr(optionen, unbekannt)


def test_schalter_und_intervall_werden_uebernommen(formulare):
    from custom_components.heatnexus.const import (
        CONF_ENABLE_ADVANCED,
        CONF_UPDATE_INTERVAL,
        CONF_WRITABLE_ADVANCED,
    )

    options = formulare.normalize_options(
        {
            CONF_ENABLE_ADVANCED: True,
            CONF_WRITABLE_ADVANCED: True,
            CONF_UPDATE_INTERVAL: 45.0,
        }
    )
    assert options[CONF_ENABLE_ADVANCED] is True
    assert options[CONF_WRITABLE_ADVANCED] is True
    assert options[CONF_UPDATE_INTERVAL] == 45


def test_die_einrichtung_schlaegt_60_sekunden_vor(formulare):
    """Jede Anfrage belegt Platz im Protokoll des Bediengeräts; seltener fragen schont es."""
    from custom_components.heatnexus.const import CONF_UPDATE_INTERVAL

    feld = next(
        schluessel
        for schluessel in formulare.level_schema({}).schema
        if schluessel == CONF_UPDATE_INTERVAL
    )
    assert feld.default() == 60


def test_zeitwerte_sind_abwaehlbar_und_standardmaessig_aus(formulare):
    """Uhrzeiten und Datumsfelder sind Einstellwerte, keine Messwerte.

    Wer sie doch alle haben will, setzt den Haken einmal, statt jede Entität
    einzeln in Home Assistant einzuschalten.
    """
    from custom_components.heatnexus.const import CONF_ZEITWERTE

    assert formulare.normalize_options({})[CONF_ZEITWERTE] is False
    assert formulare.normalize_options({CONF_ZEITWERTE: True})[CONF_ZEITWERTE] is True


def test_zeitwerte_aendern_den_umfang():
    """Sie entscheiden, was abgefragt wird – der Erkennungsstand gilt dann nicht mehr."""
    from custom_components.heatnexus.erkennungsstand import umfang_fingerprint

    umfang = {
        "levels": ["info", "operate"],
        "enable_advanced": False,
        "writable_advanced": False,
        "username": "USER",
    }
    assert umfang_fingerprint(umfang) != umfang_fingerprint({**umfang, "zeitwerte": True})


def test_kesselart_wird_uebernommen_und_geprueft(formulare):
    """Die Kesselart wirkt nur auf das Schaubild – aber sie muss ankommen."""
    from custom_components.heatnexus.const import CONF_KESSELART, KESSELART_AUTO

    assert formulare.normalize_options({CONF_KESSELART: "pellets"})[CONF_KESSELART] == "pellets"
    # Fehlt sie oder ist sie unbekannt, wird automatisch erkannt.
    assert formulare.normalize_options({})[CONF_KESSELART] == KESSELART_AUTO
    assert formulare.normalize_options({CONF_KESSELART: "dampfmaschine"})[CONF_KESSELART] == (
        KESSELART_AUTO
    )


def test_kesselart_aendert_den_umfang_nicht():
    """Eine andere Zeichnung darf die Anlage nicht neu einlesen lassen.

    Der Erkennungsstand hängt am Umfang. Käme die Kesselart darin vor, kostete
    jede Umstellung einen vollen Neuabzug von 30–120 s.
    """
    from custom_components.heatnexus.erkennungsstand import umfang_fingerprint

    umfang = {
        "levels": ["info", "operate"],
        "enable_advanced": False,
        "writable_advanced": False,
        "username": "USER",
    }
    assert umfang_fingerprint(umfang) == umfang_fingerprint({**umfang, "kesselart": "pellets"})


async def test_allgemeine_einstellungen_auch_bei_einer_anlage(flow, monkeypatch):
    """Sonst wären sie nach der Einrichtung nie wieder erreichbar.

    Bei einer einzigen Anlage sprang der Dialog direkt zu deren Ebenen – und
    damit an Sprache, Dashboard, Panel, Erklärungen und Abfrageintervall
    vorbei.
    """
    from homeassistant.const import CONF_HOST

    optionen = flow.WindhagerOptionsFlow()
    monkeypatch.setattr(optionen, "_systeme", lambda: [{CONF_HOST: "192.0.2.10"}])

    ergebnis = await optionen.async_step_init()

    assert "allgemein" in ergebnis["menu_options"]
    assert "anlage_0" in ergebnis["menu_options"]


async def test_die_vorlagen_werden_ausserhalb_der_ereignisschleife_gelesen(flow, monkeypatch):
    """Home Assistant meldet einen Dateizugriff in der Ereignisschleife als blockierend."""
    from types import SimpleNamespace

    aufgerufen = []

    async def im_executor(funktion, *argumente):
        aufgerufen.append(funktion)
        return funktion(*argumente)

    optionen = flow.WindhagerOptionsFlow()
    optionen.hass = SimpleNamespace(
        async_add_executor_job=im_executor,
        config_entries=SimpleNamespace(async_entries=lambda _domain: []),
    )
    monkeypatch.setattr(
        type(optionen), "config_entry", property(lambda _self: SimpleNamespace(options={}))
    )

    ergebnis = await optionen.async_step_allgemein()

    assert aufgerufen == [flow.verfuegbare_vorlagen]
    assert ergebnis["step_id"] == "allgemein"


# ---------------------------------------------------------------------------
# Gemeinsame Sprache und Sprache je Anlage
# ---------------------------------------------------------------------------
def _sprachdialog(flow, monkeypatch, eigener, *andere):
    """Der allgemeine Schritt eines Eintrags; geschriebene Optionen landen in `geschrieben`."""
    from types import SimpleNamespace

    geschrieben: dict[str, dict] = {}

    async def im_executor(funktion, *argumente):
        return funktion(*argumente)

    def aktualisieren(eintrag, *, options):
        geschrieben[eintrag.entry_id] = dict(options)
        eintrag.options = dict(options)

    optionen = flow.WindhagerOptionsFlow()
    optionen.hass = SimpleNamespace(
        async_add_executor_job=im_executor,
        config=SimpleNamespace(language="de"),
        config_entries=SimpleNamespace(
            async_entries=lambda _domain: [eigener, *andere],
            async_update_entry=aktualisieren,
        ),
    )
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eigener))
    return optionen, geschrieben


def _auswahl(ergebnis, feld):
    """Vorgabe und Werte einer Auswahl im Formular."""
    for schluessel, auswahl in ergebnis["data_schema"].schema.items():
        if schluessel == feld:
            return schluessel.default(), [o["value"] for o in auswahl.config["options"]]
    raise AssertionError(feld)


async def test_der_dialog_bietet_beide_sprachen_an(flow, monkeypatch):
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_SPRACHE, CONF_SPRACHE_ANLAGE

    eigener = SimpleNamespace(entry_id="a", options={CONF_SPRACHE: "auto"})
    optionen, _ = _sprachdialog(flow, monkeypatch, eigener)

    ergebnis = await optionen.async_step_allgemein()

    assert _auswahl(ergebnis, CONF_SPRACHE) == ("auto", ["auto", "de", "en", "nl"])
    assert _auswahl(ergebnis, CONF_SPRACHE_ANLAGE) == (
        "wie_heatnexus",
        ["wie_heatnexus", "de", "en", "nl"],
    )


async def test_speichern_setzt_die_gemeinsame_sprache_in_jedem_eintrag(flow, monkeypatch):
    """Die eigene Wahl bleibt beim Eintrag; die gemeinsame geht an alle."""
    from types import SimpleNamespace

    from custom_components.heatnexus.const import (
        CONF_DASHBOARD,
        CONF_PANEL,
        CONF_SPRACHE,
        CONF_SPRACHE_ANLAGE,
        CONF_UPDATE_INTERVAL,
    )

    eigener = SimpleNamespace(entry_id="a", options={CONF_SPRACHE: "de"})
    zweiter = SimpleNamespace(
        entry_id="b", options={CONF_SPRACHE: "de", CONF_SPRACHE_ANLAGE: "nl", "x": 1}
    )
    dritter = SimpleNamespace(entry_id="c", options={CONF_SPRACHE: "en"})
    optionen, geschrieben = _sprachdialog(flow, monkeypatch, eigener, zweiter, dritter)

    ergebnis = await optionen.async_step_allgemein(
        {
            CONF_UPDATE_INTERVAL: 30,
            CONF_DASHBOARD: True,
            CONF_PANEL: True,
            CONF_SPRACHE: "en",
            CONF_SPRACHE_ANLAGE: "de",
        }
    )

    assert ergebnis["data"][CONF_SPRACHE] == "en"
    assert ergebnis["data"][CONF_SPRACHE_ANLAGE] == "de"
    assert geschrieben == {"b": {CONF_SPRACHE: "en", CONF_SPRACHE_ANLAGE: "nl", "x": 1}}


def test_die_umstellung_beim_start_schreibt_jeden_eintrag(monkeypatch):
    """Einmal beim Start: erste Wahl gemeinsam, abweichende als eigene; Gleiches bleibt unberührt."""
    from types import SimpleNamespace

    import custom_components.heatnexus as integration
    from custom_components.heatnexus.const import CONF_SPRACHE, CONF_SPRACHE_ANLAGE

    eintraege = [
        SimpleNamespace(entry_id=kennung, options={CONF_SPRACHE: sprache})
        for kennung, sprache in (("a", "de"), ("b", "nl"), ("c", "en"))
    ]
    aufrufe: list[str] = []

    def aktualisieren(eintrag, *, options):
        aufrufe.append(eintrag.entry_id)
        eintrag.options = dict(options)

    hass = SimpleNamespace(
        config=SimpleNamespace(language="en"),
        config_entries=SimpleNamespace(
            async_entries=lambda _domain: eintraege, async_update_entry=aktualisieren
        ),
    )

    integration._sprachwahl_umstellen(hass)
    integration._sprachwahl_umstellen(hass)

    assert aufrufe == ["b", "c"]
    assert [e.options[CONF_SPRACHE] for e in eintraege] == ["de", "de", "de"]
    assert [e.options.get(CONF_SPRACHE_ANLAGE) for e in eintraege] == [None, "nl", "en"]


def test_die_umstellung_beim_start_haelt_deutsch_ohne_wahl():
    """Ohne Wahl waren die Namen deutsch; eine englische Home-Assistant-Sprache ändert das nicht."""
    from types import SimpleNamespace

    import custom_components.heatnexus as integration
    from custom_components.heatnexus.const import CONF_SPRACHE, CONF_SPRACHE_ANLAGE

    eintraege = [
        SimpleNamespace(entry_id="a", options={}),
        SimpleNamespace(entry_id="b", options={CONF_SPRACHE: "auto"}),
    ]

    def aktualisieren(eintrag, *, options):
        eintrag.options = dict(options)

    hass = SimpleNamespace(
        config=SimpleNamespace(language="en"),
        config_entries=SimpleNamespace(
            async_entries=lambda _domain: eintraege, async_update_entry=aktualisieren
        ),
    )

    integration._sprachwahl_umstellen(hass)

    assert [e.options.get(CONF_SPRACHE) for e in eintraege] == ["auto", "auto"]
    assert [e.options.get(CONF_SPRACHE_ANLAGE) for e in eintraege] == ["de", "de"]


def test_der_dialog_nennt_die_werte_die_nur_der_bus_hergibt(flow, monkeypatch):
    """Sonst steht dort eine Sammelaussage, die je Baureihe stimmt oder nicht."""
    from types import SimpleNamespace

    optionen = flow.WindhagerOptionsFlow()
    koordinator = SimpleNamespace(client=SimpleNamespace(devices=[{"fct_type": 9}]))
    monkeypatch.setattr(
        type(optionen),
        "config_entry",
        property(
            lambda _self: SimpleNamespace(
                runtime_data={"coordinators": {"192.0.2.10": koordinator}}
            )
        ),
    )

    assert "Brennkammertemperatur" in optionen._nur_bus("192.0.2.10")


def test_ohne_eigene_busbegriffe_bleibt_der_hinweis_leer(flow, monkeypatch):
    """Am PuroWIN trägt der Bus nichts bei, was nicht schon Datenpunkt wäre."""
    from types import SimpleNamespace

    optionen = flow.WindhagerOptionsFlow()
    koordinator = SimpleNamespace(client=SimpleNamespace(devices=[{"fct_type": 25}]))
    monkeypatch.setattr(
        type(optionen),
        "config_entry",
        property(
            lambda _self: SimpleNamespace(
                runtime_data={"coordinators": {"192.0.2.10": koordinator}}
            )
        ),
    )

    assert optionen._nur_bus("192.0.2.10") == ""


@pytest.mark.parametrize(("fct_type", "schritt"), [(9, "system_bus"), (25, "system")])
async def test_der_hinweis_auf_den_bus_steht_in_der_sprache_des_nutzers(
    flow, monkeypatch, fct_type, schritt
):
    """Home Assistant übersetzt keinen Platzhalter; den Satz trägt ein eigener Schritt."""
    from types import SimpleNamespace

    koordinator = SimpleNamespace(client=SimpleNamespace(devices=[{"fct_type": fct_type}]))
    eintrag = SimpleNamespace(
        options={}, data={"systems": [{"host": A}]}, runtime_data={"coordinators": {A: koordinator}}
    )
    optionen = flow.WindhagerOptionsFlow()
    optionen._host = A
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    monkeypatch.setattr(type(optionen), "_abruf", lambda _self, host: ({}, {}))
    monkeypatch.setattr(type(optionen), "_zusatzkandidaten", lambda _self, host: [])

    formular = await optionen.async_step_system()

    assert formular["step_id"] == schritt
    assert ("begriffe" in formular["description_placeholders"]) is (schritt == "system_bus")
    for sprache, daten in _uebersetzungen().items():
        text = daten["options"]["step"][schritt]["description"]
        assert _platzhalter(text) == set(formular["description_placeholders"]), sprache


def test_der_schritt_mit_bushinweis_gleicht_sonst_dem_schritt_steuerung():
    """Zwei Fassungen desselben Schritts; nur Beschreibung und Erklärung zum Bus weichen ab."""
    for sprache, daten in _uebersetzungen().items():
        schritte = daten["options"]["step"]
        ohne, mit = (
            {k: v for k, v in schritte[s].items() if k != "description"}
            for s in ("system", "system_bus")
        )
        erklaert = [dict(s.pop("data_description")) for s in (ohne, mit)]
        assert len({e.pop("lon") for e in erklaert}) == 2, sprache
        assert ohne == mit and erklaert[0] == erklaert[1], sprache
        assert "{begriffe}" in schritte["system_bus"]["description"], sprache


def _platzhalter(text: str) -> set[str]:
    import re

    return set(re.findall(r"\{(\w+)\}", text))


def test_labels_stehen_bei_der_anlage(formulare):
    """Gespeichert wird die Id des Labels, nicht sein Name.

    Ein umbenanntes Label behielte sonst seine Karte nicht.
    """
    from custom_components.heatnexus.const import CONF_MARKEN

    optionen = formulare.normalize_options({CONF_MARKEN: ["abc123", "def456"]})

    assert optionen[CONF_MARKEN] == ["abc123", "def456"]


def test_zugeordnet_gilt_nur_was_gezeigt_wird(formulare):
    """Ein Label im Systemstatus, das gar nicht gewählt ist, hätte keine Wirkung."""
    from custom_components.heatnexus.const import CONF_MARKEN, CONF_MARKEN_STATUS

    optionen = formulare.normalize_options(
        {CONF_MARKEN: ["abc123"], CONF_MARKEN_STATUS: ["abc123", "fremd"]}
    )

    assert optionen[CONF_MARKEN_STATUS] == ["abc123"]


def test_mehr_labels_als_karten_werden_abgeschnitten(formulare):
    """Die Auswahl darf den Abzug nicht beliebig aufblähen."""
    from custom_components.heatnexus.const import CONF_MARKEN, MARKEN_MAX_KARTEN

    optionen = formulare.normalize_options(
        {CONF_MARKEN: [f"label{n}" for n in range(MARKEN_MAX_KARTEN + 4)]}
    )

    assert len(optionen[CONF_MARKEN]) == MARKEN_MAX_KARTEN


async def test_ohne_kandidaten_bleibt_die_auswahl_stehen(flow, monkeypatch):
    """Der schwerste Fall: Das Feld fehlt, die Auswahl steht in den Optionen.

    Während des Einlesens gibt es keine Kandidaten, das Feld erscheint nicht —
    und ein Bestätigen ohne dieses Feld löschte bisher die gespeicherte Wahl.
    """
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_ZUSATZWERTE

    gespeichert = {}
    optionen = flow.WindhagerOptionsFlow()
    optionen._host = "192.0.2.10"
    monkeypatch.setattr(
        type(optionen),
        "config_entry",
        property(
            lambda _self: SimpleNamespace(
                options={"192.0.2.10": {CONF_ZUSATZWERTE: ["wert-a", "wert-b"]}},
                data={},
            )
        ),
    )
    monkeypatch.setattr(type(optionen), "_systeme", lambda _self: [{"host": "192.0.2.10"}])
    monkeypatch.setattr(type(optionen), "_zusatzkandidaten", lambda _self, host: [])
    monkeypatch.setattr(
        type(optionen), "_zugang_uebernehmen", lambda _self, host, benutzer, options: None
    )
    monkeypatch.setattr(
        type(optionen), "async_create_entry", lambda _self, data: gespeichert.update(data) or {}
    )

    await optionen.async_step_system({"levels": ["info", "operate"]})

    assert gespeichert["192.0.2.10"][CONF_ZUSATZWERTE] == ["wert-a", "wert-b"]


async def test_die_bezeichnung_der_anlage_laesst_sich_aendern(flow, monkeypatch):
    """Sie steht vor jedem Gerätenamen; der Zugang bleibt dabei unverändert."""
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_LABEL, CONF_SYSTEMS

    geschrieben = {}
    eintrag = SimpleNamespace(
        options={},
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", CONF_LABEL: "Anlage 1", "username": "USER"}]},
    )
    optionen = flow.WindhagerOptionsFlow()
    optionen._host = "192.0.2.10"
    optionen.hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_update_entry=lambda _eintrag, data: geschrieben.update(data)
        )
    )
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    monkeypatch.setattr(type(optionen), "_zusatzkandidaten", lambda _self, host: [])
    monkeypatch.setattr(type(optionen), "async_create_entry", lambda _self, data: {})

    await optionen.async_step_system(
        {CONF_LABEL: " Kesselhaus ", "username": "USER", "levels": ["info"]}
    )

    assert geschrieben[CONF_SYSTEMS] == [
        {"host": "192.0.2.10", CONF_LABEL: "Kesselhaus", "username": "USER"}
    ]


async def test_auf_wunsch_ziehen_die_ids_mit_der_bezeichnung_um(flow, monkeypatch):
    """Die gewählte Außentemperatur folgt ihrer umbenannten Entität."""
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_AUSSENTEMPERATUR, CONF_LABEL, CONF_SYSTEMS

    aufrufe = []
    gespeichert = {}
    eintrag = SimpleNamespace(
        options={CONF_AUSSENTEMPERATUR: "sensor.anlage_1_aussen"},
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", CONF_LABEL: "Anlage 1", "username": "USER"}]},
    )
    optionen = flow.WindhagerOptionsFlow()
    optionen._host = "192.0.2.10"
    optionen.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=lambda _eintrag, data: None)
    )
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    monkeypatch.setattr(type(optionen), "_zusatzkandidaten", lambda _self, host: [])
    monkeypatch.setattr(
        type(optionen), "async_create_entry", lambda _self, data: gespeichert.update(data) or {}
    )
    monkeypatch.setattr(
        flow,
        "entity_ids_umbenennen",
        lambda _hass, _eintrag, alt, neu: (
            aufrufe.append((alt, neu)) or {"sensor.anlage_1_aussen": "sensor.keller_aussen"}
        ),
    )

    await optionen.async_step_system(
        {CONF_LABEL: "Keller", "ids_anpassen": True, "username": "USER", "levels": ["info"]}
    )

    assert aufrufe == [("Anlage 1", "Keller")]
    assert gespeichert[CONF_AUSSENTEMPERATUR] == "sensor.keller_aussen"
    assert "ids_anpassen" not in gespeichert["192.0.2.10"]


async def test_ohne_haken_bleiben_die_ids(flow, monkeypatch):
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_LABEL, CONF_SYSTEMS

    aufrufe = []
    daten = {}
    eintrag = SimpleNamespace(
        options={},
        data={CONF_SYSTEMS: [{"host": "192.0.2.10", CONF_LABEL: "Anlage 1", "username": "USER"}]},
    )
    optionen = flow.WindhagerOptionsFlow()
    optionen._host = "192.0.2.10"
    optionen.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=lambda _eintrag, data: daten.update(data))
    )
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    monkeypatch.setattr(type(optionen), "_zusatzkandidaten", lambda _self, host: [])
    monkeypatch.setattr(type(optionen), "async_create_entry", lambda _self, data: {})
    monkeypatch.setattr(flow, "entity_ids_umbenennen", lambda *args: aufrufe.append(args) or {})

    await optionen.async_step_system({CONF_LABEL: "Keller", "username": "USER", "levels": ["info"]})

    assert aufrufe == []
    assert daten[CONF_SYSTEMS][0][CONF_LABEL] == "Keller"


# ---------------------------------------------------------------------------
# Steuerungen nachträglich hinzufügen und entfernen
# ---------------------------------------------------------------------------
A, B, C = "192.0.2.10", "192.0.2.20", "192.0.2.30"


def _optionen_mit(flow, monkeypatch, systeme, geschrieben):
    """Ein Optionsdialog mit Eintrag, ohne laufendes Home Assistant."""
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_SYSTEMS

    eintrag = SimpleNamespace(
        entry_id="e1",
        data={CONF_SYSTEMS: systeme},
        options={A: {"levels": ["info", "operate"], "marken": ["x"]}, "sprache": "de"},
        runtime_data={},
    )
    optionen = flow.WindhagerOptionsFlow()
    optionen.hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_entries=lambda _domain: [],
            async_update_entry=lambda _e, **felder: geschrieben.update(felder),
        )
    )
    monkeypatch.setattr(type(optionen), "config_entry", property(lambda _self: eintrag))
    monkeypatch.setattr(
        type(optionen),
        "async_abort",
        lambda _self, *, reason, description_placeholders=None: {"type": "abort", "reason": reason},
    )
    return optionen


async def test_das_menue_bietet_hinzufuegen_und_entfernen_nur_bei_mehreren(flow, monkeypatch):
    einzeln = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], {})
    menue_einzeln = (await einzeln.async_step_init())["menu_options"]
    mehrere = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}, {"host": B, "label": "Stall"}], {}
    )
    menue_mehrere = (await mehrere.async_step_init())["menu_options"]

    assert "steuerung_neu" in menue_einzeln and "steuerung_entfernen" not in menue_einzeln
    assert "steuerung_entfernen" in menue_mehrere


async def test_eine_steuerung_kommt_nachtraeglich_dazu(flow, monkeypatch):
    from custom_components.heatnexus.const import CONF_SYSTEMS

    geschrieben = {}
    optionen = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus", "kennung": "k-a"}], geschrieben
    )

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        return [{"neuronId": "k-c", "functions": []}]

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    ergebnis = await optionen.async_step_steuerung_neu(
        {"label": "Werkstatt", "host": " 192.0.2.30 ", "username": "USER", "password": "geheim"}
    )

    assert ergebnis == {"type": "abort", "reason": "steuerung_hinzugefuegt"}
    assert geschrieben["data"][CONF_SYSTEMS][-1] == {
        "label": "Werkstatt",
        "host": C,
        "port": 80,
        "username": "USER",
        "password": "geheim",
        "kennung": "k-c",
    }
    assert geschrieben["options"][C] == {"levels": ["info", "operate"]}
    assert geschrieben["options"]["sprache"] == "de"
    assert geschrieben["unique_id"] == "k-a-k-c"


async def test_eine_vorhandene_adresse_kommt_nicht_doppelt(flow, monkeypatch):
    geschrieben = {}
    optionen = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], geschrieben)

    ergebnis = await optionen.async_step_steuerung_neu(
        {"label": "Doppelt", "host": A, "username": "USER", "password": "x"}
    )

    assert ergebnis["errors"] == {"base": "already_configured"}
    assert not geschrieben


async def test_eine_steuerung_eines_anderen_eintrags_kommt_nicht_dazu(flow, monkeypatch):
    from types import SimpleNamespace

    from custom_components.heatnexus.const import CONF_SYSTEMS

    geschrieben = {}
    optionen = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], geschrieben)
    anderer = SimpleNamespace(
        entry_id="e2",
        unique_id="kb",
        title="Werkstatt-Heizung",
        data={CONF_SYSTEMS: [{"host": B, "label": "Werkstatt"}]},
    )
    optionen.hass.config_entries.async_entries = lambda _domain: [anderer]

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        return [{"neuronId": "kb", "functions": []}]

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    ergebnis = await optionen.async_step_steuerung_neu(
        {"label": "Doppelt", "host": C, "username": "USER", "password": "x"}
    )

    assert ergebnis["errors"] == {"base": "steuerung_eingerichtet"}
    assert ergebnis["description_placeholders"]["eintrag"] == "Werkstatt-Heizung"
    assert not geschrieben


@pytest.mark.parametrize(
    ("host", "erwartet"),
    [
        ("10.254.253.7", True),
        ("10.8.1.20", True),
        ("10.9.200.1", True),
        ("10.10.0.5", False),
        ("192.168.178.20", False),
        ("heizung.local", False),
        ("10.8.1.20:8080", True),
    ],
)
def test_reservierte_netze_der_steuerung(flow, host, erwartet):
    assert flow._im_reservierten_netz(host) is erwartet


async def test_ohne_antwort_im_reservierten_netz_nennt_den_grund(flow, monkeypatch):
    from custom_components.heatnexus.exceptions import CannotConnect

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        raise CannotConnect

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    _, fehler = await flow._verbindung_pruefen("10.8.0.12", "x", "USER")
    _, sonst = await flow._verbindung_pruefen("192.168.178.20", "x", "USER")

    assert (fehler, sonst) == ("reserviertes_netz", "cannot_connect")


async def test_ohne_verbindung_kommt_keine_steuerung_dazu(flow, monkeypatch):
    from custom_components.heatnexus.exceptions import CannotConnect

    geschrieben = {}
    optionen = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], geschrieben)

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        raise CannotConnect

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    ergebnis = await optionen.async_step_steuerung_neu(
        {"label": "Werkstatt", "host": C, "username": "USER", "password": "x"}
    )

    assert ergebnis["errors"] == {"base": "cannot_connect"}
    assert ergebnis["description_placeholders"]["adresse"] == C
    vorbelegt = {
        str(feld.schema): feld.description["suggested_value"]
        for feld in ergebnis["data_schema"].schema
        if (feld.description or {}).get("suggested_value") is not None
    }
    assert vorbelegt["host"] == C and "password" not in vorbelegt
    assert not geschrieben


async def test_eine_steuerung_hinter_einer_weiterleitung_kommt_mit_port_dazu(flow, monkeypatch):
    from custom_components.heatnexus.const import CONF_SYSTEMS

    geschrieben = {}
    optionen = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus", "kennung": "k-a"}], geschrieben
    )
    gefragt: list[tuple[str, int]] = []

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        gefragt.append((host, port))
        return [{"neuronId": "k-c", "functions": []}]

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    await optionen.async_step_steuerung_neu(
        {"label": "Werkstatt", "host": C, "port": 8080, "username": "USER", "password": "x"}
    )

    assert gefragt == [(C, 8080)]
    assert geschrieben["data"][CONF_SYSTEMS][-1]["port"] == 8080
    assert geschrieben["options"][C] == {"levels": ["info", "operate"]}


async def test_ein_ungueltiger_port_kommt_nicht_bis_zur_anlage(flow, monkeypatch):
    geschrieben = {}
    optionen = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], geschrieben)

    async def verbinden(host, passwort, benutzer, port=80, **_angaben):
        raise AssertionError("ohne gültigen Port wird nicht gefragt")

    monkeypatch.setattr(flow, "validate_connection", verbinden)
    ergebnis = await optionen.async_step_steuerung_neu(
        {"label": "Werkstatt", "host": f"{C}:70000", "username": "USER", "password": "x"}
    )

    assert ergebnis["errors"] == {"base": "ungueltiger_port"}
    assert not geschrieben


async def test_die_letzte_steuerung_laesst_sich_nicht_entfernen(flow, monkeypatch):
    optionen = _optionen_mit(flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}], {})

    assert await optionen.async_step_steuerung_entfernen() == {
        "type": "abort",
        "reason": "letzte_steuerung",
    }


async def test_das_entfernen_nennt_die_folgen_und_verlangt_den_haken(flow, monkeypatch):
    from custom_components.heatnexus.steuerungen import Folgen

    optionen = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}, {"host": B, "label": "Stall"}], {}
    )
    entfernt = []
    monkeypatch.setattr(
        flow.steuerungen,
        "folgen",
        lambda _hass, _eintrag, host: Folgen(3, ["Heizkreis 1"], ["Solaranlage"]),
    )

    async def entfernen(_hass, _eintrag, host):
        entfernt.append(host)

    monkeypatch.setattr(flow.steuerungen, "entfernen", entfernen)

    auswahl = await optionen.async_step_steuerung_entfernen()
    frage = await optionen.async_step_steuerung_entfernen({"host": B})
    ohne_haken = await optionen.async_step_steuerung_entfernen_bestaetigen({"verstanden": False})
    ende = await optionen.async_step_steuerung_entfernen_bestaetigen({"verstanden": True})

    assert auswahl["step_id"] == "steuerung_entfernen"
    assert frage["step_id"] == "steuerung_entfernen_automatik"
    assert frage["description_placeholders"] == {
        "anlage": "Stall (192.0.2.20)",
        "geraete": "3",
        "automatiken": "Heizkreis 1",
        "quellen": "Solaranlage",
    }
    for sprache in ("de", "en", "nl"):
        text = _uebersetzungen()[sprache]["options"]["step"]["steuerung_entfernen_automatik"]
        assert "{automatiken}. " in text["description"], sprache
    assert ohne_haken["errors"] == {"base": "bestaetigung_fehlt"}
    assert ende == {"type": "abort", "reason": "steuerung_entfernt"}
    assert entfernt == [B]


# ---------------------------------------------------------------------------
# Wärmequellen ohne Anschluss an die Steuerung
# ---------------------------------------------------------------------------
SOLAR = {
    "id": "q1",
    "name": "Solaranlage",
    "art": "solar",
    "bedingung": {
        "art": "differenz",
        "quelle": "sensor.kollektor",
        "gegen": "sensor.puffer",
        "ein": 8,
    },
}


def test_eine_vollstaendige_quelle_bleibt_erhalten():
    from custom_components.heatnexus import waermequelle

    assert waermequelle.quellen_pruefen([SOLAR]) == [{**SOLAR, "pumpe": False}]


@pytest.mark.parametrize(
    "abweichung",
    [
        {"id": ""},
        {"name": " "},
        {"art": "kernreaktor"},
        {"bedingung": {"art": "differenz", "quelle": "sensor.kollektor", "ein": 8}},
        {"bedingung": {"art": "schwelle", "quelle": "sensor.kollektor"}},
        {"bedingung": {"art": "unfug", "quelle": "sensor.kollektor", "ein": 8}},
    ],
)
def test_eine_unvollstaendige_quelle_faellt_weg(abweichung):
    """Eine Quelle ohne auswertbare Bedingung ergäbe eine Entität, die nie an ist."""
    from custom_components.heatnexus import waermequelle

    assert waermequelle.quellen_pruefen([{**SOLAR, **abweichung}]) == []


def test_mehr_quellen_als_das_schaubild_fasst_werden_abgeschnitten():
    from custom_components.heatnexus import waermequelle
    from custom_components.heatnexus.const import QUELLEN_MAX

    viele = [{**SOLAR, "id": f"q{i}"} for i in range(QUELLEN_MAX + 3)]

    assert len(waermequelle.quellen_pruefen(viele)) == QUELLEN_MAX


def test_die_bedingung_traegt_nur_bekannte_felder():
    from custom_components.heatnexus import waermequelle

    regel = waermequelle.bedingung_pruefen(
        {
            "art": "schwelle",
            "quelle": "sensor.kollektor",
            "ein": "60",
            "aus": "",
            "erfunden": "weg damit",
        }
    )

    assert regel == {"art": "schwelle", "quelle": "sensor.kollektor", "ein": 60.0}


def test_eine_entfernte_kennung_wird_nicht_neu_vergeben():
    """Die Kennung hängt an der Entität; eine zweite Quelle darf sie nie erben."""
    from custom_components.heatnexus import waermequelle

    quellen = [{**SOLAR, "id": "q1"}, {**SOLAR, "id": "q3"}]

    assert waermequelle.quelle_id(quellen) == "q2"
    assert waermequelle.quelle_id([*quellen, {**SOLAR, "id": "q2"}]) == "q4"


def test_das_formular_fragt_nur_die_felder_seiner_bedingung(quellenflow):
    zustand = quellenflow.regel_schema("zustand", {}, ["Solaranlage aktiv"])
    schwelle = quellenflow.regel_schema("schwelle", {}, [])
    differenz = quellenflow.regel_schema("differenz", {}, [])

    assert [str(feld) for feld in zustand.schema] == ["zustaende"]
    assert [str(feld) for feld in schwelle.schema] == ["ein", "aus"]
    assert [str(feld) for feld in differenz.schema] == ["gegen", "ein", "aus"]


def test_ein_zustand_im_klartext_ist_pflicht(quellenflow):
    """Ohne Auswahl gälte jeder Text als an, auch einer, der aus bedeutet."""
    import voluptuous as vol

    klartext = quellenflow.regel_schema("zustand", {}, ["Solaranlage inaktiv"])
    binaer = quellenflow.regel_schema("zustand", {}, ["on"])

    with pytest.raises(vol.Invalid):
        klartext({})
    assert binaer({}) == {}


# ---------------------------------------------------------------------------
# Texte der Einrichtung
# ---------------------------------------------------------------------------
def _uebersetzungen() -> dict[str, dict]:
    import json
    from pathlib import Path

    ordner = (
        Path(__file__).resolve().parents[1] / "custom_components" / "heatnexus" / "translations"
    )
    return {d.stem: json.loads(d.read_text(encoding="utf-8")) for d in ordner.glob("*.json")}


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_jedes_feld_im_umfang_hat_beschriftung_und_erklaerung(formulare, sprache):
    schritt = _uebersetzungen()[sprache]["config"]["step"]["scope"]
    felder = {str(k) for k in formulare.level_schema({}).schema}

    assert felder <= set(schritt["data"])
    assert {"kesselart", "kesselwert", "modulpumpe"} <= set(schritt["data_description"])


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_eco_und_comfort_stehen_unter_allgemein(formulare, sprache):
    schritt = _uebersetzungen()[sprache]["options"]["step"]["allgemein"]
    felder = {str(k) for k in formulare.uebersteuerung_felder({})}

    assert felder <= set(schritt["data"])
    assert felder <= set(schritt["data_description"])
    assert not felder & {str(k) for k in formulare.level_schema({}).schema}


def test_der_umfang_verspricht_keine_benachrichtigung_die_ab_werk_aus_ist(flow):
    """Die Meldung beim Einlesen ist ab Werk aus; der Text darf sie nicht ankündigen."""
    from custom_components.heatnexus.const import CONF_MELDUNG_EINLESEN

    if dict(flow.ALLGEMEINE_SCHALTER)[CONF_MELDUNG_EINLESEN]:
        pytest.skip("Die Meldung ist ab Werk an")
    for sprache, wort in (("de", "Benachrichtigung"), ("en", "notification"), ("nl", "melding")):
        text = _uebersetzungen()[sprache]["config"]["step"]["scope"]["description"]
        assert wort not in text, sprache


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_der_zugang_heisst_in_jedem_schritt_gleich(sprache):
    texte = _uebersetzungen()[sprache]
    namen = {
        (bereich, schritt): angaben["data"]["username"]
        for bereich in ("config", "options")
        for schritt, angaben in texte[bereich]["step"].items()
        if "username" in angaben.get("data", {})
    }

    assert len(set(namen.values())) == 1, namen


def test_zur_wahl_stehen_nur_service_und_werksebene(formulare):
    """Info- und Betreiberebene sind immer dabei; ein Haken dafür täte nichts."""
    from custom_components.heatnexus.const import CONF_LEVELS

    feld, auswahl = next(
        (k, v) for k, v in formulare.level_schema({}).schema.items() if k == CONF_LEVELS
    )
    werte = [o["value"] for o in auswahl.config["options"]]

    assert werte == ["service", "oem"]
    assert set(feld.default()) <= set(werte)
    gespeichert = formulare.level_schema({CONF_LEVELS: ["info", "operate", "service"]})
    assert next(k for k in gespeichert.schema if k == CONF_LEVELS).default() == ["service"]


async def test_ein_unbekannter_name_meldet_name_unbekannt(flow, formulare, monkeypatch):
    from types import SimpleNamespace

    import aiohttp

    async def probe(self):
        raise aiohttp.ClientConnectorDNSError(
            SimpleNamespace(host="heizung.invalid", port=80, ssl=None),
            OSError(-2, "Name or service not known"),
        )

    monkeypatch.setattr(formulare.WindhagerHttpClient, "probe", probe)

    assert await flow._verbindung_pruefen("heizung.invalid", "geheim", "USER") == (
        None,
        "name_unbekannt",
    )


@pytest.mark.parametrize("bereich", ["config", "options"])
@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_name_unbekannt_hat_einen_text(bereich, sprache):
    assert "{adresse}" in _uebersetzungen()[sprache][bereich]["error"]["name_unbekannt"]


def test_der_hinweis_zum_sparbestand_spricht_in_den_optionen_nicht_von_der_einrichtung():
    deutsch = _uebersetzungen()["de"]
    einrichtung = deutsch["config"]["step"]["abruf_2x"]["description"]
    optionen = deutsch["options"]["step"]["system"]["data_description"]["abruf_touch_2x"]

    assert "Nach der Einrichtung" in einrichtung
    assert "Nach der Einrichtung" not in optionen
    assert "Karte „Abruf“" in optionen


async def test_das_optionsmenue_steht_in_der_sprache_des_nutzers(flow, monkeypatch):
    """Home Assistant beschriftet eine Liste von Schritten aus translations/, ein Wörterbuch nicht."""
    from custom_components.heatnexus.const import MAX_SYSTEMS

    optionen = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}, {"host": B, "label": "Stall"}], {}
    )
    menue = await optionen.async_step_init()

    assert menue["menu_options"] == [
        "allgemein",
        "anlage_0",
        "anlage_1",
        "steuerung_neu",
        "steuerung_entfernen",
    ]
    assert menue["description_placeholders"] == {
        "anlage_0": "Kesselhaus (192.0.2.10)",
        "anlage_1": "Stall (192.0.2.20)",
    }
    for sprache, daten in _uebersetzungen().items():
        texte = daten["options"]["step"]["init"]["menu_options"]
        assert {f"anlage_{i}" for i in range(MAX_SYSTEMS)} | set(menue["menu_options"]) <= set(
            texte
        ), sprache


async def test_mehr_steuerungen_als_menuezeilen_waehlt_ein_eigener_schritt(flow, monkeypatch):
    """Ältere Einträge können mehr Steuerungen haben, als translations/ Menüzeilen führt."""
    systeme = [{"host": f"192.0.2.{i}", "label": f"S{i}"} for i in range(1, 9)]
    optionen = _optionen_mit(flow, monkeypatch, systeme, {})
    gewaehlt = []

    async def system(_self, user_input=None):
        gewaehlt.append(_self._host)
        return {"step_id": "system"}

    monkeypatch.setattr(type(optionen), "async_step_system", system)
    menue = await optionen.async_step_init()
    formular = await optionen.async_step_steuerung_waehlen()
    weiter = await optionen.async_step_steuerung_waehlen({"host": "192.0.2.8"})

    assert menue["menu_options"] == ["allgemein", "steuerung_waehlen", "steuerung_entfernen"]
    for sprache, daten in _uebersetzungen().items():
        schritte = daten["options"]["step"]
        assert set(menue["menu_options"]) <= set(schritte["init"]["menu_options"]), sprache
        assert schritte["steuerung_waehlen"]["data"]["host"], sprache
    auswahl = formular["data_schema"].schema["host"].config["options"]
    assert [o["value"] for o in auswahl] == [s["host"] for s in systeme]
    assert weiter == {"step_id": "system"} and gewaehlt == ["192.0.2.8"]


async def test_eine_siebte_steuerung_bietet_das_menue_nicht_an(flow, monkeypatch):
    systeme = [{"host": f"192.0.2.{i}", "label": f"S{i}"} for i in range(1, 7)]
    menue = await _optionen_mit(flow, monkeypatch, systeme, {}).async_step_init()

    assert "steuerung_neu" not in menue["menu_options"]


async def test_name_und_bezeichnung_tragen_keine_vorgabe_in_einer_sprache(flow, hass):
    """Der Dialog kennt die Sprache des Nutzers nicht; leer bleibt die Vorgabe beim Speichern."""
    import voluptuous as vol

    hass.config.language = "de"
    ablauf = flow.WindhagerConfigFlow()
    ablauf.hass = hass

    anlage = await ablauf.async_step_user()
    steuerung = await ablauf.async_step_system()

    for formular, feld in ((anlage, "name"), (steuerung, "label")):
        marker = next(k for k in formular["data_schema"].schema if k == feld)
        assert isinstance(marker, vol.Optional) and marker.default is vol.UNDEFINED, feld
    await ablauf.async_step_user({"count": 1})
    assert ablauf._name == "Heizung"


async def test_der_erklaertext_nennt_den_namen_den_ein_leeres_feld_ergibt(flow, hass):
    """Die Vorgabe folgt der Sprache von HeatNexus, der Erklärtext der des Nutzers."""
    from custom_components.heatnexus.texte import woerterbuch_zu

    ablauf = flow.WindhagerConfigFlow()
    ablauf.hass = hass

    anlage = (await ablauf.async_step_user())["description_placeholders"]
    steuerung = (await ablauf.async_step_user({"count": 1}))["description_placeholders"]

    assert anlage == {"vorgabe": ablauf._name}
    assert steuerung["vorgabe"] == woerterbuch_zu(ablauf)("Anlage {nummer}").replace(
        "{nummer}", "1"
    )
    for sprache, daten in _uebersetzungen().items():
        schritte = daten["config"]["step"]
        assert "{vorgabe}" in schritte["user"]["data_description"]["name"], sprache
        assert "{vorgabe}" in schritte["system"]["data_description"]["label"], sprache


async def test_ohne_automatik_kuendigt_das_entfernen_keine_ruecknahme_an(flow, monkeypatch):
    from custom_components.heatnexus.steuerungen import Folgen

    optionen = _optionen_mit(
        flow, monkeypatch, [{"host": A, "label": "Kesselhaus"}, {"host": B, "label": "Stall"}], {}
    )
    monkeypatch.setattr(flow.steuerungen, "folgen", lambda *_a: Folgen(3, [], []))

    await optionen.async_step_steuerung_entfernen()
    frage = await optionen.async_step_steuerung_entfernen({"host": B})

    assert frage["step_id"] == "steuerung_entfernen_bestaetigen"
    assert frage["description_placeholders"]["automatiken"] == "–"
    for sprache in ("de", "en", "nl"):
        text = _uebersetzungen()[sprache]["options"]["step"]["steuerung_entfernen_bestaetigen"]
        assert "{automatiken}\n" in text["description"], sprache
