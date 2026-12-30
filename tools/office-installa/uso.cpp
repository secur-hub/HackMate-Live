// Usare Office da fuori, come farebbe una persona o un altro programma. Niente account, niente risposte alla finestra della privacy.
//   uso finestra CLASSE | menu X Y | clicca X Y | file (Alt+F) | esc | quante CLASSE | attiva CLASSE | viva CLASSE
//   uso word|excel|powerpoint   apre il programma con la sua automazione (documentata da Microsoft): documenti, PDF, salva con nome, appunti
#include <windows.h>
#include <ole2.h>
#include <oleauto.h>
#include <stdio.h>
#include <stdlib.h>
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
static double ora() { FILETIME f; GetSystemTimeAsFileTime(&f); return (((unsigned long long)f.dwHighDateTime << 32 | f.dwLowDateTime) - 116444736000000000ull) / 1e7; }
static std::string utf(const WCHAR *w) { char b[600] = ""; if (w) WideCharToMultiByte(CP_UTF8, 0, w, -1, b, 599, 0, 0); for (char *p = b; *p; p++) if (*p == '\r' || *p == '\n') *p = ' '; return b; }
static std::string num(long long n) { char b[40]; sprintf(b, "%lld", n); return b; }

// --- automazione
static std::string errore;
// Ogni oggetto ricevuto resta in questo elenco e si rilascia prima di uscire: un riferimento lasciato in giro tiene acceso il programma di Office
static std::vector<IUnknown *> tenuti; static int rilasciati;
static void lascia_fino(size_t n) { ULONG k = 0; bool uno = tenuti.size() > n; while (tenuti.size() > n) { k = tenuti.back()->Release(); tenuti.pop_back(); rilasciati++; } if (uno && !n) { printf("RIFERIMENTI rilasciati: %d, all'ultimo ne restano %lu\n", rilasciati, (unsigned long)k); fflush(stdout); } }
static void pulisci(Lista &a) { for (size_t i = 0; i < a.size(); i++) VariantClear(&a[i]); }
static VARIANT V(const WCHAR *s) { VARIANT v; VariantInit(&v); v.vt = VT_BSTR; v.bstrVal = SysAllocString(s); return v; }
static VARIANT V(long n) { VARIANT v; VariantInit(&v); v.vt = VT_I4; v.lVal = n; return v; }
static bool chiama(IDispatch *d, WORD tipo, const WCHAR *nome, Lista a, VARIANT *esce)
{
    VARIANT tmp; VariantInit(&tmp); if (esce) VariantInit(esce); errore = "";
    if (!d) { errore = "oggetto mancante"; pulisci(a); return false; }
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
        SysFreeString(e.bstrDescription); SysFreeString(e.bstrSource); SysFreeString(e.bstrHelpFile);
    }
    pulisci(a);
    if (FAILED(hr)) { char b[20]; sprintf(b, "0x%08lx", (unsigned long)hr); errore += b; VariantClear(&tmp); return false; }
    if (esce) *esce = tmp; else VariantClear(&tmp);
    return true;
}
static IDispatch *ogg(IDispatch *d, const WCHAR *nome, Lista a = Lista())
{
    VARIANT v; if (!chiama(d, DISPATCH_PROPERTYGET | DISPATCH_METHOD, nome, a, &v)) return NULL;
    if (v.vt == VT_DISPATCH && v.pdispVal) { tenuti.push_back(v.pdispVal); return v.pdispVal; }
    VariantClear(&v); errore = "non è un oggetto"; return NULL;
}
static bool fai(IDispatch *d, const WCHAR *nome, Lista a = Lista()) { return chiama(d, DISPATCH_METHOD, nome, a, NULL); }
static bool metti(IDispatch *d, const WCHAR *nome, VARIANT v) { return chiama(d, DISPATCH_PROPERTYPUT, nome, Lista(1, v), NULL); }
static std::wstring testo(IDispatch *d, const WCHAR *nome)
{
    VARIANT v, s; VariantInit(&s); if (!chiama(d, DISPATCH_PROPERTYGET | DISPATCH_METHOD, nome, Lista(), &v)) return L"";
    std::wstring r; if (SUCCEEDED(VariantChangeType(&s, &v, 0, VT_BSTR)) && s.bstrVal) r = s.bstrVal;
    VariantClear(&s); VariantClear(&v); return r;
}
static void creato(const char *cosa, bool ok, const WCHAR *file)
{
    std::string e = errore; WIN32_FILE_ATTRIBUTE_DATA a = {}; bool c = GetFileAttributesExW(file, GetFileExInfoStandard, &a) && a.nFileSizeLow > 0;
    dice(cosa, ok && c, c ? num(a.nFileSizeLow) + " byte" : (e.empty() ? "file non creato" : e));
}
static IDispatch *finta(const WCHAR *prog);
static IDispatch *avvia_uno(const WCHAR *prog)
{
    if (getenv("HMLFINTO")) return finta(prog);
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
        CloseHandle(q.hThread); CloseHandle(q.hProcess); if (u) { u->QueryInterface(IID_IDispatch, (void **)&d); u->Release(); }
        dice("avvio normale e poi automazione", d != NULL);
    }
    return d;
}
static IDispatch *avvia(const WCHAR *prog) { IDispatch *d = avvia_uno(prog); if (d) tenuti.push_back(d); return d; }     // il primo dell'elenco e' sempre il programma
static HANDLE acceso_ancora;      // il programma di Office, per sapere fra quanto esce da solo
static void quit(IDispatch *app, Lista a = Lista())      // prima si lasciano documenti e celle, poi si chiede di chiudere, poi si lascia il programma
{
    static const WCHAR *k[] = { L"XLMAIN", L"PPTFrameClass", L"OpusApp" }; for (int i = 0; i < 3 && !acceso_ancora; i++) { HWND h = FindWindowW(k[i], NULL); DWORD p = 0; if (h) GetWindowThreadProcessId(h, &p); if (p) acceso_ancora = OpenProcess(SYNCHRONIZE, FALSE, p); }
    lascia_fino(1); bool ok = fai(app, L"Quit", a); dice("chiusura", ok, errore); lascia_fino(0); printf("CHIUSURA chiesta e riferimenti lasciati alle %.1f\n", ora()); fflush(stdout);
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
    quit(app, Lista(1, V(0L))); return 0;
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
    puts("PRONTO"); fflush(stdout); aspetta_file(L"C:\\fine.txt", 6000);
    c = ogg(f, L"Range", Lista(1, V(L"D7"))); fai(c, L"Select"); ok = fai(f, L"Paste"); e = errore; dice("incolla dal Mac in Excel alla fine", ok && testo(c, L"Value2").find(L"scritto dal Mac") != std::wstring::npos, e);
    { Lista a; a.push_back(V(L"C:\\uso2.xlsx")); a.push_back(V(51L)); ok = fai(l, L"SaveAs", a); creato("salva con nome alla fine", ok, L"C:\\uso2.xlsx"); }
    if (l2) fai(l2, L"Close", Lista(1, V(0L)));
    fai(l, L"Close", Lista(1, V(0L))); quit(app); return 0;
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
    fai(p, L"Close"); quit(app); return 0;
}

