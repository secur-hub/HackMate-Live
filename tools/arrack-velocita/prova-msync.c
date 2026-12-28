/* Prova dura del codice di msync da solo, senza Wine: fili e processi si contendono gli stessi oggetti.
 * Se una sveglia si perde, qualcuno resta ad aspettare un oggetto libero e la prova lo dice.
 *   prova-msync [secondi]      Si compila su Mac e, con gli os_sync_* finti di prova-msync.sh, su Linux. */
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#ifdef V_SEGNALI
/* Lo stesso rinvio dei segnali che ntdll fa con il suo thread_data */
static __thread volatile int chiusi, rimandato; static volatile long presi, rinviati;
#define DMSYNC_SIG_DEFER struct guardia
struct guardia { int x; };
static inline void dmsync_sig_enter(struct guardia *g) { g->x = 0; chiusi++; __asm__ __volatile__("" ::: "memory"); }
static inline void dmsync_sig_leave(const struct guardia *g) { (void)g; __asm__ __volatile__("" ::: "memory"); if (--chiusi || !rimandato) return; rimandato = 0; pthread_kill(pthread_self(), SIGUSR1); }
#ifdef V_CORSIA
#define DMSYNC_FAST
struct thread_data;
static inline void dmsync_sig_enter_data(struct guardia *g, struct thread_data *d) { (void)d; dmsync_sig_enter(g); }
static inline void dmsync_use_kernel(const struct guardia *g) { (void)g; }
#endif
static void usr1(int s) { (void)s; if (chiusi) { rimandato = 1; __sync_fetch_and_add(&rinviati, 1); return; } __sync_fetch_and_add(&presi, 1); }
#else
static volatile long presi, rinviati; static void usr1(int s) { (void)s; __sync_fetch_and_add(&presi, 1); }
#endif
#include "darwin_msync.c"
#include <sys/wait.h>
#ifdef V_CORSIA
/* Come fa ntdll: prima la corsia veloce, e solo se non basta la strada normale. */
static int set_(darwin_msync_t *c, uint32_t s, int32_t *o) { int32_t x; return darwin_msync_fast_event(c, NULL, s, 1, &x) ? darwin_msync_set_event(c, s, o) : 0; }
static int reset_(darwin_msync_t *c, uint32_t s, int32_t *o) { int32_t x; return darwin_msync_fast_event(c, NULL, s, 0, &x) ? darwin_msync_reset_event(c, s, o) : 0; }
static int dai_(darwin_msync_t *c, uint32_t s, uint32_t n, uint32_t *o) { uint32_t x; return darwin_msync_fast_release_semaphore(c, NULL, s, n, &x) ? darwin_msync_release_semaphore(c, s, n, o) : 0; }
static int rendi_(darwin_msync_t *c, uint32_t s, uint32_t me, int32_t *o) { int32_t x; return darwin_msync_fast_release_mutex(c, NULL, s, me, &x) ? darwin_msync_release_mutex(c, s, me, o) : 0; }
static int aspetta_(darwin_msync_t *c, uint32_t me, uint32_t n, const uint32_t *s, uint32_t tutti, uint32_t al, uint64_t t, uint32_t *o) {
    if (!tutti) for (uint32_t j = 0; j < n; j++) { int rc = darwin_msync_fast_take(c, NULL, s[j], me); if (!rc || rc == DMSYNC_ABANDONED) { *o = j; return rc; } if (rc != DMSYNC_TIMEOUT) break; }
    return darwin_msync_wait(c, me, n, s, tutti, al, t, o);
}
#define darwin_msync_set_event set_
#define darwin_msync_reset_event reset_
#define darwin_msync_release_semaphore dai_
#define darwin_msync_release_mutex rendi_
#define darwin_msync_wait aspetta_
#endif

