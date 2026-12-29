// Dentro il solo processo di monta-dmg: se libquarantine risponde 150 (il sostituto della quarantena nelle Anathema
// fino alla 0.1.2 non scrive la risposta), si dice al chiamante «file senza quarantena». Ogni altra risposta resta com'è.
#include <stdio.h>
#include <stdlib.h>
#define NON_IN_QUARANTENA (-1)
#define SENZA_RISPOSTA 150
extern int qtn_file_init_with_path(void *, const char *);
extern int qtn_file_init_with_fd(void *, int);
extern int qtn_file_init_with_data(void *, const void *, size_t);
static int esito(const char *nome, int r) {
    if (getenv("HML_SIMULA")) r = SENZA_RISPOSTA;             // solo per le prove
    if (getenv("HML_PARLA")) fprintf(stderr, "quarantena: %s -> %d\n", nome, r);
    if (r == SENZA_RISPOSTA && !getenv("HML_SENZA_RIMEDIO")) return NON_IN_QUARANTENA;
    return r;
}
static int da_path(void *q, const char *p) { return esito("init_with_path", qtn_file_init_with_path(q, p)); }
static int da_fd(void *q, int fd) { return esito("init_with_fd", qtn_file_init_with_fd(q, fd)); }
static int da_dati(void *q, const void *d, size_t n) { return esito("init_with_data", qtn_file_init_with_data(q, d, n)); }
__attribute__((used, section("__DATA,__interpose"))) static struct { const void *nuova, *vecchia; } cambi[] = {
    { (void *)da_path, (void *)qtn_file_init_with_path },
    { (void *)da_fd, (void *)qtn_file_init_with_fd },
    { (void *)da_dati, (void *)qtn_file_init_with_data },
};
int hml_quarantena_presente(void) { return 1; }
