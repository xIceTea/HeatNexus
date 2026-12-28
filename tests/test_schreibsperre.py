"""Datenpunkte, die angezeigt, aber nicht geschrieben werden."""

from __future__ import annotations

import asyncio
import time

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

# Abdruck aus `/1`: Knoten, dazu `Knoten/fctId/fctType` je Funktion.
EIN_KESSEL = ["60", "60/0/9", "60/4/7", "60/1/14"]
DUOWIN = ["60", "60/0/9", "65", "65/0/9"]
# EBus-Kessel an 60, DAP-Kessel an 65: `/1` nennt für ihn nur den LON-Adressraum.
KOMBI_DAP = ["60", "60/0/9", "60/32/-1", "65", "65/32/-1"]


@pytest.fixture(scope="module")
def sperre():
    from custom_components.heatnexus.client import schreibsperre

    return schreibsperre


def test_fernzugriff_wird_nie_geschrieben(sperre):
    for fct_type in (7, 14):
        assert sperre.grund("51/114", fct_type, 1) == "schreiben_fernzugriff"


def test_an_zwei_kesseln_bleiben_kombikessel_uhrzeit_und_konfiguration_beim_bediengeraet(sperre):
    kessel = sperre.kesselzahl(DUOWIN)
    assert kessel == 2
    for gnmn in ("20/118", "2/72", "59/7"):
        assert sperre.grund(gnmn, 9, kessel) == "schreiben_zwei_kessel"


def test_an_einem_kessel_bleibt_alles_schreibbar(sperre):
    assert sperre.kesselzahl(EIN_KESSEL) == 1
    assert sperre.grund("59/7", 9, 1) is None
    assert sperre.grund("3/50", 9, 2) is None


def test_gas_oel_und_zusatzheizung_zaehlen_nicht_als_kessel(sperre):
    assert sperre.kesselzahl(["60", "60/0/9", "61", "61/0/6", "62", "62/0/8"]) == 1


def test_ein_dap_kessel_ohne_gemeldete_funktion_zaehlt_mit(sperre):
    assert sperre.kesselzahl(KOMBI_DAP) == 2
    assert sperre.kesselzahl(KOMBI_DAP, {"/1/65/0": 10}) == 2
    assert sperre.kesselzahl(KOMBI_DAP, {"/1/65/0": 6}) == 1
    assert sperre.funktionstyp(KOMBI_DAP, "/1/65/0", {"/1/65/0": 10}) == 10
    assert sperre.grund("2/72", None, 2) == "schreiben_zwei_kessel"
    assert sperre.grund("3/50", None, 2) is None


def test_der_funktionstyp_kommt_aus_dem_abdruck(sperre):
    assert sperre.funktionstyp(EIN_KESSEL, "/1/60/4") == 7
    assert sperre.funktionstyp(EIN_KESSEL, "/1/61/0") is None


class _Verboten(list):
    """Eine Liste, die beim Durchlaufen scheitert."""

    def __iter__(self):
        raise AssertionError("durchsucht")


def _client(struktur: list[str] | None):
    """Ein Client ohne Anlage; jeder PUT wird nur gemerkt."""
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient("192.0.2.10", "x")
    client._struktur = struktur
    client.geraeteinfo = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
    client.gesendet = []

    async def put(url, rumpf, oid):
        client.gesendet.append(oid)
        return 200, ""

    client._put = put
    return client


def _abgewiesen(client, oid: str) -> str:
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(oid, "1"))
    return fehler.value.translation_key


def test_der_client_schreibt_den_fernzugriff_nicht():
    """Jeder Schreibweg geht durch `client.update`, auch einer ohne Entität."""
    client = _client(EIN_KESSEL)
    assert _abgewiesen(client, "/1/60/4/51/114/0") == "schreiben_fernzugriff"
    assert client.gesendet == []


def test_der_client_sperrt_die_kesselwerte_nur_an_mehreren_kesseln():
    client = _client(DUOWIN)
    assert _abgewiesen(client, "/1/65/0/59/7/0") == "schreiben_zwei_kessel"

    client._struktur = list(EIN_KESSEL)
    asyncio.run(client.update("/1/60/0/59/7/0", "1"))
    assert client.gesendet == ["/1/60/0/59/7/0"]


def test_der_client_sperrt_die_kesselwerte_am_kombikessel_mit_dap_kessel():
    client = _client(KOMBI_DAP)
    assert _abgewiesen(client, "/1/60/0/2/72/0") == "schreiben_zwei_kessel"
    assert _abgewiesen(client, "/1/65/0/20/118/0") == "schreiben_zwei_kessel"
    client._funktionstypen = {"/1/60/0": 9, "/1/65/0": 10}
    assert _abgewiesen(client, "/1/65/0/59/7/0") == "schreiben_zwei_kessel"
    assert client.gesendet == []


def test_ohne_bekannten_aufbau_bleiben_die_kesselwerte_gesperrt():
    client = _client(None)
    assert _abgewiesen(client, "/1/60/0/20/118/0") == "schreiben_aufbau_unbekannt"
    asyncio.run(client.update("/1/60/0/3/50/0", "1"))
    assert client.gesendet == ["/1/60/0/3/50/0"]


