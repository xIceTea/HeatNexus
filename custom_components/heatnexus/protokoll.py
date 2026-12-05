"""Zugriffsprotokoll des InfoWIN Touch: Anfragen zählen, Abstand halten, vor dem Volllaufen melden.

Das Touch schreibt jede Anfrage von außen in ein Protokoll im Arbeitsspeicher, das erst ein
Neustart des Geräts leert. HeatNexus fragt dort so selten, dass es lange klein bleibt.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging
import math
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .erkennungsstand import laufzeitdaten

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
SPEICHERN_NACH_S = 60

# Eine Protokollzeile je Anfrage, ohne Kennung des Absenders.
ZEILE_BYTE = 150
# Ab hier der Hinweis, ab hier hält der Abruf an; beides deutlich unter dem Ausfall im Feld.
HINWEIS_BYTE = 20_000_000
PAUSE_BYTE = 30_000_000
# So lange reicht das Tagesbudget bis zum Hinweis.
HORIZONT_TAGE = 60
ANFRAGEN_JE_TAG = HINWEIS_BYTE // ZEILE_BYTE // HORIZONT_TAGE
# Ein Einlesen kostet Tausende Anfragen; danach höchstens so lange Pause.
ABSTAND_MAX_S = 3600


def betroffen(geraeteinfo: dict | None) -> bool:
    """Ob die Steuerung ein InfoWIN Touch ist; nur dort zählt HeatNexus mit."""
    return "mb6620" in str((geraeteinfo or {}).get("device") or "").lower()


def store_key(entry_id: str, host: str) -> str:
    """Speicherschlüssel des Zählers einer Steuerung."""
    return f"{DOMAIN}_protokoll_{entry_id}_{host.replace('.', '_')}"


def issue_key(entry_id: str, host: str) -> str:
    """Kennung des Reparatureintrags einer Steuerung."""
    return f"protokoll_{entry_id}_{host}"


def _jetzt() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _anfragen_lesen(daten: dict[str, Any]) -> int:
    wert = daten.get("anfragen")
    return wert if isinstance(wert, int) and not isinstance(wert, bool) and wert >= 0 else 0


class Protokollbudget:
    """Zählt die Anfragen seit dem letzten bekannten Neustart des Touch."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        host: str,
        label: str,
        store: Store,
        anfragen: int = 0,
        seit: str | None = None,
    ) -> None:
        self.hass = hass
        self._entry_id = entry_id
        self._host = host
        self._label = label
        self._store = store
        self.anfragen = anfragen
        self.seit = seit or _jetzt()
        self.abstand_s: int | None = None

    @classmethod
    async def laden(
        cls, hass: HomeAssistant, entry_id: str, host: str, label: str
    ) -> Protokollbudget:
        store: Store = Store(hass, STORE_VERSION, store_key(entry_id, host))
        try:
            daten = await store.async_load() or {}
        except Exception as err:
            _LOGGER.warning("Zähler des Zugriffsprotokolls von %s nicht lesbar: %s", host, err)
            daten = {}
        seit = daten.get("seit") if isinstance(daten.get("seit"), str) else None
        budget = cls(hass, entry_id, host, label, store, _anfragen_lesen(daten), seit)
        budget._hinweis_pflegen()
        return budget

    @property
    def byte_geschaetzt(self) -> int:
        return self.anfragen * ZEILE_BYTE

    @property
    def pausiert(self) -> bool:
        return self.byte_geschaetzt >= PAUSE_BYTE

    def _daten(self) -> dict[str, Any]:
        return {"anfragen": self.anfragen, "seit": self.seit}

    def zaehlen(self, anzahl: int) -> None:
        """Anfragen dazuzählen, gespeichert wird gebündelt."""
        if anzahl <= 0:
            return
        self.anfragen += anzahl
        self._store.async_delay_save(self._daten, SPEICHERN_NACH_S)
        self._hinweis_pflegen()

    def abstand(self, anfragen_im_abruf: int, takt: int) -> int:
        """Sekunden bis zum nächsten Abruf: jede Anfrage kostet ihren Anteil am Tagesbudget."""
        noetig = math.ceil(anfragen_im_abruf * 86400 / ANFRAGEN_JE_TAG)
        self.abstand_s = min(ABSTAND_MAX_S, max(takt, noetig))
        return self.abstand_s

    async def zuruecksetzen(self) -> None:
        """Nach einem Neustart des Touch: von vorn zählen."""
        self.anfragen = 0
        self.seit = _jetzt()
        await self._store.async_save(self._daten())
        self._hinweis_pflegen()

    def _hinweis_pflegen(self) -> None:
        kennung = issue_key(self._entry_id, self._host)
        if self.byte_geschaetzt < HINWEIS_BYTE:
            ir.async_delete_issue(self.hass, DOMAIN, kennung)
            return
        voll = self.pausiert
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            kennung,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR if voll else ir.IssueSeverity.WARNING,
            translation_key="protokoll_pause" if voll else "protokoll_voll",
            translation_placeholders={"anlage": self._label or self._host},
            data={"entry_id": self._entry_id, "host": self._host, "anlage": self._label},
        )

    def diagnose(self) -> dict[str, Any]:
        return {
            "anfragen_seit_neustart": self.anfragen,
            "seit": self.seit,
            "mb_geschaetzt": round(self.byte_geschaetzt / 1_000_000, 1),
            "hinweis_ab_mb": HINWEIS_BYTE // 1_000_000,
            "pause_ab_mb": PAUSE_BYTE // 1_000_000,
            "anfragen_je_tag_budget": ANFRAGEN_JE_TAG,
            "abstand_s": self.abstand_s,
            "pausiert": self.pausiert,
        }


async def zuruecksetzen(hass: HomeAssistant, entry_id: str, host: str) -> None:
    """Zähler einer Steuerung zurücksetzen, auch wenn die Anlage gerade nicht geladen ist."""
    eintrag = hass.config_entries.async_get_entry(entry_id)
    koordinatoren = ((laufzeitdaten(eintrag) if eintrag else None) or {}).get("coordinators") or {}
    koordinator = koordinatoren.get(host)
    budget = getattr(koordinator, "protokoll", None)
    if isinstance(budget, Protokollbudget):
        await budget.zuruecksetzen()
        await koordinator.async_request_refresh()
        return
    await Store(hass, STORE_VERSION, store_key(entry_id, host)).async_save(
        {"anfragen": 0, "seit": _jetzt()}
    )
    ir.async_delete_issue(hass, DOMAIN, issue_key(entry_id, host))
