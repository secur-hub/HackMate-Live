// Quadri al secondo di Direct3D 11 in una finestra ferma: «cancella» ridisegna, «copia» presenta una tela già pronta.
//   velocita.exe NOME      righe HMLR NOME BIT PROVA quadri-al-secondo N
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <stdio.h>
#define BENE(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("HMLR ERRORE riga %d %08lx\n", __LINE__, (long)h_); return 1; } } while (0)
int main(int n, char **a) {
    WNDCLASSW c = {}; c.lpfnWndProc = DefWindowProcW; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"velocita"; RegisterClassW(&c);
    HWND w = CreateWindowExW(WS_EX_TOPMOST, L"velocita", L"", WS_POPUP | WS_VISIBLE, 60, 60, 640, 480, NULL, NULL, c.hInstance, NULL);
    ID3D11Device *d; ID3D11DeviceContext *k; IDXGIDevice *g; IDXGIAdapter *s; IDXGIFactory2 *f; IDXGISwapChain1 *x; ID3D11Texture2D *t, *b; ID3D11RenderTargetView *v;
    BENE(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, NULL, 0, D3D11_SDK_VERSION, &d, NULL, &k));
    BENE(d->QueryInterface(__uuidof(IDXGIDevice), (void **)&g)); BENE(g->GetAdapter(&s)); BENE(s->GetParent(__uuidof(IDXGIFactory2), (void **)&f));
    DXGI_SWAP_CHAIN_DESC1 z = {}; z.Width = 640; z.Height = 480; z.Format = DXGI_FORMAT_B8G8R8A8_UNORM; z.SampleDesc.Count = 1; z.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; z.BufferCount = 2; z.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
    BENE(f->CreateSwapChainForHwnd(d, w, &z, NULL, NULL, &x));
    D3D11_TEXTURE2D_DESC q = {640, 480, 1, 1, DXGI_FORMAT_B8G8R8A8_UNORM, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET, 0, 0};
    BENE(d->CreateTexture2D(&q, NULL, &t)); BENE(d->CreateRenderTargetView(t, NULL, &v)); float verde[4] = {0, 1, 0, 1}; k->ClearRenderTargetView(v, verde); v->Release();
    for (int p = 0; p < 2; p++) {
        int i = 0; DWORD t0 = 0;
        for (int j = -60; !t0 || GetTickCount() - t0 < 4000; j++) {      // i primi 60 non contano
            if (!j) t0 = GetTickCount();
            if (j >= 0) i++;
            BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b));
            if (p) k->CopySubresourceRegion(b, 0, 0, 0, 0, t, 0, NULL);
            else { float o[4] = {0, (i & 1) * 1.f, 1, 1}; BENE(d->CreateRenderTargetView(b, NULL, &v)); k->ClearRenderTargetView(v, o); v->Release(); }
            b->Release(); BENE(x->Present(0, 0));
            if (!(j & 15)) { MSG m; while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&m); }
        }
        printf("HMLR %s %d %s quadri-al-secondo %d\n", n > 1 ? a[1] : "-", (int)sizeof(void *) * 8, p ? "copia" : "cancella", i / 4); fflush(stdout);
    }
    fflush(stdout); TerminateProcess(GetCurrentProcess(), 0);
}
