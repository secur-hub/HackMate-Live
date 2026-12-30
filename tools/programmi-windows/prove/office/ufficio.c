// Guarda e tocca le finestre di Windows durante le prove di Office:
//   ufficio finestre        programma [classe] 'titolo' LxA @x,y, una riga per finestra che si vede
//   ufficio attiva CLASSE   porta avanti la prima di quel tipo e dice se è libera
//   ufficio clicca X Y      il tasto sinistro del mouse
//   ufficio chiudi CLASSE   chiede di chiudersi, come con la X
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static const WCHAR *voglio; static HWND trovata;
static BOOL CALLBACK una(HWND h, LPARAM l) {
    WCHAR c[80] = L"", t[300] = L"", f[MAX_PATH] = L"?", w[800], *q; char u[2400]; RECT r; DWORD pid, n = MAX_PATH; DWORD_PTR z; (void)l;
    if (!IsWindowVisible(h)) return TRUE;
    GetClassNameW(h, c, 80); GetWindowRect(h, &r);
    if (voglio) { if (!lstrcmpiW(c, voglio) && !trovata) trovata = h; return TRUE; }
    GetWindowThreadProcessId(h, &pid); HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid); if (p) { QueryFullProcessImageNameW(p, 0, f, &n); CloseHandle(p); }
    q = wcsrchr(f, L'\\'); q = q ? q + 1 : f; if (!lstrcmpiW(q, L"explorer.exe") || r.right - r.left < 2) return TRUE;
    SendMessageTimeoutW(h, WM_GETTEXT, 300, (LPARAM)t, SMTO_ABORTIFHUNG, 500, &z);
    _snwprintf(w, 799, L"%ls [%ls] '%ls' %ldx%ld @%ld,%ld", q, c, t, r.right - r.left, r.bottom - r.top, r.left, r.top); w[799] = 0;
    for (q = w; *q; q++) if (*q < 32) *q = ' ';
    WideCharToMultiByte(CP_UTF8, 0, w, -1, u, sizeof u, NULL, NULL); puts(u); return TRUE;
}
int wmain(int n, WCHAR **v) {
    SetProcessDPIAware();
    if (n == 2 && !wcscmp(v[1], L"finestre")) { EnumWindows(una, 0); printf("schermo %d\n", GetSystemMetrics(SM_CXSCREEN)); return 0; }
    if (n == 3 && !wcscmp(v[1], L"attiva")) { voglio = v[2]; EnumWindows(una, 0); if (trovata) { SetForegroundWindow(trovata); Sleep(800); } puts(!trovata ? "assente" : IsWindowEnabled(trovata) ? "libera" : "bloccata"); return 0; }
    if (n == 3 && !wcscmp(v[1], L"chiudi")) { voglio = v[2]; EnumWindows(una, 0); puts(trovata && PostMessageW(trovata, WM_SYSCOMMAND, SC_CLOSE, 0) ? "chiesto" : "assente"); return 0; }
    if (n == 4 && !wcscmp(v[1], L"clicca")) {
        INPUT i[2] = { { .type = INPUT_MOUSE, .mi.dwFlags = MOUSEEVENTF_LEFTDOWN }, { .type = INPUT_MOUSE, .mi.dwFlags = MOUSEEVENTF_LEFTUP } };
        SetCursorPos(_wtoi(v[2]), _wtoi(v[3])); Sleep(300); SendInput(1, i, sizeof *i); Sleep(80); SendInput(1, i + 1, sizeof *i); return 0;
    }
    return 2;
}
