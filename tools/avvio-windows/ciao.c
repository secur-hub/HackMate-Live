/* «Ciao finestra»: il programma di riferimento del banco di prova dell'avvio (tools/avvio-windows).
 * Apre una finestra con qualche parola e misura da dentro, con l'orologio di Windows, quanto costa ogni pezzo dell'avvio:
 *   caricatore  dalla creazione del processo (GetProcessTimes) all'ingresso in wmain: ntdll, kernel32, collegamento a wineserver
 *   user32      LoadLibrary di user32.dll e gdi32.dll (il programma è collegato solo a kernel32)
 *   registro    200 letture di HKLM\Software\Microsoft\Windows NT\CurrentVersion (andata e ritorno con wineserver)
 *   caratteri   primo GetDC e primo carattere scelto (la cache dei caratteri di Wine), poi l'elenco completo (EnumFontFamiliesEx)
 *   finestra    RegisterClass, CreateWindow, ShowWindow fino al primo WM_PAINT finito
 *   com         CoInitialize e un oggetto di shell32 (IShellLink), dopo la finestra
 * Scrive righe «CIAO nome=valore» sull'uscita e, se c'è la variabile CIAO_USCITA, anche in quel file.
 * Se il nome del programma contiene «esci» si chiude da solo dopo il primo disegno, altrimenti resta aperto.
 * Scritto per le prove di HackMate-Live (GPL-3.0). */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static LARGE_INTEGER freq, t_main;
static FILE *uscita;
static int esci, dipinta;
static double ms(void) { LARGE_INTEGER t; QueryPerformanceCounter(&t); return (double)(t.QuadPart - t_main.QuadPart) * 1000.0 / (double)freq.QuadPart; }
static void dici(const char *k, double v) {
    printf("CIAO %s=%.1f\n", k, v); fflush(stdout);
    if (uscita) { fprintf(uscita, "CIAO %s=%.1f\n", k, v); fflush(uscita); }
}

typedef HDC (WINAPI *GetDC_t)(HWND);
typedef int (WINAPI *ReleaseDC_t)(HWND, HDC);
typedef int (WINAPI *EnumFontFamiliesExW_t)(HDC, LPLOGFONTW, FONTENUMPROCW, LPARAM, DWORD);
typedef HFONT (WINAPI *CreateFontW_t)(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, LPCWSTR);
typedef HGDIOBJ (WINAPI *SelectObject_t)(HDC, HGDIOBJ);
typedef BOOL (WINAPI *GetTextExtentPoint32W_t)(HDC, LPCWSTR, int, LPSIZE);
typedef ATOM (WINAPI *RegisterClassW_t)(const WNDCLASSW *);
typedef HWND (WINAPI *CreateWindowExW_t)(DWORD, LPCWSTR, LPCWSTR, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE, LPVOID);
typedef BOOL (WINAPI *ShowWindow_t)(HWND, int);
typedef BOOL (WINAPI *UpdateWindow_t)(HWND);
typedef BOOL (WINAPI *GetMessageW_t)(LPMSG, HWND, UINT, UINT);
typedef BOOL (WINAPI *TranslateMessage_t)(const MSG *);
typedef LRESULT (WINAPI *DispatchMessageW_t)(const MSG *);
typedef LRESULT (WINAPI *DefWindowProcW_t)(HWND, UINT, WPARAM, LPARAM);
typedef HDC (WINAPI *BeginPaint_t)(HWND, LPPAINTSTRUCT);
typedef BOOL (WINAPI *EndPaint_t)(HWND, const PAINTSTRUCT *);
typedef int (WINAPI *DrawTextW_t)(HDC, LPCWSTR, int, LPRECT, UINT);
typedef BOOL (WINAPI *GetClientRect_t)(HWND, LPRECT);
typedef void (WINAPI *PostQuitMessage_t)(int);
typedef BOOL (WINAPI *PostMessageW_t)(HWND, UINT, WPARAM, LPARAM);
typedef HCURSOR (WINAPI *LoadCursorW_t)(HINSTANCE, LPCWSTR);
typedef LONG (WINAPI *RegOpenKeyExW_t)(HKEY, LPCWSTR, DWORD, REGSAM, PHKEY);
typedef LONG (WINAPI *RegQueryValueExW_t)(HKEY, LPCWSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
typedef LONG (WINAPI *RegCloseKey_t)(HKEY);
typedef HRESULT (WINAPI *CoInitializeEx_t)(LPVOID, DWORD);
typedef HRESULT (WINAPI *CoCreateInstance_t)(REFCLSID, LPUNKNOWN, DWORD, REFIID, LPVOID *);

static BeginPaint_t pBeginPaint; static EndPaint_t pEndPaint; static DrawTextW_t pDrawTextW; static GetClientRect_t pGetClientRect;
static DefWindowProcW_t pDefWindowProcW; static PostQuitMessage_t pPostQuitMessage; static PostMessageW_t pPostMessageW;
static SelectObject_t pSelectObject; static HFONT carattere;
static double t_finestra;
static void com(void);

#define PRENDI(m, n) n##_t p##n = (n##_t)(void *)GetProcAddress(m, #n)

static int CALLBACK famiglia(const LOGFONTW *l, const TEXTMETRICW *t, DWORD k, LPARAM n) { (void)l; (void)t; (void)k; (*(int *)n)++; return 1; }

static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (m == WM_PAINT) {
        PAINTSTRUCT ps; RECT r; HDC dc = pBeginPaint(h, &ps);
        pGetClientRect(h, &r); r.left += 24; r.top += 24;
        if (carattere) pSelectObject(dc, carattere);
        pDrawTextW(dc, L"Ciao finestra\nBanco di prova\nAvvio dei programmi\nHackMate Wine\nuno due tre quattro\ncinque sei sette", -1, &r, DT_LEFT | DT_TOP);
        pEndPaint(h, &ps);
        if (!dipinta) { dipinta = 1; dici("dipinta", ms()); dici("finestra_fino_al_disegno", ms() - t_finestra); pPostMessageW(h, WM_APP, 0, 0); }
        return 0;
    }
    if (m == WM_APP) { if (!esci || getenv("CIAO_COM")) com(); if (esci) pPostMessageW(h, WM_CLOSE, 0, 0); return 0; }
    if (m == WM_DESTROY) { pPostQuitMessage(0); return 0; }
    return pDefWindowProcW(h, m, w, l);
}

