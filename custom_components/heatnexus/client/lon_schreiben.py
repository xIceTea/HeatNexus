"""Der eine Wert, den HeatNexus über die LON-Bridge schreibt: `3/58` Behaglichkeit Korrekturwert.

Nur mit eingeschaltetem Schalter der Bridge und nur am Heizkreis eines Moduls. Vor dem Schreiben
liest HeatNexus die Beschreibung, danach den Wert; ein abweichender Wert wird nicht erneut geschrieben.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import partial
import logging
from typing import Any

from ..exceptions import CannotConnect, WindhagerWriteError, mit_text
from . import lon_apdu
from .lon_fehler import Abgewiesen, KeineAntwort

_LOGGER = logging.getLogger(__name__)

HEIZKREIS = 14
PROTOKOLL_MAX = 20


class LonSchreibenMixin:
    """Schreiben über die Bridge; ab Werk aus."""

    host: str
    knoten: list[dict]
    _naechster_lauf: Callable[[], int]
    _bus_fragen: Callable[[int, bytes], Awaitable[bytes]]
    _bus: Callable[..., Awaitable[bytes]]
    _kesselklasse: Callable[[int], str | None]

    schreiben_erlaubt = False
    # Schreiben und Zurücklesen mit Zeit in UTC, für den Diagnose-Export.
    schreibprotokoll: deque[dict[str, Any]] | None = None
    # Nach jedem Zurücklesen: Adresse, alter, gesendeter und gelesener Wert (`None`, wenn nichts kam).
    nach_zuruecklesen: Callable[[str, str, str, str | None], None] | None = None
    _schreibreihe: asyncio.Lock | None = None

    def korrektur_ort(self, oid: str) -> tuple[int, int] | None:
        """Knoten und Funktion, wenn `oid` der Korrekturwert eines Heizkreises an einem Modul ist."""
        teile = str(oid).split("/")
        if len(teile) != 7 or teile[:2] != ["", "1"] or not all(t.isdecimal() for t in teile[2:]):
            return None
        knoten, fct, gn, mn, idx = map(int, teile[2:])
        if (gn, mn) != lon_apdu.KORREKTUR or idx or self._kesselklasse(knoten):
            return None
        for geraet in self.knoten:
            if geraet["nodeId"] == knoten and any(
                f["fctId"] == fct and f["fctType"] == HEIZKREIS for f in geraet.get("functions", [])
            ):
                return knoten, fct
        return None

    async def _schreiben_roh(self, oid, value, dazu: float | None = None):
        """Den Korrekturwert schreiben und zurücklesen; jeder andere Schreibversuch endet mit `lon_nur_lesen`."""
        ort = self.korrektur_ort(oid) if self.schreiben_erlaubt and dazu is None else None
        if ort is None:
            raise mit_text(WindhagerWriteError, "lon_nur_lesen")
        zehntel = _zehntel(value)
        soll = f"{Decimal(zehntel).scaleb(-1):.1f}"
        if self._schreibreihe is None:
            self._schreibreihe = asyncio.Lock()
        async with self._schreibreihe:
            with self._stumm_beim_schreiben(oid):
                vorher = await self._korrektur_lesen(oid, *ort, vor_dem_schreiben=True)
            anfrage = lon_apdu.korrektur_anfrage(self._naechster_lauf(), ort[1], zehntel)
            try:
                with self._stumm_beim_schreiben(oid):
                    await self._bus_fragen(ort[0], anfrage)
            except WindhagerWriteError:
                # Der Wert kann trotzdem stehen; der alte gehört ins Protokoll.
                self._protokollieren(oid, vorher, soll, None)
                raise
            try:
                zurueck = await self._korrektur_lesen(oid, *ort)
            except (KeineAntwort, CannotConnect, lon_apdu.LonFehler):
                zurueck = None
            self._protokollieren(oid, vorher, soll, zurueck)
        gleich = _gleich(zurueck, soll)
        if self.nach_zuruecklesen is not None:
            self.nach_zuruecklesen(oid, vorher or "", soll, soll if gleich else zurueck)
        if not gleich:
            _LOGGER.warning(
                "LON-Bridge: %s liest nach dem Schreiben %s statt %s; vorher %s",
                oid,
                zurueck,
                soll,
                vorher,
            )
            raise mit_text(WindhagerWriteError, "lon_zurueckgelesen", alt=vorher or "-", soll=soll)
        _LOGGER.info("LON-Bridge: %s von %s auf %s geschrieben", oid, vorher, soll)
        return soll

    @contextmanager
    def _stumm_beim_schreiben(self, oid: str):
        """Bleibt das Gerät stumm, kommt der Fehler des Schreibens; die Absagen der Bridge bleiben."""
        try:
            yield
        except lon_apdu.NichtVorhanden as fehler:
            raise mit_text(WindhagerWriteError, "lon_nur_lesen") from fehler
        except (KeineAntwort, Abgewiesen, lon_apdu.LonFehler) as fehler:
            raise mit_text(
                WindhagerWriteError, "schreiben_nicht_erreichbar", oid=oid, anlage=self.host
            ) from fehler

    async def _korrektur_lesen(
        self, oid: str, knoten: int, fct: int, vor_dem_schreiben: bool = False
    ) -> str | None:
        """Den Wert frisch vom Bus; vor dem Schreiben auch prüfen, ob das Gerät ihn freigibt."""
        gn, mn = lon_apdu.KORREKTUR
        anfrage = lon_apdu.punkt_anfrage(self._naechster_lauf(), gn, mn, fct)
        pruefen = partial(lon_apdu.ebus_nutzdaten, anfrage=anfrage)
        daten = await self._bus(knoten, anfrage, pruefen, frisch=True)
        b = lon_apdu.beschreibung(daten)
        if vor_dem_schreiben and (
            (b.gn, b.mn) != lon_apdu.KORREKTUR
            or b.geschuetzt
            or b.sicherheit
            or b.pruefen
            or b.type_id != 13
        ):
            raise mit_text(WindhagerWriteError, "lon_nur_lesen")
        return lon_apdu.ebus_satz(oid, daten).get("value")

    def _protokollieren(self, oid: str, vorher: str | None, soll: str, zurueck: str | None) -> None:
        if self.schreibprotokoll is None:
            self.schreibprotokoll = deque(maxlen=PROTOKOLL_MAX)
        self.schreibprotokoll.append(
            {
                "zeit": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "adresse": "/".join(str(oid).split("/")[2:]),
                "vorher": vorher,
                "geschrieben": soll,
                "zurueckgelesen": zurueck,
                "gleich": _gleich(zurueck, soll),
            }
        )


def _gleich(zurueck: str | None, soll: str) -> bool:
    try:
        return zurueck is not None and Decimal(zurueck) == Decimal(soll)
    except InvalidOperation:
        return False


def _zehntel(value: Any) -> int:
    """Der Wert in Zehntel Kelvin; außerhalb von -3,0 bis +3,0 K lehnt HeatNexus ab, ohne zu senden."""
    try:
        zehntel = int(Decimal(str(value)).scaleb(1).quantize(Decimal(1), ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        zehntel = lon_apdu.KORREKTUR_MAX + 1
    if abs(zehntel) > lon_apdu.KORREKTUR_MAX:
        grenze = f"{Decimal(lon_apdu.KORREKTUR_MAX).scaleb(-1):.1f}"
        raise mit_text(
            WindhagerWriteError, "wert_ausserhalb", wert=value, min=f"-{grenze}", max=grenze
        )
    return zehntel
