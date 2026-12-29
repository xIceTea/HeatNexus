"""Meldungsliste des Bediengeräts (`InfoWinFehlerlog`): lesen, zurücksetzen, löschen.

Jede Meldung eines Geräts wird dort ein Eintrag, bis jemand ihn löscht.
Wann ein Eintrag anliegt und was erlaubt ist, folgt der Oberfläche des Bediengeräts.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
import time

import aiohttp
from homeassistant.util import dt as dt_util

from ..error_texts import meldungscodes
from ..exceptions import WindhagerWriteError, mit_text

_LOGGER = logging.getLogger(__name__)

PFAD = "/InfoWinFehlerlog/api/1.0/fehlerlog"
PARTNER_PFAD = "/InfoWinHeartbeat/api/1.0/heartbeat"
# Ohne neue Meldung gilt ein Eintrag nach dieser Zeit als nicht mehr anliegend.
AKTIV_HOECHSTENS = timedelta(minutes=7)
# Kesselknoten; deren Meldungen bearbeitet nur das Bediengerät, das mit dem
# Kessel gekoppelt ist.
KESSELKNOTEN = range(55, 81)
# Nach so vielen Abrufen fragt eine Steuerung ohne Störspeicher erneut nach.
NEU_PRUEFEN_NACH = 120
# Absagen in Folge, ab denen eine Steuerung ohne Störspeicher gilt. Eine 503 kann auch ein Aussetzer sein.
ABSAGEN_OHNE_STOERSPEICHER = 3
# Serverfehler in Folge, ab denen ein Bediengerät als ohne Kopplung gilt; ohne den Dienst antwortet es immer so.
ABSAGEN_OHNE_KOPPLUNG = 3
_ZEIT = "%Y-%m-%d %H:%M:%S"
# Das Bediengerät meldet E384, solange der Tarif für den Energy Pilot fehlt. Liefert HeatNexus
# ihn selbst, liegt die Meldung nicht an, bis der letzte vollständige Takt älter ist als das hier.
STROMTARIF_FRISCH_S = 180.0
_STROMTARIF_RE = re.compile(r"\s*\d*E0*384(?!\d)")
# Arten, die als Störung der Funktion zählen: Störung und Abschaltung, keine Information.
STOERARTEN = frozenset({"E", "A"})


def _zeit(roh) -> datetime | None:
    try:
        return datetime.strptime(str(roh).strip(), _ZEIT)
    except (TypeError, ValueError):
        return None


def _gemeldet(roh: dict, meldung: str) -> bool:
    """Ob die FE01msg den Eintrag führt; ohne Kennbuchstaben im Eintrag zählt der Code allein."""
    code, symbol = _code(roh), roh.get("symbol")
    return any(c == code and (not symbol or symbol == art) for art, c in meldungscodes(meldung))


def _funktionstyp(meldung: str) -> int | None:
    """Funktionstyp aus der FE01msg (Kennung 4, Funktionstyp 2, Art 1, Code 3); 0 heißt unbestimmt."""
    feld = meldung[4:6]
    return int(feld) if feld.isdigit() and int(feld) else None


def eintrag_aufbereiten(
    roh: dict, partner: dict | None, jetzt: datetime, meldung: str | None = None
) -> dict | None:
    """Ein Eintrag der Steuerung mit den Regeln der Oberfläche.

    `meldung` ist die aktuelle FE01msg des Geräts; sie entscheidet sofort, ob der Eintrag anliegt.
    Ohne sie gilt die Regel der Oberfläche. Zeiten in der Uhrzeit der Steuerung, wie `jetzt`.
    """
    try:
        kennung = int(roh["id"])
        knoten = int(roh.get("nodeId"))
    except (KeyError, TypeError, ValueError):
        return None
    zuletzt = _zeit(roh.get("lastRxTime"))
    if meldung is not None:
        aktiv = bool(roh.get("active")) and _gemeldet(roh, meldung)
    else:
        aktiv = bool(roh.get("active")) and (zuletzt is None or jetzt - zuletzt <= AKTIV_HOECHSTENS)
    subnetz = roh.get("subnet")
    partner = partner or {}
    bearbeitbar = knoten not in KESSELKNOTEN or (
        knoten == partner.get("peerId") and subnetz == partner.get("subnet")
    )
    status = str(roh.get("status") or "new")
    fe01msg = str(roh.get("FE01Msg") or "").strip()
    return {
        "id": kennung,
        "code": roh.get("code"),
        "symbol": roh.get("symbol"),
        "meldung": fe01msg,
        "funktionstyp": _funktionstyp(fe01msg),
        "knoten": knoten,
        "subnetz": subnetz,
        "geraet": roh.get("nodeName"),
        "status": status,
        "aktiv": aktiv,
        "zuerst": roh.get("timestamp"),
        "zuletzt": roh.get("lastRxTime"),
        "zuruecksetzbar": bearbeitbar and aktiv,
        "quittierbar": status == "new",
        "loeschbar": not aktiv,
    }


def ohne_stromtarifmeldung(roh: str) -> str:
    """Die Gerätemeldung ohne E384; die übrigen Codes bleiben stehen."""
    return _STROMTARIF_RE.sub("", roh)


def _stromtarifmeldung(eintrag: dict, knoten: int) -> bool:
    return (
        eintrag.get("knoten") == knoten
        and eintrag.get("symbol") in ("E", None)
        and str(eintrag.get("code")).lstrip("0") == "384"
    )


def _ganz(wert) -> int | None:
    try:
        return int(wert)
    except (TypeError, ValueError):
        return None


def _code(roh: dict) -> int | None:
    try:
        return int(roh.get("code"))
    except (TypeError, ValueError):
        return None


def stoercode(eintrag: dict) -> int | None:
    """Code eines anliegenden Eintrags der Art Störung oder Abschaltung, sonst `None`."""
    art = eintrag.get("symbol")
    if not eintrag.get("aktiv") or (art and art not in STOERARTEN):
        return None
    return _code(eintrag)


def _erledigt(eintrag: dict) -> dict:
    """Derselbe Eintrag als nicht mehr anliegend."""
    return {**eintrag, "aktiv": False, "zuruecksetzbar": False, "loeschbar": True}


class StoerspeicherMixin:
    """Zugriff auf den Störspeicher des Bediengeräts."""

    # None: noch nicht gefragt; False: Die Steuerung führt keinen.
    stoerspeicher_vorhanden: bool | None = None
    _stoerspeicher_absagen: int = 0
    _stoerspeicher: list[dict] | None = None
    _stoerspeicher_partner: dict | None = None
    _kopplung_absagen: int = 0
    _stoerspeicher_tick: int = 0
    # Zeitpunkt (monoton) des letzten vollständigen Takts des lokalen Stromtarifs.
    stromtarif_geliefert: float | None = None

    def _stoerspeicher_url(self, rest: str = "") -> str:
        return f"{self.basis}{PFAD}{rest}"

    async def _stoerspeicher_partner_lesen(self) -> None:
        """Mit welchem Kessel das Bediengerät gekoppelt ist."""
        try:
            daten, status = await self._get(f"{self.basis}{PARTNER_PFAD}")
        except Exception as fehler:
            _LOGGER.debug("Kopplung des Bediengeräts nicht lesbar: %s", fehler)
            return
        # Eine Antwort ohne Kopplung wird gemerkt; nur ein Fehlschlag fragt beim nächsten Abruf erneut.
        if status >= 500:
            self._kopplung_absagen += 1
            if self._kopplung_absagen < ABSAGEN_OHNE_KOPPLUNG:
                return
        self._stoerspeicher_partner = daten if status == 200 and isinstance(daten, dict) else {}

    def _stoerspeicher_faellig(self) -> bool:
        if self.stoerspeicher_vorhanden is not False:
            return True
        self._stoerspeicher_tick += 1
        return self._stoerspeicher_tick % NEU_PRUEFEN_NACH == 0

    async def meldungsliste_nachlesen(self) -> tuple[dict, list[dict] | None]:
        """Gerätemeldungen und Meldungsliste sofort neu lesen, etwa nach einer Aktion."""
        status = await self._fetch_status()
        status, eintraege = self.stromtarif_ueberdecken(
            status, await self._fetch_stoerspeicher(status)
        )
        return self.meldungen_ergaenzen(status, eintraege), eintraege

    def stromtarif_liefert(self) -> bool:
        """Ob der letzte vollständige Takt des lokalen Stromtarifs frisch genug ist."""
        zuletzt = self.stromtarif_geliefert
        return zuletzt is not None and time.monotonic() - zuletzt <= STROMTARIF_FRISCH_S

    def stromtarif_ueberdecken(
        self, status: dict, eintraege: list[dict] | None
    ) -> tuple[dict, list[dict] | None]:
        """E384 des Bediengeräts gilt nicht als anliegend, solange HeatNexus den Tarif liefert."""
        knoten = _ganz((self._stoerspeicher_partner or {}).get("nodeId"))
        if knoten is None or not self.stromtarif_liefert():
            return status, eintraege
        status = {
            k: ohne_stromtarifmeldung(v) if k == str(knoten) and isinstance(v, str) else v
            for k, v in (status or {}).items()
        }
        if eintraege is not None:
            eintraege = [_erledigt(e) if _stromtarifmeldung(e, knoten) else e for e in eintraege]
        return status, eintraege

    def _letzter_stand(self, meldungen: dict | None) -> list[dict] | None:
        """Die zuletzt gelesenen Einträge; was die Gerätemeldung nicht mehr führt, liegt nicht mehr an."""
        return self._stoerspeicher and [
            _erledigt(e)
            if (meldung := (meldungen or {}).get(str(e["knoten"]))) is not None
            and not _gemeldet(e, meldung)
            else e
            for e in self._stoerspeicher
        ]

    async def _fetch_stoerspeicher(self, meldungen: dict | None = None) -> list[dict] | None:
        """Die Einträge lesen; `None`, wenn die Steuerung keinen Störspeicher hat.

        `meldungen` sind die aktuellen Gerätemeldungen je Knoten aus demselben Abruf.
        """
        if not self._stoerspeicher_faellig():
            return None
        try:
            daten, status = await self._get(self._stoerspeicher_url())
        except Exception as fehler:
            _LOGGER.debug("Störspeicher nicht lesbar: %s", fehler)
            return self._letzter_stand(meldungen)
        if status in (404, 503):
            if self.stoerspeicher_vorhanden:
                # Hat die Steuerung schon geantwortet, ist das ein Aussetzer, kein Fehlen.
                return self._letzter_stand(meldungen)
            self._stoerspeicher_absagen += 1
            if status == 404 or self._stoerspeicher_absagen >= ABSAGEN_OHNE_STOERSPEICHER:
                self.stoerspeicher_vorhanden = False
            return None
        if status != 200 or not isinstance(daten, list):
            # Wie bei den Werten: Ein Fehlschlag lässt den letzten Stand stehen.
            return self._letzter_stand(meldungen)
        if self._stoerspeicher_partner is None:
            await self._stoerspeicher_partner_lesen()
        self.stoerspeicher_vorhanden = True
        # Die Steuerung führt Ortszeit; Home Assistant kennt dieselbe Zeitzone.
        jetzt = dt_util.now().replace(tzinfo=None)
        meldungen = meldungen or {}
        eintraege = [
            e
            for roh in daten
            if isinstance(roh, dict)
            and (
                e := eintrag_aufbereiten(
                    roh, self._stoerspeicher_partner, jetzt, meldungen.get(str(roh.get("nodeId")))
                )
            )
        ]
        self._stoerspeicher = sorted(eintraege, key=lambda e: e["id"], reverse=True)
        return self._stoerspeicher

    async def _stoerspeicher_senden(self, methode: str, rest: str) -> None:
        try:
            async with self._anfrage(methode, self._stoerspeicher_url(rest), data=b"") as ret:
                status = ret.status
                grund = self._decode(await ret.read()) if status >= 400 else ""
        except (aiohttp.ClientError, TimeoutError) as fehler:
            raise mit_text(
                WindhagerWriteError, "stoerspeicher_nicht_erreichbar", anlage=self.host
            ) from fehler
        if status >= 400:
            _LOGGER.debug(
                "Störspeicher %s %s scheitert mit HTTP %s: %s", methode, rest, status, grund
            )
            raise mit_text(WindhagerWriteError, "stoerspeicher_abgelehnt", status=status)

    async def stoerung_quittieren(self, kennung: int) -> None:
        """Als gelesen markieren; am InfoWIN Touch schließt das die Meldung am Bediengerät."""
        await self._stoerspeicher_senden("PUT", f"/{int(kennung)}?status=receipted")

    async def stoerung_zuruecksetzen(self, kennung: int) -> None:
        """Wie die Taste am Bediengerät: zurücksetzen, dann quittieren."""
        await self._stoerspeicher_senden("PUT", f"/reset/{int(kennung)}")
        try:
            await self.stoerung_quittieren(kennung)
        except WindhagerWriteError as fehler:
            # Zurückgesetzt ist die Störung schon; offen bleibt nur die Meldung am Bediengerät.
            _LOGGER.debug("Quittieren nach dem Zurücksetzen scheitert: %s", fehler)

    async def stoerung_loeschen(self, kennung: int) -> None:
        """Den Eintrag aus der Liste des Bediengeräts nehmen."""
        await self._stoerspeicher_senden("DELETE", f"/{int(kennung)}")
