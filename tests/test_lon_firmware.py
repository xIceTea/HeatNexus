"""Speicher und Firmware-Probe der Bridge am PC, mit nachgebildetem NVS, OTA und Uhr."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

import pytest

from .lon_kern import KERN, c_uebersetzer

MAIN = KERN.parent.parent / "main"

SPEICHER = r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "einstellungen.h"
typedef int esp_err_t, nvs_handle_t;
enum { ESP_OK, ESP_FAIL, ESP_ERR_NVS_NO_FREE_PAGES, ESP_ERR_NVS_NEW_VERSION_FOUND, NVS_READWRITE };
#define ESP_ERROR_CHECK(x) assert((x) == ESP_OK)
static struct { char name[16]; char daten[256]; size_t n; } s_fach[16];
static int s_noch = -1; /* so viele Schreibvorgänge gelingen noch, -1 heißt alle */
static int fach(const char *name)
{
    for (int i = 0; i < 16; i++) {
        if (strcmp(s_fach[i].name, name) == 0) {
            return i;
        }
    }
    return -1;
}
static bool darf(void) { return s_noch < 0 || s_noch-- > 0 || (s_noch = 0); }
static esp_err_t setzen(const char *name, const void *daten, size_t n)
{
    if (!darf()) {
        return ESP_FAIL;
    }
    int i = fach(name) < 0 ? fach("") : fach(name);
    snprintf(s_fach[i].name, sizeof s_fach[i].name, "%s", name);
    memcpy(s_fach[i].daten, daten, s_fach[i].n = n);
    return ESP_OK;
}
static esp_err_t holen(const char *name, void *ziel, size_t *n)
{
    int i = fach(name);
    if (i < 0 || s_fach[i].n > *n) {
        return ESP_FAIL;
    }
    memcpy(ziel, s_fach[i].daten, *n = s_fach[i].n);
    return ESP_OK;
}
#define nvs_flash_init() ESP_OK
#define nvs_flash_erase() ESP_OK
#define nvs_open(a, b, c) (*(c) = 1, ESP_OK)
#define nvs_commit(h) ESP_OK
#define nvs_set_blob(h, k, d, n) setzen(k, d, n)
#define nvs_get_blob(h, k, d, n) holen(k, d, n)
#define nvs_set_str(h, k, s) setzen(k, s, strlen(s) + 1)
#define nvs_get_str(h, k, s, n) holen(k, s, n)
#define nvs_set_u32(h, k, v) setzen(k, &(v), 4)
#define nvs_get_u32(h, k, z) holen(k, z, &(size_t){4})
#define nvs_set_u8(h, k, v) setzen(k, &(v), 1)
#define nvs_get_u8(h, k, z) holen(k, z, &(size_t){1})
#define nvs_erase_all(h) (memset(s_fach, 0, sizeof s_fach), ESP_OK)
static esp_err_t loeschen(const char *name)
{
    if (!darf()) {
        return ESP_FAIL;
    }
    memset(&s_fach[fach(name)], 0, sizeof s_fach[0]);
    return ESP_OK;
}
#define nvs_erase_key(h, k) loeschen(k)
#define esp_random() ((uint32_t)rand())
#define bootloader_random_enable()
#define bootloader_random_disable()
#define strlcpy(z, q, n) snprintf(z, n, "%s", q)
CODE
int main(int argc, char **argv)
{
    char ssid[33] = "", schluessel[65] = "";
    einstellungen_starten();
    assert(einstellungen_wlan_setzen("Alt", "altes-wlan") && einstellungen_passwort_setzen("altes-passwort"));
    s_noch = atoi(argv[1]);
    bool gut = einstellungen_zugang_setzen(argc > 2 ? NULL : "Neu", "neues-wlan", "neues-passwort");
    einstellungen_starten(); /* mitten darin fällt der Strom aus */
    s_noch = -1;
    einstellungen_starten();
    einstellungen_wlan(ssid, schluessel);
    printf("%d %s %s %s %d", gut, ssid, schluessel, einstellungen_passwort(), fach("zugang") >= 0);
}
"""

