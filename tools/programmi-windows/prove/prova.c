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
static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b) {
    if (m == WM_PAINT) { PAINTSTRUCT p; HDC c = BeginPaint(w, &p); RECT r; GetClientRect(w, &r); HBRUSH h = CreateSolidBrush(COLORE); FillRect(c, &r, h); DeleteObject(h); EndPaint(w, &p); return 0; }
    if (m == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcW(w, m, a, b);
}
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
    WNDCLASSW k = { .lpfnWndProc = proc, .hInstance = h, .lpszClassName = L"hml", .hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW), .hIcon = LoadIconW(h, MAKEINTRESOURCEW(1)) }; RegisterClassW(&k);
    HWND w = CreateWindowExW(0, L"hml", TITOLO, WS_POPUP | WS_VISIBLE | WS_SYSMENU, POSTO, 700, 450, NULL, NULL, h, NULL); if (!w) return 3;
    ShowWindow(w, come == SW_HIDE ? SW_SHOW : come); SetForegroundWindow(w); MSG q; while (GetMessageW(&q, NULL, 0, 0) > 0) { TranslateMessage(&q); DispatchMessageW(&q); }
    return 0;
}