// Il dubbio su PowerPoint: la stessa presentazione salvata subito e piu' tardi. Una nuova senza finestra (pronta in pochi secondi) e un documento aperto
static void inizio(const std::string &c) { OutputDebugStringA(("HMLSEGNO inizio " + c).c_str()); }
static void guarda_dialogo()     // se il rifiuto ha aperto una finestra di dialogo la si lascia leggere, senza premere niente
{
    static bool gia; HWND h = FindWindowW(L"NUIDialog", NULL); WCHAR t[200] = L""; if (gia || !h || !IsWindowVisible(h)) return;
    GetWindowTextW(h, t, 200); printf("DIALOGO '%s'\n", utf(t).c_str()); fflush(stdout); gia = true; Sleep(25000);
}
static void salva(IDispatch *p, const std::string &chi, const std::wstring &file)
{
    { inizio(chi); Lista a; a.push_back(V((L"C:\\" + file + L".pptx").c_str())); a.push_back(V(24L)); bool ok = fai(p, L"SaveAs", a); creato((chi + ": salva con nome").c_str(), ok, (L"C:\\" + file + L".pptx").c_str()); guarda_dialogo(); }
    { inizio(chi); Lista a; a.push_back(V((L"C:\\" + file + L".pdf").c_str())); a.push_back(V(32L)); bool ok = fai(p, L"SaveAs", a); creato((chi + ": PDF").c_str(), ok, (L"C:\\" + file + L".pdf").c_str()); guarda_dialogo(); }
}
static void comandi(IDispatch *app)   // quali comandi della barra Office tiene accesi: senza licenza li spegne (GetEnabledMso, documentato da Microsoft)
{
    static const WCHAR *n[] = { L"FileSaveAs", L"SlideNew", L"Paste", L"FilePrint", L"FileNewDefault" }; IDispatch *b = ogg(app, L"CommandBars"); printf("COMANDI a %lu s:", (unsigned long)((GetTickCount() - partenza) / 1000));
    for (int i = 0; i < 5; i++) { VARIANT v; bool ok = chiama(b, DISPATCH_METHOD, L"GetEnabledMso", Lista(1, V(n[i])), &v); printf(" %s %s;", utf(n[i]).c_str(), !ok ? errore.c_str() : v.vt == VT_BOOL && v.boolVal ? "acceso" : "spento"); }
    puts(""); fflush(stdout);
}
static int powerpoint_dubbi(bool presto)
{
    static const WCHAR *f[] = { L"nuova1.pptx", L"nuova1.pdf", L"nuova2.pptx", L"nuova2.pdf", L"documento1.pptx", L"documento1.pdf", L"documento2.pptx", L"documento2.pdf", L"copia3.pptx" };
    for (int i = 0; i < 9; i++) DeleteFileW((std::wstring(L"C:\\") + f[i]).c_str());     // un file di prima farebbe sembrare riuscito un salvataggio rifiutato
    IDispatch *app = avvia(L"PowerPoint.Application"), *tutte, *n, *p; if (!app) return 1;
    tutte = ogg(app, L"Presentations"); n = ogg(tutte, L"Add", Lista(1, V(0L))); std::string e = errore;
    { Lista a; a.push_back(V(1L)); a.push_back(V(1L)); IDispatch *d = ogg(ogg(n, L"Slides"), L"Add", a), *t = ogg(ogg(ogg(ogg(d, L"Shapes"), L"Item", Lista(1, V(1L))), L"TextFrame"), L"TextRange"); bool ok = metti(t, L"Text", V(L"Prova di HackMate")); dice("presentazione nuova con una diapositiva", ok, n ? errore : e); }
    if (presto) salva(n, "nuova presto", L"nuova1");
    metti(app, L"Visible", V(-1L)); p = ogg(tutte, L"Open", Lista(1, V(L"C:\\scaletta.rtf"))); dice("documento aperto", p != NULL, errore); comandi(app);
    if (presto) salva(p, "documento presto", L"documento1");
    // Fino a 80 s: con «presto» una copia ogni 5 s, per vedere quando comincia il rifiuto; con «tardi» niente
    while (GetTickCount() - partenza < 80000)
    {
        if (presto) { DeleteFileW(L"C:\\copia3.pptx"); bool ok = fai(n, L"SaveCopyAs", Lista(1, V(L"C:\\copia3.pptx"))); creato("copia", ok, L"C:\\copia3.pptx"); guarda_dialogo(); }
        Sleep(5000);
    }
    comandi(app); salva(n, "nuova tardi", L"nuova2"); salva(p, "documento tardi", L"documento2");
    inizio("secondo"); IDispatch *q = ogg(tutte, L"Open", Lista(1, V(L"C:\\secondo.rtf"))); dice("secondo documento tardi", q != NULL, errore); guarda_dialogo();
    puts("FINITO"); fflush(stdout); Sleep(20000); lascia_fino(0); return 0;
}
// La licenza o la libreria? Ogni 3 secondi: «Salva con nome» e' acceso? Una presentazione nuova si salva, e in PDF? Il comando si legge prima e dopo.
static int acceso(IDispatch *app, const WCHAR *n) { VARIANT v; return !chiama(ogg(app, L"CommandBars"), DISPATCH_METHOD, L"GetEnabledMso", Lista(1, V(n)), &v) ? -1 : v.vt == VT_BOOL && v.boolVal; }
static std::string prova_salva(IDispatch *p, const std::wstring &f, long tipo, bool &ok)
{
    DWORD t = GetTickCount(); DeleteFileW(f.c_str()); Lista a; a.push_back(V(f.c_str())); a.push_back(V(tipo)); ok = fai(p, L"SaveAs", a); std::string e = errore; char b[400];
    WIN32_FILE_ATTRIBUTE_DATA d = {}; bool c = GetFileAttributesExW(f.c_str(), GetFileExInfoStandard, &d) && d.nFileSizeLow > 0; ok = ok && c;
    snprintf(b, 400, "%s, %lu byte, %lu ms%s%s", ok ? "si" : "no", (unsigned long)d.nFileSizeLow, (unsigned long)(GetTickCount() - t), e.empty() ? "" : ", ", e.c_str()); return b;
}
static HWND cerca(const WCHAR *classe, int *n = NULL);
static int powerpoint_licenza(int secondi, const std::wstring &k)
{
    static const char *st[] = { "non si legge", "spento", "acceso" }; int conto[3][2][2] = {}, cambi = 0; std::string prima = "?";
    IDispatch *app = avvia(L"PowerPoint.Application"), *tutte, *n; if (!app) return 1;
    metti(app, L"Visible", V(-1L)); tutte = ogg(app, L"Presentations"); n = ogg(tutte, L"Add", Lista(1, V(-1L))); std::string e = errore;
    { Lista a; a.push_back(V(1L)); a.push_back(V(1L)); IDispatch *d = ogg(ogg(n, L"Slides"), L"Add", a); dice("presentazione aperta con una diapositiva", d != NULL, n ? errore : e); }     // resta aperta: senza niente di aperto il comando sarebbe spento comunque
    for (int i = 1; GetTickCount() - partenza < 1000u * secondi && GetFileAttributesW(L"C:\\ferma.txt") == INVALID_FILE_ATTRIBUTES; i++)
    {
        size_t m = tenuti.size(); DWORD t = GetTickCount(); bool x = false, y = false; WCHAR w[300] = L""; HWND h = cerca(L"PPTFrameClass"), q = cerca(L"NUIDialog");
        if (h) InternalGetWindowText(h, w, 300); if (utf(w) != prima) { prima = utf(w); printf("TITOLO a %.1f s: '%s'\n", (t - partenza) / 1000.0, prima.c_str()); }
        w[0] = 0; if (q) InternalGetWindowText(q, w, 300);
        int a = acceso(app, L"FileSaveAs"); IDispatch *p = ogg(tutte, L"Add", Lista(1, V(0L))), *d; std::string np = p ? "si" : "no, " + errore;
        { Lista b; b.push_back(V(1L)); b.push_back(V(1L)); d = ogg(ogg(p, L"Slides"), L"Add", b); if (p && !d) np += ", senza diapositiva: " + errore; }
        metti(ogg(ogg(ogg(ogg(d, L"Shapes"), L"Item", Lista(1, V(1L))), L"TextFrame"), L"TextRange"), L"Text", V(L"Prova di HackMate"));
        std::wstring f = L"C:\\lic-" + k + L"-" + std::to_wstring(i); std::string s1 = prova_salva(p, f + L".pptx", 24, x), s2 = prova_salva(p, f + L".pdf", 32, y);
        int b = acceso(app, L"FileSaveAs"); if (p) { metti(p, L"Saved", V(-1L)); fai(p, L"Close"); } lascia_fino(m); DeleteFileW((f + L".pptx").c_str()); DeleteFileW((f + L".pdf").c_str());
        printf("GIRO licenza %d a %.1f s: Salva con nome %s, dopo %s; presentazione nuova %s; pptx %s; pdf %s%s%s%s\n", i, (t - partenza) / 1000.0, st[a + 1], st[b + 1], np.c_str(), s1.c_str(), s2.c_str(), q ? "; finestra di dialogo '" : "", q ? utf(w).c_str() : "", q ? "'" : ""); fflush(stdout);
        if (a != b) cambi++; else { conto[a + 1][0][x]++; conto[a + 1][1][y]++; }
        while (GetTickCount() - t < 3000) Sleep(50);
    }
    for (int a = 2; a >= 0; a--) printf("CONTO %s: pptx salvati %d, rifiutati %d; pdf salvati %d, rifiutati %d\n", st[a], conto[a][0][1], conto[a][0][0], conto[a][1][1], conto[a][1][0]);
    printf("CONTO comando cambiato durante la prova: %d\n", cambi); if (n) { metti(n, L"Saved", V(-1L)); fai(n, L"Close"); } quit(app); return 0;
}

