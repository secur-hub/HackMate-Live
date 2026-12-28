// Prove della stampante di riserva «PDF (Wine)».
//   prova-stampa.exe senza N        nessuna stampante nel sistema: c'è la nostra, si misura e stampa davvero (N distingue i file)
//   prova-stampa.exe con NOME       c'è una stampante vera: la nostra non c'è più
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <winspool.h>
#include <commdlg.h>
#include <shlobj.h>
#include <stdio.h>
#include <string>
#include <vector>
#include <algorithm>
using std::wstring; using std::string; using std::vector;

static int male, bene; static wchar_t nostra[] = L"PDF (Wine)";
static void esito(const char *nome, bool ok, const char *f = "", ...) {
    char b[600]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a);
    printf("%s %-28s %s\n", ok ? "ok" : "NO", nome, b); fflush(stdout); ok ? ++bene : ++male;
}
static vector<wstring> elenco(DWORD livello) {
    DWORD n = 0, q = 0; EnumPrintersW(PRINTER_ENUM_LOCAL, NULL, livello, NULL, 0, &n, &q); vector<BYTE> b(n + 1); vector<wstring> r;
    if (EnumPrintersW(PRINTER_ENUM_LOCAL, NULL, livello, b.data(), n, &n, &q)) for (DWORD i = 0; i < q; ++i)
        r.push_back(livello == 2 ? ((PRINTER_INFO_2W *)b.data())[i].pPrinterName : livello == 4 ? ((PRINTER_INFO_4W *)b.data())[i].pPrinterName : ((PRINTER_INFO_5W *)b.data())[i].pPrinterName);
    return r;
}
static wstring predefinita() { wchar_t b[260] = L""; DWORD n = 260; return GetDefaultPrinterW(b, &n) ? b : L"(nessuna)"; }
static vector<BYTE> impostazioni(wchar_t *nome, DWORD campi = 0, short verso = 0, short carta = 0, short punti = 0, short colore = 0) {
    HANDLE h; if (!OpenPrinterW(nome, &h, NULL)) return {}; LONG n = DocumentPropertiesW(NULL, h, nome, NULL, NULL, 0); vector<BYTE> b(n > 0 ? n : 0);
    if (n > 0) { auto *d = (DEVMODEW *)b.data(); if (DocumentPropertiesW(NULL, h, nome, d, NULL, DM_OUT_BUFFER) != IDOK) b.clear();
        else if (campi) { d->dmFields |= campi; if (campi & DM_ORIENTATION) d->dmOrientation = verso; if (campi & DM_PAPERSIZE) d->dmPaperSize = carta; if (campi & DM_PRINTQUALITY) { d->dmPrintQuality = punti; d->dmYResolution = punti; } if (campi & DM_COLOR) d->dmColor = colore;
            if (DocumentPropertiesW(NULL, h, nome, d, d, DM_IN_BUFFER | DM_OUT_BUFFER) != IDOK) b.clear(); } }
    ClosePrinter(h); return b;
}
static bool circa(int a, int b, int s = 6) { return abs(a - b) <= s; }
static double ms() { LARGE_INTEGER f, q; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&q); return q.QuadPart * 1e3 / f.QuadPart; }

