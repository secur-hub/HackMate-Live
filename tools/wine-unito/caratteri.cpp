// Prova dei caratteri sostituiti, con GDI e con DirectWrite.
//   caratteri.exe                  Calibri largo come Carlito, e così gli altri; i nomi si trovano
//   caratteri.exe privato FILE     FILE è un finto «Calibri» (Caladea con il nome cambiato): caricato dal programma per sé, vince su Carlito
//   caratteri.exe installato       lo stesso finto «Calibri», installato in C:\windows\Fonts: vince in GDI e in DirectWrite
#include <windows.h>
#include <dwrite.h>
#include <stdio.h>
#include <math.h>
static const WCHAR T[] = L"Perch\u00e9 quel vituperabile xenofobo zelante assaggia il whisky? 0123456789 \u20ac AVWATo";
static int male; static HDC dc; static IDWriteFactory *fab; static IDWriteFontCollection *col;
static void dice(bool ok, const char *c) { if (!ok) male++; printf("  %s %s\n", ok ? "ok" : "NO", c); }
static int CALLBACK conta(const LOGFONTW *, const TEXTMETRICW *, DWORD, LPARAM p) { ++*(int *)p; return 1; }
static int trovati(const WCHAR *n) { LOGFONTW l = {}; l.lfCharSet = DEFAULT_CHARSET; lstrcpynW(l.lfFaceName, n, 32); int k = 0; EnumFontFamiliesExW(dc, &l, conta, (LPARAM)&k, 0); return k; }
static int gdi(const WCHAR *n, int peso, int cors, int alto = 2048) {
    HFONT f = CreateFontW(-alto, 0, 0, 0, peso, cors, 0, 0, DEFAULT_CHARSET, OUT_TT_ONLY_PRECIS, 0, ANTIALIASED_QUALITY, 0, n), v = (HFONT)SelectObject(dc, f); SIZE s = {};
    GetTextExtentPoint32W(dc, T, lstrlenW(T), &s); SelectObject(dc, v); DeleteObject(f); return s.cx;
}
static double dw(const WCHAR *n, int peso, int cors, WCHAR *file) { // larghezza a 2048 punti, -1 se il nome non c'è
    UINT32 i; BOOL c = FALSE; *file = 0; if (FAILED(col->FindFamilyName(n, &i, &c)) || !c) return -1;
    IDWriteFontFamily *fa; IDWriteFont *fo; IDWriteFontFace *ff; DWRITE_FONT_METRICS m;
    if (FAILED(col->GetFontFamily(i, &fa)) || FAILED(fa->GetFirstMatchingFont((DWRITE_FONT_WEIGHT)peso, DWRITE_FONT_STRETCH_NORMAL, cors ? DWRITE_FONT_STYLE_ITALIC : DWRITE_FONT_STYLE_NORMAL, &fo)) || FAILED(fo->CreateFontFace(&ff))) return -2;
    UINT32 u[256], k = lstrlenW(T); UINT16 g[256]; DWRITE_GLYPH_METRICS q[256]; for (UINT32 x = 0; x < k; x++) u[x] = T[x];
    if (FAILED(ff->GetGlyphIndices(u, k, g)) || FAILED(ff->GetDesignGlyphMetrics(g, k, q, FALSE))) return -3;
    ff->GetMetrics(&m); double s = 0; for (UINT32 x = 0; x < k; x++) s += q[x].advanceWidth;
    IDWriteFontFile *fi; UINT32 uno = 1; const void *key; UINT32 kn; IDWriteFontFileLoader *lo; IDWriteLocalFontFileLoader *ll;
    if (SUCCEEDED(ff->GetFiles(&uno, &fi)) && SUCCEEDED(fi->GetReferenceKey(&key, &kn)) && SUCCEEDED(fi->GetLoader(&lo)) && SUCCEEDED(lo->QueryInterface(__uuidof(IDWriteLocalFontFileLoader), (void **)&ll))) {
        WCHAR p[1024]; if (SUCCEEDED(ll->GetFilePathFromKey(key, kn, p, 1024))) { WCHAR *b = p; for (WCHAR *x = p; *x; x++) if (*x == '\\' || *x == '/') b = x + 1; lstrcpynW(file, b, 64); }
    }
    return s * 2048 / m.designUnitsPerEm;
}
int wmain(int argc, WCHAR **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); dc = CreateCompatibleDC(NULL); char c[400]; WCHAR f[64], f2[64];
    if (FAILED(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), (IUnknown **)&fab)) || FAILED(fab->GetSystemFontCollection(&col, FALSE))) { puts("NO DirectWrite"); return 1; }
    printf("%d bit, %ls\n", (int)sizeof(void *) * 8, argc > 1 ? argv[1] : L"sostituti");
    if (argc > 1) {
        bool pr = !lstrcmpW(argv[1], L"privato");
        if (pr) {
            int a = gdi(L"Calibri", 400, 0, 1000), b = gdi(L"Carlito", 400, 0, 1000); snprintf(c, sizeof(c), "prima: Calibri %d, Carlito %d", a, b); dice(a == b, c);
            int n = AddFontResourceExW(argv[2], FR_PRIVATE, 0); snprintf(c, sizeof(c), "caratteri caricati: %d", n); dice(n > 0, c);
        }
        int a = gdi(L"Calibri", 400, 0), b = gdi(L"Caladea", 400, 0), d = gdi(L"Carlito", 400, 0);
        snprintf(c, sizeof(c), "GDI: Calibri vero %d, il suo disegno %d, il sostituto %d", a, b, d); dice(a == b && a != d, c);
        if (pr) { BOOL r = RemoveFontResourceExW(argv[2], FR_PRIVATE, 0); a = gdi(L"Calibri", 400, 0, 1500); d = gdi(L"Carlito", 400, 0, 1500); snprintf(c, sizeof(c), "tolto (%d): Calibri %d, Carlito %d", r, a, d); dice(r && a == d, c); }
        else { double x = dw(L"Calibri", 400, 0, f), y = dw(L"Caladea", 400, 0, f2); snprintf(c, sizeof(c), "DirectWrite: Calibri vero %.0f (%ls), il suo disegno %.0f", x, f, y); dice(x > 0 && fabs(x - y) < 1, c); }
        return male != 0;
    }
    int manca = gdi(L"Un nome che non esiste", 400, 0); printf("  larghezza con un carattere che non c'è: %d\n", manca);
    static const struct { const WCHAR *n, *s; bool dw; } P[] = { {L"Calibri", L"Carlito", true}, {L"Cambria", L"Caladea", true}, {L"Segoe UI", L"Selawik", true}, {L"Aptos", L"Open Sans", true}, {L"Aptos Narrow", L"Carlito", true},
        {L"Aptos Display", L"Open Sans", true}, {L"Calibri Light", L"Carlito", true}, {L"Consolas", L"Inconsolata", true}, {L"Segoe UI Semibold", L"Selawik Semibold", false}, {L"Segoe UI Light", L"Selawik Light", false}, {L"Segoe UI Semilight", L"Selawik Semilight", false} };
    for (auto &p : P) {
        int n = trovati(p.n), m = trovati(p.s); snprintf(c, sizeof(c), "%ls al posto di %ls: GDI ne elenca %d e %d", p.s, p.n, m, n); dice(n > 0 && m > 0, c);
        for (int k = 0; k < 4; k++) {
            int w = k & 1 ? 700 : 400, i = k >> 1, a = gdi(p.n, w, i), b = gdi(p.s, w, i); double x = dw(p.n, w, i, f), y = dw(p.s, w, i, f2);
            bool ok = a == b && a > 0 && (k || a != manca); if (p.dw) ok = ok && x > 0 && fabs(x - y) < 0.01 && !lstrcmpW(f, f2) && (k || fabs(a - x) < x / 200);
            snprintf(c, sizeof(c), "%ls peso %d%s: GDI %d e %d, DirectWrite %.0f e %.0f (%ls)", p.n, w, i ? " corsivo" : "", a, b, x, y, f); dice(ok, c);
        }
    }
    printf("%s: %d errori\n", male ? "NO" : "ok", male); return male != 0;
}