def test_ein_gewoehnliches_schreiben_durchsucht_nichts():
    client = _client(_Verboten(EIN_KESSEL))
    client.devices = _Verboten()
    asyncio.run(client.update("/1/60/0/3/50/0", "1"))
    assert client.gesendet == ["/1/60/0/3/50/0"]


# Gesamtzähler: nur ein Wert über dem frisch gelesenen Stand geht an die Anlage.
BETRIEBSSTUNDEN = "/1/60/0/2/81/0"


def _zaehler_client(datensatz: dict | None, status: int = 200):
    """Ein Client, dessen Anlage für jede Adresse `datensatz` meldet."""
    client = _client(EIN_KESSEL)
    client.abgerufen = []

    async def lesen(oid):
        client.abgerufen.append(oid)
        return datensatz, status

    client._datapoint_lesen = lesen
    return client


def _zaehler_abgewiesen(client, wert: str, oid: str = BETRIEBSSTUNDEN):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(oid, wert))
    assert client.gesendet == []
    return fehler.value.translation_key, fehler.value.translation_placeholders


@pytest.mark.parametrize("wert", ["1199", "1200", "1200.0"])
def test_ein_gesamtzaehler_laeuft_nicht_zurueck(wert):
    client = _zaehler_client({"value": "1200", "writeProt": False, "maxValue": "65534"})
    schluessel, werte = _zaehler_abgewiesen(client, wert)
    assert schluessel == "zaehler_nur_aufwaerts"
    assert werte == {"oid": BETRIEBSSTUNDEN, "stand": "1200", "wert": wert}


def test_ein_gesamtzaehler_nimmt_einen_hoeheren_wert_an():
    client = _zaehleranlage("1200")
    asyncio.run(client.update(BETRIEBSSTUNDEN, "1500"))
    assert client.abgerufen == [BETRIEBSSTUNDEN, BETRIEBSSTUNDEN], "Stand, dann Rücklesung"
    assert client.gesendet == [BETRIEBSSTUNDEN]


@pytest.mark.parametrize(
    ("datensatz", "status"),
    [(None, 404), ({"value": "-.-", "writeProt": False}, 200), ({"writeProt": False}, 200)],
)
def test_ohne_bekannten_stand_bleibt_der_zaehler_stehen(datensatz, status):
    client = _zaehler_client(datensatz, status)
    assert _zaehler_abgewiesen(client, "1500")[0] == "zaehler_stand_unbekannt"


def test_ohne_antwort_der_anlage_bleibt_der_zaehler_stehen():
    import aiohttp

    client = _zaehler_client(None)

    async def scheitern(oid):
        raise aiohttp.ClientError("weg")

    client._datapoint_lesen = scheitern
    assert _zaehler_abgewiesen(client, "1500")[0] == "zaehler_stand_unbekannt"


def test_ein_schreibgeschuetzter_zaehler_bleibt_stehen():
    client = _zaehler_client({"value": "1200", "writeProt": True})
    assert _zaehler_abgewiesen(client, "1500")[0] == "zaehler_schreibgeschuetzt"


def test_ein_zaehler_nimmt_nichts_ueber_seinem_hoechstwert_an():
    client = _zaehler_client({"value": "1200", "writeProt": False, "maxValue": "65534"})
    schluessel, werte = _zaehler_abgewiesen(client, "70000")
    assert schluessel == "zaehler_ueber_hoechstwert"
    assert werte["max"] == "58980"


@pytest.mark.parametrize(
    ("stand", "wert", "hoechst"),
    [
        ("1200", "58981", "65534"),
        ("60000", "60001", "65534"),
        ("1200", "58981", None),
        ("1200", "58981", "1"),
        ("10.00", "589.01", "655.34"),
    ],
)
def test_ein_nachtrag_laesst_luft_bis_zum_ueberlauf(stand, wert, hoechst):
    """Läuft der Zähler über, beginnt er bei null; kurz darunter nimmt er deshalb nichts mehr an."""
    client = _zaehler_client({"value": stand, "writeProt": False, "maxValue": hoechst})
    assert _zaehler_abgewiesen(client, wert)[0] == "zaehler_ueber_hoechstwert"
    assert client.gesendet == []


@pytest.mark.parametrize("gnmn", ["2/80", "2/81", "20/112", "23/103"])
def test_jeder_gesamtzaehler_laeuft_nur_aufwaerts(gnmn):
    client = _zaehler_client({"value": "10", "writeProt": False})
    oid = f"/1/60/0/{gnmn}/0"
    assert _zaehler_abgewiesen(client, "5", oid)[0] == "zaehler_nur_aufwaerts"


def test_der_verbrauch_seit_befuellung_laesst_sich_auf_null_setzen():
    """`23/100` setzt der Nutzer nach dem Befüllen zurück; dafür wird nichts gelesen."""
    client = _zaehler_client({"value": "10", "writeProt": False})
    asyncio.run(client.update("/1/60/0/23/100/0", "0"))
    assert client.abgerufen == []
    assert client.gesendet == ["/1/60/0/23/100/0"]


