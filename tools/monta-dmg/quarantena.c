// Dentro il solo processo di monta-dmg: se libquarantine risponde 150 (il sostituto della quarantena nelle Anathema
// fino alla 0.1.2 non scrive la risposta), si dice al chiamante «file senza quarantena». Ogni altra risposta resta com'è.
#include <stdio.h>
#include <stdlib.h>
#define NON_IN_QUARANTENA (-1)
#define SENZA_RISPOSTA 150
extern int _qtn_file_init_with_fd(void *, int);
static int esito(const char *nome, int r) {
    if (getenv("HML_SIMULA")) r = SENZA_RISPOSTA;             // solo per le prove
    if (getenv("HML_PARLA")) fprintf(stderr, "quarantena: %s -> %d\n", nome, r);
    if (r == SENZA_RISPOSTA && !getenv("HML_SENZA_RIMEDIO")) return NON_IN_QUARANTENA;
    return r;
}
static int da_fd(void *q, int fd) { return esito("init_with_fd", _qtn_file_init_with_fd(q, fd)); }
__attribute__((used, section("__DATA,__interpose"))) static struct { const void *nuova, *vecchia; } cambi[] = {
    { (void *)da_fd, (void *)_qtn_file_init_with_fd },
};
int hml_quarantena_presente(void) { return 1; }
