/* Prova di Wine: un processo (B) disegna dentro la finestra di un altro (A), come fa la finestra di accesso di Office.
 *   due.exe A CARTELLA secondi modo...    A apre la finestra, avvia B e a ogni passo scrive CARTELLA/fase-N.txt
 *   due.exe V CARTELLA                    velocità delle finestre normali, in un solo processo
 *   due.exe B modo HWND x y w h           il processo che disegna (lo avvia A)
 * Ogni fase: nome, larghezza e altezza della finestra, punti attesi (magenta, blu, giallo). Chi conta i punti da fuori
 * scrive visto-N.txt; se secondi > 0 (simulatore) non si aspetta nessuno, si resta fermi quei secondi.
 * Fondo verde: dice a chi conta che sta guardando la finestra giusta. */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <d3d9.h>
#include <d3d11.h>
#include <GL/gl.h>
#include <stdio.h>

#define MAGENTA RGB(255, 0, 255)
#define BLU     RGB(0, 0, 255)
#define GIALLO  RGB(255, 255, 0)
#define VERDE   RGB(0, 170, 0)
#define WM_COLORE (WM_APP + 1)   /* wparam: colore */
#define WM_CORSA  (WM_APP + 2)   /* disegna più in fretta che puoi per 2 secondi */

struct comune { LONG quadri, corsa, pronto, errore; };
static struct comune *com;
static char cartella[MAX_PATH];
static int fase, attesa_fissa, X, Y, W, H, LARGO = 800, ALTO = 600;
static HWND finestra;

static void apri_comune(void)
{
    HANDLE m = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, sizeof(*com), "hml-due");
    com = MapViewOfFile(m, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(*com));
}

/* ---- B: chi disegna ---- */
static COLORREF colore = MAGENTA;
static const char *modo;
static HWND disegno;            /* dove si disegna */
static int tutto = 1;           /* 0: solo il rettangolo X Y W H */
static HDC gl_dc; static HGLRC gl_rc;
static IDirect3DDevice9 *d9;
static ID3D11Device *d11; static ID3D11DeviceContext *c11; static IDXGISwapChain *sc; static ID3D11RenderTargetView *rtv;

static int prepara(HWND h)
{
    if (!strncmp(modo, "gl", 2)) {
        PIXELFORMATDESCRIPTOR p = {sizeof(p), 1, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER, PFD_TYPE_RGBA, 32};
        int f; gl_dc = GetDC(h); f = ChoosePixelFormat(gl_dc, &p);
        if (!f) return 10;
        if (!SetPixelFormat(gl_dc, f, &p)) return 11;
        if (!(gl_rc = wglCreateContext(gl_dc))) return 12;
        if (!wglMakeCurrent(gl_dc, gl_rc)) return 13;
        BOOL (WINAPI *intervallo)(int) = (void *)wglGetProcAddress("wglSwapIntervalEXT");
        if (intervallo) intervallo(0);
    } else if (!strncmp(modo, "d3d9", 4)) {
        IDirect3D9 *d = Direct3DCreate9(D3D_SDK_VERSION); HRESULT r;
        D3DPRESENT_PARAMETERS p = {0};
        if (!d) return 20;
        p.Windowed = TRUE; p.SwapEffect = D3DSWAPEFFECT_DISCARD; p.BackBufferFormat = D3DFMT_X8R8G8B8;
        p.hDeviceWindow = h; p.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
        r = IDirect3D9_CreateDevice(d, 0, D3DDEVTYPE_HAL, h, D3DCREATE_HARDWARE_VERTEXPROCESSING, &p, &d9);
        if (FAILED(r)) return (int)r;
    } else if (!strncmp(modo, "d3d11", 5)) {
        DXGI_SWAP_CHAIN_DESC s = {0}; ID3D11Texture2D *t; HRESULT r;
        s.BufferCount = 1; s.BufferDesc.Width = W; s.BufferDesc.Height = H; s.BufferDesc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        s.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; s.OutputWindow = h; s.SampleDesc.Count = 1; s.Windowed = TRUE;
        r = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &s, &sc, &d11, NULL, &c11);
        if (FAILED(r)) return (int)r;
        IDXGISwapChain_GetBuffer(sc, 0, &IID_ID3D11Texture2D, (void **)&t);
        ID3D11Device_CreateRenderTargetView(d11, (ID3D11Resource *)t, NULL, &rtv);
    }
    return 0;
}

