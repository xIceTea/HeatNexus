"""Archiv des Befunds je Anlage: 5-Minuten-Werte zu Stunden, Stunden zu Tagen."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any

from homeassistant.util import dt as dt_util

from ..ferienprogramm import URLAUB_BIS, ruht

STUNDEN_TAGE = 60
TAGE_TAGE = 400
UNTER_K = 3.0
# Ein abgeschalteter Heizkreis meldet je nach Steuerung 0 oder sein Frostschutz-Soll von 5 °C.
SOLL_AUS_C = 5.0
# Ein Tag zählt erst mit so vielen Stundenwerten; der DWD verlangt mehr als 21 je Tagesmittel.
MIN_STUNDEN = 21
FASSUNG = 6
HEIZKREIS = "hk"
KESSEL = "k"
MESSWERTE = ("at", "vl", "vi", "soll")
# Schlüssel einer Stunde in Ortszeit; Heizkreis-Befunde und Nachrechnen lesen ihn ebenso.
STUNDE = "%Y-%m-%d %H"
# Teile, die aus der Langzeitstatistik nachgerechnet werden; jeder führt seinen eigenen Stand.
NACHRECHNEN_TEILE = ("stunden", "pflege", "abgas")
# Ein Lauf, dessen letzter Wert länger zurückliegt, endete unbeobachtet, etwa bei einem Neustart.
LAUF_LUECKE = timedelta(minutes=15)
# Höchstens so viele Umstellungen je Tag; mehr wäre ein Fehler im Vergleich, kein Bedienen.
UMSTELLUNGEN_JE_TAG = 100
MELDUNGEN_JE_TAG = 100
NACHTRAEGE_MAX = 100
# Ein Tag gehört zu einem Block der Messung, wenn so viele Stunden ihn tragen und keine einen anderen.
BLOCK_STUNDEN = 20
# Unbehagen in K·h zählt erst ab dieser Abweichung unter dem Ziel; kleinere liegen im Messrauschen.
KOMFORT_TOTBAND_K = 0.2
# Schwankungen von `1/1` Raumtemperatur Sollwert Heizen unter diesem Wert sind keine Umstellung.
SOLL_GLEICH_K = 0.05
# `3/50` Betriebswahl, in der die Heizgrenze gilt: Programm 1 bis 3 und Heizbetrieb.
BETRIEBSWAHL_HEIZEN = frozenset({1, 2, 3, 4})
# Je Tag gespeicherte Stunden der Heizgrenze: die wärmsten mit Heizen, die kältesten ohne.
SCHALT_JE_TAG = 3
# Stunden bis zu diesem Abstand auf der Uhr gelten als Nachbarn; zu Beginn der Sommerzeit folgt 03 auf 01.
NACHBAR_H = 2


def zeitpunkt(text: str, bezug: datetime) -> datetime:
    """Ein gespeicherter Zeitpunkt; ältere Archive führen Ortszeit ohne Zone, dann gilt die von `bezug`."""
    zeit = datetime.fromisoformat(text)
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=bezug.tzinfo)


def _schluessel(zeit: datetime) -> str:
    return zeit.strftime(STUNDE)


def _mittel(werte: Iterable[Any]) -> float | None:
    zahlen = [w for w in werte if isinstance(w, int | float) and not isinstance(w, bool)]
    return round(mean(zahlen), 2) if zahlen else None


def _letzter(eintraege: list[dict[str, Any]], feld: str) -> Any:
    return next((e[feld] for e in reversed(eintraege) if e.get(feld) is not None), None)


def _zahlen(werte: Iterable[Any]) -> list[float]:
    return [w for w in werte if isinstance(w, int | float) and not isinstance(w, bool)]


def _spanne(messungen: list[dict[str, Any]], feld: str) -> dict[str, float | None]:
    zahlen = _zahlen(m.get(feld) for m in messungen)
    return {f"{feld}_min": min(zahlen, default=None), f"{feld}_max": max(zahlen, default=None)}


def _stunde_heizkreis(messungen: list[dict[str, Any]]) -> dict[str, Any]:
    """Messwerte gemittelt, Eingriff wenn einer, Räume je Eintrag gemittelt."""
    stunde: dict[str, Any] = {f: _mittel(m.get(f) for m in messungen) for f in MESSWERTE}
    stunde |= _spanne(messungen, "vl") | _spanne(messungen, "soll")
    stunde["bw"] = _gemeinsam(m.get("bw") for m in messungen)
    stunde["eingriff"] = any(m.get("eingriff") for m in messungen)
    # `None`: ohne Angabe, etwa bei nachgerechneten Stunden; dann zählt der Tag im Vergleich nicht.
    automatik = [m["automatik"] for m in messungen if m.get("automatik") is not None]
    stunde["automatik"] = any(automatik) if automatik else None
    raeume: dict[str, list[list[Any]]] = {}
    for m in messungen:
        for raum, paar in (m.get("raeume") or {}).items():
            raeume.setdefault(raum, []).append(paar)
    stunde["raeume"] = {
        r: [_mittel(p[0] for p in ps), _mittel(p[1] for p in ps)] for r, ps in raeume.items()
    }
    return stunde | _stunde_automatik(messungen)


def _anteile(messungen: list[dict[str, Any]], feld: str) -> dict[str, float] | None:
    """Anteil der Takte je Zustand, mit Fremdwärme als eigenem Anteil; ohne Angabe `None`."""
    mit = [m for m in messungen if m.get(feld) is not None]
    if not mit:
        return None
    zaehler: dict[str, int] = {}
    for m in mit:
        for name in (m[feld], "vorrang" if m.get("vorrang") and feld == "zustand" else None):
            if name is not None:
                zaehler[name] = zaehler.get(name, 0) + 1
    return {n: round(z / len(mit), 2) for n, z in zaehler.items()}


def _stunde_automatik(messungen: list[dict[str, Any]]) -> dict[str, Any]:
    """Anteil je Zustand, Absenkung und Verschiebung in K, Anforderung je Raum in Prozent."""
    anforderung: dict[str, list[Any]] = {}
    for m in messungen:
        for raum, wert in (m.get("anforderung") or {}).items():
            anforderung.setdefault(raum, []).append(wert)
    return {
        "zustand": _anteile(messungen, "zustand"),
        "zustand_vorgemerkt": _anteile(messungen, "zustand_vorgemerkt"),
        "absenkung": _mittel(m.get("absenkung") for m in messungen),
        "kurve": _mittel(m.get("kurve") for m in messungen),
        "anforderung": {r: w for r, ws in anforderung.items() if (w := _mittel(ws)) is not None},
        "block": _gemeinsam(m.get("block") for m in messungen),
        "pv": max((p for m in messungen if (p := m.get("pv")) is not None), default=None),
        "eingriffe": _anzahl(m.get("eingriffe") for m in messungen),
    }


def _anzahl(werte: Iterable[Any]) -> int | None:
    """Summe ganzer Zahlen; ohne jede Angabe `None`, damit ältere Archive keine 0 zeigen."""
    zahlen = [w for w in werte if isinstance(w, int) and not isinstance(w, bool)]
    return sum(zahlen) if zahlen else None


def _gemeinsam(werte: Iterable[Any]) -> str | None:
    """Der eine Wert aller Angaben; verschiedene ergeben „gemischt“, keine Angabe `None`."""
    verschieden = {w for w in werte if w is not None}
    if not verschieden:
        return None
    return verschieden.pop() if len(verschieden) == 1 else "gemischt"


def _stunde_kessel(messungen: list[dict[str, Any]]) -> dict[str, Any]:
    """Zähler mit dem letzten Stand, Wärme als mittlere Leistung über eine Stunde."""
    stunde = {
        "starts": _letzter(messungen, "starts"),
        "bh": _letzter(messungen, "bh"),
        "kwh": _mittel(m.get("kw") for m in messungen),
    }
    return stunde | _mit_stoerung(messungen)


def _mit_stoerung(eintraege: list[dict[str, Any]]) -> dict[str, bool]:
    """Ein Alarmcode in Stunde oder Tag; nur vermerkt, wenn er auftrat."""
    return {"stoerung": True} if any(e.get("stoerung") for e in eintraege) else {}


def vollstaendig(tag: dict[str, Any]) -> bool:
    """Ob genug Stundenwerte den Tag tragen; ältere Tage ohne Zahl gelten als vollständig."""
    stunden = tag.get("stunden")
    return stunden is None or stunden >= MIN_STUNDEN


def heizstunde(stunde: dict[str, Any]) -> bool:
    """Eine Stunde, in der der Heizkreis ein Vorlauf-Soll über dem Frostschutz hatte."""
    return (stunde.get("vl") or 0) > SOLL_AUS_C


def schaltzustand(stunde: dict[str, Any]) -> bool | None:
    """Ob der Heizkreis in dieser Stunde überwiegend geheizt hat, aus `1/2` Vorlauftemperatur Sollwert.

    Im Standby steht das Soll auf 0, während einer WW-Ladung auf 5 °C; die Ladung bleibt Heizen.
    """
    vl, hoch, tief = stunde.get("vl"), stunde.get("vl_max"), stunde.get("vl_min")
    if vl is None:
        return None
    if hoch is None or tief is None:
        return vl > SOLL_AUS_C
    if hoch <= SOLL_AUS_C:
        return False
    if tief > 0:
        return True
    # Teils 0, teils geheizt: die Stunde, in der geschaltet wurde; es zählt der größere Teil.
    return vl / hoch >= 0.5


def _umgestellt(stunde: dict[str, Any], vorher: dict[str, Any] | None) -> bool:
    """Ob sich `1/1` oder `3/50` in dieser Stunde oder gegen die Stunde davor geändert hat."""
    tief, hoch = stunde.get("soll_min"), stunde.get("soll_max")
    if tief is not None and hoch is not None and hoch - tief > SOLL_GLEICH_K:
        return True
    if stunde.get("bw") == "gemischt":
        return True
    if vorher is None:
        return False
    soll, soll_vorher = stunde.get("soll"), vorher.get("soll")
    if soll is not None and soll_vorher is not None and abs(soll - soll_vorher) > SOLL_GLEICH_K:
        return True
    return None not in (stunde.get("bw"), vorher.get("bw")) and stunde["bw"] != vorher["bw"]


def umgestellte(stunden: list[dict[str, Any]]) -> set[str]:
    """Stunden mit einer Umstellung und die jeweils folgende, in der die Steuerung nachzieht."""
    gestoert: set[str] = set()
    vorher: dict[str, Any] | None = None
    nachlauf = False
    for s in stunden:
        anschluss = (
            vorher if vorher and _abstand_h(vorher["zeit"], s["zeit"]) <= NACHBAR_H else None
        )
        if nachlauf and anschluss:
            gestoert.add(s["zeit"])
        nachlauf = _umgestellt(s, anschluss)
        if nachlauf:
            gestoert.add(s["zeit"])
        vorher = s
    return gestoert


def _abstand_h(von: str, bis: str) -> float:
    return (datetime.strptime(bis, STUNDE) - datetime.strptime(von, STUNDE)) / timedelta(hours=1)


def _frei(stunde: dict[str, Any], gestoert: set[str]) -> bool:
    """Heizbetrieb ohne Eingriff, Automatik, Betriebswahl ohne Heizen und ohne Umstellung."""
    soll, bw = stunde.get("soll"), stunde.get("bw")
    if stunde.get("at") is None or soll is None or soll <= SOLL_AUS_C:
        return False
    if stunde.get("eingriff") or stunde.get("automatik") or stunde["zeit"] in gestoert:
        return False
    return bw is None or bw in BETRIEBSWAHL_HEIZEN


def _schalt(stunden: list[dict[str, Any]], gestoert: set[str]) -> dict[str, Any]:
    """Je Tag die wärmsten Stunden mit Heizen und die kältesten ohne, dazu ihre Zahl."""
    frei = [s for s in stunden if _frei(s, gestoert)]
    hoechstes = max((s["soll"] for s in frei), default=0.0)
    heizt: list[list[float]] = []
    ruht: list[float] = []
    for s in frei:
        # Ein niedrigeres Soll als sonst am Tag ist eine Absenkzeit; dort gilt TA Absenkbetrieb.
        if s["soll"] < hoechstes - SOLL_GLEICH_K:
            continue
        zustand = schaltzustand(s)
        if zustand is True:
            heizt.append([round(s["at"], 1), round(s["soll"], 1)])
        elif zustand is False:
            ruht.append(round(s["at"], 1))
    return {
        "heizt": sorted(heizt, reverse=True)[:SCHALT_JE_TAG],
        "ruht": sorted(ruht)[:SCHALT_JE_TAG],
        "n": [len(heizt), len(ruht)],
    }


def _unter(stunden: list[dict[str, Any]]) -> tuple[int, int]:
    """Zahl und längste Folge der Heizstunden mit Vorlauf mehr als 3 K unter Soll."""
    zahl = laenge = laengste = 0
    for s in stunden:
        vl, vi = s.get("vl") or 0, s.get("vi")
        unter = heizstunde(s) and vi is not None and vi < vl - UNTER_K
        zahl += unter
        laenge = laenge + 1 if unter else 0
        laengste = max(laengste, laenge)
    return zahl, laengste


def _tag_heizkreis(stunden: list[dict[str, Any]], gestoert: set[str]) -> dict[str, Any]:
    unter, folge = _unter(stunden)
    return {
        "schalt": _schalt(stunden, gestoert),
        "stunden": len(stunden),
        "at": _mittel(s.get("at") for s in stunden),
        "heizh": sum(heizstunde(s) for s in stunden),
        "unter": unter,
        "folge": folge,
        "automatik_h": sum(bekannt) if (bekannt := _bekannt(stunden, "automatik")) else None,
        "zustand_h": _zustand_h(stunden),
        "vorgemerkt_h": _zustand_h(stunden, "zustand_vorgemerkt"),
        "absenkung_kh": _summe(s.get("absenkung") for s in stunden),
        "block": _block_des_tags(stunden),
        "komfort_kh": _summe(_unbehagen(s) for s in stunden),
        "pv_kwh": max((p for s in stunden if (p := s.get("pv")) is not None), default=None),
        "eingriffe": _anzahl(s.get("eingriffe") for s in stunden),
    }


def _block_des_tags(stunden: list[dict[str, Any]]) -> str | None:
    bloecke = [s.get("block") for s in stunden if s.get("block") is not None]
    if len(bloecke) < BLOCK_STUNDEN or len(set(bloecke)) != 1 or bloecke[0] == "gemischt":
        return None
    return bloecke[0]


def _unbehagen(stunde: dict[str, Any]) -> float | None:
    """Mittel der Räume: wie weit sie mehr als 0,2 K unter ihrem Ziel lagen, in K für diese Stunde."""
    werte = [
        max(ziel - ist - KOMFORT_TOTBAND_K, 0.0)
        for ist, ziel in (stunde.get("raeume") or {}).values()
        if ist is not None and ziel is not None
    ]
    return sum(werte) / len(werte) if werte else None


def _zustand_h(stunden: list[dict[str, Any]], feld: str = "zustand") -> dict[str, float] | None:
    """Stunden je Zustand der Automatik; `None`, wenn keine Stunde ihn kennt."""
    bekannt = [s[feld] for s in stunden if isinstance(s.get(feld), dict)]
    if not bekannt:
        return None
    summe: dict[str, float] = {}
    for anteile in bekannt:
        for name, anteil in anteile.items():
            summe[name] = summe.get(name, 0.0) + anteil
    return {n: round(h, 2) for n, h in summe.items()}


def _summe(werte: Iterable[Any]) -> float | None:
    zahlen = [w for w in werte if isinstance(w, int | float) and not isinstance(w, bool)]
    return round(sum(zahlen), 2) if zahlen else None


def _bekannt(stunden: list[dict[str, Any]], feld: str) -> list[bool]:
    return [bool(s[feld]) for s in stunden if s.get(feld) is not None]


def _tag_kessel(stunden: list[dict[str, Any]]) -> dict[str, Any]:
    kwh = [s["kwh"] for s in stunden if s.get("kwh") is not None]
    return {
        "stunden": len(kwh),
        "starts": _letzter(stunden, "starts"),
        "bh": _letzter(stunden, "bh"),
        "kwh": round(sum(kwh), 1) if kwh else None,
    } | _mit_stoerung(stunden)


def _verschachtelt(roh: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """Nur `{kennung: {schlüssel: {…}}}` übernehmen; alles andere verwerfen."""
    if not isinstance(roh, dict):
        return {}
    return {
        str(k): {str(s): w for s, w in v.items() if isinstance(w, dict)}
        for k, v in roh.items()
        if isinstance(v, dict)
    }


class Archiv:
    """Stunden 60 Tage, Tage 400 Tage, getrennt nach Heizkreis und Kessel."""

    def __init__(self) -> None:
        self.stunden_hk: dict[str, dict[str, dict[str, Any]]] = {}
        self.stunden_k: dict[str, dict[str, dict[str, Any]]] = {}
        self.tage_hk: dict[str, dict[str, dict[str, Any]]] = {}
        self.tage_k: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Kessel und Pflege der letzte Stand; die Logik dazu steht in `pflege.py`.
        self.pflege: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Kessel und Tag die Summen des Abgaswächters; die Logik steht in `abgas.py`.
        self.abgas: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Kessel der Lagerstand (`lager`) und der Zählerstand je Tag (`zaehler`).
        self.brennstoff: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Wärmepumpe und Tag Temperatursummen und Zählerstände; die Logik steht in `waermepumpe.py`.
        self.wp: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Wärmepumpe der Stand der laufenden Messungen; die Logik steht in `waermepumpe_grenzen.py`.
        self.wp_lauf: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Erzeuger und Tag Wärme und Kosten, dazu der letzte Zählerstand; die Logik steht in `heizkosten.py`.
        self.kosten: dict[str, dict[str, dict[str, Any]]] = {}
        self.kosten_stand: dict[str, dict[str, float]] = {}
        # Je Kessel und Tag die Brennerläufe `[Beginn, Minuten, Mindestlaufzeit, Merkmale]`, das letzte
        # Feld nur mit Inhalt; `lauf_offen` der laufende. Die Logik steht in `kessellauf.py`.
        self.kessellauf: dict[str, dict[str, dict[str, Any]]] = {}
        self.lauf_offen: dict[str, dict[str, Any]] = {}
        # Je Kessel und Tag der letzte Stand der Blockade- und Abbruchzähler, nach Adresse.
        self.kesselzaehler: dict[str, dict[str, dict[str, Any]]] = {}
        # Je Tag die Umstellungen `[Uhrzeit, Adresse, Wert, Quelle, alter Wert]`.
        self.umstellungen: dict[str, list[list[Any]]] = {}
        # Je Adresse von `4/92` Softwareversion die zuletzt gemeldete Fassung.
        self.software: dict[str, str] = {}
        # Je Tag die Störungen `[Uhrzeit, Art, Code, Knoten]` und seit wann gezählt wird.
        self.meldungen: dict[str, list[list[Any]]] = {}
        self.meldungen_seit: str | None = None
        # Je Kessel der letzte `2/0` Alarmcode, nur ohne Störspeicher.
        self.alarmcodes: dict[str, int] = {}
        # Je Adresse eines Gesamtzählers die Nachträge `{zeit, benutzer, vorher, sprung, kennung}`, der
        # neueste zuletzt. `begonnen` hält eine offene Rücknahme fest, `zurueck` die erledigte;
        # `verfallen` lässt sich nicht mehr zurücknehmen.
        self.nachtraege: dict[str, list[dict[str, Any]]] = {}
        # Je Zähler mit offenem Nachtrag der zuletzt gelesene Stand; fällt er, zählt der Zähler neu.
        self.zaehlerstaende: dict[str, float] = {}
        # Je Kesselknoten die letzten Aufnahmen bei einer Störung; die Logik steht in `momentaufnahme.py`.
        self.momentaufnahmen: dict[str, list[dict[str, Any]]] = {}
        self._offen: dict[tuple[str, str], tuple[str, list[dict[str, Any]]]] = {}
        self.nachgerechnet: dict[str, int] = {}

    @classmethod
    def aus_dict(cls, roh: Any) -> Archiv:
        """Ein gespeichertes Archiv; Unlesbares ergibt ein leeres."""
        archiv = cls()
        if not isinstance(roh, dict):
            return archiv
        for name in (
            "stunden_hk",
            "stunden_k",
            "tage_hk",
            "tage_k",
            "pflege",
            "abgas",
            "brennstoff",
            "wp",
            "wp_lauf",
            "kosten",
            "kessellauf",
            "kesselzaehler",
        ):
            setattr(archiv, name, _verschachtelt(roh.get(name)))
        # Bis 1.17 `lauf_offen` ohne Zone; eine ältere Fassung bräche an Zeiten mit Zone ab.
        archiv.lauf_offen = _offene_laeufe(roh.get("laeufe_offen", roh.get("lauf_offen")))
        archiv.umstellungen = _umstellungen(roh.get("umstellungen"))
        software = roh.get("software")
        if isinstance(software, dict):
            archiv.software = {str(a): v for a, v in software.items() if isinstance(v, str)}
        archiv.meldungen = _meldungen(roh.get("meldungen"))
        seit = roh.get("meldungen_seit")
        archiv.meldungen_seit = seit if isinstance(seit, str) else None
        archiv.kosten_stand = _zahlen_je(roh.get("kosten_stand"))
        codes = roh.get("alarmcodes")
        if isinstance(codes, dict):
            archiv.alarmcodes = {str(k): c for k, c in codes.items() if _ganzzahl(c)}
        archiv.nachtraege = _nachtraege(roh.get("nachtraege"))
        staende = roh.get("zaehlerstaende")
        if isinstance(staende, dict):
            archiv.zaehlerstaende = {str(a): s for a, s in staende.items() if _zahlen((s,))}
        archiv.momentaufnahmen = _aufnahmen(roh.get("momentaufnahmen"))
        archiv.nachgerechnet = _nachrechenstand(roh.get("nachgerechnet"))
        archiv._lieferungen_kennzeichnen()
        if (roh.get("fassung") or 0) < FASSUNG:
            archiv._tage_heizkreis_neu()
        return archiv

    def _lieferungen_kennzeichnen(self) -> None:
        """Lieferungen aus älteren Ständen bekommen ihre feste Kennung."""
        for teil in self.brennstoff.values():
            lager = teil.get("lager")
            if not isinstance(lager, dict) or not isinstance(lager.get("lieferungen"), list):
                continue
            bekannt = [
                e["id"]
                for e in lager["lieferungen"]
                if isinstance(e, dict) and isinstance(e.get("id"), int)
            ]
            zaehler = max([int(lager.get("lieferung_zaehler") or 0), *bekannt])
            for eintrag in lager["lieferungen"]:
                if isinstance(eintrag, dict) and "id" not in eintrag:
                    zaehler += 1
                    eintrag["id"] = zaehler
            lager["lieferung_zaehler"] = zaehler

    def _tage_heizkreis_neu(self) -> None:
        """Gebildete Heizkreistage aus den gespeicherten Stunden neu zählen, wo diese noch vorliegen."""
        for kreis, tage in self.tage_hk.items():
            stunden = {k[:10] for k in self.stunden_hk.get(kreis, {})}
            self._tage_bilden(HEIZKREIS, kreis, stunden & set(tage))

    def als_dict(self) -> dict[str, Any]:
        return {
            "fassung": FASSUNG,
            "nachgerechnet": dict(self.nachgerechnet),
            "stunden_hk": self.stunden_hk,
            "stunden_k": self.stunden_k,
            "tage_hk": self.tage_hk,
            "tage_k": self.tage_k,
            "pflege": self.pflege,
            "abgas": self.abgas,
            "brennstoff": self.brennstoff,
            "wp": self.wp,
            "wp_lauf": self.wp_lauf,
            "kosten": self.kosten,
            "kosten_stand": self.kosten_stand,
            "kessellauf": self.kessellauf,
            "kesselzaehler": self.kesselzaehler,
            "laeufe_offen": self.lauf_offen,
            "umstellungen": self.umstellungen,
            "software": self.software,
            "meldungen": self.meldungen,
            "meldungen_seit": self.meldungen_seit,
            "alarmcodes": self.alarmcodes,
            "nachtraege": self.nachtraege,
            "zaehlerstaende": self.zaehlerstaende,
            "momentaufnahmen": self.momentaufnahmen,
        }

    def _quellen(self, art: str) -> tuple[dict, dict]:
        if art == HEIZKREIS:
            return self.stunden_hk, self.tage_hk
        return self.stunden_k, self.tage_k

    # --- Sammeln ----------------------------------------------------------
    def messen(self, kreis: str, zeit: datetime, werte: dict[str, Any]) -> bool:
        """Ein Wert eines Heizkreises; die Stunde schließt mit dem ersten Wert der nächsten.

        Liefert, ob dabei eine Stunde abgeschlossen wurde.
        """
        return self._messen(HEIZKREIS, kreis, zeit, werte)

    def messen_kessel(self, kessel: str, zeit: datetime, werte: dict[str, Any]) -> bool:
        """Ein Wert eines Kessels: Zählerstände und Leistung in kW."""
        return self._messen(KESSEL, kessel, zeit, werte)

    def _messen(self, art: str, kennung: str, zeit: datetime, werte: dict[str, Any]) -> bool:
        schluessel = _schluessel(zeit)
        offen = self._offen.get((art, kennung))
        if offen and offen[0] == schluessel:
            offen[1].append(werte)
            return False
        if offen:
            self._abschliessen(art, kennung, offen[0], offen[1])
        self._offen[(art, kennung)] = (schluessel, [werte])
        self._tage_bilden(art, kennung, self._offene_tage(art, kennung, schluessel[:10]))
        return offen is not None

    def _offene_tage(self, art: str, kennung: str, heute: str) -> set[str]:
        """Vergangene Tage mit Stunden, aber ohne Tageswert – auch nach einem Neustart über Mitternacht."""
        stunden, tage = self._quellen(art)
        vorhanden = tage.get(kennung, {})
        return {
            k[:10] for k in stunden.get(kennung, {}) if k[:10] < heute and k[:10] not in vorhanden
        }

    def _abschliessen(
        self, art: str, kennung: str, schluessel: str, messungen: list[dict[str, Any]]
    ) -> None:
        stunden, _ = self._quellen(art)
        verdichten = _stunde_heizkreis if art == HEIZKREIS else _stunde_kessel
        stunden.setdefault(kennung, {})[schluessel] = verdichten(messungen)

    def kessel_lauf(
        self,
        kessel: str,
        zeit: datetime,
        laeuft: bool | None,
        mindest: float | None = None,
        luecke: timedelta = LAUF_LUECKE,
    ) -> None:
        """Ein Takt des Brenners; ein Lauf endet mit dem ersten Takt ohne Leistung.

        Ohne Angabe bleibt alles, wie es ist. Fehlen Takte länger als `luecke`, endet ein
        offener Lauf beim letzten gesehenen Takt.
        """
        if laeuft is None:
            return
        offen = self.lauf_offen.get(kessel)
        zuletzt = zeitpunkt(offen["zuletzt"], zeit) if offen else None
        if offen and zuletzt is not None and zeit - zuletzt > luecke:
            self._lauf_schliessen(kessel, offen, zuletzt)
            offen = None
        if laeuft:
            offen = offen or {"beginn": zeit.isoformat()}
            self.lauf_offen[kessel] = offen | {"zuletzt": zeit.isoformat()}
            if mindest is not None:
                self.lauf_offen[kessel]["mindest"] = mindest
        elif offen:
            self._lauf_schliessen(kessel, offen, zeit)

    def _lauf_schliessen(self, kessel: str, offen: dict[str, Any], ende: datetime) -> None:
        self.lauf_offen.pop(kessel, None)
        beginn = zeitpunkt(offen["beginn"], ende)
        minuten = round((ende - beginn).total_seconds() / 60)
        tag = self.kessellauf.setdefault(kessel, {}).setdefault(beginn.date().isoformat(), {})
        lauf = [beginn.strftime("%H:%M"), minuten, offen.get("mindest")]
        if isinstance(merkmale := offen.get("merkmale"), dict) and merkmale:
            lauf.append(merkmale)
        tag.setdefault("laeufe", []).append(lauf)

    def lauf_merken(self, kessel: str, merkmale: dict[str, Any]) -> None:
        """Merkmale des laufenden Laufs ergänzen."""
        offen = self.lauf_offen.get(kessel)
        if offen is not None and merkmale:
            offen["merkmale"] = (offen.get("merkmale") or {}) | merkmale

    def lauf_hoechstwert(self, kessel: str, feld: str, wert: float) -> None:
        """Den höchsten Wert des laufenden Laufs fortschreiben."""
        bisher = ((self.lauf_offen.get(kessel) or {}).get("merkmale") or {}).get(feld)
        if bisher is None or wert > bisher:
            self.lauf_merken(kessel, {feld: wert})

    def lauf_nachtragen(self, kessel: str, merkmale: dict[str, Any]) -> None:
        """Merkmale des zuletzt beendeten Laufs ergänzen."""
        tage = [v for _, v in sorted(self.kessellauf.get(kessel, {}).items()) if v.get("laeufe")]
        if tage:
            lauf = tage[-1]["laeufe"][-1]
            alt = lauf[3] if len(lauf) > 3 else {}
            lauf[3:] = [alt | merkmale]

    def laufender(self, kessel: str, jetzt: datetime, luecke: timedelta) -> list[Any] | None:
        """Der laufende Brennerlauf als `[Datum, Beginn, Minuten, Merkmale]`; ohne frischen Abruf keiner."""
        if (offen := self.lauf_offen.get(kessel)) is None:
            return None
        beginn, zuletzt = zeitpunkt(offen["beginn"], jetzt), zeitpunkt(offen["zuletzt"], jetzt)
        if jetzt - zuletzt > luecke:
            return None
        minuten = round((zuletzt - beginn).total_seconds() / 60)
        merkmale = dict(offen.get("merkmale") or {})
        return [beginn.date().isoformat(), beginn.strftime("%H:%M"), minuten, merkmale]

    def laeufe(self, kessel: str) -> dict[str, list[list[Any]]]:
        """Brennerläufe je Tag, als Kopie; ohne negative Dauer aus einer früheren Zeitumstellung."""
        return {
            tag: [list(lauf) for lauf in v.get("laeufe", []) if lauf[1] >= 0]
            for tag, v in sorted(self.kessellauf.get(kessel, {}).items())
        }

    def kesselzaehler_setzen(self, kessel: str, tag: str, adresse: str, wert: float) -> None:
        self.kesselzaehler.setdefault(kessel, {}).setdefault(tag, {})[adresse] = wert

    def umstellen(
        self, zeit: datetime, adresse: str, wert: Any, quelle: str, alt: Any = None
    ) -> None:
        """Eine Umstellung an der Steuerung: von Hand über HeatNexus oder an der Anlage selbst."""
        liste = self.umstellungen.setdefault(zeit.date().isoformat(), [])
        if len(liste) < UMSTELLUNGEN_JE_TAG:
            liste.append([zeit.strftime("%H:%M"), adresse, wert, quelle, alt])

    def meldung_merken(self, tag: str, eintrag: list[Any]) -> bool:
        """Eine Störung zählen, jede einmal; wahr, wenn sie neu ist."""
        liste = self.meldungen.setdefault(tag, [])
        if eintrag in liste or len(liste) >= MELDUNGEN_JE_TAG:
            return False
        liste.append(eintrag)
        return True

    # --- Nachtragen -------------------------------------------------------
    def nachtragen(self, kreis: str, stunden: dict[str, dict[str, Any]]) -> int:
        """Vergangene Stunden eines Heizkreises; vorhandene bleiben. Liefert die Zahl neuer."""
        return self._nachtragen(HEIZKREIS, kreis, stunden)

    def nachtragen_kessel(self, kessel: str, stunden: dict[str, dict[str, Any]]) -> int:
        return self._nachtragen(KESSEL, kessel, stunden)

    def _nachtragen(self, art: str, kennung: str, stunden: dict[str, dict[str, Any]]) -> int:
        ziel, _ = self._quellen(art)
        vorhanden = ziel.setdefault(kennung, {})
        neu = {k: v for k, v in stunden.items() if k not in vorhanden}
        # Vorhandene Stunden behalten ihre Werte; nur Fehlendes wie die Spanne kommt hinzu.
        ergaenzt = {k for k, v in stunden.items() if k in vorhanden and v.keys() - vorhanden[k]}
        for k in ergaenzt:
            vorhanden[k] = stunden[k] | vorhanden[k]
        # Ein Tag, dessen Stunden schon gekürzt waren, kennt Automatik und Eingriffe nur aus dem alten Tag.
        bekannt = {k[:10] for k in vorhanden}
        nur_schalt = {k[:10] for k in neu} - bekannt
        vorhanden.update(neu)
        offen = self._offen.get((art, kennung))
        tage = {k[:10] for k in (*neu, *ergaenzt)} - ({offen[0][:10]} if offen else set())
        self._tage_bilden(art, kennung, tage, nur_schalt)
        return len(neu)

    # --- Tage ---------------------------------------------------------------
    def _tage_bilden(
        self, art: str, kennung: str, tage: Iterable[str], nur_schalt: Iterable[str] = ()
    ) -> None:
        gesucht = set(tage)
        if not gesucht:
            return
        stunden, ziel = self._quellen(art)
        alle = [{"zeit": k, **v} for k, v in sorted(stunden.get(kennung, {}).items())]
        je_tag: dict[str, list[dict[str, Any]]] = {}
        for s in alle:
            if s["zeit"][:10] in gesucht:
                je_tag.setdefault(s["zeit"][:10], []).append(s)
        if art != HEIZKREIS:
            for datum, liste in je_tag.items():
                ziel.setdefault(kennung, {})[datum] = _tag_kessel(liste)
            return
        gestoert = umgestellte(alle)
        tage, behalten = ziel.setdefault(kennung, {}), set(nur_schalt)
        for datum, liste in je_tag.items():
            tag = _tag_heizkreis(liste, gestoert)
            alt = tage.get(datum)
            tage[datum] = alt | {"schalt": tag["schalt"]} if alt and datum in behalten else tag

    # --- Lesen --------------------------------------------------------------
    def stunden(self, kreis: str) -> list[dict[str, Any]]:
        """Abgeschlossene Stunden eines Heizkreises, aufsteigend."""
        return [{"zeit": k, **v} for k, v in sorted(self.stunden_hk.get(kreis, {}).items())]

    def tage_heizkreis(self, kreis: str, alle: bool = False) -> list[dict[str, Any]]:
        """Abgeschlossene Tage eines Heizkreises, aufsteigend; ohne `alle` nur vollständige."""
        return [
            {"datum": d, **v}
            for d, v in sorted(self.tage_hk.get(kreis, {}).items())
            if alle or vollstaendig(v)
        ]

    def tage_kessel(self, kessel: str, at_je_tag: dict[str, float]) -> list[dict[str, Any]]:
        """Kesseltage mit dem Tagesmittel der Anlage; ob geheizt wurde, setzt die Auswertung.

        Zählerstände bleiben an jedem Tag; die Wärme nur an vollständigen.
        """
        return [
            {"datum": d, **v, "at": at_je_tag.get(d), "heiztag": False}
            | ({} if vollstaendig(v) else {"kwh": None})
            for d, v in sorted(self.tage_k.get(kessel, {}).items())
        ]

    def zuletzt_umgestellt(self, adresse: str) -> str | None:
        """Der letzte Tag, an dem sich der Wert dieser Adresse an der Steuerung geändert hat."""
        tage = [d for d, liste in self.umstellungen.items() if any(e[1] == adresse for e in liste)]
        return max(tage, default=None)

    def pflege_eintrag(self, kennung: str, art: str) -> dict[str, Any]:
        """Der gespeicherte Stand einer Pflege, als Kopie; leer, wenn es keinen gibt."""
        return dict(self.pflege.get(kennung, {}).get(art, {}))

    def pflege_setzen(self, kennung: str, art: str, eintrag: dict[str, Any]) -> None:
        self.pflege.setdefault(kennung, {})[art] = dict(eintrag)

    def abgas_tage(self, kennung: str) -> dict[str, dict[str, Any]]:
        """Die Tagessummen des Abgaswächters eines Kessels, als Kopie."""
        return {tag: dict(v) for tag, v in self.abgas.get(kennung, {}).items()}

    def abgas_setzen(self, kennung: str, tage: dict[str, dict[str, Any]]) -> None:
        self.abgas[kennung] = {tag: dict(v) for tag, v in tage.items()}

    def lager(self, kennung: str) -> dict[str, Any]:
        """Der Lagerstand eines Kessels, als Kopie; leer ohne eingetragenen Vorrat."""
        return dict(self.brennstoff.get(kennung, {}).get("lager", {}))

    def lager_setzen(self, kennung: str, lager: dict[str, Any]) -> None:
        self.brennstoff.setdefault(kennung, {})["lager"] = dict(lager)

    def zaehler(self, kennung: str) -> dict[str, float]:
        """Der letzte Zählerstand je Tag, als Kopie."""
        return dict(self.brennstoff.get(kennung, {}).get("zaehler", {}))

    def zaehler_setzen(self, kennung: str, tag: str, wert: float) -> None:
        self.brennstoff.setdefault(kennung, {}).setdefault("zaehler", {})[tag] = wert

    def kesselwerte(self, kennung: str) -> dict[str, float]:
        """Was die Anlage zuletzt zu Brennstoff, Heizwert und Leistung eines Kessels meldete, als Kopie."""
        return dict(self.brennstoff.get(kennung, {}).get("kessel", {}))

    def kesselwerte_setzen(self, kennung: str, werte: dict[str, float]) -> None:
        self.brennstoff.setdefault(kennung, {})["kessel"] = dict(werte)

    def offener_nachtrag(self, adresse: str) -> dict[str, Any] | None:
        """Der neueste Nachtrag eines Zählers, der weder zurückgenommen noch verfallen ist."""
        liste = self.nachtraege.get(adresse, [])
        return next((n for n in reversed(liste) if _offen(n)), None)

    def hoechster_stand(self, adresse: str) -> float | None:
        """Der höchste bekannte Stand eines Zählers mit offenem Nachtrag; darunter zählt er neu."""
        if (n := self.offener_nachtrag(adresse)) is None:
            return None
        nachgetragen = round(n["vorher"] + n["sprung"], 6)
        return max(nachgetragen, self.zaehlerstaende.get(adresse, nachgetragen))

    def _danach_nachgetragen(self, adresse: str) -> float:
        """Was nach dem neuesten offenen Nachtrag dazukam und noch gilt, etwa zu kleine Beträge."""
        summe = 0.0
        for n in reversed(self.nachtraege.get(adresse, [])):
            if _offen(n):
                break
            summe += 0 if "zurueck" in n else n["sprung"]
        return summe

    def begonnene_ruecknahme(self, adresse: str) -> dict[str, Any] | None:
        """Der Nachtrag, dessen Rücknahme geschrieben, aber noch nicht geklärt ist."""
        return next((n for n in self.nachtraege.get(adresse, []) if "begonnen" in n), None)

    def nachtraege_schliessen(self, abgelaufen: Callable[[str, dict[str, Any]], bool]) -> bool:
        """Offene Nachträge, deren Frist um ist, verfallen; ob es welche gab.

        Eine begonnene Rücknahme bleibt; über sie entscheidet nur noch der gelesene Stand.
        """
        zu = [
            n
            for adresse, liste in self.nachtraege.items()
            for n in liste
            if _offen(n) and "begonnen" not in n and abgelaufen(adresse, n)
        ]
        for nachtrag in zu:
            nachtrag["verfallen"] = True
        return bool(zu)

    def nachtrag_merken(self, adresse: str, nachtrag: dict[str, Any]) -> None:
        """Einen Nachtrag festhalten; über der Höchstzahl fallen die ältesten heraus."""
        liste = self.nachtraege.setdefault(adresse, [])
        liste.append(nachtrag)
        del liste[:-NACHTRAEGE_MAX]

    def ruecknahme_beenden(self, adresse: str, zurueck: dict[str, Any] | None = None) -> None:
        """Die begonnene Rücknahme gilt mit `zurueck` als erledigt; ohne ist der Nachtrag wieder offen."""
        if nachtrag := self.begonnene_ruecknahme(adresse):
            del nachtrag["begonnen"]
            nachtrag |= zurueck or {}

    def zaehler_fortschreiben(
        self, adresse: str, stand: float | None, kennung: str | None, hoechstens: float
    ) -> bool:
        """Den gelesenen Stand fortschreiben; ob dabei offene Nachträge verfallen sind.

        Das geschieht, wenn der Stand fällt, über `hoechstens` samt späterer eigener Nachträge steigt
        oder die Entität eine andere Gerätekennung trägt.
        """
        letzter = self.hoechster_stand(adresse)
        # Während einer Rücknahme darf der Stand fallen; über sie entscheidet der Client.
        ungeklaert = stand is None or self.begonnene_ruecknahme(adresse) is not None
        neu = (
            not ungeklaert
            and letzter is not None
            and not letzter <= stand <= hoechstens + self._danach_nachgetragen(adresse)
        )
        verfallen = False
        for n in filter(_offen, self.nachtraege.get(adresse, [])):
            if neu or (kennung and (n.get("kennung") or kennung) != kennung):
                n.pop("begonnen", None)
                n["verfallen"] = verfallen = True
        if not ungeklaert:
            self.zaehlerstaende[adresse] = stand
        return verfallen

    def kessel_verschieben(self, kessel: str, feld: str, sprung: float) -> None:
        """Gespeicherte Stände eines Kesselzählers um einen Nachtrag verschieben; jeder Zuwachs bleibt."""
        offen = self._offen.get((KESSEL, kessel))
        eintraege = [
            *self.stunden_k.get(kessel, {}).values(),
            *self.tage_k.get(kessel, {}).values(),
            *(offen[1] if offen else ()),
        ]
        for eintrag in eintraege:
            if isinstance(eintrag.get(feld), int | float):
                eintrag[feld] = _verschoben(eintrag[feld], sprung)

    def brennstoff_verschieben(self, kennung: str, sprung: float) -> None:
        """Gespeicherte Stände des Brennstoffzählers um einen Nachtrag verschieben."""
        zaehler = self.brennstoff.get(kennung, {}).get("zaehler", {})
        for tag, wert in zaehler.items():
            if isinstance(wert, int | float):
                zaehler[tag] = _verschoben(wert, sprung)

    def wp_tage(self, kennung: str) -> dict[str, dict[str, Any]]:
        """Die Tage einer Wärmepumpe, als Kopie."""
        return {tag: dict(v) for tag, v in self.wp.get(kennung, {}).items()}

    def wp_setzen(self, kennung: str, tage: dict[str, dict[str, Any]]) -> None:
        self.wp[kennung] = {tag: dict(v) for tag, v in tage.items()}

    def wp_tag(self, kennung: str, tag: str) -> dict[str, Any]:
        """Ein Tag einer Wärmepumpe, als Kopie; ohne Eintrag leer."""
        return dict(self.wp.get(kennung, {}).get(tag) or {})

    def wp_tag_setzen(self, kennung: str, tag: str, eintrag: dict[str, Any]) -> None:
        self.wp.setdefault(kennung, {})[tag] = dict(eintrag)

    def wp_lauf_stand(self, kennung: str) -> dict[str, dict[str, Any]]:
        """Der Stand der laufenden Messungen einer Wärmepumpe, als Kopie."""
        return {teil: dict(v) for teil, v in self.wp_lauf.get(kennung, {}).items()}

    def wp_lauf_setzen(self, kennung: str, lauf: dict[str, dict[str, Any]]) -> None:
        self.wp_lauf[kennung] = {teil: dict(v) for teil, v in lauf.items()}

    def kesseltag_bisher(self, kessel: str, heute: date) -> dict[str, dict[str, Any]]:
        """Der laufende Tag aus seinen fertigen Stunden; ins Archiv kommt er erst nach Mitternacht."""
        tag = heute.isoformat()
        stunden = [v for k, v in sorted(self.stunden_k.get(kessel, {}).items()) if k[:10] == tag]
        return {tag: _tag_kessel(stunden)} if stunden else {}

    def kosten_tage(self, kennung: str) -> dict[str, dict[str, Any]]:
        """Je Tag Wärme und Kosten eines Erzeugers, als Kopie."""
        return {tag: dict(v) for tag, v in self.kosten.get(kennung, {}).items()}

    def kuerzen(self, heute: date) -> None:
        """Stunden älter als 60 Tage und Tage älter als 400 Tage entfernen; der Vorrat braucht mitunter mehr."""
        grenze_s = (heute - timedelta(days=STUNDEN_TAGE)).isoformat()
        grenze_t = (heute - timedelta(days=TAGE_TAGE)).isoformat()
        for quelle in (self.stunden_hk, self.stunden_k):
            for kennung, eintraege in quelle.items():
                quelle[kennung] = {k: v for k, v in eintraege.items() if k[:10] >= grenze_s}
        je_tag = (self.tage_hk, self.tage_k, self.abgas, self.wp, self.kosten)
        for quelle in (*je_tag, self.kessellauf, self.kesselzaehler):
            for kennung, eintraege in quelle.items():
                grenze = self._vorrat_ab(kennung, grenze_t) if quelle is self.tage_k else grenze_t
                quelle[kennung] = {d: v for d, v in eintraege.items() if d >= grenze}
        self.umstellungen = {d: v for d, v in self.umstellungen.items() if d >= grenze_t}
        self.meldungen = {d: v for d, v in self.meldungen.items() if d >= grenze_t}
        for kennung, eintrag in self.brennstoff.items():
            if "zaehler" in eintrag:
                grenze = self._vorrat_ab(kennung, grenze_t)
                eintrag["zaehler"] = {d: v for d, v in eintrag["zaehler"].items() if d >= grenze}

    def _vorrat_ab(self, kennung: str, grenze: str) -> str:
        """Vorrat ist der letzte gebuchte oder gemessene Stand minus Verbrauch; ab ihm bleibt jeder Tag."""
        lager = self.lager(kennung)
        seit = lager.get("seit") if lager.get("bestand") is not None else None
        voll = (lager.get("max") or {}).get("seit")
        gemessen = [zeit[:10] for zeit, _ in (lager.get("gemessen") or [])[-1:]]
        return min([grenze, *(tag for tag in (seit, voll, *gemessen) if tag)])


def _verschoben(stand: float, sprung: float) -> float:
    """Ein Stand unter dem zurückgenommenen Sprung wurde nie gehoben und bleibt, wie er ist."""
    return round(stand + sprung, 6) if stand + sprung >= 0 else stand


def _offen(nachtrag: dict[str, Any]) -> bool:
    return "zurueck" not in nachtrag and "verfallen" not in nachtrag


def _nachtraege(roh: Any) -> dict[str, list[dict[str, Any]]]:
    """Nur Nachträge mit Zeit, Stand und positivem Sprung; alles andere verwerfen."""
    if not isinstance(roh, dict):
        return {}

    def gueltig(n: Any) -> bool:
        if not isinstance(n, dict) or not isinstance(n.get("zeit"), str):
            return False
        # Ohne Zeitzone ließe sich das Alter nicht berechnen.
        if (zeit := dt_util.parse_datetime(n["zeit"])) is None or zeit.tzinfo is None:
            return False
        if "begonnen" in n:
            b = n["begonnen"]
            if not isinstance(b, dict) or len(_zahlen((b.get("stand"), b.get("ziel")))) < 2:
                return False
        zahlen = _zahlen((n.get("vorher"), n.get("sprung")))
        return len(zahlen) == 2 and zahlen[0] >= 0 and zahlen[1] > 0

    return {
        str(a): [n for n in liste if gueltig(n)]
        for a, liste in roh.items()
        if isinstance(liste, list)
    }


def _zahlen_je(roh: Any) -> dict[str, dict[str, float]]:
    """Je Kennung nur die Zahlen; alles andere verwerfen."""
    if not isinstance(roh, dict):
        return {}
    return {
        str(k): {str(n): float(w) for n, w in v.items() if isinstance(w, int | float)}
        for k, v in roh.items()
        if isinstance(v, dict)
    }


def _ganzzahl(wert: Any) -> bool:
    return isinstance(wert, int) and not isinstance(wert, bool)


def _offene_laeufe(roh: Any) -> dict[str, dict[str, Any]]:
    """Offene Läufe mit lesbarem Beginn und letztem Takt; alles andere verwerfen."""
    if not isinstance(roh, dict):
        return {}
    gueltig = {}
    for kessel, lauf in roh.items():
        try:
            datetime.fromisoformat(lauf["beginn"])
            datetime.fromisoformat(lauf["zuletzt"])
        except (TypeError, KeyError, ValueError):
            continue
        gueltig[str(kessel)] = dict(lauf)
    return gueltig


def _umstellungen(roh: Any) -> dict[str, list[list[Any]]]:
    """Umstellungen je Tag; bis 1.18.0-beta.1 ohne den alten Wert, der dann `None` ist."""
    if not isinstance(roh, dict):
        return {}
    gelesen = {
        str(tag): [
            [*e, None][:5]
            for e in liste
            if isinstance(e, list) and len(e) in (4, 5) and not _mitgelaufen(str(tag), e)
        ]
        for tag, liste in roh.items()
        if isinstance(liste, list)
    }
    return {tag: liste for tag, liste in gelesen.items() if liste}


def _meldungen(roh: Any) -> dict[str, list[list[Any]]]:
    """Gezählte Störungen je Tag; Unlesbares fällt weg."""
    if not isinstance(roh, dict):
        return {}
    return {
        str(tag): [
            e for e in liste if isinstance(e, list) and len(e) == 4 and _ganzzahl(e[2]) and e[1]
        ]
        for tag, liste in roh.items()
        if isinstance(liste, list)
    }


def _aufnahmen(roh: Any) -> dict[str, list[dict[str, Any]]]:
    """Aufnahmen je Kesselknoten; Unlesbares fällt weg."""
    if not isinstance(roh, dict):
        return {}
    return {
        str(knoten): [a for a in liste if isinstance(a, dict)]
        for knoten, liste in roh.items()
        if isinstance(liste, list)
    }


def _mitgelaufen(tag: str, eintrag: list[Any]) -> bool:
    """Ob das Urlaubsdatum nur dem Kalender folgte; bis 1.18.0-beta.1 stand das als Umstellung da."""
    _, adresse, wert, quelle, *_ = eintrag
    if quelle != "anlage" or not str(adresse).endswith(f"/{URLAUB_BIS}/0"):
        return False
    try:
        return ruht(wert, date.fromisoformat(tag))
    except ValueError:
        return False


def _nachrechenstand(roh: Any) -> dict[str, int]:
    """Stand je Teil; ein früher gemeinsamer Stand gilt für jeden Teil."""
    if _ganzzahl(roh):
        return dict.fromkeys(NACHRECHNEN_TEILE, roh)
    if not isinstance(roh, dict):
        return {}
    return {
        teil: stand for teil, stand in roh.items() if teil in NACHRECHNEN_TEILE and _ganzzahl(stand)
    }
