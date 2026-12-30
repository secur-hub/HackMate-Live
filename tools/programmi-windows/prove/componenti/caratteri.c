/* I caratteri di Windows: Arial e Times New Roman (o quelli chiesti sulla riga di comando).
 * Non basta il nome: Wine e l'app hanno caratteri liberi che si presentano come «Arial» (Liberation...).
 * Si legge la tabella «name» del carattere davvero scelto e il nome della famiglia (nameID 1) deve essere quello.
 * Prima: NO (il nome porta a un carattere libero, o non c'è). Dopo: ok.
 */
#include "comune.h"
#include <stdlib.h>
#include <wchar.h>

static int trovato;

static int CALLBACK conta(const LOGFONTW *lf, const TEXTMETRICW *tm, DWORD tipo, LPARAM nome)
{
    (void)tm; (void)tipo;
    if (!wcscmp(lf->lfFaceName, (const wchar_t *)nome)) trovato = 1;
    return 1;
}

static unsigned u16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }

/* nome della famiglia (piattaforma 3, nameID 1) dalla tabella «name» */
static int famiglia(HDC dc, wchar_t *nome, int n)
{
    DWORD tag = 'n' | 'a' << 8 | 'm' << 16 | (DWORD)'e' << 24, dim = GetFontData(dc, tag, 0, NULL, 0);
    unsigned char *t;
    unsigned i, conto, testi;
    int ok = 0;
    if (dim == GDI_ERROR || dim < 6) return 0;
    t = malloc(dim);
    if (!t || GetFontData(dc, tag, 0, t, dim) != dim) { free(t); return 0; }
    conto = u16(t + 2); testi = u16(t + 4);
    for (i = 0; i < conto && 6 + i * 12 + 12 <= dim; i++) {
        const unsigned char *r = t + 6 + i * 12;
        unsigned lung = u16(r + 8), da = testi + u16(r + 10), k;
        if (u16(r) != 3 || u16(r + 6) != 1 || da + lung > dim || (int)(lung / 2) >= n) continue;
        for (k = 0; k < lung / 2; k++) nome[k] = (wchar_t)u16(t + da + 2 * k);
        nome[k] = 0; ok = 1;
        break;
    }
    free(t);
    return ok;
}

static void carattere(const wchar_t *nome)
{
    HDC dc = CreateCompatibleDC(NULL);
    LOGFONTW lf = {0};
    HFONT f, prima;
    wchar_t vero[128] = L"", faccia[LF_FACESIZE] = L"";
    char riga[400];
    lf.lfCharSet = DEFAULT_CHARSET;
    wcsncpy(lf.lfFaceName, nome, LF_FACESIZE - 1);
    trovato = 0;
    EnumFontFamiliesExW(dc, &lf, conta, (LPARAM)nome, 0);
    snprintf(riga, sizeof riga, "%ls: %s fra le famiglie", nome, trovato ? "c'e'" : "non c'e'");
    esito(trovato, riga);
    lf.lfHeight = -24;
    f = CreateFontIndirectW(&lf);
    prima = SelectObject(dc, f);
    GetTextFaceW(dc, LF_FACESIZE, faccia);
    famiglia(dc, vero, 128);
    snprintf(riga, sizeof riga, "%ls: il carattere scelto e' '%ls', dentro il file si chiama '%ls'", nome, faccia, vero);
    esito(!wcscmp(vero, nome), riga);
    SelectObject(dc, prima);
    DeleteObject(f);
    DeleteDC(dc);
}

int wmain(int argc, wchar_t **argv)
{
    int i;
    if (argc < 2) { carattere(L"Arial"); carattere(L"Times New Roman"); }
    for (i = 1; i < argc; i++) carattere(argv[i]);
    return fine("caratteri");
}