static void gdi(HDC dc)
{
    RECT r; if (tutto) GetClientRect(disegno, &r); else SetRect(&r, X, Y, X + W, Y + H);
    int w = r.right - r.left, h = r.bottom - r.top;
    if (strstr(modo, "bitblt")) {   /* come la parte senza scheda video di WebView2: i punti sono già in memoria */
        BITMAPINFO bi = {{sizeof(bi.bmiHeader), w, -h, 1, 32, BI_RGB}}; DWORD *p; int i;
        HDC m = CreateCompatibleDC(dc); HBITMAP b = CreateDIBSection(dc, &bi, 0, (void **)&p, 0, 0);
        DWORD c = GetRValue(colore) << 16 | GetGValue(colore) << 8 | GetBValue(colore);
        if (b) {
            for (i = 0; i < w * h; i++) p[i] = c;
            HGDIOBJ v = SelectObject(m, b); BitBlt(dc, r.left, r.top, w, h, m, 0, 0, SRCCOPY); SelectObject(m, v); DeleteObject(b);
        }
        DeleteDC(m);
    } else {                        /* quattro pezzi: si controlla anche che si sommino */
        HBRUSH b = CreateSolidBrush(colore); int i;
        for (i = 0; i < 4; i++) {
            RECT q = {r.left + (i & 1) * (w / 2), r.top + (i >> 1) * (h / 2), (i & 1) ? r.right : r.left + w / 2, (i >> 1) ? r.bottom : r.top + h / 2};
            FillRect(dc, &q, b);
        }
        DeleteObject(b);
    }
}

static void quadro(HDC dc)
{
    float c[4] = {GetRValue(colore) / 255.f, GetGValue(colore) / 255.f, GetBValue(colore) / 255.f, 1};
    if (gl_rc) { glClearColor(c[0], c[1], c[2], 1); glClear(GL_COLOR_BUFFER_BIT); SwapBuffers(gl_dc); }
    else if (d9) { IDirect3DDevice9_Clear(d9, 0, NULL, D3DCLEAR_TARGET, D3DCOLOR_XRGB(GetRValue(colore), GetGValue(colore), GetBValue(colore)), 1, 0);
                   IDirect3DDevice9_Present(d9, NULL, NULL, NULL, NULL); }
    else if (sc) { ID3D11DeviceContext_OMSetRenderTargets(c11, 1, &rtv, NULL); ID3D11DeviceContext_ClearRenderTargetView(c11, rtv, c); IDXGISwapChain_Present(sc, 0, 0); }
    else if (dc) gdi(dc);
    else { HDC d = GetDC(disegno); gdi(d); ReleaseDC(disegno, d); }
    InterlockedIncrement(&com->quadri);
}

static LRESULT CALLBACK proc_b(HWND h, UINT m, WPARAM w, LPARAM l)
{
    switch (m) {
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: { PAINTSTRUCT p; HDC dc = BeginPaint(h, &p); if (disegno && com->pronto) quadro(dc); EndPaint(h, &p); return 0; }
    case WM_COLORE: colore = (COLORREF)w; if (disegno) quadro(0); return 0;
    case WM_TIMER: if (disegno) quadro(0); return 0;
    case WM_CORSA: if (disegno) {
        LONG q = com->quadri; DWORD t = GetTickCount();
        while (GetTickCount() - t < 2000) quadro(0);
        com->corsa = (com->quadri - q) / 2; } return 0;
    }
    return DefWindowProcA(h, m, w, l);
}

static void messaggi(int ms)
{
    DWORD fine = GetTickCount() + ms; MSG m; int r;
    while ((r = (int)(fine - GetTickCount())) > 0) {
        MsgWaitForMultipleObjects(0, NULL, FALSE, r, QS_ALLINPUT);
        while (PeekMessageA(&m, 0, 0, 0, PM_REMOVE)) { if (m.message == WM_QUIT) ExitProcess(0); TranslateMessage(&m); DispatchMessageA(&m); }
    }
}

