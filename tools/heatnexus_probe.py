#!/usr/bin/env python3
"""HeatNexus – Anlagen-Probe für Windhager-Heizungen.

Liest Struktur, Menü-Ebenen, Datenpunkte und Zeitprogramme einer oder mehrerer
Anlagen aus und schreibt JSON, CSV und einen Markdown-Bericht. Nutzt nur die
Python-Standardbibliothek.

Ohne Argumente startet der geführte Modus (Auswahlmenü). Alternativ direkt:

    python tools/heatnexus_probe.py menus 192.0.2.10 192.0.2.11
    python tools/heatnexus_probe.py oid 192.0.2.10 /1/15/0/3/50/0
    python tools/heatnexus_probe.py all 192.0.2.10 -o probe
    python tools/heatnexus_probe.py modbus 192.0.2.10 -o probe
    python tools/heatnexus_probe.py auto 192.0.2.10 -o probe
    (modbus/auto über Port 502, ohne Passwort; auto nimmt REST, wo erreichbar)

Passwörter werden nie gespeichert. Sie kommen aus einer verdeckten Eingabe,
aus der Umgebungsvariablen HEATNEXUS_PW oder aus `--password`; Letzteres steht
in Prozessliste und Shell-Verlauf.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import contextlib
import contextvars
import csv
import datetime as dt
import functools
import getpass
import http.client
import importlib.util
import ipaddress
import itertools
import json
import locale
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from xml.etree import ElementTree
import zipfile

# Zugang ab Werk. Die Steuerung kennt zwei Benutzer, `USER` und `Service`; der
# Name wird geprüft, der Umfang hängt aber nicht daran – über die Schnittstelle
# liefern beide dieselben Datenpunkte samt Fachparametern. `--user` bleibt
# trotzdem wählbar, weil das nur an einer Baureihe gemessen ist.
USERNAME = "USER"
TIMEOUT = 30  # große Menü-Ebenen brauchen deutlich länger als eine Einzelabfrage
# An der Anlage gemessen: derselbe Menü-Abzug mit 3 und mit 6 Worker braucht
# gleich lang (174,6 s gegen 179,4 s bei 690 Datenpunkten), ohne Abbrüche. Die
# Steuerung serialisiert; zusätzliche Threads warten nur woanders. Mehr als 3
# lohnt nicht.
DEFAULT_WORKERS = 3
RETRIES = 2  # Wiederholungen bei Zeitüberschreitung/Verbindungsabbruch
RETRY_PAUSE = 1.5
# Ein ausgelasteter InfoWIN Plus bricht Abrufe mit 502/504 ab; die Pause wächst je Versuch.
GATEWAY_RETRIES = 3
# Wie `GATEWAY_FEHLER` der Integration; 500 und 501 sind Auskünfte, keine Überlastung.
GATEWAY_FEHLER = frozenset({502, 503, 504})
# Stumme Anfragen in Folge, nach denen die Struktur zur Kontrolle gefragt wird. Einzelne
# Adressen und ganze Dienste bleiben auch an einer gesunden Steuerung ohne Antwort.
STUMM_GRENZE = 3
STUMM_PAUSE = 20  # vor der zweiten Kontrollfrage, als Vielfaches von RETRY_PAUSE
PAGE_SIZE = 10  # das Gerät liefert je Menü-Abruf höchstens 10 Datenpunkte
# Adressen, mit denen der Stapelabruf gemessen wird. Genug für einen
# belastbaren Vergleich, wenig genug, dass der Lauf Sekunden dauert.
STAPEL_PROBE = 20
REPO = Path(__file__).resolve().parent.parent
HOSTS_FILE = "hosts.txt"

if hasattr(sys.stdout, "reconfigure"):  # Umlaute auch in der Windows-Konsole
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- Geräte-DB
def _load_device_db():
    """device_db ohne Home-Assistant-Umgebung laden."""
    path = REPO / "custom_components" / "heatnexus" / "device_db.py"
    spec = importlib.util.spec_from_file_location("heatnexus_device_db", path)
    if not spec or not spec.loader:
        return None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception:
        return None
    return module


DEVICE_DB = _load_device_db()


def _load_geraete():
    """Gerätewissen ohne Home Assistant laden: die Zusatzadressen je Funktionstyp."""
    ordner = REPO / "custom_components" / "heatnexus" / "geraete"
    name = "heatnexus_geraete"
    spec = importlib.util.spec_from_file_location(
        name, ordner / "__init__.py", submodule_search_locations=[str(ordner)]
    )
    if not spec or not spec.loader:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        return None
    return module


GERAETE = _load_geraete()


def db_name(gnmn: str) -> str:
    """Datenpunktname aus der Geräte-Datenbank."""
    if DEVICE_DB is None:
        return ""
    try:
        return DEVICE_DB.get_name(gnmn) or ""
    except Exception:
        return ""


# ------------------------------------------------------------------- Client
def _voruebergehend(status: int, rumpf: str) -> bool:
    """Ob eine Fehlerantwort eine Wiederholung lohnt; „does not exist“ ist endgültig."""
    return status in GATEWAY_FEHLER and "does not exist" not in rumpf


def _als_json(text: str):
    """JSON lesen; ein leerer Rumpf oder eine Webseite ist auch eine Antwort."""
    try:
        return json.loads(text)
    except ValueError:
        return {"raw": text}


class Probe:
    """Digest-authentifizierter Lesezugriff auf eine Anlage."""

    def __init__(
        self,
        host: str,
        password: str,
        workers: int = DEFAULT_WORKERS,
        username: str = USERNAME,
    ) -> None:
        """Zugriff auf eine Anlage vorbereiten."""
        self.host = host  # darf "1.2.3.4" oder "1.2.3.4:8080" sein
        self.username = username
        self.base = f"http://{host}"
        self.password = password
        self.workers = workers
        self.requests = 0
        self.errors = 0
        # Gesetzt, wenn die Steuerung nicht mehr antwortet oder der Lauf abgebrochen ist:
        # Danach stellt keine Methode mehr eine Anfrage.
        self.stumm = False
        self._stumm_in_folge = 0
        self._kontrolle = threading.Lock()
        # erkannte Form für das Nachladen weiterer Menü-Seiten:
        # None = noch unbekannt, "keine" = Gerät kann es nicht, sonst (Name, Bauer)
        self.page_strategy = None
        self._local = threading.local()
        self._lock = threading.Lock()

    @property
    def opener(self) -> urllib.request.OpenerDirector:
        """Je Thread ein eigener Opener (urllib ist nicht nebenläufigkeitssicher)."""
        opener = getattr(self._local, "opener", None)
        if opener is None:
            mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            mgr.add_password(None, f"{self.base}/", self.username, self.password)
            # Ohne Proxy, wie die Integration: urllib übernähme sonst den des
            # Systems und schickte die Anfrage über ihn statt direkt zur Steuerung.
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPDigestAuthHandler(mgr),
            )
            self._local.opener = opener
        return opener

    # Dieselbe Wahl wie ``client._decode``, sonst zeigt die Sonde andere Namen als die Integration.
    # Ohne UTF-8 gilt die Deutung mit den meisten Umlauten, bei Gleichstand cp1252.
    ZEICHENSAETZE = ("cp1252", "cp850")
    UMLAUTE = frozenset(map(chr, (0xE4, 0xF6, 0xFC, 0xC4, 0xD6, 0xDC, 0xDF)))  # ä ö ü Ä Ö Ü ß

    @classmethod
    def _decode(cls, raw: bytes) -> str:
        """Antwort dekodieren.

        Die Geräte liefern Texte nicht durchgängig als UTF-8: Von Hand
        vergebene Funktionsnamen kommen im Zeichensatz der Steuerung zurück.
        """
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
        deutungen = []
        for zeichensatz in cls.ZEICHENSAETZE:
            try:
                deutungen.append(raw.decode(zeichensatz))
            except UnicodeDecodeError:
                continue
        # cp850 bildet jedes Byte ab, die Liste ist also nie leer.
        return max(deutungen, key=lambda text: sum(z in cls.UMLAUTE for z in text))

    @classmethod
    def _rumpf(cls, err: urllib.error.HTTPError) -> tuple[str, str | None]:
        """Rumpf einer Fehlerantwort; bleibt er aus, steht der Grund daneben."""
        try:
            return cls._decode(err.read()), None
        except (TimeoutError, OSError, http.client.HTTPException) as fehler:
            return "", f"{type(fehler).__name__}: {fehler}"

    def get(self, url: str):
        """GET mit Zählung und Wiederholung; gibt (json_oder_None, status) zurück."""
        last = ({"error": "unbekannt"}, 0)
        for attempt in range(max(RETRIES, GATEWAY_RETRIES) + 1):
            if self.stumm:
                return {"error": "nicht gefragt, die Steuerung antwortet nicht mehr"}, 0
            with self._lock:
                self.requests += 1
            try:
                with self.opener.open(url, timeout=TIMEOUT) as resp:
                    body, status = self._decode(resp.read()), resp.status
                self._stumm_in_folge = 0
                return _als_json(body), status
            except urllib.error.HTTPError as err:
                self._stumm_in_folge = 0
                body, lesefehler = self._rumpf(err)
                # 401 nach erfolgreicher Anmeldung heißt: Der Digest-Nonce ist
                # verbraucht. `HTTPDigestAuthHandler` versucht es genau einmal
                # neu und gibt dann auf – und weil er seinen Zähler erst bei
                # Erfolg zurücksetzt, antwortet derselbe Opener danach auf
                # *jede* Anfrage mit 401. Sichtbar wurde das bei der Suche nach
                # den statischen Einträgen: die ersten drei Präfixe lieferten
                # saubere 409er, alle folgenden 401 – ein Ergebnis, das wie
                # „gibt es nicht" aussieht und keines ist.
                #
                # Genau ein zweiter Versuch, und ohne Pause: Eine neue Anmeldung
                # braucht keine Bedenkzeit, und scheitert auch die, liegt es
                # wirklich am Passwort. Mit Wartezeit und drei Anläufen wurde
                # aus einer Suche über 36 Adressen ein Lauf, der aussah, als
                # hinge er.
                if err.code == 401 and attempt == 0:
                    self._local.opener = None
                    continue
                if _voruebergehend(err.code, body) and attempt < GATEWAY_RETRIES:
                    time.sleep(RETRY_PAUSE * (attempt + 1))
                    continue
                if lesefehler:
                    return {"error": lesefehler}, err.code
                return _als_json(body), err.code
            except (
                urllib.error.URLError,
                TimeoutError,
                ValueError,
                OSError,
                http.client.HTTPException,
            ) as err:
                last = ({"error": str(err)}, 0)
                if attempt < RETRIES:
                    time.sleep(RETRY_PAUSE)
                    continue
                self._ohne_antwort()
                break
        return last

    def _ohne_antwort(self) -> None:
        """Eine stumme Anfrage zählen; nach mehreren in Folge die Steuerung selbst prüfen."""
        with self._lock:
            self.errors += 1
            self._stumm_in_folge += 1
        with self._kontrolle:
            if self.stumm or self._stumm_in_folge < STUMM_GRENZE:
                return
            for pause in (0, RETRY_PAUSE * STUMM_PAUSE):
                time.sleep(pause)
                if self._antwortet():
                    self._stumm_in_folge = 0
                    return
            self.stumm = True

    def _antwortet(self) -> bool:
        """Ob die Steuerung ihre Struktur ausliefert; auch eine Fehlerantwort zählt."""
        with self._lock:
            self.requests += 1
        try:
            self.opener.open(f"{self.base}/api/1.0/lookup/1", timeout=TIMEOUT).close()
        except urllib.error.HTTPError:
            return True
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            return False
        return True

    def roh(self, url: str) -> tuple[bytes, int, str]:
        """GET ohne Deutung des Rumpfs; gibt (Bytes, Status, Fehlertext) zurück."""
        for anmeldung_neu in (False, True):
            if self.stumm:
                break
            with self._lock:
                self.requests += 1
            try:
                with self.opener.open(url, timeout=TIMEOUT) as resp:
                    inhalt, status = resp.read(), resp.status
                self._stumm_in_folge = 0
                return inhalt, status, ""
            except urllib.error.HTTPError as err:
                self._stumm_in_folge = 0
                # Wie bei `get`: verbrauchter Nonce, einmal neu anmelden.
                if err.code == 401 and not anmeldung_neu:
                    self._local.opener = None
                    continue
                return b"", err.code, ""
            except (urllib.error.URLError, OSError, http.client.HTTPException) as err:
                self._ohne_antwort()
                return b"", 0, str(err)
        return b"", 0, "nicht gefragt"

    def lookup(self, path: str):
        """GET /api/1.0/lookup<path>."""
        return self.get(f"{self.base}/api/1.0/lookup{path}")

    def obj(self, full_oid: str):
        """GET /api/1.0/object?OID=<vollständige OID>."""
        return self.get(f"{self.base}/api/1.0/object?OID={full_oid}")

    def datapoint(self, path: str):
        """GET /api/1.0/datapoint<path>."""
        return self.get(f"{self.base}/api/1.0/datapoint{path}")

    def ressource(self, pfad: str):
        """GET /res/<pfad> als Text; gibt (text_oder_None, status) zurück.

        Die Ressourcendateien der Steuerung sind XML, kein JSON – `get` würde
        sie als unlesbar verwerfen.
        """
        inhalt, status, _ = self.roh(f"{self.base}/res/{pfad}")
        return (self._decode(inhalt) if inhalt else None), status

    def post(self, url: str, rumpf: bytes, typ: str = "text/xml; charset=utf-8"):
        """POST mit derselben Anmeldung; gibt (Text, Status) zurück.

        **Nur für Leseanfragen.** Der Web-Service der Steuerung kennt auch
        `setDp` und `writeDp`; die haben in einer Sonde nichts zu suchen.
        """
        anfrage = urllib.request.Request(url, data=rumpf, method="POST")
        anfrage.add_header("Content-Type", typ)
        with self._lock:
            self.requests += 1
        try:
            with self.opener.open(anfrage, timeout=TIMEOUT) as resp:
                return self._decode(resp.read()), resp.status
        except urllib.error.HTTPError as err:
            if err.code == 401:
                # Wie bei `get`: verbrauchter Nonce, einmal neu anmelden.
                self._local.opener = None
                try:
                    with self.opener.open(anfrage, timeout=TIMEOUT) as resp:
                        return self._decode(resp.read()), resp.status
                except urllib.error.HTTPError as zweiter:
                    text, lesefehler = self._rumpf(zweiter)
                    return lesefehler or text, zweiter.code
                except (
                    urllib.error.URLError,
                    TimeoutError,
                    OSError,
                    http.client.HTTPException,
                ) as zweiter:
                    return str(zweiter), 0
            text, lesefehler = self._rumpf(err)
            return lesefehler or text, err.code
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as err:
            return str(err), 0

    def map(self, func, items):
        """Aufgaben parallel abarbeiten."""
        if self.workers <= 1:
            return [func(i) for i in items]
        with _arbeiter(self.workers) as pool:
            return list(pool.map(func, items))


@contextlib.contextmanager
def _arbeiter(anzahl: int):
    """Threads für einen Schritt; ein Abbruch wartet nicht auf die laufenden Anfragen."""
    pool = ThreadPoolExecutor(max_workers=anzahl)
    try:
        yield pool
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown()


def safe_name(host: str) -> str:
    """Dateinamensicherer Name einer Anlage (Windows erlaubt kein ':')."""
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in host)


def zielordner(angabe: str) -> Path:
    """Zielordner bestimmen – relative Angaben gelten ab dem Repository.

    Sonst landet die Ausgabe dort, wo man gerade steht: Wer die Sonde aus
    ``tools/`` startet, bekam ein zweites ``tools/probe/``, und die Integration
    verglich später gegen einen Ordner, in dem nichts lag. Absolute Pfade
    bleiben unberührt.
    """
    pfad = Path(angabe)
    return pfad if pfad.is_absolute() else REPO / pfad


def reachable(host: str, timeout: float = 2.0) -> bool:
    """Kurzer TCP-Test, ob die Anlage antwortet ('ip' oder 'ip:port')."""
    name, _, port = host.partition(":")
    try:
        with socket.create_connection((name, int(port or 80)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


# ------------------------------------------------------- Seitenweises Lesen
# Ein Menü-Abruf liefert höchstens PAGE_SIZE Datenpunkte. Welche Form das Gerät
# zum Nachladen der übrigen versteht, ist offen – diese Varianten werden
# durchprobiert, die erste funktionierende gilt für die ganze Anlage.
PAGE_STRATEGIES = [
    ("start", lambda base, off: f"{base}?start={off}"),
    ("offset", lambda base, off: f"{base}?offset={off}"),
    ("index", lambda base, off: f"{base}?index={off}"),
    ("from", lambda base, off: f"{base}?from={off}"),
    ("first", lambda base, off: f"{base}?first={off}"),
    ("page", lambda base, off: f"{base}?page={off // PAGE_SIZE}"),
    ("pfad", lambda base, off: f"{base}/{off}"),
    ("start+count", lambda base, off: f"{base}?start={off}&count={PAGE_SIZE}"),
    # Die Form, die die Weboberfläche der Anlage selbst benutzt. Ihr Lesepfad
    # lautet im Quelltext wörtlich
    #     'api/1.0/' + 'lookup' + <OID> + '?count=' + n + '&offset=' + m
    # und die Vorgabewerte der zuständigen Klasse sind `t=0` (count) und
    # `u=0` (offset). Auch die SOAP-Vorlage `ws.getDP.req.xml` trägt
    # `<count>0</count>`. Beides deutet darauf, dass **0 „alle" heißt**.
    #
    # Falls das stimmt, ist es der größte Leistungshebel des Projekts: Heute
    # liefert ein Menü-Abruf zehn Datenpunkte, und beide Anlagen zusammen
    # kommen auf rund 8900 Anfragen je Stunde.
    ("count+offset", lambda base, off: f"{base}?count={PAGE_SIZE}&offset={off}"),
    ("count=0", lambda base, off: f"{base}?count=0&offset={off}"),
    ("count=50", lambda base, off: f"{base}?count=50&offset={off}"),
]


def _eintrag_schluessel(item, praefix: str = "") -> str | None:
    """Was einen Eintrag einer Menü-Ebene unterscheidbar macht.

    An einer NV-Funktion führt ein Eintrag keine `OID`, sondern einen
    `nvIndex` – die Steuerung deutet die Adresse dort um. Ohne Rückfall
    darauf gilt eine solche Ebene als leer: Der Seitenvergleich findet nie
    etwas Neues, und die Zusammenfassung greift auf ein leeres Ergebnis zu.

    Mit `praefix` entsteht daraus die Adresse, unter der der Eintrag im Abzug
    steht; ohne ihn genügt der Index, weil dort nur innerhalb einer Ebene
    verglichen wird.
    """
    if not isinstance(item, dict):
        return None
    if item.get("OID"):
        return item["OID"]
    if item.get("nvIndex") is not None:
        return f"{praefix}/{item['nvIndex']}" if praefix else f"nv/{item['nvIndex']}"
    return None


def _oids_of(items) -> list[str]:
    return [s for i in items if (s := _eintrag_schluessel(i))]


def detect_pagination(probe: Probe, menu_url: str, first_page: list) -> tuple[str, object] | None:
    """Ermitteln, wie sich die zweite Seite einer Menü-Ebene abrufen lässt."""
    known = set(_oids_of(first_page))
    # Zwei Durchgänge: Das Ergebnis gilt für die ganze Anlage, und ein einzelner
    # Fehler der ausgelasteten Steuerung sieht aus wie eine unbekannte Form.
    for name, build in PAGE_STRATEGIES * 2:
        data, status = probe.get(build(menu_url, PAGE_SIZE))
        if status != 200 or not isinstance(data, list) or not data:
            continue
        oids = set(_oids_of(data))
        if oids and not oids & known:
            return name, build
    return None


def fetch_menu_all(
    probe: Probe, menu_url: str, expected: int, strategy
) -> tuple[list, object | None, int]:
    """Eine Menü-Ebene vollständig lesen (soweit das Gerät es zulässt)."""
    # Das Bedienteil ruft ganze Ebenen mit count=-1 ab.
    if expected > PAGE_SIZE:
        alles, status = probe.get(f"{menu_url}?count=-1&offset=0")
        if status == 200 and isinstance(alles, list) and len(alles) > PAGE_SIZE:
            return alles, strategy, status

    data, status = probe.get(menu_url)
    if status != 200 or not isinstance(data, list):
        return [], strategy, status

    items = list(data)
    if len(items) >= expected or len(items) < PAGE_SIZE:
        return items, strategy, status

    if strategy is None:
        strategy = detect_pagination(probe, menu_url, items) or "keine"
    if strategy == "keine":
        return items, strategy, status

    _name, build = strategy
    seen = set(_oids_of(items))
    offset = PAGE_SIZE
    while len(items) < expected and offset < expected + PAGE_SIZE:
        page, pstatus = probe.get(build(menu_url, offset))
        if pstatus != 200 or not isinstance(page, list) or not page:
            break
        fresh = [i for i in page if _eintrag_schluessel(i) not in seen]
        if not fresh:
            break
        items.extend(fresh)
        seen.update(_oids_of(fresh))
        offset += PAGE_SIZE
    return items, strategy, status


# ---------------------------------------------------------------- Abfragen
def struktur_hinweis(status: int, data) -> str:
    """Erklären, warum die Struktur nicht lesbar war."""
    if status in (401, 403):
        return _t("Passwort prüfen – dasselbe wie in der Integration")
    if status == 0:
        return _t("keine Verbindung: {}", (data or {}).get("error", "unbekannt"))
    hinweis = f"HTTP {status}"
    # Die Struktur lehnt eine Steuerung nur mit 401/403 ab. Jede andere
    # 4xx-Antwort stammt von einem anderen Gerät unter derselben Adresse.
    if 400 <= status < 500:
        hinweis += (
            ": Unter dieser Adresse antwortet keine Windhager-Steuerung."
            " Dieselbe IP-Adresse wie in der Integration verwenden"
        )
    if isinstance(data, dict) and "raw" in data:
        seite = data["raw"]
    elif data:
        seite = json.dumps(data, ensure_ascii=False)
    else:
        seite = ""
    titel = re.search(r"<title>(.*?)</title>", seite, re.I | re.S)
    text = titel.group(1) if titel else re.sub(r"<[^>]+>", " ", seite)
    text = " ".join(text.split())[:80]
    return f"{hinweis} (Antwort: {text})" if text else hinweis


# Statische Navigationseinträge der Steuerung. Sie stehen in
# `res/xml/StaticNavAssignment.xml`, das die Anlage ohne Anmeldung ausliefert,
# und sind absichtlich in keiner Menü-Ebene enthalten – der Menü-Abzug findet
# sie deshalb nie:
#
#     <staticentry type="errorlog"    oidextension="2/90/0"/>   Störspeicher
#     <staticentry type="timeprogram" oidextension="4/80/0"/>   Sonderzeitprogramm
#     <staticentry type="parameter"   oidextension="4/42/0"/>   Passwort
#
# Zugeordnet sind sie dort den Funktionstypen 0 und 18 – einer Zählung, die
# **nicht** die des `fctType` aus `/1` ist. Wo sie tatsächlich liegen, lässt
# sich nur durch Ausprobieren feststellen, und genau das macht `suche_statisch`:
# Sie klappert jeden Knoten und jede Funktion ab, auch die sonst übersprungenen
# (`NV's` mit fctType −1, gesperrte) und den Knoten ohne Funktionsangabe.
#
# Die Liste kommt von der Anlage selbst (`statische_navigation`); dieser Satz
# ist nur der Rückfall für eine Fassung, die die Dateien nicht ausliefert.
STATISCHE_NAV = {
    "2/90/0": "Störspeicher (errorlog)",
    "4/80/0": "Sonderzeitprogramm",
    "4/42/0": "Passwort",
}

# Die Ressourcendateien führen dieselbe Adresse in zwei Schreibweisen:
# `oidextension="4/80/0"` in der Zuordnung, `gnmn="04:80"` in der Navigation.
_ADRESSE = re.compile(r"^0*(\d+)[:/]0*(\d+)(?:/\d+)?$")

RESSOURCEN_STATISCH = ("xml/StaticNavAssignment.xml", "xml/StaticNav.xml")


def _entzerrt(text: str) -> str:
    """Doppelt kodierte Umlaute zurückholen („StÃ¶rspeicher" -> „Störspeicher").

    Die Dateien geben UTF-8 an, enthalten aber UTF-8-Bytes eines bereits
    dekodierten Textes. Lässt sich der Text nicht zurückrechnen, bleibt er wie
    er ist – ein Anzeigename ist keinen Abbruch wert.
    """
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def statische_navigation(probe: Probe) -> dict:
    """Die statischen Positionen von der Anlage lesen statt sie zu raten.

    Liefert `{"<gruppe>/<member>/0": "<Beschreibung>"}`. Der Name kommt aus dem
    deutschen Text der Navigationsdatei, sonst aus dem Elementnamen der
    Zuordnung (`errorlog`, `timeprogram`, `parameter`). Antwortet die Anlage
    auf keine der Dateien, bleibt es beim eingebauten Rückfall.
    """
    gefunden: dict[str, str] = {}
    for pfad in RESSOURCEN_STATISCH:
        text, status = probe.ressource(pfad)
        if status != 200 or not text:
            print(f"    {pfad}: HTTP {status}")
            continue
        try:
            wurzel = ElementTree.fromstring(text)
        except ElementTree.ParseError as fehler:
            print(f"    {pfad}: nicht lesbar ({fehler})")
            continue
        neu = 0
        for element in wurzel.iter():
            for schluessel in ("oidextension", "gnmn"):
                treffer = _ADRESSE.match(element.get(schluessel, ""))
                if treffer is None:
                    continue
                adresse = f"{treffer.group(1)}/{treffer.group(2)}/0"
                benannt = element.find("text/de")
                name = _entzerrt((benannt.text or "").strip()) if benannt is not None else ""
                # Der eigene Text gewinnt: Der Elementname sagt nur die Art.
                if name or adresse not in gefunden:
                    gefunden[adresse] = name or element.get("type") or element.tag
                    neu += 1
        print(f"    {pfad}: {neu} Positionen")
    if not gefunden:
        print("    keine Ressourcendatei lesbar – eingebauter Rückfall")
        return dict(STATISCHE_NAV)
    return gefunden


# ------------------------------------------------------------- Störspeicher
# **Nicht geraten, sondern aus der Weboberfläche der Anlage abgelesen.**
#
# Deren Quelltext liegt unter `/infowintouch/<STRONGNAME>.cache.html` und ist
# ohne Anmeldung ladbar. Darin:
#
#     function zq(a,b){ … this.f = '/'+c[1]+'/'+c[2]+'/'+c[3]+'/2/96/0'; … }
#     BU(196,1,{},zq)      und  uM = V6(snb,'StaticNavActionErrorLog',196)
#
# `zq` ist der Störspeicher; seine Adresse ist `2/96`. (`2/90` aus
# `StaticNav.xml` ist nur der Schlüssel des Menüeintrags und antwortet überall
# mit `409 – invalid Identifier`.)
#
# `zq` baut vier Leser, einen je Kesselfamilie – und alle vier sind gleich
# aufgebaut:
#
#     function Pf(a,b){ … c = h8(a,0,a.length-1);          // OID ohne letzte Stelle
#                       for(d=0;d<10;d++){ … new Sf(c+d) } }
#
# Der **letzte OID-Abschnitt ist der Index**, und es sind genau zehn Einträge:
# `/1/<node>/<fct>/2/96/0` bis `…/9`.
#
# Gelesen werden sie über denselben Endpunkt wie alles andere. Der Lesepfad der
# Oberfläche lautet im Klartext:
#
#     'api/1.0/' + 'lookup' + <OID> + '?count=' + n + '&offset=' + m
#
# Also `lookup`, nicht `object` – deshalb ging die Suche über den
# object-Endpunkt ins Leere.
STOERSPEICHER_GNMN = "2/96"
STOERSPEICHER_EINTRAEGE = 10
# Das InfoWIN Touch ab 2.x beantwortet Einzeladressen über `lookup` mit 404; seine
# Meldungen führt dieser Dienst, den die Endpunktsuche liest.
STOERSPEICHER_TOUCH = "/InfoWinFehlerlog/api/1.0/fehlerlog"


def _stoerspeicher_einer_funktion(probe: Probe, praefix: str, name) -> list[dict]:
    """Die Einträge einer Funktion lesen; ein 404 oder 409 am ersten beendet sie."""
    eintraege = []
    for index in range(STOERSPEICHER_EINTRAEGE):
        oid = f"{praefix}/{STOERSPEICHER_GNMN}/{index}"
        data, status = probe.lookup(oid)
        eintraege.append({"oid": oid, "funktion": name, "status": status, "data": data})
        grund = str(data.get("reason") or "") if isinstance(data, dict) else ""
        print(f"    {oid:24} HTTP {status:>3}  {grund[:60]}", flush=True)
        if status == 200:
            print(f"    TREFFER  {oid}  {json.dumps(data, ensure_ascii=False)[:200]}")
        elif status in (404, 409) and index == 0:
            # Diese Funktion führt keinen Störspeicher; die übrigen neun
            # Anfragen fänden nichts und verlängerten nur den Lauf.
            break
    return eintraege


def suche_stoerspeicher(probe: Probe, structure: list) -> dict:
    """Den Störspeicher lesen, so wie die Oberfläche der Anlage es tut."""
    ergebnisse = []
    for node in structure:
        for fct in node.get("functions", []):
            if fct.get("fctType", -1) < 0:
                continue
            praefix = f"/1/{node.get('nodeId')}/{fct.get('fctId')}"
            eintraege = _stoerspeicher_einer_funktion(probe, praefix, fct.get("name"))
            ergebnisse += eintraege
            if eintraege[0]["status"] == 404:
                grund = f"lookup kennt keine Einzeladressen (InfoWIN Touch): {STOERSPEICHER_TOUCH}"
                print(f"    {grund} – Suche übersprungen")
                return {"treffer": [], "alle": ergebnisse, "uebersprungen": grund}
    treffer = [e for e in ergebnisse if e["status"] == 200]
    if not treffer:
        print("    kein Störspeicher lesbar")
    return {"treffer": treffer, "alle": ergebnisse}


# Endpunkte unter `/api/1.0/`. Die Steuerung verrät selbst, welche es gibt:
# Auf einen unbekannten Namen antwortet sie
#
#     503  {"reason": "endpoint <name> does not exist."}
#
# Damit lässt sich die Liste **aufzählen** statt raten. Die Namen unten stehen
# als Zeichenketten im Quelltext der Weboberfläche; ergänzt sind ein paar
# naheliegende für den Störspeicher.
ENDPUNKT_KANDIDATEN = (
    # belegt aus dem Quelltext
    "lookup",
    "datapoint",
    "object",
    "monitoring",
    "config/Alarm",
    "config/DynIP",
    "config/network",
    "scan/nodes/status",
    "settings/systemtime/interval",
    "systemtime/timezone",
    "systemtime/ntpserver",
    "user",
    "user/group",
    # Aufzeichnung – laut Quelltext unter `dprecorder/api/1.0/`
    #
    # Die vollständige Liste steht im Quelltext des Herstellerportals: Es
    # spricht dieselbe Steuerung über einen Weiterleiter an, und die Pfade
    # bilden die lokalen Dienste ab (`/remote/<dienst>/<pfad>` entspricht
    # `/<Dienst>/api/1.0/<pfad>`; belegt an `wsadmin/systemtime/interval` und
    # `dprecorder/settings`, die lokal beide antworten).
    #
    #     /remote/dprecorder/settings   /remote/dprecorder/datalogs
    #     /remote/dprecorder/datalogs/<id>   /remote/dprecorder/interval
    #     /remote/dprecorder/start      /remote/dprecorder/stop
    #     /remote/info/deviceinfo
    #
    # Nur die lesenden Pfade stehen hier. `start`, `stop` und `interval`
    # schreiben in die Gerätekonfiguration und gehören nicht in einen Suchlauf.
    "recorder/oids",
    "recorder/settings",
    "recorder/datalogs",
    "recorder/datalogs/0",
    "deviceinfo",
    "info/deviceinfo",
    # Vermutungen zum Störspeicher
    "errorlog",
    "error",
    "errors",
    "alarm",
    "alarms",
    "message",
    "messages",
    "log",
    "history",
    # Aus `domfie/windhager-rest-api-documentation` – eine fremde
    # Dokumentation des RC7030-Webservers. Sie nennt Dienste, auf die von
    # allein niemand kommt, allen voran **InfoWinFehlerlog**. Ungeprüft, aber
    # aus einer Quelle und nicht geraten.
    "InfoWinFehlerlog",
    "InfoWinHeartbeat",
    "datapoints",
    "nodes",
    "notification",
    "vpn",
    "dynip",
    "scan",
    "led",
    "update",
    # Neuere Steuerungen ordnen Knoten Zonen und einem gewählten Kessel zu;
    # beide Listen sagen, unter welcher Zone ein Knoten zu lesen ist.
    "Zones",
    "kesselwahl",
    "scan/status",
    # Pfade, die die Integration selbst abfragt, und Funde aus der Firmware.
    # `windyndata` nur ohne Adresse: Mit Adresse löst die App eine Zündung aus.
    "info/LONApp",
    "systemtime",
    "fehlerlog",
    "heartbeat",
    "windyndata",
    "gui/version",
    "buildinfo",
    "version",
)

# Basispfade, unter denen die Kandidaten gesucht werden.
ENDPUNKT_BASEN = (
    "/api/1.0/",
    "/dprecorder/api/1.0/",
    "/WsAdmin/api/1.0/",
    # Ebenfalls aus der fremden Dokumentation: Der Webserver trägt mehrere
    # Dienste nebeneinander. Unangemeldet antworten alle mit 401 – das sagt
    # nichts; erst der angemeldete Lauf unterscheidet.
    "/RestApiRC7030/api/1.0/",
    "/WsFUP7030/api/1.0/",
    "/DcmRC7030/api/1.0/",
    "/InfoWinFehlerlog/api/1.0/",
    "/InfoWinHeartbeat/api/1.0/",
    # Das Portal spricht `info/deviceinfo` als eigenen Dienst an; welcher Mount
    # das lokal ist, steht nicht fest.
    "/info/api/1.0/",
)

# Wie oft ein 401 mit frischer Anmeldung wiederholt wird, bevor der Kandidat
# als „unklar" gilt. Drei reichen: Die Steuerung verwirft ihren Nonce sporadisch,
# nicht dauerhaft.
ENDPUNKT_ANLAEUFE = 3
# Ohne Antwort in Folge, ab der ein Dienst als nicht vorhanden gilt. Jeder Versuch
# kostet mit Wiederholungen einige Sekunden; am InfoWIN Touch fehlen ganze Dienste.
ENDPUNKT_STUMM_GRENZE = 2


# ------------------------------------------------------- LON-Netzwerkvariablen
# **Was hier gemessen wird und warum.**
#
# Jeder Knoten führt neben seinen Funktionen eine `NV's` (fctType −1): die
# LON-Netzwerkschnittstelle des Bausteins, also seine Ein- und Ausgänge zur
# Verständigung mit den anderen Modulen. Am geprüften PuroWIN sind das 172
# Einträge über vier Knoten.
#
# Drei Dinge sind daran geklärt:
#
# 1. Die Menü-Liste ist ein **Katalog**: Sie nennt `nvIndex`, `nvName` und den
#    LON-Datentyp `snvtName`, der Wert steht durchgängig auf `"-"`. Ein leerer
#    Wert im Katalog heißt deshalb nicht, dass der Eintrag keine Daten führt.
# 2. Einzeln gelesen liefert `/1/<node>/32/<gruppe>/<nvIndex>/0` einen Wert –
#    und die **Gruppe wird ignoriert**: `…/0/3/0` und `…/4/3/0` geben dasselbe.
#    Daneben ist die kürzere Form ohne abschließendes `/0`, dafür mit
#    `?count=&offset=`, belegt. Welche eine Steuerung beantwortet, hängt an
#    ihrer Generation – der Lauf probiert beide und behält die, die trägt.
# 3. Die Werte sind **rohe LON-Nutzlasten**, keine Zahlen: `"0 0"`,
#    sechsundzwanzig Nullen, `"2026 8 5 10 19 10"`.
#
# Offen ist die Frage, die über das ganze Vorhaben entscheidet: **Wie viele der
# Einträge führen überhaupt Daten?** Ein Gutteil ist auf einer konkreten Anlage
# nicht verdrahtet und meldet die Ungültig-Marke seines Datentyps – 65535 bei
# `SNVT_count`, −1 bei `SNVT_hvac_mode`, 163.835 bei `SNVT_lev_percent`.
#
# Deshalb liest der Lauf `nv` einmalig jeden Eintrag und zählt aus. Das kostet
# rund 172 Anfragen und anderthalb Minuten – einmal, nicht im Betrieb.
NV_GRUPPEN = (0,)

# Der fctType, unter dem eine Steuerung ihren LON-Adressraum führt. Er ist kein
# Gerätetyp: Wo er steht, sind `gn/mn` Gruppe und nvIndex, nicht Datenpunkt.
FCT_TYPE_NV = -1

# Die belegten Adressformen für den Einzelabruf einer Netzwerkvariablen, in der
# Reihenfolge, in der sie probiert werden.
NV_ADRESSFORMEN = (
    "{prefix}/{gruppe}/{index}/0",
    "{prefix}/{gruppe}/{index}?count=10&offset=0",
)

# Wieviele Indizes ein Blindlauf abklopft, wenn die Funktion keinen Katalog
# liefert. Die vier bekannten Funktionen führen 16 bis 68 Einträge; 80 deckt
# das mit Rand ab und bleibt eine Anfragezahl, die eine Anlage wegsteckt.
NV_BLIND_MAX = 80

# Wieviele davon zuerst geprüft werden. Antwortet keine, hat die Funktion
# keine Netzwerkvariablen und die restlichen Versuche kosten nur Zeit.
NV_BLIND_PROBE = 5

# Werte, die „nicht verdrahtet" heißen, nicht „gemessen". Sie stehen so in der
# LON-Norm: Jeder SNVT hat eine Marke am Rand seines Wertebereichs.
NV_UNGUELTIG = {
    "SNVT_count": {"65535"},
    "SNVT_hvac_mode": {"-1"},
    "SNVT_lev_percent": {"163.835", "-163.84"},
    "SNVT_temp_p": {"327.67", "-327.68"},
    "SNVT_lev_cont": {"163.835", "-163.84"},
    "SNVT_time_sec": {"6553.5"},
    "SNVT_time_min": {"65535"},
}

# Datentypen, die mehrere Felder in einer Zeichenkette tragen. Aus ihnen wird
# ohne eigene Zerlegung kein Sensor.
NV_STRUKTUREN = {
    "SNVT_obj_request",
    "SNVT_obj_status",
    "SNVT_state",
    "SNVT_switch",
    "SNVT_time_stamp",
}


def nv_bewerten(snvt: str | None, wert: str | None) -> str:
    """Einordnen, was ein gelesener NV-Wert taugt."""
    if wert in (None, "", "-", "-.-"):
        return "leer"
    text = str(wert).strip()
    if snvt in NV_STRUKTUREN:
        return "struktur"
    if snvt is None:
        return "ohne Typ"
    if text in NV_UNGUELTIG.get(snvt, ()):
        return "ungueltig"
    try:
        float(text)
    except ValueError:
        return "kein Zahlwert"
    return "brauchbar"


def _nv_lesen(probe: Probe, prefix: str, index, form: str):
    """Eine Netzwerkvariable in der angegebenen Adressform lesen."""
    pfad = form.format(prefix=prefix, gruppe=NV_GRUPPEN[0], index=index)
    data, status = probe.lookup(pfad)
    # Die kurze Form antwortet je nach Firmware mit einem einelementigen Array
    # statt mit dem Objekt.
    if isinstance(data, list):
        data = data[0] if data else None
    wert = data.get("value") if isinstance(data, dict) else None
    return pfad, status, wert


def _nv_form_bestimmen(probe: Probe, prefix: str, index) -> str:
    """Die Adressform ermitteln, die diese Funktion beantwortet.

    Einmal je Funktion, an einem einzigen Eintrag. Antwortet keine Form mit
    einem Wert, bleibt es bei der ersten – dann steht in der Datei ein
    ehrliches „leer" statt einer stillen Umschaltung.
    """
    for form in NV_ADRESSFORMEN:
        _, status, wert = _nv_lesen(probe, prefix, index, form)
        if status == 200 and wert not in (None, "", "-"):
            return form
    return NV_ADRESSFORMEN[0]


def suche_nv_werte(probe: Probe, menus: dict) -> dict:
    """Jeden LON-Eintrag lesen und einordnen.

    **Ohne Stichprobe.** Eine Stichprobe je Datentyp war richtig, solange die
    Adressform unklar war – sie ist geklärt. Ein Schalter dafür wäre nur noch
    eine Fehlerquelle: Wird er im geführten Modus nicht durchgereicht, steht
    hinterher eine Stichprobe in der Datei, obwohl der Vollabzug gemeint war.
    """
    ziele = [
        (fct, eintrag)
        for fct in menus["functions"]
        if fct.get("fct_type", 0) == -1
        for eintrag in fct["datapoints"].values()
    ]

    # Blindlauf für Funktionen ohne Katalog.
    #
    # Knoten 90 (MB6611 LOP, die Bedieneinheit) meldet in `structure` sehr wohl
    # eine Funktion `NV's`, aber ihre Menüwurzel antwortet mit HTTP 500. Ohne
    # Katalog fällt sie aus der Liste oben heraus, und im Ergebnis sieht es aus,
    # als hätte der Knoten keine Netzwerkvariablen – dabei wurde er nie
    # gefragt. Ein fehlgeschlagener Lesevorgang ist kein Befund.
    for fct in menus["functions"]:
        if fct.get("fct_type", 0) != -1 or fct.get("datapoints"):
            continue
        print(f"    {fct['prefix']} ohne Katalog – Blindlauf über {NV_BLIND_MAX} Indizes")
        ziele.extend((fct, {"nvIndex": i, "_blind": True}) for i in range(NV_BLIND_MAX))

    print(f"    {len(ziele)} Einträge werden gelesen")

    # Die Adressform je Funktion zuerst, seriell: Sie ist die Voraussetzung
    # für alles Weitere und kostet zwei Anfragen.
    formen: dict[str, str] = {}
    for fct, eintrag in ziele:
        prefix = fct["prefix"]
        if prefix not in formen and eintrag.get("nvIndex") is not None:
            formen[prefix] = _nv_form_bestimmen(probe, prefix, eintrag["nvIndex"])
            print(f"    {prefix} Adressform: {formen[prefix]}")

    # **Ein Wert, eine Anfrage.** Die Menü-Ebene liefert für Netzwerkvariablen
    # Namen und Typ, aber keinen Wert (`"value": "-"`); anders als bei
    # Datenpunkten hilft der Sammelabruf hier nicht. An der eigenen Anlage
    # sind das 252 Anfragen – seriell über eine halbe Stunde, in der niemand
    # weiß, ob der Lauf noch lebt. Nebenläufig mit derselben Zahl Arbeiter wie
    # der Menü-Abruf ist es ein Drittel davon; mehr bringt an dieser Steuerung
    # nichts (gemessen 12.08.: drei gegen sechs Arbeiter, 2,7 % Unterschied).
    def lesen(auftrag):
        fct, eintrag = auftrag
        index = eintrag.get("nvIndex")
        prefix = fct["prefix"]
        oid, status, wert = _nv_lesen(probe, prefix, index, formen[prefix])
        return {
            "oid": oid,
            "funktion": prefix,
            "nvIndex": index,
            "nvName": eintrag.get("nvName"),
            "snvtName": eintrag.get("snvtName"),
            "unit": eintrag.get("unit"),
            "status": status,
            "value": wert,
            "urteil": nv_bewerten(eintrag.get("snvtName"), wert) if status == 200 else "Fehler",
        }

    # **Blindlauf abbrechen, wenn nichts antwortet.** Knoten 90 der eigenen
    # Anlage – das Bedienteil – beantwortet keine einzige NV-Adresse: 80
    # Versuche, 80 Fehler, neun Minuten von 34. Wer auf die ersten fünf nicht
    # antwortet, antwortet auf keine.
    blind_je_funktion: dict[str, list] = {}
    for fct, eintrag in ziele:
        if eintrag.get("_blind"):
            blind_je_funktion.setdefault(fct["prefix"], []).append(eintrag)
    stumm = set()
    for prefix, eintraege in blind_je_funktion.items():
        proben = eintraege[:NV_BLIND_PROBE]
        if all(_nv_lesen(probe, prefix, e["nvIndex"], formen[prefix])[1] != 200 for e in proben):
            stumm.add(prefix)
            print(f"    {prefix} antwortet auf keine Netzwerkvariable – Blindlauf abgebrochen")
    if stumm:
        ziele = [z for z in ziele if not (z[1].get("_blind") and z[0]["prefix"] in stumm)]

    auftraege = [z for z in ziele if z[1].get("nvIndex") is not None and z[0]["prefix"] in formen]
    versuche = []
    with _arbeiter(probe.workers) as pool:
        for nummer, ergebnis in enumerate(pool.map(lesen, auftraege), start=1):
            versuche.append(ergebnis)
            if nummer % 20 == 0 or nummer == len(auftraege):
                print(f"      {nummer}/{len(auftraege)} …", flush=True)

    zaehler: dict[str, int] = {}
    for v in versuche:
        zaehler[v["urteil"]] = zaehler.get(v["urteil"], 0) + 1
    print("\n    Einordnung:")
    for urteil, anzahl in sorted(zaehler.items(), key=lambda x: -x[1]):
        print(f"      {urteil:14} {anzahl:>4}")
    brauchbar = [v for v in versuche if v["urteil"] == "brauchbar"]
    print(f"\n    Als Sensor verwendbar: {len(brauchbar)} von {len(versuche)}")
    if brauchbar:
        print("    Beispiele:")
        for v in brauchbar[:12]:
            print(f"      {str(v['nvName'])[:26]:28} {v['unit'] or ''!s:8} {v['value']}")
    return {
        "brauchbar": brauchbar,
        "zaehler": zaehler,
        "adressformen": formen,
        "alle": versuche,
    }


# Toleranz beim Zuordnen eines LON-Werts zu einem Datenpunkt derselben Anlage.
VERGLEICH_TOLERANZ = 0.05


def vergleich_lon_oid(menus: dict, nv: dict) -> dict:
    """LON-Werte gegen die OID-Datenpunkte derselben Anlage stellen.

    Die Frage ist nicht das Tempo – ein Menü-Fenster liefert zehn Werte je
    Anfrage, eine Netzwerkvariable einen. Die Frage ist, ob LON etwas liefert,
    das es als OID nicht gibt.

    Zugeordnet wird über Einheit und Wert am selben Knoten, mit Toleranz. Das
    ist eine **Heuristik**: Zwei Fühler mit gleichem Messwert sind nicht zu
    unterscheiden. Sie taugt für die Frage „hat dieser LON-Wert überhaupt eine
    Entsprechung", nicht für „welche".

    Beide Seiten müssen aus **demselben Lauf** stammen. Ein Messwert, der sich
    zwischen Menü-Abzug und LON-Abruf bewegt hat – eine Außentemperatur etwa –
    findet sonst keine Entsprechung mehr und steht fälschlich in `ohne_oid`.
    """

    def _zahl(wert) -> float | None:
        try:
            return float(str(wert).replace(",", "."))
        except (TypeError, ValueError):
            return None

    je_knoten: dict[str, list[tuple[str, float]]] = {}
    for fct in menus["functions"]:
        if fct.get("fct_type", 0) == -1:
            continue
        teile = fct["prefix"].strip("/").split("/")
        knoten = teile[1] if len(teile) > 1 else ""
        for eintrag in (fct.get("datapoints") or {}).values():
            wert = _zahl(eintrag.get("value"))
            if wert is not None:
                je_knoten.setdefault(knoten, []).append((eintrag.get("unit") or "", wert))

    ohne, mit = [], []
    for eintrag in nv.get("brauchbar", []):
        wert = _zahl(eintrag.get("value"))
        if wert is None:
            continue
        teile = str(eintrag.get("funktion", "")).strip("/").split("/")
        kandidaten = je_knoten.get(teile[1] if len(teile) > 1 else "", [])
        einheit = eintrag.get("unit") or ""
        treffer = any(e == einheit and abs(w - wert) <= VERGLEICH_TOLERANZ for e, w in kandidaten)
        (mit if treffer else ohne).append(
            {
                "nvName": eintrag.get("nvName"),
                "snvtName": eintrag.get("snvtName"),
                "unit": einheit,
                "value": eintrag.get("value"),
                "oid": eintrag.get("oid"),
            }
        )

    return {
        "mit_oid": mit,
        "ohne_oid": ohne,
        "hinweis": (
            "Zuordnung über Einheit und Wert am selben Knoten, Toleranz "
            f"{VERGLEICH_TOLERANZ}. Gleiche Messwerte sind nicht unterscheidbar – "
            "die Liste beantwortet 'hat eine Entsprechung', nicht 'welche'."
        ),
    }


# Wieviel vom Antwortkörper eines gefundenen Endpunkts abgelegt wird.
ENDPUNKT_INHALT_MAX = 4000


def _gekuerzt(data, grenze: int = ENDPUNKT_INHALT_MAX):
    """Antwortkörper für die Ablage kürzen.

    Ein `200` ohne seinen Inhalt ist eine halbe Auskunft. Der erste Lauf hielt
    nur den Status fest, und danach stand in der Datei, dass `config/Alarm`,
    `datapoints` und `nodes` mit 200 antworten – aber nicht, *womit*. Genau
    dort hätte die Meldungsliste stehen können.
    """
    if data is None:
        return None
    text = json.dumps(data, ensure_ascii=False)
    if len(text) <= grenze:
        return data
    anfang: object = text[:grenze]
    if isinstance(data, list):
        # Ganze Einträge statt Text: Nur so findet das Schwärzen die Kennungen darin.
        laengen = itertools.accumulate(len(json.dumps(e, ensure_ascii=False)) + 2 for e in data)
        anfang = [e for e, bis in zip(data, laengen, strict=True) if bis <= grenze]
    return {"gekuerzt": True, "laenge": len(text), "anfang": anfang}


def abzugsname(out_dir: Path, stem: str, abzug: dict) -> Path:
    """Der Dateiname sagt, ob der Lauf etwas gelesen hat.

    Ohne den Zusatz sieht eine Fehlerantwort wie ein Abzug aus und wird als
    solcher weitergereicht.
    """
    if "anzahl" not in abzug:
        return out_dir / f"{stem}_vollabzug-fehlgeschlagen.json"
    return out_dir / f"{stem}_vollabzug.json"


def hole_vollabzug(probe: Probe) -> dict:
    """`/api/1.0/datapoints` ganz lesen und ausmessen.

    Der Endpunkt stand seit dem ersten Endpunktlauf als „vorhanden, HTTP 200"
    in der Liste, ohne dass jemand hineingesehen hätte. Er liefert **alle**
    Datenpunkte samt Wert, Typ, Einheit, Schreibschutz und Zeitstempel in
    *einer* Antwort – die Integration holt heute jeden einzeln.

    Die Frage, die dieser Lauf beantwortet: Deckt der Abzug alle Knoten ab
    oder nur einen? Davon hängt ab, ob er den Abfragepfad ersetzen kann.
    """
    data, status = probe.get(f"{probe.base}/api/1.0/datapoints")
    if status != 200 or not isinstance(data, list):
        print(f"    Vollabzug nicht lesbar: HTTP {status}")
        if status == 404:
            print("    Diese Steuerung kennt den Endpunkt nicht. Das ist kein Bedienfehler;")
            print("    lies stattdessen `structure` und `menus` – oder gleich `all`.")
        return {"status": status, "data": data}

    je_praefix: dict[str, int] = {}
    ohne_wert = 0
    zeitstempel: set[str] = set()
    for eintrag in data:
        teile = str(eintrag.get("OID", "")).split("/")
        praefix = "/".join(teile[:4]) if len(teile) >= 4 else "?"
        je_praefix[praefix] = je_praefix.get(praefix, 0) + 1
        if eintrag.get("value") in (None, ""):
            ohne_wert += 1
        if eintrag.get("timestamp"):
            zeitstempel.add(str(eintrag["timestamp"]))

    print(f"    {len(data)} Datenpunkte in einer Anfrage")
    for praefix, anzahl in sorted(je_praefix.items()):
        print(f"      {praefix:<14} {anzahl:>4}")
    print(f"    ohne Wert: {ohne_wert}, verschiedene Zeitstempel: {len(zeitstempel)}")
    return {
        "status": status,
        "anzahl": len(data),
        "je_praefix": je_praefix,
        "ohne_wert": ohne_wert,
        "zeitstempel": sorted(zeitstempel)[:20],
        "data": data,
    }


def miss_stapelabruf(probe: Probe, oids: list[str]) -> dict:
    """Prüfen, ob `/api/1.0/datapoints?OID=…` mehrere Adressen auf einmal liest.

    Die Herstellerbeschreibung führt den Parameter als Liste im CSV-Format und
    sagt zum Aufruf ohne Parameter: er gibt zurück, was gerade im
    Datenzwischenspeicher liegt. Das erklärt dessen feste Obergrenze und macht
    ihn zu etwas anderem als einem Sammelabruf.

    Gemessen wird beides gegeneinander: dieselben Adressen einzeln über
    ``lookup``, dann in einem Zug. Verglichen werden Anzahl, Werte und Dauer –
    ein Stapel, der schneller ist, aber andere Werte liefert, taugt nichts.
    """
    einzeln: dict[str, str | None] = {}
    begonnen = time.monotonic()
    for oid in oids:
        data, status = probe.lookup(oid)
        einzeln[oid] = data.get("value") if status == 200 and isinstance(data, dict) else None
    dauer_einzeln = time.monotonic() - begonnen

    begonnen = time.monotonic()
    data, status = probe.get(f"{probe.base}/api/1.0/datapoints?OID={','.join(oids)}")
    dauer_stapel = time.monotonic() - begonnen

    gestapelt: dict[str, str | None] = {}
    if status == 200 and isinstance(data, list):
        for eintrag in data:
            if isinstance(eintrag, dict) and eintrag.get("OID"):
                gestapelt[str(eintrag["OID"])] = eintrag.get("value")

    abweichend = sorted(o for o in oids if str(einzeln.get(o)) != str(gestapelt.get(o)))
    print(f"    einzeln:  {len(oids)} Anfragen, {dauer_einzeln:.2f} s")
    print(
        f"    Stapel:   1 Anfrage, HTTP {status}, {len(gestapelt)} Adressen, {dauer_stapel:.2f} s"
    )
    if abweichend:
        print(f"    abweichende Werte: {len(abweichend)} von {len(oids)}")
    return {
        "status": status,
        "angefragt": len(oids),
        "geliefert": len(gestapelt),
        "sekunden_einzeln": round(dauer_einzeln, 3),
        "sekunden_stapel": round(dauer_stapel, 3),
        "abweichend": abweichend,
        "einzeln": einzeln,
        "stapel": gestapelt,
    }


def suche_endpunkte(probe: Probe) -> dict:
    """Aufzählen, welche Endpunkte die Steuerung kennt.

    Rein lesend: Jeder Kandidat wird mit GET angefragt. Es gibt **drei**
    Ausgänge, nicht zwei:

    ``503 endpoint <name> does not exist``
        Die Anlage kennt den Namen nicht. Verlässlich.
    ``401``
        Nichts gelernt. Der Digest-Nonce der Steuerung ist verbraucht, und das
        hat mit dem Endpunkt nichts zu tun. Solche Antworten als „vorhanden"
        zu zählen war der Fehler des ersten Laufs: `errorlog`, `message` und
        `alarm` standen als Fund in der Liste, obwohl niemand sie je gesehen
        hatte.
    alles andere
        Der Endpunkt existiert – auch ein `400` wegen fehlendem Parameter oder
        ein `500 Wrong formatted OID` ist eine Auskunft und damit ein Beleg.

    Bei ``401`` wird bis zu ``ENDPUNKT_ANLAEUFE``-mal mit frischer Anmeldung
    nachgefasst; bleibt es dabei, gilt der Kandidat als **unklar** und nicht
    als Fund. Status 0 heißt **keine Antwort**: kein Fund. Bleiben
    ``ENDPUNKT_STUMM_GRENZE`` Kandidaten eines Dienstes in Folge ohne Antwort,
    fehlt der Dienst, und seine übrigen Kandidaten werden nicht mehr gefragt.
    """
    ergebnisse = []
    for basis in ENDPUNKT_BASEN:
        stumm_in_folge = 0
        for name in ENDPUNKT_KANDIDATEN:
            if stumm_in_folge >= ENDPUNKT_STUMM_GRENZE:
                ergebnisse.append(_endpunkt_eintrag(f"{basis}{name}", None, 0, gefragt=False))
                continue
            data, status = _endpunkt_fragen(probe, f"{basis}{name}")
            stumm_in_folge = stumm_in_folge + 1 if status == 0 else 0
            ergebnisse.append(_endpunkt_eintrag(f"{basis}{name}", data, status))
            _endpunkt_melden(ergebnisse[-1], data)
            if stumm_in_folge == ENDPUNKT_STUMM_GRENZE:
                print(f"    {basis} antwortet nicht – übrige Namen dort übersprungen", flush=True)
    gefunden = [e for e in ergebnisse if e["vorhanden"]]
    offen = [e for e in ergebnisse if e["unklar"]]
    stumm = [e["pfad"] for e in ergebnisse if e["ohne_antwort"]]
    print(
        f"    {len(gefunden)} vorhanden, {len(offen)} unklar, {len(stumm)} ohne Antwort, "
        f"{len(ergebnisse) - len(gefunden) - len(offen) - len(stumm)} kennt sie nicht"
    )
    return {"vorhanden": gefunden, "unklar": offen, "ohne_antwort": stumm, "alle": ergebnisse}


def _endpunkt_fragen(probe: Probe, pfad: str) -> tuple[object, int]:
    """Einen Kandidaten mit GET fragen; ein 401 mit frischer Anmeldung wiederholen."""
    for anlauf in range(ENDPUNKT_ANLAEUFE):
        data, status = probe.get(f"{probe.base}{pfad}")
        if status != 401:
            break
        # Frische Anmeldung erzwingen und noch einmal.
        probe._local.opener = None
        if anlauf + 1 < ENDPUNKT_ANLAEUFE:
            time.sleep(0.4)
    return data, status


def _endpunkt_eintrag(pfad: str, data, status: int, gefragt: bool = True) -> dict:
    """Eine Antwort einordnen: vorhanden, unklar (401), ohne Antwort (0) oder unbekannt."""
    # `get` liefert, was die Anlage schickt – und das ist nicht immer
    # ein Objekt: `lookup` etwa antwortet mit einer **Liste**.
    grund = str(data.get("reason") or "") if isinstance(data, dict) else ""
    fehlt = (status == 503 and "does not exist" in grund) or status == 404
    unklar = status == 401
    stumm = status == 0
    return {
        "pfad": pfad,
        "status": status if gefragt else None,
        "reason": grund[:200] if gefragt else "Dienst antwortet nicht, nicht gefragt",
        "vorhanden": not (fehlt or unklar or stumm),
        "unklar": unklar,
        "ohne_antwort": stumm,
        "inhalt": _gekuerzt(data) if status == 200 else None,
    }


def _endpunkt_melden(eintrag: dict, data) -> None:
    """Fund, unklaren Kandidaten oder fehlende Antwort im Protokoll zeigen."""
    pfad, status, grund = eintrag["pfad"], eintrag["status"], eintrag["reason"]
    if eintrag["vorhanden"]:
        vorschau = json.dumps(data, ensure_ascii=False)[:80] if status == 200 else ""
        print(f"    GIBT ES  {pfad:44} HTTP {status:>3}  {grund[:80]}{vorschau}", flush=True)
    elif eintrag["unklar"]:
        print(f"    unklar   {pfad:44} HTTP 401 (Anmeldung)", flush=True)
    elif eintrag["ohne_antwort"]:
        print(f"    stumm    {pfad:44} keine Antwort", flush=True)


def _ist_nv_antwort(data) -> bool:
    """Ob die Antwort eine LON-Netzwerkvariable statt des gefragten Datenpunkts ist.

    An einer NV-Funktion (`fctType -1`, Präfix `/1/<knoten>/32`) deutet die
    Steuerung die Adresse um: Die Gruppe wird ignoriert, der Member gilt als
    `nvIndex`. `/1/16/32/3/61/0` beantwortet deshalb nicht „Gruppe 3,
    Member 61", sondern liefert die Netzwerkvariable Nummer 61. Ohne diese
    Prüfung zählt jede geprüfte Position an jeder NV-Funktion als Treffer.
    """
    return isinstance(data, dict) and "nvName" in data


def suche_statisch(probe: Probe, structure: list) -> dict:
    """Die statischen Navigationseinträge an allen Knoten und Funktionen suchen."""
    praefixe: list[str] = []
    for node in structure:
        node_id = node.get("nodeId")
        if node_id in MASTER_KNOTEN:
            continue
        praefixe.append(f"/1/{node_id}/0")
        for fct in node.get("functions", []):
            kandidat = f"/1/{node_id}/{fct.get('fctId')}"
            if kandidat not in praefixe:
                praefixe.append(kandidat)

    positionen = statische_navigation(probe)
    ziele = [(f"{p}/{gnmn}", p, gnmn) for p in praefixe for gnmn in positionen]
    print(
        f"    {len(ziele)} Kombinationen aus {len(praefixe)} Präfixen und "
        f"{len(positionen)} Positionen werden geprüft"
    )

    def read(ziel):
        oid, praefix, gnmn = ziel
        # **Beide Endpunkte, immer.** Ein Störspeicher ist eine Liste und
        # spricht damit für `object` – die Weboberfläche der Anlage liest ihn
        # aber über `lookup` (`'api/1.0/' + 'lookup' + <OID> + '?count='`).
        # Die Endpunkte antworten unabhängig voneinander: Ein `409 – invalid
        # Identifier` von `object` besagt über `lookup` nichts. Wer nach dem
        # ersten 409 aufhört, hält eine ungestellte Frage für beantwortet.
        data, status = probe.obj(oid)
        wie = "object"
        antworten = {"object": status}
        if status != 200:
            data2, status2 = probe.lookup(f"/{oid.lstrip('/')}")
            antworten["lookup"] = status2
            if status2 == 200:
                data, status, wie = data2, status2, "lookup"
        return {
            "oid": oid,
            "prefix": praefix,
            "gnmn": gnmn,
            "status": status,
            "endpunkt": wie,
            "antworten": antworten,
            "umgedeutet": _ist_nv_antwort(data),
            "data": data,
        }

    # Bewusst nacheinander statt über `probe.map`: Es sind wenige Dutzend
    # Anfragen, und jeder Thread müsste sich einzeln anmelden. Bei einer Suche,
    # deren Ergebnis „gibt es nicht" sein darf, ist ein sauberer Lauf mehr wert
    # als ein schneller.
    #
    # Jede Zeile wird gemeldet, sobald sie da ist. Vorher lief die Schleife
    # stumm durch – bei einer Anlage, die auf nicht vorhandene Adressen
    # langsam antwortet, sah ein laufender Suchlauf wie ein hängender aus.
    treffer = []
    umgedeutet = []
    ergebnisse = []
    for nummer, ziel in enumerate(ziele, start=1):
        eintrag = read(ziel)
        ergebnisse.append(eintrag)
        beschreibung = positionen[eintrag["gnmn"]]
        print(
            f"    [{nummer:2}/{len(ziele)}] {eintrag['oid']:22} "
            f"HTTP {eintrag['status']:>3}  {beschreibung}",
            flush=True,
        )
        if eintrag["status"] == 200 and not eintrag["umgedeutet"]:
            treffer.append(eintrag)
            print(f"    TREFFER  {eintrag['oid']:22} {beschreibung} (ueber {eintrag['endpunkt']})")
        elif eintrag["umgedeutet"]:
            umgedeutet.append(eintrag)
            print(f"    (Netzwerkvariable statt Datenpunkt: {eintrag['data'].get('nvName')})")
    if not treffer:
        print("    kein statischer Eintrag lesbar – die Anlage führt sie woanders")
    if umgedeutet:
        print(f"    {len(umgedeutet)} Antworten waren umgedeutete Netzwerkvariablen, keine Treffer")
    return {"treffer": treffer, "umgedeutet": umgedeutet, "alle": ergebnisse}


# Welche Funktions-Ids an einem Knoten probiert werden, der in `GET /1` keine
# gewöhnliche Funktion meldet. Bei einem Kessel ist es die 0; mehr zu probieren
# hieße raten, und jeder Versuch kostet eine Anfrage.
FCT_IDS_UNGEMELDET = (0,)


def _funktionen_eines_knotens(node: dict) -> list[dict]:
    """Die Funktionen, die an diesem Knoten gelesen werden – gemeldete und nicht.

    **Ein Knoten kann antworten, ohne sich anzukündigen.** Es gibt Anlagen,
    deren Kessel in `GET /1` ausschließlich seinen LON-Adressraum führt und
    keine Funktion mit `fctType`. Die Datenpunkte darunter antworten trotzdem –
    öffentliche Auslesungen derselben Kesselreihe lesen genau diese Adressen.

    Wer nur die gemeldeten Funktionen liest, hält so einen Knoten für leer.
    Deshalb bekommt jeder Knoten ohne gewöhnliche Funktion die Kandidaten aus
    `FCT_IDS_UNGEMELDET` mit; ob es sie gibt, beantwortet der Abruf selbst.
    """
    gemeldet = [f for f in node.get("functions", []) if not f.get("lock")]
    if any(isinstance(f.get("fctType"), int) and f["fctType"] >= 0 for f in gemeldet):
        return gemeldet

    vergeben = {f.get("fctId") for f in gemeldet}
    return gemeldet + [
        {"fctId": fct_id, "fctType": None, "name": "(nicht gemeldet)", "_ungemeldet": True}
        for fct_id in FCT_IDS_UNGEMELDET
        if fct_id not in vergeben
    ]


def _brauchbare_struktur(roh: list) -> list[dict]:
    """Knoten und Funktionen, mit denen der Lauf arbeiten kann; `null` gilt als nicht gemeldet."""
    struktur = []
    for knoten in roh:
        if not isinstance(knoten, dict):
            continue
        gemeldet = knoten.get("functions")
        funktionen = [
            {k: v for k, v in f.items() if k != "fctType" or isinstance(v, int)}
            for f in (gemeldet if isinstance(gemeldet, list) else [])
            if isinstance(f, dict) and f.get("fctId") is not None
        ]
        struktur.append({**knoten, "functions": funktionen})
    return struktur


def _fehlend(fct: dict) -> int:
    """Menü-Einträge, die angekündigt, aber nicht geliefert wurden.

    Je Ebene gezählt: Eine Adresse in zwei Ebenen ist ein Datenpunkt, aber zwei Einträge.
    """
    kurz = sum(soll - ist for ist, soll in (fct.get("unvollstaendig") or {}).values())
    return kurz + sum(fct["menus"].get(m) or 0 for m in fct.get("menu_errors") or {})


def fetch_menus(probe: Probe, structure: list) -> dict:
    """Alle Menü-Ebenen je Funktion einlesen (Sammelabruf)."""
    result = {
        "host": probe.host,
        "probed": dt.datetime.now().isoformat(timespec="seconds"),
        "structure": structure,
        "functions": [],
    }

    paare = [(n, f) for n in structure for f in _funktionen_eines_knotens(n)]
    for nr, (node, fct) in enumerate(paare, start=1):
        fortschritt(_t("Funktion {} von {}", nr, len(paare)))
        node_id = node.get("nodeId")
        # `fctType -1` ist die Funktion `NV's`: der LON-Adressraum des
        # Knotens. Bis heute wurde sie hier übersprungen – und damit auch
        # in der Integration, die denselben Filter hat. Zwei fremde
        # Projekte lesen daraus rund 200 zusätzliche Werte je Anlage
        # (Betriebsstunden, Verbrauch, Zündungen), und Knoten 90 – die
        # Bedieneinheit – besteht ausschließlich daraus.
        #
        # Gelesen wird sie genauso wie jede andere Funktion: `lookup
        # /1/<node>/<fctId>` liefert die Menü-Ebenen mit Anzahl. Die Sonde
        # nimmt sie jetzt mit, damit überhaupt einmal Daten vorliegen,
        # bevor irgendjemand etwas darauf baut.
        if fct.get("lock"):
            continue
        prefix = f"/1/{node_id}/{fct['fctId']}"
        root, status = probe.lookup(prefix)
        entry = {
            "prefix": prefix,
            "node_id": node_id,
            "fct_id": fct.get("fctId"),
            "fct_type": fct.get("fctType"),
            "name": fct.get("name"),
            "device_id": (node.get("device") or {}).get("id"),
            "program_id": node.get("programId"),
            "root_status": status,
            "ungemeldet": bool(fct.get("_ungemeldet")),
            "menus": {},
            "menu_errors": {},
            "datapoints": {},
        }

        ebenen = [m for m in root if isinstance(m, dict)] if isinstance(root, list) else []
        if status == 200 and ebenen and "id" in ebenen[0]:
            entry["menus"] = {str(m.get("id")): m.get("count") for m in ebenen}
            entry["unvollstaendig"] = {}

            def read_menu(menu_id, _prefix=prefix, _entry=entry):
                url = f"{probe.base}/api/1.0/lookup{_prefix}/{menu_id}"
                expected = _entry["menus"].get(menu_id) or 0
                items, strategy, mstatus = fetch_menu_all(probe, url, expected, probe.page_strategy)
                if strategy is not None and probe.page_strategy is None:
                    probe.page_strategy = strategy
                return menu_id, items, mstatus

            for menu_id, items, mstatus in probe.map(read_menu, list(entry["menus"])):
                if mstatus == 200 and isinstance(items, list):
                    for item in items:
                        # LON-Netzwerkvariablen tragen **kein** `OID`-Feld,
                        # sondern `nvIndex` und `nvName`. Ohne diesen Zweig
                        # fielen sie stillschweigend heraus: Der erste Lauf
                        # meldete je NV-Funktion „1 Menü, 30 Einträge" und
                        # danach null Datenpunkte.
                        #
                        # Ihre Adresse ist der Menü-Eintrag selbst; als
                        # Schlüssel dient deshalb der Pfad mit dem Index.
                        oid = _eintrag_schluessel(item, f"{entry['prefix']}/{menu_id}")
                        if oid:
                            item["_menu"] = menu_id
                            entry["datapoints"][oid] = item
                    expected = entry["menus"].get(menu_id) or 0
                    if len(items) < expected:
                        entry["unvollstaendig"][menu_id] = [len(items), expected]
                else:
                    entry["menu_errors"][menu_id] = mstatus
        else:
            entry["fallback"] = "Funktions-Root liefert keine Menüliste"

        result["functions"].append(entry)
        ist = len(entry["datapoints"])
        hinweis = f"  ({fehlen} fehlen)" if (fehlen := _fehlend(entry)) else ""
        if entry["menu_errors"]:
            hinweis += f"  [{len(entry['menu_errors'])} Menüs ohne Antwort]"
        print(
            f"    {prefix:<12} fctType {entry['fct_type']!s:>3}  "
            f"{str(entry['name'])[:22]:<22} Menüs {len(entry['menus']):>3}  "
            f"Datenpunkte {ist:>4}{hinweis}"
        )

    strategy = probe.page_strategy
    if strategy and strategy != "keine":
        result["seitenmodus"] = strategy[0]
        print(f"    Nachladen weiterer Menü-Seiten funktioniert über: {strategy[0]}")
    elif strategy == "keine":
        result["seitenmodus"] = "keine"
        print(
            "    Das Gerät liefert je Menü nur die ersten 10 Datenpunkte (kein Nachladen möglich)"
        )
    return result


def run_diagnose(probe: Probe, menus: dict) -> dict:
    """Prüfen, wie sich weitere Datenpunkte einer Menü-Ebene abrufen lassen."""
    candidates = [
        (fct, menu, count)
        for fct in menus["functions"]
        for menu, count in fct["menus"].items()
        if (count or 0) > PAGE_SIZE
    ]
    if not candidates:
        print("    keine Menü-Ebene mit mehr als 10 Datenpunkten vorhanden")
        return {}

    fct, menu, count = max(candidates, key=lambda c: c[2])
    url = f"{probe.base}/api/1.0/lookup{fct['prefix']}/{menu}"
    print(f"    Testebene: {fct['prefix']}/{menu} mit {count} Datenpunkten laut Gerät")

    first, status = probe.get(url)
    if status != 200 or not isinstance(first, list):
        print(f"    Grundabruf fehlgeschlagen (HTTP {status})")
        return {"status": status}
    known = set(_oids_of(first))
    erster = f", erster: {sorted(known)[0]}" if known else ""
    print(f"    Grundabruf liefert {len(first)} Einträge{erster}")

    findings = {
        "ebene": f"{fct['prefix']}/{menu}",
        "count": count,
        "grundabruf": len(first),
        "varianten": {},
    }
    for name, build in PAGE_STRATEGIES:
        test_url = build(url, PAGE_SIZE)
        data, st = probe.get(test_url)
        if isinstance(data, list):
            oids = set(_oids_of(data))
            neu = len(oids - known)
            ergebnis = f"HTTP {st}, {len(data)} Einträge, davon {neu} neu"
            findings["varianten"][name] = {"status": st, "eintraege": len(data), "neu": neu}
        else:
            ergebnis = f"HTTP {st}"
            findings["varianten"][name] = {"status": st, "eintraege": 0, "neu": 0}
        marker = " <== funktioniert" if findings["varianten"][name]["neu"] else ""
        print(f"      {name:<12} {test_url.split('/api/1.0/lookup')[1]:<28} {ergebnis}{marker}")

    if not any(v["neu"] for v in findings["varianten"].values()):
        print(
            "    Keine Variante liefert weitere Datenpunkte – die fehlenden müssen "
            "einzeln gelesen werden."
        )
    return findings


# Datenpunkte, die die Anlage als Struktur führt, aber in keiner Menü-Ebene
# nennt. Sie stehen in `res/xml/StaticNavAssignment.xml`, das die Steuerung
# ohne Anmeldung ausliefert:
#
#     <staticentry type="errorlog"   oidextension="2/90/0"/>
#     <staticentry type="timeprogram" oidextension="4/80/0"/>
#     <staticentry type="parameter"  oidextension="4/42/0"/>
#
# `2/90` ist der **Störspeicher** – die Meldungsliste des Bediengeräts. Weil
# sie in keinem Menü steht, hat der Menü-Abzug sie nie gefunden. Die vollständige
# Liste holt `statische_navigation` von der Anlage; das hier ist der Rückfall.
STATISCHE_OBJEKTE = ("2/90/0", "4/80/0")

# Kesselknoten + 30 und die Plätze ohne Kessel: Dort sitzt das Netzwerk- oder Bediengerät
# selbst. Es führt nur Netzwerkvariablen; eine Objektanfrage hängt bis zur Zeitgrenze.
MASTER_KNOTEN = frozenset({85, 90, 95, 96, 97, 100})


def _ist_master(oid: str) -> bool:
    """Ob eine Adresse auf der Master-Position liegt."""
    teile = oid.strip("/").split("/")
    return len(teile) > 1 and teile[1].isdigit() and int(teile[1]) in MASTER_KNOTEN


def _lies_objekt(probe: Probe, oid: str) -> tuple:
    """Beide Endpunkte fragen und beide Antworten festhalten.

    Welcher der beiden eine Position führt, unterscheidet sich je Steuerung.
    """
    data, status = probe.obj(oid)
    data2, status2 = probe.lookup(f"/{oid.lstrip('/')}")
    antworten = {"object": status, "lookup": status2}
    wie = "object"
    if status != 200 and status2 == 200:
        data, status, wie = data2, status2, "lookup"
    return oid, data, status, wie, antworten


def fetch_objects(probe: Probe, menus: dict) -> dict:
    """Strukturierte Objekte (Zeitprogramme, Störspeicher) lesen."""
    targets = [
        oid
        for fct in menus["functions"]
        for oid, item in fct["datapoints"].items()
        if item.get("typeId") == 30
    ]
    # Die Zeitprogramme stehen in keiner Menü-Ebene: Ohne die statischen
    # Positionen prüfte dieser Abzug nur die Textobjekte und meldete „keine
    # Zeitprogramme" an einer Anlage, die sieben davon führt.
    statisch = statische_navigation(probe)
    targets += [
        f"{fct['prefix']}/{gnmn}"
        for fct in menus["functions"]
        for gnmn in statisch
        if f"{fct['prefix']}/{gnmn}" not in targets
    ]
    # Nicht jede Steuerung nennt ihre Zeitprogramme in der Navigation; die
    # Adressen, die der Hersteller über den object-Endpunkt liest, kommen dazu.
    if DEVICE_DB is not None:
        for fct in menus["functions"]:
            for gnmn in sorted(DEVICE_DB.get_objekte(fct.get("fct_type"))):
                if (oid := f"{fct['prefix']}/{gnmn}/0") not in targets:
                    targets.append(oid)
    targets = [oid for oid in targets if not _ist_master(oid)]
    if not targets:
        print("    keine strukturierten Objekte gefunden")
        return {}

    def read(oid):
        # Ein einzelnes Ziel darf den Schritt nicht beenden: `probe.map` gäbe
        # sonst keines der übrigen Ergebnisse zurück.
        try:
            return _lies_objekt(probe, oid)
        except Exception as fehler:
            return oid, {"error": f"{type(fehler).__name__}: {fehler}"}, 0, "object", {}

    objects = {}
    ok = 0
    for oid, data, status, wie, antworten in probe.map(read, targets):
        objects[oid] = {"status": status, "endpunkt": wie, "antworten": antworten, "data": data}
        if status == 200 and isinstance(data, dict) and "value" in data:
            ok += 1
    print(f"    {ok} von {len(targets)} Objekten lesbar")
    return objects


# ----------------------------------------------------------------- Auswertung
def gnmn_of(prefix: str, oid: str) -> str:
    """'gn/mn' eines Datenpunkts relativ zum Funktionspräfix."""
    rest = oid[len(prefix) :].strip("/").split("/")
    return f"{rest[0]}/{rest[1]}" if len(rest) >= 2 else oid


def _bekannt(fct_type) -> set[str]:
    """Adressen, die die Herstellerdaten für einen Funktionstyp führen."""
    if DEVICE_DB is None:
        return set()
    try:
        layers = DEVICE_DB.get_layers(fct_type) or {}
    except Exception:
        return set()
    return {g for lvl in ("info", "operate", "service") for g in layers.get(lvl, [])}


def _zusatz(fct_type) -> set[str]:
    """Adressen, die die Integration außerhalb der Menüs einzeln liest."""
    if GERAETE is None:
        return set()
    try:
        return set(GERAETE.EXTRA_OIDS.get(int(fct_type), ()))
    except (TypeError, ValueError):
        return set()


def einzelziele(menus: dict) -> list[dict]:
    """Je Funktion die Adressen, die kein Menü der Anlage geliefert hat."""
    ziele = []
    for fct in menus["functions"]:
        fct_type = fct.get("fct_type")
        if not isinstance(fct_type, int) or fct_type < 0:
            continue
        found = {gnmn_of(fct["prefix"], oid) for oid in fct["datapoints"]}
        zusatz = _zusatz(fct_type)
        for gnmn in sorted((_bekannt(fct_type) | zusatz) - found, key=_sort_gnmn):
            ziele.append(
                {
                    "oid": f"{fct['prefix']}/{gnmn}/0",
                    "quelle": "zusatz" if gnmn in zusatz else "hersteller",
                }
            )
    return ziele


def lies_einzeln(probe: Probe, oid: str) -> tuple[object, int, str, dict[str, int]]:
    """Eine Adresse lesen: über `lookup`, nach 404 über `datapoint`.

    Das InfoWIN Touch ab 2.x kennt `lookup` nur für Struktur und Menüs;
    die Integration fällt ebenso auf `datapoint` zurück.
    """
    data, status = probe.lookup(oid)
    antworten = {"lookup": status}
    if status != 404:
        return data, status, "lookup", antworten
    data, status = probe.datapoint(oid)
    antworten["datapoint"] = status
    return data, status, "datapoint", antworten


def hole_einzelwerte(probe: Probe, ziele: list[dict]) -> dict:
    """Jede Adresse einzeln lesen und Antwort samt Status und Endpunkt festhalten."""
    werte = {}
    lesbar = 0
    antworten_je_ziel = probe.map(lambda ziel: (ziel, *lies_einzeln(probe, ziel["oid"])), ziele)
    for ziel, data, status, endpunkt, antworten in antworten_je_ziel:
        gnmn = "/".join(ziel["oid"].split("/")[-3:-1])
        werte[ziel["oid"]] = {
            "quelle": ziel["quelle"],
            "name": db_name(gnmn),
            "status": status,
            "endpunkt": endpunkt,
            "antworten": antworten,
            "data": _gekuerzt(data),
        }
        if status == 200 and isinstance(data, dict) and "value" in data:
            lesbar += 1
    print(f"    {lesbar} von {len(ziele)} Adressen lesbar")
    return {"angefragt": len(ziele), "lesbar": lesbar, "werte": werte}


def compare(menus: dict) -> list[dict]:
    """Gefundene Datenpunkte gegen die Geräte-Datenbank stellen."""
    rows = []
    for fct in menus["functions"]:
        found = {gnmn_of(fct["prefix"], oid) for oid in fct["datapoints"]}
        known = _bekannt(fct["fct_type"])
        rows.append(
            {
                "prefix": fct["prefix"],
                "fct_type": fct["fct_type"],
                "name": fct["name"],
                "found": sorted(found, key=_sort_gnmn),
                "known": sorted(known, key=_sort_gnmn),
                "only_device": sorted(found - known, key=_sort_gnmn),
                "only_db": sorted(known - found, key=_sort_gnmn),
            }
        )
    return rows


def vergleichszeile(row: dict) -> str:
    """Eine Zeile der Gegenprobe; `fct_type` fehlt bei manchen Funktionen."""
    return (
        f"    {row['prefix']:<12} fctType {row['fct_type']!s:>3}: "
        f"Anlage {len(row['found']):>3} | DB {len(row['known']):>3} | "
        f"nur Anlage {len(row['only_device']):>3} | nur DB {len(row['only_db']):>3}"
    )


def _sort_gnmn(gnmn: str):
    gn, _, mn = gnmn.partition("/")
    return (int(gn) if gn.isdigit() else 0, int(mn) if mn.isdigit() else 0)


def write_csv(path: Path, menus: dict) -> None:
    """Alle Datenpunkte als CSV (Semikolon, Excel-tauglich)."""
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(
            [
                "host",
                "prefix",
                "fctType",
                "funktion",
                "menue",
                "oid",
                "gn/mn",
                "name_db",
                "wert",
                "einheit",
                "min",
                "max",
                "step",
                "schreibbar",
                "enum",
                "typeId",
                # Nur bei LON-Netzwerkvariablen belegt: Index, Kurzname und
                # der standardisierte LON-Datentyp. Aus `snvtName` lässt sich
                # eine Gruppe ableiten (Temperatur, Leistung, Zähler …), aus
                # `nvName` ein sprechender Name.
                "nvIndex",
                "nvName",
                "snvtName",
            ]
        )
        for fct in menus["functions"]:
            # An einer NV-Funktion ist `gn/mn` der nvIndex, kein Datenpunkt.
            # Die Namenstabelle darf hier nicht greifen: `0/0` hieße sonst
            # „Aussentemperatur", obwohl der Eintrag `nviRequest` ist. Aus
            # demselben Grund bleibt die Schreibbarkeit leer – `writeProt`
            # kommt am Katalog nicht vor, „ja" wäre geraten.
            ist_nv = fct["fct_type"] == FCT_TYPE_NV
            for oid, item in sorted(fct["datapoints"].items()):
                gnmn = gnmn_of(fct["prefix"], oid)
                writer.writerow(
                    [
                        menus["host"],
                        fct["prefix"],
                        fct["fct_type"],
                        fct["name"],
                        item.get("_menu", ""),
                        oid,
                        gnmn,
                        item.get("nvName", "") if ist_nv else db_name(gnmn),
                        item.get("value", ""),
                        item.get("unit", ""),
                        item.get("minValue", ""),
                        item.get("maxValue", ""),
                        item.get("step", ""),
                        "" if ist_nv else ("nein" if item.get("writeProt") else "ja"),
                        item.get("enum", ""),
                        item.get("typeId", ""),
                        item.get("nvIndex", ""),
                        item.get("nvName", ""),
                        item.get("snvtName", ""),
                    ]
                )


def write_report(path: Path, menus: dict, objects: dict, stats: dict) -> None:
    """Markdown-Bericht je Anlage."""
    lines = [
        f"# Anlagenbericht {menus['host']}",
        "",
        f"Erhoben: {menus['probed']}",
        "",
        "## Kennzahlen",
        "",
        f"- Funktionen: {len(menus['functions'])}",
        f"- Datenpunkte: {sum(len(f['datapoints']) for f in menus['functions'])}",
        f"- davon schreibbar: {sum(1 for f in menus['functions'] for i in f['datapoints'].values() if not i.get('writeProt'))}",
        f"- strukturierte Objekte (Zeitprogramme): {len(objects)}",
        f"- HTTP-Requests: {stats['requests']}",
        f"- Dauer: {stats['seconds']:.1f} s",
    ]
    abbrueche = stats.get("abbrueche") or {}
    lines += [
        f"  - {name}: {s:.0f} s"
        + (f", abgebrochen: {abbrueche[name]}" if name in abbrueche else "")
        for name, s in (stats.get("etappen") or {}).items()
    ]
    if hinweis := stats.get("hinweis"):
        lines += [f"- **Abgebrochen:** {hinweis}"]
    if fehlen := sum(_fehlend(f) for f in menus["functions"]):
        lines += [
            f"- **Unvollständig:** In den Menü-Ebenen fehlen {fehlen} angekündigte Einträge. "
            f"Manche Geräte liefern je Menü-Abruf höchstens {PAGE_SIZE} Einträge; "
            f"Nachladen: {menus.get('seitenmodus', 'nicht getestet')}.",
        ]
    lines += [
        "",
        "## Funktionen",
        "",
        "| Präfix | fctType | Name | Menüs | erwartet | gelesen | schreibbar | ohne Antwort |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for fct in menus["functions"]:
        writable = sum(1 for i in fct["datapoints"].values() if not i.get("writeProt"))
        soll = len(fct["datapoints"]) + _fehlend(fct)
        lines.append(
            f"| `{fct['prefix']}` | {fct['fct_type']} | {fct['name']} | "
            f"{len(fct['menus'])} | {soll} | {len(fct['datapoints'])} | {writable} | "
            f"{len(fct.get('menu_errors') or {})} |"
        )

    lines += ["", "## Abgleich mit der Geräte-Datenbank", ""]
    for row in compare(menus):
        lines += [
            f"### `{row['prefix']}` – fctType {row['fct_type']} – {row['name']}",
            "",
            f"- Anlage liefert: {len(row['found'])}",
            f"- Datenbank kennt: {len(row['known'])}",
            f"- nur an der Anlage ({len(row['only_device'])}): "
            + (", ".join(row["only_device"]) if row["only_device"] else "–"),
            f"- nur in der Datenbank ({len(row['only_db'])}): "
            + (", ".join(row["only_db"]) if row["only_db"] else "–"),
            "",
        ]
        if row["only_device"]:
            lines += ["| gn/mn | Name laut Datenbank |", "|---|---|"]
            lines += [f"| {g} | {db_name(g) or '–'} |" for g in row["only_device"]]
            lines.append("")

    if objects:
        lines += ["## Strukturierte Objekte", "", "| OID | Status | Blöcke |", "|---|---|---|"]
        for oid, entry in sorted(objects.items()):
            data = entry.get("data")
            blocks = (
                len(data["value"])
                if isinstance(data, dict) and isinstance(data.get("value"), list)
                else "–"
            )
            lines.append(f"| `{oid}` | {entry['status']} | {blocks} |")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- Schwärzen
# Datenpunkte, die die Anlage eindeutig kennzeichnen: MAC-Adresse und Seriennummer.
KENNUNGEN = {"39/112": "<mac>", "39/115": "<seriennummer>", "39/116": "<seriennummer>"}
# Kürzere Werte bleiben stehen, sonst ersetzte eine „0“ jede Ziffer im Abzug.
KENNUNG_MIN_LAENGE = 6


def _schreibweisen(wert: str, platzhalter: str) -> dict[str, str]:
    """Eine Kennung mit und ohne Trenner; ein Wert nur aus Strichen ist keine."""
    text = wert.strip()
    ohne_trenner = text.replace(":", "").replace("-", "")
    if len(ohne_trenner) < KENNUNG_MIN_LAENGE or text.startswith("<"):
        return {}
    return {text: platzhalter, ohne_trenner: platzhalter}


# Felder der Geräteauskunft (`info/deviceinfo`, `config/network`) mit Kennungen und Netzangaben.
AUSKUNFT = {
    "serialnumber": "<seriennummer>",
    "checknumber": "<pruefnummer>",
    "mac": "<mac>",
    "ip": "<ip>",
    "ipv4": "<ip>",
    "ipv6": "<ip>",
    "subnetmask": "<netzmaske>",
    "gateway": "<gateway>",
    "dns": "<dns>",
}
_AUSKUNFT_FELD = re.compile(
    rb'"(' + b"|".join(f.encode() for f in AUSKUNFT) + rb')"\s*:\s*"([^"<]+)"', re.IGNORECASE
)
# Mehrere Server stehen als Liste: `"dns": ["192.0.2.53", "192.0.2.54"]`.
_AUSKUNFT_LISTE = re.compile(
    rb'"(' + b"|".join(f.encode() for f in AUSKUNFT) + rb')"\s*:\s*\[([^\]]*)\]', re.IGNORECASE
)
_LISTENWERT = re.compile(rb'"([^"<]+)"')


def _rohbytes(datei: Path) -> bytes:
    """Inhalt einer Datei; leer, wenn ein anderes Programm sie auch fürs Lesen sperrt."""
    try:
        return datei.read_bytes()
    except OSError:
        return b""


def auskunft_kennungen(dateien: list[Path]) -> dict[str, str]:
    """Kennungen aus den Antworten der Geräteauskunft, die im Abzug stehen."""
    ersatz: dict[str, str] = {}
    for datei in dateien:
        inhalt = _rohbytes(datei)
        paare = _AUSKUNFT_FELD.findall(inhalt)
        paare += [
            (f, w)
            for f, liste in _AUSKUNFT_LISTE.findall(inhalt)
            for w in _LISTENWERT.findall(liste)
        ]
        for feld, wert in paare:
            text = wert.decode("utf-8", "replace")
            ersatz |= _schreibweisen(text, AUSKUNFT[feld.decode().lower()])
    return ersatz


def kennungen_ersatz(structure: list, menus: dict | None) -> dict[str, str]:
    """Kennung -> Platzhalter, in Groß- und Kleinschreibung, MAC auch ohne Trenner."""
    ersatz: dict[str, str] = {}
    if len(host := str((menus or {}).get("host") or "")) >= KENNUNG_MIN_LAENGE:
        ersatz[host] = "<ip>"
    # Schon vergebene Platzhalter bleiben, sonst nummerierte jeder Durchgang neu.
    neurons = {str(n.get("neuronId")) for n in structure if n.get("neuronId")}
    offen = sorted(n for n in neurons if not _PLATZHALTER_KNOTEN.fullmatch(n))
    for lfd, neuron in enumerate(offen, start=len(neurons) - len(offen) + 1):
        ersatz[neuron] = f"SN1-{lfd}"
    for fct in (menus or {}).get("functions", []):
        for oid, dp in fct.get("datapoints", {}).items():
            platzhalter = KENNUNGEN.get("/".join(oid.strip("/").split("/")[3:5]))
            if platzhalter:
                ersatz |= _schreibweisen(str((dp or {}).get("value") or ""), platzhalter)
    return {form: p for k, p in ersatz.items() for form in (k, k.upper(), k.lower())}


# In JSON steht ein Umbruch als `\n`; dessen Buchstabe gehört nicht zum Wort danach.
_WORTANFANG = rb"(?:(?<![0-9A-Za-z])|(?<=\\[nrt]))"
_IPV4_IM_TEXT = re.compile(_WORTANFANG + rb"(?<!\.)\d{1,3}(?:\.\d{1,3}){3}(?![0-9A-Za-z]|\.\d)")
_MAC_IM_TEXT = re.compile(
    _WORTANFANG
    + rb"(?<![:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![0-9A-Za-z:-])"
)
# Nur vergebene Bereiche (global, eigenes Netz, Verbindung): Eine Uhrzeit fängt nie so an.
_IPV6_IM_TEXT = re.compile(
    _WORTANFANG
    + rb"(?<!:)(?:[23][0-9a-f]{3}|f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]):"
    + rb"[0-9a-f:]*(?:[0-9a-f]|::)(?![0-9a-z])",
    re.IGNORECASE,
)
# Der Ordner unter `Users` trägt den Namen des Nutzers; in JSON stehen Backslashes doppelt.
_BENUTZERORDNER = re.compile(rb'([a-z]:[\\/]+Users[\\/]+)[^\\/"\r\n:*?<>|]+', re.IGNORECASE)
# In gekürzten Antworten und im Protokoll endet der Wert mitten im Feld, und seine
# Anführungszeichen sind womöglich maskiert. Hier zählt deshalb nur der Anfang.
_FELD_IM_TEXT = re.compile(
    rb'((\\?)"(' + b"|".join(f.encode() for f in (*AUSKUNFT, "neuronId")) + rb')\2"\s*:\s*\2")'
    rb'([^"\\<\r\n]+)',
    re.IGNORECASE,
)


def _feld_schwaerzen(fund: re.Match[bytes]) -> bytes:
    """Den Wert eines Kennungsfelds ersetzen, auch wenn er abgeschnitten ist."""
    if _PLATZHALTER_KNOTEN.fullmatch(fund[4].decode("utf-8", "replace")):
        return fund[0]
    return fund[1] + AUSKUNFT.get(fund[3].decode().lower(), "<knoten>").encode()


def _globale_adresse(fund: re.Match[bytes]) -> bytes:
    """Nur ersetzen, was als IPv6-Adresse gültig ist."""
    try:
        ipaddress.IPv6Address(fund[0].decode())
    except ValueError:
        return fund[0]
    return b"<ip>"


def _private_adresse(fund: re.Match[bytes]) -> bytes:
    """Private Adressen ersetzen; eine Fassung wie `1.2.3.0` und eine Netzmaske bleiben."""
    try:
        adresse = ipaddress.IPv4Address(fund[0].decode())
    except ValueError:
        return fund[0]
    bleibt = fund[0].startswith(b"0.") or adresse.is_reserved or not adresse.is_private
    return fund[0] if bleibt else b"<ip>"


def _freitext_schwaerzen(inhalt: bytes) -> bytes:
    """Adressen anderer Geräte und Benutzerordner: Nur das Muster findet sie."""
    inhalt = _FELD_IM_TEXT.sub(_feld_schwaerzen, inhalt)
    inhalt = _BENUTZERORDNER.sub(rb"\1<benutzer>", inhalt)
    inhalt = _IPV6_IM_TEXT.sub(_globale_adresse, inhalt)
    return _MAC_IM_TEXT.sub(b"<mac>", _IPV4_IM_TEXT.sub(_private_adresse, inhalt))


# Kürzere Kennungen nur als ganzes Wort, sonst träfe eine Prüfnummer längere Zahlen im Abzug.
KENNUNG_WORT_BIS = 10


def _objekt_werte(knoten: object, oid: str = ""):
    """Alle Paare (OID, Wert) aus beliebig verschachteltem JSON.

    Die Adresse steht als Feld neben dem Wert oder als Schlüssel darüber.
    """
    if isinstance(knoten, dict):
        eigene = knoten.get("OID") or knoten.get("oid")
        oid = eigene if isinstance(eigene, str) else oid
        for name, kind in knoten.items():
            adresse = name if name.startswith("/") else oid
            if isinstance(kind, str) and (name == "value" or name.startswith("/")):
                yield adresse, kind
            else:
                yield from _objekt_werte(kind, adresse)
    elif isinstance(knoten, list):
        for kind in knoten:
            yield from _objekt_werte(kind, oid)


def objekt_kennungen(dateien: list[Path]) -> dict[str, str]:
    """MAC und Seriennummer aus allen JSON-Dateien; die Objektabfrage liefert sie auch bei leerem Menüwert."""
    ersatz: dict[str, str] = {}
    for datei in dateien:
        if datei.suffix != ".json":
            continue
        try:
            inhalt = json.loads(datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for oid, wert in _objekt_werte(inhalt):
            platzhalter = KENNUNGEN.get("/".join(oid.strip("/").split("/")[3:5]))
            if platzhalter:
                ersatz |= _schreibweisen(wert, platzhalter)
    return ersatz


_PLATZHALTER_KNOTEN = re.compile(r"SN\d+-\d+")


# Auch in Antworten, die als maskierter Text in einer Datei stehen.
_KNOTEN_IM_TEXT = re.compile(rb'(\\?)"neuronId\1"\s*:\s*\1"([^"\\<]+)\1"')


def knoten_kennungen(dateien: list[Path], structure: list) -> dict[str, str]:
    """Knoten außerhalb der Struktur, etwa das Touch in `/api/1.0/nodes`, nummeriert danach."""
    bekannt = {str(n.get("neuronId")) for n in structure if n.get("neuronId")}
    weitere: set[str] = set()
    for datei in dateien:
        funde = _KNOTEN_IM_TEXT.findall(_rohbytes(datei))
        weitere.update(wert.decode("utf-8", "replace") for _, wert in funde)
    weitere = {
        n
        for n in weitere - bekannt
        if len(n) >= KENNUNG_MIN_LAENGE and not _PLATZHALTER_KNOTEN.fullmatch(n)
    }
    return {n: f"SN1-{lfd}" for lfd, n in enumerate(sorted(weitere), start=len(bekannt) + 1)}


def _ersatzpaare(
    dateien: list[Path], structure: list, menus: dict | None
) -> list[tuple[bytes, bytes]]:
    """Kennung und Platzhalter als Bytes, die längsten zuerst."""
    ersatz = kennungen_ersatz(structure, menus)
    auskunft = {
        **knoten_kennungen(dateien, structure),
        **objekt_kennungen(dateien),
        **auskunft_kennungen(dateien),
    }
    ersatz.update({form: p for k, p in auskunft.items() for form in (k, k.upper(), k.lower())})
    # Auf Bytes, weil Namensdateien der Steuerung nicht in UTF-8 vorliegen müssen.
    return [(k.encode(), ersatz[k].encode()) for k in sorted(ersatz, key=len, reverse=True)]


def _geschwaerzt(inhalt: bytes, paare: list[tuple[bytes, bytes]]) -> bytes:
    """Kennungen, private Adressen und MACs durch Platzhalter ersetzen."""
    # Adressen ebenfalls nur als ganzes Wort: `192.0.2.1` steckt sonst in `192.0.2.15`.
    nur_wort = {k for k, _ in paare if len(k) < KENNUNG_WORT_BIS or b"." in k}
    for bekannt, platzhalter in paare:
        if bekannt not in nur_wort:
            inhalt = inhalt.replace(bekannt, platzhalter)
    for bekannt, platzhalter in paare:
        if bekannt in nur_wort:
            muster = _WORTANFANG + re.escape(bekannt) + rb"(?![0-9A-Za-z])"
            inhalt = re.sub(muster, lambda _, p=platzhalter: p, inhalt)
    return _freitext_schwaerzen(inhalt)


def _ersetzen(dateien: list[Path], paare: list[tuple[bytes, bytes]]) -> list[Path]:
    """Die Dateien auf der Platte schwärzen; liefert die geänderten."""
    geaendert = []
    for datei in dateien:
        try:
            vorher = datei.read_bytes()
            inhalt = _geschwaerzt(vorher, paare)
            if inhalt == vorher:
                continue
            datei.write_bytes(inhalt)
        except PermissionError:
            sage(f"    ✗ {_t('{} ist in einem anderen Programm geöffnet.', datei.name)}")
            sage(
                f"      {_t('Die Datei ist nicht geschwärzt. Lösche sie, statt sie weiterzugeben.')}"
            )
            continue
        geaendert.append(datei)
    return geaendert


def schwaerzen(dateien: list[Path], structure: list, menus: dict | None) -> list[Path]:
    """Seriennummer, Netzangaben und Knotenkennungen ersetzen; liefert die geänderten Dateien."""
    return _ersetzen(dateien, _ersatzpaare(dateien, structure, menus))


def schwaerzen_befehl(ordner: Path) -> int:
    """Befehl `schwaerzen`: einen vorhandenen Abzug schwärzen und das Ergebnis nennen."""
    if not ordner.is_dir():
        sage(f"  ✗ {_t('Den Ordner gibt es nicht: {}', ordner)}")
        return 1
    if not _dateien_je_stamm(ordner):
        sage(f"  ✗ {_t('In {} liegt kein Abzug der Sonde.', ordner)}")
        return 1
    gesperrt: list[Path] = []
    geaendert = schwaerzen_ordner(ordner, gesperrt)
    for datei in gesperrt:
        sage(f"  ✗ {_t('{} ist in einem anderen Programm geöffnet.', datei.name)}")
    if gesperrt:
        sage(
            f"    {_t('Diese Anlage ist nicht geschwärzt. Schließe die Datei und starte erneut.')}"
        )
    if geaendert:
        sage(f"  ✓ {_t('{} Dateien geschwärzt.', len(geaendert))}")
        sage(f"    {_t('Seriennummer, Netzangaben und Knotenkennungen sind ersetzt.')}")
    elif not gesperrt:
        sage(f"  ✓ {_t('Der Abzug ist bereits geschwärzt.')}")
    return 1 if gesperrt else 0


def _json_oder_none(pfad: Path):
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# Die JSON-Dateien der Sonde; was davor steht, ist der Dateistamm einer Anlage.
_ABZUG_DATEI = re.compile(
    r"(.+)_(?:menus|structure|objekte|objekt_.+|einzeln|nv|vergleich|endpunkte|stapel|statisch"
    r"|vollabzug(?:-fehlgeschlagen)?|stoerspeicher|seitenmodus|modbus)\.json"
)
_GESCHWAERZTER_STAMM = re.compile(r"anlage\d+")


def _dateien_je_stamm(ordner: Path) -> dict[str, list[Path]]:
    """Die Dateien eines Abzugs je Anlage; `ip_8080` geht dem kürzeren Stamm `ip` vor."""
    dateien = sorted(d for d in ordner.iterdir() if d.is_file())
    staemme = sorted({m[1] for d in dateien if (m := _ABZUG_DATEI.fullmatch(d.name))})
    je_stamm: dict[str, list[Path]] = {stamm: [] for stamm in staemme}
    for datei in dateien:
        if passende := [s for s in staemme if datei.name.startswith(f"{s}_")]:
            je_stamm[max(passende, key=len)].append(datei)
    return je_stamm


def _gesperrt(datei: Path) -> bool:
    """Ob ein anderes Programm die Datei so offen hält, dass sie sich nicht ändern lässt."""
    try:
        datei.open("r+b").close()
    except OSError:
        return True
    return False


def _adress_paare(hosts: list[str]) -> list[tuple[bytes, bytes]]:
    """Adressen von Anlagen, mit und ohne Port."""
    formen = [form for h in hosts for form in (h, h.partition(":")[0])]
    return [(form.encode(), b"<ip>") for form in formen if form and not form.startswith("<")]


def _stamm_umbenennen(ordner: Path, stamm: str, dateien: list[Path]) -> dict[Path, Path]:
    """Die Dateien eines Stamms unter dem ersten freien Namen `anlage<n>` ablegen."""
    nummer = 1
    while any(ordner.glob(f"anlage{nummer}_*")):
        nummer += 1
    neu = {d: ordner / f"anlage{nummer}{d.name[len(stamm) :]}" for d in dateien}
    for alt, ziel in neu.items():
        alt.rename(ziel)
    return neu


def schwaerzen_ordner(ordner: Path, gesperrt: list[Path] | None = None) -> list[Path]:
    """Einen fertigen Abzug nachträglich schwärzen, je Anlage; danach heißt sie `anlage<n>`.

    Eine Anlage mit einer gesperrten Datei bleibt ganz, wie sie ist: Halb geschwärzt ließe
    sich die Kennung für die übrige Datei nicht mehr finden. `gesperrt` sammelt diese Dateien.
    """
    je_stamm = _dateien_je_stamm(ordner)
    if not je_stamm:
        return []
    hosts_datei = ordner / HOSTS_FILE
    hosts = _rohbytes(hosts_datei).decode("utf-8", "replace").split()
    geaendert, alle = [], _adress_paare(hosts)
    for stamm, dateien in je_stamm.items():
        menus = _json_oder_none(ordner / f"{stamm}_menus.json")
        menus = menus if isinstance(menus, dict) else {}
        structure = _json_oder_none(ordner / f"{stamm}_structure.json")
        if not isinstance(structure, list):
            structure = menus.get("structure") or []
        paare = _ersatzpaare(dateien, _brauchbare_struktur(structure), menus)
        fertig = _GESCHWAERZTER_STAMM.fullmatch(stamm)
        if not fertig:
            # Der Stamm ist die Adresse, IP oder Hostname; ein Port hängt mit `_` an.
            paare += _adress_paare([re.sub(r"_\d+$", "", stamm) or stamm])
        alle += paare
        if offene := [d for d in dateien if _gesperrt(d)]:
            if gesperrt is not None:
                gesperrt += offene
            continue
        geschwaerzt = _ersetzen(dateien, paare)
        if not fertig:
            geschwaerzt = list(_stamm_umbenennen(ordner, stamm, dateien).values())
        geaendert += geschwaerzt
    weitere = [d for d in (*sorted(ordner.glob("sonde*.log")), hosts_datei) if d.is_file()]
    return geaendert + _ersetzen(weitere, alle)


# ----------------------------------------------------------------- Sprache
# Was ein Nutzer im geführten Modus sieht, gibt es auf Deutsch und Englisch.
# Technische Zeilen bleiben deutsch; sie stehen im Protokoll und im Expertenmodus.
EN = {
    "Anlagen-Sonde": "controller probe",
    "Zuletzt verwendet: {}": "Last used: {}",
    "Diese Anlagen verwenden? [J/n] oder neue IP-Adressen eingeben: ": (
        "Use these controllers? [Y/n] or enter new IP addresses: "
    ),
    "IP-Adressen der Anlagen (mehrere durch Komma oder Leerzeichen trennen)": (
        "IP addresses of the controllers (separate several with commas or spaces)"
    ),
    "IP-Adresse(n): ": "IP address(es): ",
    "Erreichbarkeit": "Reachability",
    "erreichbar": "reachable",
    "keine Antwort": "no response",
    "Gleiches Passwort für alle Anlagen? [J/n] ": "Same password for all controllers? [Y/n] ",
    "Passwort der Anlage (Eingabe bleibt verdeckt): ": (
        "Controller password (input stays hidden): "
    ),
    "Passwort für {}: ": "Password for {}: ",
    "Empfehlung: HeatNexus in Home Assistant für die Dauer des Laufs deaktivieren.": (
        "Recommended: disable HeatNexus in Home Assistant while the probe runs."
    ),
    "Die Steuerung beantwortet nur eine Anfrage nach der anderen. Mit beiden": (
        "The controller answers one request at a time. With both running,"
    ),
    "gleichzeitig dauert der Lauf länger, und einzelne Abfragen können ausfallen.": (
        "the run takes longer and single requests may fail."
    ),
    "Der Lauf dauert je nach Anlage 15 bis 40 Minuten, manchmal länger.": (
        "Depending on the system, the run takes 15 to 40 minutes, sometimes longer."
    ),
    "Anlage {}": "Controller {}",
    "Struktur lesen": "Reading structure",
    "{} Regler": "{} controllers",
    "Datenpunkte lesen": "Reading datapoints",
    "Funktion {} von {}": "function {} of {}",
    "{} Datenpunkte": "{} datapoints",
    "Zeitprogramme": "Time programs",
    "Einzelabruf": "Single reads",
    "LON-Netzwerkvariablen": "LON network variables",
    "LON gegen OID": "LON vs. OID",
    "Endpunktsuche": "Endpoint search",
    "Vollabzug": "Full dump",
    "Stapelabruf": "Batch read",
    "Störspeichersuche": "Fault memory search",
    "Statische Navigation": "Static navigation",
    "Namensdateien": "Name files",
    "Nachlade-Varianten": "Paging variants",
    "Gegenprobe": "Cross-check",
    "Bericht": "Report",
    "abgebrochen: {}": "aborted: {}",
    "Passwort prüfen – dasselbe wie in der Integration": (
        "Check the password – the same as in the integration"
    ),
    "keine Verbindung: {}": "no connection: {}",
    "keine Modbus-Antwort auf Port {}. Adresse und Netzweg prüfen.": (
        "no Modbus response on port {}. Check the address and the network path."
    ),
    "Port 80 antwortet nicht": "port 80 does not respond",
    "Seriennummer, Netzangaben und Knotenkennungen sind geschwärzt.": (
        "Serial number, network details and node IDs are redacted."
    ),
    "Die Steuerung antwortet nicht mehr. Der Abzug endet an dieser Stelle.": (
        "The controller no longer responds. The dump ends at this point."
    ),
    "Fertig.": "Done.",
    "Die Datei liegt bereit:": "The file is ready:",
    "Hänge sie an dein Issue auf GitHub an.": "Attach it to your issue on GitHub.",
    "Die ZIP enthält auch die Namen der Heizkreise.": (
        "The ZIP also contains the names of the heating circuits."
    ),
    "{} ist in einem anderen Programm geöffnet.": "{} is open in another program.",
    "Die Datei fehlt in diesem Abzug.": "The file is missing from this dump.",
    "Die Datei ist nicht geschwärzt. Lösche sie, statt sie weiterzugeben.": (
        "The file is not redacted. Delete it instead of sharing it."
    ),
    "Diese Anlage ist nicht geschwärzt. Schließe die Datei und starte erneut.": (
        "This controller is not redacted. Close the file and start again."
    ),
    "Die bisher gelesenen Dateien werden geschwärzt …": "Redacting the files read so far …",
    "Keine Anlage ließ sich auslesen.": "No controller could be read.",
    "Abgebrochen.": "Aborted.",
    "Unerwarteter Fehler: {}": "Unexpected error: {}",
    "Die Einzelheiten stehen in {}.": "Details are in {}.",
    "Keine gültige Auswahl.": "No valid choice.",
    "Den Ordner gibt es nicht: {}": "The folder does not exist: {}",
    "In {} liegt kein Abzug der Sonde.": "{} contains no probe dump.",
    "{} Dateien geschwärzt.": "{} files redacted.",
    "Seriennummer, Netzangaben und Knotenkennungen sind ersetzt.": (
        "Serial number, network details and node IDs are replaced."
    ),
    "Der Abzug ist bereits geschwärzt.": "The dump is already redacted.",
    "läuft noch, seit {} min": "still running, for {} min",
    "Fassung {}": "Version {}",
    "fehlgeschlagen": "failed",
    "Wie soll die Anlage ausgelesen werden?": "How should the controller be read?",
    "Automatisch: REST über Port 80, sonst Modbus über Port 502 (empfohlen)": (
        "Automatic: REST on port 80, otherwise Modbus on port 502 (recommended)"
    ),
    "Nur REST über Port 80 (braucht das Service-Passwort)": (
        "REST on port 80 only (needs the service password)"
    ),
    "Nur Modbus TCP über Port 502 (ohne Passwort)": "Modbus TCP on port 502 only (no password)",
    "Auswahl [1]: ": "Choice [1]: ",
}


def _sprache_erkennen() -> str:
    """Sprache aus `HEATNEXUS_SPRACHE`, sonst aus der Systemsprache; Deutsch nur bei Deutsch."""
    gesetzt = os.environ.get("HEATNEXUS_SPRACHE", "").lower()
    if gesetzt in ("de", "en"):
        return gesetzt
    name = (locale.getlocale()[0] or os.environ.get("LANG") or "").lower()
    return "de" if name.startswith(("de", "german")) else "en"


SPRACHE = _sprache_erkennen()


def _t(text: str, *werte) -> str:
    """Nutzertext in der gewählten Sprache, Platzhalter `{}` gefüllt."""
    vorlage = EN.get(text, text) if SPRACHE == "en" else text
    return vorlage.format(*werte) if werte else vorlage


# ------------------------------------------------------------------ Ausgabe
# Geführter Modus: Der Nutzer sieht Schritte mit laufender Zeit; jede technische
# Zeile geht nur ins Protokoll. Expertenmodus und Kommandozeile zeigen alles.
LEBENSZEICHEN_S = 60
LEBENSZEICHEN_TAKT_S = 5
STATUS_TAKT_S = 1


class _Ausgabe:
    """Leitet an die echte Ausgabe weiter, schreibt mit ins Protokoll, kann still sein."""

    def __init__(self, ziel, log=None, still: bool = False) -> None:
        self.ziel = ziel
        self.log = log
        self.still = still
        self.zuletzt = time.monotonic()
        self.sperre = threading.RLock()
        self.status: list | None = None  # [Name, Zusatz, Start] der laufenden Zeile

    def write(self, text: str) -> int:
        with self.sperre:
            if self.log:
                self.log.write(text)
            if self.still:
                return len(text)
            self.zuletzt = time.monotonic()
            return self.ziel.write(text)

    def sage(self, text: str) -> None:
        """Eine Zeile für den Nutzer, auch im stillen Modus."""
        with self.sperre:
            if self.log:
                self.log.write(text + "\n")
            if self.status:
                self.ziel.write("\r\x1b[K")
            self.ziel.write(text + "\n")
            self.ziel.flush()
            self.zuletzt = time.monotonic()
            self.zeichne()

    def zeichne(self, ende: str = "") -> None:
        """Die Statuszeile neu schreiben; `ende` schließt sie ab."""
        with self.sperre:
            if not self.status:
                return
            name, zusatz, start = self.status
            dauer = int(time.monotonic() - start)
            teile = [name, *([zusatz] if zusatz else []), f"{dauer // 60}:{dauer % 60:02d}"]
            zeichen = ende or "▸"
            self.ziel.write(f"\r    {zeichen} {' · '.join(teile)}\x1b[K" + ("\n" if ende else ""))
            self.ziel.flush()
            if ende and self.log:
                self.log.write(f"    {zeichen} {' · '.join(teile)}\n")
            self.zuletzt = time.monotonic()

    def __getattr__(self, name: str):
        return getattr(self.ziel, name)


def _aktuelle_ausgabe() -> _Ausgabe | None:
    return sys.stdout if isinstance(sys.stdout, _Ausgabe) else None


def sage(text: str = "") -> None:
    """Nutzerzeile: im geführten Modus sichtbar, sonst ein gewöhnliches print."""
    ausgabe = _aktuelle_ausgabe()
    if ausgabe:
        ausgabe.sage(text)
    else:
        print(text)


def fortschritt(zusatz: str) -> None:
    """Zusatz der laufenden Statuszeile setzen, etwa „Funktion 7 von 23“."""
    ausgabe = _aktuelle_ausgabe()
    if ausgabe and ausgabe.still and ausgabe.status:
        ausgabe.status[1] = zusatz
        ausgabe.zeichne()


@contextlib.contextmanager
def ausgabe(log_pfad: Path | None = None, still: bool = False):
    """Ausgabe für einen Lauf einrichten: Protokolldatei, still oder ausführlich, Wächter."""
    if _aktuelle_ausgabe():
        yield
        return
    log = log_pfad.open("a", encoding="utf-8") if log_pfad else None
    neue = _Ausgabe(sys.stdout, log, still)
    ende = threading.Event()
    start = time.monotonic()

    def wachen() -> None:
        takt = STATUS_TAKT_S if still else LEBENSZEICHEN_TAKT_S
        while not ende.wait(takt):
            if neue.still:
                neue.zeichne()
            elif time.monotonic() - neue.zuletzt >= LEBENSZEICHEN_S:
                minuten = int((time.monotonic() - start) // 60)
                print(f"      … {_t('läuft noch, seit {} min', minuten)}", flush=True)

    sys.stdout = neue
    waechter = threading.Thread(target=wachen, daemon=True)
    waechter.start()
    try:
        yield
    finally:
        ende.set()
        waechter.join()
        sys.stdout = neue.ziel
        if log:
            log.close()


def lebenszeichen():
    """Ohne Protokoll und ausführlich: nur das Lebenszeichen nach langer Stille."""
    return ausgabe()


# Je Anlage gesetzt von `run_host`; sammelt die Dauer jedes Schritts für den Bericht.
ETAPPEN: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "etappen", default=None
)
# Ebenso gesetzt: der Grund je abgebrochenem Schritt, damit er im Bericht steht.
ABBRUECHE: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar(
    "abbrueche", default=None
)
# Gesetzt von `_mit_protokoll`: die Kennungen aller Anlagen, auch der abgebrochenen.
ERSATZ: contextvars.ContextVar[list[tuple[bytes, bytes]] | None] = contextvars.ContextVar(
    "ersatz", default=None
)


@contextlib.contextmanager
def etappe(name: str, schuetzen: bool = True):
    """Ein sichtbarer Schritt mit laufender Zeit; geschützt, damit der Lauf weitergeht."""
    dauern = ETAPPEN.get()
    begonnen = time.monotonic()
    titel = _t(name)
    ausgabe_jetzt = _aktuelle_ausgabe()
    zeigen = bool(ausgabe_jetzt and ausgabe_jetzt.still)
    if zeigen:
        ausgabe_jetzt.status = [titel, "", time.monotonic()]
        ausgabe_jetzt.zeichne()
    try:
        yield
    except Exception as fehler:  # der Lauf wiegt mehr als der einzelne Schritt
        if not schuetzen:
            if zeigen:
                ausgabe_jetzt.zeichne("✗")
            raise
        print(f"    {name} abgebrochen: {type(fehler).__name__}: {fehler}")
        if (abbrueche := ABBRUECHE.get()) is not None:
            abbrueche[name] = f"{type(fehler).__name__}: {fehler}"[:200]
        if zeigen:
            ausgabe_jetzt.status[1] = _t("abgebrochen: {}", type(fehler).__name__)
            ausgabe_jetzt.zeichne("✗")
    else:
        if zeigen:
            ausgabe_jetzt.zeichne("✓")
    finally:
        if zeigen:
            ausgabe_jetzt.status = None
        if dauern is not None:
            dauern[name] = time.monotonic() - begonnen


# -------------------------------------------------------------------- Ablauf
def run_host(*args, **kwargs) -> dict:
    """Alle gewählten Aktionen für eine Anlage ausführen, mit Lebenszeichen."""
    token = ETAPPEN.set({})
    token_abbruch = ABBRUECHE.set({})
    try:
        with lebenszeichen():
            return _host_lauf(*args, **kwargs)
    finally:
        ETAPPEN.reset(token)
        ABBRUECHE.reset(token_abbruch)


def _ablegen(pfad: Path, inhalt, dateien: list[Path]) -> None:
    """Eine Ausgabedatei schreiben; ist sie gesperrt, fehlt sie im Abzug und der Lauf geht weiter.

    `inhalt` ist der JSON-Inhalt oder eine Funktion, die in den Pfad schreibt.
    """
    # Vor dem Schreiben gemerkt: Auch eine halbe Datei muss nach einem Abbruch geschwärzt werden.
    dateien.append(pfad)
    try:
        if callable(inhalt):
            inhalt(pfad)
        else:
            pfad.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False), encoding="utf-8")
    except PermissionError:
        dateien.remove(pfad)
        sage(f"    ✗ {_t('{} ist in einem anderen Programm geöffnet.', pfad.name)}")
        sage(f"      {_t('Die Datei fehlt in diesem Abzug.')}")


def _host_lauf(
    host: str,
    password: str,
    actions: set[str],
    out_dir: Path,
    workers: int,
    username: str = USERNAME,
) -> dict:
    """Alle gewählten Aktionen für eine Anlage ausführen."""
    sage(f"\n  {_t('Anlage {}', host)}")
    if not reachable(host):
        sage(f"    ✗ {_t('Port 80 antwortet nicht')}")
        return {"host": host, "ok": False}

    if not _ensure_dir(out_dir):
        return {"host": host, "ok": False}

    probe = Probe(host, password, workers, username)
    started = time.monotonic()

    structure, status = probe.lookup("/1")
    if status != 200 or not isinstance(structure, list):
        sage(f"    ✗ {_t('Struktur lesen')} · {struktur_hinweis(status, structure)}")
        return {"host": host, "ok": False}

    roh, structure = structure, _brauchbare_struktur(structure)
    nodes = len(structure)
    offen = [f for n in structure for f in n.get("functions", []) if not f.get("lock")]
    fcts = sum(1 for f in offen if f.get("fctType", -1) >= 0)
    nvs = sum(1 for f in offen if f.get("fctType", -1) < 0)
    print(f"    {nodes} Knoten, {fcts} nutzbare Funktionen, {nvs} LON-Adressräume")
    if (laufende := _aktuelle_ausgabe()) and laufende.still:
        sage(f"    ✓ {_t('Struktur lesen')} · {_t('{} Regler', nodes)}")
    for node in structure:
        msg = node.get("FE01msg")
        print(
            f"      Knoten {node.get('nodeId')!s:>3}  {str(node.get('name'))[:18]:<18} {msg or ''}"
        )

    written: list[Path] = []
    menus: dict = {}
    ersatz: list[tuple[bytes, bytes]] = []
    try:
        _schritte(probe, structure, actions, out_dir, written, menus)
        if "structure" in actions:
            _ablegen(out_dir / f"{safe_name(host)}_structure.json", roh, written)
    except BaseException:
        probe.stumm = True  # laufende Threads fragen nicht weiter
        sage(f"    {_t('Die bisher gelesenen Dateien werden geschwärzt …')}")
        raise
    finally:
        # Auch nach Strg+C oder einem Fehler bleibt nichts Ungeschwärztes auf der Platte.
        written = [p for p in written if p.is_file()]
        ersatz = _ersatzpaare(written, structure, menus)
        if (gesammelt := ERSATZ.get()) is not None:
            gesammelt += ersatz
        _ersetzen(written, ersatz)
    seconds = time.monotonic() - started
    total = sum(len(f["datapoints"]) for f in menus.get("functions", []))
    print(f"    fertig: {total} Datenpunkte, {probe.requests} Requests, {seconds:.1f} s")
    sage(f"    {_t('Seriennummer, Netzangaben und Knotenkennungen sind geschwärzt.')}")
    for path in written:
        print(f"      -> {path}")

    if probe.stumm:
        sage(f"    ✗ {_t(VERSTUMMT)}")
    return {
        "host": host,
        "ok": True,
        "datapoints": total,
        "requests": probe.requests,
        "seconds": seconds,
        "files": [str(p) for p in written],
        "ersatz": ersatz,
        "hinweis": _t(VERSTUMMT) if probe.stumm else "",
    }


VERSTUMMT = "Die Steuerung antwortet nicht mehr. Der Abzug endet an dieser Stelle."


def _schritte(
    probe: Probe,
    structure: list,
    actions: set[str],
    out_dir: Path,
    written: list[Path],
    menus: dict,
) -> None:
    """Die gewählten Schritte ausführen; `written` und `menus` füllen sich dabei.

    So kennt der Aufrufer auch nach einem Abbruch die Dateien und ihre Kennungen.
    """
    started = time.monotonic()
    stem = safe_name(probe.host)
    objects = None

    def dran(*namen: str) -> bool:
        """Ob einer der Schritte gewählt ist und die Steuerung noch antwortet."""
        return not probe.stumm and not actions.isdisjoint(namen)

    if actions & {"menus", "objects", "compare", "report", "diag", "nv", "vergleich", "einzeln"}:
        print("    Menü-Ebenen werden gelesen …")
        with etappe("Datenpunkte lesen", schuetzen=False):
            menus.update(fetch_menus(probe, structure))
            gelesen = sum(len(f["datapoints"]) for f in menus["functions"])
            fortschritt(_t("{} Datenpunkte", gelesen))
        for fct in menus["functions"]:
            if not fct.get("ungemeldet"):
                continue
            anzahl = len(fct["datapoints"])
            befund = f"{anzahl} Datenpunkte" if anzahl else f"HTTP {fct['root_status']}"
            print(f"      {fct['prefix']} nicht in der Struktur gemeldet: {befund}")
        _ablegen(out_dir / f"{stem}_menus.json", menus, written)
        _ablegen(out_dir / f"{stem}_datenpunkte.csv", lambda p: write_csv(p, menus), written)

    if menus and dran("objects", "report"):
        with etappe("Zeitprogramme"):
            print("    Zeitprogramme werden gelesen …")
            objects = fetch_objects(probe, menus)
            if objects:
                _ablegen(out_dir / f"{stem}_objekte.json", objects, written)

    nv = None
    if menus and dran("einzeln"):
        with etappe("Einzelabruf"):
            ziele = einzelziele(menus)
            print(f"    {len(ziele)} Adressen außerhalb der Menüs werden einzeln gelesen …")
            einzeln = hole_einzelwerte(probe, ziele)
            _ablegen(out_dir / f"{stem}_einzeln.json", einzeln, written)

    if menus and dran("nv", "vergleich"):
        with etappe("LON-Netzwerkvariablen"):
            print("    LON-Netzwerkvariablen: Adressform wird gesucht …")
            nv = suche_nv_werte(probe, menus)
            _ablegen(out_dir / f"{stem}_nv.json", nv, written)

    if menus and nv and "vergleich" in actions:
        with etappe("LON gegen OID"):
            print("    LON gegen OID …")
            ergebnis = vergleich_lon_oid(menus, nv)
            print(
                f"    {len(ergebnis['ohne_oid'])} LON-Werte ohne OID-Entsprechung, "
                f"{len(ergebnis['mit_oid'])} mit"
            )
            for eintrag in ergebnis["ohne_oid"][:15]:
                print(
                    f"      {str(eintrag['nvName'])[:30]:32} {eintrag['unit']:6} {eintrag['value']}"
                )
            _ablegen(out_dir / f"{stem}_vergleich.json", ergebnis, written)

    if dran("endpunkte"):
        with etappe("Endpunktsuche"):
            print("    Endpunkte der Steuerung werden aufgezählt …")
            punkte = suche_endpunkte(probe)
            _ablegen(out_dir / f"{stem}_endpunkte.json", punkte, written)

    if dran("vollabzug"):
        with etappe("Vollabzug"):
            print("    Vollabzug /api/1.0/datapoints wird gelesen …")
            abzug = hole_vollabzug(probe)
            _ablegen(abzugsname(out_dir, stem, abzug), abzug, written)

    if dran("stapel"):
        with etappe("Stapelabruf"):
            print("    Stapelabruf gegen Einzelabrufe …")
            # Adressen dieser Anlage statt einer gepflegten Liste: Der
            # Zwischenspeicher nennt nur, was es hier wirklich gibt.
            vorrat, _status = probe.get(f"{probe.base}/api/1.0/datapoints")
            kandidaten = [
                str(e["OID"])
                for e in (vorrat if isinstance(vorrat, list) else [])
                if isinstance(e, dict) and e.get("OID")
            ][:STAPEL_PROBE]
            if not kandidaten:
                print("    keine Adressen für die Messung gefunden")
            else:
                messung = miss_stapelabruf(probe, kandidaten)
                _ablegen(out_dir / f"{stem}_stapel.json", messung, written)

    if dran("stoerspeicher"):
        with etappe("Störspeichersuche"):
            print("    Störspeicher wird über den SOAP-Dienst gesucht …")
            speicher = suche_stoerspeicher(probe, structure)
            _ablegen(out_dir / f"{stem}_stoerspeicher.json", speicher, written)

    if dran("statisch"):
        with etappe("Statische Navigation"):
            print("    Statische Navigationseinträge werden gesucht …")
            statisch = suche_statisch(probe, structure)
            _ablegen(out_dir / f"{stem}_statisch.json", statisch, written)

    if dran("texte"):
        with etappe("Namensdateien"):
            print("    Namensdateien werden gesucht …")
            written.extend(run_texte(probe, out_dir, stem))

    if menus and dran("diag"):
        with etappe("Nachlade-Varianten"):
            print("    Nachlade-Varianten werden getestet …")
            findings = run_diagnose(probe, menus)
            if findings:
                _ablegen(out_dir / f"{stem}_seitenmodus.json", findings, written)

    seconds = time.monotonic() - started

    if menus and "compare" in actions:
        with etappe("Gegenprobe"):
            for row in compare(menus):
                print(vergleichszeile(row))

    if menus and "report" in actions:
        with etappe("Bericht"):
            stats = {
                "requests": probe.requests,
                "seconds": seconds,
                "etappen": ETAPPEN.get() or {},
                "abbrueche": ABBRUECHE.get() or {},
                "hinweis": VERSTUMMT if probe.stumm else "",
            }
            _ablegen(
                out_dir / f"{stem}_bericht.md",
                lambda p: write_report(p, menus, objects or {}, stats),
                written,
            )


TEXTDATEIEN = (
    "/VarIdentTexte_de.xml",
    "/config/VarIdentTexte_de.xml",
    "/VarIdentTexte.xml",
    "/EbenenTexte_de.xml",
    "/config/EbenenTexte_de.xml",
    "/api/1.0/VarIdentTexte_de.xml",
)


def run_texte(probe: Probe, out_dir: Path, stem: str) -> list:
    """Suchen, ob die Anlage ihre Namensdateien selbst ausliefert.

    Die Steuerungen tragen die Klartextnamen aller Datenpunkte als XML mit
    sich. Findet sich die Datei, können Namen direkt vom Gerät kommen statt
    aus einer mitgelieferten Datenbank.
    """
    gefunden = []
    for pfad in TEXTDATEIEN:
        url = f"{probe.base}{pfad}"
        inhalt, status, fehler = probe.roh(url)
        if fehler:
            print(f"      {pfad:<32} Fehler: {fehler}")
            continue
        marker = " <== gefunden" if status == 200 and len(inhalt) > 200 else ""
        print(f"      {pfad:<32} HTTP {status}, {len(inhalt)} Bytes{marker}")
        if marker:
            ziel = out_dir / f"{stem}{pfad.replace('/', '_')}"
            _ablegen(ziel, functools.partial(Path.write_bytes, data=inhalt), gefunden)
    if not gefunden:
        print("    Die Anlage liefert keine Namensdatei aus.")
    return gefunden


ACTIONS = {
    "1": ("structure", "Anlagenstruktur (Knoten, Funktionen, Meldungen)"),
    "2": ("menus", "Menü-Ebenen und alle Datenpunkte (JSON + CSV)"),
    "3": ("objects", "Zeitprogramme / strukturierte Objekte"),
    "4": ("compare", "Abgleich mit der Geräte-Datenbank"),
    "5": ("report", "Markdown-Bericht je Anlage"),
    "6": ("diag", "Test: wie lassen sich Menüs mit über 10 Datenpunkten nachladen"),
    "7": ("texte", "Test: liefert die Anlage ihre Datenpunktnamen als Datei"),
    "8": ("statisch", "Suche: statische Navigationseinträge (Störspeicher, Sonderzeitprogramm)"),
    "9": ("stoerspeicher", "Suche: Störspeicher über den SOAP-Dienst der Steuerung"),
    "10": ("endpunkte", "Aufzählen: welche Endpunkte die Steuerung überhaupt kennt"),
    "11": ("nv", "Test: wie sich der Wert einer LON-Netzwerkvariablen lesen lässt"),
    "12": ("vollabzug", "Vollabzug: alle Datenpunkte über /api/1.0/datapoints"),
    "13": ("vergleich", "Vergleich: liefern LON-Werte etwas, das es als OID nicht gibt"),
    "14": ("stapel", "Messung: liest /api/1.0/datapoints?OID= mehrere Adressen auf einmal"),
    "15": (
        "einzeln",
        "Einzelabruf: Adressen außerhalb der Menüs (Herstellerdaten, Zusatzadressen)",
    ),
}


def _fassung() -> str:
    """Fassung von HeatNexus, aus der die Sonde stammt."""
    manifest = Path(__file__).resolve().parent.parent / "custom_components/heatnexus/manifest.json"
    daten = _json_oder_none(manifest)
    return str(daten.get("version", "?")) if isinstance(daten, dict) else "?"


def _anlagen_erfragen(out_dir: Path) -> list[str]:
    """IP-Adressen abfragen; die zuletzt verwendeten werden angeboten."""
    hosts_file = out_dir / HOSTS_FILE
    stored = []
    if hosts_file.exists():
        stored = _split_hosts(hosts_file.read_text(encoding="utf-8"))
        stored = [h for h in stored if not h.startswith("<")]
    hosts: list[str] = []
    if stored:
        sage(f"\n  {_t('Zuletzt verwendet: {}', ', '.join(stored))}")
        answer = input("  " + _t("Diese Anlagen verwenden? [J/n] oder neue IP-Adressen eingeben: "))
        answer = answer.strip()
        hosts = stored if answer.lower() in ("", "j", "ja", "y", "yes") else _split_hosts(answer)
    else:
        sage(f"\n  {_t('IP-Adressen der Anlagen (mehrere durch Komma oder Leerzeichen trennen)')}")
    while not hosts:
        hosts = _split_hosts(input("  " + _t("IP-Adresse(n): ")))
    sage(f"\n  {_t('Erreichbarkeit')}")
    for host in hosts:
        if reachable(host):
            sage(f"    ✓ {host:<16} {_t('erreichbar')}")
        else:
            sage(f"    ✗ {host:<16} {_t('keine Antwort')}")
    return hosts


def _passwoerter_erfragen(hosts: list[str]) -> dict[str, str]:
    """Ein Passwort für alle oder je Anlage, verdeckt eingegeben."""
    same = True
    if len(hosts) > 1:
        antwort = input("\n  " + _t("Gleiches Passwort für alle Anlagen? [J/n] ")).strip().lower()
        same = antwort not in ("n", "nein", "no")
    if same:
        pw = os.environ.get("HEATNEXUS_PW") or getpass.getpass(
            "\n  " + _t("Passwort der Anlage (Eingabe bleibt verdeckt): ")
        )
        return dict.fromkeys(hosts, pw)
    return {h: getpass.getpass("  " + _t("Passwort für {}: ", h)) for h in hosts}


def _aktionen_erfragen() -> set[str]:
    """Expertenmodus: einzelne Aktionen wählen."""
    print("\nWas soll gemacht werden?")
    for key, (_, label) in ACTIONS.items():
        print(f"  {key}) {label}")
    print("  a) alles")
    choice = input("Auswahl (z. B. 2,4,5 oder a) [a]: ").strip().lower() or "a"
    if choice == "a":
        return {name for name, _ in ACTIONS.values()}
    return {ACTIONS[c][0] for c in (x.strip() for x in choice.split(",")) if c in ACTIONS}


def _modus_erfragen() -> str:
    """Geführter Modus: Vorgabe ist die Automatik, REST oder Modbus nur auf Wunsch."""
    print("\n" + _t("Wie soll die Anlage ausgelesen werden?"))
    print("  1) " + _t("Automatisch: REST über Port 80, sonst Modbus über Port 502 (empfohlen)"))
    print("  2) " + _t("Nur REST über Port 80 (braucht das Service-Passwort)"))
    print("  3) " + _t("Nur Modbus TCP über Port 502 (ohne Passwort)"))
    wahl = input(_t("Auswahl [1]: ")).strip() or "1"
    return {"1": "auto", "2": "rest", "3": "modbus"}.get(wahl, "auto")


def _empfehlung_zeigen() -> None:
    sage()
    sage(f"  {_t('Empfehlung: HeatNexus in Home Assistant für die Dauer des Laufs deaktivieren.')}")
    sage(f"  {_t('Die Steuerung beantwortet nur eine Anfrage nach der anderen. Mit beiden')}")
    sage(f"  {_t('gleichzeitig dauert der Lauf länger, und einzelne Abfragen können ausfallen.')}")
    sage(f"  {_t('Der Lauf dauert je nach Anlage 15 bis 40 Minuten, manchmal länger.')}")


def _abzug_packen(
    out_dir: Path,
    dateien: list[Path],
    staemme: dict[str, str],
    paare: list[tuple[bytes, bytes]],
) -> Path:
    """Die Dateien dieses Laufs als ZIP neben den Zielordner legen.

    `staemme` benennt sie im Archiv um. Geschwärzt wird beim Packen noch einmal, weil eine
    gesperrte Datei auf der Platte bleibt, wie sie ist.
    """
    ziel = out_dir.absolute().parent / f"heatnexus-abzug-{dt.datetime.now():%Y-%m-%d-%H%M}.zip"
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as zip_datei:
        for datei in dateien:
            if inhalt := _rohbytes(datei):
                name = datei.name
                for alt, neu in staemme.items():
                    if name.startswith(f"{alt}_"):
                        name = neu + name[len(alt) :]
                zip_datei.writestr(f"{out_dir.name}/{name}", _geschwaerzt(inhalt, paare))
            elif datei.is_file():
                sage(f"  ✗ {datei.name}: {_t('Die Datei fehlt in diesem Abzug.')}")
    return ziel


def _im_explorer_zeigen(datei: Path) -> None:
    """Unter Windows den Explorer mit markierter Datei öffnen; sonst nichts."""
    if os.name != "nt":
        return
    with contextlib.suppress(OSError):
        subprocess.Popen(["explorer", "/select,", str(datei)])


def _ordner_paare(out_dir: Path) -> list[tuple[bytes, bytes]]:
    """Der eigene Ordner verrät den Rechner; in JSON und Fehlertexten stehen Backslashes doppelt."""
    formen = {
        str(pfad).replace("\\", "\\" * anzahl)
        for pfad in (out_dir.resolve(), out_dir.absolute())
        for anzahl in (4, 2, 1)
    }
    name = out_dir.resolve().name.encode()
    return [(form.encode(), name) for form in sorted(formen, key=len, reverse=True)]


def _abschluss(results: list[dict], out_dir: Path, log: Path, zeigen: bool = True) -> int:
    """Voller Lauf: Ergebnis je Anlage, ZIP packen und auf Wunsch im Explorer zeigen."""
    sage()
    gut = [r for r in results if r.get("ok")]
    for res in results:
        if res.get("ok"):
            dauer = int(res["seconds"])
            sage(
                f"  ✓ {res['host']:<16} {_t('{} Datenpunkte', res['datapoints'])} · "
                f"{dauer // 60}:{dauer % 60:02d}"
            )
            if res.get("hinweis"):
                sage(f"    {res['hinweis']}")
        else:
            hinweis = f": {res['hinweis']}" if res.get("hinweis") else ""
            sage(f"  ✗ {res['host']:<16} {_t('fehlgeschlagen')}{hinweis}")
    if not gut:
        sage(f"\n  {_t('Keine Anlage ließ sich auslesen.')}")
        return 1
    # Das Protokoll nennt Antworten der Anlage; es bekommt den Ersatz aller Anlagen.
    # Auch eine gescheiterte Anlage steht mit ihrer Adresse darin.
    staemme = {safe_name(r["host"]): f"anlage{n}" for n, r in enumerate(gut, start=1)}
    paare = [
        *_ordner_paare(out_dir),
        *((alt.encode(), neu.encode()) for alt, neu in staemme.items()),
        *(paar for r in gut for paar in r.get("ersatz", [])),
        *_adress_paare([r["host"] for r in results]),
    ]
    _ersetzen([log], paare)
    dateien = [Path(f) for r in gut for f in r.get("files", [])] + [log]
    zip_datei = _abzug_packen(out_dir, dateien, staemme, paare)
    sage(f"\n  ✓ {_t('Fertig.')} {_t('Die Datei liegt bereit:')}")
    sage(f"    {zip_datei}")
    sage(f"  {_t('Hänge sie an dein Issue auf GitHub an.')}")
    sage(f"  {_t('Die ZIP enthält auch die Namen der Heizkreise.')}")
    if zeigen:
        _im_explorer_zeigen(zip_datei)
    return 0


def _zusammenfassung_ausfuehrlich(results: list[dict], out_dir: Path) -> None:
    print("\n" + "=" * 64)
    print(" Zusammenfassung")
    print("=" * 64)
    for res in results:
        if res.get("ok"):
            print(
                f"  {res['host']:<16} {res['datapoints']:>4} Datenpunkte  "
                f"{res['requests']:>4} Anfragen  {res['seconds']:.1f} s"
            )
        else:
            print(f"  {res['host']:<16} fehlgeschlagen")
    print(f"\nDateien liegen in: {out_dir.resolve()}")


def _gefuehrt_lauf(
    modus: str,
    hosts: list[str],
    actions: set[str],
    out_dir: Path,
    passwords: dict[str, str],
    wege: tuple[list[str], list[str]] | None = None,
) -> list[dict]:
    """Den gewählten Weg je Anlage ausführen; `passwords` ist vorab erfragt."""
    if modus == "modbus":
        return [_modbus_host_lauf(host, out_dir) for host in hosts]
    if modus == "auto":
        return auto_befehl(hosts, out_dir, lambda h: passwords.get(h, ""), actions, wege=wege)
    return [run_host(h, passwords[h], actions, out_dir, DEFAULT_WORKERS) for h in hosts]


def _gefuehrt_passwoerter(
    modus: str, hosts: list[str], wege: tuple[list[str], list[str]] | None = None
) -> dict[str, str]:
    """Passwörter vor der Ausgabeumleitung erfragen – nur, wenn REST drankommt."""
    if modus == "rest":
        return _passwoerter_erfragen(hosts)
    if modus == "auto" and (rest := (wege or _auto_wege(hosts))[0]):
        return _passwoerter_erfragen(rest)
    return {}


def _mit_protokoll(out_dir: Path, hosts: list[str], lauf, still: bool) -> tuple[list[dict], Path]:
    """Einen vollen Lauf mitschreiben; nach einem Abbruch wird das Protokoll geschwärzt."""
    log = out_dir / "sonde.log"
    try:
        log.unlink(missing_ok=True)
    except OSError:  # das alte Protokoll ist noch geöffnet
        log = out_dir / f"sonde-{dt.datetime.now():%H%M%S}.log"
    ersatz: list[tuple[bytes, bytes]] = []
    token = ERSATZ.set(ersatz)
    try:
        with ausgabe(log, still=still):
            return lauf(), log
    except BaseException:
        _ersetzen([log], [*_ordner_paare(out_dir), *ersatz, *_adress_paare(hosts)])
        raise
    finally:
        ERSATZ.reset(token)


def interactive(out_default: str = "probe", experte: bool = False) -> int:
    """Geführter Modus; im Expertenmodus mit Auswahl der Aktionen und des Zielordners."""
    # `probe.cmd` zeigt einen eigenen Kopf und setzt dafür diese Variable.
    if not os.environ.get("HEATNEXUS_KOPF_GEZEIGT"):
        print("=" * 64)
        print(" HeatNexus – Anlagen-Sonde")
        print("=" * 64)
    sage(f"  {_t('Fassung {}', _fassung())}")

    out_dir = zielordner(out_default)
    hosts = _anlagen_erfragen(out_dir)
    modus = _modus_erfragen()
    actions = {name for name, _ in ACTIONS.values()}
    if experte and modus != "modbus":
        actions = _aktionen_erfragen()
        if not actions:
            print(_t("Keine gültige Auswahl."))
            return 1
    if experte:
        while True:
            out_dir = Path(input(f"Zielordner [{out_default}]: ").strip() or out_default)
            if _ensure_dir(out_dir):
                break
    elif not _ensure_dir(out_dir):
        return 1
    # Erreichbarkeit einmal prüfen: Passwortfrage und Lauf folgen demselben Ergebnis.
    wege = _auto_wege(hosts) if modus == "auto" else None
    passwords = _gefuehrt_passwoerter(modus, hosts, wege)
    _empfehlung_zeigen()

    with contextlib.suppress(OSError):  # nur der Vorschlag für den nächsten Lauf
        (out_dir / HOSTS_FILE).write_text("\n".join(hosts) + "\n", encoding="utf-8")
    results, log = _mit_protokoll(
        out_dir,
        hosts,
        lambda: _gefuehrt_lauf(modus, hosts, actions, out_dir, passwords, wege),
        still=not experte,
    )
    if experte:
        _zusammenfassung_ausfuehrlich(results, out_dir)
        return 0
    return _abschluss(results, out_dir, log)


def _split_hosts(text: str) -> list[str]:
    """Adressen trennen; aus einer kopierten Webadresse bleibt nur Name oder IP samt Port."""
    teile = (re.sub(r"^\w+://", "", h) for h in text.replace(",", " ").split())
    return [h for teil in teile if (h := re.split(r"[/?#]", teil)[0].rpartition("@")[2])]


def _ensure_dir(path: Path) -> bool:
    """Zielordner anlegen; bei Problemen verständlich melden."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe_file = path / ".schreibtest"
        probe_file.write_text("", encoding="utf-8")
        probe_file.unlink()
        return True
    except OSError as err:
        print(f"    Zielordner nicht nutzbar ({err.strerror or err}). Bitte anderen Pfad angeben.")
        return False


