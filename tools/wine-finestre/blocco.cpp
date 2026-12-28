// Copia di tools/office-patch/blocco.cpp con in piu' il modo «vista», che controlla da fuori l'ultimo disegno.
// Cerca che cosa ferma il filo di disegno di wined3d: finestre, dispositivi e superfici usati come fa Office all'avvio.
//   blocco.exe MODO      scrive quanto dura ogni giro; «FERMO» se per 30 secondi nessun filo va avanti, «RIPRESO» se poi riparte
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d3dcompiler.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define BENE(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("ERRORE riga %d: %s = %08lx\n", __LINE__, #x, (long)h_); fflush(stdout); TerminateProcess(GetCurrentProcess(), 4); } } while (0)
static LARGE_INTEGER freq; static const char *modo;
static double ora() { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart * 1000.0 / freq.QuadPart; }
/* che cosa sta facendo ogni filo, per il guardiano */
struct Voce { const char *volatile che; volatile LONG passi; const char *nome; DWORD id; }; static Voce voci[16]; static LONG nvoci; static thread_local Voce *io;
static void sono(const char *n) { io = &voci[InterlockedIncrement(&nvoci) - 1]; io->nome = n; io->id = GetCurrentThreadId(); io->che = "inizio"; }
#define FA(c) (io->che = (c), InterlockedIncrement(&io->passi))
static DWORD guardiano(void *) {      // guarda ogni filo per conto suo: uno che va avanti non deve nascondere quello fermo
    double pausa = getenv("HML_FERMO") ? atof(getenv("HML_FERMO")) * 1000 : 30000, tetto = getenv("HML_MAX") ? atof(getenv("HML_MAX")) * 1000 : 200000;
    LONG visti[16]; double da[16], inizio = ora(), inizio_fermo = 0; for (int i = 0; i < 16; i++) { visti[i] = -1; da[i] = inizio; }
    for (;;) {
        Sleep(500); double t = ora(); int fermi = 0;
        for (int i = 0; i < nvoci && i < 16; i++) {
            const char *c = voci[i].che; if (voci[i].passi != visti[i] || !c || !strcmp(c, "finito") || !strcmp(c, "riposo")) { visti[i] = voci[i].passi; da[i] = t; }
            else if (t - da[i] > pausa) fermi++;
        }
        if (fermi && !inizio_fermo) { inizio_fermo = t; printf("FERMO %s:", modo); for (int i = 0; i < nvoci; i++) printf(" [%s %04lx: %s, passo %ld]", voci[i].nome, voci[i].id, voci[i].che, voci[i].passi); printf("\n"); }
        if (!fermi && inizio_fermo) { printf("RIPRESO %s dopo %.0f s\n", modo, (t - inizio_fermo) / 1000); inizio_fermo = 0; }
        if (t - inizio > tetto || (getenv("HML_SUBITO") && inizio_fermo && t - inizio_fermo > 4000)) { printf("SCADUTO %s, fili fermi %d\n", modo, fermi); TerminateProcess(GetCurrentProcess(), 3); }
    }
}
static LRESULT CALLBACK procedura(HWND w, UINT m, WPARAM p, LPARAM l) { if (m == WM_ERASEBKGND) return 1; if (m == WM_PAINT) { ValidateRect(w, NULL); return 0; } return DefWindowProcW(w, m, p, l); }
static HWND finestra(int x, int y, int w, int h, DWORD stile) {
    static bool fatto; if (!fatto) { fatto = true; WNDCLASSW c; memset(&c, 0, sizeof(c)); c.lpfnWndProc = procedura; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"blocco"; RegisterClassW(&c); }
    FA("CreateWindow"); return CreateWindowExW(0, L"blocco", L"blocco", stile, x, y, w, h, NULL, NULL, GetModuleHandleW(NULL), NULL);
}
static void smaltisci() { MSG m; while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); } }
struct Dis { ID3D11Device *d; ID3D11DeviceContext *c; ID3D11VertexShader *v; ID3D11PixelShader *p; ID3D11Buffer *b; };
static void compila(Dis &s, int n) {
    char ps[400]; const char *vs = "float4 main(uint i : SV_VertexID) : SV_Position { return float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1); }";
    snprintf(ps, sizeof(ps), "float4 v; float4 main(float4 p : SV_Position) : SV_Target { float4 r = v; for (int i = 0; i < %d; i++) r = frac(r * 1.%d + p.xyxy * 0.001 * sin(r.wzyx)); return lerp(v, r, 0.25); }", 1 + n % 7, 10 + n);
    ID3DBlob *a, *b, *m = NULL; BENE(D3DCompile(vs, strlen(vs), NULL, NULL, NULL, "main", "vs_4_0", 0, 0, &a, &m)); BENE(D3DCompile(ps, strlen(ps), NULL, NULL, NULL, "main", "ps_4_0", 0, 0, &b, &m));
    BENE(s.d->CreateVertexShader(a->GetBufferPointer(), a->GetBufferSize(), NULL, &s.v)); BENE(s.d->CreatePixelShader(b->GetBufferPointer(), b->GetBufferSize(), NULL, &s.p)); a->Release(); b->Release();
}
static void dispositivo(Dis &s) {
    FA("D3D11CreateDevice"); D3D_FEATURE_LEVEL l; BENE(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, NULL, 0, D3D11_SDK_VERSION, &s.d, &l, &s.c));
    FA("shader"); compila(s, 0); D3D11_BUFFER_DESC bd = {16, D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER}; BENE(s.d->CreateBuffer(&bd, NULL, &s.b));
}
static IDXGISwapChain1 *catena(Dis &s, HWND w) {
    FA("CreateSwapChainForHwnd"); IDXGIDevice *g; IDXGIAdapter *a; IDXGIFactory2 *f; s.d->QueryInterface(__uuidof(IDXGIDevice), (void **)&g); g->GetAdapter(&a); BENE(a->GetParent(__uuidof(IDXGIFactory2), (void **)&f));
    RECT r; GetClientRect(w, &r); DXGI_SWAP_CHAIN_DESC1 d; memset(&d, 0, sizeof(d)); d.Width = r.right; d.Height = r.bottom; d.Format = DXGI_FORMAT_B8G8R8A8_UNORM; d.SampleDesc.Count = 1; d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount = 2; d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
    IDXGISwapChain1 *x; BENE(f->CreateSwapChainForHwnd(s.d, w, &d, NULL, NULL, &x)); f->Release(); a->Release(); g->Release(); return x;
}
static void riempi(Dis &s, ID3D11Texture2D *t, int i) {
    ID3D11RenderTargetView *v; BENE(s.d->CreateRenderTargetView(t, NULL, &v)); D3D11_TEXTURE2D_DESC d; t->GetDesc(&d); float c[4] = {i % 5 / 4.f, i % 3 / 2.f, i % 2 * 1.f, 1};
    D3D11_VIEWPORT vp = {0, 0, (float)d.Width, (float)d.Height, 0, 1}; s.c->ClearRenderTargetView(v, c); s.c->OMSetRenderTargets(1, &v, NULL); s.c->RSSetViewports(1, &vp); s.c->VSSetShader(s.v, NULL, 0); s.c->PSSetShader(s.p, NULL, 0);
    s.c->UpdateSubresource(s.b, 0, NULL, c, 0, 0); s.c->PSSetConstantBuffers(0, 1, &s.b); s.c->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST); s.c->Draw(3, 0); s.c->ClearState(); v->Release();
}
static void leggi(Dis &s, ID3D11Texture2D *t) {
    D3D11_TEXTURE2D_DESC d; t->GetDesc(&d); d.Usage = D3D11_USAGE_STAGING; d.BindFlags = d.MiscFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ; ID3D11Texture2D *x; D3D11_MAPPED_SUBRESOURCE m;
    BENE(s.d->CreateTexture2D(&d, NULL, &x)); s.c->CopyResource(x, t); FA("Map"); BENE(s.c->Map(x, 0, D3D11_MAP_READ, 0, &m)); s.c->Unmap(x, 0); x->Release();
}
static ID3D11Texture2D *tela(Dis &s, UINT w, UINT h, UINT m) {
    D3D11_TEXTURE2D_DESC d = {w, h, 1, 1, DXGI_FORMAT_B8G8R8A8_UNORM, {1, 0}, D3D11_USAGE_DEFAULT, (UINT)(D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE), 0, m}; ID3D11Texture2D *t; FA("CreateTexture2D"); BENE(s.d->CreateTexture2D(&d, NULL, &t)); return t;
}
/* tempi per giro: il primo a parte, perché prepara tutto */
struct Tempi { double somma, max, primo; int n; };
static void segna(Tempi &t, double da) { double x = ora() - da; if (!t.primo) { t.primo = x; return; } t.somma += x; if (x > t.max) t.max = x; t.n++; }
static void scrivi(const char *chi, const Tempi &t) { printf("TEMPI %s %s: primo %.1f ms, poi in media %.2f, massimo %.1f, giri %d\n", modo, chi, t.primo, t.n ? t.somma / t.n : 0, t.max, t.n); io->che = "finito"; }
static void presenta(Dis &s, IDXGISwapChain1 *x, int i, UINT attesa, Tempi &t) {
    double a = ora(); ID3D11Texture2D *b; FA("GetBuffer"); BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b)); FA("disegno"); riempi(s, b, i); b->Release(); FA("Present"); HRESULT h = x->Present(attesa, 0); if (FAILED(h)) printf("Present = %08lx\n", (long)h);
    FA("Flush"); s.c->Flush(); segna(t, a);
}
struct Lavoro { const char *nome; HWND w; int giri; UINT attesa; bool letture; };
static DWORD disegna(void *p) {
    Lavoro *l = (Lavoro *)p; sono(l->nome); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, l->w); Tempi t = {}; ID3D11Texture2D *b = l->letture ? tela(s, 1280, 700, 0) : NULL;
    for (int i = 0; i < l->giri; i++) { presenta(s, x, i, l->attesa, t); if (b) { riempi(s, b, i); leggi(s, b); } } FA("finito"); scrivi(l->nome, t); return 0;
}
/* a 32 bit un lambda non ha la convenzione di chiamata dei fili di Windows: ci pensa questo passaggio */
struct Via { DWORD (*f)(void *); void *p; };
static DWORD CALLBACK via(void *p) { Via v = *(Via *)p; delete (Via *)p; return v.f(v.p); }
static HANDLE parti(DWORD (*f)(void *), void *p) { return CreateThread(NULL, 0, via, new Via{f, p}, 0, NULL); }
/* il filo delle finestre smaltisce i messaggi finché gli altri non hanno finito */
static void aspetta(HANDLE *h, int n, void (*intanto)(int) = NULL) {
    for (int i = 0; WaitForMultipleObjects(n, h, TRUE, 0) == WAIT_TIMEOUT; i++) { io->che = "riposo"; smaltisci(); if (intanto) intanto(i); else MsgWaitForMultipleObjects(0, NULL, FALSE, 20, QS_ALLINPUT); }
}
#define TELAIO (WS_OVERLAPPEDWINDOW | WS_VISIBLE)
static void uno(UINT attesa) { HWND w = finestra(40, 60, 1000, 600, TELAIO); smaltisci(); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, w); Tempi t = {}; for (int i = 0; i < 100; i++) { presenta(s, x, i, attesa, t); smaltisci(); } scrivi("unico", t); }
static void filo(UINT attesa) { HWND w = finestra(40, 60, 1000, 600, TELAIO); smaltisci(); Lavoro l = {"disegno", w, 100, attesa}; HANDLE h = parti(disegna, &l); aspetta(&h, 1); }
static HWND W1, W2;
static Dis S; static ID3D11Texture2D *TA;
static void m_uno() { uno(0); }
static void m_uno_attesa() { uno(1); }
static void m_filo() { filo(0); }
static void m_filo_attesa() { filo(1); }
static void m_avvio() {     // come Word: la finestra di avvio piccola, poi quella grande sullo stesso dispositivo, creata nascosta e mostrata dopo
    W1 = finestra(300, 200, 440, 270, WS_POPUP | WS_VISIBLE); smaltisci(); dispositivo(S);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); IDXGISwapChain1 *a = catena(S, W1), *b = NULL; Tempi t = {}, u = {}; for (int i = 0; i < 120; i++) { if (i < 60) presenta(S, a, i, 0, t); if (i == 20) { while (!W2) Sleep(10); b = catena(S, W2); } if (b) presenta(S, b, i, 0, u); if (i == 60) a->Release(); } scrivi("avvio", t); scrivi("grande", u); return 0; }, NULL);
    for (int i = 0; i < 50; i++) { smaltisci(); Sleep(10); } HWND w = finestra(40, 60, 1000, 600, WS_OVERLAPPEDWINDOW); W2 = w; for (int i = 0; i < 50; i++) { smaltisci(); Sleep(10); } FA("ShowWindow"); ShowWindow(w, SW_SHOW); FA("DestroyWindow"); aspetta(&h, 1);
}
static void m_due() { W1 = finestra(20, 40, 700, 420, TELAIO); W2 = finestra(500, 250, 700, 420, TELAIO); smaltisci(); static Lavoro a = {"primo", W1, 80, 0}, b = {"secondo", W2, 80, 0}; HANDLE h[2] = {parti(disegna, &a), parti(disegna, &b)}; aspetta(h, 2); }
static void m_occupata() {     // il filo della finestra non smaltisce messaggi e usa Direct3D mentre l'altro disegna: il caso peggiore per winemac
    W1 = finestra(40, 60, 1000, 600, TELAIO); smaltisci(); dispositivo(S); static Lavoro l = {"disegno", W1, 80, 0}; HANDLE h = parti(disegna, &l); Tempi t = {};
    for (int i = 0; WaitForSingleObject(h, 0) == WAIT_TIMEOUT; i++) { double a = ora(); ID3D11Texture2D *x = tela(S, 512, 512, 0); FA("disegno"); riempi(S, x, i); leggi(S, x); x->Release(); segna(t, a); if (i % 50 == 49) smaltisci(); } scrivi("finestra", t);
}
static void m_muove() { W1 = finestra(40, 60, 1000, 600, TELAIO); smaltisci(); static Lavoro l = {"disegno", W1, 80, 0}; HANDLE h = parti(disegna, &l); aspetta(&h, 1, [](int i) { FA("SetWindowPos"); SetWindowPos(W1, NULL, 40 + i % 9 * 10, 60, 900 + i % 7 * 20, 500 + i % 5 * 20, SWP_NOZORDER | SWP_NOACTIVATE); if (i % 40 == 39) { FA("ShowWindow"); ShowWindow(W1, SW_HIDE); smaltisci(); ShowWindow(W1, SW_SHOW); } Sleep(15); }); }
/* come «muove», ma ogni giro finisce con una misura nota e un solo Present: da fuori si vede se quel disegno e' arrivato */
static volatile LONG v_ferma; static HANDLE v_fermo, v_posata, v_fatto;
static void m_vista() {
    W1 = finestra(60, 60, 800, 600, WS_POPUP | WS_VISIBLE); smaltisci(); v_fermo = CreateEventW(0, 0, 0, 0); v_posata = CreateEventW(0, 0, 0, 0); v_fatto = CreateEventW(0, 0, 0, 0);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, W1); Tempi t = {};
        for (int g = 0; g < 10; g++) {
            for (int i = 0; !v_ferma; i++) presenta(s, x, i, 0, t);
            v_ferma = 0; SetEvent(v_fermo); io->che = "riposo"; WaitForSingleObject(v_posata, INFINITE); FA("ultimo disegno");
            ID3D11Texture2D *b; ID3D11RenderTargetView *v; BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b)); BENE(s.d->CreateRenderTargetView(b, NULL, &v)); float c[4] = {g % 2 ? 0.f : 1.f, 0, 1, 1};
            s.c->ClearRenderTargetView(v, c); v->Release(); b->Release(); x->Present(0, 0); s.c->Flush(); io->che = "riposo"; SetEvent(v_fatto); WaitForSingleObject(v_posata, INFINITE);
        } scrivi("disegno", t); return 0; }, NULL);
    auto attendi = [](HANDLE e) { io->che = "riposo"; while (MsgWaitForMultipleObjects(1, &e, FALSE, INFINITE, QS_ALLINPUT) != WAIT_OBJECT_0) smaltisci(); };
    for (int g = 0; g < 10; g++) {
        for (int i = 0; i < 30; i++) { FA("SetWindowPos"); SetWindowPos(W1, NULL, 40 + i % 9 * 10, 60, 700 + i % 7 * 20, 500 + i % 5 * 20, SWP_NOZORDER | SWP_NOACTIVATE); if (g % 2 && i == 15) { FA("ShowWindow"); ShowWindow(W1, SW_HIDE); smaltisci(); ShowWindow(W1, SW_SHOW); } smaltisci(); Sleep(15); }
        v_ferma = 1; attendi(v_fermo); FA("SetWindowPos"); SetWindowPos(W1, HWND_TOP, 60, 60, 800, 600, 0); smaltisci(); SetEvent(v_posata); attendi(v_fatto);
        printf("HMLF %d vista giro%d 800 600 %d %d 0\n", g, g, g % 2 ? 0 : 480000, g % 2 ? 480000 : 0); for (double a = ora(); ora() - a < 6000;) { io->che = "riposo"; smaltisci(); Sleep(20); } SetEvent(v_posata);
    }
    aspetta(&h, 1);
}
/* un solo disegno subito dopo il cambio di misura, HML_CASI volte: «semplice», «mostra» (prima nascosta e rimostrata), «raffica» (altre quattro misure appena prima), «ferma» (stessa misura).
 * «copia» fa lo stesso senza cancellare: il fotogramma arriva copiato da un'altra tela, come nei ridisegni parziali
 * «misure»: come «singolo», con finestre più strette o più basse del disegno, che è sempre 600x400 */
