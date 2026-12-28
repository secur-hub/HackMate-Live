// carica FILE...            prova a caricare ogni libreria e dice perché non ci riesce
// carica -s ELENCO          per ogni riga «file libreria funzione» dice quali funzioni mancano in questo macOS
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
int main(int c, char **v) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (c == 3 && !strcmp(v[1], "-s")) {
        FILE *f = fopen(v[2], "r"); char a[300], l[600], s[1200], prima[600] = ""; void *h = NULL; int n = 0, m = 0;
        while (f && fscanf(f, "%299s %599s %1199s", a, l, s) == 3) {
            if (strcmp(l, prima)) { h = dlopen(l, RTLD_LAZY); strcpy(prima, l); if (!h) printf("LIBRERIA %s: %s\n", a, dlerror()); }
            if (!h) continue;
            n++; if (!dlsym(h, s)) { m++; printf("MANCA %s: %s in %s\n", a, s, l); }
        }
        printf("funzioni cercate %d, mancanti %d\n", n, m); return 0;
    }
    for (int i = 1; i < c; i++) { void *h = dlopen(v[i], RTLD_NOW); const char *n = strrchr(v[i], '/'); printf("%s %s\n", h ? "ok" : "NO", h ? (n ? n + 1 : v[i]) : dlerror()); }
    return 0;
}
