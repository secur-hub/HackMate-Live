/* Finestre mosse da più fili insieme: fa succedere spesso il blocco fra la serratura delle finestre di win32u e win_data_mutex di winemac.
 *   serrature.exe MODO SECONDI [FILI]
 * misura  ogni filo ha la sua finestra: la disegna, la sposta, la ridimensiona, le cambia forma, la nasconde e la mostra
 * figlie  una finestra che cambia forma e misura, e le sue figlie mosse da altri fili
 * strati  finestre trasparenti (SetLayeredWindowAttributes e UpdateLayeredWindow) insieme a finestre normali
 * opengl  due fili disegnano con OpenGL e ogni tanto con GDI sopra, gli altri muovono finestre normali
 * nasce   finestre create e distrutte di continuo, come fa Excel all'avvio
 * forma   non cerca il blocco: due fili cambiano forma e figlie, poi si guarda da fuori che la forma rimasta sia l'ultima
 * Se un filo resta fermo 20 secondi scrive BLOCCATO, aspetta 15 secondi (si possono guardare le pile) ed esce con 3. */
#include <windows.h>
#include <GL/gl.h>
#include <stdio.h>
#include <stdlib.h>

#define MASSIMO 8
static volatile LONG giri[MASSIMO], fine, pronta;
static HWND madre, figlie[MASSIMO];
static const char *modo;

static unsigned caso(unsigned *s) { *s = *s * 1103515245u + 12345u; return (*s >> 16) & 0x7fff; }
static void messaggi(void) { MSG m; while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); } }

static void disegna(HWND w, COLORREF c)
{
    RECT r; HDC d = GetDC(w); HBRUSH b = CreateSolidBrush(c);
    GetClientRect(w, &r); FillRect(d, &r, b); DeleteObject(b); ReleaseDC(w, d);
}

static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b)
{
    if (m == WM_ERASEBKGND) { RECT r; HBRUSH h = CreateSolidBrush((COLORREF)GetWindowLongPtrW(w, GWLP_USERDATA)); GetClientRect(w, &r); FillRect((HDC)a, &r, h); DeleteObject(h); return 1; }
    return DefWindowProcW(w, m, a, b);
}

static HWND crea(DWORD ex, DWORD stile, int x, int y, int l, int h, HWND p, COLORREF c)
{
    HWND w = CreateWindowExW(ex, L"Serrature", L"Serrature", stile, x, y, l, h, p, 0, GetModuleHandleW(0), 0);
    SetWindowLongPtrW(w, GWLP_USERDATA, c); return w;
}

static void forma(HWND w, int tipo, int l, int h)
{
    HRGN r = 0;
    if (tipo == 1) r = CreateEllipticRgn(0, 0, l, h);
    if (tipo == 2) r = CreateRoundRectRgn(0, 0, l, h, 40, 40);
    SetWindowRgn(w, r, TRUE);
}

static void stratificata(HWND w, unsigned *s, int l, int h)
{
    BITMAPINFO i = {{sizeof(BITMAPINFOHEADER), l, -h, 1, 32, BI_RGB}}; void *bit; HDC d = GetDC(0), c = CreateCompatibleDC(d);
    HBITMAP b = CreateDIBSection(d, &i, DIB_RGB_COLORS, &bit, 0, 0); HGDIOBJ v = SelectObject(c, b);
    POINT z = {0, 0}, p = {40 + caso(s) % 600, 40 + caso(s) % 400}; SIZE g = {l, h}; BLENDFUNCTION f = {AC_SRC_OVER, 0, 200, AC_SRC_ALPHA};
    memset(bit, 0x80 + caso(s) % 64, l * h * 4); UpdateLayeredWindow(w, d, &p, &g, c, &z, 0, &f, ULW_ALPHA);
    SelectObject(c, v); DeleteObject(b); DeleteDC(c); ReleaseDC(0, d);
}

static DWORD WINAPI normale(void *x)
{
    int n = (int)(INT_PTR)x; unsigned s = 77 + n * 991; HWND w;
    BOOL nasce = !strcmp(modo, "nasce"), strati = !strcmp(modo, "strati") && n % 2, intera = strati && n % 4 == 3;
    DWORD ex = strati ? WS_EX_LAYERED : 0, stile = n % 2 ? WS_POPUP | WS_VISIBLE : WS_OVERLAPPEDWINDOW | WS_VISIBLE;
    w = crea(ex, stile, 60 + n * 50, 60 + n * 40, 300, 200, 0, RGB(40 * n, 90, 200));
    if (strati && !intera) SetLayeredWindowAttributes(w, 0, 200, LWA_ALPHA);
    while (!fine)
    {
        int l = 120 + caso(&s) % 500, h = 100 + caso(&s) % 300, g = giri[n];
        if (intera) stratificata(w, &s, l, h);
        else
        {
            disegna(w, RGB(caso(&s) & 255, caso(&s) & 255, 90));
            SetWindowPos(w, 0, 40 + caso(&s) % 600, 40 + caso(&s) % 400, l, h, SWP_NOZORDER | SWP_NOACTIVATE | (g % 3 ? 0 : SWP_FRAMECHANGED));
            if (g % 4 == 1) { disegna(w, RGB(200, 30, 30)); forma(w, g / 4 % 3, l, h); }
            if (g % 16 == 5) ShowWindow(w, SW_HIDE);
            if (g % 16 == 7) ShowWindow(w, SW_SHOWNOACTIVATE);
            if (strati && g % 5 == 2) SetLayeredWindowAttributes(w, 0, 100 + caso(&s) % 150, LWA_ALPHA);
        }
        if (nasce && g % 6 == 5) { DestroyWindow(w); w = crea(ex, stile, 60 + n * 50, 60 + n * 40, l, h, 0, RGB(40 * n, 90, 200)); }
        messaggi(); InterlockedIncrement(&giri[n]);
    }
    DestroyWindow(w); return 0;
}

