/* Le finestre aperte nell'ambiente di Wine, viste da dentro: una riga per ogni finestra visibile.
 *   finestre.exe        ->  pid|programma|titolo|larghezza x altezza|parole lette nei controlli figli
 * Serve alle prove dei programmi freeware: il titolo dice se si è aperta la finestra giusta, le parole se è disegnata
 * con i suoi controlli. Nessuna fotografia. Scritto per le prove di HackMate-Live (GPL-3.0). */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdio.h>

static char riga[4096];
static int parole;

static void aggiungi(const WCHAR *t) {
    char u[1024]; int n;
    if (!t[0] || parole >= 12) return;
    n = WideCharToMultiByte(CP_UTF8, 0, t, -1, u, sizeof u, NULL, NULL);
    if (n <= 1) return;
    for (char *c = u; *c; c++) if (*c == '|' || *c == '\n' || *c == '\r') *c = ' ';
    if (strlen(riga) + strlen(u) + 4 < sizeof riga) { strcat(riga, parole ? ", " : ""); strcat(riga, u); parole++; }
}

static BOOL CALLBACK figlia(HWND h, LPARAM l) {
    WCHAR t[256]; (void)l;
    if (IsWindowVisible(h) && GetWindowTextW(h, t, 256) > 0) aggiungi(t);
    return TRUE;
}

static BOOL CALLBACK una(HWND h, LPARAM l) {
    WCHAR t[512] = L"", p[MAX_PATH] = L"?"; char tu[1600], pu[MAX_PATH * 3]; DWORD pid = 0, n = MAX_PATH; RECT r; HANDLE pr;
    (void)l;
    if (!IsWindowVisible(h) || !GetWindowRect(h, &r) || r.right - r.left < 50 || r.bottom - r.top < 30) return TRUE;
    GetWindowTextW(h, t, 512); GetWindowThreadProcessId(h, &pid);
    if ((pr = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid))) { if (!QueryFullProcessImageNameW(pr, 0, p, &n)) wcscpy(p, L"?"); CloseHandle(pr); }
    WCHAR *b = wcsrchr(p, L'\\'); b = b ? b + 1 : p;
    WideCharToMultiByte(CP_UTF8, 0, t, -1, tu, sizeof tu, NULL, NULL); WideCharToMultiByte(CP_UTF8, 0, b, -1, pu, sizeof pu, NULL, NULL);
    for (char *c = tu; *c; c++) if (*c == '|' || *c == '\n' || *c == '\r') *c = ' ';
    riga[0] = 0; parole = 0; EnumChildWindows(h, figlia, 0);
    printf("%lu|%s|%s|%ldx%ld|%s\n", pid, pu, tu, r.right - r.left, r.bottom - r.top, riga);
    return TRUE;
}

int wmain(void) {
    EnumWindows(una, 0);
    fflush(stdout);
    return 0;
}
