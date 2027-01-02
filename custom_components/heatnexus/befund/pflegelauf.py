"""Pflege im Takt des Befunds: Restwerte fortschreiben, Abschnitte bauen, aus der Statistik nachholen."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from ..helpers import geraeteklassen, get_oid_value
from . import entitaetskennung, pflege, quellenziele
from .auswertung import Pflegegeraet
from .kessellauf import NOTBETRIEB
from .pflegeziele import Ziel, ziele

ALARMCODE = "/2/0/0"
BETRIEBSSTUNDEN = "/2/81/0"


def beschreibungen(coordinator: Any) -> list[dict[str, Any]]:
    """Die Datenpunkt-Beschreibungen der Erkennung."""
    return (coordinator.data or {}).get("devices") or []


def beschrieben(coordinator: Any, oid: str) -> bool:
    """Ob die Erkennung die Adresse als Datenpunkt führt."""
    return any(b.get("oid") == oid for b in beschreibungen(coordinator))


def pflegeziele_von(coordinator: Any) -> list[Ziel]:
    """Die Pflegeziele einer Anlage aus der Erkennung, dazu die Reinigung an Wärmequellen."""
    steuerung = ziele(beschreibungen(coordinator), geraeteklassen(coordinator))
    return steuerung + quellenziele.pflege(coordinator)


def messen(coordinator: Any, archiv: Any, heute: date) -> None:
    """Zählerpflege: Rest fortschreiben. Ereignis: Tag vermerken. Kalenderpflege: nur Eingabe."""
    voll: dict[tuple[str, str], Any] = {}
    for z in pflegeziele_von(coordinator):
        if z.pflege.adresse is None:
            continue
        wert = get_oid_value(coordinator, z.pflege.adresse, z.prefix)
        if z.pflege.weise == pflege.EREIGNIS:
            _ereignis_messen(archiv, z, wert, heute)
            continue
        alt = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        neu = pflege.fortschreiben(alt, wert, heute, z.max_feld, z.pflege)
        if pflege.erledigt_seit_stand(alt, wert, z.max_feld, z.pflege):
            voll[(z.prefix, z.pflege.art)] = wert
        if z.nach_menge:
            tage = archiv.tage_k.get(z.prefix, {})
            # Im Sommer läuft der Kessel zu wenig; dann bleibt das zuletzt gelernte Verhältnis stehen.
            if je_stunde := pflege.je_betriebsstunde(neu.get("verlauf") or {}, tage, heute):
                neu["je_stunde"] = je_stunde
        if z.zugleich and z.pflege.zugleich:
            korrektur = get_oid_value(coordinator, z.pflege.zugleich["korrektur"], z.prefix)
            if korrektur is not None:
                neu["korrektur"] = korrektur
                if frisch := voll.get((z.prefix, z.pflege.zugleich["mit"])):
                    neu["intervall"] = pflege.ohne_verlaengerung(frisch, korrektur)
        if z.pflege.weise == pflege.SELBST:
            _merken(neu, "gesperrt", get_oid_value(coordinator, ALARMCODE, z.prefix), NOTBETRIEB)
        if z.pflege.schalter:
            schalter = get_oid_value(coordinator, z.pflege.schalter, z.prefix)
            _merken(neu, "abgestellt", schalter, (0,))
            if neu.get("abgestellt"):
                # Ohne Meldung läuft keine Frist; nach dem Einschalten zählt sie ab dem neuen Tag.
                neu["gemeldet"] = None
        if streik := _streikadresse(coordinator, z):
            _streik_merken(coordinator, z.prefix, streik, neu, wert)
        archiv.pflege_setzen(z.prefix, z.pflege.art, neu)


def _streikadresse(coordinator: Any, z: Ziel) -> str | None:
    """Der Schalter, mit dem der Kessel bei liegen gebliebener Pflege taktet; sonst `None`."""
    if not z.pflege.streik:
        # Eine eigene Wärmequelle hat keinen Knoten in der Adresse.
        return None
    klassen = z.pflege.streik_klassen
    klasse = geraeteklassen(coordinator).get(z.prefix.split("/")[2])
    return z.pflege.streik if not klassen or klasse in klassen else None


def _streik_merken(
    coordinator: Any, prefix: str, streik: str, eintrag: dict[str, Any], rest: Any
) -> None:
    """Den Schalter, die Betriebsstunden und ihren Stand beim Ablauf des Zählers festhalten."""
    schalter = get_oid_value(coordinator, streik, prefix)
    if schalter is not None:
        eintrag["streik"] = schalter != 0
    stunden = get_oid_value(coordinator, BETRIEBSSTUNDEN, prefix)
    if rest is not None and stunden is not None:
        eintrag["bh_ablauf"] = pflege.ablaufstand(eintrag, rest, stunden)
        eintrag["bh"] = stunden


def _merken(eintrag: dict[str, Any], feld: str, wert: Any, treffer: Any) -> None:
    """Einen Zustand festhalten; solange nichts gelesen ist, etwa nach dem Start, gilt der alte."""
    if wert is not None:
        eintrag[feld] = wert in treffer


def laufzeit_zaehlen(
    coordinator: Any, archiv: Any, heute: date, stunden: float, liefert: Callable[[str], bool]
) -> bool:
    """Je Takt: Liefert eine Quelle Wärme, sinkt ihr Reinigungsrest; `True` bei einer Änderung."""
    geaendert = False
    for z in quellenziele.pflege(coordinator):
        alt = archiv.pflege_eintrag(z.prefix, z.pflege.art)
        dauer = stunden if liefert(z.device_id) else 0.0
        neu = pflege.laufzeit_abziehen(alt, dauer, heute, z.max_feld)
        geaendert |= pflege.laufzeit_rest(neu) != pflege.laufzeit_rest(alt)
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
    """Was die Pflege auch ohne aktivierte Entität liest: Ereignisse, Ascheaustragung, Schalter.

    Die übrigen Restzähler behalten den Takt ihrer Entitäten. `41/51` Streikbetrieb liefert die
    Steuerung auch ohne Beschreibung; gelesen wird er erst, wenn eine Pflege liegen bleibt.
    """
    adressen: set[str] = set()
    streik: set[str] = set()
    for z in pflegeziele_von(coordinator):
        if z.pflege.weise in (pflege.EREIGNIS, pflege.SELBST):
            adressen.add(f"{z.prefix}{z.pflege.adresse}")
        if z.pflege.weise == pflege.SELBST:
            adressen.add(f"{z.prefix}{ALARMCODE}")
        if z.pflege.schalter:
            adressen.add(f"{z.prefix}{z.pflege.schalter}")
        if (schalter := _streikadresse(coordinator, z)) and z.pflege.adresse:
            rest = get_oid_value(coordinator, z.pflege.adresse, z.prefix)
            if rest is not None and rest <= 0:
                streik.add(f"{z.prefix}{schalter}")
    return {a for a in adressen if beschrieben(coordinator, a)} | streik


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
        gefunden |= entitaetskennung.pflege(z.device_id, z.pflege.art, z.pflege.weise)
    return gefunden


def _wert(zeile: dict[str, Any]) -> Any:
    return zeile.get("mean") if zeile.get("mean") is not None else zeile.get("state")


def offen(
    coordinator: Any, archiv: Any, entitaet_von: Callable[[str, str], str | None]
) -> list[tuple[Any, str | None]]:
    """Die Pflegeziele, deren Liste der Erledigungen noch nie gebaut wurde, je mit ihrem Zähler.

    Kalenderpflege hat keine Entität und übernimmt nur. Ein Ereignis nimmt seine Restlaufzeit und wird
    auch mit Liste nachgeholt, denn live beginnt sie erst mit dem ersten Einsatz.
    """
    gefunden: list[tuple[Any, str | None]] = []
    for z in pflegeziele_von(coordinator):
        if z.pflege.weise == pflege.EREIGNIS:
            adresse = z.pflege.restlaufzeit
            if adresse and (entitaet := entitaet_von(z.device_id, adresse)):
                gefunden.append((z, entitaet))
        elif z.pflege.weise != pflege.SELBST and "erledigt" not in archiv.pflege_eintrag(
            z.prefix, z.pflege.art
        ):
            adresse = z.pflege.adresse
            gefunden.append((z, entitaet_von(z.device_id, adresse) if adresse else None))
    return gefunden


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