def test_die_aktion_am_sensor_schreibt_nur_einen_beschreibbaren_zaehler():
    from custom_components.heatnexus.exceptions import WindhagerWriteError
    from custom_components.heatnexus.sensor import WindhagerGenericSensor

    from .test_plattformen import _entitaet

    zaehler, koordinator = _entitaet(
        WindhagerGenericSensor, {BETRIEBSSTUNDEN: "1200"}, oid=BETRIEBSSTUNDEN, type="sensor"
    )
    koordinator.client = gesperrt = _zaehler_client({"value": "1200", "writeProt": True})
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(zaehler.async_zaehler_nachtragen(1500))
    assert fehler.value.translation_key == "zaehler_schreibgeschuetzt"
    assert gesperrt.gesendet == []

    koordinator.client = frei = _zaehler_client({"value": "1200", "writeProt": False})
    asyncio.run(zaehler.async_zaehler_nachtragen(1500))
    assert frei.gesendet == [BETRIEBSSTUNDEN]


def test_ein_nachtrag_meldet_seinen_sprung():
    """Gespeicherte Stände ziehen um den Sprung mit; ein gewöhnliches Schreiben meldet keinen."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("1200")
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    with pytest.raises(WindhagerWriteError):
        asyncio.run(client.update(BETRIEBSSTUNDEN, "1100"))
    asyncio.run(client.update("/1/60/0/3/50/0", "1"))
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]


def _zaehleranlage(
    stand: str, *, status: int = 200, nimmt_an: bool = True, rundet=None, hoechst="65534"
):
    """Eine Anlage mit einem Zähler: Ein angenommener PUT setzt den Stand, den sie danach meldet."""
    import json

    client = _client(EIN_KESSEL)
    client.abgerufen, client.gemeldet = [], []
    anlage = {"value": stand, "writeProt": False, "maxValue": hoechst}

    async def lesen(oid):
        client.abgerufen.append(oid)
        await asyncio.sleep(0)
        return dict(anlage), 200

    async def put(url, rumpf, oid):
        client.gesendet.append(oid)
        await asyncio.sleep(0)
        if nimmt_an:
            wert = json.loads(rumpf)["value"]
            anlage["value"] = rundet(wert) if rundet else wert
        if status is None:
            from custom_components.heatnexus.exceptions import WindhagerWriteError, mit_text

            raise mit_text(WindhagerWriteError, "schreiben_nicht_erreichbar", oid=oid, anlage="x")
        return status, ""

    client._datapoint_lesen, client._put, client.anlage = lesen, put, anlage
    client.spaet = []

    def nachgetragen(oid, sprung, wert, _kontext, spaet):
        client.gemeldet.append((oid, sprung, wert))
        client.spaet.append(spaet)

    client.nach_dem_nachtrag = nachgetragen
    return client


@pytest.fixture(autouse=True)
def _ohne_wartezeit(monkeypatch):
    """Das Zurücklesen eines Zählers wartet vor jedem Lesen; im Test ohne Pause."""
    from custom_components.heatnexus.client import transport

    monkeypatch.setattr(transport, "NACHFASS_INTERVALL", 0)


def test_zwei_gleichzeitige_nachtraege_verbuchen_den_sprung_einmal():
    """Zwischen Lesen und PUT kommt kein zweiter Nachtrag desselben Zählers."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("1200")

    async def beide():
        return await asyncio.gather(
            client.update(BETRIEBSSTUNDEN, "1500"),
            client.update(BETRIEBSSTUNDEN, "1500"),
            return_exceptions=True,
        )

    ergebnisse = asyncio.run(beide())
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 300, "1500")]
    assert client.gesendet == [BETRIEBSSTUNDEN]
    abgewiesen = [e for e in ergebnisse if isinstance(e, WindhagerWriteError)]
    assert [e.translation_key for e in abgewiesen] == ["zaehler_nur_aufwaerts"]


def test_ohne_uebernahme_durch_die_anlage_verschiebt_sich_nichts():
    """HTTP 200 heißt nur angenommen; verbucht wird, was die Anlage danach meldet."""
    client = _zaehleranlage("1200", nimmt_an=False)
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    assert client.gesendet == [BETRIEBSSTUNDEN]
    assert client.gemeldet == []


