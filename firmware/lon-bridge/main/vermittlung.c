#include "vermittlung.h"

#include <stdio.h>
#include <string.h>

#include "boardwahl.h"
#include "einstellungen.h"
#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "leitung.h"
#include "lon_schwaerzen.h"
#include "mbedtls/md.h"
#include "server.h"

enum { MITSCHNITT = 200, EREIGNISSE = 24, TAKT_MS = 10, HALTEN_FRIST_MS = 5000, SPEICHERN_MS = 1000,
       /* Beim Hinzufügen meldet sich HeatNexus nur kurz an; bricht jemand ab, ist nichts gekoppelt. */
       GEKOPPELT_MS = 60000,
       /* So weit reichen Vorlauf und Absender; was danach kommt, könnte eine Seriennummer sein. */
       PULSE_OFFEN = 40, BYTES_OFFEN = 4 };

typedef struct {
    enum { RAHMEN, OFFEN, DATEN, ZU, SCHALTEN, UEBERNEHMEN, SUCHEN } art;
    int leitung;
    size_t n;
    union {
        char daten[VERMITTLUNG_STUECK];
        leitung_rahmen rahmen;
        bool ein;
    };
} ereignis;

static QueueHandle_t s_ereignisse;
static SemaphoreHandle_t s_schutz;
static lon_protokoll s_p;
static sender_stand s_gespeichert;
static vermittlung_stand s_stand;
static leitung_rahmen s_mitschnitt[MITSCHNITT];
static size_t s_mitschnitt_n;
static lon_geraet s_geraete[LON_GERAETE_MAX];
static size_t s_geraete_n;
static bool s_suchwunsch;
static unsigned s_halten;
static volatile bool s_haelt, s_verworfen;
static bool s_leitung;           /* das Board steht fest und seine Anschlüsse sind eingerichtet */

/* --- Ereignisse von außen --- */

static void ausweis(void *ctx, const uint8_t zufall[LON_ZUFALL], uint8_t aus[LON_AUSWEIS])
{
    const char *passwort = einstellungen_passwort();
    int fehler = mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const uint8_t *)passwort,
                                 strlen(passwort), zufall, LON_ZUFALL, aus);
    if (fehler) {
        /* Ein nicht berechneter Ausweis darf nie passen. */
        esp_fill_random(aus, LON_AUSWEIS);
    }
}

static void rahmen_melden(const leitung_rahmen *f)
{
    ereignis e = {.art = RAHMEN, .rahmen = *f};
    if (xQueueSend(s_ereignisse, &e, 0) != pdTRUE) {
        s_verworfen = true;
    }
}

