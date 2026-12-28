/* Misure di velocità per il motore Wine: ogni riga è «MIS nome nanosecondi», cioè il tempo di UNA operazione
 * (più basso = più veloce). Nessuna misura dura più di mezzo secondo circa.
 *   misure.exe [gruppo...]      gruppi: sinc processi file memoria sistema messaggi gdi registro   (niente = tutti)
 *   misure.exe nulla            esce subito (serve alla misura dei processi)
 *   misure.exe tieni SECONDI    resta aperto, per misurare l'avvio con Windows già acceso */
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <winternl.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

static LARGE_INTEGER hz;
static double ora(void) { LARGE_INTEGER c; QueryPerformanceCounter(&c); return (double)c.QuadPart * 1e9 / hz.QuadPart; }
static void mis(const char *n, double ns) { printf("MIS %s %.2f\n", n, ns); }
/* Ripete il corpo a gruppi di N finché non passano MS millisecondi */
#define GIRA(nome, N, MS, ...) do { double t0 = ora(), t1; long long fatti = 0; \
    do { for (int i = 0; i < (N); i++) { __VA_ARGS__; } fatti += (N); } while ((t1 = ora()) - t0 < (MS) * 1e6); mis(nome, (t1 - t0) / fatti); } while (0)
static int cpu(void) { SYSTEM_INFO s; GetSystemInfo(&s); return s.dwNumberOfProcessors; }
static HANDLE filo(LPTHREAD_START_ROUTINE f, void *a) { return CreateThread(NULL, 0, f, a, 0, NULL); }