// Una pagina riconoscibile: un quadrato rosso a un quarto della pagina, uno blu a tre quarti, una riga di testo in alto.
static void pagina(HDC h, int n) {
    int w = GetDeviceCaps(h, HORZRES), a = GetDeviceCaps(h, VERTRES), d = GetDeviceCaps(h, LOGPIXELSY); StartPage(h);
    HBRUSH r = CreateSolidBrush(RGB(255, 0, 0)), b = CreateSolidBrush(RGB(0, 0, 255)); RECT q = {w / 4 - w / 10, a / 4 - w / 10, w / 4 + w / 10, a / 4 + w / 10}, z = {w * 3 / 4 - w / 10, a * 3 / 4 - w / 10, w * 3 / 4 + w / 10, a * 3 / 4 + w / 10};
    FillRect(h, &q, r); FillRect(h, &z, b); DeleteObject(r); DeleteObject(b);
    HFONT f = CreateFontW(-d * 14 / 72, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, 0, 0, L"Arial"), v = (HFONT)SelectObject(h, f); wchar_t t[80]; swprintf(t, 80, L"Pagina %d: perché così è più bello", n);
    TextOutW(h, w / 10, d / 3, t, wcslen(t)); DeleteObject(SelectObject(h, v));
    BITMAPINFO bi = {{sizeof(BITMAPINFOHEADER), 2, 1, 1, 24}}; BYTE verde[8] = {0, 255, 0, 0, 255, 0, 0, 0};
    StretchDIBits(h, w * 3 / 4 - w / 10, a / 4 - w / 10, w / 5, w / 5, 0, 0, 2, 1, verde, &bi, DIB_RGB_COLORS, SRCCOPY); EndPage(h);
}
static int stampa(const vector<BYTE> &dm, const wchar_t *titolo, const wchar_t *dove, int pagine, bool ps = false, DWORD *errore = NULL, wchar_t *nome = nostra) {
    HDC h = CreateDCW(NULL, nome, NULL, dm.empty() ? NULL : (DEVMODEW *)dm.data()); if (!h) return -100;
    DOCINFOW i = {sizeof i, titolo, dove}; int r = StartDocW(h, &i); if (r <= 0) { DeleteDC(h); return -200; }
    for (int p = 1; p <= pagine; ++p) pagina(h, p);
    if (ps) { StartPage(h); BYTE b[20] = {10, 0, 's', 'h', 'o', 'w', 'p', 'a', 'g', 'e', '\n'}; ExtEscape(h, PASSTHROUGH, 12, (char *)b, 0, NULL); EndPage(h); }
    SetLastError(0); r = EndDoc(h); if (errore) *errore = GetLastError(); DeleteDC(h); return r;
}
static string contenuto(const wstring &f) {
    string s; FILE *h = _wfopen(f.c_str(), L"rb"); if (!h) return s; char b[65536]; size_t n; while ((n = fread(b, 1, sizeof b, h)) > 0) s.append(b, n); fclose(h); return s;
}
static bool esiste(const wstring &f) { return GetFileAttributesW(f.c_str()) != INVALID_FILE_ATTRIBUTES; }
static void per_dopo(const char *che, const wstring &f) {       // il percorso vero, perché lo guardi un programma che non è di Wine
    auto u = (char *(CDECL *)(const wchar_t *))GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "wine_get_unix_file_name"); char *p = u ? u(f.c_str()) : NULL; printf("FILE %s %s\n", che, p ? p : "?");
}
static bool buono(const string &s, int pagine, const char *colori) {
    char c[40]; sprintf(c, "/Count %d", pagine); return s.compare(0, 5, "%PDF-") == 0 && s.size() > 6 && s.compare(s.size() - 6, 6, "%%EOF\n") == 0 && s.find(c) != string::npos && s.find(colori) != string::npos;
}

static string stretto(const wstring &w) { string s; for (wchar_t c : w) s += c < 128 && c >= 32 ? (char)c : c == '\n' ? '|' : '?'; return s; }
// Chiude la finestra dell'errore e ricorda che cosa diceva.
static wstring detto; static volatile LONG finito, attesa;       // attesa: la finestra è prevista
static DWORD WINAPI guardiano(void *) {
    while (!finito) { HWND w = FindWindowW(L"#32770", nostra); if (w) { wchar_t b[1000] = L""; HWND t = GetDlgItem(w, 0xffff); if (t) GetWindowTextW(t, b, 1000); detto = b[0] ? b : L"(muta)"; if (!attesa) esito("finestra-inattesa", false, "%s", stretto(detto).c_str()); PostMessageW(w, WM_COMMAND, IDOK, 0); PostMessageW(w, WM_CLOSE, 0, 0); Sleep(300); } Sleep(50); }
    return 0;
}