# ------------------------------------------------------------------- Modbus
# Zweiter Leseweg für Anlagen, deren Bediengerät nur über Modbus TCP (Port 502)
# erreichbar ist. Nur lesen (FC3/FC4); Schreiben und Register-Mapping bleiben aus.
MODBUS_PORT = 502
MODBUS_TIMEOUT = 5.0
MODBUS_BASIS_SCHRITT = 1000
MODBUS_BASIS_MAX = 63  # Basen 0, 1000, … 63000
MODBUS_OFFSET_MAX = 251  # je Basis die Offsets 0–251 abtasten
MODBUS_VERSION_OFFSET = 250  # Softwareversion, bei allen Klassen an fctId 0 belegt
MODBUS_FC_LESEN = (3, 4)  # Read Holding / Read Input Registers, gleiche Logik
# Signaturoffset je Geräteklasse: nur diese Klasse führt ihn (aus der
# Registertabelle der Firmware ausgezählt). Eine Antwort ≠ 02 belegt die Klasse.
MODBUS_SIGNATUREN = {126: "2016", 50: "2102", 120: "1415", 141: "2009", 163: "2014"}
MODBUS_AUSNAHMETEXT = {
    1: "unzulässige Funktion",
    2: "unzulässige Adresse",
    3: "unzulässiger Wert",
    4: "Gerät antwortet nicht",
}