@pytest.mark.parametrize(
    ("status", "schluessel"),
    [(502, "schreiben_ohne_antwort"), (None, "schreiben_nicht_erreichbar")],
)
def test_ohne_antwort_zaehlt_der_stand_den_die_anlage_danach_meldet(status, schluessel):
    """Der Wert steht oft trotzdem; die Meldung an den Nutzer bleibt die Absage."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("1200", status=status)
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    assert fehler.value.translation_key == schluessel
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]


@pytest.mark.parametrize(
    ("stand", "wert", "gesendet"), [("10.00", "12.5", "12.50"), ("1200", "1500.0", "1500")]
)
def test_der_wert_traegt_die_stellen_des_stands(stand, wert, gesendet):
    """`23/103` führt 0,01 t, `2/81` ganze Stunden; gesendet wird in dieser Schreibweise."""
    import json

    verbrauch = "/1/60/0/23/103/0"
    client = _zaehleranlage(stand, hoechst="65534")
    rumpfe = []
    put = client._put

    async def mitschreiben(url, rumpf, oid):
        rumpfe.append(json.loads(rumpf)["value"])
        return await put(url, rumpf, oid)

    client._put = mitschreiben
    asyncio.run(client.update(verbrauch, wert))
    assert rumpfe == [gesendet]


@pytest.mark.parametrize(
    ("stand", "wert", "dazu", "schritt"),
    [
        ("12344", "12345.6", None, "1"),
        ("10.00", "12.345", None, "0.01"),
        ("12344", None, 2.5, "1"),
        ("12344", None, 0.5, "1"),
        ("10.00", None, 0.001, "0.01"),
    ],
)
def test_ein_wert_zwischen_den_schritten_wird_abgewiesen(stand, wert, dazu, schritt):
    """Gerundet wird nicht still: 2,5 h an einem Stundenzähler sind keine 2 h."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehler_client({"value": stand, "writeProt": False, "maxValue": "65534"})
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(BETRIEBSSTUNDEN, wert, dazu=dazu))
    assert fehler.value.translation_key == "zaehler_schritt"
    assert fehler.value.translation_placeholders == {
        "oid": BETRIEBSSTUNDEN,
        "wert": wert if dazu is None else str(dazu),
        "schritt": schritt,
    }
    assert client.gesendet == []


def test_vorgemerkt_wird_der_stand_den_die_anlage_meldet():
    """Zählt die Anlage zwischen Schreiben und Rücklesen weiter, gilt ihr Stand."""
    client = _zaehleranlage("1200", rundet=lambda wert: str(int(wert) + 1))
    _zuschlag(client, 300)
    assert client.vorgemerkt == [(BETRIEBSSTUNDEN, "1501")]
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 300, "1501")]


def test_ein_spaet_gemeldeter_nachtrag_wird_beim_naechsten_lesen_verbucht(caplog):
    client = _zaehleranlage("1200", nimmt_an=False)
    _zuschlag(client, 8200)
    assert client.gemeldet == [] and client.vorgemerkt == []
    assert "noch nicht" in caplog.text
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1201")])  # die Anlage zählt nur weiter
    assert client.gemeldet == []
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "9400")])
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "9401")])
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]


def test_ein_nachtrag_gilt_nur_eine_stunde(monkeypatch):
    from custom_components.heatnexus.client import transport

    client = _zaehleranlage("1200", nimmt_an=False)
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    spaeter = time.monotonic() + transport.NACHTRAG_GILT_S + 1
    monkeypatch.setattr(transport.time, "monotonic", lambda: spaeter)
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1201")])
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "9400")])
    assert client.gemeldet == []


def test_liest_der_abruf_den_neuen_stand_zuerst_verbucht_er_den_sprung():
    """Der Abruf vor dem Rücklesen hebt die Stände, bevor sein Wert in den Bestand kommt."""
    client = _zaehleranlage("1200")
    lesen, gelesen = client._datapoint_lesen, []

    async def abruf_dazwischen(oid):
        antwort = await lesen(oid)
        if len(client.abgerufen) == 2:
            client._gelesenes_uebernehmen([(oid, antwort[0]["value"])])
            gelesen.append(list(client.gemeldet))
        return antwort

    client._datapoint_lesen = abruf_dazwischen
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    assert gelesen == [[(BETRIEBSSTUNDEN, 8200, "9400")]]
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]


def test_ein_zu_enger_hoechstwert_unter_dem_stand_gilt_nicht():
    """Manche Zähler melden den Bereich 0 bis 1 und zählen trotzdem weiter."""
    client = _zaehleranlage("1200", hoechst="1")
    asyncio.run(client.update(BETRIEBSSTUNDEN, "1500"))
    assert client.gesendet == [BETRIEBSSTUNDEN]
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 300, "1500")]


def _zuschlag(client, dazu, oid: str = BETRIEBSSTUNDEN):
    client.vorgemerkt = []
    client.nach_dem_schreiben = lambda oid, wert: client.vorgemerkt.append((oid, wert))
    asyncio.run(client.update(oid, None, dazu=dazu))


def test_ein_zuschlag_hebt_den_zaehler_um_den_betrag():
    client = _zaehleranlage("1200")
    _zuschlag(client, 8200)
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]
    assert client.vorgemerkt == [(BETRIEBSSTUNDEN, "9400")]


def test_der_zuschlag_folgt_den_nachkommastellen_des_stands():
    verbrauch = "/1/60/0/23/103/0"
    client = _zaehleranlage("10.00", hoechst="655.00")
    _zuschlag(client, 2.5, verbrauch)
    assert client.gemeldet == [(verbrauch, 2.5, "12.50")]


def test_zwei_gleichzeitige_zuschlaege_rechnen_jeweils_auf_den_frischen_stand():
    """Der Zuschlag entsteht unter der Sperre des Zählers, nicht vorher."""
    client = _zaehleranlage("1200")

    async def beide():
        await asyncio.gather(
            client.update(BETRIEBSSTUNDEN, None, dazu=300),
            client.update(BETRIEBSSTUNDEN, None, dazu=300),
        )

    asyncio.run(beide())
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 300, "1500"), (BETRIEBSSTUNDEN, 300, "1800")]


