#include "diagnose.h"

#include <stdarg.h>
#include <stdio.h>

#include "boardwahl.h"
#include "einstellungen.h"
#include "esp_app_desc.h"
#include "esp_chip_info.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "vermittlung.h"
#include "wlan.h"

enum { FASSUNG = 1 };

const char *diagnose_neustart(void)
{
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "strom";
    case ESP_RST_SW: return "gewollt";
    case ESP_RST_BROWNOUT:
    case ESP_RST_PWR_GLITCH: return "unterspannung";
    case ESP_RST_PANIC: return "absturz";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "haenger";
    default: return "unbekannt";
    }
}

typedef struct {
    bool (*schreiben)(void *ctx, const char *text);
    void *ctx;
    bool weiter;
} ausgabe;

static void __attribute__((format(printf, 2, 3))) zeile(ausgabe *a, const char *muster, ...)
{
    char text[120];
    va_list werte;
    va_start(werte, muster);
    vsnprintf(text, sizeof text, muster, werte);
    va_end(werte);
    a->weiter = a->weiter && a->schreiben(a->ctx, text) && a->schreiben(a->ctx, "\n");
}

static const char *ja(bool b) { return b ? "ja" : "nein"; }

static void firmware(ausgabe *a, const esp_partition_t *p)
{
    static const struct { esp_ota_img_states_t stand; const char *text; } STAND[] = {
        {ESP_OTA_IMG_NEW, "neu"}, {ESP_OTA_IMG_PENDING_VERIFY, "auf Probe"}, {ESP_OTA_IMG_VALID, "bestätigt"},
        {ESP_OTA_IMG_INVALID, "zurückgenommen"}, {ESP_OTA_IMG_ABORTED, "abgebrochen"},
    };
    esp_app_desc_t d;
    esp_ota_img_states_t stand = ESP_OTA_IMG_UNDEFINED;
    const char *text = "über USB";
    if (!p || esp_ota_get_partition_description(p, &d) != ESP_OK) {
        return;
    }
    esp_ota_get_state_partition(p, &stand);
    for (size_t i = 0; i < sizeof STAND / sizeof STAND[0]; i++) {
        text = STAND[i].stand == stand ? STAND[i].text : text;
    }
    zeile(a, "Platz %s: %s %.32s, %s%s", p->label, d.project_name, d.version, text,
          p == esp_ota_get_running_partition() ? ", läuft" : "");
}

static void betrieb(ausgabe *a)
{
    esp_chip_info_t chip;
    esp_chip_info(&chip);
    zeile(a, "Diagnose der HeatNexus LON-Bridge, Fassung %d", FASSUNG);
    zeile(a, "Seriennummern im Mitschnitt sind durch Nullen ersetzt, seine Prüfsummen passen daher nicht.");
    zeile(a, "\n[Betrieb]");
    zeile(a, "Firmware: %s %s", esp_app_get_description()->project_name, esp_app_get_description()->version);
    zeile(a, "Chip: Modell %d, Revision %d.%d", chip.model, chip.revision / 100, chip.revision % 100);
    const board_profil *board = board_profil_von(boardwahl_lesen());
    zeile(a, "Board: %s, %s", board ? board->name : "nicht ausgewählt", boardwahl_befund());
    zeile(a, "Läuft seit: %lld s", (long long)(esp_timer_get_time() / 1000000));
    zeile(a, "Letzter Start: %s", diagnose_neustart());
    zeile(a, "Starts: %lu", (unsigned long)einstellungen_starts());
    zeile(a, "Freier Speicher: %lu, kleinster Wert %lu", (unsigned long)esp_get_free_heap_size(),
          (unsigned long)esp_get_minimum_free_heap_size());
    const esp_partition_t *hier = esp_ota_get_running_partition();
    firmware(a, hier);
    firmware(a, esp_ota_get_next_update_partition(hier));
}

static void netzstand(ausgabe *a)
{
    static const char *const GRUND[] = {"–", "selbst getrennt", "nicht gefunden", "Passwort", "keine Adresse",
                                        "abgelehnt", "nicht gespeichert"};
    wlan_stand w = wlan_lesen();
    zeile(a, "\n[WLAN]");
    zeile(a, "Eingerichtet: %s", ja(w.eingerichtet));
    zeile(a, "Verbunden: %s", ja(w.verbunden));
    zeile(a, "Eigenes WLAN offen: %s", ja(w.eigenes_netz));
    zeile(a, "Signal: %d dBm, Kanal %d", w.signal, w.kanal);
    zeile(a, "Abbrüche seit dem Start: %lu", (unsigned long)w.abbrueche);
    zeile(a, "Grund ohne Verbindung: %s", GRUND[w.grund]);
}

static void bus(ausgabe *a)
{
    static lon_geraet g[LON_GERAETE_MAX];
    static const char *const SENDER[] = {"aus", "hört mit", "still", "78 kbit/s", "Nummer belegt", "Störung", "frei"};
    vermittlung_stand v = vermittlung_lesen();
    const lon_zaehler *z = &v.zaehler;
    zeile(a, "\n[Bus]");
    zeile(a, "Sender: %s, noch %lu s", SENDER[v.sender], (unsigned long)v.wartet_s);
    zeile(a, "HeatNexus verbunden: %s, gekoppelt: %s", ja(v.angemeldet), ja(v.gekoppelt));
    zeile(a, "Empfangen: %lu, zuletzt vor %lu s", (unsigned long)z->rahmen, (unsigned long)v.still_s);
    zeile(a, "Falsche Prüfsumme: %lu", (unsigned long)z->pruefsumme);
    zeile(a, "Gestört: %lu", (unsigned long)z->gestoert);
    zeile(a, "Mit 78 kbit/s: %lu", (unsigned long)z->andere_rate);
    zeile(a, "Gesendet: %lu", (unsigned long)z->gesendet);
    zeile(a, "Ohne Antwort: %lu", (unsigned long)z->fristen);
    zeile(a, "Ohne Echo: %lu", (unsigned long)z->ohne_echo);
    zeile(a, "Leitung belegt: %lu ms", (unsigned long)z->belegt_ms);
    size_t n = vermittlung_geraete(g);
    for (size_t i = 0; i < n; i++) {
        const uint8_t *p = g[i].programm;
        zeile(a, "Knoten %u: %02X%02X%02X%02X%02X%02X%02X%02X", g[i].knoten, p[0], p[1], p[2], p[3], p[4], p[5], p[6],
              p[7]);
    }
}

void diagnose_schreiben(bool (*schreiben)(void *ctx, const char *text), void *ctx)
{
    ausgabe a = {schreiben, ctx, true};
    betrieb(&a);
    netzstand(&a);
    bus(&a);
    zeile(&a, "\n[Mitschnitt]");
    if (a.weiter) {
        vermittlung_mitschnitt(schreiben, ctx);
    }
}