static DWORD WINAPI opengl(void *x)
{
    PIXELFORMATDESCRIPTOR p = {sizeof(p), 1, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER, PFD_TYPE_RGBA, 24};
    int n = (int)(INT_PTR)x; unsigned s = 3 + n * 71; HWND w, f; HDC d; HGLRC c;
    if (n % 2) return normale(x);
    w = crea(0, WS_OVERLAPPEDWINDOW | WS_VISIBLE | WS_CLIPCHILDREN, 60 + n * 90, 60 + n * 60, 320, 240, 0, 0);
    f = n % 4 ? crea(0, WS_CHILD | WS_VISIBLE, 10, 10, 200, 150, w, 0) : w; d = GetDC(f);      /* uno in una finestra figlia, come i giochi con il bordo */
    if (!SetPixelFormat(d, ChoosePixelFormat(d, &p), &p) || !(c = wglCreateContext(d)) || !wglMakeCurrent(d, c)) { printf("senza OpenGL, errore %lu\n", GetLastError()); fflush(stdout); return 1; }
    while (!fine)
    {
        int g = giri[n];
        glClearColor((caso(&s) & 255) / 255.f, 0.3f, 0.5f, 1); glClear(GL_COLOR_BUFFER_BIT); SwapBuffers(d);
        if (g % 3 == 1) SetWindowPos(w, 0, 40 + caso(&s) % 600, 40 + caso(&s) % 400, 150 + caso(&s) % 400, 120 + caso(&s) % 300, SWP_NOZORDER | SWP_NOACTIVATE);
        if (g % 5 == 2) disegna(w, RGB(200, 200, 40));      /* GDI sopra: winemac nasconde la vista di OpenGL, e al prossimo SwapBuffers la rimostra */
        if (f != w && g % 7 == 3) SetWindowPos(f, 0, caso(&s) % 60, caso(&s) % 60, 60 + caso(&s) % 200, 60 + caso(&s) % 150, SWP_NOZORDER | SWP_NOACTIVATE);
        messaggi(); InterlockedIncrement(&giri[n]);
    }
    wglMakeCurrent(0, 0); wglDeleteContext(c); ReleaseDC(f, d); DestroyWindow(w); return 0;
}

