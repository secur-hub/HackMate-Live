/* Che cosa rispondono DXGI e DirectX 12: serve a vedere se, con Vulkan che funziona, cambia la scelta dei giochi. LGPL-2.1 o successiva. */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <dxgi.h>
#include <d3d11.h>
int main(void)
{
    HRESULT (WINAPI *cf)(REFIID, void **) = (void *)GetProcAddress(LoadLibraryW(L"dxgi.dll"), "CreateDXGIFactory1"); IDXGIFactory1 *f = NULL; IDXGIAdapter *a; DXGI_ADAPTER_DESC d;
    HRESULT h = cf ? cf(&IID_IDXGIFactory1, (void **)&f) : E_FAIL; printf("DXGI %08lx", (unsigned long)h); for (int i = 0; f && IDXGIFactory1_EnumAdapters(f, i, &a) == S_OK; i++) { IDXGIAdapter_GetDesc(a, &d); printf(" | %ls %04x:%04x %u MB", d.Description, d.VendorId, d.DeviceId, (unsigned)(d.DedicatedVideoMemory >> 20)); } puts(""); fflush(stdout);
    HRESULT (WINAPI *c11)(void *, int, void *, UINT, const void *, UINT, UINT, void **, int *, void **) = (void *)GetProcAddress(LoadLibraryW(L"d3d11.dll"), "D3D11CreateDevice"); void *x = NULL; int l = 0;
    h = c11 ? c11(NULL, 1, NULL, 0, NULL, 0, 7, &x, &l, NULL) : E_FAIL; printf("DirectX 11 %08lx livello %x\n", (unsigned long)h, l); fflush(stdout);
    HRESULT (WINAPI *c12)(void *, int, REFIID, void **) = (void *)GetProcAddress(LoadLibraryW(L"d3d12.dll"), "D3D12CreateDevice");
    static const GUID dev12 = {0x189819f1, 0x1db6, 0x4b57, {0xbe, 0x54, 0x18, 0x21, 0x33, 0x9b, 0x85, 0xf7}}; x = NULL;
    h = c12 ? c12(NULL, 0xb000, &dev12, &x) : E_FAIL; printf("DirectX 12 %08lx %s\n", (unsigned long)h, c12 ? x ? "si crea" : "non si crea" : "manca la libreria"); return 0;
}