static darwin_msync_t *m; static uint32_t A, B, C, X, STOP, MAN;
struct comune { volatile long fatti, presiA, presiB, presiC, dentro, male, vivi, sempre, smetti; } *co;
static double ora(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
static void errore(const char *s) { printf("FAIL %s\n", s); fflush(stdout); __sync_fetch_and_add(&co->male, 1); }
static unsigned caso(unsigned *r) { *r = *r * 1103515245u + 12345u; return *r >> 16; }

/* Prende da A, B, C in tutti i modi: da solo, uno fra tanti, tutti insieme, con scadenze brevi. Finisce con STOP. */
static void *consuma(void *p) {
    unsigned r = (unsigned)(uintptr_t)p * 7919u + (unsigned)getpid(); uint32_t me = (uint32_t)(uintptr_t)p, i;
    __sync_fetch_and_add(&co->vivi, 1);
    for (;;) {
        /* Con «sempre» tutti aspettano senza scadenza, su tutti gli oggetti e in ordine diverso: una sveglia persa resta persa. */
        unsigned k = co->sempre ? 0 : caso(&r) % 5; int rc; uint64_t t = (caso(&r) % 2000) * 1000ull;
        if (k < 2) {
            uint32_t s[4] = {A, B, C, STOP}, g = caso(&r) % 4, x = s[g], y; s[g] = s[0]; s[0] = x; y = 1 + caso(&r) % 3; x = s[y]; s[y] = s[3]; s[3] = x;
            rc = darwin_msync_wait(m, me, 4, s, 0, 0, k ? t : DMSYNC_TIMEOUT_INFINITE, &i);
            if (!rc) { if (s[i] == STOP) break; __sync_fetch_and_add(s[i] == A ? &co->presiA : s[i] == B ? &co->presiB : &co->presiC, 1); }
        }
        else if (k == 2) { uint32_t s[3] = {STOP, C, B}; rc = darwin_msync_wait(m, me, 3, s, 0, 0, t, &i); if (!rc) { if (!i) break; __sync_fetch_and_add(i == 1 ? &co->presiC : &co->presiB, 1); } }
        else if (k == 3) { uint32_t s[2] = {A, C}; rc = darwin_msync_wait(m, me, 2, s, 1, 0, (caso(&r) % 500) * 1000ull, &i); if (!rc) { __sync_fetch_and_add(&co->presiA, 1); __sync_fetch_and_add(&co->presiC, 1); } }
        else { rc = darwin_msync_wait(m, me, 1, &B, 0, 0, (caso(&r) % 300) * 1000ull, &i); if (!rc) __sync_fetch_and_add(&co->presiB, 1); }
        if (rc < 0 || rc == DMSYNC_ABANDONED) { errore("attesa rifiutata"); break; }
    }
    __sync_fetch_and_sub(&co->vivi, 1); return NULL;
}
static void *chiave(void *p) { /* un mutex preso con attese doppie: dentro ce n'è uno solo */
    uint32_t me = (uint32_t)(uintptr_t)p + 1000u, i, s[2] = {X, STOP};
    __sync_fetch_and_add(&co->vivi, 1);
    while (!co->smetti) {
        int rc = (co->fatti & 1) ? darwin_msync_wait(m, me, 2, s, 0, 0, DMSYNC_TIMEOUT_INFINITE, &i) : darwin_msync_wait(m, me, 1, &X, 0, 0, 2000000ull, &i);
        if (rc == DMSYNC_TIMEOUT) continue;
        if (rc) { errore("mutex rifiutato"); break; }
        if (i == 1) break;
        if (__sync_add_and_fetch(&co->dentro, 1) != 1) errore("due fili dentro il mutex");
        __sync_fetch_and_sub(&co->dentro, 1); __sync_fetch_and_add(&co->fatti, 1);
        if (darwin_msync_release_mutex(m, X, me, NULL)) errore("mutex non reso");
    }
    __sync_fetch_and_sub(&co->vivi, 1); return NULL;
}
static uint32_t pa, pb; static volatile int fine;
static void *rimbalza(void *u) { uint32_t i; (void)u; for (;;) { darwin_msync_wait(m, 7, 1, &pa, 0, 0, DMSYNC_TIMEOUT_INFINITE, &i); if (fine) return NULL; darwin_msync_set_event(m, pb, NULL); } }
static long vale(uint32_t s) { uint32_t c = 0, x; darwin_msync_query_semaphore(m, s, &c, &x); return c; }

int main(int n, char **v) {
    int secondi = n > 1 ? atoi(v[1]) : 6; char nome[] = "/tmp/msync-XXXXXX"; int fd = mkstemp(nome); unlink(nome);
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_handler = usr1; sigaction(SIGUSR1, &sa, NULL); setvbuf(stdout, NULL, _IONBF, 0);
    co = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANON, -1, 0);
    if (!(m = darwin_msync_create_from_fd(fd))) { puts("FAIL memoria condivisa"); return 1; }
    A = darwin_msync_alloc_semaphore(m, 0, 1000000); B = darwin_msync_alloc_semaphore(m, 0, 1000000); C = darwin_msync_alloc_semaphore(m, 0, 1000000);
    X = darwin_msync_alloc_mutex(m, 0, 0); STOP = darwin_msync_alloc_event(m, 1, 0, 0); MAN = darwin_msync_alloc_event(m, 1, 0, 0);
    double t0 = ora(); long k = 0; uint32_t i;
    for (k = 0; k < 300000; k++) { darwin_msync_set_event(m, MAN, NULL); darwin_msync_reset_event(m, MAN, NULL); } printf("evento-set-reset %.0f ns\n", (ora() - t0) / k);
    pa = darwin_msync_alloc_event(m, 0, 0, 0); pb = darwin_msync_alloc_event(m, 0, 0, 0); pthread_t t[16], q; pthread_create(&q, NULL, rimbalza, NULL);
    t0 = ora(); for (k = 0; k < 20000; k++) { darwin_msync_set_event(m, pa, NULL); darwin_msync_wait(m, 8, 1, &pb, 0, 0, DMSYNC_TIMEOUT_INFINITE, &i); } printf("rimbalzo %.0f ns\n", (ora() - t0) / k);
    fine = 1; darwin_msync_set_event(m, pa, NULL); pthread_join(q, NULL);

    pid_t figli[2];
    for (int f = 0; f < 2; f++) if (!(figli[f] = fork())) {
#ifdef V_CORSIA
        fast_pid = mlock_self_pid();
#endif
        /* due processi con 5 fili, più i fili di questo */
        for (long j = 0; j < 5; j++) pthread_create(&t[j], NULL, consuma, (void *)(100 * (f + 1) + j));
        for (long j = 5; j < 8; j++) pthread_create(&t[j], NULL, chiave, (void *)(100 * (f + 1) + j));
        for (int j = 0; j < 8; j++) pthread_join(t[j], NULL);
        _exit(0);
    }
    for (long j = 0; j < 4; j++) pthread_create(&t[j], NULL, consuma, (void *)(j + 1));
    while (co->vivi < 20) usleep(1000);
    long da[3] = {0}, colpi = 0; unsigned r = 4242; double f = ora() + secondi * 1e9; uint32_t ss[3] = {A, B, C}; int persi = 0;
    while (ora() < f && !co->male) {
        int giri = 1 + caso(&r) % 40; if (caso(&r) % 8 == 0) { co->sempre = !co->sempre; usleep(4000); }
        while (giri--) { int s = caso(&r) % 3; uint32_t q1 = 1 + (caso(&r) % 8 ? 0 : caso(&r) % 6); darwin_msync_release_semaphore(m, ss[s], q1, NULL); da[s] += q1; if (caso(&r) % 4 == 0) { pthread_kill(t[caso(&r) % 4], SIGUSR1); colpi++; } }
        /* Smesso di dare: quello che resta deve essere preso in fretta. */
        int ms = 0; while ((vale(A) || vale(B) || vale(C)) && ms < 4000) { usleep(ms < 10 ? 50 : 1000); ms++; }
        if (ms >= 4000) { printf("restano A=%ld B=%ld C=%ld\n", vale(A), vale(B), vale(C)); errore("una sveglia si è persa"); persi = 1; }
    }
    long tot = da[0] + da[1] + da[2]; co->smetti = 1; darwin_msync_set_event(m, STOP, NULL);
    for (int ms = 0; co->vivi && ms < 5000; ms++) usleep(1000);
    if (co->vivi) { printf("ancora vivi: %ld\n", co->vivi); errore("fili che non finiscono"); kill(figli[0], SIGKILL); kill(figli[1], SIGKILL); }
    else for (int j = 0; j < 4; j++) pthread_join(t[j], NULL);
    waitpid(figli[0], NULL, 0); waitpid(figli[1], NULL, 0);
    if (!persi && (co->presiA != da[0] || co->presiB != da[1] || co->presiC != da[2])) errore("il conto non torna");
    printf("%s: unità date e prese %ld, mutex %ld giri, segnali mandati %ld, presi %ld, rinviati %ld, sveglie a vuoto %llu\n", co->male ? "FAIL" : "ok", tot, co->fatti, colpi, presi, rinviati, (unsigned long long)darwin_msync_spurious_wakes(m));
    return co->male != 0;
}
