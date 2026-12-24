"""Sammel-Lesezugriff über die Menü-Ebenen einer Funktion.

`GET /1/<node>/<fct>` nennt die Ebenen samt Anzahl, `GET .../<menuId>` liefert
die Datenpunkte seitenweise. So entsteht, was die kuratierten Tabellen nicht
führen – und welche Funktionen ein Knoten hat, ohne sie zu melden.
"""

from __future__ import annotations

import asyncio
import logging

from .. import geraete
from ..const import (
    FCT_ENTITY_MAP,
    FCT_IDS_UNGEMELDET,
    FINGERABDRUCK_MIN_TREFFER,
    GATEWAY_FEHLER,
    MENU_PAGE_SIZE,
    MENU_WIEDERHOLPAUSE_S,
    MENU_WIEDERHOLUNGEN,
)
from ..device_db import get_layers
from . import instanzen
from .gemeinsam import endliche_zahl, gelesene_ebenen, kuratierte_adressen

_LOGGER = logging.getLogger(__name__)


def _kennung_im_eintrag(eintrag: object, schluessel: str) -> str | int | None:
    """Die Kennung eines Menüeintrags, Zahl oder Text; None heißt unlesbar."""
    kennung = eintrag.get(schluessel) if isinstance(eintrag, dict) else None
    return kennung if isinstance(kennung, str | int) and not isinstance(kennung, bool) else None


