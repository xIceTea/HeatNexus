#include "leitung.h"

#include <string.h>

#include "driver/gpio.h"
#include "driver/rmt_rx.h"
#include "driver/rmt_tx.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "esp_random.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

enum {
    TAKT_HZ = 10000000,
    EMPFANG_SYMBOLE = 448,       /* sieben der acht Speicherblöcke */
    PUFFER = 4,
    RUHE_NS = 40000,             /* länger als jeder Puls, kürzer als das Halten am Ende */
    STOERIMPULS_NS = 1000,
    FREI_US = 3000,              /* Ruhe vor dem Senden, länger als die Wartezeit jedes Geräts */
    SCHLITZ_US = 400,
    SCHLITZE = 16,
    FREI_FRIST_US = 200000,
    LUECKE_US = 100,
    SENDER_EIN_US = 20,
    SENDEN_FRIST_MS = 20,
    MARKE = 0x4C4F4E21,
    PULSE_MIN = 8,               /* weniger ist eine einzelne Flanke, etwa beim Abschalten des Senders */
};

typedef struct {
    uint8_t puffer;
    bool eigen;
    uint16_t symbole;
    uint32_t zeit;
} rohdaten;

/* Eine Kopie, denn der Interrupt braucht sie auch, während der Flash beschrieben wird. */
static board_profil s_board;
static rmt_channel_handle_t s_empfang, s_senden;
static rmt_encoder_handle_t s_kopie;
static QueueHandle_t s_roh;
static SemaphoreHandle_t s_fertig;
static rmt_symbol_word_t s_puffer[PUFFER][EMPFANG_SYMBOLE];
static uint8_t s_naechster;
static volatile bool s_sendet;
static SemaphoreHandle_t s_schutz;
static struct {
    uint32_t zeit;
    uint16_t n, pulse[LEITUNG_PULSE];
} s_unlesbar[LEITUNG_UNLESBARE];
static size_t s_unlesbar_n;
/* Übersteht einen Neustart, nicht aber das Abschalten der Versorgung. */
static RTC_NOINIT_ATTR uint32_t s_marke, s_angenommen;
static void (*s_empfaenger)(const leitung_rahmen *);

static DRAM_ATTR const rmt_receive_config_t EMPFANG = {
    .signal_range_min_ns = STOERIMPULS_NS,
    .signal_range_max_ns = RUHE_NS,
};

static inline void IRAM_ATTR sender_stellen(bool an)
{
    gpio_set_level(s_board.sender_ein, an ? s_board.pegel_an : !s_board.pegel_an);
}

uint32_t leitung_uhr(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static bool IRAM_ATTR empfangen_isr(rmt_channel_handle_t kanal, const rmt_rx_done_event_data_t *e, void *ctx)
{
    BaseType_t geweckt = pdFALSE;
    rohdaten r = {
        .puffer = s_naechster,
        .eigen = s_sendet,
        .symbole = (uint16_t)e->num_symbols,
        .zeit = (uint32_t)(esp_timer_get_time() / 1000),
    };
    /* Ist die Warteschlange voll, geht dieser Rahmen verloren und sein Puffer wird wieder benutzt. */
    if (xQueueSendFromISR(s_roh, &r, &geweckt) == pdTRUE) {
        s_naechster = (s_naechster + 1) % PUFFER;
    }
    rmt_receive(kanal, s_puffer[s_naechster], sizeof s_puffer[0], &EMPFANG);
    return geweckt == pdTRUE;
}

static bool IRAM_ATTR gesendet_isr(rmt_channel_handle_t kanal, const rmt_tx_done_event_data_t *e, void *ctx)
{
    BaseType_t geweckt = pdFALSE;
    sender_stellen(false);
    s_sendet = false;
    xSemaphoreGiveFromISR(s_fertig, &geweckt);
    return geweckt == pdTRUE;
}

bool leitung_abgestuerzt(void) { return s_marke == MARKE || s_angenommen == MARKE; }
void leitung_absturz_vermerkt(void) { s_marke = s_angenommen = 0; }
void leitung_absturz_annehmen(void) { s_angenommen = MARKE; }

size_t leitung_unlesbar(size_t nr, uint32_t *zeit, uint16_t pulse[LEITUNG_PULSE])
{
    size_t n = 0;
    if (!s_schutz) {
        return 0; /* noch kein Board, also nie etwas empfangen */
    }
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    if (nr < LEITUNG_UNLESBARE && nr < s_unlesbar_n) {
        size_t i = (s_unlesbar_n - 1 - nr) % LEITUNG_UNLESBARE;
        n = s_unlesbar[i].n;
        *zeit = s_unlesbar[i].zeit;
        memcpy(pulse, s_unlesbar[i].pulse, n * sizeof pulse[0]);
    }
    xSemaphoreGive(s_schutz);
    return n;
}

static void unlesbar_merken(uint32_t zeit, const uint16_t *pulse, size_t n)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    size_t i = s_unlesbar_n++ % LEITUNG_UNLESBARE;
    s_unlesbar[i].zeit = zeit;
    s_unlesbar[i].n = (uint16_t)n;
    memcpy(s_unlesbar[i].pulse, pulse, n * sizeof pulse[0]);
    xSemaphoreGive(s_schutz);
}