class ModbusLeser:
    """Minimaler Modbus-TCP-Leser aus der Standardbibliothek. Nur FC3/FC4.

    Liest je Anfrage genau ein Register und gibt Wert, Modbus-Ausnahme oder
    Transportfehler als `dict` zurück. Kein Schreiben: `lese` weist jeden
    Funktionscode außer 3 und 4 ab, bevor etwas das Netz erreicht.
    """

    def __init__(self, host: str, port: int | None = None, timeout: float = MODBUS_TIMEOUT) -> None:
        """Ziel merken; „ip" oder „ip:port" sind erlaubt, ohne Port gilt 502."""
        name, _, p = host.partition(":")
        self.host = name
        self.port = int(p) if p else (port or MODBUS_PORT)
        self.timeout = timeout
        self.anfragen = 0
        self.antworten = 0
        self._sock: socket.socket | None = None
        self._tid = 0

    def __enter__(self) -> ModbusLeser:
        """Verbindung zum Modbus-Server öffnen."""
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._sock.settimeout(self.timeout)
        return self

    def __exit__(self, *_: object) -> None:
        """Verbindung schließen."""
        if self._sock is not None:
            with contextlib.suppress(OSError):
                self._sock.close()
        self._sock = None

    def lese(self, adresse: int, fc: int = 3) -> dict:
        """Ein Register lesen (FC3/FC4). Wert, Ausnahme oder Fehler je Register."""
        if fc not in MODBUS_FC_LESEN:
            raise ValueError(f"nur Lesefunktionen erlaubt, nicht FC{fc}")
        self.anfragen += 1
        eintrag: dict = {"adresse": adresse, "fc": fc}
        try:
            art, inhalt = self._frage(fc, adresse)
        except (OSError, struct.error, IndexError) as fehler:
            eintrag["fehler"] = f"{type(fehler).__name__}: {fehler}"
            return eintrag
        self.antworten += 1
        if art == "ausnahme":
            eintrag["ausnahme"] = inhalt
            return eintrag
        eintrag["roh"] = inhalt
        eintrag["wert"] = inhalt - 0x10000 if inhalt >= 0x8000 else inhalt
        return eintrag

    def _frage(self, fc: int, adresse: int) -> tuple[str, int]:
        """Einen Rahmen senden und die Antwort zerlegen: Registerwort oder Ausnahmecode."""
        if self._sock is None:
            raise OSError("keine Verbindung")
        self._tid = (self._tid + 1) % 0x10000
        pdu = struct.pack(">BHH", fc, adresse, 1)
        self._sock.sendall(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, 0) + pdu)
        # Eine verspätete Antwort auf eine abgelaufene Anfrage trägt eine ältere
        # Kennung. Sie wird verworfen, sonst landet ihr Wert beim falschen Register.
        while True:
            kopf = self._genau(7)
            tid, _proto, laenge, _unit = struct.unpack(">HHHB", kopf)
            rumpf = self._genau(laenge - 1)
            if tid == self._tid:
                break
        if rumpf[0] == fc | 0x80:
            return ("ausnahme", rumpf[1])
        return ("wert", struct.unpack(">H", rumpf[2:4])[0])

    def _genau(self, anzahl: int) -> bytes:
        """Genau so viele Bytes lesen, wie der Rahmen angibt."""
        teile = b""
        while len(teile) < anzahl:
            stueck = self._sock.recv(anzahl - len(teile))  # type: ignore[union-attr]
            if not stueck:
                raise OSError("Verbindung vom Modbus-Server geschlossen")
            teile += stueck
        return teile