static void com(void) {   /* dopo il primo disegno: non lo ritarda */
    double t = ms(); HMODULE O = LoadLibraryW(L"ole32.dll"); PRENDI(O, CoInitializeEx); PRENDI(O, CoCreateInstance);
    static const GUID clsid = {0x00021401, 0, 0, {0xC0, 0, 0, 0, 0, 0, 0, 0x46}}, iid = {0x000214F9, 0, 0, {0xC0, 0, 0, 0, 0, 0, 0, 0x46}};
    void *x = NULL; pCoInitializeEx(NULL, COINIT_APARTMENTTHREADED); HRESULT r = pCoCreateInstance(&clsid, NULL, CLSCTX_INPROC_SERVER, &iid, &x);
    dici("com_shelllink", ms() - t); dici("com_esito", SUCCEEDED(r) ? 0 : 1);
}

int wmain(int argc, wchar_t **argv) {
    FILETIME c, e, k, u, adesso; WCHAR nome[MAX_PATH], *b; char f[MAX_PATH * 3];
    QueryPerformanceFrequency(&freq); QueryPerformanceCounter(&t_main);
    GetSystemTimePreciseAsFileTime(&adesso);
    if (GetEnvironmentVariableA("CIAO_USCITA", f, sizeof f) && f[0]) uscita = fopen(f, "a");
    GetModuleFileNameW(NULL, nome, MAX_PATH); b = wcsrchr(nome, L'\\'); b = b ? b + 1 : nome;
    for (WCHAR *q = b; *q; q++) if (*q >= L'A' && *q <= L'Z') *q += 32;
    esci = wcsstr(b, L"esci") != NULL || (argc > 1 && !wcscmp(argv[1], L"esci"));
    if (GetProcessTimes(GetCurrentProcess(), &c, &e, &k, &u)) {
        ULONGLONG a = ((ULONGLONG)adesso.dwHighDateTime << 32) | adesso.dwLowDateTime, d = ((ULONGLONG)c.dwHighDateTime << 32) | c.dwLowDateTime;
        dici("caricatore", a > d ? (double)(a - d) / 10000.0 : -1);
    }

    double t = ms();
    HMODULE U = LoadLibraryW(L"user32.dll"), G = LoadLibraryW(L"gdi32.dll");
    dici("user32", ms() - t);
    if (!U || !G) { dici("errore_user32", 1); return 2; }

    t = ms();
    HMODULE A = LoadLibraryW(L"advapi32.dll"); PRENDI(A, RegOpenKeyExW); PRENDI(A, RegQueryValueExW); PRENDI(A, RegCloseKey);
    int letture = 0;
    for (int i = 0; i < 200; i++) {
        HKEY h; WCHAR v[256]; DWORD n = sizeof v, ty;
        if (pRegOpenKeyExW(HKEY_LOCAL_MACHINE, L"Software\\Microsoft\\Windows NT\\CurrentVersion", 0, KEY_READ, &h) == 0) {
            if (pRegQueryValueExW(h, L"ProductName", NULL, &ty, (BYTE *)v, &n) == 0) letture++;
            pRegCloseKey(h);
        }
    }
    dici("registro_200_letture", ms() - t); dici("registro_letture_riuscite", letture);

    PRENDI(U, GetDC); PRENDI(U, ReleaseDC); PRENDI(G, EnumFontFamiliesExW); PRENDI(G, CreateFontW); PRENDI(G, GetTextExtentPoint32W);
    pSelectObject = (SelectObject_t)(void *)GetProcAddress(G, "SelectObject");
    t = ms(); HDC dc = pGetDC(NULL); dici("primo_getdc", ms() - t);
    t = ms(); carattere = pCreateFontW(-16, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Tahoma");
    { SIZE s; HGDIOBJ o = pSelectObject(dc, carattere); pGetTextExtentPoint32W(dc, L"Ciao", 4, &s); pSelectObject(dc, o); }
    dici("primo_carattere", ms() - t);
    t = ms(); { LOGFONTW lf; int n = 0; ZeroMemory(&lf, sizeof lf); lf.lfCharSet = DEFAULT_CHARSET; pEnumFontFamiliesExW(dc, &lf, famiglia, (LPARAM)&n, 0); dici("caratteri_elenco", ms() - t); dici("caratteri_famiglie", n); }
    pReleaseDC(NULL, dc);

    PRENDI(U, RegisterClassW); PRENDI(U, CreateWindowExW); PRENDI(U, ShowWindow); PRENDI(U, UpdateWindow); PRENDI(U, GetMessageW);
    PRENDI(U, TranslateMessage); PRENDI(U, DispatchMessageW); PRENDI(U, LoadCursorW);
    pBeginPaint = (BeginPaint_t)(void *)GetProcAddress(U, "BeginPaint"); pEndPaint = (EndPaint_t)(void *)GetProcAddress(U, "EndPaint");
    pDrawTextW = (DrawTextW_t)(void *)GetProcAddress(U, "DrawTextW"); pGetClientRect = (GetClientRect_t)(void *)GetProcAddress(U, "GetClientRect");
    pDefWindowProcW = (DefWindowProcW_t)(void *)GetProcAddress(U, "DefWindowProcW"); pPostQuitMessage = (PostQuitMessage_t)(void *)GetProcAddress(U, "PostQuitMessage");
    pPostMessageW = (PostMessageW_t)(void *)GetProcAddress(U, "PostMessageW");
    t_finestra = ms();
    WNDCLASSW wc; ZeroMemory(&wc, sizeof wc); wc.lpfnWndProc = proc; wc.hInstance = GetModuleHandleW(NULL); wc.lpszClassName = L"CiaoFinestra";
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1); wc.hCursor = pLoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    pRegisterClassW(&wc);
    HWND h = pCreateWindowExW(0, L"CiaoFinestra", L"Ciao finestra", WS_OVERLAPPEDWINDOW, 120, 120, 640, 400, NULL, NULL, wc.hInstance, NULL);
    dici("createwindow", ms() - t_finestra);
    pShowWindow(h, SW_SHOWNORMAL); pUpdateWindow(h);
    dici("showwindow", ms() - t_finestra);

    MSG m;
    while (pGetMessageW(&m, NULL, 0, 0) > 0) { pTranslateMessage(&m); pDispatchMessageW(&m); }
    dici("fine", ms());
    if (uscita) fclose(uscita);
    return 0;
}
