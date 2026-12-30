// Il programma di prova: una finestra 700x450 di un colore solo. In avvii.txt, accanto a sé, scrive come è stato avviato e quale Direct3D ha caricato.
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#ifndef COLORE
#define COLORE RGB(255, 0, 255)
#endif
#ifndef TITOLO
#define TITOLO L"HackMate prova"
#endif
#ifdef FINTA
__declspec(dllimport) int hml_finta(void);   // da hmlfinta.dll, nostra: se manca il programma non parte (prove dei componenti)
#endif
#ifndef CLASSE
#define CLASSE L"hml"
#endif
static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b) {
    if (m == WM_PAINT) { PAINTSTRUCT p; HDC c = BeginPaint(w, &p); RECT r; GetClientRect(w, &r); HBRUSH h = CreateSolidBrush(COLORE); FillRect(c, &r, h); DeleteObject(h); EndPaint(w, &p); return 0; }
    if (m == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcW(w, m, a, b);
}
#ifdef PAGINE
// Le finte pagine del primo avvio di Office, con gli stessi titoli e pulsanti: 1 = le tre della privacy, 2 = una che la prova non conosce.
// Quello che si preme finisce in pagine.txt; con quel file già presente non si mostrano più.
static WCHAR scelte[MAX_PATH]; static int pagina; static HFONT carattere;
static const struct { const WCHAR *titolo, *b[2]; } pagine[] = { { L"Microsoft rispetta la tua privacy", { L"Avanti", NULL } }, { L"Come migliorare assieme", { L"Non inviare dati facoltativi", L"Invia dati facoltativi" } },
    { L"Ottimizzazione delle esperienze", { L"Fatto", NULL } }, { L"Contratto di licenza", { L"Accetto", L"Rifiuto" } } };
static void segna(const WCHAR *s) { FILE *f = _wfopen(scelte, L"ab"); if (f) { fprintf(f, "%ls\n", s); fclose(f); } }
static void metti(HWND w) {
    for (HWND f; (f = GetWindow(w, GW_CHILD)); ) DestroyWindow(f);
    SetWindowTextW(w, pagine[pagina].titolo);
    for (int i = 0; i < 2 && pagine[pagina].b[i]; i++) SendMessageW(CreateWindowW(L"BUTTON", pagine[pagina].b[i], WS_CHILD | WS_VISIBLE, 40, 200 + 70 * i, 420, 50, w, (HMENU)(INT_PTR)(10 + i), NULL, NULL), WM_SETFONT, (WPARAM)carattere, TRUE);
}
static LRESULT CALLBACK pagina_proc(HWND w, UINT m, WPARAM a, LPARAM b) {
    if (m == WM_COMMAND && a >= 10 && a < 12) { segna(pagine[pagina].b[a - 10]); if (pagina >= 2) { EnableWindow(GetWindow(w, GW_OWNER), TRUE); DestroyWindow(w); } else { pagina++; metti(w); } return 0; }
    return DefWindowProcW(w, m, a, b);
}
static void primo_avvio(HWND padre, HINSTANCE h) {
    GetModuleFileNameW(NULL, scelte, MAX_PATH); wcscpy(wcsrchr(scelte, L'\\') + 1, PAGINE == 1 ? L"pagine-privacy.txt" : L"pagine-altre.txt"); if (GetFileAttributesW(scelte) != INVALID_FILE_ATTRIBUTES) return;
    segna(L"mostrata"); carattere = CreateFontW(-28, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, 0, 0, L"Arial"); pagina = PAGINE == 1 ? 0 : 3;
    WNDCLASSW k = { .lpfnWndProc = pagina_proc, .hInstance = h, .lpszClassName = L"NUIDialog", .hbrBackground = GetStockObject(WHITE_BRUSH), .hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW) }; RegisterClassW(&k);
    HWND w = CreateWindowExW(0, L"NUIDialog", L"", WS_POPUP | WS_CAPTION | WS_VISIBLE, 160, 140, 520, 400, padre, NULL, h, NULL); EnableWindow(padre, FALSE); metti(w); SetForegroundWindow(w);
}
#endif
int WINAPI wWinMain(HINSTANCE h, HINSTANCE x, PWSTR riga, int come) {
    (void)x; (void)riga; WCHAR f[32768], d[32768]; char t[65536]; int n;
#ifdef FINTA
    if (hml_finta() != 42) return 4;
#endif
    HMODULE m = LoadLibraryW(L"d3d11.dll"); HRESULT (WINAPI *crea)(void *, int, void *, UINT, void *, UINT, UINT, void **, void *, void **) = m ? (void *)GetProcAddress(m, "D3D11CreateDevice") : NULL;
    // Con DXMT basta averla caricata: creare il dispositivo sulla scheda grafica finta dei Mac di GitHub ferma il programma dentro Metal.
    void *disp = NULL; HRESULT e = crea && !GetModuleHandleW(L"winemetal.dll") ? crea(NULL, 1, NULL, 0, NULL, 0, 7, &disp, NULL, NULL) : -1;
    GetModuleFileNameW(NULL, f, 32768); WCHAR *u = wcsrchr(f, L'\\'); wcscpy(u + 1, L"avvii.txt"); GetCurrentDirectoryW(32768, d);
    static WCHAR s[65536]; _snwprintf(s, 65535, L"AVVIO|%ls|cartella %ls|winemetal %ls|wined3d %ls|d3d11 %08lx\n", GetCommandLineW(), d, GetModuleHandleW(L"winemetal.dll") ? L"si" : L"no", GetModuleHandleW(L"wined3d.dll") ? L"si" : L"no", (unsigned long)e);
    int quanti; WCHAR **voci = CommandLineToArgvW(GetCommandLineW(), &quanti); n = (int)wcslen(s) - 1;
    _snwprintf(s + n, 65535 - n, L"|ultimo argomento %ls\n", quanti > 1 && GetFileAttributesW(voci[quanti - 1]) != INVALID_FILE_ATTRIBUTES ? L"trovato" : L"non trovato");
    n = WideCharToMultiByte(CP_UTF8, 0, s, -1, t, sizeof t, NULL, NULL); FILE *o = _wfopen(f, L"ab"); if (o) { fwrite(t, 1, n - 1, o); fclose(o); }
    WNDCLASSW k = { .lpfnWndProc = proc, .hInstance = h, .lpszClassName = CLASSE, .hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW), .hIcon = LoadIconW(h, MAKEINTRESOURCEW(1)) }; RegisterClassW(&k);
    HWND w = CreateWindowExW(0, CLASSE, TITOLO, WS_POPUP | WS_VISIBLE | WS_SYSMENU, POSTO, 700, 450, NULL, NULL, h, NULL); if (!w) return 3;
    ShowWindow(w, come == SW_HIDE ? SW_SHOW : come); SetForegroundWindow(w);
#ifdef PAGINE
    primo_avvio(w, h);
#endif
    MSG q; while (GetMessageW(&q, NULL, 0, 0) > 0) { TranslateMessage(&q); DispatchMessageW(&q); }
    return 0;
}
