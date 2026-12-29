// Dentro il solo processo di monta-dmg: se libquarantine risponde EINVAL (il sostituto della quarantena nelle Anathema
// fino alla 0.1.2; DiskImages2 lo trasforma nel suo errore 150), si dice «file senza quarantena». Il resto non cambia.
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#define NON_IN_QUARANTENA (-1)
extern int _qtn_file_init_with_fd(void *, int);
extern int _qtn_file_to_data(void *, void *, size_t *);
extern int _qtn_file_apply_to_mount_point(void *, const char *);
static int parla(const char *nome, int r) { if (getenv("HML_PARLA")) fprintf(stderr, "quarantena: %s -> %d\n", nome, r); return r; }
static int da_fd(void *q, int fd) {
    int r = _qtn_file_init_with_fd(q, fd);
    if (getenv("HML_SIMULA")) r = EINVAL;                     // solo per le prove
    parla("init_with_fd", r);
    return r == EINVAL && !getenv("HML_SENZA_RIMEDIO") ? NON_IN_QUARANTENA : r;
}
static int in_dati(void *q, void *d, size_t *n) { return parla("to_data", _qtn_file_to_data(q, d, n)); }
static int al_volume(void *q, const char *p) { return parla("apply_to_mount_point", _qtn_file_apply_to_mount_point(q, p)); }
__attribute__((used, section("__DATA,__interpose"))) static struct { const void *nuova, *vecchia; } cambi[] = {
    { (void *)da_fd, (void *)_qtn_file_init_with_fd },
    { (void *)in_dati, (void *)_qtn_file_to_data },
    { (void *)al_volume, (void *)_qtn_file_apply_to_mount_point },
};
int hml_quarantena_presente(void) { return 1; }
