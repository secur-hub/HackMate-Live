// Gruppi di forme con curve uguali, senza Office: quanto ci mette CreateGeometryGroup e quanta superficie si riempie davvero.
#include <windows.h>
#include <d2d1.h>
#include <wincodec.h>
#include <cstdio>
#include <cstdlib>
static double ora() { LARGE_INTEGER a, f; QueryPerformanceCounter(&a); QueryPerformanceFrequency(&f); return double(a.QuadPart) / f.QuadPart; }
int main(int c, char **v)
{
    struct { const char *nome; D2D1_ROUNDED_RECT a, b; double area; } p[] = {
        { "bordo di 1", {{2,2,202,32},4,4}, {{3,3,201,31},3,3}, 449.7 }, { "angoli in comune", {{2,2,202,32},4,4}, {{2,2,202,62},4,4}, 6000 },
        { "due uguali", {{2,2,202,32},4,4}, {{2,2,202,32},4,4}, 0 } };
    int solo = c > 1 ? atoi(v[1]) : -1; ID2D1Factory *f; IWICImagingFactory *w; CoInitialize(NULL);
    if (FAILED(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory), NULL, (void **)&f))) return 1;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, IID_IWICImagingFactory, (void **)&w))) return 2;
    for (int i = 0; i < 3; i++) {
        if (solo >= 0 && solo != i) continue;
        ID2D1RoundedRectangleGeometry *a, *b; f->CreateRoundedRectangleGeometry(&p[i].a, &a); f->CreateRoundedRectangleGeometry(&p[i].b, &b);
        ID2D1Geometry *g[2] = { a, b }; ID2D1GeometryGroup *gruppo = NULL; printf("CURVE %s: ", p[i].nome); fflush(stdout);
        double t = ora(); HRESULT hr = f->CreateGeometryGroup(D2D1_FILL_MODE_ALTERNATE, g, 2, &gruppo); t = ora() - t; double somma = -1;
        IWICBitmap *m = NULL; ID2D1RenderTarget *r = NULL; ID2D1SolidColorBrush *s = NULL;
        D2D1_RENDER_TARGET_PROPERTIES q = { D2D1_RENDER_TARGET_TYPE_DEFAULT, { DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED }, 96, 96, D2D1_RENDER_TARGET_USAGE_NONE, D2D1_FEATURE_LEVEL_DEFAULT };
        w->CreateBitmap(208, 68, GUID_WICPixelFormat32bppPBGRA, WICBitmapCacheOnDemand, &m);
        if (gruppo && m && SUCCEEDED(f->CreateWicBitmapRenderTarget(m, &q, &r))) {
            D2D1_COLOR_F nero = { 0, 0, 0, 0 }, bianco = { 1, 1, 1, 1 }; r->CreateSolidColorBrush(&bianco, NULL, &s);
            r->BeginDraw(); r->Clear(&nero); r->FillGeometry(gruppo, s, NULL); HRESULT e = r->EndDraw(NULL, NULL);
            IWICBitmapLock *l; WICRect tutto = { 0, 0, 208, 68 }; UINT passo, n; BYTE *d;
            if (SUCCEEDED(e) && SUCCEEDED(m->Lock(&tutto, WICBitmapLockRead, &l))) { l->GetStride(&passo); l->GetDataPointer(&n, &d); somma = 0;
                for (int y = 0; y < 68; y++) for (int x = 0; x < 208; x++) somma += d[y * passo + 4 * x + 3] / 255.0; l->Release(); }
        }
        printf("hr %08lx in %.1f ms, superficie %.1f (attesa circa %.1f)\n", (unsigned long)hr, t * 1000, somma, p[i].area); fflush(stdout);
    }
    return 0;
}
