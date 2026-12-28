// Una finestra di Windows tutta magenta, sopra le altre, per 40 secondi (o quelli scritti dopo il nome): da fuori si contano i punti magenta.
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b) {
    if (m == WM_PAINT) { PAINTSTRUCT p; HDC c = BeginPaint(w, &p); RECT r; GetClientRect(w, &r); HBRUSH h = CreateSolidBrush(RGB(255, 0, 255)); FillRect(c, &r, h); DeleteObject(h); EndPaint(w, &p); return 0; }
    return DefWindowProcA(w, m, a, b);
}
int main(int argc, char **argv) {
    WNDCLASSA k = {.lpfnWndProc = proc, .hInstance = GetModuleHandleA(NULL), .lpszClassName = "hml", .hCursor = LoadCursorA(NULL, (LPCSTR)IDC_ARROW)};
    if (!RegisterClassA(&k)) { printf("NO classe %lu\n", GetLastError()); return 1; }
    printf("schermo %dx%d\n", GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    HWND w = CreateWindowExA(WS_EX_TOPMOST, "hml", "HackMate prova", WS_POPUP | WS_VISIBLE, 60, 60, 700, 450, NULL, NULL, k.hInstance, NULL);
    if (!w) { printf("NO finestra %lu\n", GetLastError()); return 1; }
    printf("driver finestre: %s\n", GetModuleHandleA("winemac.drv") ? "winemac" : "nessuno"); fflush(stdout);
    SetForegroundWindow(w); DWORD fine = GetTickCount() + (argc > 1 ? atoi(argv[1]) : 40) * 1000; MSG m; int messaggi = 0;
    while (GetTickCount() < fine) { while (PeekMessageA(&m, NULL, 0, 0, PM_REMOVE)) { messaggi++; DispatchMessageA(&m); } Sleep(20); }
    HDC c = GetDC(w); COLORREF x = GetPixel(c, 200, 200); ReleaseDC(w, c);
    printf("messaggi %d, punto %06lx, %d bit\n", messaggi, (unsigned long)x, (int)sizeof(void *) * 8);
    return x == RGB(255, 0, 255) ? 0 : 2;
}
