// Usare Office da fuori, come farebbe una persona o un altro programma. Niente account, niente risposte alla finestra della privacy.
//   uso finestra CLASSE | menu X Y | clicca X Y | file (Alt+F) | esc | quante CLASSE | attiva CLASSE | viva CLASSE
//   uso word|excel|powerpoint   apre il programma con la sua automazione (documentata da Microsoft): documenti, PDF, salva con nome, appunti
#include <windows.h>
#include <ole2.h>
#include <oleauto.h>
#include <stdio.h>
#include <string>
#include <vector>
typedef std::vector<VARIANT> Lista;
static DWORD partenza = GetTickCount();
// Dice sempre dopo quanto, e quando non riesce se in quel momento una finestra di dialogo di Office teneva fermo il programma
static void dice(const char *cosa, bool ok, const std::string &nota = "")
{
    HWND h = ok ? NULL : FindWindowW(L"NUIDialog", NULL); char p[90]; sprintf(p, " (dopo %lu s%s)", (unsigned long)((GetTickCount() - partenza) / 1000), ok ? "" : h && IsWindowVisible(h) ? ", finestra di dialogo aperta" : ", finestra di dialogo assente");
    printf("USO %s: %s%s%s%s\n", cosa, ok ? "si" : "no", nota.empty() ? "" : ", ", nota.c_str(), p); fflush(stdout); OutputDebugStringA((std::string("HMLSEGNO dopo ") + cosa).c_str());
}
static std::string utf(const WCHAR *w) { char b[600] = ""; if (w) WideCharToMultiByte(CP_UTF8, 0, w, -1, b, 599, 0, 0); for (char *p = b; *p; p++) if (*p == '\r' || *p == '\n') *p = ' '; return b; }
static std::string num(long long n) { char b[40]; sprintf(b, "%lld", n); return b; }