def _modbus_belegt(eintrag: dict) -> bool:
    """Ob an der Adresse ein Modul mit Registertabelle sitzt: Antwort ≠ 02, kein Fehler."""
    return "fehler" not in eintrag and eintrag.get("ausnahme") != 2


def _modbus_lage(eintrag: dict) -> str:
    """Knappe Beschreibung einer Registerantwort für die Übersicht."""
    if "fehler" in eintrag:
        return eintrag["fehler"]
    if "ausnahme" in eintrag:
        code = eintrag["ausnahme"]
        return f"Ausnahme {code:02d} ({MODBUS_AUSNAHMETEXT.get(code, '?')})"
    return f"Wert {eintrag['wert']}"


def _modbus_basen() -> list[int]:
    """Alle abzutastenden Basen: 0, 1000, … bis MODBUS_BASIS_MAX · 1000."""
    return list(range(0, (MODBUS_BASIS_MAX + 1) * MODBUS_BASIS_SCHRITT, MODBUS_BASIS_SCHRITT))


def modbus_basen_suchen(leser: ModbusLeser, basen, melden=print) -> list[int]:
    """Belegte Basen finden: je Basis den Versionsoffset lesen, Antwort ≠ 02 zählt."""
    gefunden = []
    for basis in basen:
        eintrag = leser.lese(basis + MODBUS_VERSION_OFFSET, fc=3)
        if "fehler" in eintrag:
            melden(f"    Basis {basis}: {eintrag['fehler']}")
            continue
        if _modbus_belegt(eintrag):
            gefunden.append(basis)
            melden(f"    Basis {basis}: belegt ({_modbus_lage(eintrag)})")
    return gefunden


