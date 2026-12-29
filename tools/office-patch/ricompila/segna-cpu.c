// Tiene in un file di 16 byte i secondi di processore usati finora da CVMCompiler, per chi li deve leggere a ogni disegno senza lanciare programmi.
//   segna-cpu FILE      il file contiene: quante letture (uint64) e centesimi di secondo (uint64)
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <unistd.h>
int main(int argc, char **argv) {
    int f = argc > 1 ? open(argv[1], O_RDWR | O_CREAT, 0644) : -1; if (f < 0 || ftruncate(f, 16)) return 2;
    volatile uint64_t *m = mmap(NULL, 16, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); if (m == MAP_FAILED) return 2;
    for (;;) {
        double s = 0; char r[300]; FILE *p = popen("ps -axo time=,comm=", "r"); if (!p) return 2;
        while (fgets(r, sizeof r, p)) { int a; double b; char c[250]; if (sscanf(r, " %d:%lf %249[^\n]", &a, &b, c) == 3) { char *q = c; for (char *z = c; *z; z++) if (*z == '/') q = z + 1; if (q[0] == 'C' && q[1] == 'V' && q[2] == 'M' && q[3] == 'C') s += a * 60 + b; } }
        pclose(p); m[1] = (uint64_t)(s * 100 + .5); m[0]++; usleep(10000);
    }
}