// --- automazione
static std::string errore;
static VARIANT V(const WCHAR *s) { VARIANT v; VariantInit(&v); v.vt = VT_BSTR; v.bstrVal = SysAllocString(s); return v; }
static VARIANT V(long n) { VARIANT v; VariantInit(&v); v.vt = VT_I4; v.lVal = n; return v; }
static bool chiama(IDispatch *d, WORD tipo, const WCHAR *nome, Lista a, VARIANT *esce)
{
    VARIANT tmp; VariantInit(&tmp); if (esce) VariantInit(esce); errore = "";
    if (!d) { errore = "oggetto mancante"; return false; }
    DISPID id, metti = DISPID_PROPERTYPUT; LPOLESTR n = (LPOLESTR)nome; HRESULT hr = d->GetIDsOfNames(IID_NULL, &n, 1, LOCALE_USER_DEFAULT, &id);
    if (SUCCEEDED(hr))
    {
        Lista r(a.rbegin(), a.rend()); DISPPARAMS p = { r.empty() ? NULL : &r[0], NULL, (UINT)r.size(), 0 }; EXCEPINFO e = {}; UINT k = 0;
        if (tipo == DISPATCH_PROPERTYPUT) { p.rgdispidNamedArgs = &metti; p.cNamedArgs = 1; }
        for (int i = 0; i < 40; i++)      // Office risponde «occupato» mentre si apre
        {
            hr = d->Invoke(id, IID_NULL, LOCALE_USER_DEFAULT, tipo, &p, &tmp, &e, &k);
            if (hr != RPC_E_CALL_REJECTED && hr != RPC_E_SERVERCALL_RETRYLATER) break;
            Sleep(500);
        }
        if (hr == DISP_E_EXCEPTION) { if (e.pfnDeferredFillIn) e.pfnDeferredFillIn(&e); errore = utf(e.bstrDescription).substr(0, 160) + " "; if (e.scode) hr = e.scode; }
    }
    if (FAILED(hr)) { char b[20]; sprintf(b, "0x%08lx", (unsigned long)hr); errore += b; return false; }
    if (esce) *esce = tmp; else VariantClear(&tmp);
    return true;
}
static IDispatch *ogg(IDispatch *d, const WCHAR *nome, Lista a = Lista())
{
    VARIANT v; if (!chiama(d, DISPATCH_PROPERTYGET | DISPATCH_METHOD, nome, a, &v)) return NULL;
    if (v.vt == VT_DISPATCH) return v.pdispVal;
    errore = "non è un oggetto"; return NULL;
}
static bool fai(IDispatch *d, const WCHAR *nome, Lista a = Lista()) { return chiama(d, DISPATCH_METHOD, nome, a, NULL); }
static bool metti(IDispatch *d, const WCHAR *nome, VARIANT v) { return chiama(d, DISPATCH_PROPERTYPUT, nome, Lista(1, v), NULL); }
static std::wstring testo(IDispatch *d, const WCHAR *nome)
{
    VARIANT v, s; VariantInit(&s); if (!chiama(d, DISPATCH_PROPERTYGET | DISPATCH_METHOD, nome, Lista(), &v)) return L"";
    if (FAILED(VariantChangeType(&s, &v, 0, VT_BSTR)) || !s.bstrVal) return L"";
    return s.bstrVal;
}
static void creato(const char *cosa, bool ok, const WCHAR *file)
{
    std::string e = errore; WIN32_FILE_ATTRIBUTE_DATA a = {}; bool c = GetFileAttributesExW(file, GetFileExInfoStandard, &a) && a.nFileSizeLow > 0;
    dice(cosa, ok && c, c ? num(a.nFileSizeLow) + " byte" : (e.empty() ? "file non creato" : e));
}
static IDispatch *avvia(const WCHAR *prog)
{
    CLSID c; HRESULT hr = CLSIDFromProgID(prog, &c); IDispatch *d = NULL; DWORD t = GetTickCount();
    bool noto = SUCCEEDED(hr);    // la prima volta Office può metterci più dei 30 secondi che Wine gli dà
    for (int i = 0; noto && !d && i < 4; i++) { if (i) { printf("avvio %d: 0x%08lx\n", i, (unsigned long)hr); fflush(stdout); Sleep(15000); } hr = CoCreateInstance(c, NULL, CLSCTX_LOCAL_SERVER, IID_IDispatch, (void **)&d); }
    char b[60]; sprintf(b, "0x%08lx, %lu s", (unsigned long)hr, (unsigned long)((GetTickCount() - t) / 1000)); dice("avvio con automazione", d != NULL, b); if (d) return d;
    // Se non è registrato per nome: il programma si avvia normalmente e lo si cerca fra quelli accesi
    static const struct { const WCHAR *p, *e; CLSID c; } noti[] = {
        { L"Word.Application", L"WINWORD.EXE", { 0x000209FF, 0, 0, { 0xC0, 0, 0, 0, 0, 0, 0, 0x46 } } }, { L"Excel.Application", L"EXCEL.EXE", { 0x00024500, 0, 0, { 0xC0, 0, 0, 0, 0, 0, 0, 0x46 } } },
        { L"PowerPoint.Application", L"POWERPNT.EXE", { 0x91493441, 0x5A91, 0x11CF, { 0x87, 0, 0, 0xAA, 0, 0x60, 0x26, 0x3B } } } };
    for (int i = 0; i < 3; i++) if (!wcscmp(noti[i].p, prog))
    {
        std::wstring r = std::wstring(L"\"C:\\Program Files\\Microsoft Office\\root\\Office16\\") + noti[i].e + L"\""; STARTUPINFOW s = {}; s.cb = sizeof(s); PROCESS_INFORMATION q; IUnknown *u = NULL;
        if (!CreateProcessW(NULL, &r[0], NULL, NULL, FALSE, 0, NULL, NULL, &s, &q)) break;
        for (int j = 0; j < 60 && !u; j++) { Sleep(2000); GetActiveObject(noti[i].c, NULL, &u); }
        if (u) u->QueryInterface(IID_IDispatch, (void **)&d);
        dice("avvio normale e poi automazione", d != NULL);
    }
    return d;
}
static void aspetta_file(const WCHAR *f, int secondi) { for (int i = 0; i < secondi && GetFileAttributesW(f) == INVALID_FILE_ATTRIBUTES; i++) Sleep(1000); }
static int word()
{
    IDispatch *app = avvia(L"Word.Application"), *docs, *d1, *d2, *r; if (!app) return 1;
    metti(app, L"DisplayAlerts", V(0L)); dice("finestra visibile", metti(app, L"Visible", V(-1L)), errore);
    docs = ogg(app, L"Documents"); d1 = ogg(docs, L"Open", Lista(1, V(L"C:\\prova.rtf"))); dice("apri documento", d1 != NULL, errore);
    d2 = ogg(docs, L"Open", Lista(1, V(L"C:\\secondo.rtf"))); std::string e = errore; dice("due documenti insieme", d2 && testo(docs, L"Count") == L"2", e);
    { Lista a; a.push_back(V(L"C:\\uso.pdf")); a.push_back(V(17L)); bool ok = fai(d1, L"ExportAsFixedFormat", a); creato("PDF", ok, L"C:\\uso.pdf"); }
    { Lista a; a.push_back(V(L"C:\\uso.docx")); a.push_back(V(12L)); bool ok = fai(d1, L"SaveAs2", a); creato("salva con nome", ok, L"C:\\uso.docx"); }
    r = ogg(d2, L"Content"); dice("copia da Word", fai(r, L"Copy"), errore); puts("APPUNTI copiato"); fflush(stdout); aspetta_file(L"C:\\appunti.txt", 90);
    // Ora il Mac mette il suo testo negli appunti
    IDispatch *sel = ogg(app, L"Selection"); bool ok = fai(sel, L"Paste"); e = errore; std::wstring t = testo(ogg(d2, L"Content"), L"Text");
    dice("incolla dal Mac in Word", ok && t.find(L"scritto dal Mac") != std::wstring::npos, e);
    ok = fai(sel, L"TypeText", Lista(1, V(L"scrivo io"))); e = errore; t = testo(ogg(d2, L"Content"), L"Text"); dice("scrivere nel documento", ok && t.find(L"scrivo io") != std::wstring::npos, e);
    puts("PRONTO"); fflush(stdout); aspetta_file(L"C:\\fine.txt", 1500);      // adesso si provano menu e finestre con il mouse
    { Lista a; a.push_back(V(L"C:\\uso2.docx")); a.push_back(V(12L)); ok = fai(d1, L"SaveAs2", a); creato("salva con nome alla fine", ok, L"C:\\uso2.docx"); }
    dice("chiusura", fai(app, L"Quit", Lista(1, V(0L))), errore); return 0;
}
static int excel()
{
    IDispatch *app = avvia(L"Excel.Application"), *libri, *l; if (!app) return 1;
    metti(app, L"DisplayAlerts", V(0L)); metti(app, L"Visible", V(-1L)); libri = ogg(app, L"Workbooks"); l = ogg(libri, L"Open", Lista(1, V(L"C:\\prova.csv"))); dice("apri documento", l != NULL, errore);
    IDispatch *f = ogg(app, L"ActiveSheet"), *c = ogg(f, L"Range", Lista(1, V(L"D1"))); bool ok = metti(c, L"Formula", V(L"=6*7")); std::string e = errore; dice("formula", ok && testo(c, L"Value2") == L"42", e);
    { Lista a; a.push_back(V(0L)); a.push_back(V(L"C:\\usox.pdf")); ok = fai(l, L"ExportAsFixedFormat", a); creato("PDF", ok, L"C:\\usox.pdf"); }
    { Lista a; a.push_back(V(L"C:\\uso.xlsx")); a.push_back(V(51L)); ok = fai(l, L"SaveAs", a); creato("salva con nome", ok, L"C:\\uso.xlsx"); }
    IDispatch *l2 = ogg(libri, L"Open", Lista(1, V(L"C:\\secondo.csv"))); e = errore; dice("due documenti insieme", l2 && testo(libri, L"Count") == L"2", e);
    f = ogg(app, L"ActiveSheet"); c = ogg(f, L"Range", Lista(1, V(L"D5"))); fai(c, L"Select"); ok = fai(f, L"Paste"); e = errore;
    dice("incolla dal Mac in Excel", ok && testo(c, L"Value2").find(L"scritto dal Mac") != std::wstring::npos, e);
    dice("copia da Excel", fai(ogg(f, L"Range", Lista(1, V(L"A1:B2"))), L"Copy"), errore); puts("APPUNTI copiato"); fflush(stdout); aspetta_file(L"C:\\appunti.txt", 90);
    puts("PRONTO"); fflush(stdout); aspetta_file(L"C:\\fine.txt", 1500);
    c = ogg(f, L"Range", Lista(1, V(L"D7"))); fai(c, L"Select"); ok = fai(f, L"Paste"); e = errore; dice("incolla dal Mac in Excel alla fine", ok && testo(c, L"Value2").find(L"scritto dal Mac") != std::wstring::npos, e);
    { Lista a; a.push_back(V(L"C:\\uso2.xlsx")); a.push_back(V(51L)); ok = fai(l, L"SaveAs", a); creato("salva con nome alla fine", ok, L"C:\\uso2.xlsx"); }
    if (l2) fai(l2, L"Close", Lista(1, V(0L)));
    fai(l, L"Close", Lista(1, V(0L))); dice("chiusura", fai(app, L"Quit"), errore); return 0;
}
static int powerpoint()
{
    IDispatch *app = avvia(L"PowerPoint.Application"), *p; if (!app) return 1;
    metti(app, L"Visible", V(-1L));
    p = ogg(ogg(app, L"Presentations"), L"Open", Lista(1, V(L"C:\\scaletta.rtf"))); dice("apri documento", p != NULL, errore);
    { Lista a; a.push_back(V(L"C:\\uso.pptx")); a.push_back(V(24L)); bool ok = fai(p, L"SaveAs", a); creato("salva con nome", ok, L"C:\\uso.pptx"); }
    { bool ok = fai(p, L"SaveCopyAs", Lista(1, V(L"C:\\copia.pptx"))); creato("salva una copia", ok, L"C:\\copia.pptx"); }
    { Lista a; a.push_back(V(L"C:\\usop.pdf")); a.push_back(V(32L)); bool ok = fai(p, L"SaveAs", a); creato("PDF", ok, L"C:\\usop.pdf"); }
    IDispatch *tutte = ogg(app, L"Presentations"), *p2 = ogg(tutte, L"Open", Lista(1, V(L"C:\\secondo.rtf"))); std::string e = errore; dice("due documenti insieme", p2 && testo(tutte, L"Count") == L"2", e);
    // Una presentazione nuova: resta aperta se il documento non si e' aperto, cosi' il menu del tasto destro ha su che cosa aprirsi
    { IDispatch *n = ogg(tutte, L"Add"); Lista a; a.push_back(V(1L)); a.push_back(V(1L)); fai(ogg(n, L"Slides"), L"Add", a);
      bool ok = fai(n, L"SaveCopyAs", Lista(1, V(L"C:\\nuova.pptx"))); creato("salva una presentazione nuova", ok, L"C:\\nuova.pptx"); if (n && p2) fai(n, L"Close"); }
    IDispatch *t = ogg(ogg(ogg(ogg(ogg(p2, L"Slides"), L"Item", Lista(1, V(1L))), L"Shapes"), L"Item", Lista(1, V(1L))), L"TextFrame"); t = ogg(t, L"TextRange"); e = errore;
    dice("copia da PowerPoint", t && fai(t, L"Copy"), e + errore); puts("APPUNTI copiato"); fflush(stdout); aspetta_file(L"C:\\appunti.txt", 90);
    bool ok = fai(t, L"Paste"); e = errore; dice("incolla dal Mac in PowerPoint", ok && testo(t, L"Text").find(L"scritto dal Mac") != std::wstring::npos, e);
    puts("PRONTO"); fflush(stdout); aspetta_file(L"C:\\fine.txt", 1500);
    { bool ok = fai(p, L"SaveCopyAs", Lista(1, V(L"C:\\copia2.pptx"))); creato("salva una copia alla fine", ok, L"C:\\copia2.pptx"); }
    // Le pagine della privacy ormai sono chiuse: cambia qualcosa?
    { Lista a; a.push_back(V(L"C:\\uso2.pptx")); a.push_back(V(24L)); bool ok = fai(p, L"SaveAs", a); creato("salva con nome alla fine", ok, L"C:\\uso2.pptx"); }
    { Lista a; a.push_back(V(L"C:\\usop2.pdf")); a.push_back(V(32L)); bool ok = fai(p, L"SaveAs", a); creato("PDF alla fine", ok, L"C:\\usop2.pdf"); }
    if (!p2) { p2 = ogg(tutte, L"Open", Lista(1, V(L"C:\\secondo.rtf"))); e = errore; dice("due documenti insieme alla fine", p2 && testo(tutte, L"Count") == L"2", e); }
    if (p2) fai(p2, L"Close");
    fai(p, L"Close"); dice("chiusura", fai(app, L"Quit"), errore); return 0;
}

