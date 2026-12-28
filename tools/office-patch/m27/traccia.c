// Solo per le prove: quando Wine scrive «in system thread», cioè quando si chiude per un errore in un filo che non conosce più,
// scrive da quali librerie passava quel filo. Delle librerie di Apple solo il nome, senza funzioni né indirizzi.
//   clang -arch x86_64 -dynamiclib -fno-stack-protector -o traccia.dylib traccia.c      (si usa con DYLD_INSERT_LIBRARIES)
#define _XOPEN_SOURCE
#define _DARWIN_C_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/ucontext.h>
#include <unistd.h>
static void (*vero[32])(int, siginfo_t *, void *); static ucontext_t *volatile ultimo;
static void mio(int s, siginfo_t *i, void *c) { ultimo = c; vero[s](s, i, c); }      // prima di Wine il registro GS può essere di Windows: niente altro qui
static int registra(int s, const struct sigaction *n, struct sigaction *o) {
    struct sigaction m; if ((s != SIGSEGV && s != SIGBUS) || !n || !(n->sa_flags & SA_SIGINFO)) return sigaction(s, n, o);
    m = *n; vero[s] = n->sa_sigaction; m.sa_sigaction = mio; return sigaction(s, &m, o);
}
static int leggi(uint64_t da, uint64_t v[2]) { mach_vm_size_t n = 0; return !mach_vm_read_overwrite(mach_task_self(), da, 16, (mach_vm_address_t)v, &n) && n == 16; }
static void riga(int k, uint64_t ip) {
    Dl_info d; if (!dladdr((void *)ip, &d) || !d.dli_fname) { dprintf(2, "HMLT %d ???\n", k); return; }
    const char *l = strrchr(d.dli_fname, '/'); l = l ? l + 1 : d.dli_fname;
    if (strstr(l, ".so")) dprintf(2, "HMLT %d %s (%s)\n", k, d.dli_sname ? d.dli_sname : "?", l); else dprintf(2, "HMLT %d (%s)\n", k, l);
}
static ssize_t scrivi(int f, const void *b, size_t n) {
    ssize_t r = write(f, b, n); ucontext_t *c = ultimo; uint64_t v[2], fp;
    if (f != 2 || !c || !memmem(b, n, "in system thread", 16)) return r;
    dprintf(2, "HMLT filo principale %d\n", pthread_main_np()); riga(0, c->uc_mcontext->__ss.__rip);
    if (leggi(c->uc_mcontext->__ss.__rsp, v)) riga(0, v[0]);      // nelle funzioni senza cornice chi chiama è in cima alla pila
    fp = c->uc_mcontext->__ss.__rbp; for (int k = 1; k < 40 && fp && leggi(fp, v); k++) { riga(k, v[1]); if (v[0] <= fp) break; fp = v[0]; }
    return r;
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *n, *v; } cambi[] = {{(const void *)scrivi, (const void *)write}, {(const void *)registra, (const void *)sigaction}};
