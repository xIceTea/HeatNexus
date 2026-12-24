"""Wer welche Entität sehen und stellen darf.

Die Oberfläche baut ihren Abzug auf dem Server und läse die Zustandstabelle
sonst ungefiltert. Home Assistant führt die Rechte am Benutzer der Verbindung;
hier werden sie angewandt.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ


def darf_lesen(benutzer: Any, entity_id: str) -> bool:
    """Ob dieser Benutzer die Adresse lesen darf.

    Ohne Benutzer gilt keine Einschränkung: Dann kommt der Aufruf nicht von
    einer Verbindung, sondern aus der Integration selbst.
    """
    rechte = getattr(benutzer, "permissions", None)
    if rechte is None:
        return True
    return bool(rechte.check_entity(entity_id, POLICY_READ))


def darf_stellen(benutzer: Any, entity_ids: Iterable[str]) -> bool:
    """Ob dieser Benutzer den Wert hinter diesen Entitäten ändern darf.

    Ohne Entität zählt das Recht, alle Entitäten zu steuern: Einen einzelnen Wert kann die Richtlinie dann nicht nennen.
    """
    rechte = benutzer.permissions
    if ids := list(entity_ids):
        return all(rechte.check_entity(entity_id, POLICY_CONTROL) for entity_id in ids)
    return bool(rechte.access_all_entities(POLICY_CONTROL))