// --- finestre, mouse e tastiera
struct Cerca { const WCHAR *classe; HWND h; int n; };
static BOOL CALLBACK trova(HWND h, LPARAM l)
{
    Cerca *c = (Cerca *)l; WCHAR k[80] = L""; GetClassNameW(h, k, 80);
    if (IsWindowVisible(h) && !lstrcmpiW(k, c->classe)) { if (!c->h) c->h = h; c->n++; }
    return TRUE;
}
static HWND cerca(const WCHAR *classe, int *n = NULL) { Cerca c = { classe, NULL, 0 }; EnumWindows(trova, (LPARAM)&c); if (n) *n = c.n; return c.h; }
static bool viva(HWND h) { DWORD_PTR r; return SendMessageTimeoutW(h, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, 8000, &r) != 0; }
static bool aspetta(HWND h, int cosa, int x, int y, int w, int a)
{
    for (int i = 0; i < 50; i++, Sleep(200))
    {
        RECT r; GetWindowRect(h, &r);
        if (cosa == 0 && r.left == x && r.top == y && r.right - r.left == w && r.bottom - r.top == a) return true;
        if (cosa == 1 && IsZoomed(h)) return true;
        if (cosa == 2 && IsIconic(h)) return true;
        if (cosa == 3 && !IsZoomed(h) && !IsIconic(h)) return true;
    }
    return false;
}
static int finestra(const WCHAR *classe)
{
    HWND h = cerca(classe); if (!h) { dice("finestra trovata", false); return 1; }
    printf("finestra %s\n", IsWindowEnabled(h) ? "libera" : "bloccata dalla finestra della privacy"); int ok[5] = {}, dopo = 0;
    for (int i = 0; i < 10; i++)
    {
        if (IsIconic(h)) { ShowWindowAsync(h, SW_RESTORE); for (int j = 0; j < 50 && IsIconic(h); j++) Sleep(200); }    // da ridotta torna ingrandita, com'era prima
        ShowWindowAsync(h, SW_RESTORE); ok[0] += aspetta(h, 3, 0, 0, 0, 0);
        SetWindowPos(h, 0, 40 + i * 20, 60 + i * 10, 1000, 600, SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS); ok[1] += aspetta(h, 0, 40 + i * 20, 60 + i * 10, 1000, 600);
        SetWindowPos(h, 0, 40 + i * 20, 60 + i * 10, 1100 - i * 20, 620 + i * 10, SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS); ok[2] += aspetta(h, 0, 40 + i * 20, 60 + i * 10, 1100 - i * 20, 620 + i * 10);
        ShowWindowAsync(h, SW_MAXIMIZE); ok[3] += aspetta(h, 1, 0, 0, 0, 0);
        ShowWindowAsync(h, SW_MINIMIZE); ok[4] += aspetta(h, 2, 0, 0, 0, 0);
        dopo += viva(h);
    }
    ShowWindowAsync(h, SW_RESTORE); Sleep(1500); ShowWindowAsync(h, SW_MAXIMIZE); Sleep(1500);
    static const char *n[] = { "ripristinare", "spostare", "ridimensionare", "ingrandire", "ridurre" };
    for (int i = 0; i < 5; i++) dice(n[i], ok[i] == 10, num(ok[i]) + " su 10");
    dice("risponde dopo ogni giro", dopo == 10, num(dopo) + " su 10"); return 0;
}
static void tasto(WORD k, bool su) { INPUT i = {}; i.type = INPUT_KEYBOARD; i.ki.wVk = k; i.ki.dwFlags = su ? KEYEVENTF_KEYUP : 0; SendInput(1, &i, sizeof(i)); Sleep(60); }
static void mouse(DWORD f) { INPUT i = {}; i.type = INPUT_MOUSE; i.mi.dwFlags = f; SendInput(1, &i, sizeof(i)); Sleep(80); }
static BOOL CALLBACK conta(HWND h, LPARAM l) { WCHAR k[80] = L""; GetClassNameW(h, k, 80); if (IsWindowVisible(h) && (wcsstr(k, L"ToolWindow") || wcsstr(k, L"Tool Window") || wcsstr(k, L"Popup") || !wcscmp(k, L"#32768"))) ++*(int *)l; return TRUE; }
static int menu(int x, int y)   // il menu del tasto destro nel documento, dieci volte
{
    int aperti = 0, chiusi = 0, prima = 0, n; EnumWindows(conta, (LPARAM)&prima);
    for (int i = 0; i < 10; i++)
    {
        if (cerca(L"NUIDialog")) { puts("FERMO: si è aperta una finestra di dialogo, non premo niente"); break; }
        SetCursorPos(x, y); Sleep(200); mouse(MOUSEEVENTF_RIGHTDOWN); mouse(MOUSEEVENTF_RIGHTUP); Sleep(1800); n = 0; EnumWindows(conta, (LPARAM)&n); aperti += n > prima;
        tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); Sleep(500); tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); Sleep(900); n = 0; EnumWindows(conta, (LPARAM)&n); chiusi += n <= prima;
    }
    dice("menu aperto", aperti == 10, num(aperti) + " su 10"); dice("menu chiuso", chiusi == 10, num(chiusi) + " su 10"); return 0;
}
// Che cosa risponde Wine su un file e sul suo disco, chiesto nei modi che usa Office
static int guarda(const WCHAR *f)
{
    static const struct { const char *n; DWORD a, s, c; } modi[] = { { "lettura", GENERIC_READ, 7, OPEN_EXISTING }, { "lettura e scrittura", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ, OPEN_EXISTING },
        { "solo per me", GENERIC_READ | GENERIC_WRITE, 0, OPEN_EXISTING }, { "attributi e cancellazione", DELETE | FILE_READ_ATTRIBUTES, 7, OPEN_EXISTING } };
    WCHAR r[8] = { f[0], ':', '\\', 0 }, b[600] = L"", t[60] = L""; DWORD n = 0, m = 0, fl = 0; ULARGE_INTEGER q = {}; SetLastError(0); DWORD at = GetFileAttributesW(f), er = GetLastError();
    printf("file %s: attributi 0x%lx, errore %lu\n", utf(f).c_str(), at, er);
    for (int i = 0; i < 4; i++) { SetLastError(0); HANDLE h = CreateFileW(f, modi[i].a, modi[i].s, NULL, modi[i].c, 0, NULL); er = GetLastError(); printf("  %s: %s, errore %lu\n", modi[i].n, h != INVALID_HANDLE_VALUE ? "si" : "no", er); if (h == INVALID_HANDLE_VALUE) continue;
        if (!i) { BY_HANDLE_FILE_INFORMATION k = {}; BOOL o = GetFileInformationByHandle(h, &k); printf("  informazioni %d, volume %08lx, numero %08lx%08lx\n", o, k.dwVolumeSerialNumber, k.nFileIndexHigh, k.nFileIndexLow);
            for (DWORD x = 0; x < 5; x++) if (x != 3) { SetLastError(0); b[0] = 0; GetFinalPathNameByHandleW(h, b, 599, x); er = GetLastError(); printf("  percorso %lu: %s, errore %lu\n", x, utf(b).c_str(), er); } }
        CloseHandle(h); }
    b[0] = 0; SetLastError(0); BOOL o = GetVolumeInformationW(r, b, 599, &n, &m, &fl, t, 59); er = GetLastError(); printf("  disco: %d, tipo %u, '%s', %s, numero %08lx, opzioni %lx, errore %lu\n", o, GetDriveTypeW(r), utf(b).c_str(), utf(t).c_str(), n, fl, er);
    SetLastError(0); o = GetDiskFreeSpaceExW(r, &q, NULL, NULL); er = GetLastError(); printf("  spazio: %d, %llu MB, errore %lu\n", o, (unsigned long long)(q.QuadPart >> 20), er);
    SetLastError(0); b[0] = 0; o = GetVolumeNameForVolumeMountPointW(r, b, 599); er = GetLastError(); printf("  nome del volume: %d, %s, errore %lu\n", o, utf(b).c_str(), er);
    SetLastError(0); b[0] = 0; o = GetVolumePathNameW(f, b, 599); er = GetLastError(); printf("  radice: %d, %s, errore %lu\n", o, utf(b).c_str(), er); return 0;
}
// Il nome intero di stazione o desktop, e la finestra Desktop con il suo padrone: due programmi che vedono la stessa finestra stanno sullo stesso desktop
static std::string intero(HANDLE h)
{
    typedef LONG (WINAPI *Q)(HANDLE, int, void *, ULONG, ULONG *); Q q = (Q)(void *)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtQueryObject"); static char b[2000]; ULONG n;
    if (!q || q(h, 1, b, sizeof(b), &n)) return "?"; struct { USHORT l, m; WCHAR *p; } *u = (decltype(u))b; return u->p ? utf(std::wstring(u->p, u->l / 2).c_str()) : "";
}
static void dove_sono(FILE *f, const char *chi)
{
    HWND d = GetDesktopWindow(); DWORD p = 0; GetWindowThreadProcessId(d, &p);
    fprintf(f, "%s: stazione %s, desktop %s, finestra Desktop %p del programma %04lx\n", chi, intero(GetProcessWindowStation()).c_str(), intero(GetThreadDesktop(GetCurrentThreadId())).c_str(), (void *)d, p); fflush(f);
}
// --- senza Office: una finestra semplice, e un servizio che ne apre una sul desktop di chi usa il computer, come fa Click-to-Run
static int mostra(int secondi)
{
    HWND h = CreateWindowExW(0, L"EDIT", L"prova", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 60, 60, 500, 300, NULL, NULL, NULL, NULL); DWORD e = GetLastError(), t = GetTickCount(); MSG m;
    if (h) printf("finestra aperta, schermo %d\n", GetSystemMetrics(SM_CXSCREEN)); else printf("finestra non aperta, errore %lu\n", e);
    dove_sono(stdout, "programma");
    while (h && GetTickCount() - t < (DWORD)secondi * 1000) { while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&m); Sleep(50); }
    return !h;
}
static HANDLE smetti; static SERVICE_STATUS_HANDLE stato;
static void di_stato(DWORD s) { SERVICE_STATUS k = { SERVICE_WIN32_OWN_PROCESS, s, SERVICE_ACCEPT_STOP | SERVICE_ACCEPT_SHUTDOWN, 0, 0, 0, 0 }; SetServiceStatus(stato, &k); }
static void WINAPI comando(DWORD c) { if (c == SERVICE_CONTROL_STOP || c == SERVICE_CONTROL_SHUTDOWN) SetEvent(smetti); }
static void WINAPI servizio(DWORD, WCHAR **)
{
    STARTUPINFOW si = { sizeof(si) }; PROCESS_INFORMATION pi; WCHAR r[] = L"C:\\uso.exe mostra 20", d[] = L"WinSta0\\Default"; si.lpDesktop = d;
    smetti = CreateEventW(NULL, TRUE, FALSE, NULL); stato = RegisterServiceCtrlHandlerW(L"provafinestre", comando); FILE *f = _wfopen(L"C:\\servizio.txt", L"w");
    // Il servizio stesso crea una finestra invisibile, non nel filo principale: e' quello che fanno i servizi veri con COM o con i messaggi
    CreateWindowExW(0, L"STATIC", L"servizio", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL); if (f) { dove_sono(f, "servizio"); fclose(f); } di_stato(SERVICE_RUNNING);
    if (CreateProcessW(NULL, r, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { CloseHandle(pi.hThread); CloseHandle(pi.hProcess); }
    WaitForSingleObject(smetti, INFINITE); di_stato(SERVICE_STOPPED);
}
int main()
{
    int c = 0; WCHAR **v = CommandLineToArgvW(GetCommandLineW(), &c); std::wstring a = c > 1 ? v[1] : L""; SetProcessDPIAware();
    if (a == L"cade") { *(volatile int *)0 = 1; return 0; }     // apposta: prova del rapporto delle cadute
    if (a == L"mostra" && c > 2) return mostra(_wtoi(v[2]));
    if (a == L"servizio") { WCHAR n[] = L"provafinestre"; SERVICE_TABLE_ENTRYW t[] = { { n, servizio }, { NULL, NULL } }; return !StartServiceCtrlDispatcherW(t); }
    if (a == L"guarda" && c > 2) return guarda(v[2]);
    if (a == L"finestra" && c > 2) return finestra(v[2]);
    if (a == L"quante" && c > 2) { int n; cerca(v[2], &n); printf("finestre %s: %d\n", utf(v[2]).c_str(), n); return 0; }
    if (a == L"viva" && c > 2) { HWND h = cerca(v[2]); printf("finestra %s, risponde %s\n", h ? "presente" : "assente", h && viva(h) ? "si" : "no"); return 0; }
    if (a == L"attiva" && c > 2) { HWND h = cerca(v[2]); if (h) { SetForegroundWindow(h); Sleep(800); } printf("finestra %s, davanti %s\n", !h ? "assente" : IsWindowEnabled(h) ? "libera" : "bloccata", h && GetForegroundWindow() == h ? "si" : "no"); return 0; }
    if (a == L"menu" && c > 3) return menu(_wtoi(v[2]), _wtoi(v[3]));
    if (a == L"clicca" && c > 3) { SetCursorPos(_wtoi(v[2]), _wtoi(v[3])); Sleep(300); mouse(MOUSEEVENTF_LEFTDOWN); mouse(MOUSEEVENTF_LEFTUP); return 0; }
    if ((a == L"file" || a == L"esc") && cerca(L"NUIDialog")) { puts("FERMO: c'è una finestra di dialogo, non premo niente"); return 0; }
    if (a == L"file") { tasto(VK_MENU, false); tasto('F', false); tasto('F', true); tasto(VK_MENU, true); return 0; }
    if (a == L"esc") { tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); return 0; }
    if (FAILED(OleInitialize(NULL))) return 2;
    if (a == L"word") return word();
    if (a == L"excel") return excel();
    if (a == L"powerpoint") return powerpoint();
    puts("uso: comando sconosciuto"); return 2;
}
