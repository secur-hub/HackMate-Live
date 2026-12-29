// Cerca le cadute dei programmi a 32 bit sui processori AMD: tanti passaggi fra 32 e 64 bit, con più fili che processori.
// Un errore viene scritto (codice, indirizzo, istruzione) e il programma riprende da dove era: così si contano tutti.
//   ss32.exe passaggi SECONDI    ss32.exe avvio (una finestra per un attimo)    ss32.exe costo (nanosecondi per chiamata)
#include <winsock2.h>
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef LONG (WINAPI *orologio)(LARGE_INTEGER *, LARGE_INTEGER *);
static orologio chiedi; static volatile LONG errori, vivi; static volatile LONG64 giri; static volatile BOOL basta; static HANDLE eventi[16];
static struct posto { DWORD codice, dove; LONG volte; char modulo[40]; BYTE istruzioni[4]; } posti[32]; static CRITICAL_SECTION cs;
static double ora(void) { LARGE_INTEGER a, f; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a); return (double)a.QuadPart / f.QuadPart; }

static LONG CALLBACK errore(EXCEPTION_POINTERS *e) {
    DWORD c = e->ExceptionRecord->ExceptionCode; DWORD_PTR dove = (DWORD_PTR)e->ExceptionRecord->ExceptionAddress; MEMORY_BASIC_INFORMATION m; char nome[MAX_PATH] = "?"; BYTE b[4] = {0}; SIZE_T n; int i;
    if (c != EXCEPTION_ACCESS_VIOLATION && c != EXCEPTION_STACK_OVERFLOW && c != EXCEPTION_ILLEGAL_INSTRUCTION && c != EXCEPTION_PRIV_INSTRUCTION) return EXCEPTION_CONTINUE_SEARCH;
    if (InterlockedIncrement(&errori) > 200000) { printf("TROPPI ERRORI, l'ultimo %08lx a %p\n", c, (void *)dove); fflush(stdout); TerminateProcess(GetCurrentProcess(), 6); }     // non si riprende
    ReadProcessMemory(GetCurrentProcess(), (void *)dove, b, 4, &n);
    if (VirtualQuery((void *)dove, &m, sizeof(m)) && m.AllocationBase) { if (GetModuleFileNameA((HMODULE)m.AllocationBase, nome, MAX_PATH)) dove -= (DWORD_PTR)m.AllocationBase; else strcpy(nome, "fuori dai moduli"); }
    EnterCriticalSection(&cs);
    for (i = 0; i < 32; i++) if (!posti[i].volte || (posti[i].codice == c && posti[i].dove == (DWORD)dove)) {
        if (!posti[i].volte) { char *s = strrchr(nome, '\\'); posti[i].codice = c; posti[i].dove = (DWORD)dove; memcpy(posti[i].istruzioni, b, 4); lstrcpynA(posti[i].modulo, s ? s + 1 : nome, 40); }
        posti[i].volte++; break; }
    LeaveCriticalSection(&cs);
    return EXCEPTION_CONTINUE_EXECUTION;
}
static DWORD WINAPI filo(void *p) {
    int n = (int)(INT_PTR)p, i; LARGE_INTEGER a, b; char nome[256];
    while (!basta) {
        switch (n % 4) {
        case 0: for (i = 0; i < 500; i++) chiedi(&a, &b); break;                                             // chiamate di sistema leggere
        case 1: for (i = 0; i < 100; i++) gethostname(nome, sizeof(nome)); break;                            // l'altra strada: le chiamate al lato Unix
        case 2: for (i = 0; i < 100; i++) SwitchToThread(); break;                                           // cede il processore
        case 3: SetEvent(eventi[n]); WaitForSingleObject(eventi[n ^ 4], 20); i = 2; break;                   // due fili che si aspettano
        }
        InterlockedExchangeAdd64(&giri, i);
    }
    InterlockedDecrement(&vivi); return 0;
}
int main(int n, char **a) {
    WSADATA w; int i; setvbuf(stdout, NULL, _IONBF, 0); SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    chiedi = (orologio)(void *)GetProcAddress(GetModuleHandleA("ntdll"), "NtQueryPerformanceCounter");
    if (n > 1 && !strcmp(a[1], "avvio")) {
        HWND f = CreateWindowA("STATIC", "ss32", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 50, 50, 300, 200, NULL, NULL, NULL, NULL); MSG m; DWORD t = GetTickCount();
        while (GetTickCount() - t < 500) { while (PeekMessageA(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageA(&m); Sleep(5); }
        printf("FINE avvio %d\n", f != NULL); DestroyWindow(f); return 0;
    }
    WSAStartup(0x202, &w);
    if (n > 1 && !strcmp(a[1], "costo")) {
        double s = 1e9, u = 1e9, t; LARGE_INTEGER x, y; char nome[256]; int g; InitializeCriticalSection(&cs); AddVectoredExceptionHandler(1, errore);     // senza patch, su AMD cadrebbe
        for (g = 0; g < 9; g++) {
            t = ora(); for (i = 0; i < 200000; i++) chiedi(&x, &y); t = (ora() - t) * 1e9 / 200000; if (t < s) s = t;
            t = ora(); for (i = 0; i < 100000; i++) gethostname(nome, sizeof(nome)); t = (ora() - t) * 1e9 / 100000; if (t < u) u = t;
        }
        printf("COSTO sistema %.1f ns, unix %.1f ns, errori %ld\n", s, u, errori); return 0;
    }
    InitializeCriticalSection(&cs); AddVectoredExceptionHandler(1, errore);
    for (i = 0; i < 16; i++) eventi[i] = CreateEventA(NULL, FALSE, FALSE, NULL);
    double t = ora(); vivi = 16; for (i = 0; i < 16; i++) CloseHandle(CreateThread(NULL, 0, filo, (void *)(INT_PTR)i, 0, NULL));
    Sleep((n > 2 ? atoi(a[2]) : 20) * 1000); basta = TRUE; for (i = 0; vivi && i < 500; i++) Sleep(10);
    printf("PASSAGGI %d bit, %.1f milioni di giri in %.0f s, errori %ld, fili rimasti %ld\n", (int)sizeof(void *) * 8, giri / 1e6, ora() - t, errori, vivi);
    for (i = 0; i < 32 && posti[i].volte; i++) printf("  %ld volte %08lx in %s+%lx, istruzione %02x %02x %02x %02x\n", posti[i].volte, posti[i].codice, posti[i].modulo, posti[i].dove, posti[i].istruzioni[0], posti[i].istruzioni[1], posti[i].istruzioni[2], posti[i].istruzioni[3]);
    fflush(stdout); TerminateProcess(GetCurrentProcess(), errori ? 1 : 0); return 0;
}
