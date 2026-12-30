/* I caratteri core di Microsoft: Arial e Times New Roman (o quelli chiesti sulla riga di comando, «Nome=file.ttf»).
 * Non basta che il nome ci sia: sul Mac Wine vede anche i caratteri di macOS (Arial e Times New Roman ci sono già,
 * versioni di Apple) e quelli liberi dell'app che si presentano come «Arial» (Liberation...). Il componente corefonts
 * mette i file di Microsoft in C:\windows\Fonts: si controlla proprio quel file.
 *   1. C:\windows\Fonts\arial.ttf c'è, è un TrueType e nella tabella «name» la famiglia (nameID 1) è «Arial»;
 *   2. Windows (Wine) lo accetta come carattere (AddFontResourceEx);
 *   3. solo per sapere: quale carattere sceglie Wine per quel nome (versione, e se è proprio quel file). Se macOS ne ha
 *      uno più nuovo con lo stesso nome Wine può preferire quello: non è un errore, il programma vede comunque «Arial».
 * Prima: NO (il file in Fonts non c'è). Dopo: ok.
 */
#include "comune.h"
#include <stdlib.h>
#include <wchar.h>

static unsigned u16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }
static unsigned long u32(const unsigned char *p) { return (unsigned long)u16(p) << 16 | u16(p + 2); }

/* un nome (piattaforma 3) dalla tabella «name» già letta */
static int nome_in(const unsigned char *t, unsigned long dim, unsigned id, wchar_t *nome, int n)
{
    unsigned i, conto, testi;
    if (dim < 6) return 0;
    conto = u16(t + 2); testi = u16(t + 4);
    for (i = 0; i < conto && 6 + i * 12 + 12 <= dim; i++) {
        const unsigned char *r = t + 6 + i * 12;
        unsigned lung = u16(r + 8), da = testi + u16(r + 10), k;
        if (u16(r) != 3 || u16(r + 6) != id || da + lung > dim || (int)(lung / 2) >= n) continue;
        for (k = 0; k < lung / 2; k++) nome[k] = (wchar_t)u16(t + da + 2 * k);
        nome[k] = 0;
        return 1;
    }
    return 0;
}

/* la tabella «name» di un file TrueType sul disco */
static unsigned char *tabella_nomi(unsigned char *f, unsigned long dim, unsigned long *lung)
{
    unsigned i, n;
    if (dim < 12) return NULL;
    n = u16(f + 4);
    for (i = 0; i < n && 12 + i * 16 + 16 <= dim; i++) {
        const unsigned char *r = f + 12 + i * 16;
        unsigned long da = u32(r + 8), l = u32(r + 12);
        if (memcmp(r, "name", 4) == 0 && da + l <= dim) { *lung = l; return f + da; }
    }
    return NULL;
}

static unsigned char *leggi_file(const wchar_t *percorso, unsigned long *dim)
{
    HANDLE h = CreateFileW(percorso, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD d, letti = 0;
    unsigned char *b;
    if (h == INVALID_HANDLE_VALUE) return NULL;
    d = GetFileSize(h, NULL);
    b = malloc(d ? d : 1);
    if (!b || !ReadFile(h, b, d, &letti, NULL) || letti != d) { free(b); CloseHandle(h); return NULL; }
    CloseHandle(h);
    *dim = d;
    return b;
}

static void carattere(const wchar_t *nome, const wchar_t *file)
{
    wchar_t percorso[MAX_PATH], famiglia[128] = L"", versione[128] = L"";
    unsigned char *f, *t;
    unsigned long dim = 0, lung = 0;
    char riga[900];
    int giusto = 0;

    GetWindowsDirectoryW(percorso, MAX_PATH);
    wcscat(percorso, L"\\Fonts\\");
    wcscat(percorso, file);
    f = leggi_file(percorso, &dim);
    if (!f) {
        snprintf(riga, sizeof riga, "%ls: il file di Microsoft %ls non c'e'", nome, percorso);
        esito(0, riga);
    } else {
        t = (dim > 4 && (u32(f) == 0x00010000UL || memcmp(f, "true", 4) == 0)) ? tabella_nomi(f, dim, &lung) : NULL;
        if (t) { nome_in(t, lung, 1, famiglia, 128); nome_in(t, lung, 5, versione, 128); }
        giusto = t && !wcscmp(famiglia, nome);
        snprintf(riga, sizeof riga, "%ls: %ls (%lu byte) e' un TrueType della famiglia '%ls', %ls", nome, percorso, dim, famiglia, versione);
        esito(giusto, riga);
    }
    if (giusto) {
        int n = AddFontResourceExW(percorso, FR_PRIVATE, 0);
        snprintf(riga, sizeof riga, "%ls: Wine lo accetta come carattere (%d)", nome, n);
        esito(n > 0, riga);
        if (n > 0) RemoveFontResourceExW(percorso, FR_PRIVATE, 0);
    }
    /* solo per sapere: il carattere che Wine sceglie per questo nome */
    {
        HDC dc = CreateCompatibleDC(NULL);
        LOGFONTW lf = {0};
        HFONT h, prima;
        DWORD tag = 'n' | 'a' << 8 | 'm' << 16 | (DWORD)'e' << 24, dn, tutto;
        wchar_t sf[128] = L"", sv[128] = L"";
        lf.lfCharSet = DEFAULT_CHARSET; lf.lfHeight = -24;
        wcsncpy(lf.lfFaceName, nome, LF_FACESIZE - 1);
        h = CreateFontIndirectW(&lf);
        prima = SelectObject(dc, h);
        dn = GetFontData(dc, tag, 0, NULL, 0);
        if (dn != GDI_ERROR && dn >= 6 && (t = malloc(dn)) != NULL) {
            if (GetFontData(dc, tag, 0, t, dn) == dn) { nome_in(t, dn, 1, sf, 128); nome_in(t, dn, 5, sv, 128); }
            free(t);
        }
        tutto = GetFontData(dc, 0, 0, NULL, 0);
        printf("   per '%ls' Wine sceglie '%ls', %ls, %lu byte: %s\n", nome, sf, sv, (unsigned long)tutto,
               f && tutto == dim ? "lo stesso file di Microsoft" : "un altro file (di macOS o dell'app)");
        SelectObject(dc, prima);
        DeleteObject(h);
        DeleteDC(dc);
    }
    free(f);
}

int wmain(int argc, wchar_t **argv)
{
    int i;
    if (argc < 2) { carattere(L"Arial", L"arial.ttf"); carattere(L"Times New Roman", L"times.ttf"); }
    for (i = 1; i < argc; i++) {
        wchar_t *uguale = wcschr(argv[i], L'=');
        if (!uguale) { printf("uso: caratteri [Nome=file.ttf]...\n"); return 2; }
        *uguale = 0;
        carattere(argv[i], uguale + 1);
    }
    return fine("caratteri");
}
