"""`20/108` Betriebszustand: Das erste Byte zählt nur im achtstelligen Hexadezimaltext."""

from __future__ import annotations

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()


async def test_der_betriebszustand_als_zahl_bleibt_ein_zahlensensor():
    client, _spiel, _daten = await erkennen("duowin-infowinplus", "alles")
    nach_oid = {d.get("oid"): d for d in client.devices}
    als_hex = nach_oid["/1/60/0/20/108/0"]
    als_zahl = nach_oid["/1/65/0/20/108/0"]
    assert (als_hex["type"], als_hex.get("enum")) == ("enum_sensor", "20/108")
    assert (als_zahl["type"], als_zahl.get("enum")) == ("sensor", None)
