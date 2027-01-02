"""Gemeinsame Test-Fixtures.

Die reinen Logikmodule (error_texts, helpers, device_db) werden bewusst per
Dateipfad geladen, damit sie ohne installierte Home-Assistant-Umgebung
getestet werden können. Alles, was das Paket ``custom_components.heatnexus``
importiert, zieht Home Assistant nach und wird bei fehlender Umgebung
übersprungen.
"""

from __future__ import annotations

import copy
import dataclasses
import functools
import importlib
import importlib.util
import json
import linecache
import logging
import os
from pathlib import Path
import re
import sys
from types import ModuleType
from unittest.mock import patch

import pytest

# Ab Home Assistant 2026.11 heißt das Testpaket `pytest_homeassistant`; die Module tragen dieselben Namen.
if importlib.util.find_spec("pytest_homeassistant") is not None:
    for _teil in ("", ".common", ".plugins", ".components", ".components.recorder.common"):
        sys.modules[f"pytest_homeassistant_custom_component{_teil}"] = importlib.import_module(
            f"pytest_homeassistant{_teil}"
        )

# Der Debug-Modus von asyncio sieht je Aufgabe nach, ob sich die Quelldateien geändert haben; einmal je Datei genügt.
linecache.checkcache = functools.cache(linecache.checkcache)

COMPONENT_DIR = Path(__file__).parent.parent / "custom_components" / "heatnexus"

# Die Sonde spricht die Systemsprache; ihre Tests erwarten die deutschen Texte.
os.environ.setdefault("HEATNEXUS_SPRACHE", "de")


# Ersatzpaket für die HA-freien Module. Ohne ein Paket scheitert jeder
# relative Import („from .const import …") beim Laden über den Dateipfad;
# mit ihm findet er die Nachbardatei und zieht trotzdem kein Home Assistant
# nach.
PAKET = "heatnexus_standalone"


def _paket() -> ModuleType:
    """Das Ersatzpaket anlegen (einmalig) und zurückgeben."""
    if (paket := sys.modules.get(PAKET)) is None:
        paket = ModuleType(PAKET)
        paket.__path__ = [str(COMPONENT_DIR)]
        sys.modules[PAKET] = paket
    return paket