void vermittlung_offen(int leitung)
{
    ereignis e = {.art = OFFEN, .leitung = leitung};
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

void vermittlung_daten(int leitung, const char *daten, size_t n)
{
    ereignis e = {.art = DATEN, .leitung = leitung, .n = n};
    memcpy(e.daten, daten, n);
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

void vermittlung_zu(int leitung)
{
    ereignis e = {.art = ZU, .leitung = leitung};
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

void vermittlung_schalten(bool ein)
{
    ereignis e = {.art = SCHALTEN, .ein = ein};
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

void vermittlung_uebernehmen(bool ein)
{
    ereignis e = {.art = UEBERNEHMEN, .ein = ein};
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

void vermittlung_suchen(void)
{
    ereignis e = {.art = SUCHEN};
    xQueueSend(s_ereignisse, &e, portMAX_DELAY);
}

size_t vermittlung_geraete(lon_geraet geraete[LON_GERAETE_MAX])
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    size_t n = s_geraete_n;
    memcpy(geraete, s_geraete, n * sizeof geraete[0]);
    xSemaphoreGive(s_schutz);
    return n;
}

bool vermittlung_anhalten(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    s_halten++;
    xSemaphoreGive(s_schutz);
    for (int ms = 0; !s_haelt && ms < HALTEN_FRIST_MS; ms += TAKT_MS) {
        vTaskDelay(pdMS_TO_TICKS(TAKT_MS));
    }
    if (!s_haelt) {
        ESP_LOGW("vermittlung", "Der Bus wurde nicht still");
    }
    return s_haelt;
}

void vermittlung_weiter(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    s_halten--;
    xSemaphoreGive(s_schutz);
}

void vermittlung_vor_neustart(void)
{
    if (!vermittlung_anhalten()) {
        leitung_absturz_annehmen();
    }
}

void vermittlung_neustart(bool werk)
{
    vermittlung_vor_neustart();
    if (werk) {
        einstellungen_loeschen();
    }
    esp_restart();
}

vermittlung_stand vermittlung_lesen(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    vermittlung_stand s = s_stand;
    xSemaphoreGive(s_schutz);
    return s;
}

static void unlesbare_ausgeben(bool (*schreiben)(void *ctx, const char *zeile), void *ctx)
{
    static uint16_t pulse[LEITUNG_PULSE];
    char text[24];
    uint32_t zeit;
    size_t n;
    for (size_t nr = 0; (n = leitung_unlesbar(nr, &zeit, pulse)) > 0; nr++) {
        snprintf(text, sizeof text, "%lu pulse/%u", (unsigned long)zeit, (unsigned)n);
        bool weiter = schreiben(ctx, text);
        for (size_t i = 0; i < n && i < PULSE_OFFEN && weiter; i++) {
            snprintf(text, sizeof text, " %u", pulse[i]);
            weiter = schreiben(ctx, text);
        }
        if (!weiter || !schreiben(ctx, "\n")) {
            return;
        }
    }
}

void vermittlung_mitschnitt(bool (*schreiben)(void *ctx, const char *zeile), void *ctx)
{
    static const char *const BEFUND[] = {"gut", "unlesbar", "pruefsumme", "bitrate"};
    char zeile[LON_RAHMEN_MAX * 2 + 40];
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    lon_schwaerzung schwaerzung = {};
    size_t bis = s_mitschnitt_n, von = bis > MITSCHNITT ? bis - MITSCHNITT : 0;
    xSemaphoreGive(s_schutz);
    for (size_t i = von; i < bis; i++) {
        xSemaphoreTake(s_schutz, portMAX_DELAY);
        leitung_rahmen f = s_mitschnitt[i % MITSCHNITT];
        bool noch_da = i + MITSCHNITT >= s_mitschnitt_n;
        xSemaphoreGive(s_schutz);
        if (!noch_da) {
            continue;
        }
        size_t k = (size_t)snprintf(zeile, sizeof zeile, "%lu %s%s ", (unsigned long)f.zeit, BEFUND[f.befund],
                                    f.eigen ? " eigen" : "");
        bool gelesen = f.befund == LON_GUT || (f.befund == LON_ANDERE_RATE && f.n);
        if (gelesen) {
            lon_schwaerzen(&schwaerzung, f.rahmen, f.n);
        }
        for (size_t b = 0; b < f.n && (gelesen || b < BYTES_OFFEN); b++) {
            k += (size_t)snprintf(zeile + k, sizeof zeile - k, "%02X", f.rahmen[b]);
        }
        snprintf(zeile + k, sizeof zeile - k, "\n");
        if (!schreiben(ctx, zeile)) {
            return;
        }
    }
    unlesbare_ausgeben(schreiben, ctx);
}

/* --- Die Aufgabe --- */

static void ergebnis_melden(lon_ergebnis e)
{
    if (e == LON_SUCHE_FERTIG) {
        xSemaphoreTake(s_schutz, portMAX_DELAY);
        s_geraete_n = s_p.bus.geraete_n;
        memcpy(s_geraete, s_p.bus.geraete, s_geraete_n * sizeof s_geraete[0]);
        xSemaphoreGive(s_schutz);
    }
    protokoll_ergebnis(&s_p, leitung_uhr(), e);
}

static void rahmen_verarbeiten(const leitung_rahmen *f)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    s_mitschnitt[s_mitschnitt_n++ % MITSCHNITT] = *f;
    xSemaphoreGive(s_schutz);
    s_p.bus.zaehler.belegt_ms += f->dauer;
    if (f->befund != LON_GUT) {
        bus_unlesbar(&s_p.bus, leitung_uhr(), f->befund, f->n, f->eigen);
        return;
    }
    protokoll_mitlesen(&s_p, f->zeit, f->rahmen, f->n);
    ergebnis_melden(bus_empfangen(&s_p.bus, leitung_uhr(), f->rahmen, f->n, f->eigen));
}

static void verarbeiten(const ereignis *e)
{
    uint8_t zufall[LON_ZUFALL];
    switch (e->art) {
    case RAHMEN:
        rahmen_verarbeiten(&e->rahmen);
        break;
    case OFFEN:
        esp_fill_random(zufall, sizeof zufall);
        protokoll_offen(&s_p, e->leitung, leitung_uhr(), zufall);
        break;
    case DATEN:
        protokoll_daten(&s_p, e->leitung, leitung_uhr(), e->daten, e->n);
        break;
    case ZU:
        protokoll_zu(&s_p, e->leitung);
        server_freigeben(e->leitung);
        break;
    case SCHALTEN:
        bus_schalten(&s_p.bus, leitung_uhr(), e->ein && s_leitung);
        break;
    case UEBERNEHMEN:
        bus_uebernehmen(&s_p.bus, leitung_uhr(), e->ein && s_leitung);
        break;
    case SUCHEN:
        s_suchwunsch = true;
        break;
    }
}

static void halten_und_suchen(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    bool halten = s_halten > 0;
    if (halten != s_p.bus.haelt) {
        bus_halten(&s_p.bus, halten);
    }
    s_haelt = s_haelt && halten;
    xSemaphoreGive(s_schutz);
    /* Die Suche von der Webseite beginnt, sobald die laufende Anfrage beantwortet ist. */
    if (s_suchwunsch && !halten && bus_ruht(&s_p.bus)) {
        s_suchwunsch = false;
        bus_suchen(&s_p.bus, leitung_uhr());
    }
}

static void senden(void)
{
    if (s_verworfen) {
        /* Unter den verworfenen Rahmen kann das eigene Echo gewesen sein. */
        s_verworfen = false;
        s_p.bus.echo = true;
    }
    uint8_t rahmen[LON_RAHMEN_MAX];
    size_t n = bus_faellig(&s_p.bus, leitung_uhr(), rahmen);
    if (n) {
        lon_ausgang a = leitung_senden(rahmen, n);
        ergebnis_melden(bus_gesendet(&s_p.bus, leitung_uhr(), a));
    }
}

/* true, sobald der Zustand des Senders gespeichert ist. */
static bool stand_ablegen(void)
{
    static uint32_t versucht, rahmen, gehoert, still, getrennt;
    const lon_bus *b = &s_p.bus;
    uint32_t jetzt = leitung_uhr();
    vermittlung_stand s = {
        .sender = bus_sender(&s_p.bus, jetzt), .zaehler = b->zaehler, .angemeldet = s_p.angemeldet >= 0,
        .gekoppelt = s_gespeichert.gekoppelt,
        .sucht = s_suchwunsch || bus_sucht(&s_p.bus)};
    /* Ganze Sekunden zählen, sonst begänne die Stille nach 49 Tagen mit der umlaufenden Uhr von vorn. */
    if (b->zaehler.rahmen != rahmen) {
        rahmen = b->zaehler.rahmen;
        gehoert = jetzt;
        still = 0;
    } else if (jetzt - gehoert >= 1000) {
        gehoert += 1000;
        still++;
    }
    s.still_s = still;
    if (s.sender == LON_HOERT) {
        uint32_t ganz = b->bewaehrt ? LON_HOEREN_MS : LON_HOEREN_ERST_MS;
        s.wartet_s = (ganz - (jetzt - b->hoeren_seit)) / 1000 + 1;
    }
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    s_stand = s;
    xSemaphoreGive(s_schutz);

    sender_stand neu = {.ein = b->ein, .bewaehrt = b->bewaehrt, .belegt = b->belegt, .stoerung = b->stoerung};
    /* Erst mit freiem Sender ist die Einrichtung fertig. Das Speichern wartet, bis am Bus nichts läuft. */
    if (!s.angemeldet || s.sender != LON_FREI) {
        getrennt = jetzt;
    }
    neu.gekoppelt = s_gespeichert.gekoppelt || (jetzt - getrennt >= GEKOPPELT_MS && bus_ruht(&s_p.bus));
    if (memcmp(&neu, &s_gespeichert, sizeof neu) != 0) {
        /* Ob HeatNexus schon gekoppelt war, darf kein Anhalten aufhalten. */
        sender_stand sender = neu;
        sender.gekoppelt = s_gespeichert.gekoppelt;
        bool nebensache = memcmp(&sender, &s_gespeichert, sizeof sender) == 0;
        if (versucht && jetzt - versucht < SPEICHERN_MS) {
            return nebensache;
        }
        versucht = jetzt;
        if (!einstellungen_sender_setzen(neu)) {
            return nebensache;
        }
        s_gespeichert = neu;
        versucht = 0;
    }
    if (s_gespeichert.stoerung) {
        leitung_absturz_vermerkt();
    }
    return true;
}

static void leitung_anschliessen(void)
{
    const board_profil *board = board_profil_von(boardwahl_lesen());
    if (board && !s_leitung) {
        s_p.bus.hoert_sich_nicht = !board->hoert_sich;
        leitung_starten(board, rahmen_melden);
        s_leitung = true;
    }
}

static void aufgabe(void *ctx)
{
    static ereignis e;
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    for (;;) {
        bool da = xQueueReceive(s_ereignisse, &e, pdMS_TO_TICKS(TAKT_MS)) == pdTRUE;
        leitung_anschliessen(); /* vor dem Ereignis: Es kann schon das Einschalten nach der Wahl des Boards sein. */
        if (da) {
            verarbeiten(&e);
        }
        ergebnis_melden(bus_takt(&s_p.bus, leitung_uhr()));
        protokoll_takt(&s_p, leitung_uhr());
        halten_und_suchen();
        senden();
        /* Still ist der Bus erst, wenn auch sein Zustand gespeichert ist: Danach kann ein Neustart folgen. */
        if (stand_ablegen() && s_p.bus.haelt && bus_ruht(&s_p.bus)) {
            s_haelt = true;
        }
        esp_task_wdt_reset();
    }
}

void vermittlung_starten(void)
{
    static const lon_umgebung UMGEBUNG = {.schreiben = server_schreiben, .trennen = server_trennen, .ausweis = ausweis};
    sender_stand s = s_gespeichert = einstellungen_sender();
    s_ereignisse = xQueueCreate(EREIGNISSE, sizeof(ereignis));
    s_schutz = xSemaphoreCreateMutex();
    assert(s_ereignisse && s_schutz);
    protokoll_beginnen(&s_p, &UMGEBUNG, esp_app_get_description()->version);
    bus_beginnen(&s_p.bus, leitung_uhr(), board_sendet_wieder(boardwahl_lesen(), s.ein), s.bewaehrt, s.belegt,
                 leitung_abgestuerzt() || s.stoerung);
    assert(xTaskCreatePinnedToCore(aufgabe, "vermittlung", 6144, NULL, 8, NULL, 1) == pdPASS);
}
