// Guarda e tocca le finestre di un programma di Windows, per le prove con Steam. Non scrive mai testo in una casella.
//   tocca finestre            programma|classe|titolo|LxA|x,y|libera, una riga per finestra che si vede
//   tocca pagina PROGRAMMA    che cosa c'è nella sua finestra di dialogo: titolo, scritte, caselle con la spunta e pulsanti, con il punto al centro
//   tocca clicca X Y          il tasto sinistro del mouse
//   tocca chiudi PROGRAMMA    chiede a tutte le sue finestre di chiudersi, come con la X
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static const WCHAR *di; static int quante;
static void dici(const WCHAR *f, ...) {
    static WCHAR w[2000]; static char u[6000]; va_list a; va_start(a, f); _vsnwprintf(w, 1999, f, a); va_end(a); w[1999] = 0;
    for (WCHAR *q = w; *q; q++) if (*q < 32) *q = ' ';
    WideCharToMultiByte(CP_UTF8, 0, w, -1, u, sizeof u, NULL, NULL); puts(u);
}
static void testo(HWND h, WCHAR *t, int n) {   // senza la & che sottolinea una lettera
    DWORD_PTR z; WCHAR *a = t, *b = t; t[0] = 0; SendMessageTimeoutW(h, WM_GETTEXT, n, (LPARAM)t, SMTO_ABORTIFHUNG, 1000, &z); t[n - 1] = 0;
    for (; *a; a++) { if (*a == '|') *a = '/'; if (*a != '&') *b++ = *a; }
    *b = 0;
}
static const WCHAR *programma(HWND h) {
    static WCHAR f[MAX_PATH]; DWORD pid = 0, n = MAX_PATH; wcscpy(f, L"?"); GetWindowThreadProcessId(h, &pid);
    HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid); if (p) { QueryFullProcessImageNameW(p, 0, f, &n); CloseHandle(p); }
    WCHAR *q = wcsrchr(f, L'\\'); return q ? q + 1 : f;
}
static BOOL CALLBACK figlio(HWND h, LPARAM l) {
    WCHAR c[80] = L"", t[400]; RECT r; (void)l; if (!IsWindowVisible(h)) return TRUE;
    GetClassNameW(h, c, 80); GetWindowRect(h, &r); testo(h, t, 400); int x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
    if (!lstrcmpiW(c, L"Button")) {
        DWORD s = GetWindowLongW(h, GWL_STYLE) & 0xf;
        if (s == BS_GROUPBOX) return TRUE;
        if (s == BS_CHECKBOX || s == BS_AUTOCHECKBOX || s == BS_RADIOBUTTON || s == BS_AUTORADIOBUTTON) dici(L"casella|%d|%d|%ls|%ls", x, y, SendMessageW(h, BM_GETCHECK, 0, 0) == BST_CHECKED ? L"accesa" : L"spenta", t);
        else dici(L"pulsante|%d|%d|%ls|%ls", x, y, IsWindowEnabled(h) ? L"libero" : L"spento", t);
    } else if (*t) dici(L"scritta|%d|%d|%ls|%.120ls", x, y, c, t);
    return TRUE;
}
static BOOL CALLBACK una(HWND h, LPARAM l) {
    WCHAR c[80] = L"", t[300]; RECT r; if (!IsWindowVisible(h)) return TRUE;
    const WCHAR *p = programma(h); GetClassNameW(h, c, 80); GetWindowRect(h, &r); if (r.right - r.left < 2) return TRUE;
    if (l == 0) { if (lstrcmpiW(p, L"explorer.exe")) { testo(h, t, 300); dici(L"%ls|%ls|%.100ls|%ldx%ld|%ld,%ld|%ls", p, c, t, r.right - r.left, r.bottom - r.top, r.left, r.top, IsWindowEnabled(h) ? L"libera" : L"bloccata"); } return TRUE; }
    if (lstrcmpiW(p, di)) return TRUE;
    if (l == 1 && !lstrcmpiW(c, L"#32770") && IsWindowEnabled(h)) { testo(h, t, 300); dici(L"dialogo|%ld|%ld|%ldx%ld|%ls", r.left, r.top, r.right - r.left, r.bottom - r.top, t); SetForegroundWindow(h); EnumChildWindows(h, figlio, 0); quante++; return FALSE; }
    if (l == 2 && !GetWindow(h, GW_OWNER) && PostMessageW(h, WM_SYSCOMMAND, SC_CLOSE, 0)) quante++;
    return TRUE;
}
int wmain(int n, WCHAR **v) {
    SetProcessDPIAware();
    if (n == 2 && !wcscmp(v[1], L"finestre")) { EnumWindows(una, 0); return 0; }
    if (n == 3 && !wcscmp(v[1], L"pagina")) { di = v[2]; EnumWindows(una, 1); return !quante; }
    if (n == 3 && !wcscmp(v[1], L"chiudi")) { di = v[2]; EnumWindows(una, 2); printf("chiesto a %d\n", quante); return !quante; }
    if (n == 4 && !wcscmp(v[1], L"clicca")) {
        INPUT i[2] = { { .type = INPUT_MOUSE, .mi.dwFlags = MOUSEEVENTF_LEFTDOWN }, { .type = INPUT_MOUSE, .mi.dwFlags = MOUSEEVENTF_LEFTUP } };
        SetCursorPos(_wtoi(v[2]), _wtoi(v[3])); Sleep(300); SendInput(1, i, sizeof *i); Sleep(80); SendInput(1, i + 1, sizeof *i); return 0;
    }
    return 2;
}