/* ---- sincronizzazione ---- */
static HANDLE ea, eb, sem, basta, fatto; static volatile LONG giri, resto;
static DWORD WINAPI rimbalza(void *u) { (void)u; for (;;) { WaitForSingleObject(ea, INFINITE); if (giri) return 0; SetEvent(eb); } }
static DWORD WINAPI rimbalza2(void *u) { HANDLE h[2] = {ea, basta}; (void)u; for (;;) { WaitForMultipleObjects(2, h, FALSE, INFINITE); if (giri) return 0; SetEvent(eb); } }
static DWORD WINAPI operaio(void *u) { HANDLE h[2] = {sem, basta}; (void)u; while (WaitForMultipleObjects(2, h, FALSE, INFINITE) == WAIT_OBJECT_0) if (!InterlockedDecrement(&resto)) SetEvent(fatto); return 0; }
static CRITICAL_SECTION cs; static HANDLE mx; static volatile LONG via, conto; static SRWLOCK srw = SRWLOCK_INIT; static CONDITION_VARIABLE cv = CONDITION_VARIABLE_INIT; static int turno;
static volatile unsigned lavoro; static void poco(int n) { for (int i = 0; i < n; i++) lavoro += i; }
static DWORD WINAPI conteso_cs(void *u) { (void)u; while (!via) YieldProcessor(); while (via == 1) { EnterCriticalSection(&cs); poco(50); LeaveCriticalSection(&cs); InterlockedIncrement(&conto); poco(100); } return 0; }
static DWORD WINAPI conteso_mx(void *u) { (void)u; while (!via) YieldProcessor(); while (via == 1) { WaitForSingleObject(mx, INFINITE); poco(50); ReleaseMutex(mx); InterlockedIncrement(&conto); poco(100); } return 0; }
static DWORD WINAPI turni(void *u) { (void)u; for (;;) { AcquireSRWLockExclusive(&srw); while (turno == 0) SleepConditionVariableSRW(&cv, &srw, INFINITE, 0); if (turno == 2) { ReleaseSRWLockExclusive(&srw); return 0; } turno = 0; ReleaseSRWLockExclusive(&srw); WakeAllConditionVariable(&cv); } }
static void conteso(const char *n, LPTHREAD_START_ROUTINE f) {
    HANDLE t[4]; via = 0; conto = 0; for (int i = 0; i < 4; i++) t[i] = filo(f, NULL); Sleep(20);
    double s = ora(); via = 1; Sleep(300); via = 2; WaitForMultipleObjects(4, t, TRUE, 5000); mis(n, (ora() - s) / (conto ? conto : 1)); for (int i = 0; i < 4; i++) CloseHandle(t[i]);
}
static void gruppo(const char *n, int fili, int pacco) { /* pacco lavori alla volta a un gruppo di fili che aspettano */
    HANDLE t[64]; sem = CreateSemaphoreA(NULL, 0, 1 << 20, NULL); basta = CreateEventA(NULL, TRUE, FALSE, NULL); fatto = CreateEventA(NULL, FALSE, FALSE, NULL);
    for (int i = 0; i < fili; i++) t[i] = filo(operaio, NULL);
    Sleep(30); GIRA(n, 20, 400, resto = pacco; ReleaseSemaphore(sem, pacco, NULL); WaitForSingleObject(fatto, 5000));
    SetEvent(basta); WaitForMultipleObjects(fili, t, TRUE, 5000); for (int i = 0; i < fili; i++) CloseHandle(t[i]); CloseHandle(sem); CloseHandle(basta); CloseHandle(fatto);
}
static void sinc(void) {
    HANDLE e = CreateEventA(NULL, TRUE, FALSE, NULL), t, s1 = CreateSemaphoreA(NULL, 0, 1000000, NULL), due[2] = {e, s1};
    mx = CreateMutexA(NULL, FALSE, NULL);
    GIRA("evento-set-reset", 500, 200, SetEvent(e); ResetEvent(e));
    GIRA("attesa-zero", 500, 200, WaitForSingleObject(e, 0));
    GIRA("attesa-zero-avvisabile", 500, 200, WaitForSingleObjectEx(e, 0, TRUE));
    GIRA("semaforo-dai-prendi", 500, 200, ReleaseSemaphore(s1, 1, NULL); WaitForSingleObject(s1, 0));
    GIRA("attesa-doppia-pronta", 500, 200, ReleaseSemaphore(s1, 1, NULL); WaitForMultipleObjects(2, due, FALSE, INFINITE));
    GIRA("mutex-libero", 500, 200, WaitForSingleObject(mx, INFINITE); ReleaseMutex(mx));
    GIRA("evento-crea-chiudi", 100, 250, CloseHandle(CreateEventA(NULL, FALSE, FALSE, NULL)));
    ea = CreateEventA(NULL, FALSE, FALSE, NULL); eb = CreateEventA(NULL, FALSE, FALSE, NULL); basta = CreateEventA(NULL, TRUE, FALSE, NULL);
    giri = 0; t = filo(rimbalza, NULL); GIRA("rimbalzo-evento", 200, 400, SetEvent(ea); WaitForSingleObject(eb, INFINITE)); giri = 1; SetEvent(ea); WaitForSingleObject(t, 5000);
    ResetEvent(ea); ResetEvent(eb);
    giri = 0; t = filo(rimbalza2, NULL); GIRA("rimbalzo-doppio", 200, 400, SetEvent(ea); WaitForSingleObject(eb, INFINITE)); giri = 1; SetEvent(ea); WaitForSingleObject(t, 5000);
    turno = 0; t = filo(turni, NULL);
    GIRA("rimbalzo-condizione", 200, 400, AcquireSRWLockExclusive(&srw); turno = 1; ReleaseSRWLockExclusive(&srw); WakeAllConditionVariable(&cv);
         AcquireSRWLockExclusive(&srw); while (turno) SleepConditionVariableSRW(&cv, &srw, INFINITE, 0); ReleaseSRWLockExclusive(&srw));
    AcquireSRWLockExclusive(&srw); turno = 2; ReleaseSRWLockExclusive(&srw); WakeAllConditionVariable(&cv); WaitForSingleObject(t, 5000);
    gruppo("lavori-256-per-volta", cpu(), 256); gruppo("lavori-1-fra-12-fili", 12, 1); gruppo("lavori-4-fra-12-fili", 12, 4);
    InitializeCriticalSection(&cs); conteso("sezione-critica-contesa", conteso_cs); conteso("mutex-conteso", conteso_mx);
    GIRA("sleep-1ms", 20, 300, Sleep(1));
    GIRA("attesa-scade-1ms", 20, 300, WaitForSingleObject(eb, 1));
}

