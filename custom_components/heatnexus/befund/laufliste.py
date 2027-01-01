"""Laufliste im Takt des Befunds: liest nur, was HeatNexus ohnehin abruft, und führt je Kessel die Läufe."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import time
from typing import Any

from homeassistant.util import dt as dt_util

from .. import geraete
from ..client.gemeinsam import alarmcode_stoerung
from ..helpers import brennerphase, geraeteklassen, get_oid_raw, get_oid_value, parse_value
from . import anlass, pufferlauf
from .archiv import Archiv
from .kessellauf import STABILISIERUNG, ZUENDPHASE, Takt, Verfolger, lauf_luecke
from .messgrundlage import abgerufen, im_abruf, zuletzt_gestellt

PHASE = "/2/1/0"
TEMPERATUR = "/0/7/0"
LEISTUNG = "/0/9/0"
ALARMCODE = "/2/0/0"
BETRIEBSZUSTAND = "/20/108/0"
# So nah über der eingestellten Mindesttemperatur gilt der Kessel als kalt.
KALT_ABSTAND_K = 5.0
# Heizkreise und Warmwassermodul; nur sie fordern neben dem Puffer Wärme an.
VERBRAUCHER = frozenset(
    m.FCT_TYPE for m in (geraete.heizkreis, geraete.heizkreis_infinity, geraete.warmwasser)
)


def der_baureihe(coordinator: Any, prefix: str, teil: str) -> dict[str, Any]:
    """Ein Teil von `BEFUND` der Baureihe des Kessels; leer ohne Beleg für seine Geräteklasse."""
    for d in (coordinator.data or {}).get("devices") or []:
        if str(d.get("oid") or "").startswith(f"{prefix}/") and d.get("fct_type") is not None:
            regel = geraete.BEFUND.get(d["fct_type"], {}).get(teil) or {}
            klassen = regel.get("klassen")
            if klassen and geraeteklassen(coordinator).get(prefix.split("/")[2]) not in klassen:
                return {}
            return regel
    return {}


def _hoechstlaufzeit(coordinator: Any, prefix: str) -> float | None:
    """Die gelesene Höchstlaufzeit in Modulation; an der BioWIN 2 wählt `14/76` Profil Entaschung sie."""
    regel = der_baureihe(coordinator, prefix, "lauf").get("hoechstlaufzeit")
    if not regel:
        return None
    grenzen = regel["grenzen"]
    stufe = abgerufen(coordinator, prefix, regel["stufe"]) if "stufe" in regel else 0
    if stufe is None or not 0 <= int(stufe) < len(grenzen):
        return None
    return abgerufen(coordinator, prefix, grenzen[int(stufe)])


def _mindesttemperatur(coordinator: Any, prefix: str) -> tuple[float | None, float | None]:
    """Ab welcher Temperatur und nach welcher Zeit der Kessel als zu lange kalt gilt.

    Die Steuerung meldet erst nach der ganzen eingestellten Zeit; gewarnt wird nach der halben.
    """
    regel = der_baureihe(coordinator, prefix, "lauf").get("mindesttemperatur")
    if not regel:
        return None, None
    grenze, dauer = (abgerufen(coordinator, prefix, regel[teil]) for teil in ("grenze", "dauer"))
    if not grenze or not dauer:
        return None, None
    return grenze + KALT_ABSTAND_K, dauer / 2


def _gelesen(coordinator: Any, prefix: str, adresse: str) -> tuple[datetime, float] | None:
    """Der zuletzt gelesene Wert mit seinem Zeitpunkt; `None`, solange die Steuerung keinen lieferte.

    Die Ortszeit trägt einen festen Abstand zu UTC, damit Dauern auch über eine Zeitumstellung stimmen.
    """
    oid, client = f"{prefix}{adresse}", coordinator.client
    zeit = getattr(client, "gelesen", {}).get(oid)
    # Aus dem Client, nicht aus dem Bestand: Während eines Abrufs passte dessen Wert noch nicht zur Zeit.
    wert = parse_value(client.gemeldeter_wert(oid), float, oid) if zeit else None
    if zeit is None or wert is None:
        return None
    ort = dt_util.as_local(zeit)
    return ort.replace(tzinfo=timezone(ort.utcoffset() or timedelta(0))), wert


def _bauart(coordinator: Any, prefix: str) -> str | None:
    """Bauart des Kessels nach seiner Geräteklasse, etwa `scheitholz`."""
    return geraete.KESSELART_JE_KLASSE.get(
        geraeteklassen(coordinator).get(prefix.split("/")[2], "")
    )


def _letztes_ende(archiv: Archiv, prefix: str) -> datetime | None:
    """Ende des jüngsten abgeschlossenen Laufs in Ortszeit ohne Zone."""
    tage = archiv.kessellauf.get(prefix, {})
    if not (belegt := [tag for tag, v in tage.items() if v.get("laeufe")]):
        return None
    beginn, minuten = tage[max(belegt)]["laeufe"][-1][:2]
    return datetime.fromisoformat(f"{max(belegt)}T{beginn}") + timedelta(minutes=minuten)


def _anlass(
    coordinator: Any, archiv: Archiv, prefix: str, kessel: list[str], zeit: datetime
) -> tuple[str, ...]:
    """Wer diesem Kessel Wärme abverlangt; leer am Holzkessel und bei mehreren Kesseln an einer Steuerung."""
    if _bauart(coordinator, prefix) == "scheitholz":
        return ()
    ende = _letztes_ende(archiv, prefix)

    def frisch(teil: str, adresse: str) -> float | None:
        """Nur Werte aus dem laufenden Abruf, nach dem vorigen Lauf und im Takt der Adresse gelesen."""
        if not im_abruf(coordinator, teil, adresse):
            return None
        gelesen = _gelesen(coordinator, teil, adresse)
        alt = zeit - lauf_luecke(_abstand(coordinator, teil, adresse))
        if gelesen is None or gelesen[0] < alt:
            return None
        return None if ende and gelesen[0].replace(tzinfo=None) < ende else gelesen[1]

    betriebsart, soll = frisch(prefix, "/2/59/0"), frisch(prefix, "/1/7/0")
    waermepumpe = "waermepumpe" in {
        geraete.KESSELART_JE_KLASSE.get(k) for k in geraeteklassen(coordinator).values()
    }
    speicher = [p for p, _ in pufferlauf.puffer(coordinator)]
    # Führt das Modul einen Brenner statt eines Puffers, sagt sein Ausgang nichts über den Anlass.
    fremd = pufferlauf.ohne_ausgang(coordinator) or any(
        pufferlauf.modulfunktion(coordinator, p) in (0, 1) for p in speicher
    )
    mehrere = sum(_bauart(coordinator, p) != "scheitholz" for p in kessel) > 1
    if mehrere or fremd or (waermepumpe and soll is None):
        return anlass.anlass(betriebsart, soll, (), ())
    beschreibungen = (coordinator.data or {}).get("devices") or []
    kreise = {
        "/".join(str(d["oid"]).split("/")[:4])
        for d in beschreibungen
        if d.get("fct_type") in VERBRAUCHER and d.get("oid")
    }
    return anlass.anlass(
        betriebsart,
        soll,
        [anlass.Puffer(frisch(p, "/1/100/0"), frisch(p, "/2/9/0")) for p in speicher],
        [_verbraucher(coordinator, p, frisch) for p in sorted(kreise)],
    )


def _verbraucher(
    coordinator: Any, prefix: str, frisch: Callable[[str, str], float | None]
) -> anlass.Verbraucher:
    """Die Signale eines Heizkreises; die Hysterese ist eine Einstellung und gilt, solange sie im Abruf ist."""
    signale = ("/2/9/0", "/1/66/0", "/0/4/0")
    return anlass.Verbraucher(
        vorlauf_soll=frisch(prefix, "/1/2/0"),
        betriebsart=frisch(prefix, "/2/9/0"),
        ladepumpe=frisch(prefix, "/1/66/0"),
        ww_ist=frisch(prefix, "/0/4/0"),
        ww_soll=frisch(prefix, "/1/4/0"),
        ww_hysterese=abgerufen(coordinator, prefix, "/5/0/0"),
        ww_signal=any(im_abruf(coordinator, prefix, a) for a in signale),
    )


def _abstand(coordinator: Any, prefix: str, adresse: str) -> timedelta:
    """Planmäßiger Abstand zwischen zwei Abrufen dieser Adresse."""
    return coordinator.client.leseabstand(f"{prefix}{adresse}")


def _takt(
    coordinator: Any, prefix: str, phase: float, zeit: datetime, mindest: float | None
) -> Takt:
    # Den Alarmcode meldet der Befund selbst an; im Schongang liefert ihn der Störspeicher.
    alarm = get_oid_value(coordinator, ALARMCODE, prefix)
    roh = get_oid_raw(coordinator, BETRIEBSZUSTAND, prefix)
    kalt_unter, kalt_ab_min = _mindesttemperatur(coordinator, prefix)
    return Takt(
        zeit=zeit,
        phase=int(phase),
        abstand=_abstand(coordinator, prefix, PHASE),
        temperatur=abgerufen(coordinator, prefix, TEMPERATUR),
        alarm=None if alarm is None else int(alarm) if alarmcode_stoerung(alarm) else 0,
        brennerphase=brennerphase(roh) if im_abruf(coordinator, prefix, BETRIEBSZUSTAND) else None,
        grenze_min=_hoechstlaufzeit(coordinator, prefix),
        gestellt_vor=zuletzt_gestellt(coordinator.client, prefix, time.monotonic()),
        mindest=mindest,
        zuendet_selbst=bool(der_baureihe(coordinator, prefix, "lauf")),
        kalt_unter=kalt_unter,
        kalt_ab_min=kalt_ab_min,
    )


def laufender(coordinator: Any, archiv: Archiv, prefix: str) -> list[Any] | None:
    """Der Lauf, der gerade brennt, oder `None`."""
    if prefix not in archiv.lauf_offen:
        return None
    adresse = PHASE if im_abruf(coordinator, prefix, PHASE) else LEISTUNG
    return archiv.laufender(
        prefix, dt_util.now(), lauf_luecke(_abstand(coordinator, prefix, adresse))
    )


def zaehlernamen(coordinator: Any, prefix: str) -> tuple[tuple[str, str], ...]:
    """Die Blockade- und Abbruchzähler der Baureihe als `(Adresse, Name)`, soweit beschrieben."""
    namen = {d.get("oid"): d.get("name") for d in (coordinator.data or {}).get("devices") or []}
    adressen = der_baureihe(coordinator, prefix, "lauf").get("zaehler", ())
    return tuple((a, name) for a in adressen if (name := namen.get(f"{prefix}{a}")))


def zaehler_messen(coordinator: Any, archiv: Archiv, kessel: list[str], tag: str) -> None:
    """Je Tag den letzten Stand der Zähler festhalten, die ohnehin abgerufen werden."""
    for p in kessel:
        for adresse in der_baureihe(coordinator, p, "lauf").get("zaehler", ()):
            if (stand := abgerufen(coordinator, p, adresse)) is not None:
                archiv.kesselzaehler_setzen(p, tag, adresse, stand)


def messen(
    coordinator: Any,
    archiv: Archiv,
    verfolger: dict[str, Verfolger],
    kessel: list[str],
    mindest: float | None,
) -> None:
    """Je Kessel einen Takt: aus `2/1` Betriebsphase, ohne sie wie bisher aus `0/9` Kesselleistung.

    Es zählt der Zeitpunkt des Abrufs: Ein stehen gebliebener Wert verlängert keinen Lauf.
    """
    for p in kessel:
        adresse = PHASE if im_abruf(coordinator, p, PHASE) else LEISTUNG
        if (abruf := _gelesen(coordinator, p, adresse)) is None:
            continue
        zeit, wert = abruf
        if adresse == PHASE:
            takt = _takt(coordinator, p, wert, zeit, mindest)
            if takt.phase in (ZUENDPHASE, STABILISIERUNG):
                takt = replace(takt, anlass=_anlass(coordinator, archiv, p, kessel, zeit))
            verfolger.setdefault(p, Verfolger()).takt(archiv, p, takt)
        else:
            abstand = verfolger.setdefault(p, Verfolger()).rueckblick(
                zeit, _abstand(coordinator, p, LEISTUNG)
            )
            archiv.kessel_lauf(p, zeit, wert > 0, mindest, lauf_luecke(abstand))
