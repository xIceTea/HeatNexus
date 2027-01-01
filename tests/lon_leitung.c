/* Der Bustreiber der LON-Bridge am PC: leitung.c läuft unverändert, Uhr, Anschlüsse und RMT sind nachgebildet. */
#include <assert.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define OFFEN __declspec(dllexport)
#else
#define OFFEN
#endif
#define IRAM_ATTR
#define DRAM_ATTR
#define RTC_NOINIT_ATTR
#define ESP_ERROR_CHECK(x) assert((x) == 0)
#define ESP_OK 0
#define portMAX_DELAY UINT32_MAX
#define pdMS_TO_TICKS(x) (x)

typedef int esp_err_t, BaseType_t;
enum { pdFALSE, pdTRUE, pdPASS = 1, GPIO_MODE_OUTPUT = 0, RMT_CLK_SRC_DEFAULT = 0 };

/* --- Uhr, Anschlüsse und Zufall --- */

static struct {
    int64_t uhr, belegt_bis, aussetzer_ab, aussetzer;
    int ruhepegel, sender_ein, zufall;
    bool endet_nicht;
    int einschaltungen, pullup, beruehrt;
    int angehalten;              /* keine andere Aufgabe kommt dazwischen */
    int64_t geblickt, blind;     /* letzter Blick auf die Leitung, längste Zeit von dort bis zum Einschalten */
} s_welt;

static int64_t esp_timer_get_time(void)
{
    s_welt.uhr += 2;
    if (!s_welt.angehalten && s_welt.aussetzer && s_welt.uhr >= s_welt.aussetzer_ab) {
        s_welt.uhr += s_welt.aussetzer;
        s_welt.aussetzer = 0;
    }
    return s_welt.uhr;
}
static void esp_rom_delay_us(uint32_t us) { s_welt.uhr += us; }
static uint32_t esp_random(void) { return (uint32_t)s_welt.zufall; }

typedef struct { uint64_t pin_bit_mask; int mode; } gpio_config_t;
static esp_err_t gpio_config(const gpio_config_t *c) { s_welt.beruehrt++; return c == NULL; }
static esp_err_t gpio_set_level(int pin, int pegel);
static int gpio_get_level(int pin)
{
    (void)pin;
    s_welt.geblickt = s_welt.uhr;
    return s_welt.uhr < s_welt.belegt_bis ? (int)(s_welt.uhr / 25 % 2) : s_welt.ruhepegel;
}
static esp_err_t gpio_pullup_en(int pin) { s_welt.pullup = pin; return 0; }

/* --- FreeRTOS --- */

typedef struct { uint8_t daten[16][16]; size_t breite, tiefe, n; } *QueueHandle_t;
typedef int *SemaphoreHandle_t;
static jmp_buf s_leer;

/* Bis hierher kann eine andere Aufgabe dazwischenkommen. */
static void vTaskSuspendAll(void)
{
    esp_timer_get_time();
    s_welt.angehalten++;
}
static void xTaskResumeAll(void) { assert(s_welt.angehalten-- == 1); }

static QueueHandle_t xQueueCreate(size_t tiefe, size_t breite)
{
    QueueHandle_t q = calloc(1, sizeof *q);
    assert(tiefe <= 16 && breite <= 16);
    q->tiefe = tiefe;
    q->breite = breite;
    return q;
}
static BaseType_t xQueueSendFromISR(QueueHandle_t q, const void *d, BaseType_t *geweckt)
{
    (void)geweckt;
    if (q->n == q->tiefe) {
        return pdFALSE;
    }
    memcpy(q->daten[q->n++], d, q->breite);
    return pdTRUE;
}
static void xQueuePeek(QueueHandle_t q, void *d, uint32_t frist)
{
    (void)frist;
    if (!q->n) {
        longjmp(s_leer, 1);
    }
    memcpy(d, q->daten[0], q->breite);
}
static void xQueueReceive(QueueHandle_t q, void *d, uint32_t frist)
{
    xQueuePeek(q, d, frist);
    memmove(q->daten[0], q->daten[1], sizeof q->daten[0] * --q->n);
}
static SemaphoreHandle_t xSemaphoreCreateBinary(void) { return calloc(1, sizeof(int)); }
static SemaphoreHandle_t xSemaphoreCreateMutex(void)
{
    SemaphoreHandle_t s = xSemaphoreCreateBinary();
    *s = 1;
    return s;
}
static BaseType_t xSemaphoreTake(SemaphoreHandle_t s, uint32_t frist)
{
    if (*s) {
        *s = 0;
        return pdTRUE;
    }
    assert(frist != portMAX_DELAY && (!frist || !s_welt.angehalten));
    s_welt.uhr += (int64_t)frist * 1000;
    return pdFALSE;
}
static void xSemaphoreGive(SemaphoreHandle_t s) { *s = 1; }
static void xSemaphoreGiveFromISR(SemaphoreHandle_t s, BaseType_t *geweckt) { *s = 1, *geweckt = pdFALSE; }
static BaseType_t xTaskCreatePinnedToCore(void (*f)(void *), const char *n, int t, void *c, int p, void *h, int k)
{
    (void)f, (void)n, (void)t, (void)c, (void)p, (void)h, (void)k;
    return pdPASS;
}

