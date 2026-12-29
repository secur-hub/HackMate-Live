// Una finestra Direct2D spostata e ridimensionata molte volte, come fa la prova su Excel, senza Office. Dopo ogni giro il programma si ferma
// e aspetta il via, così da fuori si misura quanto ha lavorato il compilatore OpenGL di Apple per quel solo giro.
//   ridisegna.exe MODO GIRI CARTELLA      CARTELLA: percorso Unix visto da Wine (Z:\...), dove compare il file via-N quando si può andare avanti
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d2d1_1.h>
#include <d2d1effects.h>
#include <dwrite.h>
#include <wincodec.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define BENE(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("ERRORE riga %d: %s = %08lx\n", __LINE__, #x, (long)h_); fflush(stdout); TerminateProcess(GetCurrentProcess(), 4); } } while (0)
template <class T> static void via(T *&p) { if (p) { p->Release(); p = NULL; } }
static LARGE_INTEGER freq; static double ora() { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart * 1000.0 / freq.QuadPart; }
static ID2D1Factory1 *F; static IDWriteFactory *W; static IDWriteTextFormat *TF; static ID3D11Device *D; static ID3D11DeviceContext *C; static IDXGIDevice *G; static ID2D1Device *DD; static ID2D1DeviceContext *X; static IDXGISwapChain1 *S; static HWND H;
static LRESULT CALLBACK procedura(HWND w, UINT m, WPARAM p, LPARAM l) { if (m == WM_ERASEBKGND) return 1; if (m == WM_PAINT) { ValidateRect(w, NULL); return 0; } return DefWindowProcW(w, m, p, l); }
static void smaltisci() { MSG m; while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); } }
static HWND finestra(int w, int h) {
    static bool fatto; if (!fatto) { fatto = true; WNDCLASSW c; memset(&c, 0, sizeof(c)); c.lpfnWndProc = procedura; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"ridisegna"; RegisterClassW(&c); }
    return CreateWindowExW(0, L"ridisegna", L"ridisegna", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 40, 60, w, h, NULL, NULL, GetModuleHandleW(NULL), NULL);
}
static void dispositivo() {
    D3D_FEATURE_LEVEL l; BENE(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, NULL, 0, D3D11_SDK_VERSION, &D, &l, &C));
    BENE(D->QueryInterface(__uuidof(IDXGIDevice), (void **)&G)); BENE(F->CreateDevice(G, &DD));
}
static void catena() {
    IDXGIAdapter *a; IDXGIFactory2 *f; G->GetAdapter(&a); BENE(a->GetParent(__uuidof(IDXGIFactory2), (void **)&f)); DXGI_SWAP_CHAIN_DESC1 d; memset(&d, 0, sizeof(d));
    d.Format = DXGI_FORMAT_B8G8R8A8_UNORM; d.SampleDesc.Count = 1; d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount = 2; d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL; BENE(f->CreateSwapChainForHwnd(D, H, &d, NULL, NULL, &S)); f->Release(); a->Release();
}
static void aggancia() {
    IDXGISurface *s; ID2D1Bitmap1 *b; BENE(S->GetBuffer(0, __uuidof(IDXGISurface), (void **)&s)); D2D1_BITMAP_PROPERTIES1 p = {{DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_IGNORE}, 96, 96, D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW, NULL};
    BENE(X->CreateBitmapFromDxgiSurface(s, &p, &b)); X->SetTarget(b); b->Release(); s->Release();
}
/* la stessa scena per tutti: tinta unita, due sfumature, immagine, linee, curve, testo, un livello */
static const char *solo; static float L; static void scena(ID2D1RenderTarget *t, int i) {      // L: larghezza, perché GetSize fra compilatori diversi non è affidabile
    float w = L; D2D1_COLOR_F bianco = {1, 1, 1, 1}, verde = {0.1f, 0.4f, 0.2f + (i % 5) * 0.1f, 1}; t->Clear(&bianco); ID2D1SolidColorBrush *n; BENE(t->CreateSolidColorBrush(&verde, NULL, &n));
    D2D1_RECT_F r = {0, 0, w, 40};
    if (solo) {      // dodici volte una cosa sola: quale fa lavorare il compilatore a ogni disegno?
        static UINT32 px[64 * 64]; for (int k = 0; k < 4096; k++) px[k] = 0xff000000 | k * 4099; ID2D1Bitmap *m = NULL; D2D1_BITMAP_PROPERTIES bp = {{DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED}, 96, 96}; D2D1_SIZE_U lato = {64, 64};
        for (int k = 0; k < 12; k++) {
            r = {20.f + k * 5, 20.f + k * 20, 200.f + k * 5, 36.f + k * 20}; D2D1_POINT_2F a = {0, 60.f + k * 20}, b = {w, 60.f + k * 20}; D2D1_ELLIPSE e = {{100.f + k * 9, 180}, 60, 60};
            if (!strcmp(solo, "rettangolo")) t->FillRectangle(&r, n); if (!strcmp(solo, "linea")) t->DrawLine(a, b, n, 1, NULL); if (!strcmp(solo, "ellisse")) t->FillEllipse(&e, n); if (!strcmp(solo, "testo")) t->DrawText(L"Foglio", 6, TF, &r, n, D2D1_DRAW_TEXT_OPTIONS_NONE, DWRITE_MEASURING_MODE_NATURAL);
            if (!strcmp(solo, "immagine") && !m) BENE(t->CreateBitmap(lato, px, 256, &bp, &m)); if (!strcmp(solo, "immagini")) { via(m); BENE(t->CreateBitmap(lato, px, 256, &bp, &m)); } if (m) t->DrawBitmap(m, &r, 1, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, NULL);
            if (!strcmp(solo, "alterna")) { if (!m) BENE(t->CreateBitmap(lato, px, 256, &bp, &m)); t->FillRectangle(&r, n); }
        }
        via(m); n->Release(); return;
    }
    t->FillRectangle(&r, n); for (int k = 0; k < 12; k++) { D2D1_POINT_2F a = {0, 60.f + k * 20}, b = {w, 60.f + k * 20}; t->DrawLine(a, b, n, 1, NULL); }
    D2D1_GRADIENT_STOP g[2] = {{0, {1, 0, 0, 1}}, {1, {0, 0, 1, 1}}}; ID2D1GradientStopCollection *c; BENE(t->CreateGradientStopCollection(g, 2, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP, &c));
    ID2D1LinearGradientBrush *l; D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES lp = {{20, 0}, {w - 20, 0}}; BENE(t->CreateLinearGradientBrush(&lp, NULL, c, &l)); r = {20, 60, w - 20, 100}; t->FillRectangle(&r, l);
    ID2D1RadialGradientBrush *q; D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES rp = {{100, 180}, {0, 0}, 60, 60}; BENE(t->CreateRadialGradientBrush(&rp, NULL, c, &q)); D2D1_ELLIPSE e = {{100, 180}, 60, 60}; t->FillEllipse(&e, q); t->DrawEllipse(&e, n, 2, NULL);
    static UINT32 punti[64 * 64]; for (int k = 0; k < 4096; k++) punti[k] = 0xff000000 | k * 4099; ID2D1Bitmap *m; D2D1_BITMAP_PROPERTIES bp = {{DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED}, 96, 96}; D2D1_SIZE_U lato = {64, 64}; BENE(t->CreateBitmap(lato, punti, 256, &bp, &m)); r = {200, 120, 328, 248}; t->DrawBitmap(m, &r, 1, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, NULL);
    r = {20, 260, w - 20, 320}; t->PushAxisAlignedClip(&r, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE); WCHAR s[80]; int nn = swprintf(s, 80, L"Foglio di prova, giro %d, larghezza %d", i, (int)w); t->DrawText(s, nn, TF, &r, n, D2D1_DRAW_TEXT_OPTIONS_NONE, DWRITE_MEASURING_MODE_NATURAL); t->PopAxisAlignedClip();
    m->Release(); q->Release(); l->Release(); c->Release(); n->Release();
}
/* un'immagine che passa da due effetti: qui lavora la parte aggiunta dalle patch 15 e da 51 a 54 */
static void effetti() {
    static UINT32 punti[64 * 64]; for (int k = 0; k < 4096; k++) punti[k] = 0xff000000 | k * 4099; ID2D1Bitmap1 *m; D2D1_BITMAP_PROPERTIES1 bp = {{DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED}, 96, 96, D2D1_BITMAP_OPTIONS_NONE, NULL}; D2D1_SIZE_U lato = {64, 64}; BENE(X->CreateBitmap(lato, punti, 256, &bp, &m));
    static const GUID blur = {0x1feb6d69, 0x2fe6, 0x4ac9, {0x8c, 0x58, 0x1d, 0x7f, 0x93, 0xe7, 0xa6, 0xa5}}, tile = {0xb0784138, 0x3b76, 0x4bc5, {0xb1, 0x3b, 0x0f, 0xa2, 0xad, 0x02, 0x65, 0x9f}};
    ID2D1Effect *b, *t; if (SUCCEEDED(X->CreateEffect(blur, &b))) { b->SetInput(0, m); D2D1_POINT_2F o = {340, 120}; ID2D1Image *u; b->GetOutput(&u); X->DrawImage(u, &o, NULL, D2D1_INTERPOLATION_MODE_LINEAR, D2D1_COMPOSITE_MODE_SOURCE_OVER); u->Release(); b->Release(); }
    if (SUCCEEDED(X->CreateEffect(tile, &t))) { t->SetInput(0, m); D2D1_POINT_2F o = {0, 340}; D2D1_RECT_F r = {0, 0, 300, 60}; ID2D1Image *u; t->GetOutput(&u); X->DrawImage(u, &o, &r, D2D1_INTERPOLATION_MODE_LINEAR, D2D1_COMPOSITE_MODE_SOURCE_OVER); u->Release(); t->Release(); }
    m->Release();
}
static void fine_disegno() {     // rilegge un punto: così il disegno è finito davvero quando si ferma il cronometro
    if (!S) return; ID3D11Texture2D *b, *x; BENE(S->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b)); D3D11_TEXTURE2D_DESC d; b->GetDesc(&d); d.Width = d.Height = 1; d.Usage = D3D11_USAGE_STAGING; d.BindFlags = d.MiscFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    BENE(D->CreateTexture2D(&d, NULL, &x)); D3D11_BOX q = {5, 5, 0, 6, 6, 1}; C->CopySubresourceRegion(x, 0, 0, 0, 0, b, 0, &q); D3D11_MAPPED_SUBRESOURCE m; BENE(C->Map(x, 0, D3D11_MAP_READ, 0, &m)); C->Unmap(x, 0); x->Release(); b->Release();
}
/* come fa Excel: a ogni giro qualche immagine WIC con un disegnatore tutto suo, buttato appena finito */
static void immagini_wic(int g) {
    static const GUID fabbrica = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}}, pbgra = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x0f}}; static IWICImagingFactory *w;
    if (!w) BENE(CoCreateInstance(fabbrica, NULL, CLSCTX_INPROC_SERVER, __uuidof(IWICImagingFactory), (void **)&w)); L = 300; D2D1_RENDER_TARGET_PROPERTIES p = {D2D1_RENDER_TARGET_TYPE_DEFAULT, {DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED}, 96, 96, D2D1_RENDER_TARGET_USAGE_NONE, D2D1_FEATURE_LEVEL_DEFAULT};
    for (int i = 0; i < 6; i++) { IWICBitmap *b; ID2D1RenderTarget *t; BENE(w->CreateBitmap(300, 200, pbgra, WICBitmapCacheOnDemand, &b)); BENE(F->CreateWicBitmapRenderTarget(b, &p, &t)); t->BeginDraw(); scena(t, g); BENE(t->EndDraw(NULL, NULL)); t->Release(); b->Release(); }
}
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); setvbuf(stderr, NULL, _IONBF, 0); QueryPerformanceFrequency(&freq); if (argc < 4) return 9; const char *modo = argv[1]; int giri = atoi(argv[2]); if (!strncmp(modo, "solo-", 5)) solo = modo + 5;
#define E(n) (!strcmp(modo, n))
    BENE(CoInitializeEx(NULL, COINIT_APARTMENTTHREADED)); BENE(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), NULL, (void **)&F)); BENE(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), (IUnknown **)&W));
    BENE(W->CreateTextFormat(L"Tahoma", NULL, DWRITE_FONT_WEIGHT_NORMAL, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 18, L"it-it", &TF)); H = finestra(700, 500); smaltisci();
    ID2D1HwndRenderTarget *hw = NULL; bool hwnd = E("hwnd") || E("hwnd-nuovo"); D2D1_RENDER_TARGET_PROPERTIES rp = {D2D1_RENDER_TARGET_TYPE_DEFAULT, {DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_IGNORE}, 96, 96, D2D1_RENDER_TARGET_USAGE_NONE, D2D1_FEATURE_LEVEL_DEFAULT};
    for (int g = 0; g < giri; g++) {
        fprintf(stderr, "GIRO %d\n", g); double a = ora(); int w = 700 + g % 7 * 37, h = 500 + g % 5 * 23; if (E("fermo") || solo) { w = 700; h = 500; }
        SetWindowPos(H, NULL, 40 + g % 6 * 25, 60 + g % 4 * 15, w, h, SWP_NOZORDER | SWP_NOACTIVATE); smaltisci(); RECT r; GetClientRect(H, &r); D2D1_SIZE_U z = {(UINT32)r.right, (UINT32)r.bottom}; L = (float)r.right;
        if (E("wic")) immagini_wic(g); else if (hwnd) {
            if (hw && E("hwnd-nuovo")) via(hw); if (hw) BENE(hw->Resize(&z)); else { D2D1_HWND_RENDER_TARGET_PROPERTIES hp = {H, z, D2D1_PRESENT_OPTIONS_IMMEDIATELY}; BENE(F->CreateHwndRenderTarget(&rp, &hp, &hw)); }
            for (int i = 0; i < 3; i++) { hw->BeginDraw(); scena(hw, g); BENE(hw->EndDraw(NULL, NULL)); }
        } else {
            if (E("dispositivo") && D) { via(X); via(S); C->ClearState(); C->Flush(); via(DD); via(G); via(C); via(D); }
            if (E("finestra") && S) { X->SetTarget(NULL); via(S); C->ClearState(); C->Flush(); DestroyWindow(H); H = finestra(w, h); smaltisci(); }
            if (!D) dispositivo();
            if (!S) catena(); else { if (X) X->SetTarget(NULL); C->ClearState(); BENE(S->ResizeBuffers(0, 0, 0, DXGI_FORMAT_UNKNOWN, 0)); }
            if (E("dxgi")) {      // il modo di Direct2D 1.0: un disegnatore nuovo per ogni superficie, senza un ID2D1Device che resti
                via(DD); IDXGISurface *s; ID2D1RenderTarget *t; BENE(S->GetBuffer(0, __uuidof(IDXGISurface), (void **)&s)); BENE(F->CreateDxgiSurfaceRenderTarget(s, &rp, &t)); for (int i = 0; i < 3; i++) { t->BeginDraw(); scena(t, g); BENE(t->EndDraw(NULL, NULL)); BENE(S->Present(0, 0)); } t->Release(); s->Release();
            } else {
                if (E("contesto")) via(X); if (!X) BENE(DD->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &X)); aggancia();
                for (int i = 0; i < 3; i++) {
                    ID2D1BitmapRenderTarget *c = NULL; if (E("compatibile")) { BENE(X->CreateCompatibleRenderTarget(NULL, NULL, NULL, D2D1_COMPATIBLE_RENDER_TARGET_OPTIONS_NONE, &c)); c->BeginDraw(); scena(c, g); BENE(c->EndDraw(NULL, NULL)); }
                    X->BeginDraw(); if (c) { ID2D1Bitmap *m; BENE(c->GetBitmap(&m)); ((ID2D1RenderTarget *)X)->DrawBitmap(m, NULL, 1, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, NULL); m->Release(); } else scena(X, g); if (E("effetti")) effetti(); BENE(X->EndDraw(NULL, NULL)); via(c); BENE(S->Present(0, 0));
                }
            }
            fine_disegno();
        }
        printf("GIRO %d %.0f\n", g, ora() - a); char v[MAX_PATH]; snprintf(v, sizeof(v), "%s\\via-%d", argv[3], g); for (double i = ora(); GetFileAttributesA(v) == INVALID_FILE_ATTRIBUTES && ora() - i < 90000;) { smaltisci(); Sleep(50); }
    }
    fprintf(stderr, "GIRO fine\n"); printf("FINE\n"); fflush(stdout); TerminateProcess(GetCurrentProcess(), 0); return 0;
}
