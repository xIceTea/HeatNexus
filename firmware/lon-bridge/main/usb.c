#include "usb.h"

#include <assert.h>
#include <stdio.h>

#include "driver/uart.h"
#include "driver/uart_vfs.h"
#include "einstellungen.h"
#include "esp_app_desc.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "improv.h"
#include "sdkconfig.h"
#include "wlan.h"

enum { ANSCHLUSS = CONFIG_ESP_CONSOLE_UART_NUM, EMPFANG = 512, WARTEN_MS = 200 };

/* Muss dem Namen im Manifest gleichen; sonst bietet der Browser statt eines Updates eine neue Installation an. */
#if CONFIG_LON_CORE2
#define FIRMWARE "HeatNexus LON-Bridge (M5Stack Core2)"
#else
#define FIRMWARE "HeatNexus LON-Bridge (ESP32 DevKitC)"
#endif

static uint8_t s_paket[IMPROV_PAKET_MAX];

/* In einem Stück, damit keine Meldung dazwischengerät. */
static void senden(size_t n) { uart_write_bytes(ANSCHLUSS, s_paket, n); }

static void melden(improv_art art, uint8_t wert) { senden(improv_paket(s_paket, art, &wert, 1)); }

static void antworten(uint8_t befehl, const char *const *texte, size_t anzahl)
{
    senden(improv_ergebnis(s_paket, befehl, texte, anzahl));
}

static void eingerichtet(uint8_t befehl, const wlan_stand *w)
{
    char ort[64];
    snprintf(ort, sizeof ort, "http://%s%s/", w->verbunden ? w->adresse : w->name, w->verbunden ? "" : ".local");
    melden(IMPROV_STAND, IMPROV_EINGERICHTET);
    antworten(befehl, (const char *const[]){ort}, 1);
}

static void stand(bool probiert)
{
    wlan_stand w = wlan_lesen();
    if (probiert) {
        melden(IMPROV_STAND, IMPROV_VERBINDET);
    } else if (w.eingerichtet) {
        /* Auch ohne Verbindung: Der Browser fragt nur einmal, nach dem Start oft zu früh. */
        eingerichtet(IMPROV_FRAGE_STAND, &w);
    } else {
        melden(IMPROV_STAND, IMPROV_BEREIT);
    }
}

/* Das Fenster im Browser zeigt den Namen an und ist englisch. Mit diesen Daten öffnet sich danach die Webseite;
 * das Passwort steht beim Start ohnehin an diesem Anschluss. */
static void geraet(void)
{
    char name[128];
    snprintf(name, sizeof name, "%s, User: admin, Password: %s", wlan_lesen().name, einstellungen_passwort());
    antworten(IMPROV_GERAET, (const char *const[]){FIRMWARE, esp_app_get_description()->version, "ESP32", name}, 4);
}

static void netze(void)
{
    static wlan_netz n[WLAN_NETZE_MAX];
    size_t anzahl = wlan_suchen(n);
    for (size_t i = 0; i < anzahl; i++) {
        char signal[8];
        snprintf(signal, sizeof signal, "%d", n[i].signal);
        antworten(IMPROV_NETZE, (const char *const[]){n[i].ssid, signal, n[i].offen ? "NO" : "YES"}, 3);
    }
    antworten(IMPROV_NETZE, NULL, 0);
}

static bool probieren(const improv_auftrag *a)
{
    bool gueltig = einstellungen_wlan_gueltig(a->ssid, a->passwort);
    if (!gueltig || !wlan_probieren(a->ssid, a->passwort)) {
        melden(IMPROV_FEHLER, gueltig ? IMPROV_ANDERER : IMPROV_KEINE_VERBINDUNG);
        return false;
    }
    melden(IMPROV_FEHLER, IMPROV_KEIN_FEHLER);
    melden(IMPROV_STAND, IMPROV_VERBINDET);
    return true;
}

/* Zurück kommt, ob die Probe noch läuft. */
static bool probe_weiter(void)
{
    wlan_stand w = wlan_lesen();
    if (w.probe == NETZ_PROBIERT) {
        return true;
    }
    if (w.probe == NETZ_GELUNGEN) {
        eingerichtet(IMPROV_WLAN, &w);
    } else {
        melden(IMPROV_STAND, IMPROV_BEREIT);
        melden(IMPROV_FEHLER, IMPROV_KEINE_VERBINDUNG);
    }
    return false;
}

static void aufgabe(void *ctx)
{
    static improv empfang;
    static improv_auftrag a;
    bool probiert = false;
    for (;;) {
        uint8_t byte;
        if (uart_read_bytes(ANSCHLUSS, &byte, 1, pdMS_TO_TICKS(WARTEN_MS)) != 1) {
            improv_pause(&empfang);
            probiert = probiert && probe_weiter();
            continue;
        }
        improv_befund b = improv_lesen(&empfang, byte, &a);
        if (b == IMPROV_KAPUTT) {
            melden(IMPROV_FEHLER, IMPROV_UNGUELTIG);
        } else if (b == IMPROV_AUFTRAG) {
            switch (a.befehl) {
            case IMPROV_WLAN: probiert = probieren(&a) || probiert; break;
            case IMPROV_FRAGE_STAND: stand(probiert); break;
            case IMPROV_GERAET: geraet(); break;
            case IMPROV_NETZE: netze(); break;
            default: melden(IMPROV_FEHLER, IMPROV_UNBEKANNT);
            }
        }
    }
}

void usb_starten(void)
{
    ESP_ERROR_CHECK(uart_driver_install(ANSCHLUSS, EMPFANG, 0, 0, NULL, 0));
    /* Ab hier teilen sich Meldungen und Pakete denselben Weg. */
    uart_vfs_dev_use_driver(ANSCHLUSS);
    assert(xTaskCreatePinnedToCore(aufgabe, "usb", 4096, NULL, 3, NULL, 0) == pdPASS);
}