def modbus_klasse_bestimmen(leser: ModbusLeser, basis: int, melden=print) -> str | None:
    """Geräteklasse über die Signaturoffsets bestimmen; erste Antwort ≠ 02 entscheidet."""
    for offset, klasse in MODBUS_SIGNATUREN.items():
        if _modbus_belegt(leser.lese(basis + offset, fc=3)):
            melden(f"    Basis {basis}: Klasse {klasse} (Signaturoffset {offset})")
            return klasse
    return None


def modbus_basis_lesen(leser: ModbusLeser, basis: int, offsets, melden=print) -> list[dict]:
    """Je Offset ein Register einzeln lesen und Basis und Offset festhalten.

    Einzeln, nicht im Block: Ein Register mit Wert „-" (fehlender Fühler) lässt
    sonst die ganze Blockanfrage mit Ausnahme 03 scheitern.
    """
    register = [
        {"basis": basis, "offset": offset, **leser.lese(basis + offset, fc=3)} for offset in offsets
    ]
    belegt = sum(1 for r in register if _modbus_belegt(r))
    melden(f"    Basis {basis}: {belegt} belegte Register von {len(register)}")
    return register


def modbus_abtasten(leser: ModbusLeser, basen=None, offsets=None, melden=print) -> dict:
    """Alle Basen abtasten und je belegter Basis Klasse und Register festhalten."""
    basen = _modbus_basen() if basen is None else list(basen)
    offsets = list(range(MODBUS_OFFSET_MAX + 1)) if offsets is None else list(offsets)
    melden(f"    {len(basen)} Basen werden auf Offset {MODBUS_VERSION_OFFSET} abgetastet …")
    gefunden = modbus_basen_suchen(leser, basen, melden)
    if not gefunden:
        melden("    Keine belegte Basis gefunden.")
    module = []
    for basis in gefunden:
        klasse = modbus_klasse_bestimmen(leser, basis, melden)
        register = modbus_basis_lesen(leser, basis, offsets, melden)
        module.append({"basis": basis, "klasse": klasse, "register": register})
    return {
        "verfahren": "nur lesen (FC3), ein Register je Anfrage",
        "basen_abgetastet": basen,
        "basen_belegt": gefunden,
        "module": module,
    }


