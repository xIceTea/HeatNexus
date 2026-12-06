"""Ebene auf Zeit an einer Testanlage mit InfoWIN Touch: Menüs lesen, schreiben, zurücklesen."""

from __future__ import annotations

import json

import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

ANLAGE = "biowin-1415-touch2"
KESSEL = "/1/60/0"
HEIZKREIS = "/1/60/5"
HYSTERESE = f"{KESSEL}/9/21/0"  # Zahl -20 … 0 K, Schritt 1, Serviceebene
AUSWAHL = f"{KESSEL}/41/51/0"  # Auswahl [0, 1], Serviceebene


async def _sitzung(praefix: str = KESSEL, fct_type: int = 9):
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    client, spiel, _ = await erkennen(ANLAGE, "betreiber")
    sitzung = Sitzung(client, praefix, fct_type)
    spiel.anfragen.clear()
    return client, spiel, sitzung


def _menueabrufe(spiel) -> list[str]:
    return [url for url, _ in spiel.anfragen if url.startswith(f"/api/1.0/lookup{KESSEL}/")]


def _put_nachbilden(client, spiel, antwort=(200, "")):
    """PUT an die Nachbildung; ein angenommener Wert steht danach in ihren Einzelantworten."""
    geschrieben: list[tuple[str, str]] = []

    async def _put(url, rumpf, oid):
        daten = json.loads(rumpf)
        geschrieben.append((daten["OID"], daten["value"]))
        if antwort[0] < 400:
            spiel.einzel[daten["OID"]][0]["value"] = daten["value"]
        return antwort

    client._put = _put
    return geschrieben


def _wert(sitzung, ebene: str, oid: str) -> dict:
    return next(w for b in sitzung.bereiche(ebene) for w in b["werte"] if w["oid"] == oid)


async def test_auffrischen_liest_je_menue_der_ebene_eine_anfrage(monkeypatch):
    from custom_components.heatnexus.client import ebene_auf_zeit

    _, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    menues = {m for m, e in sitzung._ebenen_je_menue.items() if "service" in e}
    assert menues and sitzung.anzahl("service") and sitzung.anzahl("oem")
    spiel.anfragen.clear()

    await sitzung.lesen("service")
    assert not spiel.anfragen, "jünger als die Auffrischung: keine Anfrage"

    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    await sitzung.lesen("service")
    assert sorted(_menueabrufe(spiel)) == sorted(
        f"/api/1.0/lookup{KESSEL}/{m}" + ("?count=-1&offset=0" if sitzung._menues[m] > 10 else "")
        for m in menues
    )
    assert len(spiel.anfragen) == len(menues)


async def test_der_abruf_liest_kein_menue_der_ebene():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    spiel.anfragen.clear()
    await client.fetch_all()
    assert not _menueabrufe(spiel)
    assert not set(sitzung._werte) & client.abrufplan


async def test_schreiben_liest_zurueck_und_bleibt_aus_dem_gemeinsamen_bestand():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    geschrieben = _put_nachbilden(client, spiel)
    gemerkt = []
    client.nach_dem_schreiben = lambda oid, wert: gemerkt.append(oid)
    vorher = dict(client._letzte_werte)

    ergebnis = await sitzung.schreiben(HYSTERESE, -6)

    assert geschrieben == [(HYSTERESE, "-6")]
    assert ergebnis["geschrieben"] and ergebnis["bestaetigt"]
    assert float(_wert(sitzung, "service", HYSTERESE)["wert"]) == -6
    assert (f"/api/1.0/datapoint{HYSTERESE}", 200) in spiel.anfragen
    assert HYSTERESE not in client._vorgemerkt
    assert client._letzte_werte == vorher
    assert not gemerkt


async def test_abgelehnter_wert_kommt_mit_dem_grund_der_anlage():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    rumpf = json.dumps({"code": 409, "message": "Conflict", "reason": "invalid Value"})
    _put_nachbilden(client, spiel, (409, rumpf))

    ergebnis = await sitzung.schreiben(AUSWAHL, 0)

    assert ergebnis["geschrieben"] is False
    assert ergebnis["status"] == 409
    assert ergebnis["grund"] == "invalid Value"
    assert ergebnis["wert"]["wert"] == "1"


async def test_wert_ohne_bereich_ist_nur_lesbar():
    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    meta = {"OID": HYSTERESE, "value": "-5", "writeProt": False, "unit": "K"}
    ohne = sitzung._eintrag(meta)
    assert ohne["schreibbar"] is False and ohne["nur_lesen"] == "ohne_bereich"
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    sitzung._werte[HYSTERESE] = ohne
    with pytest.raises(SitzungFehler, match="nur_lesbar"):
        await sitzung.schreiben(HYSTERESE, -5)


async def test_werksebene_und_estrich_nur_lesbar():
    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    werk = [w for b in sitzung.bereiche("oem") for w in b["werte"]]
    assert werk and all(w["nur_lesen"] == "werksebene" for w in werk)

    _, _, kreis = await _sitzung(HEIZKREIS, 14)
    meta = {
        "OID": f"{HEIZKREIS}/4/63/0",
        "value": "45",
        "writeProt": False,
        "minValue": "20",
        "maxValue": "55",
        "step": "1",
        "unit": "°C",
    }
    assert kreis._eintrag(meta)["nur_lesen"] == "estrich"


async def test_schreibwert_haelt_bereich_schritt_und_auswahl():
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler, schreibwert

    zahl = {"art": "zahl", "min": -20.0, "max": 0.0, "schritt": 1.0}
    assert schreibwert(zahl, "-6") == "-6"
    halb = {"art": "zahl", "min": 0.0, "max": 30.0, "schritt": 0.5}
    assert schreibwert(halb, 17.5) == "17.5"
    auswahl = {
        "art": "auswahl",
        "auswahl": [{"wert": 0, "text": "Nein"}, {"wert": 1, "text": "Ja"}],
    }
    assert schreibwert(auswahl, 1) == "1"
    for eintrag, roh in ((zahl, 1), (zahl, -6.5), (halb, 17.2), (auswahl, 2), (zahl, "x")):
        with pytest.raises(SitzungFehler):
            schreibwert(eintrag, roh)
