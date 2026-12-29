"""Welche Pflege an welchem Gerät entsteht; aus den Beschreibungen der Erkennung."""

from __future__ import annotations

from dataclasses import dataclass

from .pflege import KALENDERPFLEGE, PFLEGE, Pflege


@dataclass(frozen=True)
class Ziel:
    """Eine Pflege an einem Gerät; `max_feld` ist das `max` des Datenpunkts.

    An einer Wärmequelle ist `max_feld` das Intervall, `subentry_id` ihr Subeintrag.
    """

    prefix: str
    device_id: str
    pflege: Pflege
    max_feld: object = None
    subentry_id: str | None = None
    # Der Restzähler folgt dem Brennstoff statt den Betriebsstunden.
    nach_menge: bool = False
    # Der Kessel meldet diese Pflege zugleich mit einer früheren, siehe `Pflege.zugleich`.
    zugleich: bool = False


def praefix(oid: str) -> str | None:
    """`/1/<Knoten>/<Funktion>` aus einer vollen Adresse; Sensoren tragen keinen eigenen Präfix."""
    teile = oid.strip("/").split("/")
    return "/" + "/".join(teile[:3]) if len(teile) >= 3 else None


def _zugleich(pflege: Pflege, prefix: str, adressen: set[str]) -> bool:
    """Ob der Kessel zusammenlegt; `ausser` zählt nur, wenn die Ebene von `korrektur` gelesen ist."""
    if (regel := pflege.zugleich) is None:
        return False
    gelesen = f"{prefix}{regel['korrektur']}" in adressen
    return gelesen and f"{prefix}{regel['ausser']}" not in adressen


def _zaehler(beschreibungen: list[dict], geraeteklasse: dict[str, str]) -> list[Ziel]:
    gefunden: dict[tuple[str, str], Ziel] = {}
    adressen = {b.get("oid") or "" for b in beschreibungen}
    for b in beschreibungen:
        oid, device_id = b.get("oid") or "", b.get("device_id")
        prefix = praefix(oid)
        for pflege in PFLEGE.get(b.get("fct_type"), ()):
            if device_id and prefix and pflege.adresse and oid == f"{prefix}{pflege.adresse}":
                # Abgeleitete Zähler wie „heute“ tragen dieselbe Adresse; es zählt der Datenpunkt selbst.
                klasse = geraeteklasse.get(prefix.split("/")[2])
                gefunden.setdefault(
                    (prefix, pflege.art),
                    Ziel(
                        prefix,
                        device_id,
                        pflege,
                        b.get("max"),
                        nach_menge=klasse in pflege.nach_menge,
                        zugleich=_zugleich(pflege, prefix, adressen),
                    ),
                )
    return list(gefunden.values())


def _kalender(beschreibungen: list[dict], geraeteklasse: dict[str, str]) -> list[Ziel]:
    geraete: dict[str, tuple[str, tuple[Pflege, ...]]] = {}
    for b in beschreibungen:
        prefix = praefix(b.get("oid") or "")
        if not b.get("device_id") or prefix is None:
            continue
        klasse = geraeteklasse.get(prefix.split("/")[2])
        if pflegen := KALENDERPFLEGE.get((b.get("fct_type"), klasse)):
            geraete.setdefault(prefix, (b["device_id"], pflegen))
    return [Ziel(p, d, pflege) for p, (d, pflegen) in geraete.items() for pflege in pflegen]


def ziele(beschreibungen: list[dict], geraeteklasse: dict[str, str]) -> list[Ziel]:
    """Zählerpflege nach Funktionstyp, Kalenderpflege nach Geräteklasse; geordnet nach Adresse."""
    gefunden = _zaehler(beschreibungen, geraeteklasse) + _kalender(beschreibungen, geraeteklasse)
    return sorted(gefunden, key=lambda z: (z.prefix, z.pflege.adresse or "", z.pflege.art))