/* --- RMT --- */

typedef union {
    struct { uint16_t duration0 : 15, level0 : 1, duration1 : 15, level1 : 1; };
    uint32_t val;
} rmt_symbol_word_t;
typedef int *rmt_channel_handle_t, *rmt_encoder_handle_t;
typedef struct { uint32_t signal_range_min_ns, signal_range_max_ns; } rmt_receive_config_t;
typedef struct { int loop_count; struct { int queue_nonblocking; } flags; } rmt_transmit_config_t;
typedef struct { int leer; } rmt_copy_encoder_config_t;
typedef struct { const rmt_symbol_word_t *received_symbols; size_t num_symbols; } rmt_rx_done_event_data_t;
typedef struct { size_t num_symbols; } rmt_tx_done_event_data_t;
typedef struct {
    int gpio_num, clk_src;
    uint32_t resolution_hz;
    size_t mem_block_symbols, trans_queue_depth;
} rmt_tx_channel_config_t, rmt_rx_channel_config_t;
typedef struct { bool (*on_trans_done)(rmt_channel_handle_t, const rmt_tx_done_event_data_t *, void *); } rmt_tx_event_callbacks_t;
typedef struct { bool (*on_recv_done)(rmt_channel_handle_t, const rmt_rx_done_event_data_t *, void *); } rmt_rx_event_callbacks_t;

static rmt_symbol_word_t *s_ziel, s_gesendet[600];
static size_t s_ziel_max, s_gesendet_n;
static rmt_tx_event_callbacks_t s_tx_ruf;
static rmt_rx_event_callbacks_t s_rx_ruf;

static esp_err_t rmt_new_tx_channel(const rmt_tx_channel_config_t *c, rmt_channel_handle_t *h) { *h = NULL; return c->resolution_hz != 10000000; }
static esp_err_t rmt_new_rx_channel(const rmt_rx_channel_config_t *c, rmt_channel_handle_t *h) { *h = NULL; return c->resolution_hz != 10000000; }
static esp_err_t rmt_new_copy_encoder(const rmt_copy_encoder_config_t *c, rmt_encoder_handle_t *h) { *h = NULL; return c == NULL; }
static esp_err_t rmt_enable(rmt_channel_handle_t h) { (void)h; return 0; }
static esp_err_t rmt_disable(rmt_channel_handle_t h) { (void)h; return 0; }
static esp_err_t rmt_tx_register_event_callbacks(rmt_channel_handle_t h, const rmt_tx_event_callbacks_t *r, void *c) { (void)h, (void)c; s_tx_ruf = *r; return 0; }
static esp_err_t rmt_rx_register_event_callbacks(rmt_channel_handle_t h, const rmt_rx_event_callbacks_t *r, void *c) { (void)h, (void)c; s_rx_ruf = *r; return 0; }
static esp_err_t rmt_receive(rmt_channel_handle_t h, void *ziel, size_t groesse, const rmt_receive_config_t *c)
{
    (void)h, (void)c;
    s_ziel = ziel;
    s_ziel_max = groesse / sizeof *s_ziel;
    return 0;
}
static esp_err_t rmt_transmit(rmt_channel_handle_t h, rmt_encoder_handle_t e, const void *daten, size_t n, const rmt_transmit_config_t *c)
{
    (void)h, (void)e;
    /* Zwischen dem Einschalten und dem Senden darf keine andere Aufgabe laufen und nichts warten. */
    assert(s_welt.angehalten == 1 && c->flags.queue_nonblocking);
    memcpy(s_gesendet, daten, n);
    s_gesendet_n = n / sizeof s_gesendet[0];
    for (size_t i = 0; i < s_gesendet_n; i++) {
        s_welt.uhr += (s_gesendet[i].duration0 + s_gesendet[i].duration1) / 10;
    }
    if (!s_welt.endet_nicht) {
        rmt_tx_done_event_data_t d = {s_gesendet_n};
        s_tx_ruf.on_trans_done(h, &d, NULL);
    }
    return 0;
}

#include "leitung.c"