class MenuesMixin:
    """Datenpunkte über die Menü-Ebenen einer Funktion einlesen."""

    async def _menue_abruf(self, url: str):
        """Ein Menüabruf, nach einem Gateway-Fehler mit wachsender Pause wiederholt.

        Manche Steuerungen brechen lange Menüantworten mit 502 oder 504 ab; derselbe Abruf gelingt danach.
        """
        for versuch in range(MENU_WIEDERHOLUNGEN + 1):
            data, status = await self._get(url)
            if status not in GATEWAY_FEHLER or versuch == MENU_WIEDERHOLUNGEN:
                return data, status
            await asyncio.sleep(MENU_WIEDERHOLPAUSE_S * (versuch + 1))
        return data, status

    async def _read_menu(
        self, prefix: str, menu_id: str, expected: int, gewuenscht, schluessel: str = "OID"
    ) -> list:
        """Eine Menü-Ebene lesen, soweit sie gebrauchte Datenpunkte enthält.

        Ein Abruf liefert höchstens MENU_PAGE_SIZE Datenpunkte; weitere holt
        das Gerät über ?offset=<n>. Jeder Eintrag enthält bereits Wert und
        Metadaten, ein zusätzlicher Einzelabruf entfällt damit.

        Enthält die erste Seite keinen einzigen Datenpunkt der gewählten
        Bedienebenen, werden die restlichen Seiten übersprungen. Die großen
        Werksebenen-Menüs des Kessels umfassen bis zu 95 Datenpunkte – das
        spart bei abgewählter Werksebene den Großteil der Anfragen.

        `schluessel` sagt, woran ein Eintrag zu erkennen ist. Im LON-Adressraum
        führen die Einträge keine `OID`, sondern einen `nvIndex`; das
        Seitenprotokoll ist dasselbe und steht deshalb nur hier.
        """
        base = f"{self.basis}/api/1.0/lookup{prefix}/{menu_id}"
        items: list = []
        seen: set = set()
        offset = 0

        def brauchbar(eintrag) -> bool:
            # Eine Adresse ist Text, ein `nvIndex` Zahl oder Text; alles andere ist kein Datenpunkt.
            kennung = _kennung_im_eintrag(eintrag, schluessel)
            return isinstance(kennung, str) or (kennung is not None and schluessel != "OID")

        # Das Bedienteil der Anlage fordert mit count=-1 alle Einträge einer
        # Ebene auf einmal an. Es gibt Steuerungen, die darauf mit einer leeren
        # Liste antworten; dort wird nach dem ersten Versuch geblättert.
        if expected > MENU_PAGE_SIZE and self._sammelseite is not False:
            data, status = await self._menue_abruf(f"{base}?count=-1&offset=0")
            if status == 200 and isinstance(data, list):
                # Eine Antwort zählt, ein Fehler nicht: Sonst schaltete eine
                # einzelne Störung das Sammeln dauerhaft ab.
                self._sammelseite = len(data) > MENU_PAGE_SIZE
                if self._sammelseite:
                    items = [i for i in data if brauchbar(i)]
                    self._kurze_ebene(prefix, menu_id, items, expected, schluessel)
                    return items

        while True:
            url = base if offset == 0 else f"{base}?offset={offset}"
            data, status = await self._menue_abruf(url)
            if status != 200 or not isinstance(data, list):
                self._luecke_merken(prefix)
                break
            if not data:
                break
            fresh = [i for i in data if brauchbar(i) and i[schluessel] not in seen]
            if not fresh:
                break
            items.extend(fresh)
            seen.update(i[schluessel] for i in fresh)
            # Ohne angekündigte Anzahl endet die Ebene erst mit der kurzen Seite.
            if (expected and len(items) >= expected) or len(data) < MENU_PAGE_SIZE:
                break
            if (
                offset == 0
                and gewuenscht is not None
                and not any(gewuenscht(self._gnmn(prefix, i[schluessel])) for i in fresh)
            ):
                _LOGGER.debug(
                    "Menü %s/%s übersprungen: keine Datenpunkte der gewählten Ebenen",
                    prefix,
                    menu_id,
                )
                return items
            offset += MENU_PAGE_SIZE

        self._kurze_ebene(prefix, menu_id, items, expected, schluessel)
        return items

    def _kurze_ebene(
        self, prefix: str, menu_id: str, items: list, erwartet: int, schluessel: str
    ) -> None:
        """Eine Ebene mit weniger Datenpunkten als angekündigt merken.

        Manche Steuerungen lassen fehlerhafte Plätze still weg; die Erkennung liest die Ebene dann nach.
        """
        if not erwartet or len(items) >= erwartet:
            return
        _LOGGER.debug(
            "Menü %s/%s: %d von %d Datenpunkten gelesen", prefix, menu_id, len(items), erwartet
        )
        # Ohne gelieferte Adresse ist die Ebene nicht zuzuordnen; dann gilt die ganze Funktion.
        if not items or schluessel != "OID":
            self._luecke_merken(prefix)
            return
        self._luecke_merken(prefix, {self._gnmn(prefix, i[schluessel]) for i in items})

    def _luecke_merken(self, prefix: str, anker: set[str] | None = None) -> None:
        """Eine Lücke im Menü merken; ohne Anker gilt sie für die ganze Funktion."""
        bisher = self._menue_luecken.get(prefix, set())
        self._menue_luecken[prefix] = None if anker is None or bisher is None else bisher | anker

    @staticmethod
    def _ebene_ohne_antwort(prefix: str, menu_id: str, fehler: BaseException) -> None:
        """Eine Menü-Ebene ohne Antwort: übergehen oder den Lauf abbrechen.

        Eine Zeitüberschreitung kostet nur ihre Ebene. Alles andere ist ein
        Fehler der Verbindung; ihn zu verschlucken hieße, einen halben
        Erkennungsstand als vollständig zu speichern.
        """
        if not isinstance(fehler, TimeoutError):
            raise fehler
        _LOGGER.warning("Menü %s/%s antwortet nicht und wird übergangen", prefix, menu_id)

    def _typ_aus_datenpunkten(self, prefix: str, menu_data: dict) -> int | None:
        """Den Funktionstyp aus den gefundenen Adressen erschließen.

        Für eine Funktion, die `GET /1` nicht meldet, gibt es keinen `fctType`
        – und ohne ihn greift weder die kuratierte Tabelle noch die
        Ebenenzuordnung. Die Datenpunkte selbst sind aber kennzeichnend genug:
        Verglichen wird, welcher Anteil einer kuratierten Tabelle sich
        wiederfindet.

        Entschieden wird nach Anteil, nicht nach Trefferzahl, und erst ab
        `FINGERABDRUCK_MIN_TREFFER` Treffern – die Begründung für beides steht
        an der Konstanten.
        """
        vorhanden = {self._gnmn(prefix, oid) for oid in menu_data}
        if not vorhanden:
            return None

        bester: tuple[float, int, int] | None = None
        for fct_type, eintraege in FCT_ENTITY_MAP.items():
            tabelle = {d["oid"].strip("/").rsplit("/", 1)[0] for d in eintraege}
            treffer = len(tabelle & vorhanden)
            if treffer < FINGERABDRUCK_MIN_TREFFER:
                continue
            wertung = (treffer / len(tabelle), treffer, fct_type)
            if bester is None or wertung > bester:
                bester = wertung
        if bester is None:
            return None

        anteil, treffer, fct_type = bester
        _LOGGER.info(
            "%s ist in der Struktur nicht gemeldet, nach seinen Datenpunkten "
            "aber Funktionstyp %s (%s von %s Adressen, %.0f %%)",
            prefix,
            fct_type,
            treffer,
            len(FCT_ENTITY_MAP[fct_type]),
            anteil * 100,
        )
        return fct_type

    async def _ungemeldete_funktionen(self, device_id: str, gemeldet: list[dict]) -> list[dict]:
        """Funktionen suchen, die der Knoten hat, aber nicht meldet.

        **Ein Knoten kann antworten, ohne sich anzukündigen.** Es gibt Anlagen,
        deren Kessel in `GET /1` ausschließlich seinen LON-Adressraum führt und
        keine Funktion mit `fctType`. Die Datenpunkte darunter antworten
        trotzdem – vollständig, mit Metadaten und Werten. Wer nur die
        gemeldeten Funktionen liest, hält so einen Kessel für nicht vorhanden
        und legt für ihn keine einzige Entität an.

        Geprüft wird nur, wenn der Knoten gar keine brauchbare Funktion meldet;
        an einem Knoten mit gemeldeter Funktion wäre es geraten.
        """
        vergeben = {f.get("fctId") for f in gemeldet}
        gefunden = []
        for fct_id in FCT_IDS_UNGEMELDET:
            if fct_id in vergeben:
                continue
            prefix = f"{device_id}/{fct_id}"
            menu_data = await self._read_function_menus(prefix, None)
            if not menu_data:
                continue
            fct_type = self._typ_aus_datenpunkten(prefix, menu_data)
            if fct_type is None:
                _LOGGER.debug("%s antwortet, passt aber zu keiner bekannten Bauart", prefix)
                continue
            # Der Fingerabdruck macht jeden DAP-Kessel fct 9; den Namen nennt die Klasse.
            klasse = self.geraeteklasse.get(device_id.split("/")[2])
            gefunden.append(
                {
                    "fctId": fct_id,
                    "fctType": fct_type,
                    "name": geraete.modell(fct_type, klasse) or f"Funktion {fct_type}",
                    "_menus": menu_data,
                }
            )
        return gefunden

    async def _menue_ebenen(self, prefix: str) -> dict[str, int] | None:
        """Die Menü-Ebenen einer Funktion und ihre angekündigte Länge.

        ``None``, wenn die Funktion keine Menüliste liefert – ältere Firmware
        kennt sie nicht, dann greifen Einzelabfragen.
        """
        # Ein Knoten, der die Verbindung annimmt und dann schweigt, gilt als
        # ohne Menüliste. Der Rest der Anlage wird deswegen nicht aufgegeben.
        try:
            root, status = await self._menue_abruf(f"{self.basis}/api/1.0/lookup{prefix}")
        except TimeoutError:
            _LOGGER.warning("%s antwortet nicht und wird übergangen", prefix)
            status = 0
        if status == 0 or status >= 500:
            self._wurzel_ohne_antwort.add(prefix)
        # Nur `404` und eine leere Liste heißen: kein Menü. Alles andere sagt nichts über den Teil.
        if status == 404 or (status == 200 and root == []):
            return None
        if (
            status != 200
            or not isinstance(root, list)
            or _kennung_im_eintrag(root[0], "id") is None
        ):
            _LOGGER.debug("%s: Menüwurzel ohne Auskunft (HTTP %s)", prefix, status)
            self._wurzel_luecken.add(prefix)
            return None
        ebenen: dict[str, int] = {}
        for m in root:
            if (kennung := _kennung_im_eintrag(m, "id")) is None:
                # Ein unlesbarer Eintrag kann eine Ebene sein; die Funktion wird einzeln nachgelesen.
                self._luecke_merken(prefix)
                continue
            ebenen[str(kennung)] = max(int(endliche_zahl(m.get("count")) or 0), 0)
        return ebenen

    async def _read_function_menus(self, prefix: str, fct_type: int | None) -> dict:
        """Alle Datenpunkte einer Funktion über ihre Menü-Ebenen einlesen."""
        menus = await self._menue_ebenen(prefix)
        if menus is None:
            # Eine gemeldete Funktion mit bekannten Ebenen liest die Erkennung dann Adresse für Adresse.
            if get_layers(fct_type):
                self._wurzel_luecken.discard(prefix)
            return {}

        layers = get_layers(fct_type) or {}
        interessant = {g for lvl in gelesene_ebenen(self.levels) for g in layers.get(lvl, [])}
        # Kuratierte Datenpunkte und bekannte Ausnahmen zählen immer dazu.
        interessant.update(kuratierte_adressen(fct_type))
        interessant.update(self.aufgenommen_in(prefix))
        pruefer = interessant.__contains__ if interessant else None

        results = await asyncio.gather(
            *(self._read_menu(prefix, menu_id, count, pruefer) for menu_id, count in menus.items()),
            return_exceptions=True,
        )
        datapoints: dict = {}
        ebenen: dict[str, list[str]] = {}
        for menu_id, items in zip(menus, results, strict=True):
            if isinstance(items, BaseException):
                self._ebene_ohne_antwort(prefix, menu_id, items)
                self._luecke_merken(prefix)
                continue
            for item in items:
                oid = item.get("OID")
                if oid:
                    datapoints[oid] = item
                    ebenen.setdefault(oid, []).append(menu_id)
        # Wo Ebenen je Instanz gelten, merkt sich jede Adresse ihre Ebenen für den Namen.
        if fct_type in instanzen.EBENEN:
            for oid, ids in ebenen.items():
                datapoints[oid]["_ebenen"] = ids
        _LOGGER.debug("%s: %d Datenpunkte aus %d Menü-Ebenen", prefix, len(datapoints), len(menus))
        return datapoints
