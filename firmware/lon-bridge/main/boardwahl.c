#include "boardwahl.h"

#include <stdio.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "einstellungen.h"
#include "esp_log.h"
#include "firmware.h"
#include "vermittlung.h"

enum {
    SDA = GPIO_NUM_21, SCL = GPIO_NUM_22, TAKT_HZ = 100000, FRIST_MS = 20,
    STROMBAUSTEIN = 0x34, KENNUNG = 0x03, TOUCH = 0x38,
};

static volatile board_nr s_board;
static int s_strombaustein = -1;
static bool s_touch;

#if !CONFIG_LON_EMULATOR
static void merkmale_lesen(void)
{
    i2c_master_bus_config_t k = {
        .i2c_port = -1, .sda_io_num = SDA, .scl_io_num = SCL, .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7, .flags.enable_internal_pullup = true,
    };
    i2c_device_config_t g = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = STROMBAUSTEIN, .scl_speed_hz = TAKT_HZ};
    i2c_master_bus_handle_t bus;
    i2c_master_dev_handle_t geraet;
    if (i2c_new_master_bus(&k, &bus) != ESP_OK) {
        return;
    }
    /* Auf anderen Boards antwortet niemand; das ist kein Fehler. */
    esp_log_level_set("i2c.master", ESP_LOG_NONE);
    if (i2c_master_probe(bus, STROMBAUSTEIN, FRIST_MS) == ESP_OK && i2c_master_bus_add_device(bus, &g, &geraet) == ESP_OK) {
        uint8_t stelle = KENNUNG, wert;
        if (i2c_master_transmit_receive(geraet, &stelle, 1, &wert, 1, FRIST_MS) == ESP_OK) {
            s_strombaustein = wert;
        }
        i2c_master_bus_rm_device(geraet);
        s_touch = i2c_master_probe(bus, TOUCH, FRIST_MS) == ESP_OK;
    }
    i2c_del_master_bus(bus);
    gpio_reset_pin(SDA);
    gpio_reset_pin(SCL);
}
#else
static void merkmale_lesen(void) {}
#endif

/* Nach einem Wechsel beginnt das Board immer mit ausgeschaltetem Sender, auch wenn gleich der Strom ausfällt. */
static bool speichern(board_nr nr, bool wechsel)
{
    sender_stand s = einstellungen_sender();
    s.ein = s.ein && !wechsel;
    return einstellungen_sender_setzen(s) && einstellungen_board_setzen(board_profil_von(nr)->kennung);
}

void boardwahl_starten(void)
{
    merkmale_lesen();
    board_nr erkannt = board_erkennen(s_strombaustein, s_touch), gespeichert = board_suchen(einstellungen_board());
    /* Nach dem Einschalten kann der Touch noch stumm sein, deshalb bleibt ein erkanntes Board gespeichert. */
    if (erkannt && erkannt != gespeichert) {
        speichern(erkannt, gespeichert);
    }
    s_board = erkannt ? erkannt : boardwahl_moeglich(gespeichert) ? gespeichert : BOARD_UNBEKANNT;
}

board_nr boardwahl_lesen(void) { return s_board; }
bool boardwahl_moeglich(board_nr nr) { return board_moeglich(nr, s_strombaustein); }

const char *boardwahl_befund(void)
{
    static char text[48];
    if (s_strombaustein < 0) {
        return "kein Strombaustein";
    }
    snprintf(text, sizeof text, "Strombaustein 0x%02X, Touch %s", s_strombaustein, s_touch ? "ja" : "nein");
    return text;
}

boardwahl_ergebnis boardwahl_setzen(board_nr nr)
{
    if (!boardwahl_moeglich(nr)) {
        return BOARD_FALSCH;
    }
    if (nr == s_board && nr == board_suchen(einstellungen_board())) {
        return BOARD_GESETZT;
    }
    if (s_board && firmware_auf_probe()) {
        return BOARD_NICHT_JETZT; /* Der Wechsel startet neu. */
    }
    if (s_board) {
        vermittlung_schalten(false);
    }
    bool erstes = !s_board, gut = vermittlung_anhalten() && speichern(nr, !erstes);
    if (gut && erstes) {
        s_board = nr;
    }
    vermittlung_weiter();
    if (!gut) {
        ESP_LOGW("board", "Auswahl nicht gespeichert");
    }
    return !gut ? BOARD_NICHT_JETZT : erstes ? BOARD_GESETZT : BOARD_NEUSTART;
}