static HANDLE avvia(const char *arg)
{
    char me[MAX_PATH], riga[1024]; STARTUPINFOA s = {sizeof(s)}; PROCESS_INFORMATION p;
    GetModuleFileNameA(NULL, me, sizeof(me)); sprintf(riga, "\"%s\" %s", me, arg);
    if (!CreateProcessA(NULL, riga, NULL, NULL, FALSE, 0, NULL, NULL, &s, &p)) return 0;
    CloseHandle(p.hThread); return p.hProcess;
}

static int ruolo_b(char **v)
{
    HWND padre = (HWND)(LONG_PTR)strtol(v[1], NULL, 16), h; char arg[200];
    WNDCLASSA c = {CS_OWNDC, proc_b, 0, 0, GetModuleHandleA(NULL), 0, LoadCursorA(0, (char *)IDC_ARROW), 0, 0, "HmlDueB"};
    modo = v[0]; X = atoi(v[2]); Y = atoi(v[3]); W = atoi(v[4]); H = atoi(v[5]);
    if (!strncmp(modo, "gdi", 3)) c.style = 0;
    RegisterClassA(&c);
    if (strstr(modo, "-top")) {              /* disegna direttamente nella finestra principale dell'altro */
        h = CreateWindowA("HmlDueB", "", WS_POPUP, 0, 0, 10, 10, 0, 0, 0, 0); disegno = padre; tutto = 0;
    } else if (strstr(modo, "-adotta")) {    /* nasce per conto suo e poi viene messa dentro l'altra */
        h = CreateWindowA("HmlDueB", "", WS_POPUP | WS_VISIBLE, 10, 10, W, H, 0, 0, 0, 0); disegno = h;
    } else h = CreateWindowA("HmlDueB", "", WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | WS_CLIPCHILDREN, X, Y, W, H, padre, 0, 0, 0);
    if (!h) { com->errore = 1000 + GetLastError(); com->pronto = 1; return 1; }
    if (strstr(modo, "-nipote")) {           /* tre processi: A contiene B, che contiene chi disegna */
        sprintf(arg, "B %.*s %x 0 0 %d %d", (int)strcspn(modo, "-"), modo, (UINT)(LONG_PTR)h, W, H); avvia(arg);
        messaggi(3600000); return 0;
    }
    if (!disegno) disegno = h;
    if ((com->errore = prepara(disegno))) { com->pronto = 1; return 1; }
    if (strstr(modo, "-adotta")) {
        quadro(0); messaggi(500);
        SetWindowLongA(h, GWL_STYLE, WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS); SetParent(h, padre);
        SetWindowPos(h, 0, X, Y, W, H, SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE);
    }
    InterlockedExchange(&com->pronto, 1);
    quadro(0);
    /* la grafica GDI resta ferma (deve sopravvivere da sola), il resto va a 20 quadri al secondo */
    if (strncmp(modo, "gdi", 3)) SetTimer(h, 1, 50, NULL);
    while (IsWindow(disegno)) messaggi(200);   /* se chi lo contiene sparisce, si chiude anche lui */
    return 0;
}

/* ---- A: la finestra che contiene ---- */
static LRESULT CALLBACK proc_a(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_ERASEBKGND) {
        RECT r; HBRUSH b = CreateSolidBrush(GetWindowLongA(h, GWL_STYLE) & WS_CHILD ? GIALLO : VERDE);
        GetClientRect(h, &r); FillRect((HDC)w, &r, b); DeleteObject(b); return 1;
    }
    return DefWindowProcA(h, m, w, l);
}