/* ---- processi e fili ---- */
static DWORD WINAPI niente(void *u) { (void)u; return 0; }
static void processi(void) {
    char io[MAX_PATH], riga[MAX_PATH + 16]; GetModuleFileNameA(NULL, io, sizeof io); snprintf(riga, sizeof riga, "\"%s\" nulla", io);
    GIRA("processo-nuovo", 5, 1500, STARTUPINFOA si = {.cb = sizeof si}; PROCESS_INFORMATION pi;
         if (CreateProcessA(NULL, riga, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { WaitForSingleObject(pi.hProcess, INFINITE); CloseHandle(pi.hProcess); CloseHandle(pi.hThread); });
    GIRA("filo-nuovo", 50, 400, HANDLE t = filo(niente, NULL); WaitForSingleObject(t, INFINITE); CloseHandle(t));
    HANDLE m[1000]; for (int i = 0; i < 1000; i++) m[i] = CreateMutexA(NULL, FALSE, NULL);
    GIRA("filo-nuovo-1000-mutex", 50, 400, HANDLE t = filo(niente, NULL); WaitForSingleObject(t, INFINITE); CloseHandle(t));
    for (int i = 0; i < 1000; i++) CloseHandle(m[i]);
}

/* ---- file ---- */
static void file(void) {
    char d[MAX_PATH], p[MAX_PATH + 32], *b = VirtualAlloc(NULL, 1 << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); DWORD n; double s; WIN32_FIND_DATAA f; HANDLE h;
    GetTempPathA(sizeof d, d); snprintf(d + strlen(d), 32, "mis%lu", GetCurrentProcessId()); CreateDirectoryA(d, NULL); memset(b, 7, 1 << 20);
#define N 400
    s = ora(); for (int i = 0; i < N; i++) { snprintf(p, sizeof p, "%s\\File Di Prova %d.dat", d, i); h = CreateFileA(p, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL); WriteFile(h, b, 4096, &n, NULL); CloseHandle(h); } mis("file-piccolo-scrivi", (ora() - s) / N);
    s = ora(); for (int i = 0; i < N; i++) { snprintf(p, sizeof p, "%s\\File Di Prova %d.dat", d, i); h = CreateFileA(p, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL); ReadFile(h, b, 4096, &n, NULL); CloseHandle(h); } mis("file-piccolo-leggi", (ora() - s) / N);
    s = ora(); for (int i = 0; i < N; i++) { snprintf(p, sizeof p, "%s\\FILE di prova %d.DAT", d, i); h = CreateFileA(p, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL); CloseHandle(h); } mis("file-altre-maiuscole", (ora() - s) / N);
    s = ora(); for (int i = 0; i < N; i++) { snprintf(p, sizeof p, "%s\\manca %d.dat", d, i); GetFileAttributesA(p); } mis("file-che-manca", (ora() - s) / N);
    snprintf(p, sizeof p, "%s\\*", d); GIRA("cartella-elenco-400", 2, 250, h = FindFirstFileA(p, &f); while (FindNextFileA(h, &f)); FindClose(h));
    s = ora(); for (int i = 0; i < N; i++) { snprintf(p, sizeof p, "%s\\File Di Prova %d.dat", d, i); DeleteFileA(p); } mis("file-piccolo-cancella", (ora() - s) / N);
    snprintf(p, sizeof p, "%s\\grande.dat", d); h = CreateFileA(p, GENERIC_READ | GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    s = ora(); for (int i = 0; i < 128; i++) WriteFile(h, b, 1 << 20, &n, NULL); mis("file-grande-scrivi-1MB", (ora() - s) / 128);
    SetFilePointer(h, 0, NULL, FILE_BEGIN); s = ora(); for (int i = 0; i < 128; i++) ReadFile(h, b, 1 << 20, &n, NULL); mis("file-grande-leggi-1MB", (ora() - s) / 128);
    GIRA("file-leggi-4KB-sparsi", 200, 200, SetFilePointer(h, ((i * 7919) % 32768) * 4096, NULL, FILE_BEGIN); ReadFile(h, b, 4096, &n, NULL));
    CloseHandle(h); DeleteFileA(p); RemoveDirectoryA(d); VirtualFree(b, 0, MEM_RELEASE);
}

/* ---- memoria ---- */
static DWORD WINAPI mucchio(void *u) { void *p[256] = {0}; unsigned r = (unsigned)(size_t)u; for (int k = 0; k < 200000; k++) { r = r * 1103515245 + 12345; int i = (r >> 16) & 255; if (p[i]) HeapFree(GetProcessHeap(), 0, p[i]); p[i] = HeapAlloc(GetProcessHeap(), 0, 16 + ((r >> 8) & 1023)); } for (int i = 0; i < 256; i++) if (p[i]) HeapFree(GetProcessHeap(), 0, p[i]); return 0; }
static void memoria(void) {
    DWORD v; MEMORY_BASIC_INFORMATION mi; char *a, *b;
    GIRA("virtualalloc-64KB", 100, 250, a = VirtualAlloc(NULL, 65536, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); VirtualFree(a, 0, MEM_RELEASE));
    a = VirtualAlloc(NULL, 1 << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); memset(a, 1, 1 << 20);
    GIRA("virtualprotect", 200, 250, VirtualProtect(a + 4096 * (i & 127), 4096, PAGE_READONLY, &v); VirtualProtect(a + 4096 * (i & 127), 4096, PAGE_READWRITE, &v));
    GIRA("virtualquery", 500, 150, VirtualQuery(a, &mi, sizeof mi)); VirtualFree(a, 0, MEM_RELEASE);
    GIRA("memoria-nuova-1MB", 4, 250, a = VirtualAlloc(NULL, 1 << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); for (int k = 0; k < 256; k++) a[k * 4096] = 1; VirtualFree(a, 0, MEM_RELEASE));
    a = VirtualAlloc(NULL, 32 << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); b = VirtualAlloc(NULL, 32 << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); memset(a, 1, 32 << 20); memset(b, 1, 32 << 20);
    void *(__cdecl *copia)(void *, const void *, size_t) = (void *)GetProcAddress(GetModuleHandleA("ntdll.dll"), "memcpy");
    GIRA("memcpy-32MB", 1, 250, copia(b, a, 32 << 20)); GIRA("memcpy-256B", 10000, 100, copia(b + (i & 1023) * 256, a + (i & 1023) * 256, 256));
    VirtualFree(a, 0, MEM_RELEASE); VirtualFree(b, 0, MEM_RELEASE);
    double s = ora(); mucchio((void *)1); mis("heap-un-filo", (ora() - s) / 200000);
    HANDLE t[4]; s = ora(); for (size_t i = 0; i < 4; i++) t[i] = filo(mucchio, (void *)(i + 2)); WaitForMultipleObjects(4, t, TRUE, INFINITE); mis("heap-4-fili", (ora() - s) / 800000);
}

/* ---- chiamate di sistema ---- */
static void sistema(void) {
    PROCESS_BASIC_INFORMATION pb; ULONG l; FILETIME ft; LARGE_INTEGER q; SYSTEM_BASIC_INFORMATION sb; volatile ULONGLONG x = 0; DWORD hi;
    NTSTATUS (NTAPI *nqi)(HANDLE, PROCESSINFOCLASS, PVOID, ULONG, PULONG) = (void *)GetProcAddress(GetModuleHandleA("ntdll.dll"), "NtQueryInformationProcess");
    NTSTATUS (NTAPI *nqs)(SYSTEM_INFORMATION_CLASS, PVOID, ULONG, PULONG) = (void *)GetProcAddress(GetModuleHandleA("ntdll.dll"), "NtQuerySystemInformation");
    HANDLE io = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, GetCurrentProcessId());
    GIRA("gettickcount64", 10000, 100, x += GetTickCount64()); GIRA("contatore-preciso", 1000, 100, QueryPerformanceCounter(&q)); GIRA("ora-di-sistema", 1000, 100, GetSystemTimePreciseAsFileTime(&ft));
    GIRA("syscall-semplice", 1000, 150, nqs(SystemBasicInformation, &sb, sizeof sb, &l));
    GIRA("giro-verso-wineserver", 100, 300, nqi(io, ProcessBasicInformation, &pb, sizeof pb, &l)); GIRA("handle-informazioni", 100, 200, GetHandleInformation(io, &hi)); CloseHandle(io);
}

/* ---- messaggi fra finestre ---- */
static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b) { return m == WM_USER ? (LRESULT)a + 1 : DefWindowProcA(w, m, a, b); }
static volatile HWND altra; static HANDLE pronta;
static HWND fin(void) { return CreateWindowExA(0, "mis", "", WS_POPUP, 0, 0, 10, 10, HWND_MESSAGE, NULL, GetModuleHandleA(NULL), NULL); }
static DWORD WINAPI filo_finestra(void *u) { MSG m; (void)u; altra = fin(); SetEvent(pronta); while (GetMessageA(&m, NULL, 0, 0) > 0) DispatchMessageA(&m); DestroyWindow(altra); return 0; }
static void messaggi(void) {
    WNDCLASSA c = {.lpfnWndProc = proc, .hInstance = GetModuleHandleA(NULL), .lpszClassName = "mis"}; RegisterClassA(&c); HWND w = fin(); MSG m; pronta = CreateEventA(NULL, FALSE, FALSE, NULL);
    DWORD id; HANDLE t = CreateThread(NULL, 0, filo_finestra, NULL, 0, &id); WaitForSingleObject(pronta, 5000);
    GIRA("messaggio-stesso-filo", 1000, 150, SendMessageA(w, WM_USER, i, 0)); GIRA("messaggio-altro-filo", 100, 400, SendMessageA(altra, WM_USER, i, 0));
    GIRA("messaggio-in-coda", 100, 300, PostMessageA(w, WM_USER, i, 0); GetMessageA(&m, NULL, 0, 0); DispatchMessageA(&m)); GIRA("coda-vuota", 500, 150, PeekMessageA(&m, NULL, 0, 0, PM_REMOVE));
    PostThreadMessageA(id, WM_QUIT, 0, 0); WaitForSingleObject(t, 5000);
    GIRA("finestra-crea-distruggi", 20, 300, DestroyWindow(fin())); DestroyWindow(w);
}

/* ---- disegno in memoria ---- */
static HDC tela(int w, int h, int bit) { BITMAPINFO bi = {{sizeof(BITMAPINFOHEADER), w, -h, 1, bit, BI_RGB}}; void *p; HDC d = CreateCompatibleDC(NULL); SelectObject(d, CreateDIBSection(d, &bi, DIB_RGB_COLORS, &p, NULL, 0)); memset(p, 0x5a, (size_t)w * h * bit / 8); return d; }
static void gdi(void) {
    HDC a = tela(1024, 768, 32), b = tela(1024, 768, 32), c = tela(1024, 768, 24); RECT r = {10, 10, 1000, 700}; BLENDFUNCTION bf = {AC_SRC_OVER, 0, 128, AC_SRC_ALPHA}; HBRUSH pen = CreateSolidBrush(RGB(20, 80, 160));
    GIRA("gdi-copia", 2, 150, BitBlt(a, 0, 0, 1024, 768, b, 0, 0, SRCCOPY)); GIRA("gdi-xor", 2, 150, BitBlt(a, 0, 0, 1024, 768, b, 0, 0, SRCINVERT)); GIRA("gdi-24-a-32", 2, 150, BitBlt(a, 0, 0, 1024, 768, c, 0, 0, SRCCOPY));
    GIRA("gdi-riempi", 2, 150, FillRect(a, &r, pen)); GIRA("gdi-trasparenza", 1, 250, GdiAlphaBlend(a, 0, 0, 1024, 768, b, 0, 0, 1024, 768, bf)); GIRA("gdi-ingrandisci", 1, 250, StretchBlt(a, 0, 0, 1024, 768, b, 0, 0, 640, 480, SRCCOPY));
    SetStretchBltMode(a, HALFTONE); GIRA("gdi-ingrandisci-morbido", 1, 250, StretchBlt(a, 0, 0, 1024, 768, b, 0, 0, 640, 480, SRCCOPY));
    GIRA("gdi-testo", 50, 250, TextOutA(a, 20, 20 + (i & 15) * 20, "Prova di velocità del testo 0123456789", 38)); GIRA("gdi-linee", 200, 150, MoveToEx(a, 0, i, NULL); LineTo(a, 1000, 700 - i)); GdiFlush();
}

/* ---- registro ---- */
static void registro(void) {
    HKEY k; char v[256]; DWORD n;
    GIRA("registro-apri-leggi", 50, 300, n = sizeof v; if (!RegOpenKeyExA(HKEY_LOCAL_MACHINE, "Software\\Microsoft\\Windows NT\\CurrentVersion", 0, KEY_READ, &k)) { RegQueryValueExA(k, "ProductName", NULL, NULL, (BYTE *)v, &n); RegCloseKey(k); });
}

/* ---- l'elenco dei caratteri: con la memoria dei caratteri deve restare identico ---- */
static unsigned facce; static unsigned long long somma;
static unsigned long long impasta(unsigned long long h, const void *p, size_t n) { const unsigned char *b = p; while (n--) h = (h ^ *b++) * 0x100000001b3ull; return h; }
static int CALLBACK una(const LOGFONTW *f, const TEXTMETRICW *m, DWORD tipo, LPARAM livello) {
    const ENUMLOGFONTEXW *e = (const ENUMLOGFONTEXW *)f; HDC dc = GetDC(NULL);
    if (!livello) { LOGFONTW l = {0}; l.lfCharSet = DEFAULT_CHARSET; lstrcpynW(l.lfFaceName, f->lfFaceName, LF_FACESIZE); EnumFontFamiliesExW(dc, &l, (FONTENUMPROCW)una, 1, 0); }
    else {
        unsigned long long h = 0xcbf29ce484222325ull; h = impasta(h, e->elfFullName, wcslen(e->elfFullName) * 2); h = impasta(h, e->elfStyle, wcslen(e->elfStyle) * 2);
        h = impasta(h, e->elfScript, wcslen(e->elfScript) * 2); h = impasta(h, &f->lfWeight, sizeof f->lfWeight); h = impasta(h, &m->tmHeight, sizeof m->tmHeight); h = impasta(h, &tipo, sizeof tipo); somma += h; facce++;
    }
    ReleaseDC(NULL, dc); return 1;
}

int main(int c, char **v) {
    if (n > 1 && !strcmp(v[1], "caratteri")) { LOGFONTW l = {0}; l.lfCharSet = DEFAULT_CHARSET; HDC dc = GetDC(NULL); EnumFontFamiliesExW(dc, &l, (FONTENUMPROCW)una, 0, 0); printf("caratteri %u, impronta %016llx\n", facce, somma); return 0; }
    static const struct { const char *n; void (*f)(void); } g[] = {{"sinc", sinc}, {"processi", processi}, {"file", file}, {"memoria", memoria}, {"sistema", sistema}, {"messaggi", messaggi}, {"gdi", gdi}, {"registro", registro}};
    if (c > 1 && !strcmp(v[1], "nulla")) return 0;
    if (c > 2 && !strcmp(v[1], "tieni")) { puts("pronto"); fflush(stdout); Sleep(atoi(v[2]) * 1000); return 0; }
    QueryPerformanceFrequency(&hz); setvbuf(stdout, NULL, _IONBF, 0);
    for (unsigned i = 0; i < sizeof g / sizeof *g; i++) { int si = c < 2; for (int k = 1; k < c; k++) si |= !strcmp(v[k], g[i].n); if (si) g[i].f(); }
    puts("MISURE FINITE"); return 0;
}