static void empfang_aufgabe(void *ctx)
{
    static uint16_t pulse[2 * EMPFANG_SYMBOLE + 1];
    static leitung_rahmen f;
    rohdaten r;
    for (;;) {
        xQueuePeek(s_roh, &r, portMAX_DELAY);
        for (size_t i = 0; i < r.symbole; i++) {
            pulse[2 * i] = s_puffer[r.puffer][i].duration0;
            pulse[2 * i + 1] = s_puffer[r.puffer][i].duration1;
        }
        /* Erst jetzt ist der Puffer frei. */
        xQueueReceive(s_roh, &r, 0);
        pulse[2 * r.symbole] = 0;
        size_t n, anzahl = 0;
        uint32_t takte = 0;
        while (pulse[anzahl]) {
            takte += pulse[anzahl++];
        }
        if (anzahl < PULSE_MIN) {
            continue;
        }
        f.befund = lon_dekodieren(pulse, anzahl + 1, f.rahmen, &n);
        if (f.befund != LON_GUT) {
            unlesbar_merken(r.zeit, pulse, anzahl);
        }
        f.dauer = (uint16_t)(takte / (TAKT_HZ / 1000) + 1);
        f.n = (uint8_t)n;
        f.eigen = r.eigen;
        f.zeit = r.zeit;
        s_empfaenger(&f);
    }
}

void leitung_starten(const board_profil *board, void (*empfangen)(const leitung_rahmen *))
{
    s_board = *board;
    s_empfaenger = empfangen;
    sender_stellen(false);
    gpio_config_t aus = {.pin_bit_mask = 1ULL << s_board.sender_ein, .mode = GPIO_MODE_OUTPUT};
    ESP_ERROR_CHECK(gpio_config(&aus));

    s_roh = xQueueCreate(PUFFER - 1, sizeof(rohdaten));
    s_fertig = xSemaphoreCreateBinary();
    s_schutz = xSemaphoreCreateMutex();
    assert(s_roh && s_fertig && s_schutz);

    rmt_tx_channel_config_t tx = {
        .gpio_num = s_board.senden, .clk_src = RMT_CLK_SRC_DEFAULT, .resolution_hz = TAKT_HZ,
        .mem_block_symbols = 64, .trans_queue_depth = 1,
    };
    rmt_rx_channel_config_t rx = {
        .gpio_num = s_board.empfang, .clk_src = RMT_CLK_SRC_DEFAULT, .resolution_hz = TAKT_HZ,
        .mem_block_symbols = EMPFANG_SYMBOLE,
    };
    rmt_copy_encoder_config_t kopie = {};
    rmt_tx_event_callbacks_t tx_ruf = {.on_trans_done = gesendet_isr};
    rmt_rx_event_callbacks_t rx_ruf = {.on_recv_done = empfangen_isr};
    ESP_ERROR_CHECK(rmt_new_tx_channel(&tx, &s_senden));
    ESP_ERROR_CHECK(rmt_new_rx_channel(&rx, &s_empfang));
    if (s_board.pullup) {
        ESP_ERROR_CHECK(gpio_pullup_en(s_board.empfang));
    }
    ESP_ERROR_CHECK(rmt_new_copy_encoder(&kopie, &s_kopie));
    ESP_ERROR_CHECK(rmt_tx_register_event_callbacks(s_senden, &tx_ruf, NULL));
    ESP_ERROR_CHECK(rmt_rx_register_event_callbacks(s_empfang, &rx_ruf, NULL));
    ESP_ERROR_CHECK(rmt_enable(s_senden));
    ESP_ERROR_CHECK(rmt_enable(s_empfang));
    assert(xTaskCreatePinnedToCore(empfang_aufgabe, "empfang", 4096, NULL, 12, NULL, 1) == pdPASS);
    ESP_ERROR_CHECK(rmt_receive(s_empfang, s_puffer[0], sizeof s_puffer[0], &EMPFANG));
}