def _modbus_uebersicht(befund: dict, pfad: Path) -> None:
    """Knappe Übersicht je Modul als Textdatei ablegen."""
    zeilen = ["# Modbus-Abtastung", "", f"Basen belegt: {befund['basen_belegt'] or 'keine'}", ""]
    for modul in befund["module"]:
        belegt = [r for r in modul["register"] if _modbus_belegt(r)]
        zeilen.append(f"## Basis {modul['basis']} — Klasse {modul['klasse'] or 'unbekannt'}")
        zeilen.append(f"{len(belegt)} belegte Register von {len(modul['register'])}")
        zeilen += [f"  Offset {r['offset']:>3}: {_modbus_lage(r)}" for r in belegt]
        zeilen.append("")
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def _modbus_belegt_zahl(befund: dict) -> int:
    """Anzahl der belegten Register über alle Module."""
    return sum(1 for m in befund["module"] for r in m["register"] if _modbus_belegt(r))


def _modbus_host_lauf(host: str, out_dir: Path) -> dict:
    """Eine Anlage über Modbus abtasten, Dateien ablegen; Ergebnis wie `run_host`."""
    ziel = host if ":" in host else f"{host}:{MODBUS_PORT}"
    print(f"\n  Anlage {host} über Modbus TCP ({ziel})")
    started = time.monotonic()
    try:
        with ModbusLeser(host) as leser:
            befund = modbus_abtasten(leser)
            anfragen, antworten = leser.anfragen, leser.antworten
    except OSError as fehler:
        print(f"    ✗ keine Verbindung: {fehler}")
        return {"host": host, "ok": False, "weg": "modbus"}
    if not antworten:
        # Die Verbindung stand, aber keine Anfrage kam durch; ohne Antwort entsteht kein Abzug.
        hinweis = _t("keine Modbus-Antwort auf Port {}. Adresse und Netzweg prüfen.", MODBUS_PORT)
        print(f"    ✗ {hinweis}")
        return {"host": host, "ok": False, "weg": "modbus", "hinweis": hinweis}
    stem = safe_name(host)
    dateien: list[Path] = []
    _ablegen(out_dir / f"{stem}_modbus.json", befund, dateien)
    uebersicht = out_dir / f"{stem}_modbus-uebersicht.md"
    _ablegen(uebersicht, functools.partial(_modbus_uebersicht, befund), dateien)
    belegt = _modbus_belegt_zahl(befund)
    print(f"    {len(befund['basen_belegt'])} belegte Basen, {belegt} belegte Register")
    for p in dateien:
        print(f"      -> {p}")
    return {
        "host": host,
        "ok": True,
        "weg": "modbus",
        "datapoints": belegt,
        "requests": anfragen,
        "seconds": time.monotonic() - started,
        "files": [str(p) for p in dateien],
        # Der Dateiname nennt die Adresse nicht im Inhalt, das Protokoll schon.
        "ersatz": [(host.encode(), b"<ip>")],
    }


