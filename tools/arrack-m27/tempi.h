// Tempi dei fotogrammi: mediana e fotogramma peggiore, non la media (che nasconde gli scatti).
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#define MAXF 200000
static double adesso(void) { static LARGE_INTEGER f; LARGE_INTEGER t; if (!f.QuadPart) QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t); return t.QuadPart * 1000.0 / f.QuadPart; }
static int per_grandezza(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }
static double tempi[MAXF], mediane[8], peggiori[8]; static int nt, ng;
// Chiude un giro: scrive e ricorda mediana e peggiore. fps = 1000 / mediana.
static void chiudi_giro(const char *nome) {
    if (nt < 3) { printf("%s giro %d: troppo pochi fotogrammi (%d)\n", nome, ng + 1, nt); nt = 0; mediane[ng] = peggiori[ng] = 1e6; ng++; return; }
    qsort(tempi, nt, sizeof *tempi, per_grandezza); double m = tempi[nt / 2], p99 = tempi[(int)(nt * .99)], w = tempi[nt - 1];
    printf("%s giro %d: %.0f fps, 1 su 100 oltre %.1f ms, peggiore %.1f ms\n", nome, ng + 1, 1000 / m, p99, w); mediane[ng] = m; peggiori[ng++] = w; nt = 0;
}
// La riga che lo script raccoglie: il giro di mezzo e il fotogramma peggiore di tutti.
static void riassunto(const char *nome) {
    double w = 0; for (int i = 0; i < ng; i++) if (peggiori[i] > w) w = peggiori[i];
    qsort(mediane, ng, sizeof *mediane, per_grandezza); printf("VELOCITA %s: %.0f fps, peggiore %.0f ms\n", nome, 1000 / mediane[ng / 2], w); ng = 0;
}
static void messaggi(void) { MSG m; while (PeekMessageA(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageA(&m); }
static HWND finestra(const char *titolo, int w, int h) {
    WNDCLASSA k = {.lpfnWndProc = DefWindowProcA, .hInstance = GetModuleHandleA(NULL), .lpszClassName = "hmlv"}; RegisterClassA(&k);
    return CreateWindowExA(WS_EX_TOPMOST, "hmlv", titolo, WS_POPUP | WS_VISIBLE, 40, 40, w, h, NULL, NULL, k.hInstance, NULL);
}