def test_fuer_den_zuschlag_gelten_die_regeln_des_zaehlers():
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehler_client({"value": "1200", "writeProt": False, "maxValue": "65534"})
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(BETRIEBSSTUNDEN, None, dazu=68800))
    assert fehler.value.translation_key == "zaehler_ueber_hoechstwert"
    assert fehler.value.translation_placeholders["wert"] == "70000"
    client = _zaehler_client({"value": "-.-", "writeProt": False})
    assert _zaehler_abgewiesen_dazu(client, 10) == "zaehler_stand_unbekannt"
    assert client.gesendet == []


def _zaehler_abgewiesen_dazu(client, dazu) -> str:
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(BETRIEBSSTUNDEN, None, dazu=dazu))
    return fehler.value.translation_key


@pytest.mark.parametrize(
    ("felder", "schluessel"),
    [
        ({}, "zaehler_wert_oder_dazu"),
        ({"wert": 1500, "dazu": 300}, "zaehler_wert_oder_dazu"),
        ({"dazu": 0}, "zaehler_dazu_positiv"),
        ({"dazu": -5}, "zaehler_dazu_positiv"),
        ({"dazu": float("inf")}, "zaehler_dazu_positiv"),
    ],
)
def test_die_aktion_verlangt_genau_einen_positiven_weg(felder, schluessel):
    from custom_components.heatnexus.exceptions import WindhagerValueError
    from custom_components.heatnexus.sensor import WindhagerGenericSensor

    from .test_plattformen import _entitaet

    zaehler, koordinator = _entitaet(
        WindhagerGenericSensor, {BETRIEBSSTUNDEN: "1200"}, oid=BETRIEBSSTUNDEN, type="sensor"
    )
    koordinator.client = client = _zaehleranlage("1200")
    with pytest.raises(WindhagerValueError) as fehler:
        asyncio.run(zaehler.async_zaehler_nachtragen(**felder))
    assert fehler.value.translation_key == schluessel
    assert client.gesendet == []


def test_die_aktion_schreibt_den_zuschlag():
    from custom_components.heatnexus.sensor import WindhagerGenericSensor

    from .test_plattformen import _entitaet

    zaehler, koordinator = _entitaet(
        WindhagerGenericSensor, {BETRIEBSSTUNDEN: "1200"}, oid=BETRIEBSSTUNDEN, type="sensor"
    )
    koordinator.client = client = _zaehleranlage("1200")
    asyncio.run(zaehler.async_zaehler_nachtragen(dazu=8200))
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 8200, "9400")]


# ---------------------------------------------------------------------------
# Rücknahme eines Nachtrags
# ---------------------------------------------------------------------------
# Höchster bekannter Stand und Sprung des Nachtrags: 1200 h auf 9400 h.
NACHTRAG = (9400.0, 8200.0)


def _zuruecknehmen(client, nachtrag=NACHTRAG):
    """Der Stand, den die Anlage danach meldet und der vorgemerkt wird, sonst ``None``."""
    client.begonnen, vorgemerkt = [], []
    client.nach_dem_schreiben = lambda _oid, wert: vorgemerkt.append(wert)

    async def beginnen(stand, ziel):
        client.begonnen.append((stand, ziel, list(client.gesendet)))

    asyncio.run(client.nachtrag_zuruecknehmen(BETRIEBSSTUNDEN, lambda _: nachtrag, beginnen))
    return vorgemerkt[0] if vorgemerkt else None


@pytest.mark.parametrize(("stand", "danach"), [("9400", "1200"), ("9457", "1257")])
def test_die_ruecknahme_zieht_den_sprung_ab_und_behaelt_seither_gezaehltes(stand, danach):
    client = _zaehleranlage(stand)
    assert _zuruecknehmen(client) == danach
    assert client.anlage["value"] == danach
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, danach)]


def test_die_ruecknahme_traegt_die_stellen_des_stands():
    client = _zaehleranlage("12.53")
    assert _zuruecknehmen(client, (12.5, 12.0)) == "0.53"


def test_ein_kleinerer_stand_als_der_nachgetragene_wird_abgewiesen():
    """Nach dem Tausch der Regelung zählt der Zähler neu; der alte Sprung gehört nicht mehr zu ihm."""
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("9399")
    with pytest.raises(WindhagerWriteError) as fehler:
        _zuruecknehmen(client)
    assert fehler.value.translation_key == "nachtrag_passt_nicht"
    assert fehler.value.translation_placeholders == {
        "oid": BETRIEBSSTUNDEN,
        "stand": "9399",
        "wert": "9400",
    }
    assert client.gesendet == []


def test_ein_schreibgeschuetzter_zaehler_nimmt_keine_ruecknahme_an():
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("9400")
    client.anlage["writeProt"] = True
    with pytest.raises(WindhagerWriteError) as fehler:
        _zuruecknehmen(client)
    assert fehler.value.translation_key == "zaehler_schreibgeschuetzt"
    assert client.gesendet == []