PROBE = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef struct { bool verbunden, eigenes_netz; } wlan_stand;
static int64_t s_uhr;
static int s_haelt, s_gut, s_zurueck;
static bool vermittlung_anhalten(void) { s_uhr += s_haelt ? 0 : 5000; return s_haelt; }
static void vermittlung_weiter(void) {}
static int s_gesperrt;
static void leitung_absturz_annehmen(void) { s_gesperrt = 1; }
#define esp_timer_get_time() (s_uhr * 1000)
#define ESP_ERROR_CHECK(x) (x)
#define esp_ota_mark_app_valid_cancel_rollback() (s_gut++)
#define esp_ota_mark_app_invalid_rollback_and_reboot() (s_zurueck++)
CODE
int main(int argc, char **argv)
{
    wlan_stand w = {.verbunden = atoi(argv[1])};
    s_haelt = atoi(argv[2]);
    s_probe = argc > 0;
    while (s_probe && !s_zurueck && s_uhr < 3600000) {
        s_uhr += 50;
        firmware_proben(&w);
    }
    printf("%d %d %d %d", s_gut, s_zurueck, (int)(s_uhr / 1000), s_gesperrt);
}
"""


@pytest.fixture(scope="module")
def programm(tmp_path_factory: pytest.TempPathFactory):
    """Aus Nachbildung und Firmware ein Programm bauen."""

    def bauen(name: str, rahmen: str, code: str) -> Path:
        ordner = tmp_path_factory.mktemp(name)
        quelle, ziel = ordner / f"{name}.c", ordner / f"{name}.exe"
        quelle.write_text(rahmen.replace("CODE", code), "utf-8")
        befehl = [*c_uebersetzer(), "-std=gnu11", "-UNDEBUG", f"-I{MAIN}", str(quelle)]
        subprocess.run([*befehl, "-o", str(ziel)], check=True)
        return ziel

    return bauen


def _laufen(ziel: Path, *werte: object) -> list[str]:
    aus = subprocess.run([ziel, *map(str, werte)], check=True, capture_output=True, text=True)
    return aus.stdout.split()


def test_wiederherstellen_gilt_ganz_oder_gar_nicht(programm) -> None:
    """Bricht das Speichern irgendwo ab, passen WLAN und Passwort trotzdem zusammen."""
    code = re.sub(r"#include .*", "", (MAIN / "einstellungen.c").read_text("utf-8"))
    ziel = programm("einstellungen", SPEICHER, code)
    alt = ["Alt", "altes-wlan", "altes-passwort", "0"]
    neu = ["Neu", "neues-wlan", "neues-passwort", "0"]
    assert _laufen(ziel, 0) == ["0", *alt]
    for gelungen in (*range(1, 7), -1):
        assert _laufen(ziel, gelungen) == ["1", *neu], gelungen
    assert _laufen(ziel, -1, "ohne WLAN") == ["1", "Alt", "altes-wlan", "neues-passwort", "0"]


@pytest.mark.parametrize(
    ("wlan", "haelt", "gut", "zurueck", "frist"),
    [(1, 1, 1, 0, 121), (0, 1, 0, 1, 601), (1, 0, 0, 1, 615), (0, 0, 0, 1, 606)],
)
def test_die_probe_endet_immer(programm, wlan, haelt, gut, zurueck, frist) -> None:
    """Auch wenn der Bus nie still wird, kehrt die Bridge nach zehn Minuten zur vorigen Firmware zurück."""
    code = (MAIN / "firmware.c").read_text("utf-8")
    vermittlung = (MAIN / "vermittlung.c").read_text("utf-8")
    anfang = vermittlung.index("void vermittlung_vor_neustart(")
    vorher = vermittlung[anfang : vermittlung.index("\n}", anfang) + 2]
    fristen = next(z for z in code.splitlines() if "PROBE_MS =" in z)
    ziel = programm(
        "probe",
        PROBE,
        f"{fristen}\nstatic bool s_probe;\n{vorher}\n{code[code.index('void firmware_proben(') :]}",
    )
    a, b, sekunden, gesperrt = map(int, _laufen(ziel, wlan, haelt))
    assert (a, b) == (gut, zurueck)
    # Wurde der Bus nicht still, darf die vorige Firmware nicht einfach weitersenden.
    assert gesperrt == (zurueck and not haelt)
    assert sekunden <= frist
