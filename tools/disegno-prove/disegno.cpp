/* Un disegno solo dopo che la finestra è cambiata: arriva sullo schermo? Programma nostro, indipendente da tools/wine-finestre/blocco.cpp.
 *   disegno.exe TIPO SCENA PRIMO QUANTI RISPOSTA
 * TIPO: gl (due superfici, SwapBuffers), gl1 (una sola, glFlush), d3d9, d3d11, d3d11c (il fotogramma è una copia), d2d, gdi (controllo).
 * SCENA: misura, misuradopo (disegna quando la finestra è ferma da 400 ms), massimizza, minimizza, nascosta, coperta, figlia, continuo.
 * Ogni caso ha un colore suo. Scrive «HMD n scena x y w h colore prima» e aspetta nel file RISPOSTA «n avanti» o «n ridisegna»:
 * chi guarda lo schermo sta fuori e decide lui quando passare oltre. Solo colori pieni, nessuno shader. */
#include <windows.h>
#include <d3d9.h>
#include <d3d11.h>
#include <d2d1.h>
#include <GL/gl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *nomi[6] = { "rosso", "verde", "blu", "giallo", "magenta", "ciano" };
static const float tinte[6][4] = { {1,0,0,1}, {0,1,0,1}, {0,0,1,1}, {1,1,0,1}, {1,0,1,1}, {0,1,1,1} };
static HWND cornice, tela, coperchio;
static int paint, mosso, clic, larga, alta;
static const char *tipo; static int fisso;      /* fisso: il buffer non segue la finestra */

static HDC dc; static HGLRC gl;
typedef void (WINAPI *due_t)(GLenum, GLuint); typedef void (WINAPI *crea_t)(GLsizei, GLuint *); typedef void (WINAPI *spazio_t)(GLenum, GLenum, GLsizei, GLsizei);
typedef void (WINAPI *attacca_t)(GLenum, GLenum, GLenum, GLuint); typedef void (WINAPI *copia_t)(GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLbitfield, GLenum);
static due_t usa; static copia_t copia; static GLuint mio;
static IDirect3D9 *d9; static IDirect3DDevice9 *dev9;
static ID3D11Device *d11; static ID3D11DeviceContext *cx; static IDXGISwapChain *sc;
static ID2D1Factory *fab; static ID2D1HwndRenderTarget *rt;

static void muori(const char *che, HRESULT hr) { printf("HMDE %s %08lx %lu\n", che, (unsigned long)hr, GetLastError()); fflush(stdout); ExitProcess(4); }
static void ok(HRESULT hr, const char *che) { if (FAILED(hr)) muori(che, hr); }