def modbus_befehl(hosts: list[str], out_dir: Path) -> int:
    """Unterbefehl `modbus`: jede Anlage über Modbus TCP (Port 502) rein lesend abtasten."""
    if not _ensure_dir(out_dir):
        return 1
    ergebnisse = [_modbus_host_lauf(host, out_dir) for host in hosts]
    return 0 if all(r["ok"] for r in ergebnisse) else 1


def _auto_wege(hosts: list[str]) -> tuple[list[str], list[str]]:
    """Je Anlage den Weg wählen: REST, wenn Port 80 antwortet, sonst Modbus."""
    rest, modbus = [], []
    for host in hosts:
        (rest if reachable(host) else modbus).append(host)
    return rest, modbus


def auto_befehl(
    hosts: list[str],
    out_dir: Path,
    passwort_holen,
    actions: set[str] | None = None,
    workers: int = DEFAULT_WORKERS,
    username: str = USERNAME,
    wege: tuple[list[str], list[str]] | None = None,
) -> list[dict]:
    """Je Anlage selbst den Weg wählen: REST, wo erreichbar, sonst Modbus über 502.

    Ein Port in „ip:port" gilt dem REST-Weg; der Modbus-Rückfall geht immer auf 502.
    """
    actions = {name for name, _ in ACTIONS.values()} if actions is None else actions
    rest, modbus = wege if wege is not None else _auto_wege(hosts)
    for host in modbus:
        print(f"  {host}: REST nicht erreichbar, nehme Modbus über {MODBUS_PORT}")
    for host in rest:
        print(f"  {host}: REST erreichbar → regulärer Abzug")
    ergebnisse = [_modbus_host_lauf(host.partition(":")[0], out_dir) for host in modbus]
    if rest:
        # Das Passwort erst holen, wenn wirklich eine Anlage über REST gelesen wird.
        ergebnisse += [
            run_host(h, passwort_holen(h), actions, out_dir, workers, username) for h in rest
        ]
    return ergebnisse


