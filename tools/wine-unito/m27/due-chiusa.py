"""La prova delle finestre (due.c del ramo prova/wine-finestre) con più notizie sulla fase «chiusa», senza cambiare che cosa si prova:
quanto ci mette il programma a finire, quante volte A ridipinge lo sfondo e che colore ha dentro Wine il punto dove c'era la figlia.
Così, se da fuori si vede ancora la figlia, si sa se è Wine che non ha ridipinto o lo schermo che non è aggiornato."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
t = open(sys.argv[1], encoding="utf-8").read()
for a, b in (
    ("/* ---- A: la finestra che contiene ---- */", "/* ---- A: la finestra che contiene ---- */\nstatic int sfondi;"),
    ("    if (m == WM_ERASEBKGND) {\n        RECT r; HBRUSH b = CreateSolidBrush(GetWindowLongA(h", "    if (m == WM_ERASEBKGND) {\n        RECT r; HBRUSH b = CreateSolidBrush(GetWindowLongA(h"),
    ("GetClientRect(h, &r); FillRect((HDC)w, &r, b);", "sfondi++; GetClientRect(h, &r); FillRect((HDC)w, &r, b);"),
    ('TerminateProcess(b, 0); WaitForSingleObject(b, 5000); CloseHandle(b); b = 0; passo(m, "chiusa", 0, 0, 0);',
     '''{ DWORD t = GetTickCount(), w; HDC d; COLORREF p1, p2; int s = sfondi, c;
      TerminateProcess(b, 0); w = WaitForSingleObject(b, 5000); t = GetTickCount() - t; CloseHandle(b); b = 0; c = IsWindow(figlia);
      messaggi(300); d = GetDC(finestra); p1 = GetPixel(d, 300, 300); ReleaseDC(finestra, d);
      passo(m, "chiusa", 0, 0, 0);
      d = GetDC(finestra); p2 = GetPixel(d, 300, 300); ReleaseDC(finestra, d);
      printf("HMLR %s dentro-dopo-la-chiusura attesa %u in %u ms, figlia %d, sfondi %d, punto %06x poi %06x\\n", m, (UINT)w, (UINT)t, c, sfondi - s, (UINT)p1, (UINT)p2); fflush(stdout); }'''),
):
    if t.count(a) != 1: sys.exit(f"due.c è cambiato: {a[:60]!r} c'è {t.count(a)} volte")
    t = t.replace(a, b)
print(t)
