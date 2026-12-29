// La vita dei disegnatori Direct2D: molti creati e buttati su immagini WIC (così fa Excel), dispositivi chiusi, più fili insieme.
//   durata.exe butta N | chiudi N | fili N | insieme N | suo N
// Scrive «ok» o «NO» per ogni controllo e, a intervalli, la memoria del processo; la memoria vista dal Mac la guarda durata.sh.
#include <windows.h>
#include <d2d1_1.h>
#include <d3d11.h>
#include <dxgi.h>
#include <psapi.h>
#include <tlhelp32.h>
#include <wincodec.h>
#include <stdio.h>
#include <stdlib.h>
static const GUID FABBRICA = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}};
static const GUID PBGRA = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x10}};
static IWICImagingFactory *W; static int bit = sizeof(void *) * 8; static LONG male;
static void esito(bool va, const char *che) { printf("%s %s, %d bit\n", va ? "ok" : "NO", che, bit); if (!va) InterlockedIncrement(&male); }
static int fili() { int n = 0; HANDLE h = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0); THREADENTRY32 t = {sizeof t}; for (BOOL v = Thread32First(h, &t); v; v = Thread32Next(h, &t)) n += t.th32OwnerProcessID == GetCurrentProcessId(); CloseHandle(h); return n; }
static double memoria() { PROCESS_MEMORY_COUNTERS_EX m = {sizeof m}; GetProcessMemoryInfo(GetCurrentProcess(), (PROCESS_MEMORY_COUNTERS *)&m, sizeof m); return m.PrivateUsage / 1048576.; }
static void punto(int k) { DWORD h = 0; GetProcessHandleCount(GetCurrentProcess(), &h); printf("PUNTO %d: %.1f MB, %d fili, %lu maniglie\n", k, memoria(), fili(), h); Sleep(700); }
static ID2D1Factory *fabbrica(D2D1_FACTORY_TYPE t) { ID2D1Factory *f = NULL; if (FAILED(D2D1CreateFactory(t, __uuidof(ID2D1Factory), NULL, (void **)&f))) exit(3); return f; }
static void scena(ID2D1RenderTarget *t) {
    ID2D1SolidColorBrush *a, *b; D2D1_COLOR_F nero = {0, 0, 0, 0}, rosso = {1, 0, 0, 1}, blu = {0, 0, 1, .5f}; t->Clear(&nero); t->CreateSolidColorBrush(&rosso, NULL, &a); t->CreateSolidColorBrush(&blu, NULL, &b);
    D2D1_RECT_F r = {5, 5, 60, 40}; D2D1_ELLIPSE e = {{60, 40}, 30, 20}; D2D1_ROUNDED_RECT q = {{20, 20, 110, 70}, 8, 8}; D2D1_POINT_2F p = {3, 75}, z = {115, 6}; t->FillRectangle(&r, a); t->FillEllipse(&e, b); t->DrawRoundedRectangle(&q, a, 2, NULL); t->DrawLine(p, z, b, 3, NULL); a->Release(); b->Release();
}
static unsigned impronta(IWICBitmap *m) { IWICBitmapLock *l; WICRect r = {0, 0, 120, 80}; UINT passo, n; BYTE *d; unsigned h = 2166136261u, pieni = 0; if (FAILED(m->Lock(&r, WICBitmapLockRead, &l))) return 0; l->GetStride(&passo); l->GetDataPointer(&n, &d); for (int y = 0; y < 80; y++) for (int x = 0; x < 480; x++) { h = (h ^ d[y * passo + x]) * 16777619u; pieni += d[y * passo + x] != 0; } l->Release(); return pieni ? h : 0; }
static const D2D1_RENDER_TARGET_PROPERTIES RP = {D2D1_RENDER_TARGET_TYPE_DEFAULT, {DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED}, 96, 96, D2D1_RENDER_TARGET_USAGE_NONE, D2D1_FEATURE_LEVEL_DEFAULT};
static unsigned immagine(ID2D1Factory *f) {
    IWICBitmap *m = NULL; ID2D1RenderTarget *t = NULL; unsigned h = 0; if (FAILED(W->CreateBitmap(120, 80, PBGRA, WICBitmapCacheOnDemand, &m))) return 0;
    if (SUCCEEDED(f->CreateWicBitmapRenderTarget(m, &RP, &t))) { t->BeginDraw(); scena(t); if (SUCCEEDED(t->EndDraw(NULL, NULL))) h = impronta(m); t->Release(); } m->Release(); return h;
}
struct lavoro { ID2D1Factory *f; int n; unsigned atteso; int sbagliate; };
static DWORD WINAPI filo(void *p) { lavoro *l = (lavoro *)p; CoInitializeEx(NULL, COINIT_MULTITHREADED); for (int i = 0; i < l->n; i++) { ID2D1Factory *f = l->f ? l->f : fabbrica(D2D1_FACTORY_TYPE_SINGLE_THREADED); for (int k = 0; k < 3; k++) if (immagine(f) != l->atteso) l->sbagliate++; if (!l->f) f->Release(); } return 0; }
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); if (argc < 3) return 9; const char *modo = argv[1]; int n = atoi(argv[2]); CoInitializeEx(NULL, COINIT_MULTITHREADED); if (FAILED(CoCreateInstance(FABBRICA, NULL, CLSCTX_INPROC_SERVER, __uuidof(IWICImagingFactory), (void **)&W))) return 3;
    bool comune = !strcmp(modo, "insieme"); ID2D1Factory *f = fabbrica(comune ? D2D1_FACTORY_TYPE_MULTI_THREADED : D2D1_FACTORY_TYPE_SINGLE_THREADED); unsigned atteso = immagine(f); esito(atteso != 0, "la prima immagine si disegna"); if (!atteso) return 5;
    if (!strcmp(modo, "butta")) {       // un disegnatore dopo l'altro sulla stessa fabbrica
        int sbagliate = 0; for (int i = 0; i <= n; i++) { if (i % (n / 6) == 0) punto(i); if (immagine(f) != atteso) sbagliate++; } esito(!sbagliate, "tutte le immagini sono uguali alla prima"); esito(f->Release() == 0, "la fabbrica si chiude"); f = NULL; punto(n + 1);
    } else if (!strcmp(modo, "chiudi")) {      // fabbrica nuova ogni volta: con lei deve sparire anche il suo dispositivo, che ha un filo suo
        f->Release(); f = NULL; int sbagliate = 0, vive = 0, da = 0; for (int i = 0; i <= n; i++) { if (i == n / 6) da = fili(); if (i % (n / 6) == 0) punto(i); ID2D1Factory *g = fabbrica(D2D1_FACTORY_TYPE_SINGLE_THREADED); if (immagine(g) != atteso) sbagliate++; if (g->Release()) vive++; } Sleep(500);
        esito(!sbagliate, "tutte le immagini sono uguali alla prima"); esito(!vive, "ogni fabbrica si chiude"); esito(fili() <= da + 1, "nessun dispositivo resta aperto"); punto(n + 1);
    } else if (!strcmp(modo, "suo")) {      // il dispositivo è del programma: dopo aver chiuso Direct2D non deve restarci attaccato niente
        ID3D11Device *d; ID3D11DeviceContext *c; IDXGIDevice *x; D3D_FEATURE_LEVEL v; ID2D1Factory1 *g; if (FAILED(f->QueryInterface(__uuidof(ID2D1Factory1), (void **)&g))) return 4; if (FAILED(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, NULL, 0, D3D11_SDK_VERSION, &d, &v, &c))) return 4;
        d->QueryInterface(__uuidof(IDXGIDevice), (void **)&x); int peggio = 0; d->AddRef(); ULONG prima = d->Release();
        for (int i = 0; i < n; i++) { ID2D1Device *q; ID2D1DeviceContext *t, *u; if (FAILED(g->CreateDevice(x, &q))) return 4; q->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &t); q->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &u); q->Release(); t->Release(); if (i & 1) immagine(f); u->Release(); c->ClearState(); c->Flush(); d->AddRef(); int dopo = d->Release(); if (dopo - (int)prima > peggio) peggio = dopo - prima; }
        printf("riferimenti al dispositivo: %lu prima, al massimo %d in piu' dopo\n", prima, peggio); esito(peggio <= 0, "Direct2D lascia andare il dispositivo del programma"); x->Release(); c->Release(); esito(d->Release() == 0, "il dispositivo si chiude"); g->Release();
    } else {      // quattro fili: ognuno con la sua fabbrica («fili») o tutti con la stessa («insieme»)
        lavoro l[4]; HANDLE h[4]; for (int i = 0; i < 4; i++) { l[i].f = comune ? f : NULL; l[i].n = n; l[i].atteso = atteso; l[i].sbagliate = 0; h[i] = CreateThread(NULL, 0, filo, &l[i], 0, NULL); }
        DWORD r = WaitForMultipleObjects(4, h, TRUE, 600000); int s = 0; for (int i = 0; i < 4; i++) s += l[i].sbagliate; esito(r == WAIT_OBJECT_0, "i fili finiscono"); if (s) printf("immagini diverse: %d su %d\n", s, 12 * n); esito(!s, "le immagini dei fili sono uguali alla prima");
    }
    printf("FINE %s, %ld errori\n", modo, male); fflush(stdout); TerminateProcess(GetCurrentProcess(), male ? 1 : 0); return 0;
}