def _password_for(args) -> str:
    return args.password or os.environ.get("HEATNEXUS_PW") or getpass.getpass("Service-Passwort: ")


def main() -> int:
    """Kommandozeile."""
    parser = argparse.ArgumentParser(
        description="HeatNexus – Anlagen-Probe für Windhager-Heizungen",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="interactive",
        choices=[
            "interactive",
            "structure",
            "menus",
            "objects",
            "compare",
            "report",
            "diag",
            "all",
            "oid",
            "objekt",
            "statisch",
            "stoerspeicher",
            "endpunkte",
            "nv",
            "vollabzug",
            "vergleich",
            "stapel",
            "einzeln",
            "modbus",
            "auto",
            "schwaerzen",
        ],
        help="Aktion (Standard: geführter Modus)",
    )
    parser.add_argument("hosts", nargs="*", help="eine oder mehrere IP-Adressen")
    parser.add_argument("--oid", help="vollständige OID für die Aktionen 'oid' und 'objekt'")
    parser.add_argument(
        "--password",
        help="Service-Passwort; steht dann in Prozessliste und Shell-Verlauf. "
        "Besser weglassen: Abfrage oder HEATNEXUS_PW",
    )
    parser.add_argument(
        "--user",
        default=USERNAME,
        help=f"Zugang der Anlage: USER oder Service (Standard: {USERNAME})",
    )
    parser.add_argument(
        "-o",
        "--out",
        default="probe",
        help="Zielordner, relativ zum Repository (Standard: probe)",
    )
    parser.add_argument(
        "--experte",
        action="store_true",
        help="geführter Modus mit Auswahl der Aktionen und ausführlicher Ausgabe",
    )
    parser.add_argument("--sprache", choices=("de", "en"), help="Sprache der Ausgabe")
    parser.add_argument("--de", dest="sprache", action="store_const", const="de", help="Deutsch")
    parser.add_argument("--en", dest="sprache", action="store_const", const="en", help="English")
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"parallele Anfragen je Anlage (Standard: {DEFAULT_WORKERS})",
    )
    args = parser.parse_args()

    global SPRACHE
    SPRACHE = args.sprache or SPRACHE
    if args.command == "interactive":
        return interactive(args.out, args.experte)
    if args.command == "schwaerzen":
        return schwaerzen_befehl(Path(args.hosts[0]) if args.hosts else zielordner(args.out))

    hosts = args.hosts
    if args.command in ("oid", "objekt") and hosts and not args.oid:
        # Aufruf: oid <host> <OID>
        candidates = [h for h in hosts if h.startswith("/")]
        if candidates:
            args.oid = candidates[0]
            hosts = [h for h in hosts if not h.startswith("/")]
    hosts = _split_hosts(" ".join(hosts))
    if not hosts:
        parser.error("Bitte mindestens eine IP-Adresse angeben")

    if args.command == "modbus":
        # Modbus kennt keine Anmeldung; vor der Passwortabfrage abzweigen.
        return modbus_befehl(hosts, zielordner(args.out))

    if args.command == "auto":
        ziel = zielordner(args.out)
        if not _ensure_dir(ziel):
            return 1
        # Auf der Kommandozeile gilt ein Passwort für alle Anlagen, wie bei den übrigen Befehlen.
        passwort = functools.cache(lambda: _password_for(args))
        ergebnisse = auto_befehl(
            hosts, ziel, lambda _h: passwort(), workers=args.workers, username=args.user
        )
        return 0 if ergebnisse and all(r["ok"] for r in ergebnisse) else 1

    password = _password_for(args)

    if args.command == "oid":
        if not args.oid:
            parser.error("Bitte die OID angeben, z. B. /1/15/0/3/50/0")
        for host in hosts:
            data, status = Probe(host, password, 1, args.user).lookup(args.oid)
            print(f"\n{host}  HTTP {status}")
            print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    if args.command == "objekt":
        # Der object-Endpunkt statt lookup. Nötig für alles, was die Anlage
        # als Struktur führt statt als einzelnen Wert: Zeitprogramme – und der
        # Störspeicher (2/90), den `res/xml/StaticNavAssignment.xml` als
        # `errorlog` führt. Er steht in keiner Menü-Ebene und wird deshalb von
        # `menus` nie gefunden.
        if not args.oid:
            parser.error("Bitte die OID angeben, z. B. /1/60/0/2/90/0")
        ziel = zielordner(args.out)
        ziel.mkdir(parents=True, exist_ok=True)
        for host in hosts:
            data, status = Probe(host, password, 1, args.user).obj(args.oid)
            print(f"\n{host}  HTTP {status}")
            print(json.dumps(data, indent=2, ensure_ascii=False))
            # Zusätzlich als Datei: Was man ansehen will, will man meist auch
            # weitergeben, und Abtippen aus der Konsole verliert Umlaute.
            name = args.oid.strip("/").replace("/", "-")
            pfad = ziel / f"{safe_name(host)}_objekt_{name}.json"
            pfad.write_text(
                json.dumps(
                    {"oid": args.oid, "status": status, "data": data}, indent=2, ensure_ascii=False
                ),
                encoding="utf-8",
            )
            print(f"  -> {pfad}")
        return 0

    voll = args.command == "all"
    actions = {name for name, _ in ACTIONS.values()} if voll else {args.command}
    if args.command in ("compare", "report"):
        actions |= {"menus"}

    out_dir = zielordner(args.out)

    def lauf() -> list[dict]:
        return [run_host(h, password, actions, out_dir, args.workers, args.user) for h in hosts]

    _empfehlung_zeigen()
    if not voll:
        results = lauf()
    elif not _ensure_dir(out_dir):
        return 1
    else:
        results, log = _mit_protokoll(out_dir, hosts, lauf, still=False)
        _abschluss(results, out_dir, log, zeigen=False)
    return 0 if all(r.get("ok") for r in results) else 1


def _start() -> int:
    """`main` mit verständlicher Meldung bei Strg+C und bei unerwarteten Fehlern."""
    try:
        return main()
    except (KeyboardInterrupt, EOFError):
        sage()
        sage(f"  {_t('Abgebrochen.')}")
        return 130
    except Exception as fehler:  # Nutzer sehen einen Satz, das Protokoll den Rest
        pfad = Path(__file__).resolve().parent.parent / "sonde-fehler.log"
        with contextlib.suppress(OSError):
            pfad.write_text(traceback.format_exc(), encoding="utf-8")
        sage(f"  ✗ {_t('Unerwarteter Fehler: {}', fehler)}")
        sage(f"  {_t('Die Einzelheiten stehen in {}.', pfad)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(_start())
