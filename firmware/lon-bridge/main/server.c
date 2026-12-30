#include "server.h"

#include <errno.h>
#include <fcntl.h>
#include <string.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "vermittlung.h"

static const char *TAG = "server";

/* Annehmen und Lesen macht der Server, Schließen nur die Vermittlung: So trifft nie eine
 * Zeile eine schon neu vergebene Leitung. */
static struct {
    int fd;
    volatile enum { FREI, OFFEN, ENDET } stand;
} s_leitung[LON_LEITUNGEN];

void server_schreiben(void *ctx, int leitung, const char *zeile)
{
    size_t n = strlen(zeile);
    if (s_leitung[leitung].stand != FREI && send(s_leitung[leitung].fd, zeile, n, MSG_DONTWAIT) != (ssize_t)n) {
        /* Wer nicht liest, hält die Bridge nicht auf. */
        shutdown(s_leitung[leitung].fd, SHUT_RDWR);
    }
}

void server_trennen(void *ctx, int leitung)
{
    if (s_leitung[leitung].stand != FREI) {
        shutdown(s_leitung[leitung].fd, SHUT_RDWR);
    }
}

void server_freigeben(int leitung)
{
    close(s_leitung[leitung].fd);
    s_leitung[leitung].stand = FREI;
}

static int horchen(void)
{
    struct sockaddr_in ort = {.sin_family = AF_INET, .sin_port = htons(SERVER_PORT), .sin_addr.s_addr = INADDR_ANY};
    int ja = 1, fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &ja, sizeof ja) != 0 ||
        bind(fd, (struct sockaddr *)&ort, sizeof ort) != 0 || listen(fd, 2) != 0) {
        ESP_LOGE(TAG, "Port %d: %s", SERVER_PORT, strerror(errno));
        abort();
    }
    return fd;
}

static void annehmen(int horcher, int leitung)
{
    int ja = 1, ruhe = 60, takt = 10, versuche = 3, fd = accept(horcher, NULL, NULL);
    if (fd < 0) {
        return;
    }
    setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &ja, sizeof ja);
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPIDLE, &ruhe, sizeof ruhe);
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPINTVL, &takt, sizeof takt);
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPCNT, &versuche, sizeof versuche);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &ja, sizeof ja);
    s_leitung[leitung].fd = fd;
    s_leitung[leitung].stand = OFFEN;
    vermittlung_offen(leitung);
}

static void lesen(int leitung)
{
    char stueck[VERMITTLUNG_STUECK];
    ssize_t n = recv(s_leitung[leitung].fd, stueck, sizeof stueck, MSG_DONTWAIT);
    if (n > 0) {
        vermittlung_daten(leitung, stueck, (size_t)n);
    } else if (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK)) {
        s_leitung[leitung].stand = ENDET;
        vermittlung_zu(leitung);
    }
}

static void aufgabe(void *ctx)
{
    int horcher = horchen();
    for (;;) {
        fd_set bereit;
        struct timeval kurz = {.tv_usec = 20000};
        int hoechste = horcher, freie = -1;
        FD_ZERO(&bereit);
        for (int i = 0; i < LON_LEITUNGEN; i++) {
            if (s_leitung[i].stand == OFFEN) {
                FD_SET(s_leitung[i].fd, &bereit);
                hoechste = s_leitung[i].fd > hoechste ? s_leitung[i].fd : hoechste;
            } else if (s_leitung[i].stand == FREI) {
                freie = i;
            }
        }
        /* Ohne freie Leitung wartet die nächste Verbindung, bis die Vermittlung Platz geschaffen hat. */
        if (freie >= 0) {
            FD_SET(horcher, &bereit);
        }
        int n = select(hoechste + 1, &bereit, NULL, NULL, freie < 0 ? &kurz : NULL);
        if (n <= 0) {
            vTaskDelay(pdMS_TO_TICKS(n ? 100 : 1));
            continue;
        }
        for (int i = 0; i < LON_LEITUNGEN; i++) {
            if (s_leitung[i].stand == OFFEN && FD_ISSET(s_leitung[i].fd, &bereit)) {
                lesen(i);
            }
        }
        if (FD_ISSET(horcher, &bereit)) {
            annehmen(horcher, freie);
        }
    }
}

void server_starten(void)
{
    assert(xTaskCreatePinnedToCore(aufgabe, "server", 4096, NULL, 5, NULL, 0) == pdPASS);
}
