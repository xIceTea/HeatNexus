"""Energy Pilot ein- und ausschalten: Einstellmodus, `60/5`, Grundzustand zurück.

Ohne Home Assistant: Client, Merker und Uhr kommen von außen.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging
import time
from typing import Any, Protocol

_LOGGER = logging.getLogger(__name__)

AKTIVIEREN = "60/5"  # Energy Pilot aktivieren
# Die Wärmepumpe nimmt `60/5` nur im Einstellmodus an: `50/59` = 3 schaltet ihn ein, `50/3` = 12 meldet ihn.
GRUNDZUSTAND = "50/59"
BETRIEBSART = "50/3"
GRUND_BETRIEB = "1"
GRUND_EINSTELLEN = "3"
EINSTELLMODUS = "12"
# Der Einstieg in den Einstellmodus dauert bis zu 20 Minuten; danach gilt der Versuch als gescheitert.
WARTEN_S = 25 * 60.0
ABSTAND_S = 20.0
RUECKLESEN_VERSUCHE = 3
RUECKLESEN_PAUSE_S = 2.0
# Zurückstellen wiederholt, bis `50/59` = 1 zurückgelesen wird; zwischen den Versuchen diese Pause.
ZURUECK_PAUSE_S = 30.0
# Während der Umstellung nimmt die Funktion nur diese Schreibvorgänge an.
FREI_WAEHREND = frozenset({GRUNDZUSTAND, AKTIVIEREN})


class Abbruch(Exception):
    """Die Umstellung hat nicht stattgefunden; `grund` sagt, woran sie scheiterte."""

    def __init__(self, grund: str, wert: str | None = None) -> None:
        """`grund`: grundzustand, nicht_erreichbar, laeuft, zeitueberschreitung, nicht_uebernommen, fehler."""
        super().__init__(f"{grund} ({wert})" if wert is not None else grund)
        self.grund = grund
        self.wert = wert


class Merker(Protocol):
    """Dauerhafte Notiz, dass `50/59` zurückgestellt werden muss, samt Funktionspräfix."""

    def kennung(self, praefix: str) -> str: ...

    async def setzen(self, praefix: str) -> None: ...

    async def loeschen(self) -> None: ...

    async def lesen(self) -> str | None: ...


def adresse(praefix: str, gnmn: str) -> str:
    """Volle Adresse eines Datenpunkts der Funktion."""
    return f"{praefix}/{gnmn}/0"


class Umstellung:
    """Ein Ablauf je Steuerung; `client.energy_pilot_umstellung` zeigt, ob er läuft."""

    def __init__(
        self,
        client: Any,
        merker: Merker,
        bei_wechsel: Callable[[], None] | None = None,
        schlafen: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        uhr: Callable[[], float] = time.monotonic,
    ) -> None:
        """Client mit `update` und `nachlesen`; `bei_wechsel` meldet Beginn und Ende."""
        self.client = client
        self.merker = merker
        self.bei_wechsel = bei_wechsel
        self.schlafen = schlafen
        self.uhr = uhr
        client.energy_pilot_umstellung = False
        client.energy_pilot_praefix = None

    @property
    def laeuft(self) -> bool:
        """Ob gerade umgestellt oder noch zurückgestellt wird."""
        return bool(self.client.energy_pilot_umstellung)

    def _laeuft(self, wert: bool, praefix: str | None = None) -> None:
        if wert and praefix:
            self.client.energy_pilot_praefix = praefix
        if self.laeuft == wert:
            return
        self.client.energy_pilot_umstellung = wert
        if self.bei_wechsel:
            self.bei_wechsel()

    def vormerken(self, praefix: str) -> None:
        """`50/59` steht noch auf Einstellen: Bis zum Zurückstellen schreibt kein anderer."""
        self._laeuft(True, praefix)

    async def _lesen(self, praefix: str, gnmn: str) -> str | None:
        return await self.client.nachlesen(adresse(praefix, gnmn))

    async def vorpruefen(self, praefix: str, ziel: int) -> bool:
        """Nur lesen: False, wenn `60/5` schon auf `ziel` steht; `Abbruch`, wenn `50/59` ≠ 1."""
        if self.laeuft:
            raise Abbruch("laeuft")
        if (aktiv := await self._lesen(praefix, AKTIVIEREN)) == str(ziel):
            return False
        grund = await self._lesen(praefix, GRUNDZUSTAND)
        if aktiv is None or grund is None:
            raise Abbruch("nicht_erreichbar")
        if grund != GRUND_BETRIEB:
            raise Abbruch("grundzustand", grund)
        return True

    async def ausfuehren(self, praefix: str, ziel: int) -> None:
        """Der ganze Ablauf; `50/59` wird danach in jedem Fall zurückgestellt, außer bei Abbruch von außen.

        Ein Abbruch von außen (Entladen, HA-Stopp) lässt den Merker stehen; zurück stellt dann der Aufrufer.
        """
        if not await self.vorpruefen(praefix, ziel):
            return
        await self._beginnen(praefix, ziel)
        try:
            await self.merker.setzen(praefix)
        except Exception:
            self._laeuft(False)
            raise
        fehler: Exception | None = None
        try:
            await self._umstellen(praefix, ziel)
        except Abbruch as abbruch:
            fehler = abbruch
        except Exception as unerwartet:
            fehler = Abbruch("fehler", str(unerwartet))
        await self.zurueckstellen(praefix)
        if fehler is not None:
            raise fehler
        _LOGGER.info("Energy Pilot an %s auf %s umgestellt", self.client.host, ziel)

    async def _beginnen(self, praefix: str, ziel: int) -> None:
        """Erst ruht der Takt des Stromtarifs, dann gilt die Umstellung; vor dem Ausschalten `59/103` = 1."""
        if (lieferung := getattr(self.client, "stromtarif", None)) is not None:
            try:
                await lieferung.vor_der_umstellung(ziel == 0, lambda: self._laeuft(True, praefix))
            except Exception as fehler:
                # Der Takt des Stromtarifs stellt nach dem Ausschalten selbst neutral.
                _LOGGER.warning("Preiskategorie an %s nicht neutral: %s", self.client.host, fehler)
        self._laeuft(True, praefix)

    async def _umstellen(self, praefix: str, ziel: int) -> None:
        await self.client.update(adresse(praefix, GRUNDZUSTAND), GRUND_EINSTELLEN)
        ende = self.uhr() + WARTEN_S
        while await self._lesen(praefix, BETRIEBSART) != EINSTELLMODUS:
            if self.uhr() >= ende:
                raise Abbruch("zeitueberschreitung")
            await self.schlafen(ABSTAND_S)
        await self.client.update(adresse(praefix, AKTIVIEREN), str(ziel))
        gelesen = None
        for versuch in range(RUECKLESEN_VERSUCHE):
            if versuch:
                await self.schlafen(RUECKLESEN_PAUSE_S)
            if (gelesen := await self._lesen(praefix, AKTIVIEREN)) == str(ziel):
                return
        raise Abbruch("nicht_uebernommen", gelesen)

    async def _stromtarif_nachholen(self) -> None:
        """Was der Stromtarif während der Umstellung nicht schreiben durfte, folgt jetzt."""
        if (
            nachholen := getattr(
                getattr(self.client, "stromtarif", None), "nach_der_umstellung", None
            )
        ) is None:
            return
        try:
            await nachholen()
        except Exception as fehler:
            _LOGGER.warning("Preiskategorie an %s nicht neutral: %s", self.client.host, fehler)

    async def zurueckstellen(self, praefix: str, frist_s: float | None = None) -> bool:
        """`50/59` = 1 schreiben und zurücklesen, bis es stimmt; mit `frist_s` höchstens so lange.

        Erst danach fällt der Merker; misslingt es in der Frist, bleibt er für den nächsten Start.
        """
        self._laeuft(True, praefix)
        ende = None if frist_s is None else self.uhr() + frist_s
        oid = adresse(praefix, GRUNDZUSTAND)
        while True:
            try:
                await self.client.update(oid, GRUND_BETRIEB)
                if await self.client.nachlesen(oid) == GRUND_BETRIEB:
                    await self.merker.loeschen()
                    self._laeuft(False)
                    await self._stromtarif_nachholen()
                    return True
            except Exception as fehler:
                _LOGGER.debug(
                    "Grundzustand an %s nicht zurückgestellt: %s", self.client.host, fehler
                )
            pause = ZURUECK_PAUSE_S
            if ende is not None:
                if (rest := ende - self.uhr()) <= 0:
                    _LOGGER.warning(
                        "Grundzustand an %s nicht zurückgestellt; nächster Versuch beim Start",
                        self.client.host,
                    )
                    return False
                pause = min(pause, rest)
            await self.schlafen(pause)
