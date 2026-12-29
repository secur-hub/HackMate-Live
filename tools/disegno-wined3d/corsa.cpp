// Quanto spesso si perde un fotogramma copiato se la finestra cambia di nuovo misura mentre viene presentato.
// Sta al posto di blocco.exe: il modo «copia» diventa questo, il resto è quello di blocco.cpp.
// Ogni caso: misura nuova, un solo fotogramma copiato, e dopo N millesimi un'altra misura più grande di 40x30, senza ridisegnare.
// HMLU dà la misura di mezzo: fuori di lì non c'è niente da vedere. «dN» = N millesimi, d400 fa da confronto.
// Con RIDISEGNA il programma si comporta come uno normale: a ogni WM_PAINT ripresenta lo stesso fotogramma.
#ifndef RIDISEGNA
#define RIDISEGNA 0
#endif
#define main principale
#include "blocco.cpp"
#undef main
static volatile LONG caso;
static LRESULT CALLBACK ridisegna(HWND w, UINT m, WPARAM p, LPARAM l) { if (m == WM_PAINT) SetEvent(v_posata); return procedura(w, m, p, l); }
static void m_corsa() {
    static const int mw[] = {800, 640, 720}, mh[] = {600, 480, 540}, ritardi[] = {0, 2, 5, 10, 20, 50, 400}; static const char *const nomi[] = {"magenta", "blu", "giallo", "verde"};
    static const float tinte[4][4] = {{1, 0, 1, 1}, {0, 0, 1, 1}, {1, 1, 0, 1}, {0, 1, 0, 1}};
    static int casi = getenv("HML_CASI") ? atoi(getenv("HML_CASI")) : 14; W1 = finestra(60, 60, 600, 400, WS_POPUP | WS_VISIBLE); smaltisci(); v_posata = CreateEventW(0, 0, 0, 0); v_fatto = CreateEventW(0, 0, 0, 0);
    HANDLE h = parti([](void *) -> DWORD { sono("disegno"); Dis s; dispositivo(s); IDXGISwapChain1 *x = catena(s, W1); Tempi t = {}; presenta(s, x, 0, 0, t); ID3D11Texture2D *pronte[4], *b;
        for (int i = 0; i < 4; i++) { pronte[i] = tela(s, 600, 400, 0); ID3D11RenderTargetView *v; BENE(s.d->CreateRenderTargetView(pronte[i], NULL, &v)); s.c->ClearRenderTargetView(v, tinte[i]); v->Release(); }
        s.c->Flush(); SetEvent(v_fatto);
        for (int g = 0; RIDISEGNA || g < casi; g++) {
            io->che = "riposo"; WaitForSingleObject(v_posata, INFINITE); double a = ora(); FA("disegno"); BENE(x->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&b)); s.c->CopySubresourceRegion(b, 0, 0, 0, 0, pronte[(RIDISEGNA ? caso : g) % 4], 0, NULL); b->Release();
            FA("Present"); x->Present(0, 0); FA("Flush"); s.c->Flush(); segna(t, a); io->che = "riposo"; SetEvent(v_fatto);
        } scrivi("disegno", t); return 0; }, NULL);
    auto attendi = [](HANDLE e) { io->che = "riposo"; while (MsgWaitForMultipleObjects(1, &e, FALSE, INFINITE, QS_ALLINPUT) != WAIT_OBJECT_0) smaltisci(); }; attendi(v_fatto); if (RIDISEGNA) SetWindowLongPtrW(W1, GWLP_WNDPROC, (LONG_PTR)ridisegna);
    for (int g = 0; g < casi; g++) {
        for (double a = ora(); ora() - a < 400;) { io->che = "riposo"; smaltisci(); Sleep(20); }
        caso = g; ResetEvent(v_fatto); int k = g % 3, r = ritardi[g % 7]; fprintf(stderr, "CASO %d d%d\n", g, r); fflush(stderr); FA("SetWindowPos"); SetWindowPos(W1, NULL, 60, 60, mw[k], mh[k], SWP_NOZORDER | SWP_NOACTIVATE); SetEvent(v_posata);
        for (double a = ora(); ora() - a < r;) if (r > 100) { smaltisci(); Sleep(5); }
        FA("SetWindowPos"); SetWindowPos(W1, NULL, 60, 60, mw[k] + 40, mh[k] + 30, SWP_NOZORDER | SWP_NOACTIVATE); attendi(v_fatto);
        printf("HMLU %d d%d %d %d %s\n", g, r, mw[k], mh[k], nomi[g % 4]); for (double a = ora(); ora() - a < 6000;) { io->che = "riposo"; smaltisci(); Sleep(20); }
    }
    if (!RIDISEGNA) aspetta(&h, 1);
}
int main(int n, char **v) {
    if (n < 2 || strcmp(v[1], "copia")) return principale(n, v);
    setvbuf(stdout, NULL, _IONBF, 0); SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX); QueryPerformanceFrequency(&freq);
    modo = "copia"; sono("finestra"); parti(guardiano, NULL); double a = ora(); m_corsa(); printf("FINE copia in %.1f s\n", (ora() - a) / 1000); TerminateProcess(GetCurrentProcess(), 0);
}