static void passo(const char *m, const char *nome, int magenta, int blu, int giallo)
{
    char f[MAX_PATH + 20], g[MAX_PATH + 20]; FILE *o; int i;
    messaggi(700); fase++;
    sprintf(f, "%s/fase.tmp", cartella); sprintf(g, "%s/fase-%d.txt", cartella, fase);
    if ((o = fopen(f, "w"))) { fprintf(o, "%s %s %d %d %d %d %d\n", m, nome, LARGO, ALTO, magenta, blu, giallo); fclose(o); }
    MoveFileA(f, g);
    printf("HMLF %d %s %s %d %d %d %d %d\n", fase, m, nome, LARGO, ALTO, magenta, blu, giallo); fflush(stdout);
    if (attesa_fissa) { messaggi(attesa_fissa * 1000); return; }
    sprintf(g, "%s/visto-%d.txt", cartella, fase);
    for (i = 0; i < 300 && GetFileAttributesA(g) == INVALID_FILE_ATTRIBUTES; i++) messaggi(100);
}

static BOOL CALLBACK a_tutti(HWND h, LPARAM l) { PostMessageA(h, (UINT)l, l == WM_COLORE ? (WPARAM)colore : 0, 0); return TRUE; }
static void comanda(UINT m, COLORREF c) { colore = c; EnumChildWindows(finestra, a_tutti, m); }