@pytest.mark.parametrize("status", [502, None])
def test_ohne_antwort_entscheidet_auch_bei_der_ruecknahme_die_ruecklesung(status):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("9457", status=status)
    with pytest.raises(WindhagerWriteError):
        _zuruecknehmen(client)
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1257")]


def test_eine_spaet_gemeldete_ruecknahme_verbucht_das_naechste_lesen():
    client = _zaehleranlage("9400", nimmt_an=False)
    assert _zuruecknehmen(client) is None
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "9401")])  # die Anlage zählt nur weiter
    assert client.gemeldet == []
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1201")])
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1202")])
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1201")]


def test_zaehlt_die_anlage_waehrend_der_ruecknahme_weiter_bleibt_das_zuwachs():
    client = _zaehleranlage("9400", rundet=lambda wert: str(int(wert) + 1))
    assert _zuruecknehmen(client) == "1201"
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1201")]


def test_liest_der_abruf_vor_der_antwort_auf_den_put_ist_der_sprung_schon_verbucht():
    """Sonst gälte der kleinere Stand als Neubeginn, und der Sprung verschöbe ihn ein zweites Mal."""
    client = _zaehleranlage("9400")
    put, gesehen = client._put, []

    async def abruf_dazwischen(url, rumpf, oid):
        antwort = await put(url, rumpf, oid)
        client._gelesenes_uebernehmen([(oid, client.anlage["value"])])
        gesehen.extend(client.gemeldet)
        return antwort

    client._put = abruf_dazwischen
    _zuruecknehmen(client)
    assert gesehen == [(BETRIEBSSTUNDEN, -8200, "1200")]
    assert client.gemeldet == gesehen


def test_eine_abgelehnte_ruecknahme_verbucht_spaeter_nichts():
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("9400", status=409, nimmt_an=False)
    with pytest.raises(WindhagerWriteError) as fehler:
        _zuruecknehmen(client)
    assert fehler.value.translation_key == "wert_abgelehnt"
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1200")])
    assert client.gemeldet == []


@pytest.mark.parametrize("weg", ["update", "_schreiben_roh"])
def test_dienst_zahlenfeld_und_menueansicht_verringern_auch_nach_einem_nachtrag_nichts(weg):
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("1200")
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(getattr(client, weg)(BETRIEBSSTUNDEN, "1200"))
    assert fehler.value.translation_key == "zaehler_nur_aufwaerts"
    assert client.gesendet == [BETRIEBSSTUNDEN]


@pytest.mark.parametrize("status", [200, 502])
def test_nach_der_ruecknahme_zeigt_der_abruf_den_nachgetragenen_stand_nicht_mehr(status):
    """Die Vormerkung des Nachtrags läge sonst bis zu ihrem Ablauf über dem gelesenen Wert."""
    import contextlib

    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("18127", status=status)
    client.register_poll_oid(BETRIEBSSTUNDEN)
    with contextlib.suppress(WindhagerWriteError):
        asyncio.run(client.update(BETRIEBSSTUNDEN, "18227"))
    client.vormerken(BETRIEBSSTUNDEN, "18227")
    with contextlib.suppress(WindhagerWriteError):
        _zuruecknehmen(client, (18227.0, 100.0))
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "18127")])
    assert client.ueberlagern(dict(client._letzte_werte)) == {BETRIEBSSTUNDEN: "18127"}


def test_vor_dem_schreiben_der_ruecknahme_wird_ihr_beginn_gesichert():
    client = _zaehleranlage("9457")
    _zuruecknehmen(client)
    assert client.begonnen == [(9457, 1257, [])]


@pytest.mark.parametrize(("nimmt_an", "spaet"), [(True, False), (False, True)])
def test_nach_dem_nachfassen_gilt_ein_nachtrag_als_spaet(nimmt_an, spaet):
    client = _zaehleranlage("1200", nimmt_an=nimmt_an)
    asyncio.run(client.update(BETRIEBSSTUNDEN, "1201"))
    client._gelesenes_uebernehmen([(BETRIEBSSTUNDEN, "1201")])
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 1, "1201")]
    assert client.spaet == [spaet]


@pytest.mark.parametrize("uhr", ["monotonic", "time"])
@pytest.mark.parametrize("versuche", [0, 1])
def test_ein_zaehlerstand_aus_einem_alten_lesen_geht_nicht_mehr_hinaus(monkeypatch, uhr, versuche):
    """Wird Home Assistant zwischen Lesen und Schreiben angehalten, läge der Wert unter dem echten Stand."""
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from custom_components.heatnexus.client import transport
    from custom_components.heatnexus.exceptions import WindhagerWriteError

    client = _zaehleranlage("1200")
    del client._put
    monkeypatch.setattr(transport, "SCHREIB_WIEDERHOLPAUSE_S", 0)
    gesendet, echt = [], getattr(transport.time, uhr)

    def anhalten():
        spaeter = echt() + transport.ZAEHLER_FRISCH_S + 1
        monkeypatch.setattr(transport.time, uhr, lambda: spaeter)

    @asynccontextmanager
    async def antwort(*_a, **_k):
        gesendet.append(1)
        anhalten()

        async def lesen():
            return b""

        yield SimpleNamespace(status=502, read=lesen)

    async def sitzung():
        if not versuche:
            anhalten()

    client._ensure_session = sitzung
    client._session = SimpleNamespace(request=antwort)
    with pytest.raises(WindhagerWriteError) as fehler:
        asyncio.run(client.update(BETRIEBSSTUNDEN, "1203"))
    assert len(gesendet) == versuche
    # Ein schon gesendeter Versuch kann gewirkt haben; ohne Versuch steht das Ergebnis fest.
    erwartet = "schreiben_ohne_antwort" if versuche else "zaehler_zu_langsam"
    assert fehler.value.translation_key == erwartet


