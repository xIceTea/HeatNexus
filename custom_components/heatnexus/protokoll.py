"""Zugriffsprotokoll des InfoWIN Touch: Anfragen zählen, Abstand halten, vor dem Volllaufen melden.

Das Touch schreibt jede Anfrage von außen in ein Protokoll im Arbeitsspeicher, das erst ein
Neustart des Geräts leert. HeatNexus fragt dort so selten, dass es lange klein bleibt.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import logging
import math
import time
from typing import Any

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .erkennungsstand import laufzeitdaten, systems

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
SPEICHERN_NACH_S = 60

# Eine Protokollzeile je Anfrage, ohne Kennung des Absenders.
ZEILE_BYTE = 150
# Ab hier der erste Hinweis, ab hier der dringende; der Abruf läuft in beiden Fällen weiter.
HINWEIS_BYTE = 20_000_000
DRINGEND_BYTE = 30_000_000
BYTE_JE_MB = 1_000_000
# So lange reicht das Tagesbudget bis zum Hinweis.
HORIZONT_TAGE = 60
ANFRAGEN_JE_TAG = HINWEIS_BYTE // ZEILE_BYTE // HORIZONT_TAGE
# Zeit, die eine Anfrage vom Tagesbudget beansprucht.
KOSTEN_S = 86400 / ANFRAGEN_JE_TAG
# Längster Abstand zwischen zwei Abrufen; was darüber hinausgeht, tragen die folgenden ab.
ABSTAND_MAX_S = 3600
# Mehr Schuld bleibt nicht stehen; nach einer Entlastung gilt so bald wieder der gewählte Takt.
SCHULD_MAX_S = 2 * ABSTAND_MAX_S


def betroffen(geraeteinfo: object) -> bool:
    """Ob die Steuerung ein InfoWIN Touch ist; nur dort zählt HeatNexus mit."""
    info = geraeteinfo if isinstance(geraeteinfo, dict) else {}
    return "mb6620" in str(info.get("device") or "").lower()


def store_key(entry_id: str, host: str) -> str:
    """Speicherschlüssel des Zählers einer Steuerung."""
    return f"{DOMAIN}_protokoll_{entry_id}_{host.replace('.', '_')}"


def issue_key(entry_id: str, host: str) -> str:
    """Kennung des ersten Hinweises einer Steuerung."""
    return f"protokoll_{entry_id}_{host}"


def dringend_key(entry_id: str, host: str) -> str:
    """Kennung des dringenden Hinweises; eigene, damit ein übergangener erster ihn nicht verdeckt."""
    return f"protokoll_dringend_{entry_id}_{host}"


def _jetzt() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _stand(anfragen: int = 0, seit: str | None = None) -> dict[str, Any]:
    """Der gespeicherte Aufbau; ohne Angaben der leere Stand ab jetzt."""
    return {"anfragen": anfragen, "seit": seit or _jetzt()}


def _speicher(hass: HomeAssistant, entry_id: str, host: str) -> Store:
    return Store(hass, STORE_VERSION, store_key(entry_id, host))


def _hinweise_entfernen(hass: HomeAssistant, entry_id: str, host: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_key(entry_id, host))
    ir.async_delete_issue(hass, DOMAIN, dringend_key(entry_id, host))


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
        uhr: Callable[[], float] = time.monotonic,
    ) -> None:
        self.hass = hass
        self._entry_id = entry_id
        self._host = host
        self._label = label
        self._store = store
        self._uhr = uhr
        self.anfragen = anfragen
        self.seit = seit or _jetzt()
        self.abstand_s: int | None = None
        # Zeit, die Anfragen der Durchläufe noch vom Tagesbudget beanspruchen, und ihr Zeitpunkt.
        self._schuld_s = 0.0
        self._schuld_von = uhr()
        self._kosten_s: float | None = None
        # Gesetzt, sobald die Steuerung entfernt ist; danach entsteht kein Speicher mehr.
        self._entfernt = False

    @classmethod
    async def laden(
        cls, hass: HomeAssistant, entry_id: str, host: str, label: str
    ) -> Protokollbudget:
        store = _speicher(hass, entry_id, host)
        daten = await _gespeichert(store, host)
        seit = daten.get("seit") if isinstance(daten.get("seit"), str) else None
        budget = cls(hass, entry_id, host, label, store, _anfragen_lesen(daten), seit)
        budget._hinweis_pflegen()
        return budget

    @property
    def byte_geschaetzt(self) -> int:
        return self.anfragen * ZEILE_BYTE

    @property
    def dringend(self) -> bool:
        return self.byte_geschaetzt >= DRINGEND_BYTE

    @property
    def horizont_gehalten(self) -> bool | None:
        """Ob ein Durchlauf höchstens so viel Zeit kostet, wie der längste Abstand abträgt."""
        return None if self._kosten_s is None else self._kosten_s <= ABSTAND_MAX_S

    def _daten(self) -> dict[str, Any]:
        return _stand(self.anfragen, self.seit)

    def zaehlen(self, anzahl: int) -> None:
        """Anfragen dazuzählen, gespeichert wird gebündelt."""
        if anzahl <= 0 or self._entfernt:
            return
        self.anfragen += anzahl
        self._store.async_delay_save(self._daten, SPEICHERN_NACH_S)
        self._hinweis_pflegen()

    def _schuld_jetzt(self) -> float:
        """Die Schuld sinkt nur um die Zeit, die seit dem letzten Durchlauf vergangen ist."""
        return max(0.0, self._schuld_s - (self._uhr() - self._schuld_von))

    def abstand(self, anfragen: int, takt: int) -> int:
        """Sekunden bis zum nächsten Abruf: jede Anfrage des Durchlaufs kostet Zeit vom Tagesbudget."""
        self._kosten_s = max(anfragen, 0) * KOSTEN_S
        self._schuld_s = min(SCHULD_MAX_S, self._schuld_jetzt() + self._kosten_s)
        self._schuld_von = self._uhr()
        self.abstand_s = min(ABSTAND_MAX_S, max(takt, math.ceil(self._schuld_s)))
        return self.abstand_s

    async def async_entladen(self) -> None:
        """Beim Entladen sofort speichern; ein späterer Schreibauftrag ginge sonst verloren."""
        if not self._entfernt:
            await self._store.async_save(self._daten())

    async def async_umziehen(self, host: str) -> None:
        """Unter der neuen Adresse der Steuerung weiterzählen; der Speicher der alten entfällt."""
        alt = self._store
        self._host = host
        self._store = _speicher(self.hass, self._entry_id, host)
        await self._store.async_save(self._daten())
        await alt.async_remove()
        self._hinweis_pflegen()

    async def async_entfernen(self) -> None:
        """Die Steuerung ist entfernt: Speicher löschen, das folgende Entladen schreibt nichts mehr."""
        self._entfernt = True
        await self._store.async_remove()

    async def zuruecksetzen(self) -> None:
        """Nach einem Neustart des Touch: von vorn zählen."""
        leer = _stand()
        self.anfragen, self.seit = leer["anfragen"], leer["seit"]
        await self._store.async_save(leer)
        self._hinweis_pflegen()

    def _hinweis_pflegen(self) -> None:
        """Unter der ersten Schwelle kein Hinweis, darüber genau einer; der dringende löst ab."""
        if self.byte_geschaetzt < HINWEIS_BYTE:
            _hinweise_entfernen(self.hass, self._entry_id, self._host)
            return
        erster = issue_key(self._entry_id, self._host)
        zweiter = dringend_key(self._entry_id, self._host)
        anlage = self._label or self._host
        ir.async_delete_issue(self.hass, DOMAIN, erster if self.dringend else zweiter)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            zweiter if self.dringend else erster,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR if self.dringend else ir.IssueSeverity.WARNING,
            translation_key="protokoll_dringend" if self.dringend else "protokoll_voll",
            translation_placeholders={"anlage": anlage},
            data={"entry_id": self._entry_id, "host": self._host, "anlage": anlage},
        )

    def diagnose(self) -> dict[str, Any]:
        return {
            "anfragen_seit_neustart": self.anfragen,
            "seit": self.seit,
            "mb_geschaetzt": round(self.byte_geschaetzt / BYTE_JE_MB, 1),
            "hinweis_ab_mb": HINWEIS_BYTE // BYTE_JE_MB,
            "dringend_ab_mb": DRINGEND_BYTE // BYTE_JE_MB,
            "anfragen_je_tag_budget": ANFRAGEN_JE_TAG,
            "abstand_s": self.abstand_s,
            "schuld_s": round(self._schuld_jetzt()),
            "horizont_gehalten": self.horizont_gehalten,
            "dringend": self.dringend,
        }


async def _gespeichert(store: Store, host: str) -> dict[str, Any]:
    """Der gespeicherte Zähler; ein unlesbarer Speicher zählt als leer."""
    try:
        daten = await store.async_load()
    except Exception as err:
        _LOGGER.warning("Zähler des Zugriffsprotokolls von %s nicht lesbar: %s", host, err)
        return {}
    return daten if isinstance(daten, dict) else {}


def _laufend(hass: HomeAssistant, entry_id: str, host: str) -> tuple[Any, Protokollbudget | None]:
    """Koordinator und Budget einer Steuerung, solange ihr Eintrag geladen ist."""
    eintrag = hass.config_entries.async_get_entry(entry_id)
    koordinatoren = ((laufzeitdaten(eintrag) if eintrag else None) or {}).get("coordinators") or {}
    koordinator = koordinatoren.get(host)
    budget = getattr(koordinator, "protokoll", None)
    return koordinator, budget if isinstance(budget, Protokollbudget) else None


def _gehoert_zum_eintrag(hass: HomeAssistant, entry_id: str, host: str) -> bool:
    eintrag = hass.config_entries.async_get_entry(entry_id)
    return eintrag is not None and any(s.get(CONF_HOST) == host for s in systems(eintrag))


async def zuruecksetzen(hass: HomeAssistant, entry_id: str, host: str) -> None:
    """Zähler einer Steuerung zurücksetzen, auch wenn die Anlage gerade nicht geladen ist.

    Gehört die Adresse nicht mehr zum Eintrag, entfällt nur der Hinweis.
    """
    koordinator, budget = _laufend(hass, entry_id, host)
    if budget is not None:
        await budget.zuruecksetzen()
        await koordinator.async_request_refresh()
        return
    if _gehoert_zum_eintrag(hass, entry_id, host):
        await _speicher(hass, entry_id, host).async_save(_stand())
    _hinweise_entfernen(hass, entry_id, host)


async def umziehen(hass: HomeAssistant, entry_id: str, alt: str, neu: str) -> None:
    """Den Zähler einer Steuerung auf ihre neue Adresse umziehen, geladen oder nicht."""
    _, budget = _laufend(hass, entry_id, alt)
    if budget is not None:
        await budget.async_umziehen(neu)
        return
    quelle = _speicher(hass, entry_id, alt)
    if daten := await _gespeichert(quelle, alt):
        await _speicher(hass, entry_id, neu).async_save(daten)
    await quelle.async_remove()


async def entfernen(hass: HomeAssistant, entry_id: str, host: str) -> None:
    """Den Zähler einer entfernten Steuerung löschen; ein laufendes Budget schreibt nicht mehr."""
    _, budget = _laufend(hass, entry_id, host)
    if budget is not None:
        await budget.async_entfernen()
        return
    await _speicher(hass, entry_id, host).async_remove()
