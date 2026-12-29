/* XAudio2 2.7 (DirectX di giugno 2010): l'oggetto COM si crea, si inizializza e viene dalla DLL vera.
 * Prima: NO (classe non registrata, o è quella di Wine). Dopo: ok.
 * L'interfaccia è scritta a mano: le intestazioni di mingw sono quelle di XAudio2 2.8/2.9, diverse.
 */
#include "comune.h"
#include <objbase.h>

static const GUID classe_27 = {0x5a508685, 0xa254, 0x4fba, {0x9b, 0x82, 0x9a, 0x24, 0xb0, 0x03, 0x06, 0xaf}};
static const GUID interfaccia_27 = {0x8bcf1f58, 0x9fe7, 0x4583, {0x8a, 0xc6, 0xe2, 0xad, 0xc4, 0x65, 0xc8, 0xbb}};

typedef struct xa xa;
struct xa_vt {
    HRESULT (WINAPI *QueryInterface)(xa *, REFIID, void **);
    ULONG (WINAPI *AddRef)(xa *);
    ULONG (WINAPI *Release)(xa *);
    HRESULT (WINAPI *GetDeviceCount)(xa *, UINT32 *);
    HRESULT (WINAPI *GetDeviceDetails)(xa *, UINT32, void *);
    HRESULT (WINAPI *Initialize)(xa *, UINT32, UINT32);
};
struct xa { const struct xa_vt *vt; };

int main(void)
{
    xa *x = NULL;
    HRESULT hr;
    UINT32 n = 0;
    char riga[200];
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    hr = CoCreateInstance(&classe_27, NULL, CLSCTX_INPROC_SERVER, &interfaccia_27, (void **)&x);
    snprintf(riga, sizeof riga, "CoCreateInstance di XAudio2 2.7 risponde 0x%08lx", (unsigned long)hr);
    esito(SUCCEEDED(hr) && x, riga);
    if (x) {
        gia_vera("xaudio2_7.dll");
        hr = x->vt->GetDeviceCount(x, &n);
        printf("   dispositivi audio visti: %u (0x%08lx)\n", n, (unsigned long)hr);
        hr = x->vt->Initialize(x, 0, 0xffffffffu);   /* XAUDIO2_DEFAULT_PROCESSOR */
        snprintf(riga, sizeof riga, "Initialize risponde 0x%08lx", (unsigned long)hr);
        esito(SUCCEEDED(hr), riga);
        x->vt->Release(x);
    }
    CoUninitialize();
    return fine("xaudio2_7");
}
