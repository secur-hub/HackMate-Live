// Forme con curve uguali, buchi, bordi in comune e curve invertite, senza Office: quanto ci mette Direct2D a prepararle e quanta superficie riempie.
//   curve.exe [NUMERO]      le superfici attese sono quelle della Direct2D di Windows
#include <windows.h>
#include <d2d1.h>
#include <wincodec.h>
#include <cstdio>
#include <cstdlib>
static double ora() { LARGE_INTEGER a, f; QueryPerformanceCounter(&a); QueryPerformanceFrequency(&f); return double(a.QuadPart) / f.QuadPart; }
static ID2D1Factory *f; static double speso;
typedef D2D1_POINT_2F P; static P pt(float x, float y) { P p = { x, y }; return p; }
static void cerchio(ID2D1GeometrySink *s, float cx, float cy, float r, bool inverso)
{
    const float k = 0.5522847498f * r; static const float u[5][2] = {{1,0},{0,1},{-1,0},{0,-1},{1,0}}; s->BeginFigure(pt(cx + r, cy), D2D1_FIGURE_BEGIN_FILLED);
    for (int i = 0; i < 4; i++) { const float *a = u[inverso ? 4 - i : i], *b = u[inverso ? 3 - i : i + 1];
        D2D1_BEZIER_SEGMENT z = { pt(cx + a[0]*r + b[0]*k, cy + a[1]*r + b[1]*k), pt(cx + b[0]*r + a[0]*k, cy + b[1]*r + a[1]*k), pt(cx + b[0]*r, cy + b[1]*r) }; s->AddBezier(&z); }
    s->EndFigure(D2D1_FIGURE_END_CLOSED);
}
static ID2D1Geometry *percorso(int quale, D2D1_FILL_MODE m)
{
    ID2D1PathGeometry *g; ID2D1GeometrySink *s; f->CreatePathGeometry(&g); g->Open(&s); s->SetFillMode(m);
    if (quale < 3) { cerchio(s, 40, 32, 25, false); cerchio(s, 40, 32, quale == 2 ? 25 : 12, quale != 1); }      // buco girato al contrario, buco nello stesso verso, stesso cerchio al contrario
    if (quale == 3) {                                                                                             // un rettangolo tagliato in due da una curva: la stessa curva, nei due versi
        D2D1_BEZIER_SEGMENT giu = { pt(140, 20), pt(60, 40), pt(100, 60) }, su = { pt(60, 40), pt(140, 20), pt(100, 5) };
        s->BeginFigure(pt(100, 5), D2D1_FIGURE_BEGIN_FILLED); s->AddBezier(&giu); s->AddLine(pt(10, 60)); s->AddLine(pt(10, 5)); s->EndFigure(D2D1_FIGURE_END_CLOSED);
        s->BeginFigure(pt(100, 60), D2D1_FIGURE_BEGIN_FILLED); s->AddBezier(&su); s->AddLine(pt(200, 5)); s->AddLine(pt(200, 60)); s->EndFigure(D2D1_FIGURE_END_CLOSED); }
    if (quale == 4) { cerchio(s, 40, 32, 25, false); cerchio(s, 65, 32, 25, false); }                              // due cerchi che si incrociano
    double t = ora(); s->Close(); speso += ora() - t; s->Release(); return g;
}
static ID2D1Geometry *tondo(float a, float b, float c, float d, float r) { D2D1_ROUNDED_RECT q = {{a,b,c,d},r,r}; ID2D1RoundedRectangleGeometry *g; f->CreateRoundedRectangleGeometry(&q, &g); return g; }
static ID2D1Geometry *gruppo(D2D1_FILL_MODE m, ID2D1Geometry *a, ID2D1Geometry *b, ID2D1Geometry *c = NULL)
{ ID2D1Geometry *g[3] = { a, b, c }; ID2D1GeometryGroup *o = NULL; double t = ora(); f->CreateGeometryGroup(m, g, c ? 3 : 2, &o); speso += ora() - t; return o; }
int main(int c, char **v)
{
    const D2D1_FILL_MODE A = D2D1_FILL_MODE_ALTERNATE, W = D2D1_FILL_MODE_WINDING; int solo = c > 1 ? atoi(v[1]) : -1; IWICImagingFactory *w; CoInitialize(NULL);
    static const struct { const char *nome; double area; } p[] = { {"bordo di 1", 449.9}, {"angoli in comune", 6000.0}, {"due uguali", 0.0}, {"due uguali, pieni", 5985.3}, {"tre uguali", 5985.3}, {"buco al contrario", 1500.2},
        {"buco nello stesso verso", 1500.2}, {"cerchio e il suo contrario", 0.0}, {"curva in comune nei due versi", 10450.0}, {"cerchi che si incrociano", 2383.0}, {"bordo diritto in comune", 5970.5}, {"cerchi 25 e 25 nel gruppo", 0.0} };
    if (FAILED(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory), NULL, (void **)&f))) return 1;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, IID_IWICImagingFactory, (void **)&w))) return 2;
    for (int i = 0; i < 12; i++) {
        if (solo >= 0 && solo != i) continue;
        printf("CURVE%d %s: ", int(sizeof(void *) * 8), p[i].nome); fflush(stdout); speso = 0; ID2D1Geometry *g = NULL;
        switch (i) {
            case 0: g = gruppo(A, tondo(2,2,202,32,4), tondo(3,3,201,31,3)); break;      case 1: g = gruppo(A, tondo(2,2,202,32,4), tondo(2,2,202,62,4)); break;
            case 2: g = gruppo(A, tondo(2,2,202,32,4), tondo(2,2,202,32,4)); break;      case 3: g = gruppo(W, tondo(2,2,202,32,4), tondo(2,2,202,32,4)); break;
            case 4: g = gruppo(A, tondo(2,2,202,32,4), tondo(2,2,202,32,4), tondo(2,2,202,32,4)); break;
            case 5: g = percorso(0, W); break; case 6: g = percorso(1, A); break; case 7: g = percorso(2, W); break; case 8: g = percorso(3, W); break; case 9: g = percorso(4, A); break;
            case 10: g = gruppo(A, tondo(2,2,102,32,4), tondo(102,2,202,32,4)); break;   case 11: g = gruppo(A, percorso(1, A), percorso(1, A)); break; }
        IWICBitmap *m = NULL; ID2D1RenderTarget *r = NULL; ID2D1SolidColorBrush *s = NULL; double somma = -1;
        D2D1_RENDER_TARGET_PROPERTIES q = { D2D1_RENDER_TARGET_TYPE_DEFAULT, { DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED }, 96, 96, D2D1_RENDER_TARGET_USAGE_NONE, D2D1_FEATURE_LEVEL_DEFAULT };
        w->CreateBitmap(208, 68, GUID_WICPixelFormat32bppPBGRA, WICBitmapCacheOnDemand, &m);
        if (g && m && SUCCEEDED(f->CreateWicBitmapRenderTarget(m, &q, &r))) {
            D2D1_COLOR_F nero = { 0, 0, 0, 0 }, bianco = { 1, 1, 1, 1 }; r->CreateSolidColorBrush(&bianco, NULL, &s);
            r->BeginDraw(); r->Clear(&nero); r->FillGeometry(g, s, NULL); HRESULT e = r->EndDraw(NULL, NULL);
            IWICBitmapLock *l; WICRect tutto = { 0, 0, 208, 68 }; UINT passo, n; BYTE *d;
            if (SUCCEEDED(e) && SUCCEEDED(m->Lock(&tutto, WICBitmapLockRead, &l))) { l->GetStride(&passo); l->GetDataPointer(&n, &d); somma = 0;
                for (int y = 0; y < 68; y++) for (int x = 0; x < 208; x++) somma += d[y * passo + 4 * x + 3] / 255.0; l->Release(); }
        }
        printf("%.1f ms, superficie %.1f, in Windows %.1f\n", speso * 1000, somma, p[i].area); fflush(stdout);
    }
    return 0;
}
