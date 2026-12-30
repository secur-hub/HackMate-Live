/* MSXML 6: DOMDocument60 con CoCreateInstance, legge un XML e dà il testo giusto, dalla msxml6.dll vera.
 * Prima: NO (si crea con la msxml6 di Wine). Dopo: ok.
 */
#define COBJMACROS
#include "comune.h"
#include <objbase.h>
#include <msxml2.h>

static const GUID documento_60 = {0x88d96a05, 0xf192, 0x11d4, {0xa6, 0x5f, 0x00, 0x40, 0x96, 0x32, 0x51, 0xe5}};
static const GUID documento_i = {0x2933bf81, 0x7b36, 0x11d2, {0xb2, 0x0e, 0x00, 0xc0, 0x4f, 0x98, 0x3e, 0x60}};

int main(void)
{
    IXMLDOMDocument *d = NULL;
    HRESULT hr;
    VARIANT_BOOL letto = VARIANT_FALSE;
    BSTR x, t = NULL;
    char riga[200];
    CoInitialize(NULL);
    hr = CoCreateInstance(&documento_60, NULL, CLSCTX_INPROC_SERVER, &documento_i, (void **)&d);
    snprintf(riga, sizeof riga, "CoCreateInstance di DOMDocument60 risponde 0x%08lx", (unsigned long)hr);
    esito(SUCCEEDED(hr) && d, riga);
    if (d) {
        gia_vera("msxml6.dll");
        x = SysAllocString(L"<prova><numero>42</numero></prova>");
        hr = IXMLDOMDocument_loadXML(d, x, &letto);
        esito(SUCCEEDED(hr) && letto == VARIANT_TRUE, "loadXML legge il documento");
        hr = IXMLDOMDocument_get_text(d, &t);
        esito(SUCCEEDED(hr) && t && !wcscmp(t, L"42"), "il testo del documento e' 42");
        SysFreeString(x); SysFreeString(t);
        IXMLDOMDocument_Release(d);
    }
    CoUninitialize();
    return fine("msxml6");
}