# ---------------------------------------------------------------------------
# Steuerung mit Zwischenspeicher
# ---------------------------------------------------------------------------
MIT_SPEICHER = {"device": "MB6621", "version": "0.10.8"}
TOUCH = {"device": "mb6620-TEM/MB6621", "version": "v2.0.11"}
INFOWIN_PLUS = {"device": "dhcom1bimx6ull_infowin-nand-DH/IWP05", "version": "V 2.42"}


def _speicheranlage(speicher: str, bus: str, auskunft: dict = MIT_SPEICHER, absage: int = 200):
    """`datapoint` antwortet aus dem Speicher, der nie nachzieht; nur `cacheCtl=0` liest vom Bus.

    InfoWIN Touch 2.x und Plus lesen hier immer vom Bus. `absage` ist der Status, mit dem die
    Steuerung den Zusatz beantwortet.
    """
    client = _zaehleranlage(bus)
    del client._datapoint_lesen
    client.geraeteinfo = dict(auskunft)
    client.adressen, client.absage = [], absage

    async def holen(url, semaphore=None, frist=None):
        client.adressen.append(url.split("/api/1.0/", 1)[1])
        await asyncio.sleep(0)
        frisch = url.endswith("?cacheCtl=0")
        if frisch and client.absage != 200:
            return None, client.absage
        ohne = frisch or auskunft in (TOUCH, INFOWIN_PLUS)
        return client.anlage | ({} if ohne else {"value": speicher}), 200

    client._get = holen
    client.register_poll_oid(BETRIEBSSTUNDEN)
    return client


def _abrufen(client) -> str:
    """Ein Durchlauf liest den Zähler; zurück kommt, was die Entität danach zeigt."""
    return asyncio.run(client.fetch_oids([BETRIEBSSTUNDEN]))[BETRIEBSSTUNDEN]


def test_mit_zwischenspeicher_zaehlt_der_stand_vom_bus_statt_aus_dem_speicher():
    client = _speicheranlage("1200", "1201")
    _zuschlag(client, 10)
    assert client.anlage["value"] == "1211"
    assert client.gemeldet == [(BETRIEBSSTUNDEN, 10, "1211")]
    assert client.spaet == [False], "sonst lässt sich der Nachtrag nicht rückgängig machen"


def test_mit_zwischenspeicher_behaelt_die_ruecknahme_den_eben_gezaehlten_schritt():
    client = _speicheranlage("9400", "9401")
    assert _zuruecknehmen(client) == "1201"
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1201")]


def test_nach_der_ruecknahme_liest_auch_der_abruf_am_speicher_vorbei():
    """Der alte Stand aus dem Speicher gälte sonst als gezählt, sobald die Vormerkung endet."""
    client = _speicheranlage("9400", "9401")
    _zuruecknehmen(client)
    client._vorgemerkt.clear()
    assert _abrufen(client) == "1201"
    assert client.gemeldeter_wert(BETRIEBSSTUNDEN) == "1201"


@pytest.mark.parametrize("auskunft", [MIT_SPEICHER, TOUCH, INFOWIN_PLUS])
@pytest.mark.parametrize("beginnt", ["vor", "waehrend"])
def test_eine_lesung_von_vor_der_ruecknahme_bestaetigt_sie_nicht(auskunft, beginnt):
    """9400 von vor dem letzten Zählschritt liegt unter dem Stand 9401 und gälte sonst als Rücknahme."""
    client = _speicheranlage("9401", "9401", auskunft)
    beginn, put, holen = client.naechste_folge(), client._put, client._get

    async def zaehlt_weiter(url, semaphore=None, frist=None):
        nonlocal beginn
        if beginnt == "waehrend" and not client.gesendet:
            beginn = client.naechste_folge()
        return await holen(url, semaphore)

    client._get = zaehlt_weiter

    async def alter_durchlauf_endet(url, rumpf, oid):
        client._gelesenes_uebernehmen([(oid, "9400")], beginn=beginn)
        return await put(url, rumpf, oid)

    client._put = alter_durchlauf_endet
    assert _zuruecknehmen(client) == "1201"
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1201")]


def test_nach_dem_neustart_wird_die_ruecknahme_am_speicher_vorbei_geprueft():
    client = _speicheranlage("9400", "1201")
    client.ruecknahme_uebernehmen(BETRIEBSSTUNDEN, 9401, 1201, 5, None)
    assert _abrufen(client) == "1201"
    assert client.gemeldet == [(BETRIEBSSTUNDEN, -8200, "1201")]