static esp_err_t gpio_set_level(int pin, int pegel)
{
    const int an = s_board.pegel_an;
    s_welt.beruehrt++;
    if (pin == s_board.sender_ein) {
        assert(pegel != an || s_welt.angehalten);
        s_welt.einschaltungen += pegel == an && s_welt.sender_ein != an;
        if (pegel == an && s_welt.uhr - s_welt.geblickt > s_welt.blind) {
            s_welt.blind = s_welt.uhr - s_welt.geblickt;
        }
        s_welt.sender_ein = pegel;
    }
    return 0;
}

/* --- Zugang der Tests --- */

typedef void (*gemeldet_f)(int befund, int eigen, int n, const uint8_t *rahmen);
static gemeldet_f s_melden;
static void melden(const leitung_rahmen *f) { s_melden(f->befund, f->eigen, f->n, f->rahmen); }

OFFEN void l_starten(int board, gemeldet_f f)
{
    /* Die Drossel des Treibers bleibt stehen; zehn Sekunden später ist sie wieder frei. */
    int64_t uhr = s_welt.uhr + 10000000;
    memset(&s_welt, 0, sizeof s_welt);
    s_welt.uhr = uhr;
    s_marke = 0;
    s_naechster = 0;
    s_unlesbar_n = 0;
    s_schutz = NULL;
    s_sendet = false;
    s_melden = f;
    s_welt.sender_ein = -1;
    s_empfaenger = NULL;
    if (board) {
        leitung_starten(board_profil_von((board_nr)board), melden);
    }
}
OFFEN void l_belegt(int64_t us) { s_welt.belegt_bis = s_welt.uhr + us; }
OFFEN void l_ruhepegel(int pegel) { s_welt.ruhepegel = pegel; }
OFFEN void l_zufall(int z) { s_welt.zufall = z; }
OFFEN void l_aussetzer(int64_t nach, int64_t us) { s_welt.aussetzer_ab = s_welt.uhr + nach, s_welt.aussetzer = us; }
OFFEN void l_endet_nicht(bool b) { s_welt.endet_nicht = b; }
OFFEN void l_uhr_vor(int64_t us) { s_welt.uhr = us; }
OFFEN void l_warten(int64_t us) { s_welt.uhr += us; }
OFFEN int64_t l_uhr(void) { return s_welt.uhr; }
OFFEN bool l_sender_ein(void) { return s_welt.sender_ein == s_board.pegel_an; }
/* Anschluss des Schalters, sein Pegel und der Pull-up; und wie oft überhaupt ein Anschluss gestellt wurde. */
OFFEN int l_schalter(void) { return s_board.sender_ein; }
OFFEN int l_pegel(void) { return s_welt.sender_ein; }
OFFEN int l_pullup(void) { return s_welt.pullup; }
OFFEN int l_beruehrt(void) { return s_welt.beruehrt; }
OFFEN int l_einschaltungen(void) { return s_welt.einschaltungen; }
OFFEN int l_blind(void) { return (int)s_welt.blind; }
OFFEN bool l_marke(void) { return leitung_abgestuerzt(); }
OFFEN int l_senden(const uint8_t *r, size_t n) { return leitung_senden(r, n); }
OFFEN size_t l_gesendet(uint16_t *pulse, uint8_t *pegel)
{
    for (size_t i = 0; i < s_gesendet_n; i++) {
        pulse[2 * i] = s_gesendet[i].duration0, pulse[2 * i + 1] = s_gesendet[i].duration1;
        pegel[2 * i] = s_gesendet[i].level0, pegel[2 * i + 1] = s_gesendet[i].level1;
    }
    return 2 * s_gesendet_n;
}
/* Pulse am Empfänger; der Baustein liefert bei vertauschten Adern die umgekehrten Pegel. */
OFFEN void l_empfang(const uint16_t *pulse, size_t n, int anfang)
{
    size_t k = (n + 1) / 2 < s_ziel_max ? (n + 1) / 2 : s_ziel_max;
    for (size_t i = 0; i < k; i++) {
        s_ziel[i] = (rmt_symbol_word_t){.level0 = anfang, .duration0 = pulse[2 * i], .level1 = !anfang,
                                        .duration1 = 2 * i + 1 < n ? pulse[2 * i + 1] : 0};
    }
    rmt_rx_done_event_data_t d = {s_ziel, k};
    s_rx_ruf.on_recv_done(NULL, &d, NULL);
}
OFFEN void l_verarbeiten(void)
{
    if (!setjmp(s_leer)) {
        empfang_aufgabe(NULL);
    }
}
OFFEN size_t l_unlesbar(size_t nr, uint16_t *pulse)
{
    uint32_t zeit;
    return leitung_unlesbar(nr, &zeit, pulse);
}