def load_standalone(module_name: str) -> ModuleType:
    """Ein HA-freies Modul der Integration direkt aus der Datei laden."""
    voller_name = f"{PAKET}.{module_name}"
    if (vorhanden := sys.modules.get(voller_name)) is not None:
        return vorhanden

    _paket()
    ordner = COMPONENT_DIR.joinpath(*module_name.split("."))
    # Ein Unterpaket wird über seine `__init__.py` geladen; seine eigenen
    # relativen Importe finden die Nachbardateien dann selbst.
    if ordner.is_dir():
        spec = importlib.util.spec_from_file_location(
            voller_name, ordner / "__init__.py", submodule_search_locations=[str(ordner)]
        )
    else:
        spec = importlib.util.spec_from_file_location(voller_name, ordner.with_suffix(".py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[voller_name] = module
    spec.loader.exec_module(module)
    _an_paket_binden(voller_name)
    return module


def _an_paket_binden(voller_name: str) -> None:
    """Modul und vorab geladene Untermodule als Attribute binden, wie der normale Import.

    Findet ein Paket ein Untermodul schon im Speicher, bindet Python es nicht nach.
    """
    modul = sys.modules[voller_name]
    eltern, _, kind = voller_name.rpartition(".")
    if (paket := sys.modules.get(eltern)) is not None:
        setattr(paket, kind, modul)
    if not hasattr(modul, "__path__"):
        return
    for name, untermodul in list(sys.modules.items()):
        if name.rpartition(".")[0] == voller_name:
            setattr(modul, name.rpartition(".")[2], untermodul)


def ha_fehlt() -> bool:
    """Prüfen, ob die Home-Assistant-Umgebung fehlt oder hier nicht trägt."""
    if importlib.util.find_spec("homeassistant") is None:
        return True
    # Home Assistant baut auf POSIX auf: `homeassistant.runner` importiert
    # `fcntl`, das es außerhalb von Unix nicht gibt. Die Umgebung ist dort
    # nicht lauffähig – das liegt am Betriebssystem, nicht an der Integration.
    return importlib.util.find_spec("fcntl") is None


def felder(info) -> dict:
    """Die gesetzten Felder einer `DeviceInfo`; ab HA 2026.12 ist sie eine Datenklasse statt eines dict."""
    if isinstance(info, dict):
        return info
    from homeassistant.helpers.typing import Undefined

    werte = {f.name: getattr(info, f.name) for f in dataclasses.fields(info)}
    return {name: wert for name, wert in werte.items() if wert is not Undefined}


def requires_ha():
    """Skip-Marker, wenn keine Home-Assistant-Umgebung installiert ist."""
    return pytest.mark.skipif(
        ha_fehlt(),
        reason="Home Assistant nicht installiert (pip install -r requirements_test.txt)",
    )


def frontend_fehlt() -> bool:
    """Ob das ausgelieferte Frontend-Paket fehlt.

    `manifest.json` nennt `frontend` als Abhängigkeit – ohne die kommt keine
    Einrichtung über `hass.config_entries.async_setup` zustande. Das Paket
    heißt `hass_frontend` und wird mit Home Assistant selbst installiert; eine
    von Hand zusammengesteckte Testumgebung hat es womöglich nicht.
    """
    return importlib.util.find_spec("hass_frontend") is None


def requires_frontend():
    """Skip-Marker für alles, was eine vollständige Einrichtung braucht."""
    return pytest.mark.skipif(
        frontend_fehlt(),
        reason="hass_frontend fehlt – die Abhängigkeit `frontend` lässt sich nicht aufbauen",
    )


def registry_zu_alt() -> bool:
    """Ob die Entitäts-Registry dieser Umgebung zu alt für die Integration ist.

    `migration.async_entity_ids_umstellen` ruft
    `async_generate_entity_id(..., current_entity_id=…)` auf. Den Parameter gibt
    es erst in neueren Home-Assistant-Fassungen; `hacs.json` verlangt ohnehin
    eine neuere. Eine ältere Umgebung scheitert hier also nicht am Produkt,
    sondern an sich selbst – deshalb wird sauber übersprungen statt rot.
    """
    try:
        import inspect

        from homeassistant.helpers.entity_registry import EntityRegistry
    except ImportError:
        return True
    unterschrift = inspect.signature(EntityRegistry.async_generate_entity_id)
    return "current_entity_id" not in unterschrift.parameters


def requires_moderne_ha():
    """Skip-Marker für Tests, die die vollständige Einrichtung durchlaufen."""
    return pytest.mark.skipif(
        registry_zu_alt(),
        reason="Home Assistant älter als die Mindestfassung der Integration – siehe hacs.json",
    )


def digest_fehlt() -> bool:
    """Ob die vorhandene aiohttp die Digest-Anmeldung noch nicht mitbringt."""
    try:
        import aiohttp
    except ImportError:
        return True
    return not hasattr(aiohttp, "DigestAuthMiddleware")


def requires_digest_auth():
    """Skip-Marker für alles, was `aiohttp.DigestAuthMiddleware` braucht.

    Sie kam mit aiohttp 3.12. Eine ältere Umgebung lässt die Tests nicht etwa
    fehlschlagen, weil an der Anmeldung etwas falsch wäre – sie kennt die
    Middleware schlicht nicht. Ein `AttributeError` an dieser Stelle sähe wie
    ein Produktfehler aus und wäre keiner; deshalb wird sauber übersprungen.
    """
    return pytest.mark.skipif(
        digest_fehlt(),
        reason="aiohttp ohne DigestAuthMiddleware (< 3.12) – siehe requirements_test.txt",
    )


# Ein Lauf ohne Home Assistant überspringt rund die Hälfte aller Tests –
# schweigend. Genau so ist in 1.0.0 ein falscher Erwartungswert bis in die CI
# durchgerutscht. Der Hinweis steht deshalb am Anfang **und** am Ende.
_WARNUNG = (
    "Die Home-Assistant-Testumgebung steht hier nicht zur Verfügung: alle Tests "
    "der Integration werden "
    "übersprungen. Ein grüner Lauf beweist hier nichts. "
    "Unter Linux hilft `pip install -r requirements_test.txt`; unter Windows "
    "fehlt Home Assistant das POSIX-Modul `fcntl`. Dort entscheidet die CI."
)


# ---------------------------------------------------------------------------
# Windows: die Socket-Sperre der Testumgebung wieder lockern
#
# `pytest-homeassistant-custom-component` sperrt vor jedem Test alle Sockets
# und lässt nur Unix-Sockets durch – unter Linux genau richtig, denn asyncio
# baut seine Selbstweck-Leitung dort aus einem Unix-Paar.
#
# Unter Windows gibt es keine Unix-Sockets. asyncio nimmt dort ein AF_INET-Paar
# (`socket.socketpair()` in `proactor_events._make_self_pipe`), und das fällt
# in die Sperre. Weil `asyncio_mode = "auto"` jedem Test eine Ereignisschleife
# gibt, scheitert damit **jeder** Test schon beim Aufbau – auch ein rein
# rechnender ohne jeden Bezug zu Home Assistant.
#
# Abgeschaltet wird deshalb nur *ein* Teil der Sperre: das Verbot, überhaupt
# einen Socket anzulegen. Die Zielbeschränkung des Plugins bleibt in Kraft –
# `socket_allow_hosts(["127.0.0.1"])` läuft weiter, ein Test kommt also nach
# wie vor nicht ins Netz.
#
# Warum als Ersatz für die Funktion und nicht als eigener Hook: Die Hooks einer
# conftest laufen **vor** denen der Plugins, der Sperr-Hook käme also hinterher
# und setzte alles zurück. Mit `trylast` liefe der eigene Hook zwar zuletzt,
# aber erst nach dem von pytest selbst – und der hat die Fixtures da längst
# aufgebaut, mitsamt der Ereignisschleife, an der es scheitert. Bleibt, die
# Sperre an der Wurzel wirkungslos zu machen.
#
# Unter Linux – und damit in der CI – ändert sich nichts.
if sys.platform == "win32":  # pragma: no cover - plattformabhängig
    try:
        import pytest_socket
    except ImportError:  # Testumgebung ohne Home Assistant
        pass
    else:
        pytest_socket.disable_socket = lambda *args, **kwargs: None
        pytest_socket.enable_socket()


def pytest_report_header(config) -> list[str]:
    """Fehlende Testumgebung schon in der Kopfzeile melden."""
    return [f"ACHTUNG: {_WARNUNG}"] if ha_fehlt() else []


def pytest_terminal_summary(terminalreporter, exitstatus, config) -> None:
    """Und nach dem Lauf noch einmal, dort wo man hinschaut."""
    if ha_fehlt():
        terminalreporter.write_line("")
        terminalreporter.write_line(f"ACHTUNG: {_WARNUNG}", yellow=True, bold=True)


# Anfänge der Skip-Gründe, hinter denen ein fehlender Baustein der Testumgebung steckt.
# In der CI ist alles installiert, dort zählt ein solcher Skip als Fehler.
BAUSTEIN_FEHLT = (
    "Home Assistant nicht installiert",
    "Home Assistant ist nicht installiert",
    "Home Assistant älter als die Mindestfassung",
    "hass_frontend fehlt",
    "aiohttp ohne DigestAuthMiddleware",
    "node nicht vorhanden",
)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Mit `HEATNEXUS_ALLES_PRUEFEN=1` einen Skip wegen fehlenden Bausteins rot melden."""
    ergebnis = yield
    bericht = ergebnis.get_result()
    if os.environ.get("HEATNEXUS_ALLES_PRUEFEN") != "1" or not bericht.skipped:
        return
    if hasattr(bericht, "wasxfail") or not isinstance(bericht.longrepr, tuple):
        return
    grund = str(bericht.longrepr[2]).removeprefix("Skipped: ")
    if grund.startswith(BAUSTEIN_FEHLT):
        bericht.outcome = "failed"
        bericht.longrepr = f"Baustein der Testumgebung fehlt: {grund}"


class _Abkuendigungen(logging.Handler):
    """Sammelt die Abkündigungsmeldungen von Home Assistant, gleich unter welchem Logger.

    Abgekündigte Entitätsnamen meldet HA beim Laden der Klasse unter dem Logger des Moduls.
    """

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.meldungen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if (
            record.name == "homeassistant.helpers.frame"
            or "will stop working in home assistant" in text.lower()
        ):
            self.meldungen.append(text)


# Schon beim Laden der conftest angehängt: Wer eine Plattform beim Sammeln
# importiert, löst die Meldung aus, bevor die erste Fixture läuft.
_ABKUENDIGUNGEN = _Abkuendigungen()
logging.getLogger().addHandler(_ABKUENDIGUNGEN)


@pytest.fixture(autouse=True)
def keine_abkuendigung_von_home_assistant():
    """Eine Abkündigungsmeldung von Home Assistant lässt den Test scheitern.

    Sie kündigt den Bruch in einer späteren Fassung an und fällt so vor dem Nutzer auf.
    Was beim Sammeln anfiel, schlägt beim ersten Test an.
    """
    yield
    meldungen = list(_ABKUENDIGUNGEN.meldungen)
    _ABKUENDIGUNGEN.meldungen.clear()
    if meldungen:
        pytest.fail("Home Assistant meldet eine Abkündigung:\n" + "\n".join(meldungen))


@pytest.fixture(autouse=True)
def kein_webserver():
    """Kein echter Webserver im Test; die Testbibliothek der ältesten HA bringt das nicht mit.

    Der Start liefe nebenher weiter und ließe nach dem Test einen Zeitgeber zurück.
    """
    if ha_fehlt():
        yield
        return
    http = importlib.import_module("homeassistant.components.http")
    # Neuere HA-Fassungen führen die Funktion nicht mehr; dort ersetzt die Testbibliothek den Start.
    if not hasattr(http, "start_http_server_and_save_config"):
        yield
        return
    with patch.object(http, "start_http_server_and_save_config"):
        yield


@pytest.fixture
def hass_config_dir(tmp_path_factory) -> str:
    """Je Test ein eigenes Konfigurationsverzeichnis statt des Ordners der Bibliothek.

    Den Ordner teilen sich alle Testläufe; Vorlagen eines Laufs störten sonst den nächsten.
    """
    import shutil

    from pytest_homeassistant_custom_component.common import get_test_config_dir

    ziel = tmp_path_factory.mktemp("ha_konfiguration")
    vorlage = shutil.ignore_patterns("blueprints", "__pycache__")
    # Das Testpaket von Home Assistant bringt keinen Ordner mit.
    if (quelle := Path(get_test_config_dir())).is_dir():
        shutil.copytree(quelle, ziel, ignore=vorlage, dirs_exist_ok=True)
    return str(ziel)


@pytest.fixture(autouse=True)
def _eigenes_konfigurationsverzeichnis(request, monkeypatch) -> None:
    """Die älteste Home-Assistant-Fassung kennt `hass_config_dir` nicht und nähme den gemeinsamen Ordner."""
    if "hass" not in request.fixturenames:
        return
    from pytest_homeassistant_custom_component import common, plugins

    if hasattr(plugins, "hass_config_dir"):
        return
    ordner = Path(request.getfixturevalue("hass_config_dir"))
    monkeypatch.setattr(common, "get_test_config_dir", lambda *teile: str(ordner.joinpath(*teile)))


@pytest.fixture
def keine_bridge(monkeypatch) -> None:
    """Unter keiner Adresse meldet sich eine LON-Bridge; der Dialog fragt sonst wirklich im Netz nach."""
    if ha_fehlt():
        return

    async def schweigt(host: str, port: int) -> bool:
        return False

    flow = importlib.import_module("custom_components.heatnexus.config_flow")
    monkeypatch.setattr(flow, "bridge_antwortet", schweigt)


@pytest.fixture(scope="session", autouse=True)
def _paket_vorab_laden() -> None:
    """Das Paket vor dem ersten `hass` laden.

    Die Home-Assistant-Fixture verändert den Importpfad; ein Test, der das
    Paket erst danach importiert, findet es sonst nicht.
    """
    if not ha_fehlt():
        importlib.import_module("custom_components.heatnexus")


@pytest.fixture(scope="session")
def error_texts() -> ModuleType:
    """Modul error_texts (Störungsdekodierung)."""
    return load_standalone("error_texts")


@pytest.fixture(scope="session")
def helpers() -> ModuleType:
    """Modul helpers (Wertparsing)."""
    return load_standalone("helpers")


@pytest.fixture(scope="session")
def device_db() -> ModuleType:
    """Modul device_db (Zugriff auf die Geräte-Datenbank)."""
    return load_standalone("device_db")


@pytest.fixture(scope="session")
def geraetetexte() -> ModuleType:
    """Modul geraetetexte (Textwerk der Steuerung)."""
    return load_standalone("geraetetexte")


# Ersatzname für eine fremde Sprache: Auf ihn passt kein deutsches Muster.
_ERSATZNAME = re.compile(r"ǂ\d+ǂ")


def auf_englisch(teile: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """Dieselben Anlagenteile, die Entitäten mit fremdem Namen und `name_de`.

    Zurück kommt dazu die Zuordnung Ersatzname → deutscher Name.
    """
    kopie = copy.deepcopy(teile)
    namen: dict[str, str] = {}
    for teil in kopie:
        for eintrag in teil["entitaeten"]:
            ersatz = f"ǂ{len(namen)}ǂ"
            namen[ersatz] = eintrag["name"]
            eintrag["name_de"], eintrag["name"] = eintrag["name"], ersatz
    return kopie, namen


def zurueck_auf_deutsch(daten, namen: dict[str, str]):
    """In einer fertigen Nutzlast jeden Ersatznamen durch den deutschen ersetzen."""
    text = json.dumps(daten, ensure_ascii=False)
    text = _ERSATZNAME.sub(lambda m: json.dumps(namen[m.group(0)], ensure_ascii=False)[1:-1], text)
    return json.loads(text)


# Ohne tragfähige Umgebung werden die Testdateien, die das Paket importieren,
# gar nicht erst gesammelt: Ihr Import zieht Home Assistant nach und scheitert,
# bevor irgendein Skip-Marker greifen kann.
collect_ignore = (
    [
        datei.name
        for datei in sorted(Path(__file__).parent.glob("test_*.py"))
        if any(
            marke in datei.read_text(encoding="utf-8")
            for marke in ("custom_components.heatnexus", "from heatnexus")
        )
    ]
    if ha_fehlt()
    else []
)


async def eintrag_enden_lassen(hass, monkeypatch, eintrag, weg: str) -> None:
    """Den Eintrag löschen oder deaktivieren, während sich seine Plattformen nicht entladen lassen."""
    from unittest.mock import AsyncMock

    from homeassistant.config_entries import ConfigEntryDisabler

    import custom_components.heatnexus as modul

    monkeypatch.setattr(modul, "_anlage_schliessen", AsyncMock())
    monkeypatch.setattr(
        hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
    )
    if weg == "deaktiviert":
        object.__setattr__(eintrag, "disabled_by", ConfigEntryDisabler.USER)
        assert await modul.async_unload_entry(hass, eintrag) is False
    else:
        await modul.async_remove_entry(hass, eintrag)
