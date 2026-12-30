/* DirectX 9 di giugno 2010 e compilatore degli shader.
 *   directx.exe d3dx9         d3dx9_43: D3DXMatrixMultiply fa il conto giusto
 *   directx.exe d3dcompiler   d3dcompiler_47: D3DCompile compila uno shader e dà un DXBC
 * Prima: NO (si carica quella di Wine, o manca). Dopo: ok.
 */
#include "comune.h"

typedef float matrice[16];
typedef matrice *(WINAPI *moltiplica_t)(matrice *, const matrice *, const matrice *);

typedef struct blob blob;
struct blob_vt {
    HRESULT (WINAPI *QueryInterface)(blob *, REFIID, void **);
    ULONG (WINAPI *AddRef)(blob *);
    ULONG (WINAPI *Release)(blob *);
    void *(WINAPI *GetBufferPointer)(blob *);
    SIZE_T (WINAPI *GetBufferSize)(blob *);
};
struct blob { const struct blob_vt *vt; };
typedef HRESULT (WINAPI *compila_t)(const void *, SIZE_T, const char *, const void *, void *, const char *, const char *,
                                    UINT, UINT, blob **, blob **);

static void d3dx9(void)
{
    HMODULE m = carica("d3dx9_43.dll");
    moltiplica_t f;
    matrice a, b, c;
    int i, giusto = 1;
    if (!m) return;
    f = (moltiplica_t)(void *)GetProcAddress(m, "D3DXMatrixMultiply");
    if (!f) { esito(0, "D3DXMatrixMultiply manca"); return; }
    for (i = 0; i < 16; i++) { a[i] = (float)(i + 1); b[i] = (i % 5 == 0) ? 2.0f : 0.0f; }   /* b = 2 * identità */
    f(&c, (const matrice *)&a, (const matrice *)&b);
    for (i = 0; i < 16; i++) if (c[i] != 2.0f * a[i]) giusto = 0;
    esito(giusto, "D3DXMatrixMultiply fa il conto giusto");
}

static void d3dcompiler(void)
{
    static const char sorgente[] = "float4 main(float4 p : SV_Position) : SV_Target { return p * 0.5; }";
    HMODULE m = carica("d3dcompiler_47.dll");
    compila_t f;
    blob *codice = NULL, *errori_c = NULL;
    HRESULT hr;
    char riga[200];
    if (!m) return;
    f = (compila_t)(void *)GetProcAddress(m, "D3DCompile");
    if (!f) { esito(0, "D3DCompile manca"); return; }
    hr = f(sorgente, sizeof sorgente - 1, "prova", NULL, NULL, "main", "ps_4_0", 0, 0, &codice, &errori_c);
    snprintf(riga, sizeof riga, "D3DCompile risponde 0x%08lx", (unsigned long)hr);
    esito(SUCCEEDED(hr) && codice, riga);
    if (codice) {
        const char *p = codice->vt->GetBufferPointer(codice);
        esito(codice->vt->GetBufferSize(codice) > 32 && memcmp(p, "DXBC", 4) == 0, "lo shader compilato e' un DXBC");
        codice->vt->Release(codice);
    }
    if (errori_c) errori_c->vt->Release(errori_c);
}

int main(int argc, char **argv)
{
    const char *v = argc > 1 ? argv[1] : "d3dx9";
    if (!strcmp(v, "d3dx9")) d3dx9();
    else if (!strcmp(v, "d3dcompiler")) d3dcompiler();
    else esito(0, "scegli d3dx9 o d3dcompiler");
    return fine(v);
}
