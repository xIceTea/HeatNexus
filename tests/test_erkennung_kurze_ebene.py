"""Eine Menü-Ebene liefert weniger Datenpunkte als angekündigt."""

from __future__ import annotations

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()


def _einzellesungen(spiel) -> list[str]:
    """Abrufe einer einzelnen Adresse (`/api/1.0/lookup/1/<knoten>/<fct>/<gn>/<mn>/0`)."""
    return [
        p for p, _ in spiel.anfragen if p.startswith("/api/1.0/lookup/1/") and p.count("/") >= 9
    ]


async def test_eine_kurze_ebene_liest_nur_ihre_bereiche_nach():
    """Die DuoWIN hat kurze Ebenen; die ganze Ebenenliste kostete hier über 200 Einzellesungen."""
    client, spiel, _daten = await erkennen("duowin", "alles")
    assert len(_einzellesungen(spiel)) < 80
    assert any(client._menue_luecken.values())


async def test_die_mac_adresse_ist_diagnose_und_ab_werk_aus():
    """`39/112` MAC-Adresse ist eine Kennung des Geräts, kein Messwert."""
    client, _spiel, _daten = await erkennen("biowin-hybrid", "betreiber")
    mac = next(d for d in client.devices if d.get("oid") == "/1/60/0/39/112/0")
    assert (mac["category"], mac["enabled_default"]) == ("diagnostic", False)
