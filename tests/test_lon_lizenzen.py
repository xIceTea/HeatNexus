"""Die Lizenzliste der Firmware: nur Enthaltenes, jeder Text dabei, und ohne Text kein Paket."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_ort = Path(__file__).parent.parent / "firmware" / "lon-bridge" / "lizenzen.py"
_spec = importlib.util.spec_from_file_location("lon_lizenzen", _ort)
lizenzen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lizenzen)

VOLL = "/*\n * Copyright (c) 2001 Beispiel\n *\n * Redistribution and use in source form\n */\n"


@pytest.fixture
def bau(tmp_path: Path) -> Path:
    """Ein kleiner Bau: eingebunden sind alle Dateien außer `ungenutzt.c`."""
    idf, aus = tmp_path / "idf", tmp_path / "bau"
    dateien = {
        "LICENSE": "Apache-Text",
        "docs/en/COPYRIGHT.rst": "Xtensa libhal MIT License\n=====\n\nHAL-Text\n\nAnderes\n=====\nx",
        "components/log/log.c": "/* SPDX-License-Identifier: Apache-2.0 */",
        "components/json/cJSON/LICENSE": "cJSON-Text",
        "components/json/cJSON/cJSON.c": "int x;",
        "components/lwip/netif.c": VOLL,
        "components/heap/tlsf.c": "/*\n * SPDX-FileCopyrightText: 2006 Jemand\n"
        " * SPDX-License-Identifier: BSD-3-Clause\n */",
        "components/newlib/COPYING.NEWLIB": "newlib-Text",
        "components/spiffs/LICENSE": "spiffs-Text",
        "components/spiffs/ungenutzt.c": "",
        "components/esp_wifi/lib/LICENSE": "WLAN-Text",
        "gcc/share/licenses/gcc/COPYING.RUNTIME": "Ausnahme",
        "gcc/share/licenses/gcc/COPYING3": "GPL-Text",
    }
    for name, text in dateien.items():
        (idf / name).parent.mkdir(parents=True, exist_ok=True)
        (idf / name).write_text(text, "utf-8")
    (idf / "components/esp_wifi/lib/esp32").mkdir()
    # Das Projekt liegt nicht dort, wo `lizenzen.py` liegt: So ist es beim Bau aus einer Kopie.
    projekt = tmp_path / "projekt"
    eigene = {"main": "main/main.c", "mdns": "managed_components/espressif__mdns/mdns.c"}
    for quelle in eigene.values():
        (projekt / quelle).parent.mkdir(parents=True)
        (projekt / quelle).write_text("int x;", "utf-8")
    (projekt / "managed_components/espressif__mdns/LICENSE").write_text("mDNS-Text", "utf-8")
    fertig = [
        f"{idf.as_posix()}/components/esp_wifi/lib/esp32\\libpp.a(pp.o)",
        f"{idf.as_posix()}/components/xtensa/esp32/libxt_hal.a(hal.o)",
        "C:/gcc/lib/libgcc.a(div.o)",
        "C:/gcc/lib/libc.a(printf.o)",
    ]
    quellen = [(n.split("/")[1], idf / n) for n in dateien if n.endswith(".c")]
    quellen += [(teil, projekt / n) for teil, n in eigene.items()]
    for ordner, name in ((aus, "firmware"), (aus / "bootloader", "bootloader")):
        ordner.mkdir()
        eintraege, drin = [], []
        for teil, quelle in quellen:
            objekt = quelle.name + ".obj"
            ort = f"esp-idf\\{teil}\\CMakeFiles\\{teil}.dir\\{objekt}"
            eintraege.append({"file": str(quelle), "output": ort, "command": ""})
            if "ungenutzt" not in quelle.name:
                drin.append(f"esp-idf/{teil}/lib{teil}.a({objekt})\n      (grund)")
        (ordner / "compile_commands.json").write_text(json.dumps(eintraege), "utf-8")
        angaben = {
            "project_name": name,
            "project_path": projekt.as_posix(),
            "idf_path": idf.as_posix(),
            "c_compiler": (idf / "gcc/bin/gcc").as_posix(),
        }
        (ordner / "project_description.json").write_text(json.dumps(angaben), "utf-8")
        karte = "Archive member included to satisfy reference by file (symbol)\n\n"
        karte += "\n".join([*drin, *fertig]) + "\n\nAllocating common symbols\n"
        karte += "falsch 0x1 esp-idf/fremd/libfremd.a(x.obj)\n\nDiscarded input sections\n"
        (ordner / f"{name}.map").write_text(karte, "utf-8")
    return aus


def test_liste_nennt_nur_enthaltenes_mit_seinem_text(bau: Path) -> None:
    liste = lizenzen.lizenzen(bau)
    for text in (
        "Apache-Text",
        "cJSON-Text",
        "HAL-Text",
        "WLAN-Text",
        "newlib-Text",
        "GPL-Text",
        "mDNS-Text",
    ):
        assert liste.count(text) == 1, text
    assert liste.startswith("Die Firmware der HeatNexus LON-Bridge steht unter der GNU General")
    assert "https://github.com/xIceTea/HeatNexus" in liste, (
        "Wer die Datei hat, findet den Quelltext"
    )
    assert "Copyright (c) 2001 Beispiel" in liste, "Der Kopf einer Datei gilt zusätzlich"
    assert "Copyright (C) 2006 Jemand\n\nRedistribution and use" in liste
    assert "spiffs" not in liste
    assert "Anderes" not in liste


@pytest.mark.parametrize(
    "datei",
    [
        "components/esp_wifi/lib/LICENSE",
        "components/newlib/COPYING.NEWLIB",
        "docs/en/COPYRIGHT.rst",
        "gcc/share/licenses/gcc/COPYING.RUNTIME",
        "LICENSE",
    ],
)
def test_ohne_text_gibt_es_keine_liste(bau: Path, datei: str) -> None:
    (bau.parent / "idf" / datei).unlink()
    with pytest.raises(lizenzen.Fehlt):
        lizenzen.lizenzen(bau)


def test_unbekannte_kennung_ist_ein_fehler(bau: Path) -> None:
    quelle = bau.parent / "idf/components/log/log.c"
    quelle.write_text("/* SPDX-License-Identifier: LGPL-2.1 */", "utf-8")
    with pytest.raises(lizenzen.Fehlt, match="LGPL"):
        lizenzen.lizenzen(bau)
