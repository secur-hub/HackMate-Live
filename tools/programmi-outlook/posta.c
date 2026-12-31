// Attrezzi della prova di Outlook, dentro l'ambiente Wine della prova:
//   posta radice FILE.der    il certificato di prova diventa fidato per questo utente
//   posta fidato PORTA       un programma di Windows si fida del nostro server? (WinHTTP; non è un sito, conta solo l'errore sul certificato)
//   posta scrivi FILE        batte quello che c'è scritto nel file, per esempio la password, che così non passa dai registri
//   posta tasto NOME         invio | tab | alt+s | f9 | esc
//   posta fuoco              il campo che riceve i tasti: tipo e quante lettere ci sono, mai quali
//   posta campo FILE         mette quello che c'è nel file nel campo della password della finestra «Posta elettronica Internet», e preme OK
//   posta figli              la finestra davanti e i suoi pezzi: tipo e testo, mai il contenuto dei campi dove si scrive
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <wincrypt.h>
#include <winhttp.h>
#include <stdio.h>
static void batti(WORD v, WCHAR c, BOOL su) { INPUT i = { .type = INPUT_KEYBOARD }; i.ki.wVk = v; i.ki.wScan = c; i.ki.dwFlags = (c ? KEYEVENTF_UNICODE : 0) | (su ? KEYEVENTF_KEYUP : 0); SendInput(1, &i, sizeof i); Sleep(25); }
static HWND segreto; static BOOL CALLBACK cerca(HWND h, LPARAM l) {
    WCHAR c[40] = L""; (void)l; GetClassNameW(h, c, 40); if (!segreto && !_wcsicmp(c, L"Edit") && IsWindowVisible(h) && (GetWindowLongW(h, GWL_STYLE) & ES_PASSWORD)) segreto = h; return TRUE;
}
static HWND dialogo; static BOOL CALLBACK richiesta(HWND h, LPARAM l) {
    WCHAR c[40] = L"", t[120] = L""; (void)l; GetClassNameW(h, c, 40); GetWindowTextW(h, t, 120);
    if (!dialogo && IsWindowVisible(h) && !wcscmp(c, L"#32770") && wcsstr(t, L"Posta elettronica Internet")) dialogo = h;
    return TRUE;
}
static BOOL CALLBACK pezzo(HWND h, LPARAM l) {
    WCHAR c[80] = L"", t[160] = L""; char u[600]; DWORD_PTR z; (void)l; if (!IsWindowVisible(h)) return TRUE;
    GetClassNameW(h, c, 80); if (!wcsstr(c, L"Edit") && !wcsstr(c, L"EDIT") && !wcsstr(c, L"RichEdit")) SendMessageTimeoutW(h, WM_GETTEXT, 160, (LPARAM)t, SMTO_ABORTIFHUNG, 400, &z);
    WCHAR r[300]; _snwprintf(r, 299, L"  [%ls] '%ls'", c, t); r[299] = 0; WideCharToMultiByte(CP_UTF8, 0, r, -1, u, sizeof u, NULL, NULL); puts(u); return TRUE;
}
int wmain(int n, WCHAR **v) {
    static char b[65536]; int k = 0;
    if (n == 3 && (!wcscmp(v[1], L"radice") || !wcscmp(v[1], L"scrivi") || !wcscmp(v[1], L"campo"))) { FILE *f = _wfopen(v[2], L"rb"); if (!f) return 3; k = (int)fread(b, 1, sizeof b - 1, f); fclose(f); b[k] = 0; }
    if (n == 3 && !wcscmp(v[1], L"radice")) {
        HCERTSTORE s = CertOpenStore(CERT_STORE_PROV_SYSTEM_W, 0, 0, CERT_SYSTEM_STORE_CURRENT_USER, L"Root");
        BOOL e = s && CertAddEncodedCertificateToStore(s, X509_ASN_ENCODING, (BYTE *)b, k, CERT_STORE_ADD_REPLACE_EXISTING, NULL); printf("radice: %s, errore %lx\n", e ? "messa" : "no", e ? 0 : GetLastError()); if (s) CertCloseStore(s, 0); return !e;
    }
    if (n == 3 && !wcscmp(v[1], L"fidato")) {
        HINTERNET a = WinHttpOpen(L"prova", WINHTTP_ACCESS_TYPE_NO_PROXY, NULL, NULL, 0), c = WinHttpConnect(a, L"localhost", (INTERNET_PORT)_wtoi(v[2]), 0), r = WinHttpOpenRequest(c, L"GET", L"/", NULL, NULL, NULL, WINHTTP_FLAG_SECURE);
        WinHttpSetTimeouts(r, 5000, 5000, 5000, 8000); BOOL e = WinHttpSendRequest(r, NULL, 0, NULL, 0, 0, 0); DWORD x = e ? 0 : GetLastError(); printf("fidato: %s, errore %lu\n", e ? "si" : "no", x); return !e;
    }
    if (n == 3 && !wcscmp(v[1], L"scrivi")) { static WCHAR w[4096]; MultiByteToWideChar(CP_UTF8, 0, b, -1, w, 4096); for (WCHAR *p = w; *p && *p != '\r' && *p != '\n'; p++) { batti(0, *p, FALSE); batti(0, *p, TRUE); } puts("scritto"); return 0; }
    if (n == 3 && !wcscmp(v[1], L"campo")) {
        static WCHAR w[4096]; DWORD_PTR z = 0; MultiByteToWideChar(CP_UTF8, 0, b, -1, w, 4096); EnumWindows(richiesta, 0); if (dialogo) EnumChildWindows(dialogo, cerca, 0);
        if (!segreto) { puts("campo della password non trovato"); return 1; }
        SendMessageTimeoutW(segreto, WM_SETTEXT, 0, (LPARAM)w, SMTO_ABORTIFHUNG, 3000, &z); SendMessageTimeoutW(segreto, WM_GETTEXTLENGTH, 0, 0, SMTO_ABORTIFHUNG, 3000, &z);
        printf("campo della password: %d lettere su %d\n", (int)z, (int)wcslen(w)); PostMessageW(dialogo, WM_COMMAND, IDOK, (LPARAM)GetDlgItem(dialogo, IDOK)); return 0;
    }
    if (n == 3 && !wcscmp(v[1], L"tasto")) {
        WORD t = !wcscmp(v[2], L"invio") ? VK_RETURN : !wcscmp(v[2], L"tab") ? VK_TAB : !wcscmp(v[2], L"f9") ? VK_F9 : !wcscmp(v[2], L"esc") ? VK_ESCAPE : !wcscmp(v[2], L"alt+s") ? 'S' : 0; if (!t) return 2;
        BOOL alt = t == 'S';
        if (alt) batti(VK_MENU, 0, FALSE);
        batti(t, 0, FALSE); batti(t, 0, TRUE);
        if (alt) batti(VK_MENU, 0, TRUE);
        return 0;
    }
    if (n == 2 && !wcscmp(v[1], L"fuoco")) {
        GUITHREADINFO g = { .cbSize = sizeof g }; WCHAR c[80] = L""; DWORD_PTR q = 0; GetGUIThreadInfo(0, &g); if (g.hwndFocus) { GetClassNameW(g.hwndFocus, c, 80); SendMessageTimeoutW(g.hwndFocus, WM_GETTEXTLENGTH, 0, 0, SMTO_ABORTIFHUNG, 800, &q); }
        printf("fuoco: %ls, id %d, lettere %d\n", c[0] ? c : L"nessuno", g.hwndFocus ? GetDlgCtrlID(g.hwndFocus) : 0, (int)q); return 0;
    }
    if (n == 2 && !wcscmp(v[1], L"figli")) { HWND h = GetForegroundWindow(); if (!h) { puts("nessuna finestra davanti"); return 0; } pezzo(h, 0); EnumChildWindows(h, pezzo, 0); return 0; }
    return 2;
}