static void una_prova(const char *m)
{
    char arg[200]; HANDLE b; HWND figlia = 0, gialla; int i, top = strstr(m, "-top") != NULL; LONG q;
    LARGO = 800; ALTO = 600; memset(com, 0, sizeof(*com));
    finestra = CreateWindowExA(WS_EX_TOPMOST, "HmlDueA", "HML due", WS_POPUP | WS_VISIBLE | WS_CLIPCHILDREN, 60, 60, LARGO, ALTO, 0, 0, 0, 0);
    messaggi(300);
    sprintf(arg, "B %s %x 100 100 300 200", m, (UINT)(LONG_PTR)finestra);
    b = avvia(arg);
    for (i = 0; i < 300 && !com->pronto; i++) messaggi(100);
    if (!com->pronto || com->errore) { printf("HMLR %s non-parte %x\n", m, (UINT)com->errore); fflush(stdout); goto fine; }
    messaggi(500);
    passo(m, "ferma", !strcmp(m, "d3d11-top") ? 480000 : 60000, 0, 0);
    if (top) {      /* A ridipinge la sua finestra, poi B ci disegna ancora: non deve tornare niente di vecchio */
        if (!strcmp(m, "gdi-top")) {
            InvalidateRect(finestra, NULL, TRUE); UpdateWindow(finestra); passo(m, "ridipinta", 0, 0, 0);
            PostMessageA(FindWindowA("HmlDueB", NULL), WM_COLORE, BLU, 0); passo(m, "colore", 0, 60000, 0);
        }
        goto fine;
    }
    figlia = GetWindow(finestra, GW_CHILD);
    if (!figlia) { printf("HMLR %s senza-figlia\n", m); goto fine; }
    comanda(WM_COLORE, BLU); passo(m, "colore", 0, 60000, 0);
    comanda(WM_COLORE, MAGENTA);
    SetWindowPos(figlia, 0, 300, 250, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE); passo(m, "spostata", 60000, 0, 0);
    if (!strstr(m, "-nipote")) {
        SetWindowPos(figlia, 0, 200, 200, 400, 250, SWP_NOZORDER | SWP_NOACTIVATE); passo(m, "ingrandita", 100000, 0, 0);
    } else SetWindowPos(figlia, 0, 200, 200, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    i = strstr(m, "-nipote") ? 60000 : 100000;
    gialla = CreateWindowA("HmlDueA", "", WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS, 250, 250, 100, 100, finestra, 0, 0, 0);
    SetWindowPos(gialla, HWND_TOP, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE); passo(m, "coperta", i - 10000, 0, 10000);
    DestroyWindow(gialla); passo(m, "scoperta", i, 0, 0);
    LARGO = 900; ALTO = 650; SetWindowPos(finestra, 0, 90, 80, LARGO, ALTO, SWP_NOZORDER | SWP_NOACTIVATE); passo(m, "contenitore", i, 0, 0);
    /* A non risponde per 3 secondi: B deve continuare, e alla fine si deve vedere l'ultimo colore */
    q = com->quadri; comanda(WM_COLORE, BLU); comanda(WM_CORSA, BLU); Sleep(3000); q = com->quadri - q;
    printf("HMLR %s quadri-con-A-bloccata %d\n", m, (int)q); fflush(stdout);
    passo(m, "ripresa", 0, i, 0);
    com->corsa = 0; comanda(WM_CORSA, BLU); for (i = 0; i < 80 && !com->corsa; i++) messaggi(100);
    printf("HMLR %s quadri-al-secondo %d\n", m, (int)com->corsa); fflush(stdout);
    TerminateProcess(b, 0); WaitForSingleObject(b, 5000); CloseHandle(b); b = 0; passo(m, "chiusa", 0, 0, 0);
    printf("HMLR %s figlia-dopo-la-chiusura %d\n", m, IsWindow(figlia)); fflush(stdout);
fine:
    if (b) { TerminateProcess(b, 0); CloseHandle(b); }
    /* il terzo processo, se c'è, non ha più finestre: si chiude da sé quando gli arriva la fine */
    DestroyWindow(finestra); messaggi(200);
}

static void velocita(void)
{
    static const char *nomi[] = {"gdi", "gdi-bitblt", "gl"}; int i, n; DWORD t; HWND h;
    WNDCLASSA c = {CS_OWNDC, proc_b, 0, 0, GetModuleHandleA(NULL), 0, 0, 0, 0, "HmlDueB"}; RegisterClassA(&c);
    for (i = 0; i < 3; i++) {
        modo = nomi[i]; W = 640; H = 480;
        h = CreateWindowExA(WS_EX_TOPMOST, "HmlDueB", "", WS_POPUP | WS_VISIBLE, 60, 60, W, H, 0, 0, 0, 0); disegno = h; com->pronto = 1;
        messaggi(300);
        if (prepara(h)) { printf("HMLR normale %s non-parte\n", modo); continue; }
        t = GetTickCount(); for (n = 0; GetTickCount() - t < 4000; n++) { quadro(0); if (!(n & 15)) messaggi(1); }
        printf("HMLR normale %s quadri-al-secondo %d\n", modo, n / 4); fflush(stdout);
        if (gl_rc) { wglMakeCurrent(0, 0); wglDeleteContext(gl_rc); gl_rc = 0; }
        DestroyWindow(h);
    }
    modo = "gdi"; h = CreateWindowExA(WS_EX_TOPMOST, "HmlDueA", "", WS_POPUP | WS_VISIBLE | WS_CLIPCHILDREN, 60, 60, 640, 480, 0, 0, 0, 0);
    disegno = CreateWindowA("HmlDueA", "", WS_CHILD | WS_VISIBLE, 0, 0, 200, 200, h, 0, 0, 0); messaggi(300);
    t = GetTickCount(); for (n = 0; GetTickCount() - t < 4000; n++) { SetWindowPos(disegno, 0, n % 400, n % 200, 200, 200, SWP_NOZORDER | SWP_NOACTIVATE); if (!(n & 15)) messaggi(1); }
    printf("HMLR normale spostamenti-al-secondo %d\n", n / 4); fflush(stdout); DestroyWindow(h);
}

int main(int n, char **v)
{
    WNDCLASSA c = {0, proc_a, 0, 0, GetModuleHandleA(NULL), 0, 0, 0, 0, "HmlDueA"}; int i;
    c.hCursor = LoadCursorA(0, (char *)IDC_ARROW);
    apri_comune();
    if (n >= 8 && v[1][0] == 'B') return ruolo_b(v + 2);
    RegisterClassA(&c);
    if (n >= 3 && v[1][0] == 'V') { velocita(); return 0; }
    if (n < 5 || v[1][0] != 'A') return 2;
    strcpy(cartella, v[2]); attesa_fissa = atoi(v[3]);
    for (i = 4; i < n; i++) una_prova(v[i]);
    fase++; { char f[MAX_PATH + 20]; FILE *o; sprintf(f, "%s/fine.txt", cartella); if ((o = fopen(f, "w"))) fclose(o); }
    printf("HMLR finito\n"); fflush(stdout);
    return 0;
}