static int CALLBACK conta(const LOGFONTW *, const TEXTMETRICW *, DWORD, LPARAM p) { ++*(int *)p; return 1; }
static int senza(const wchar_t *n) {
    HANDLE g = CreateThread(NULL, 0, guardiano, NULL, 0, NULL); double t0 = ms(); auto e2 = elenco(2), e4 = elenco(4), e5 = elenco(5); esito("elenco", e2.size() == 1 && e4.size() == 1 && e5.size() == 1 && e2[0] == nostra && e4[0] == nostra && e5[0] == nostra, "%d %d %d: %ls, %.0f ms", (int)e2.size(), (int)e4.size(), (int)e5.size(), e2.empty() ? L"-" : e2[0].c_str(), ms() - t0);
    esito("predefinita", predefinita() == nostra, "%ls", predefinita().c_str());
    wchar_t riga[300]; GetProfileStringW(L"windows", L"device", L"", riga, 300); esito("riga-device", !wcsncmp(riga, L"PDF (Wine),", 11), "%ls", riga);

    wchar_t porta[] = L"WINEPDF:"; int np = DeviceCapabilitiesW(nostra, porta, DC_PAPERS, NULL, NULL); vector<WORD> carte(np > 0 ? np : 0); if (np > 0) DeviceCapabilitiesW(nostra, porta, DC_PAPERS, (WCHAR *)carte.data(), NULL);
    auto ha = [&](WORD c) { return std::find(carte.begin(), carte.end(), c) != carte.end(); }; esito("carte", ha(DMPAPER_A4) && ha(DMPAPER_LETTER), "%d, A4 %d, Letter %d", np, ha(DMPAPER_A4), ha(DMPAPER_LETTER));
    vector<wchar_t> nomi(64 * (np > 0 ? np : 1)); int nn = DeviceCapabilitiesW(nostra, porta, DC_PAPERNAMES, nomi.data(), NULL); esito("nomi-carte", nn == np && nn > 0 && nomi[0], "%d, %ls", nn, nomi.data());
    int nr = DeviceCapabilitiesW(nostra, porta, DC_ENUMRESOLUTIONS, NULL, NULL); vector<LONG> ris(2 * (nr > 0 ? nr : 1)); if (nr > 0) DeviceCapabilitiesW(nostra, porta, DC_ENUMRESOLUTIONS, (WCHAR *)ris.data(), NULL);
    bool r3 = false, r6 = false; for (int i = 0; i < nr; ++i) { r3 |= ris[2 * i] == 300; r6 |= ris[2 * i] == 600; } esito("risoluzioni", nr == 2 && r3 && r6, "%d: %ld %ld", nr, ris[0], nr > 1 ? ris[2] : 0);
    esito("colori", DeviceCapabilitiesW(nostra, porta, DC_COLORDEVICE, NULL, NULL) == 1);

    auto dm = impostazioni(nostra); auto *d = (DEVMODEW *)dm.data(); esito("impostazioni", !dm.empty() && !wcscmp(d->dmDeviceName, nostra) && (d->dmPaperSize == DMPAPER_A4 || d->dmPaperSize == DMPAPER_LETTER), "%d byte, carta %d, verso %d, %d punti, colore %d", (int)dm.size(), dm.empty() ? -1 : d->dmPaperSize, dm.empty() ? -1 : d->dmOrientation, dm.empty() ? -1 : d->dmPrintQuality, dm.empty() ? -1 : d->dmColor);
    auto a4 = impostazioni(nostra, DM_PAPERSIZE | DM_ORIENTATION, DMORIENT_PORTRAIT, DMPAPER_A4), let = impostazioni(nostra, DM_PAPERSIZE | DM_ORIENTATION, DMORIENT_LANDSCAPE, DMPAPER_LETTER), fitta = impostazioni(nostra, DM_PAPERSIZE | DM_ORIENTATION | DM_PRINTQUALITY | DM_YRESOLUTION | DM_COLOR, DMORIENT_PORTRAIT, DMPAPER_A4, 600, DMCOLOR_MONOCHROME);
    auto misure = [](const char *che, const vector<BYTE> &m, int w, int h, int p) { HDC c = m.empty() ? NULL : CreateICW(L"WINSPOOL", nostra, NULL, (DEVMODEW *)m.data()); int a = GetDeviceCaps(c, PHYSICALWIDTH), b = GetDeviceCaps(c, PHYSICALHEIGHT), l = GetDeviceCaps(c, LOGPIXELSX), hr = GetDeviceCaps(c, HORZRES), vr = GetDeviceCaps(c, VERTRES);
        esito(che, c && l == p && circa(a, w) && circa(b, h) && hr == a && vr == b && GetDeviceCaps(c, TECHNOLOGY) == DT_RASPRINTER, "%dx%d, da disegnare %dx%d, %d punti", a, b, hr, vr, l); if (c) DeleteDC(c); };
    misure("misure-a4", a4, 2480, 3508, 300); misure("misure-letter-sdraiata", let, 3300, 2550, 300); misure("misure-a4-600", fitta, 4960, 7016, 600);
    HDC h = CreateDCW(NULL, nostra, NULL, NULL); TEXTMETRICW tm = {}; int fam = 0; if (h) { GetTextMetricsW(h, &tm); EnumFontFamiliesW(h, NULL, conta, (LPARAM)&fam); DeleteDC(h); } esito("disegno-e-caratteri", h && tm.tmHeight > 0 && fam > 3, "altezza %ld, %d famiglie", tm.tmHeight, fam);
    PRINTDLGW pd = {sizeof pd}; pd.Flags = PD_RETURNDEFAULT | PD_RETURNDC; BOOL ok = PrintDlgW(&pd); auto *dn = pd.hDevNames ? (DEVNAMES *)GlobalLock(pd.hDevNames) : NULL; wstring dp = dn ? (wchar_t *)dn + dn->wDeviceOffset : L"-"; esito("finestra-di-stampa", ok && pd.hDC && dp == nostra, "%d %ls", ok, dp.c_str()); if (pd.hDC) DeleteDC(pd.hDC);

    wchar_t doc[MAX_PATH]; SHGetFolderPathW(NULL, CSIDL_PERSONAL, NULL, 0, doc); wstring base = wstring(doc) + L"\\Prova stampa_ " + n, titolo = wstring(L"C:\\x\\Prova stampa: ") + n; DeleteFileW((base + L".pdf").c_str()); DeleteFileW((base + L" (2).pdf").c_str());
    double t = ms(); int r = stampa(a4, titolo.c_str(), NULL, 2); t = ms() - t; string s = contenuto(base + L".pdf"); esito("stampa", r > 0 && buono(s, 2, "/DeviceRGB") && s.find("/MediaBox[0 0 594") != string::npos, "%d, %d byte, %.0f ms per due pagine", r, (int)s.size(), t); per_dopo("colori", base + L".pdf");
    r = stampa(a4, titolo.c_str(), NULL, 1); esito("non-riscrive", r > 0 && contenuto(base + L".pdf") == s && buono(contenuto(base + L" (2).pdf"), 1, "/DeviceRGB"), "%d", r); DeleteFileW((base + L" (2).pdf").c_str());
    CreateDirectoryW(L"C:\\stampe", NULL); wstring scelto = wstring(L"C:\\stampe\\scelto ") + n + L".pdf"; t = ms(); r = stampa(fitta, L"grigia", scelto.c_str(), 1); t = ms() - t; s = contenuto(scelto); esito("in-un-file-scelto", r > 0 && buono(s, 1, "/DeviceGray") && s.find("/Width 49") != string::npos, "%d, %d byte, %.0f ms a 600 punti", r, (int)s.size(), t); per_dopo("grigia", scelto);
    scelto = wstring(L"C:\\stampe\\sdraiata ") + n + L".pdf"; r = stampa(let, L"sdraiata", scelto.c_str(), 1); s = contenuto(scelto); esito("sdraiata", r > 0 && s.find("/MediaBox[0 0 792.0000 612.0000]") != string::npos, "%d", r); per_dopo("colori", scelto);

    // Quando non si può, si dice.
    DWORD err = 0; detto.clear(); attesa = 1;
    r = stampa(a4, L"persa", L"C:\\non-c-e\\x.pdf", 1, false, &err); esito("cartella-che-non-c-e", r <= 0 && err == ERROR_PATH_NOT_FOUND && detto.find(L"C:\\non-c-e\\x.pdf") != wstring::npos, "%d, errore %lu: %s", r, err, stretto(detto).c_str()); detto.clear();
    r = stampa(a4, L"ps", L"C:\\stampe\\ps.pdf", 1, true, &err); esito("con-postscript-dentro", r <= 0 && err == ERROR_NOT_SUPPORTED && !esiste(L"C:\\stampe\\ps.pdf") && detto.find(L"PostScript") != wstring::npos, "%d, errore %lu: %s", r, err, stretto(detto).c_str());
    attesa = 0;
    HANDLE p = NULL; OpenPrinterW(nostra, &p, NULL); DOC_INFO_1W di = {(WCHAR *)L"grezza", NULL, (WCHAR *)L"RAW"}; SetLastError(0); DWORD j = StartDocPrinterW(p, 1, (BYTE *)&di); err = GetLastError(); esito("dati-grezzi-rifiutati", p && !j && err == ERROR_INVALID_DATATYPE, "%lu, errore %lu", j, err); if (p) ClosePrinter(p);
    h = CreateDCW(NULL, nostra, NULL, NULL); DOCINFOW x = {sizeof x, L"annullata"}; StartDocW(h, &x); pagina(h, 1); r = AbortDoc(h); DeleteDC(h); esito("annullata", r > 0 && !esiste(wstring(doc) + L"\\annullata.pdf"), "%d", r); finito = 1; WaitForSingleObject(g, 3000);
    return 0;
}
static int con(wchar_t *vera) {
    auto e = elenco(5); auto c = [&](const wchar_t *n) { return std::count(e.begin(), e.end(), wstring(n)); }; esito("sparita", c(nostra) == 0 && c(vera) == 1, "%d in tutto, %ls", (int)e.size(), e.empty() ? L"-" : e[0].c_str());
    esito("predefinita-vera", predefinita() != nostra && predefinita() != L"(nessuna)", "%ls", predefinita().c_str());
    HANDLE h = NULL; BOOL a = OpenPrinterW(nostra, &h, NULL); esito("non-si-apre-piu", !a, "%lu", GetLastError()); if (h) ClosePrinter(h);
    auto d = impostazioni(vera); HDC ic = CreateICW(NULL, vera, NULL, NULL); esito("vera-si-misura", !d.empty() && ic && GetDeviceCaps(ic, HORZRES) > 1000, "%d", GetDeviceCaps(ic, HORZRES)); if (ic) DeleteDC(ic);
    int r = stampa({}, L"Prova vera", NULL, 1, false, NULL, vera); esito("vera-stampa", r > 0, "%d", r); return 0;
}
int main() {
    int c; wchar_t **v = CommandLineToArgvW(GetCommandLineW(), &c);
    if (!GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "wine_get_version")) { puts("Solo dentro Wine."); return 2; }
    if (c > 2 && !wcscmp(v[1], L"senza")) senza(v[2]); else if (c > 2 && !wcscmp(v[1], L"con")) con(v[2]); else esito("uso", false);
    printf("%d prove riuscite, %d no\n", bene, male); fflush(stdout); return male != 0;
}