static bool copia, misure;
static void m_singolo() {
    static const int tw[] = {800, 640, 720, 560, 800, 560, 640, 560, 599, 520, 700, 560}, th[] = {600, 480, 540, 420, 600, 420, 380, 400, 401, 500, 420, 380}, *mw = misure ? tw + 4 : tw, *mh = misure ? th + 4 : th, quante = misure ? 8 : 4; static const char *const nomi[] = {"magenta", "blu", "giallo", "verde"}, *const generi[] = {"semplice", "mostra", "raffica", "ferma"};
    static const float tinte[4][4] = {{1, 0, 1, 1}, {0, 0, 1, 1}, {1, 1, 0, 1}, {0, 1, 0, 1}}; static ID3D11Texture2D *pronte[4]; int k = 0;
    static int casi = getenv("HML_CASI") ? atoi(getenv("HML_CASI")) : 20; W1 = finestra(60, 60, 600, 400, WS_POPUP | WS_VISIBLE); smaltisci(); v_posata = CreateEventW(0, 0, 0, 0); v_fatto = CreateEventW(0, 0, 0, 0);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, W1); Tempi t = {}; presenta(s, x, 0, 0, t);
        for (int i = 0; i < 4; i++) { pronte[i] = tela(s, 600, 400, 0); ID3D11RenderTargetView *v; BENE(s.d->CreateRenderTargetView(pronte[i], NULL, &v)); s.c->ClearRenderTargetView(v, tinte[i]); v->Release(); } SetEvent(v_fatto);
        for (int g = 0; g < casi; g++) {
            io->che = "riposo"; WaitForSingleObject(v_posata, INFINITE); double a = ora(); FA("disegno"); int q = (g + g / 4) % 4; ID3D11Texture2D *b; ID3D11RenderTargetView *v; BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b));
            if (copia) s.c->CopySubresourceRegion(b, 0, 0, 0, 0, pronte[q], 0, NULL); else { BENE(s.d->CreateRenderTargetView(b, NULL, &v)); s.c->ClearRenderTargetView(v, tinte[q]); v->Release(); } b->Release(); FA("Present"); x->Present(0, 0); FA("Flush"); s.c->Flush(); segna(t, a); io->che = "riposo"; SetEvent(v_fatto);
        } scrivi("disegno", t); return 0; }, NULL);
    auto attendi = [](HANDLE e) { io->che = "riposo"; while (MsgWaitForMultipleObjects(1, &e, FALSE, INFINITE, QS_ALLINPUT) != WAIT_OBJECT_0) smaltisci(); }; attendi(v_fatto);
    for (int g = 0; g < casi; g++) {
        for (double a = ora(); ora() - a < 400;) { io->che = "riposo"; smaltisci(); Sleep(20); }
        fprintf(stderr, "CASO %d %s\n", g, generi[g % 4]); fflush(stderr); if (g % 4 != 3) k = (k + 1) % quante; FA("SetWindowPos");
        if (g % 4 == 1) { ShowWindow(W1, SW_HIDE); smaltisci(); ShowWindow(W1, SW_SHOW); smaltisci(); }
        if (g % 4 == 2) for (int i = 0; i < 4; i++) SetWindowPos(W1, NULL, 60 + i * 7, 60, 500 + i * 60, 380 + i * 30, SWP_NOZORDER | SWP_NOACTIVATE);
        SetWindowPos(W1, NULL, 60, 60, mw[k], mh[k], SWP_NOZORDER | SWP_NOACTIVATE); SetEvent(v_posata); attendi(v_fatto);
        printf("HMLU %d %s %d %d %s\n", g, generi[g % 4], mw[k], mh[k], nomi[(g + g / 4) % 4]); for (double a = ora(); ora() - a < 6000;) { io->che = "riposo"; smaltisci(); Sleep(20); }
    }
    aspetta(&h, 1);
}
static void m_copia() { copia = true; m_singolo(); }
static void m_misure() { misure = true; m_singolo(); }
static void m_distrugge() {
    static HWND w; static HANDLE pronta = CreateEventW(NULL, FALSE, FALSE, NULL), chiudi = CreateEventW(NULL, FALSE, FALSE, NULL); dispositivo(S);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); Tempi t = {}; for (int g = 0; g < 20; g++) { FA("attesa finestra"); WaitForSingleObject(pronta, INFINITE); IDXGISwapChain1 *x = catena(S, w); for (int i = 0; i < 4; i++) { if (i == 2) SetEvent(chiudi); presenta(S, x, i, 0, t); } FA("Release catena"); x->Release(); } scrivi("disegno", t); return 0; }, NULL);
    for (int g = 0; g < 20; g++) { w = finestra(60 + g * 5, 60, 600, 400, TELAIO); smaltisci(); SetEvent(pronta); while (MsgWaitForMultipleObjects(1, &chiudi, FALSE, INFINITE, QS_ALLINPUT) != WAIT_OBJECT_0) smaltisci(); FA("DestroyWindow"); DestroyWindow(w); } aspetta(&h, 1);
}
/* la finestra si chiude in un momento diverso ogni volta, anche prima del primo disegno */
static void m_distrugge_subito() {
    static HWND w; static HANDLE pronta = CreateEventW(NULL, FALSE, FALSE, NULL), chiudi = CreateEventW(NULL, FALSE, FALSE, NULL); dispositivo(S);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); Tempi t = {}; for (int g = 0; g < 60; g++) { FA("attesa finestra"); WaitForSingleObject(pronta, INFINITE); IDXGISwapChain1 *x = catena(S, w); SetEvent(chiudi); for (int i = 0; i < 3; i++) presenta(S, x, i, 0, t); FA("Release catena"); x->Release(); } scrivi("disegno", t); return 0; }, NULL);
    for (int g = 0; g < 60; g++) { w = finestra(60 + g * 3, 60, 500, 350, TELAIO); smaltisci(); SetEvent(pronta); while (MsgWaitForMultipleObjects(1, &chiudi, FALSE, INFINITE, QS_ALLINPUT) != WAIT_OBJECT_0) smaltisci(); Sleep(g % 12 * 3); FA("DestroyWindow"); DestroyWindow(w); } aspetta(&h, 1);
}
static HANDLE manico;
static void m_scambio() {   // un filo scrive sulla superficie condivisa, un altro la legge e presenta, il terzo ha la finestra
    W1 = finestra(40, 60, 1000, 600, TELAIO); smaltisci(); dispositivo(S); TA = tela(S, 1280, 700, D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX); IDXGIResource *r; BENE(TA->QueryInterface(__uuidof(IDXGIResource), (void **)&r)); BENE(r->GetSharedHandle(&manico));
    HANDLE h[2] = {parti([](void *) -> DWORD { sono("scrive"); IDXGIKeyedMutex *k; BENE(TA->QueryInterface(__uuidof(IDXGIKeyedMutex), (void **)&k)); Tempi t = {}; for (int i = 0; i < 80; i++) { double a = ora(); FA("AcquireSync"); BENE(k->AcquireSync(0, INFINITE)); FA("disegno"); riempi(S, TA, i); FA("ReleaseSync"); BENE(k->ReleaseSync(1)); segna(t, a); } scrivi("scrive", t); return 0; }, NULL),
        parti([](void *) -> DWORD { sono("compone"); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, W1); ID3D11Texture2D *z, *b; IDXGIKeyedMutex *k; BENE(s.d->OpenSharedResource(manico, __uuidof(ID3D11Texture2D), (void **)&z)); BENE(z->QueryInterface(__uuidof(IDXGIKeyedMutex), (void **)&k)); Tempi t = {};
            for (int i = 0; i < 80; i++) { double a = ora(); FA("AcquireSync"); BENE(k->AcquireSync(1, INFINITE)); FA("copia"); BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b)); D3D11_BOX q = {0, 0, 0, 900, 500, 1}; s.c->CopySubresourceRegion(b, 0, 0, 0, 0, z, 0, &q); b->Release(); FA("ReleaseSync"); BENE(k->ReleaseSync(0)); FA("Present"); x->Present(0, 0); segna(t, a); } scrivi("compone", t); return 0; }, NULL)};
    aspetta(h, 2);
}
static void m_letture() { dispositivo(S); ID3D11Texture2D *t = tela(S, 2048, 1280, 0); Tempi x = {}; for (int i = 0; i < 40; i++) { double a = ora(); FA("disegno"); riempi(S, t, i); leggi(S, t); segna(x, a); } scrivi("2048x1280", x); }
static void m_shader() { dispositivo(S); ID3D11Texture2D *t = tela(S, 256, 256, 0); Tempi x = {}; for (int i = 0; i < 80; i++) { double a = ora(); FA("shader"); compila(S, i); riempi(S, t, i); leggi(S, t); segna(x, a); } scrivi("nuovo shader", x); }
static void m_molti() {     // sei fili con il loro dispositivo, creato e distrutto più volte, e uno che presenta
    W1 = finestra(40, 60, 800, 500, TELAIO); smaltisci(); static Lavoro l = {"disegno", W1, 60, 0, true}; HANDLE h[7]; h[0] = parti(disegna, &l);
    for (int i = 1; i < 7; i++) h[i] = parti([](void *) -> DWORD { sono("altro"); Tempi t = {}; for (int i = 0; i < 6; i++) { double a = ora(); Dis s; dispositivo(s); ID3D11Texture2D *x = tela(s, 700, 400, 0); for (int j = 0; j < 5; j++) { FA("disegno"); riempi(s, x, j); leggi(s, x); } FA("Release"); x->Release(); s.v->Release(); s.p->Release(); s.b->Release(); s.c->Release(); s.d->Release(); segna(t, a); } FA("finito"); scrivi("altro", t); return 0; }, NULL);
    aspetta(h, 7);
}
/* fili che nascono, usano la scheda e finiscono, come quelli di Office: con una finestra e senza */
static DWORD breve(void *p) {
    sono("breve"); InterlockedDecrement(&nvoci); Dis s; dispositivo(s); if (!p) { ID3D11Texture2D *t = tela(s, 256, 256, 0); riempi(s, t, 1); leggi(s, t); t->Release(); }
    else { IDXGISwapChain1 *x = catena(s, (HWND)p); Tempi t = {}; for (int i = 0; i < 3; i++) presenta(s, x, i, 0, t); s.c->ClearState(); x->Release(); }
    s.v->Release(); s.p->Release(); s.b->Release(); s.c->Release(); s.d->Release(); return 0;
}
static void uscite(HWND w) { for (int i = 0; i < 20; i++) { HANDLE h = parti(breve, w); aspetta(&h, 1); CloseHandle(h); FA("giro"); } }
static void m_uscite() { W1 = finestra(40, 60, 600, 400, TELAIO); smaltisci(); uscite(W1); }
static void m_uscite_sole() { uscite(NULL); }
static const struct { const char *n; void (*f)(); } modi[] = {{"letture", m_letture}, {"shader", m_shader}, {"uno", m_uno}, {"uno-attesa", m_uno_attesa}, {"filo", m_filo}, {"filo-attesa", m_filo_attesa}, {"avvio", m_avvio}, {"due", m_due}, {"occupata", m_occupata}, {"muove", m_muove}, {"vista", m_vista}, {"singolo", m_singolo}, {"copia", m_copia}, {"misure", m_misure}, {"distrugge", m_distrugge}, {"distrugge-subito", m_distrugge_subito}, {"scambio", m_scambio}, {"molti", m_molti}, {"uscite", m_uscite}, {"uscite-sole", m_uscite_sole}};
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX); QueryPerformanceFrequency(&freq);
    if (argc < 2) { for (auto &m : modi) printf("%s\n", m.n); return 0; }
    for (auto &m : modi) if (!strcmp(m.n, argv[1])) {
        modo = m.n; sono("finestra"); parti(guardiano, NULL); double a = ora(); m.f(); printf("FINE %s in %.1f s\n", modo, (ora() - a) / 1000); TerminateProcess(GetCurrentProcess(), 0);
    }
    return 9;
}