// --- finestre, mouse e tastiera
struct Cerca { const WCHAR *classe; HWND h; int n; };
static BOOL CALLBACK trova(HWND h, LPARAM l)
{
    Cerca *c = (Cerca *)l; WCHAR k[80] = L""; GetClassNameW(h, k, 80);
    if (IsWindowVisible(h) && !lstrcmpiW(k, c->classe)) { if (!c->h) c->h = h; c->n++; }
    return TRUE;
}
static HWND cerca(const WCHAR *classe, int *n) { Cerca c = { classe, NULL, 0 }; EnumWindows(trova, (LPARAM)&c); if (n) *n = c.n; return c.h; }
struct Dialogo { DWORD pid; HWND h; };
static BOOL CALLBACK trova_dialogo(HWND h, LPARAM l)
{
    Dialogo *d = (Dialogo *)l; WCHAR k[80] = L""; DWORD p = 0; GetClassNameW(h, k, 80); GetWindowThreadProcessId(h, &p);
    if (p != d->pid || !IsWindowVisible(h) || (lstrcmpiW(k, L"NUIDialog") && lstrcmpiW(k, L"#32770"))) return TRUE;
    d->h = h; return FALSE;
}
static HWND dialogo_di(HWND h) { Dialogo d = {}; GetWindowThreadProcessId(h, &d.pid); EnumWindows(trova_dialogo, (LPARAM)&d); return d.h; }     // solo dello stesso programma
static bool viva(HWND h) { DWORD_PTR r; return SendMessageTimeoutW(h, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, 8000, &r) != 0; }
static int limite = 200; static bool piano;      // «piano»: come una persona, che aspetta la fine di un'operazione prima di farne un'altra
static void respiro(HWND h) { if (!piano) return; for (int i = 0; i < 24 && !viva(h); i++) Sleep(500); Sleep(700); }
static bool aspetta(HWND h, int cosa, int x, int y, int w, int a)
{
    for (int i = 0; i < limite; i++, Sleep(50))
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
    double via = ora(); static const char *che[] = { "ripristina", "sposta", "ridimensiona", "ingrandisce", "riduce", "risponde" };
    for (int i = 0; i < 10; i++)
    {
        double da = ora(); DWORD t = GetTickCount(), m[6]; bool r; if (da - via > 500) { printf("TEMPO finito dopo %d giri\n", i); break; }
#define OPERA(k) printf("OPERA %d %s\n", i + 1, che[k]); fflush(stdout); t = GetTickCount()
#define FATTA(k) respiro(h); m[k] = GetTickCount() - t
        OPERA(0); if (IsIconic(h)) { ShowWindowAsync(h, SW_RESTORE); for (int j = 0; j < 50 && IsIconic(h); j++) Sleep(200); }    // da ridotta torna ingrandita, com'era prima
        ShowWindowAsync(h, SW_RESTORE); r = aspetta(h, 3, 0, 0, 0, 0); ok[0] += r; FATTA(0);
        OPERA(1); SetWindowPos(h, 0, 40 + i * 20, 60 + i * 10, 1000, 600, SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS); r = aspetta(h, 0, 40 + i * 20, 60 + i * 10, 1000, 600); ok[1] += r; FATTA(1);
        OPERA(2); SetWindowPos(h, 0, 40 + i * 20, 60 + i * 10, 1100 - i * 20, 620 + i * 10, SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS); r = aspetta(h, 0, 40 + i * 20, 60 + i * 10, 1100 - i * 20, 620 + i * 10); ok[2] += r; FATTA(2);
        OPERA(3); ShowWindowAsync(h, SW_MAXIMIZE); r = aspetta(h, 1, 0, 0, 0, 0); ok[3] += r; FATTA(3);
        OPERA(4); ShowWindowAsync(h, SW_MINIMIZE); r = aspetta(h, 2, 0, 0, 0, 0); ok[4] += r; FATTA(4);
        OPERA(5); r = viva(h); dopo += r; FATTA(5);
        printf("GIRO finestre %d:", i + 1); for (int k = 0; k < 6; k++) printf(" %s %lu ms,", che[k], (unsigned long)m[k]); printf(" da %.1f a %.1f\n", da, ora()); fflush(stdout);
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
// Il menu del tasto destro dieci volte, cronometrato: quando compare, quando sparisce con Esc e, se resta, che cosa resta
static BOOL CALLBACK raccogli(HWND h, LPARAM l) { int k = 0; conta(h, (LPARAM)&k); if (k) ((std::vector<HWND> *)l)->push_back(h); return TRUE; }
static std::vector<HWND> nuove(const std::vector<HWND> &prima) { std::vector<HWND> v, n; EnumWindows(raccogli, (LPARAM)&v); for (size_t i = 0; i < v.size(); i++) { bool c = false; for (size_t j = 0; j < prima.size(); j++) c |= prima[j] == v[i]; if (!c) n.push_back(v[i]); } return n; }
static std::string descrivi(const std::vector<HWND> &v)
{
    std::string s; for (size_t i = 0; i < v.size() && i < 6; i++) { WCHAR k[80] = L"", t[80] = L""; char b[500]; RECT r = {}; GetClassNameW(v[i], k, 80); InternalGetWindowText(v[i], t, 80); GetWindowRect(v[i], &r);
        DWORD p = 0, f = GetWindowThreadProcessId(v[i], &p); snprintf(b, 500, " [%s] '%s' %ldx%ld @%ld,%ld stile %08lx/%08lx filo %04lx;", utf(k).c_str(), utf(t).c_str(), r.right - r.left, r.bottom - r.top, r.left, r.top, (unsigned long)GetWindowLongW(v[i], GWL_STYLE), (unsigned long)GetWindowLongW(v[i], GWL_EXSTYLE), (unsigned long)f); s += b; }
    return s;
}
static int menu_tempi(int x, int y, const WCHAR *classe)
{
    int aperti = 0, chiusi = 0, primo = 0; HWND h = cerca(classe); bool guardato = piano; double via = ora(); if (!h) { dice("finestra trovata", false); return 1; }
    for (int i = 0; i < 10; i++)
    {
        if (cerca(L"NUIDialog")) { puts("FERMO: si è aperta una finestra di dialogo, non premo niente"); break; }
        if (ora() - via > 500) { printf("TEMPO finito dopo %d giri\n", i); break; }
        std::vector<HWND> prima, v; EnumWindows(raccogli, (LPARAM)&prima); double da = ora(); DWORD t = GetTickCount(), risp, apre, chiude; long esc = 1;
        printf("OPERA %d risponde\n", i + 1); fflush(stdout); respiro(h); bool viv = viva(h); risp = GetTickCount() - t;
        printf("OPERA %d apre\n", i + 1); fflush(stdout); SetCursorPos(x, y); Sleep(200); t = GetTickCount(); mouse(MOUSEEVENTF_RIGHTDOWN); mouse(MOUSEEVENTF_RIGHTUP);
        for (int j = 0; j < limite && (v = nuove(prima)).empty(); j++) Sleep(50);
        apre = GetTickCount() - t; bool ap = !v.empty(); aperti += ap; Sleep(600); if (!i) printf("menu:%s\n", descrivi(nuove(prima)).c_str());
        printf("OPERA %d chiude\n", i + 1); fflush(stdout); t = GetTickCount(); tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true);
        for (int j = 0; j < 240 && !(v = nuove(prima)).empty(); j++) { if (j == 40) { tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); esc = 2; } Sleep(50); }    // il secondo Esc dopo 2 s
        chiude = GetTickCount() - t; bool ch = ap && v.empty(); chiusi += ch; primo += ch && esc == 1;
        printf("GIRO menu %d: risponde %s in %lu ms, %s in %lu ms, %s in %lu ms con %ld Esc, da %.1f a %.1f\n", i + 1, viv ? "si" : "no", (unsigned long)risp, ap ? "aperto" : "non aperto", (unsigned long)apre, !ap ? "niente da chiudere" : ch ? "chiuso" : "non chiuso", (unsigned long)chiude, esc, da, ora()); fflush(stdout);
        if (!v.empty())
        {
            HWND k = GetForegroundWindow(); WCHAR c[80] = L""; if (k) GetClassNameW(k, c, 80); GUITHREADINFO g = { sizeof(g) }; GetGUIThreadInfo(GetWindowThreadProcessId(h, NULL), &g); DWORD t2 = GetTickCount(); bool vv = viva(h);
            printf("RESTA APERTO %d:%s davanti [%s], tastiera %p, mouse preso da %p, Excel risponde %s in %lu ms\n", i + 1, descrivi(v).c_str(), utf(c).c_str(), (void *)g.hwndFocus, (void *)g.hwndCapture, vv ? "si" : "no", (unsigned long)(GetTickCount() - t2)); fflush(stdout);
            if (!guardato) { aspetta_file(L"C:\\pila.txt", 300); guardato = true; }
            v = nuove(prima); if (v.empty()) puts("dopo la pausa era sparito da solo");
            else { SetCursorPos(x - 300, y); Sleep(200); mouse(MOUSEEVENTF_LEFTDOWN); mouse(MOUSEEVENTF_LEFTUP); Sleep(3000); printf("con un clic altrove: %s\n", nuove(prima).empty() ? "sparito" : "resta"); }
            fflush(stdout);
        }
        Sleep(500);
    }
    dice("menu aperto", aperti == 10, num(aperti) + " su 10"); dice("menu chiuso", chiusi == 10, num(chiusi) + " su 10, di cui " + num(primo) + " con un solo Esc"); return 0;
}
// Un tentativo solo: prima niente, un Esc o un clic nella cella. Con «tieni» resta così 12 secondi, per leggere le finestre da fuori
static std::string chi_ha(HWND h)
{
    char b[400]; WCHAR k[4][80] = {}; GUITHREADINFO g = { sizeof(g) }; GetGUIThreadInfo(GetWindowThreadProcessId(h, NULL), &g); HWND q[4] = { GetForegroundWindow(), g.hwndActive, g.hwndFocus, g.hwndCapture };
    for (int i = 0; i < 4; i++) if (q[i]) GetClassNameW(q[i], k[i], 80);
    snprintf(b, 400, "davanti [%s], attiva [%s], tastiera [%s], mouse preso da [%s], in menu %d", utf(k[0]).c_str(), utf(k[1]).c_str(), utf(k[2]).c_str(), utf(k[3]).c_str(), (g.flags & (GUI_INMENUMODE | GUI_POPUPMENUMODE)) != 0); return b;
}
static int menu_prova(int x, int y, const WCHAR *classe, const std::wstring &come, bool tieni)
{
    HWND h = cerca(classe); if (!h) { dice("finestra trovata", false); return 1; } if (cerca(L"NUIDialog")) { puts("FERMO: c'è una finestra di dialogo, non premo niente"); return 0; }
    if (come == L"esc") { tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); Sleep(700); }
    if (come == L"clic") { SetCursorPos(x, y); Sleep(200); mouse(MOUSEEVENTF_LEFTDOWN); mouse(MOUSEEVENTF_LEFTUP); Sleep(1000); }
    std::vector<HWND> prima, v; EnumWindows(raccogli, (LPARAM)&prima); POINT p = { x, y }; HWND sotto = WindowFromPoint(p); WCHAR k[80] = L""; if (sotto) GetClassNameW(sotto, k, 80);
    printf("PROVA menu, prima %s: sotto il puntatore [%s], %s; menu gia' presenti:%s\n", utf(come.c_str()).c_str(), utf(k).c_str(), chi_ha(h).c_str(), prima.empty() ? " nessuno" : descrivi(prima).c_str());
    DWORD t = GetTickCount(); SetCursorPos(x, y); Sleep(200); mouse(MOUSEEVENTF_RIGHTDOWN); mouse(MOUSEEVENTF_RIGHTUP); while ((v = nuove(prima)).empty() && GetTickCount() - t < 8000) Sleep(50);
    t = GetTickCount() - t; Sleep(500); printf("PROVA menu, prima %s: %s in %lu ms;%s %s\n", utf(come.c_str()).c_str(), v.empty() ? "NON aperto" : "aperto", (unsigned long)t, descrivi(nuove(prima)).c_str(), chi_ha(h).c_str()); fflush(stdout); if (tieni) Sleep(12000);
    if (!v.empty()) { tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); Sleep(1500); if (!nuove(prima).empty()) { puts("il menu resta dopo un Esc"); tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); Sleep(1500); } }
    return 0;
}
// La firma di una finestra: misure, finestre di dialogo, altre finestre del programma, fascia di avviso fra la barra e il documento, inizio del foglio.
// Due foto si confrontano soltanto se la firma e' la stessa.
struct Firma { RECT r; HWND h; DWORD pid; int foglio, dialoghi, altre; RECT fascia; };
static BOOL CALLBACK firma_figlia(HWND h, LPARAM l)
{
    Firma *f = (Firma *)l; WCHAR k[80] = L""; RECT r; GetClassNameW(h, k, 80); GetWindowRect(h, &r); int alta = r.bottom - r.top, y = r.top - f->r.top; if (!IsWindowVisible(h)) return TRUE;
    if (!wcscmp(k, L"XLDESK") && f->foglio < 0) f->foglio = y;
    if (!wcscmp(k, L"NetUIHWND") && (r.right - r.left) * 10 >= (f->r.right - f->r.left) * 9 && alta >= 16 && alta <= 70 && y > 80 && y < 320 && y < f->r.bottom - f->r.top - 80) f->fascia = r;
    return TRUE;
}
static BOOL CALLBACK firma_altra(HWND h, LPARAM l)
{
    Firma *f = (Firma *)l; WCHAR k[80] = L""; DWORD p; RECT r; GetWindowThreadProcessId(h, &p); GetWindowRect(h, &r); if (h == f->h || p != f->pid || !IsWindowVisible(h) || r.right - r.left < 2) return TRUE;
    GetClassNameW(h, k, 80); if (!wcscmp(k, L"NUIDialog") || !wcscmp(k, L"#32770")) f->dialoghi++; else f->altre++; return TRUE;
}
static int firma(const WCHAR *classe)
{
    Firma f = {}; f.h = cerca(classe); f.foglio = -1; if (!f.h) { puts("FIRMA nessuna finestra"); return 0; } GetWindowRect(f.h, &f.r); GetWindowThreadProcessId(f.h, &f.pid); EnumChildWindows(f.h, firma_figlia, (LPARAM)&f); EnumWindows(firma_altra, (LPARAM)&f);
    int a = f.fascia.bottom - f.fascia.top; printf("FIRMA %ldx%ld @%ld,%ld, finestre di dialogo %d, altre finestre %d, fascia di avviso %s, alta %d a %ld, foglio a %d\n", f.r.right - f.r.left, f.r.bottom - f.r.top, f.r.left, f.r.top, f.dialoghi, f.altre, a ? "si" : "no", a, a ? f.fascia.top - f.r.top : 0, f.foglio);
    if (a) printf("FASCIA %ld %ld %ld %d\n", f.fascia.left, f.fascia.top, f.fascia.right - f.fascia.left, a); return 0;
}
// --- senza Office, per provare questi comandi: un'automazione che dice sempre si' e rifiuta i salvataggi dopo HMLFINTO secondi, e una finestra col suo menu
struct Finta : IDispatch
{
    std::vector<std::wstring> nomi; ULONG conta = 1; std::wstring classe;
    STDMETHODIMP QueryInterface(REFIID, void **o) { *o = this; AddRef(); return S_OK; }
    STDMETHODIMP_(ULONG) AddRef() { return ++conta; }
    STDMETHODIMP_(ULONG) Release() { return --conta; }
    STDMETHODIMP GetTypeInfoCount(UINT *n) { *n = 0; return S_OK; }
    STDMETHODIMP GetTypeInfo(UINT, LCID, ITypeInfo **) { return E_NOTIMPL; }
    STDMETHODIMP GetIDsOfNames(REFIID, LPOLESTR *n, UINT, LCID, DISPID *id) { nomi.push_back(*n); *id = (DISPID)nomi.size(); return S_OK; }
    STDMETHODIMP Invoke(DISPID id, REFIID, LCID, WORD tipo, DISPPARAMS *p, VARIANT *r, EXCEPINFO *e, UINT *)
    {
        std::wstring n = nomi[id - 1], f; bool tardi = GetTickCount() - partenza > 1000u * atoi(getenv("HMLFINTO")), scrive = n == L"SaveAs" || n == L"SaveCopyAs" || n == L"ExportAsFixedFormat"; if (tipo == DISPATCH_PROPERTYPUT) return S_OK;
        for (UINT i = 0; i < p->cArgs; i++) if (p->rgvarg[i].vt == VT_BSTR) f = p->rgvarg[i].bstrVal;
        if (tardi && (scrive || f == L"C:\\secondo.rtf"))
        {
            if (!scrive) { WNDCLASSW c = {}; c.lpfnWndProc = DefWindowProcW; c.lpszClassName = L"NUIDialog"; c.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1); RegisterClassW(&c); CreateWindowExW(WS_EX_TOPMOST, L"NUIDialog", L"Dialogo finto", WS_CAPTION | WS_VISIBLE, 300, 300, 400, 200, NULL, NULL, NULL, NULL); }
            e->bstrDescription = SysAllocString(L"rifiuto finto"); e->scode = E_FAIL; return DISP_E_EXCEPTION;
        }
        if (scrive) { FILE *o = _wfopen(f.c_str(), L"w"); if (o) { fputs("prova", o); fclose(o); } return S_OK; }
        if (n == L"GetEnabledMso") { r->vt = VT_BOOL; r->boolVal = tardi ? VARIANT_FALSE : VARIANT_TRUE; return S_OK; }
        if (n == L"Quit") { HWND h = FindWindowW(classe.c_str(), NULL); if (h) PostMessageW(h, WM_CLOSE, 0, 0); return S_OK; }
        if (n == L"Count" || n == L"Value2" || n == L"Text") { *r = V(n == L"Count" ? L"2" : L"42"); return S_OK; }
        if (!r) return S_OK; r->vt = VT_DISPATCH; r->pdispVal = this; AddRef(); return S_OK;
    }
};
static IDispatch *finta(const WCHAR *prog)
{
    bool x = !wcscmp(prog, L"Excel.Application"), w = !wcscmp(prog, L"Word.Application"); std::wstring r = std::wstring(L"\"C:\\Program Files\\Microsoft Office\\root\\Office16\\") + (x ? L"EXCEL.EXE\" finestra-finta XLMAIN" : w ? L"WINWORD.EXE\" finestra-finta OpusApp" : L"POWERPNT.EXE\" finestra-finta PPTFrameClass");
    STARTUPINFOW s = {}; s.cb = sizeof(s); PROCESS_INFORMATION q; bool ok = CreateProcessW(NULL, &r[0], NULL, NULL, FALSE, 0, NULL, NULL, &s, &q); Sleep(4000); dice("avvio finto", ok); Finta *f = new Finta; f->classe = x ? L"XLMAIN" : w ? L"OpusApp" : L"PPTFrameClass"; return f;
}
// Con il quinto giro Excel finto conta le sue partenze: alla 2 non accetta la misura chiesta, alle pari mostra dopo 25 s una fascia di avviso,
// dalla 3 il menu si apre solo la prima volta e dopo un clic, alla 5 il programma resta acceso dopo la chiusura
static int partenze;
static LRESULT CALLBACK finestra_finta(HWND h, UINT m, WPARAM w, LPARAM l)
{
    static HWND menu, fascia, foglio; static int aperture, misure; static bool sbloccato = true;
    if (partenze && m == WM_CREATE) { foglio = CreateWindowExW(0, L"XLDESK", L"", WS_CHILD | WS_VISIBLE, 0, 180, 3000, 10, h, NULL, NULL, NULL); SetTimer(h, 7, 25000, NULL); }
    if (partenze && m == WM_TIMER && !fascia && partenze % 2 == 0) { fascia = CreateWindowExW(0, L"NetUIHWND", L"avviso finto", WS_CHILD | WS_VISIBLE, 0, 150, 3000, 30, h, NULL, NULL, NULL); SetWindowPos(foglio, 0, 0, 210, 0, 0, SWP_NOSIZE | SWP_NOZORDER); }
    if (partenze == 2 && m == WM_WINDOWPOSCHANGING && ((WINDOWPOS *)l)->cx == 1000 && ((WINDOWPOS *)l)->cy == 640) ((WINDOWPOS *)l)->flags |= SWP_NOSIZE | SWP_NOMOVE;
    if (partenze >= 3 && m == WM_LBUTTONDOWN) sbloccato = true;
    if (partenze >= 3 && m == WM_RBUTTONUP) { if (!sbloccato) return 0; sbloccato = false; aperture = 5; }
    if (partenze == 5 && m == WM_DESTROY) { ShowWindow(h, SW_HIDE); Sleep(1000); PostQuitMessage(5); return 0; }
    if (m == WM_RBUTTONUP) { aperture++; if (!menu) menu = CreateWindowExW(WS_EX_TOPMOST | WS_EX_NOACTIVATE, L"Net UI Tool Window", L"menu finto", WS_POPUP | WS_BORDER, 700, 400, 200, 200, h, NULL, NULL, NULL); ShowWindow(menu, SW_SHOWNA); return 0; }
    if ((m == WM_KEYDOWN && w == VK_ESCAPE && menu && aperture != 3) || (m == WM_LBUTTONDOWN && menu)) { DestroyWindow(menu); menu = NULL; return 0; }      // il terzo menu non si chiude con Esc
    if (m == WM_SIZE && (++misure == 9 || misure == 30)) for (DWORD t = GetTickCount(); GetTickCount() - t < 9000;) { RECT r; GetWindowRect(h, &r); InvalidateRect(h, &r, FALSE); }       // e due volte la finestra lavora a vuoto
    if (m == WM_DESTROY) PostQuitMessage(0);
    return DefWindowProcW(h, m, w, l);
}
static int apri_finta(const WCHAR *classe)
{
    WNDCLASSW c = {}; c.lpfnWndProc = finestra_finta; c.lpszClassName = classe; c.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1); RegisterClassW(&c); c.lpfnWndProc = DefWindowProcW; c.lpszClassName = L"Net UI Tool Window"; RegisterClassW(&c);
    c.lpszClassName = L"XLDESK"; RegisterClassW(&c); c.lpszClassName = L"NetUIHWND"; RegisterClassW(&c);
    if (getenv("HMLQUINTO")) LoadLibraryW(L"d2d1.dll");      // cosi' si prova anche il controllo della libreria aperta
    if (getenv("HMLQUINTO") && !wcscmp(classe, L"XLMAIN")) { FILE *f = _wfopen(L"C:\\partenze.txt", L"r"); if (f) { if (fscanf(f, "%d", &partenze) != 1) partenze = 0; fclose(f); } partenze++; f = _wfopen(L"C:\\partenze.txt", L"w"); if (f) { fprintf(f, "%d", partenze); fclose(f); } }
    HWND h = CreateWindowExW(0, classe, L"Finestra finta", WS_OVERLAPPEDWINDOW | WS_MAXIMIZE | WS_VISIBLE, 0, 0, 1000, 700, NULL, NULL, NULL, NULL); MSG m; if (!h) return 1; while (GetMessageW(&m, NULL, 0, 0) > 0) { TranslateMessage(&m); DispatchMessageW(&m); } if (m.wParam == 5) Sleep(200000); return 0;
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
    int c = 0; WCHAR **v = CommandLineToArgvW(GetCommandLineW(), &c); std::wstring a = c > 1 ? v[1] : L""; if (c > 1 && !wcscmp(v[c - 1], L"piano")) { piano = true; limite = 1200; } SetProcessDPIAware();
    if (a == L"cade") { *(volatile int *)0 = 1; return 0; }     // apposta: prova del rapporto delle cadute
    if (a == L"mostra" && c > 2) return mostra(_wtoi(v[2]));
    if (a == L"servizio") { WCHAR n[] = L"provafinestre"; SERVICE_TABLE_ENTRYW t[] = { { n, servizio }, { NULL, NULL } }; return !StartServiceCtrlDispatcherW(t); }
    if (a == L"guarda" && c > 2) return guarda(v[2]);
    if (a == L"finestra" && c > 2) return finestra(v[2]);
    if (a == L"quante" && c > 2) { int n; cerca(v[2], &n); printf("finestre %s: %d\n", utf(v[2]).c_str(), n); return 0; }
    if (a == L"viva" && c > 2) { HWND h = cerca(v[2]); printf("finestra %s, risponde %s\n", h ? "presente" : "assente", h && viva(h) ? "si" : "no"); return 0; }
    if (a == L"attiva" && c > 2) { HWND h = cerca(v[2]); if (h) { SetForegroundWindow(h); Sleep(800); } printf("finestra %s, davanti %s\n", !h ? "assente" : IsWindowEnabled(h) ? "libera" : "bloccata", h && GetForegroundWindow() == h ? "si" : "no"); return 0; }
    if (a == L"titolo" && c > 2) { HWND h = cerca(v[2]); WCHAR t[200] = L""; int n; cerca(v[2], &n); if (h) InternalGetWindowText(h, t, 200); printf("titolo della finestra: '%s', finestre %d\n", utf(t).c_str(), n); return 0; }
    if (a == L"stato-excel")        // Excel già acceso: quali comandi tiene accesi? Si legge soltanto
    {
        static const CLSID x = { 0x00024500, 0, 0, { 0xC0, 0, 0, 0, 0, 0, 0, 0x46 } }; static const WCHAR *n[] = { L"FileSaveAs", L"FileNewDefault", L"Paste", L"Bold", L"FilePrint", L"SheetInsert" };
        IUnknown *u = NULL; IDispatch *d = NULL; CoInitialize(NULL); HRESULT hr = GetActiveObject(x, NULL, &u); if (u) { u->QueryInterface(IID_IDispatch, (void **)&d); u->Release(); }
        if (!d) { printf("COMANDI di Excel: non si leggono, 0x%08lx\n", (unsigned long)hr); CoUninitialize(); return 0; }
        tenuti.push_back(d);
        IDispatch *b = ogg(d, L"CommandBars"); printf("COMANDI di Excel:"); for (int i = 0; i < 6; i++) { VARIANT q; bool ok = chiama(b, DISPATCH_METHOD, L"GetEnabledMso", Lista(1, V(n[i])), &q); printf(" %s %s;", utf(n[i]).c_str(), !ok ? errore.c_str() : q.vt == VT_BOOL && q.boolVal ? "acceso" : "spento"); }
        puts(""); lascia_fino(0); CoUninitialize(); return 0;
    }
    if (a == L"chiudi" && c > 2)    // come con la X della finestra; se Office chiede qualcosa non si risponde
    {
        HWND h, ultima = NULL; for (int i = 0; i < 120; i++, Sleep(500))
        {
            if (!(h = cerca(v[2]))) { printf("CHIUSO normalmente dopo %d s\n", i / 2); return 0; }
            HWND q = dialogo_di(h); if (q) { WCHAR t[200] = L""; InternalGetWindowText(q, t, 200); printf("NON CHIUSO: Office chiede '%s', non rispondo\n", utf(t).c_str()); return 0; }
            if (h != ultima) { printf("CHIUDO la finestra alle %.1f\n", ora()); fflush(stdout); PostMessageW(h, WM_CLOSE, 0, 0); ultima = h; }
        }
        puts("NON CHIUSO: la finestra è ancora aperta dopo 60 s"); return 0;
    }
    if (a == L"metti" && c > 6)     // sempre nello stesso punto e grande uguale, con il puntatore lontano: per confrontare due disegni
    {
        HWND h = cerca(v[2]); int x = _wtoi(v[3]), y = _wtoi(v[4]), w = _wtoi(v[5]), t = _wtoi(v[6]); if (!h) { puts("finestra assente"); return 0; }
        ShowWindowAsync(h, SW_RESTORE); aspetta(h, 3, 0, 0, 0, 0); SetWindowPos(h, 0, x, y, w, t, SWP_NOZORDER | SWP_ASYNCWINDOWPOS); bool r = aspetta(h, 0, x, y, w, t); SetForegroundWindow(h); SetCursorPos(x + w / 2, y + t + 25); RECT q; GetWindowRect(h, &q);
        printf("finestra messa a posto: %s, %ldx%ld @%ld,%ld\n", r ? "si" : "no", q.right - q.left, q.bottom - q.top, q.left, q.top); return 0;
    }
    if (a == L"menu" && c > 3) return menu(_wtoi(v[2]), _wtoi(v[3]));
    if (a == L"menutempi" && c > 4) return menu_tempi(_wtoi(v[2]), _wtoi(v[3]), v[4]);
    if (a == L"menuprova" && c > 5) return menu_prova(_wtoi(v[2]), _wtoi(v[3]), v[4], v[5], c > 6);
    if (a == L"firma" && c > 2) return firma(v[2]);
    if (a == L"finestra-finta" && c > 2) return apri_finta(v[2]);
    if (a == L"clicca" && c > 3) { SetCursorPos(_wtoi(v[2]), _wtoi(v[3])); Sleep(300); mouse(MOUSEEVENTF_LEFTDOWN); mouse(MOUSEEVENTF_LEFTUP); return 0; }
    if ((a == L"file" || a == L"esc") && cerca(L"NUIDialog")) { puts("FERMO: c'è una finestra di dialogo, non premo niente"); return 0; }
    if (a == L"file") { tasto(VK_MENU, false); tasto('F', false); tasto('F', true); tasto(VK_MENU, true); return 0; }
    if (a == L"esc") { tasto(VK_ESCAPE, false); tasto(VK_ESCAPE, true); return 0; }
    if (FAILED(OleInitialize(NULL))) return 2;
    int r = 2;
    if (a == L"word") r = word();
    else if (a == L"excel") r = excel();
    else if (a == L"powerpoint") r = powerpoint();
    else if (a == L"powerpoint-presto" || a == L"powerpoint-tardi") r = powerpoint_dubbi(a == L"powerpoint-presto");
    else if (a == L"powerpoint-licenza" && c > 3) r = powerpoint_licenza(_wtoi(v[2]), v[3]);
    else puts("uso: comando sconosciuto");
    lascia_fino(0); OleUninitialize(); 
    if (acceso_ancora) { double da = ora(); fflush(stdout); bool u = WaitForSingleObject(acceso_ancora, 120000) == WAIT_OBJECT_0; printf(u ? "PROGRAMMA uscito da solo %.1f s dopo la chiusura e il rilascio\n" : "PROGRAMMA ancora acceso %.1f s dopo la chiusura e il rilascio\n", ora() - da); }
    printf("USO uscito alle %.1f\n", ora()); return r;
}