def test_ein_gesamtzaehler_wird_immer_am_speicher_vorbei_gelesen():
    """Auch nach dem Neuladen, wenn der Client von einem Nachtrag nichts mehr weiß."""
    client = _speicheranlage("1200", "9400")
    temperatur = "/1/60/0/0/7/0"
    assert _abrufen(client) == "9400"
    asyncio.run(client.fetch_oids([temperatur]))
    assert client.adressen == [
        f"datapoint{BETRIEBSSTUNDEN}?cacheCtl=0",
        f"datapoint{temperatur}",
    ]


@pytest.mark.parametrize(
    ("auskunft", "uebernommen"), [(MIT_SPEICHER, None), ({}, None), (TOUCH, "1200")]
)
def test_der_lesespeicher_liefert_keinen_alten_zaehlerstand(auskunft, uebernommen):
    """Der Startwert läge sonst nach einem Nachtrag unter dem Stand und gälte als Neubeginn."""
    from datetime import datetime

    client = _speicheranlage("1200", "9400", auskunft)
    temperatur, jetzt = "/1/60/0/0/7/0", datetime(2026, 12, 25, 12, 0)
    client.register_poll_oid(temperatur)

    async def lesespeicher(url, semaphore=None, frist=None):
        zeit = "2026-12-25 11:59:00"
        return [
            {"OID": BETRIEBSSTUNDEN, "value": "1200", "timestamp": zeit},
            {"OID": temperatur, "value": "64.5", "timestamp": zeit},
        ], 200

    client._get = lesespeicher
    asyncio.run(client._startwerte_lesen(15, jetzt))
    assert client.gemeldeter_wert(temperatur) == "64.5"
    assert client.gemeldeter_wert(BETRIEBSSTUNDEN) == uebernommen


@pytest.mark.parametrize("auskunft", [TOUCH, INFOWIN_PLUS, {"device": "MB66xx"}])
def test_andere_steuerungen_bekommen_den_zusatz_nicht(auskunft):
    client = _speicheranlage("1200", "1200", auskunft)
    _zuschlag(client, 10)
    assert client.gesendet == [BETRIEBSSTUNDEN]
    assert set(client.adressen) == {f"datapoint{BETRIEBSSTUNDEN}"}


def test_ohne_auskunft_der_steuerung_geht_der_zusatz_mit():
    """Ein Speicher ist dann nicht ausgeschlossen; der Nachtrag rechnet mit dem Stand vom Bus."""
    client = _speicheranlage("1200", "1201", {})
    _zuschlag(client, 10)
    assert client.anlage["value"] == "1211"
    assert all(a.endswith("?cacheCtl=0") for a in client.adressen)


@pytest.mark.parametrize("auskunft", [MIT_SPEICHER, {}])
@pytest.mark.parametrize("absage", [400, 404, 409, 500])
def test_lehnt_die_steuerung_den_zusatz_ab_bleibt_der_wert_des_abrufs(absage, auskunft):
    client = _speicheranlage("1200", "1201", auskunft, absage)
    assert _abrufen(client) == "1200"
    # Woher der Stand stammt, ist dann offen; geschrieben wird nichts.
    assert _zaehler_abgewiesen_dazu(client, 10) == "zaehler_stand_unbekannt"
    assert client.gesendet == []
    for _ in range(4):
        assert _abrufen(client) == "1200"
    assert BETRIEBSSTUNDEN in client.abrufplan


@pytest.mark.parametrize("absage", [404, 500, 502])
def test_nach_einer_frischen_lesung_ersetzt_der_speicher_den_stand_nicht(absage, monkeypatch):
    from custom_components.heatnexus.client import transport

    monkeypatch.setattr(transport, "LESE_WIEDERHOLPAUSE_S", 0)
    client = _speicheranlage("1200", "1200")
    asyncio.run(client.update(BETRIEBSSTUNDEN, "9400"))
    _abrufen(client)
    client.absage = absage
    for _ in range(4):
        asyncio.run(client.fetch_oids([BETRIEBSSTUNDEN]))
    assert client.gemeldeter_wert(BETRIEBSSTUNDEN) == "9400"
    assert BETRIEBSSTUNDEN in client.abrufplan


def test_der_speicher_bestaetigt_eine_offene_ruecknahme_nicht():
    client = _speicheranlage("9400", "9401", absage=400)
    client.ruecknahme_uebernehmen(BETRIEBSSTUNDEN, 9401, 1201, 5, None)
    asyncio.run(client.fetch_oids([BETRIEBSSTUNDEN]))
    assert client.gemeldet == []
    assert BETRIEBSSTUNDEN in client._nachtraege


def test_bei_zu_langsamer_antwort_nennt_die_absage_den_grund():
    client = _zaehler_client(None)

    async def zu_spaet(oid):
        raise TimeoutError

    client._datapoint_lesen = zu_spaet
    assert _zaehler_abgewiesen(client, "1500")[0] == "zaehler_zu_langsam"
