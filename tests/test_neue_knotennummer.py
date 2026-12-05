"""Ein Suchlauf oder ein Update der Bediengeräte vergibt neue Knotennummern.

Die Seriennummer des Bausteins bleibt; daran hängen die Kennungen der Entitäten.
"""

from __future__ import annotations

import json

from .anlagenkatalog import HOST, UMFAENGE, Nachspiel
from .conftest import requires_ha

pytestmark = requires_ha()

ANLAGE = "biowin-1415-puffer"


def _umnummern(spiel: Nachspiel, alt: int, neu: int) -> None:
    """Denselben Knoten unter einer anderen Nummer antworten lassen."""
    text = json.dumps(spiel.daten).replace(f"/1/{alt}/", f"/1/{neu}/")
    daten = json.loads(text)
    for knoten in daten["struktur"]:
        if knoten.get("nodeId") == alt:
            knoten["nodeId"] = neu
    daten["funktionen"] = {
        (f"/1/{neu}/" + p.split("/", 3)[3] if p.startswith(f"/1/{alt}/") else p): f
        for p, f in daten["funktionen"].items()
    }
    spiel.daten = daten
    spiel.funktionen = daten["funktionen"]
    spiel.einzel = {}
    for f in spiel.funktionen.values():
        for oid, dp in f["datapoints"].items():
            spiel.einzel[oid] = ({k: v for k, v in dp.items() if k != "_menu"}, 200)
    for oid, (dp, status) in daten["einzel"].items():
        spiel.einzel.setdefault(oid, (dp, status))


async def _kennungen(neu: int | None) -> tuple[set[str], set[str]]:
    from custom_components.heatnexus.client import WindhagerHttpClient

    client = WindhagerHttpClient(HOST, "x", **UMFAENGE["betreiber"])
    spiel = Nachspiel(ANLAGE)
    if neu is not None:
        _umnummern(spiel, 60, neu)
    spiel.einsetzen(client)
    await client.async_init_basic()
    await client.async_init()
    return {d["id"] for d in client.devices}, {str(d.get("oid")) for d in client.devices}


async def test_gleicher_baustein_an_neuer_knotennummer_behaelt_seine_kennungen():
    vorher, _ = await _kennungen(None)
    nachher, adressen = await _kennungen(61)
    assert any(a.startswith("/1/61/") for a in adressen)
    assert vorher
    assert nachher == vorher
