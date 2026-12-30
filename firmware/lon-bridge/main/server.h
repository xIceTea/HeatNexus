/* TCP-Server des Zeilenprotokolls. Die Vermittlung schreibt und gibt Leitungen frei. */
#pragma once

enum { SERVER_PORT = 7654 };

void server_starten(void);
void server_schreiben(void *ctx, int leitung, const char *zeile);
void server_trennen(void *ctx, int leitung);
void server_freigeben(int leitung);