/* Eine Flanke kommt spätestens nach 25,6 us; die Abfrage sieht jeden fremden Rahmen.
 * Stand die Aufgabe selbst länger still, gilt die Leitung als belegt. Zurück kommt der Zeitpunkt des
 * letzten Blicks auf die freie Leitung, sonst 0. */
static int64_t auf_freie_leitung_warten(void)
{
    int64_t beginn = esp_timer_get_time(), flanke = beginn, zuletzt = beginn;
    int64_t ruhe = FREI_US + (int64_t)(esp_random() % SCHLITZE) * SCHLITZ_US;
    int pegel = gpio_get_level(s_board.empfang);
    for (;;) {
        int64_t jetzt = esp_timer_get_time();
        int neu = gpio_get_level(s_board.empfang);
        if (neu != pegel || jetzt - zuletzt > LUECKE_US) {
            pegel = neu;
            flanke = jetzt;
        }
        zuletzt = jetzt;
        if (jetzt - flanke >= ruhe) {
            return jetzt;
        }
        if (jetzt - beginn >= FREI_FRIST_US) {
            return 0;
        }
    }
}

lon_ausgang leitung_senden(const uint8_t *rahmen, size_t n)
{
    static lon_drossel drossel;
    static uint16_t pulse[LON_PULSE_MAX + 1];
    static rmt_symbol_word_t symbole[LON_PULSE_MAX / 2 + 1];
    size_t k = lon_kodieren(rahmen, n, pulse, LON_PULSE_MAX);
    /* Ohne Board ist kein Anschluss eingerichtet. */
    if (!s_empfaenger || k == 0 || lon_zu_oft(&drossel, (uint64_t)esp_timer_get_time() / 1000)) {
        return LON_SENDEFEHLER;
    }
    if (k % 2) {
        /* Eine Länge 0 beendete das Senden vorzeitig, deshalb wird der letzte Puls geteilt. */
        pulse[k - 1] -= LON_HALB_TAKTE;
        pulse[k++] = LON_HALB_TAKTE;
    }
    for (size_t i = 0; i < k / 2; i++) {
        symbole[i] = (rmt_symbol_word_t){
            .level0 = 1, .duration0 = pulse[2 * i], .level1 = 0, .duration1 = pulse[2 * i + 1],
        };
    }
    static const rmt_transmit_config_t EINMAL = {.flags.queue_nonblocking = 1};
    xSemaphoreTake(s_fertig, 0);
    int64_t frei = auf_freie_leitung_warten();
    if (!frei) {
        return LON_LEITUNG_BELEGT;
    }
    /* Bis das Senden läuft, kommt keine andere Aufgabe dazwischen: Inzwischen könnte ein Gerät senden,
     * oder der eingeschaltete Sender hielte die Leitung fest. */
    vTaskSuspendAll();
    bool frisch = esp_timer_get_time() - frei <= LUECKE_US, gut = false;
    if (frisch) {
        s_marke = MARKE;
        s_sendet = true;
        sender_stellen(true);
        esp_rom_delay_us(SENDER_EIN_US);
        gut = rmt_transmit(s_senden, s_kopie, symbole, k / 2 * sizeof symbole[0], &EINMAL) == ESP_OK;
    }
    xTaskResumeAll();
    if (!frisch) {
        return LON_LEITUNG_BELEGT;
    }
    gut = gut && xSemaphoreTake(s_fertig, pdMS_TO_TICKS(SENDEN_FRIST_MS)) == pdTRUE;
    sender_stellen(false);
    s_sendet = false;
    if (!gut) {
        rmt_disable(s_senden);
        rmt_enable(s_senden);
        return LON_SENDEFEHLER;
    }
    s_marke = 0;
    return LON_GESENDET;
}
