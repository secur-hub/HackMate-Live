/* Wine cambia la base del filo (registro GS) due volte per ogni chiamata di sistema Windows, e su macOS lo chiede al kernel.
 * Qui si vede quanto costa e se il processore può farlo da solo (istruzione wrgsbase) senza che il kernel se la dimentichi. */
#include <cpuid.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
extern void _thread_set_tsd_base(uint64_t);
static sigjmp_buf via; static void no(int s) { (void)s; siglongjmp(via, 1); }
static double ora(void) { static mach_timebase_info_data_t t; if (!t.denom) mach_timebase_info(&t); return (double)mach_absolute_time() * t.numer / t.denom; }
static inline uint64_t leggi(void) { uint64_t v; __asm__ volatile("rdgsbase %0" : "=r"(v)); return v; }
static inline void scrivi(uint64_t v) { __asm__ volatile("wrgsbase %0" : : "r"(v)); }
static volatile int basta; static void *occupa(void *u) { (void)u; while (!basta) __asm__ volatile("pause"); return 0; }
static inline long dormi(struct timeval *t) { long r = 0x200005D; register long r10 __asm__("r10") = 0; register long r8 __asm__("r8") = (long)t; __asm__ volatile("syscall" : "+a"(r) : "D"(0L), "S"(0L), "d"(0L), "r"(r10), "r"(r8) : "rcx", "r11", "memory", "cc"); return r; }
int main(void) {
    unsigned a, b, c, d; __cpuid_count(7, 0, a, b, c, d); printf("il processore dichiara fsgsbase: %s\n", b & 1 ? "si" : "no");
    double t; int n = 1000000; extern uint64_t mach_continuous_time(void);
    t = ora(); for (int i = 0; i < n; i++) mach_continuous_time(); printf("mach_continuous_time %.0f ns\n", (ora() - t) / n);
    t = ora(); for (int i = 0; i < n; i++) getppid(); printf("chiamata al kernel piu semplice %.0f ns\n", (ora() - t) / n);
    signal(SIGILL, no); signal(SIGBUS, no); signal(SIGSEGV, no);
    if (sigsetjmp(via, 1)) { puts("rdgsbase/wrgsbase: vietate da macOS"); return 0; }
    uint64_t mia = leggi(); printf("rdgsbase: permessa\n");
    t = ora(); for (int i = 0; i < n; i++) _thread_set_tsd_base(mia); printf("_thread_set_tsd_base %.0f ns\n", (ora() - t) / n);
    scrivi(mia); printf("wrgsbase: permessa\n"); t = ora(); for (int i = 0; i < n; i++) scrivi(mia); printf("wrgsbase %.1f ns\n", (ora() - t) / n);
    pthread_t p[8]; for (int i = 0; i < 8; i++) pthread_create(&p[i], 0, occupa, 0);
    static uint64_t finta[512]; int persi = 0, giri = 400; struct timeval q;
    for (int i = 0; i < giri; i++) { q.tv_sec = 0; q.tv_usec = 500; scrivi((uint64_t)finta); dormi(&q); uint64_t v = leggi(); scrivi(mia); if (v != (uint64_t)finta) persi++; }
    basta = 1; printf("dopo un cambio di filo la base scritta con wrgsbase si perde %d volte su %d\n", persi, giri); return 0;
}
