"""Pflege im Takt des Befunds: Restwerte fortschreiben, Abschnitte bauen, aus der Statistik nachholen."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from ..helpers import get_oid_value
from . import pflege, quellenziele
from .auswertung import Pflegegeraet
from .pflegeziele import Ziel, ziele


def beschreibungen(coordinator: Any) -> list[dict[str, Any]]:
    """Die Datenpunkt-Beschreibungen der Erkennung."""
    return (coordinator.data or {}).get("devices") or []


def klassen(coordinator: Any) -> dict[str, str]:
    """Die Geräteklasse je Knoten aus der Erkennung."""
    return getattr(getattr(coordinator, "client", None), "geraeteklasse", None) or {}


def beschrieben(coordinator: Any, oid: str) -> bool:
    """Ob die Erkennung die Adresse als Datenpunkt führt."""
    return any(b.get("oid") == oid for b in beschreibungen(coordinator))


def pflegeziele_von(coordinator: Any) -> list[Ziel]:
    """Die Pflegeziele einer Anlage aus der Erkennung, dazu die Reinigung an Wärmequellen."""
    steuerung = ziele(beschreibungen(coordinator), klassen(coordinator))
    return steuerung + quellenziele.pflege(coordinator)


def messen(coordinator: Any, archiv: Any, heute: date) -> None:
    """Zählerpflege: Rest fortschreiben. Ereignis: Tag vermerken. Kalenderpflege: nur Eingabe."""
    for z in pflegeziele_von(coordinator):
        if z.pflege.adresse is None:
            continue
        wert = get_oid_value(coordinator, z.pflege.adresse, z.prefix)
        if z.pflege.weise == pflege.EREIGNIS:
            _ereignis_messen(archiv, z, wert, heute)
            continue
        alt = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        neu = pflege.fortschreiben(alt, wert, heute, z.max_feld, z.pflege)
        archiv.pflege_setzen(z.prefix, z.pflege.art, neu)


def laufzeit_zaehlen(
    coordinator: Any, archiv: Any, heute: date, stunden: float, liefert: Callable[[str], bool]
) -> bool:
    """Je Takt: Liefert eine Quelle Wärme, sinkt ihr Reinigungsrest; `True` bei einer Änderung."""
    geaendert = False
    for z in quellenziele.pflege(coordinator):
        alt = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        dauer = stunden if liefert(z.device_id) else 0.0
        neu = pflege.laufzeit_abziehen(alt, dauer, heute, z.max_feld)
        geaendert |= neu.get("rest") != alt.get("rest")
        archiv.pflege_setzen(z.prefix, z.pflege.art, neu)
    return geaendert


def erledigt(coordinator: Any, archiv: Any) -> bool:
    """Ob ein Restzähler seit dem letzten Takt so gesprungen ist wie nach einer Quittung am Kessel."""
    return any(
        pflege.erledigt_seit_stand(
            archiv.pflege_eintrag(z.prefix, z.pflege.art),
            get_oid_value(coordinator, z.pflege.adresse, z.prefix),
            z.max_feld,
            z.pflege,
        )
        for z in ziele_mit_entitaet(coordinator)
        if z.pflege.adresse is not None
    )


def _ereignis_messen(archiv: Any, z: Any, wert: Any, heute: date) -> None:
    """Zeigt die Betriebsart die Kaminkehrerfunktion, gilt der Tag als erledigt; je Tag nur einmal."""
    if wert != pflege.KAMINKEHRER_WERT:
        return
    eintrag = archiv.pflege_eintrag(z.prefix, z.pflege.art)
    erledigt = pflege.erledigt_ergaenzen(eintrag.get("erledigt") or [], heute.isoformat(), "sprung")
    archiv.pflege_setzen(z.prefix, z.pflege.art, eintrag | {"erledigt": erledigt})


def abruf(coordinator: Any) -> set[str]:
    """Die Adressen der Ereignisse, etwa die Betriebsart; gelesen auch ohne aktivierte Entität.

    Die Restzähler behalten den Takt ihrer Entitäten.
    """
    return {
        f"{z.prefix}{z.pflege.adresse}"
        for z in pflegeziele_von(coordinator)
        if z.pflege.adresse and z.pflege.weise == pflege.EREIGNIS
    }


def ziele_mit_entitaet(coordinator: Any) -> list[Ziel]:
    """Pflegeziele, die eigene Entitäten tragen; ein Ereignis wie der Kaminkehrer hat keine."""
    return [z for z in pflegeziele_von(coordinator) if z.pflege.weise != pflege.EREIGNIS]


def geraetename(coordinator: Any, device_id: str) -> str:
    """Der Name eines Geräts aus seinen Beschreibungen; ohne Namen die Kennung."""
    for b in (coordinator.data or {}).get("devices") or []:
        if b.get("device_id") == device_id and b.get("device_name"):
            return str(b["device_name"])
    return quellenziele.name_von(coordinator, device_id) or device_id


def geraete(coordinator: Any) -> list[Pflegegeraet]:
    """Je Gerät mit Pflege seine Ziele, für die Abschnitte der Auswertung."""
    je_geraet: dict[str, list[Ziel]] = {}
    for z in pflegeziele_von(coordinator):
        je_geraet.setdefault(z.device_id, []).append(z)
    return [Pflegegeraet(d, geraetename(coordinator, d), zs) for d, zs in je_geraet.items()]


def kennungen(coordinator: Any) -> dict[str, str]:
    """Kennung → Domäne aller Pflege-Entitäten; ohne sie gälten sie als verwaist."""
    gefunden: dict[str, str] = {}
    for z in ziele_mit_entitaet(coordinator):
        basis = f"{z.device_id}-pflege-{z.pflege.art}"
        gefunden[pflege.befund_kennung(z.device_id, f"pflege_{z.pflege.art}") or ""] = "sensor"
        gefunden[f"{basis}-zuletzt"] = "date"
        if z.pflege.weise in (pflege.KALENDER, pflege.LAUFZEIT):
            gefunden[f"{basis}-erledigt"] = "button"
        if z.pflege.weise == pflege.LAUFZEIT:
            gefunden[f"{basis}-rest"] = "number"
    return gefunden


def _wert(zeile: dict[str, Any]) -> Any:
    return zeile.get("mean") if zeile.get("mean") is not None else zeile.get("state")


def offen(
    coordinator: Any, archiv: Any, entitaet_von: Callable[[str, str], str | None]
) -> list[tuple[Any, str | None]]:
    """Die Pflegeziele, deren Liste der Erledigungen noch nie gebaut wurde, je mit ihrem Zähler.

    Ein Ereignis hat keinen Zähler mit Verlauf; Kalenderpflege hat keine Entität und übernimmt nur.
    """
    return [
        (z, entitaet_von(z.device_id, z.pflege.adresse) if z.pflege.adresse else None)
        for z in pflegeziele_von(coordinator)
        if z.pflege.weise != pflege.EREIGNIS
        and "erledigt" not in archiv.pflege_eintrag(z.prefix, z.pflege.art)
    ]


def eintragen(
    ziele: list[tuple[Any, str | None]],
    archiv: Any,
    statistik: dict[str, list[dict[str, Any]]],
    stunde_von: Callable[[dict[str, Any]], str],
) -> int:
    """Die Erledigungen aus der Statistik ins Archiv; zählt die Ziele mit gefundenen Tagen."""
    gefunden = 0
    for z, entity_id in ziele:
        reihe = [(stunde_von(zeile), _wert(zeile)) for zeile in statistik.get(entity_id or "", [])]
        tage = pflege.erledigungen(reihe, z.pflege, z.max_feld)
        eintrag = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        bisher = eintrag.get("zuletzt")
        if not tage and not bisher:
            continue
        liste = eintrag.get("erledigt") or []
        for tag in tage:
            liste = pflege.erledigt_ergaenzen(liste, tag, "statistik")
        # Ein bekannter Tag ohne Sprung im Verlauf hat keine belegte Herkunft mehr.
        if bisher and bisher not in tage:
            liste = pflege.erledigt_ergaenzen(liste, bisher, "uebernommen")
        zuletzt = max(t for t in (bisher, tage[-1] if tage else None) if t)
        archiv.pflege_setzen(
            z.prefix, z.pflege.art, eintrag | {"zuletzt": zuletzt, "erledigt": liste}
        )
        gefunden += bool(tage)
    return gefunden