static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (h == tela) {
        if (m == WM_PAINT) { paint++; ValidateRect(h, NULL); return 0; }     /* il programma disegna solo quando lo decide lui */
        if (m == WM_ERASEBKGND) return 1;
        if (m == WM_MOUSEMOVE) mosso++;
        if (m == WM_LBUTTONDOWN) clic++;
    }
    return DefWindowProcA(h, m, w, l);
}
static void gira(int ms) { DWORD t = GetTickCount(); MSG m; do { while (PeekMessageA(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageA(&m); } if (ms) Sleep(5); } while ((int)(GetTickCount() - t) < ms); }

static void misura(void) { if (fisso) { larga = 600; alta = 400; return; } RECT r; GetClientRect(tela, &r); larga = r.right > 0 ? r.right : 1; alta = r.bottom > 0 ? r.bottom : 1; }
static void prepara(void)
{
    int n = strlen(tipo); fisso = !strncmp(tipo, "d3d", 3) && tipo[n - 1] == 's'; misura();
    if (!strncmp(tipo, "gl", 2)) {
        PIXELFORMATDESCRIPTOR p = { sizeof(p), 1 }; p.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | (tipo[2] == '1' ? 0 : PFD_DOUBLEBUFFER);
        p.cColorBits = 24; p.cDepthBits = 0; dc = GetDC(tela); int f = ChoosePixelFormat(dc, &p);
        if (!f || !SetPixelFormat(dc, f, &p)) muori("formato", 0);
        PIXELFORMATDESCRIPTOR q; DescribePixelFormat(dc, f, sizeof(q), &q); printf("HMDI formato %d doppia %d\n", f, !!(q.dwFlags & PFD_DOUBLEBUFFER));
        if (!(gl = wglCreateContext(dc)) || !wglMakeCurrent(dc, gl)) muori("contesto", 0);
        printf("HMDI %s\n", (const char *)glGetString(GL_RENDERER)); glViewport(0, 0, 3000, 2000);
        if (tipo[2] == 'f') {
            crea_t cf = (crea_t)wglGetProcAddress("glGenFramebuffers"), cr = (crea_t)wglGetProcAddress("glGenRenderbuffers"); due_t br = (due_t)wglGetProcAddress("glBindRenderbuffer");
            spazio_t sp = (spazio_t)wglGetProcAddress("glRenderbufferStorage"); attacca_t at = (attacca_t)wglGetProcAddress("glFramebufferRenderbuffer"); GLuint r;
            usa = (due_t)wglGetProcAddress("glBindFramebuffer"); copia = (copia_t)wglGetProcAddress("glBlitFramebuffer"); if (!cf || !cr || !br || !sp || !at || !usa || !copia) muori("framebuffer", 0);
            cr(1, &r); br(0x8D41, r); sp(0x8D41, GL_RGBA8, 600, 400); cf(1, &mio); usa(0x8D40, mio); at(0x8D40, 0x8CE0, 0x8D41, r);
        }
    } else if (!strncmp(tipo, "d3d9", 4)) {
        if (!(d9 = Direct3DCreate9(D3D_SDK_VERSION))) muori("d3d9", 0);
        D3DPRESENT_PARAMETERS pp = {}; pp.Windowed = TRUE; pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.hDeviceWindow = tela; pp.BackBufferWidth = larga; pp.BackBufferHeight = alta;
        pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
        ok(d9->CreateDevice(0, D3DDEVTYPE_HAL, tela, D3DCREATE_SOFTWARE_VERTEXPROCESSING, &pp, &dev9), "device9");
    } else if (!strncmp(tipo, "d3d11", 5)) {
        DXGI_SWAP_CHAIN_DESC s = {}; s.BufferDesc.Width = larga; s.BufferDesc.Height = alta; s.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM; s.SampleDesc.Count = 1;
        s.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; s.BufferCount = 1; s.OutputWindow = tela; s.Windowed = TRUE;
        D3D_FEATURE_LEVEL v[] = { D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1, D3D_FEATURE_LEVEL_10_0 };
        ok(D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, v, 3, D3D11_SDK_VERSION, &s, &sc, &d11, NULL, &cx), "device11");
    } else if (!strcmp(tipo, "d2d")) {
        ok(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory), NULL, (void **)&fab), "d2d");
        D2D1_RENDER_TARGET_PROPERTIES p = {}; D2D1_HWND_RENDER_TARGET_PROPERTIES q = {}; q.hwnd = tela; q.pixelSize.width = larga; q.pixelSize.height = alta; q.presentOptions = D2D1_PRESENT_OPTIONS_IMMEDIATELY;
        p.type = D2D1_RENDER_TARGET_TYPE_DEFAULT; ok(fab->CreateHwndRenderTarget(&p, &q, &rt), "hwndrt");
    }
}
static void disegna(int c)
{
    const float *t = tinte[c]; int w = larga, h = alta; misura(); int nuova = w != larga || h != alta;
    if (!strncmp(tipo, "gl", 2)) {
        if (tipo[2] == 'r') { glColor3f(t[0], t[1], t[2]); glRectf(-1, -1, 1, 1); SwapBuffers(dc); return; }
        if (tipo[2] == 'f') {     /* 0x8D40 framebuffer, 0x8CA8 da leggere, 0x8CA9 da scrivere */
            usa(0x8D40, mio); glClearColor(t[0], t[1], t[2], 1); glClear(GL_COLOR_BUFFER_BIT); usa(0x8CA8, mio); usa(0x8CA9, 0);
            copia(0, 0, 600, 400, 0, 0, larga, alta, GL_COLOR_BUFFER_BIT, GL_LINEAR); if (glGetError()) muori("copia", 0); SwapBuffers(dc); return;
        }
        glViewport(0, 0, larga, alta); glClearColor(t[0], t[1], t[2], 1); glClear(GL_COLOR_BUFFER_BIT);
        if (tipo[2]) glFlush(); else SwapBuffers(dc);
    } else if (dev9) {
        if (nuova) { D3DPRESENT_PARAMETERS pp = {}; pp.Windowed = TRUE; pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.hDeviceWindow = tela; pp.BackBufferWidth = larga; pp.BackBufferHeight = alta;
            pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE; ok(dev9->Reset(&pp), "reset"); }
        ok(dev9->Clear(0, NULL, D3DCLEAR_TARGET, D3DCOLOR_XRGB((int)(t[0] * 255), (int)(t[1] * 255), (int)(t[2] * 255)), 1, 0), "clear9");
        ok(dev9->Present(NULL, NULL, NULL, NULL), "present9");
    } else if (sc) {
        ID3D11Texture2D *b, *x = NULL; ID3D11RenderTargetView *v;
        if (nuova) { cx->ClearState(); ok(sc->ResizeBuffers(1, larga, alta, DXGI_FORMAT_R8G8B8A8_UNORM, 0), "resize11"); }
        ok(sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b), "buffer");
        if (tipo[5] == 'c') { D3D11_TEXTURE2D_DESC d; b->GetDesc(&d); d.BindFlags = D3D11_BIND_RENDER_TARGET; ok(d11->CreateTexture2D(&d, NULL, &x), "copia"); }
        ok(d11->CreateRenderTargetView(x ? x : b, NULL, &v), "vista"); cx->ClearRenderTargetView(v, t); if (x) { cx->CopyResource(b, x); x->Release(); }
        v->Release(); b->Release(); ok(sc->Present(0, 0), "present11");
    } else if (rt) {
        D2D1_SIZE_U s = { (UINT32)larga, (UINT32)alta }; if (nuova) ok(rt->Resize(&s), "resize2d");
        D2D1_COLOR_F k = { t[0], t[1], t[2], 1 }; rt->BeginDraw(); rt->Clear(&k); ok(rt->EndDraw(NULL, NULL), "enddraw");
    } else {
        HDC d = GetDC(tela); RECT r = { 0, 0, larga, alta }; HBRUSH b = CreateSolidBrush(RGB(t[0] * 255, t[1] * 255, t[2] * 255)); FillRect(d, &r, b); DeleteObject(b); ReleaseDC(tela, d); GdiFlush();
    }
}
static int risposta(const char *f, int n)     /* 0 niente, 1 avanti, 2 ridisegna */
{
    char b[64] = ""; int k; char che[20] = ""; HANDLE h = CreateFileA(f, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL); DWORD l = 0;
    if (h == INVALID_HANDLE_VALUE) return 0; ReadFile(h, b, sizeof(b) - 1, &l, NULL); CloseHandle(h);
    return sscanf(b, "%d %19s", &k, che) == 2 && k == n ? (che[0] == 'a' ? 1 : 2) : 0;
}
int main(int argc, char **argv)
{
    if (argc < 6) return 2; tipo = argv[1]; const char *scena = argv[2]; int primo = atoi(argv[3]), quanti = atoi(argv[4]), prima = 0;
    int figlia = !strcmp(scena, "figlia"), continuo = !strcmp(scena, "continuo");
    WNDCLASSA k = {}; k.style = CS_OWNDC; k.lpfnWndProc = proc; k.hInstance = GetModuleHandleA(NULL); k.lpszClassName = "HmlDisegno"; k.hCursor = LoadCursorA(NULL, (LPCSTR)IDC_ARROW);
    RegisterClassA(&k); k.lpszClassName = "HmlSfondo"; k.style = 0; k.hbrBackground = (HBRUSH)GetStockObject(GRAY_BRUSH); RegisterClassA(&k);
    cornice = CreateWindowExA(WS_EX_TOPMOST, figlia ? "HmlSfondo" : "HmlDisegno", "disegno", WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, 60, 60, 460, 340, NULL, NULL, k.hInstance, NULL);
    tela = figlia ? CreateWindowExA(0, "HmlDisegno", "", WS_CHILD | WS_VISIBLE, 20, 20, 380, 240, cornice, NULL, k.hInstance, NULL) : cornice;
    ShowWindow(cornice, SW_SHOWNOACTIVATE); UpdateWindow(cornice); gira(300); prepara(); prima = (primo + 5) % 6; disegna(prima); gira(700);
    printf("HMDI pronta %s %s %d bit\n", tipo, scena, (int)sizeof(void *) * 8); fflush(stdout);
    for (int n = primo; n < primo + quanti; n++) {
        int c = n % 6, w = 340 + (n * 53) % 260, h = 260 + (n * 37) % 170; RECT r; POINT o = { 0, 0 };
        if (!strncmp(scena, "misura", 6) || continuo || figlia) {
            SetWindowPos(cornice, 0, 0, 0, w, h, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
            if (figlia) MoveWindow(tela, 20, 20, w - 80, h - 100, TRUE);
            if (!strcmp(scena, "misuradopo")) gira(400);
        } else if (!strcmp(scena, "massimizza")) ShowWindow(cornice, IsZoomed(cornice) ? SW_RESTORE : SW_MAXIMIZE);
        else if (!strcmp(scena, "minimizza")) { ShowWindow(cornice, SW_MINIMIZE); gira(1500); ShowWindow(cornice, SW_RESTORE); }
        else if (!strcmp(scena, "nascosta")) { ShowWindow(cornice, SW_HIDE); gira(400); ShowWindow(cornice, SW_SHOWNA); }
        else if (!strcmp(scena, "coperta")) {
            if (!coperchio) coperchio = CreateWindowExA(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, "HmlSfondo", "", WS_POPUP, 40, 40, 700, 520, NULL, NULL, k.hInstance, NULL);
            SetWindowPos(coperchio, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW | SWP_NOACTIVATE); gira(400);
        } else return 3;
        paint = mosso = clic = 0; disegna(c);
        if (!strcmp(scena, "coperta")) { gira(400); ShowWindow(coperchio, SW_HIDE); }
        GetClientRect(tela, &r); ClientToScreen(tela, &o);
        printf("HMD %d %s %ld %ld %ld %ld %s %s\n", n, scena, o.x, o.y, r.right, r.bottom, nomi[c], nomi[prima]); fflush(stdout);
        DWORD t = GetTickCount(); int fine = 0, rifatto = 0, dopo = -1;
        while (!fine && GetTickCount() - t < 45000) {
            gira(30); if (dopo < 0 && GetTickCount() - t > 900) dopo = paint;
            if (continuo) disegna(c);
            switch (risposta(argv[5], n)) {
                case 1: fine = 1; break;
                case 2: if (!rifatto) { rifatto = 1; RedrawWindow(tela, NULL, NULL, RDW_INVALIDATE | RDW_UPDATENOW); disegna(c); printf("HMDR %d\n", n); fflush(stdout); }
            }
        }
        printf("HMDF %d paint %d mosso %d clic %d%s\n", n, dopo < 0 ? paint : dopo, mosso, clic, fine ? "" : " SENZA-RISPOSTA"); fflush(stdout); prima = c;
    }
    printf("HMDI finita\n"); fflush(stdout); ExitProcess(0);
}