static DWORD WINAPI figlia(void *x)
{
    int n = (int)(INT_PTR)x; unsigned s = 5 + n * 313; HWND w;
    while (!pronta) Sleep(5);
    w = figlie[n] = crea(0, WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS, 20 * n, 20 * n, 80, 60, madre, RGB(30, 30 * n, 220));
    while (!fine)
    {
        disegna(w, RGB(20, caso(&s) & 255, 220));
        SetWindowPos(w, 0, caso(&s) % 200, caso(&s) % 120, 40 + caso(&s) % 160, 30 + caso(&s) % 100, SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        messaggi(); InterlockedIncrement(&giri[n]);
    }
    DestroyWindow(w); return 0;
}

static DWORD WINAPI madre_fa(void *x)
{
    unsigned s = 9; (void)x;
    madre = crea(0, WS_OVERLAPPEDWINDOW | WS_VISIBLE | WS_CLIPCHILDREN, 100, 100, 500, 350, 0, RGB(180, 180, 40)); pronta = 1;
    while (!fine)
    {
        int l = 250 + caso(&s) % 400, h = 200 + caso(&s) % 250, g = giri[0];
        disegna(madre, RGB(180, caso(&s) & 255, 40));
        if (g % 2) SetWindowPos(madre, 0, 50 + caso(&s) % 500, 50 + caso(&s) % 300, l, h, SWP_NOZORDER | SWP_NOACTIVATE);
        else forma(madre, g / 2 % 3, l, h);
        messaggi(); InterlockedIncrement(&giri[0]);
    }
    Sleep(300); messaggi(); DestroyWindow(madre); return 0;
}

/* la finestra rossa, 400 per 300, tagliata a metà in un modo sempre diverso mentre un altro filo muove una figlia; sotto, tutto verde */
static DWORD WINAPI forma_finale(void *x)
{
    static const char *nomi[] = {"sinistra", "destra", "alto", "basso"}; static const RECT meta[] = {{0,0,200,300},{200,0,400,300},{0,0,400,150},{0,150,400,300}};
    unsigned s = GetTickCount(); HWND sotto; int k, quante = (int)(INT_PTR)x;
    sotto = crea(WS_EX_TOPMOST, WS_POPUP | WS_VISIBLE, 150, 150, 600, 500, 0, RGB(0, 200, 0)); disegna(sotto, RGB(0, 200, 0));
    madre = crea(WS_EX_TOPMOST, WS_POPUP | WS_VISIBLE, 250, 250, 400, 300, 0, RGB(220, 0, 0)); pronta = 1;
    for (k = 1; k <= quante && !fine; k++)
    {
        unsigned i, m = 0, giro = 60 + caso(&s) % 60; char nome[64]; FILE *f; HRGN r;
        pronta = 1;
        for (i = 0; i < giro; i++)
        {
            disegna(madre, RGB(220, 0, 0)); m = caso(&s) % 4; r = CreateRectRgnIndirect(&meta[m]);
            SetWindowRgn(madre, r, TRUE); if (i % 3 == 0) messaggi(); InterlockedIncrement(&giri[0]);
        }
        pronta = 2; while (pronta == 2 && !fine) { messaggi(); Sleep(1); }      /* l'altro filo si ferma e toglie la figlia */
        for (i = 0; i < 40; i++) { messaggi(); Sleep(10); }
        printf("FORMA %d %s\n", k, nomi[m]); fflush(stdout); sprintf(nome, "visto-%d", k);
        for (i = 0; i < 1500 && !(f = fopen(nome, "r")); i++) { messaggi(); Sleep(10); InterlockedIncrement(&giri[0]); InterlockedIncrement(&giri[1]); }
        if (f) fclose(f);
    }
    fine = 1; DestroyWindow(madre); DestroyWindow(sotto); return 0;
}

static DWORD WINAPI forma_disturbo(void *x)
{
    unsigned s = 31; HWND w = 0; (void)x;
    while (!fine)
    {
        if (pronta == 2) { if (w) DestroyWindow(w); w = 0; pronta = 3; }
        if (pronta != 1) { messaggi(); Sleep(2); continue; }
        if (!w) w = crea(0, WS_CHILD | WS_VISIBLE, 10, 10, 50, 50, madre, RGB(220, 0, 0));
        SetWindowPos(w, 0, caso(&s) % 300, caso(&s) % 200, 20 + caso(&s) % 90, 20 + caso(&s) % 90, SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        messaggi(); InterlockedIncrement(&giri[1]);
    }
    return 0;
}

int main(int argc, char **argv)
{
    WNDCLASSW c = {0}; int secondi, fili, i, j, t, fermo = 0; LONG prima[MASSIMO] = {0}, totale = 0; HANDLE h[MASSIMO];
    if (argc < 3) return 2;
    modo = argv[1]; secondi = atoi(argv[2]); fili = argc > 3 ? atoi(argv[3]) : 4; if (fili > MASSIMO) fili = MASSIMO;
    c.lpfnWndProc = proc; c.hInstance = GetModuleHandleW(0); c.lpszClassName = L"Serrature"; c.hCursor = LoadCursorW(0, (LPCWSTR)IDC_ARROW); RegisterClassW(&c);
    if (!strcmp(modo, "forma")) fili = 2;
    for (i = 0; i < fili; i++)
    {
        LPTHREAD_START_ROUTINE f = normale; void *a = (void *)(INT_PTR)i;
        if (!strcmp(modo, "opengl")) f = opengl;
        if (!strcmp(modo, "figlie")) f = i ? figlia : madre_fa;
        if (!strcmp(modo, "forma")) { f = i ? forma_disturbo : forma_finale; a = (void *)(INT_PTR)secondi; }
        h[i] = CreateThread(0, 0, f, a, 0, 0);
    }
    for (t = 0; !fine && (t < secondi * 4 || !strcmp(modo, "forma")); t++)
    {
        Sleep(250);
        for (j = 1, i = 0; i < fili; i++) { if (giri[i] != prima[i]) j = 0; prima[i] = giri[i]; }
        fermo = j ? fermo + 1 : 0;
        if (fermo == 80)
        {
            for (i = 0; i < fili; i++) totale += giri[i];
            printf("BLOCCATO %s dopo %ld giri, %.0f s, %d bit\n", modo, totale, t / 4.0 - 20, (int)sizeof(void *) * 8); fflush(stdout);
            Sleep(15000); TerminateProcess(GetCurrentProcess(), 3);
        }
    }
    fine = 1;
    for (i = 0; i < fili; i++) if (WaitForSingleObject(h[i], 20000)) { printf("BLOCCATO %s alla fine\n", modo); fflush(stdout); Sleep(15000); TerminateProcess(GetCurrentProcess(), 3); }
    for (i = 0; i < fili; i++) totale += giri[i];
    printf("FINITO %s, %ld giri in %d s, %d bit\n", modo, totale, t / 4, (int)sizeof(void *) * 8); fflush(stdout);
    return 0;
}
