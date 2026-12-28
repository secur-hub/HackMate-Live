// Prove nostre, una per correzione. Senza argomenti lancia tutte le prove, ognuna in un processo suo, perché
// senza la correzione molte si chiudono o si bloccano.   prove.exe [nome-della-prova]
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <objidl.h>
#include <servprov.h>
#include <exdisp.h>
#include <shlguid.h>
#include <wincrypt.h>
#include <wintrust.h>
#include <d3d11.h>
#include <d3d10.h>
#include <float.h>
#include <dxgi1_2.h>
#include <d2d1_1.h>
#include <d2d1effects.h>
#include <d2d1effectauthor.h>
#include <d3dcompiler.h>
#include <math.h>
#include <webservices.h>
#include <taskschd.h>

#define FN(tipo, dll, nome) ((tipo)(void *)GetProcAddress(LoadLibraryA(dll), nome))
#define SERVE(x) do { if (!(x)) { printf("     riga %d: %s\n", __LINE__, #x); return 1; } } while (0)
#define BENE(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("     riga %d: %s = %08lx\n", __LINE__, #x, (long)h_); return 1; } } while (0)

static const GUID vuoto = {0};
static const GUID iid_sconosciuto = {0x00000000,0,0,{0xc0,0,0,0,0,0,0,0x46}};

/* 29 */
static int t_sicurezza() {      // va per prima: più avanti altre prove possono far partire il servizio da sole
    SC_HANDLE m = OpenSCManagerW(NULL, NULL, SC_MANAGER_CONNECT), s = m ? OpenServiceW(m, L"SamSs", SERVICE_QUERY_STATUS) : NULL; SERVICE_STATUS st; SERVE(s && QueryServiceStatus(s, &st));
    printf("     SamSs, stato %lu\n", st.dwCurrentState); SERVE(st.dwCurrentState == SERVICE_RUNNING); return 0;
}
/* 30 */
static int t_kerberos() {       // 16 = Kerberos, 10 = NTLM
    auto r = FN(LONG (WINAPI *)(WCHAR *, ULONG, void *, void *), "rpcrt4", "RpcServerRegisterAuthInfoW"); LONG n = r(NULL, 10, NULL, NULL), k = r(NULL, 16, NULL, NULL);
    printf("     registrazione: NTLM %ld, Kerberos %ld\n", n, k); return n || k;
}
/* 02 */
static int t_popup() {
    auto f = FN(BOOL (WINAPI *)(const POINT *, const SIZE *, UINT, RECT *, RECT *), "user32", "CalculatePopupWindowPosition");
    SERVE(f);
    MONITORINFO mi = {sizeof(mi)}; POINT a = {100, 100}; SIZE s = {50, 30}; RECT r, e = {90, 90, 140, 120};
    SERVE(GetMonitorInfoW(MonitorFromPoint(a, MONITOR_DEFAULTTONEAREST), &mi));
    SERVE(f(&a, &s, 0, NULL, &r) && r.left == 100 && r.top == 100 && r.right == 150 && r.bottom == 130);
    SERVE(f(&a, &s, TPM_RIGHTALIGN | TPM_BOTTOMALIGN, NULL, &r) && r.left == 50 && r.top == 70);
    SERVE(f(&a, &s, TPM_VERTICAL, &e, &r) && r.top == 120);           // sotto la zona da non coprire
    a.x = mi.rcMonitor.right - 5; a.y = mi.rcMonitor.bottom - 5;
    SERVE(f(&a, &s, 0, NULL, &r) && r.right == mi.rcMonitor.right && r.bottom == mi.rcMonitor.bottom);
    SERVE(!f(NULL, &s, 0, NULL, &r));
    return 0;
}
/* 03 */
static int t_filtro() {
    auto f = FN(HRESULT (WINAPI *)(IUnknown *), "combase", "CoRegisterActivationFilter"); SERVE(f);
    static void *v[8]; static void **o = v;     // mai chiamato, basta che non sia nullo
    BENE(CoInitializeEx(NULL, COINIT_MULTITHREADED)); SERVE(f((IUnknown *)&o) == S_OK && f(NULL) == E_INVALIDARG);
    return 0;
}
/* 04 */
static int t_nomecorto() {
    auto w = FN(BOOL (WINAPI *)(HANDLE, LPCWSTR), "kernel32", "SetFileShortNameW");
    auto a = FN(BOOL (WINAPI *)(HANDLE, LPCSTR), "kernel32", "SetFileShortNameA"); SERVE(w && a);
    WCHAR d[MAX_PATH], p[MAX_PATH]; GetTempPathW(MAX_PATH, d); GetTempFileNameW(d, L"hm", 0, p);
    HANDLE h = CreateFileW(p, GENERIC_ALL, 0, NULL, CREATE_ALWAYS, FILE_FLAG_DELETE_ON_CLOSE, NULL); SERVE(h != INVALID_HANDLE_VALUE);
    SERVE(w(h, L"PROVA~1.TMP") && a(h, "PROVA~2.TMP") && !w(h, NULL) && !w(INVALID_HANDLE_VALUE, L"X")); CloseHandle(h);
    return 0;
}
struct Stato { GUID sku; int stato; DWORD resto, giorni; HRESULT perche; ULONGLONG fine; };
static bool non_attivo(void *h, GUID *id) {     // 24: una voce sola, stato 0 = non attivato, 0xC004F014 = nessuna chiave
    UINT n = 0; Stato *s = NULL;
    HRESULT r = FN(HRESULT (WINAPI *)(void *, GUID *, GUID *, LPCWSTR, UINT *, Stato **), "sppc", "SLGetLicensingStatusInformation")(h, id, NULL, NULL, &n, &s);
    if (FAILED(r)) { printf("     stato della licenza: errore %08lx\n", (long)r); return false; }
    printf("     stato della licenza: %u voci, stato %d, motivo %08lx\n", n, s ? s->stato : -1, s ? (long)s->perche : 0);
    return n == 1 && s && s->stato == 0 && s->perche == (HRESULT)0xC004F014;
}
/* 05: niente risulta mai installato, attivo o genuino */
static int t_licenze() {
    typedef void *H; H h = NULL; UINT n = 7; void *p = (void *)1; GUID id = {0x0ff1ce15,0xa989,0x479d,{0xaf,0x46,0xf2,0x75,0xc6,0x37,0x06,0x63}}, id2 = vuoto; DWORD dw = 0; int t = 0; BYTE b[4] = {0};
    auto apri = FN(HRESULT (WINAPI *)(H *), "sppc", "SLOpen"); SERVE(apri && apri(&h) == S_OK);
#define L(nome, ...) FN(HRESULT (WINAPI *)(__VA_ARGS__), "sppc", nome)
#define NEGA(e) do { HRESULT h_ = (e); if (SUCCEEDED(h_)) { printf("     riga %d: risposta non onesta %08lx\n", __LINE__, (long)h_); return 1; } } while (0)
    SERVE(non_attivo(h, &id));
    n = 7; NEGA(L("SLGetSLIDList", H, UINT, GUID *, UINT, UINT *, void **)(h, 0, &id, 1, &n, &p)); SERVE(n == 0 && !p);
    NEGA(L("SLGetInstalledProductKeyIds", H, GUID *, UINT *, void **)(h, &id, &n, &p)); SERVE(n == 0);
    NEGA(L("SLConsumeRight", H, GUID *, GUID *, LPCWSTR, void *)(h, &id, NULL, L"x", NULL));
    NEGA(L("SLGetProductSkuInformation", H, GUID *, LPCWSTR, int *, UINT *, void **)(h, &id, L"Name", &t, &n, &p));
    NEGA(L("SLGetGenuineInformation", GUID *, LPCWSTR, int *, UINT *, void **)(&id, L"x", &t, &n, &p));
    NEGA(L("SLGetPolicyInformationDWORD", H, LPCWSTR, DWORD *)(h, L"x", &dw));
    NEGA(L("SLInstallProofOfPurchase", H, LPCWSTR, LPCWSTR, UINT, BYTE *, GUID *)(h, L"msft:rm/algorithm/pkey/2009", L"NON-UNA-CHIAVE", 0, NULL, &id2));
    NEGA(L("SLInstallProofOfPurchaseEx", H, GUID *, GUID *, LPCWSTR, LPCWSTR, UINT, BYTE *, GUID *)(h, &id, &id, L"x", L"NON-UNA-CHIAVE", 0, NULL, &id2));
    NEGA(L("SLDepositOfflineConfirmationId", H, GUID *, LPCWSTR, LPCWSTR)(h, &id, L"0", L"0"));
    NEGA(L("SLReArm", H, GUID *, GUID *, DWORD)(h, &id, &id, 0));
    NEGA(L("SLSetGenuineInformation", GUID *, LPCWSTR, int, UINT, BYTE *)(&id, L"x", 4, 4, b));
    NEGA(L("SLSetCurrentProductKey", H, GUID *, GUID *)(h, &id, &id));
    NEGA(L("SLSetAuthenticationData", H, UINT, BYTE *)(h, 4, b));
    NEGA(L("SLPersistRTSPayloadOverride", H, GUID *, GUID *, BYTE *, DWORD)(h, &id, &id, b, 4));
    SERVE(L("SLInstallLicense", H, UINT, BYTE *, GUID *)(h, 4, b, &id2) == S_OK);
    SERVE(non_attivo(h, &id)); return 0;
}
/* 06: come fa Office, si intercetta RegOpenKeyExW/RegQueryValueExW di kernelbase e da lì si confrontano testi */
static LONG giri;
static void devia(void *da, void *a) {
    DWORD v; BYTE *p = (BYTE *)da; VirtualProtect(p, 16, PAGE_EXECUTE_READWRITE, &v);
#ifdef _WIN64
    p[0] = 0x48; p[1] = 0xb8; memcpy(p + 2, &a, 8); p[10] = 0xff; p[11] = 0xe0;
#else
    LONG d = (BYTE *)a - (p + 5); p[0] = 0xe9; memcpy(p + 1, &d, 4);
#endif
    FlushInstructionCache(GetCurrentProcess(), p, 16);
}
static LONG usa_lingua() {
    if (InterlockedIncrement(&giri) > 200) { printf("     ricorsione: la lingua richiama se stessa\n"); fflush(stdout); TerminateProcess(GetCurrentProcess(), 1); }
    WCHAR b[80]; CompareStringEx(L"sv-SE", 0, L"a", 1, L"b", 1, NULL, NULL, 0); GetLocaleInfoW(LOCALE_USER_DEFAULT, LOCALE_SLONGDATE, b, 80);
    return ERROR_FILE_NOT_FOUND;
}
static LONG WINAPI falso_apri(HKEY, LPCWSTR, DWORD, REGSAM, HKEY *k) { *k = 0; return usa_lingua(); }
static LONG WINAPI falso_leggi(HKEY, LPCWSTR, DWORD *, DWORD *, BYTE *, DWORD *) { return usa_lingua(); }
static int t_lingua() {
    HMODULE k = GetModuleHandleA("kernelbase"); void *a = (void *)GetProcAddress(k, "RegOpenKeyExW"), *b = (void *)GetProcAddress(k, "RegQueryValueExW");
    SERVE(a && b); devia(a, (void *)falso_apri); devia(b, (void *)falso_leggi);
    int r = CompareStringEx(L"sv-SE", 0, L"a", 1, L"b", 1, NULL, NULL, 0); WCHAR d[80];
    SERVE(r == CSTR_LESS_THAN); SERVE(GetLocaleInfoW(LOCALE_USER_DEFAULT, LOCALE_SLONGDATE, d, 80) > 0);
    printf("     chiamate intercettate: %ld\n", (long)giri);
    return 0;
}
/* 07: il semaforo dei certificati è rimasto occupato da un programma chiuso male */
static int t_certificati() {
    HANDLE s = CreateSemaphoreW(NULL, 0, 1, L"crypt32_root_semaphore"); SERVE(s);
    HCERTSTORE h = CertOpenStore(CERT_STORE_PROV_SYSTEM_W, 0, 0, CERT_SYSTEM_STORE_LOCAL_MACHINE | CERT_STORE_READONLY_FLAG, L"Root"); SERVE(h);
    CertCloseStore(h, 0); return 0;
}
/* 08 */
static int t_browser() {
    static const GUID sid = {0x4C96BE40,0x915C,0x11CF,{0x99,0xD3,0x00,0xAA,0x00,0x4A,0xE8,0x37}};
    BENE(OleInitialize(NULL)); IUnknown *w; IServiceProvider *sp; IUnknown *o = NULL;
    BENE(CoCreateInstance(CLSID_WebBrowser, NULL, CLSCTX_INPROC_SERVER, iid_sconosciuto, (void **)&w));
    BENE(w->QueryInterface(__uuidof(IServiceProvider), (void **)&sp));
    BENE(sp->QueryService(sid, iid_sconosciuto, (void **)&o)); SERVE(o); return 0;
}
/* 09 */
static int t_rete() {
    typedef void *H; DWORD v = 1;
    auto op = FN(H (WINAPI *)(LPCWSTR, DWORD, LPCWSTR, LPCWSTR, DWORD), "winhttp", "WinHttpOpen");
    auto co = FN(H (WINAPI *)(H, LPCWSTR, WORD, DWORD), "winhttp", "WinHttpConnect");
    auto rq = FN(H (WINAPI *)(H, LPCWSTR, LPCWSTR, LPCWSTR, LPCWSTR, LPCWSTR *, DWORD), "winhttp", "WinHttpOpenRequest");
    auto so = FN(BOOL (WINAPI *)(H, DWORD, void *, DWORD), "winhttp", "WinHttpSetOption");
    H s = op(L"prova", 1, NULL, NULL, 0), c = co(s, L"localhost", 80, 0), r = rq(c, L"GET", L"/", NULL, NULL, NULL, 0); SERVE(r);
    BOOL a = so(r, 140, &v, sizeof(v)), b = FN(BOOL (WINAPI *)(H, DWORD, void *, DWORD), "wininet", "InternetSetOptionW")(NULL, 11, &v, sizeof(v));
    if (!a || !b) printf("     winhttp %d, wininet %d\n", a, b);
    return !(a && b);
}
/* 10 */
static int t_disco() {
    auto f = FN(DWORD (WINAPI *)(HANDLE, DWORD, ULONG, void *, ULONG *), "virtdisk", "GetStorageDependencyInformation"); SERVE(f);
    HANDLE h = CreateFileW(L"C:\\windows\\system32\\kernel32.dll", GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD b[64] = {1}; ULONG u = 0; DWORD r = f(h, 0, sizeof(b), b, &u); if (r != 0xC03A0015) printf("     risposta %08lx\n", (long)r);
    return r != 0xC03A0015;
}
/* 13 */
static int t_pacchetti() {
    static const GUID iid6 = {0x0847e909,0x53cd,0x4e4f,{0x83,0x2e,0x57,0xd1,0x80,0xf6,0xe4,0x47}};
    const WCHAR *n = L"Windows.Management.Deployment.PackageManager"; void *s; IUnknown *u, *q;
    BENE(FN(HRESULT (WINAPI *)(int), "combase", "RoInitialize")(1));
    BENE(FN(HRESULT (WINAPI *)(LPCWSTR, UINT, void **), "combase", "WindowsCreateString")(n, lstrlenW(n), &s));
    BENE(FN(HRESULT (WINAPI *)(void *, IUnknown **), "combase", "RoActivateInstance")(s, &u));
    BENE(u->QueryInterface(iid6, (void **)&q)); void *op = (void *)1;
    // onesto: o risponde subito di no, o dà un'operazione che finisce in errore; mai «installato»
    static const GUID info = {0x36,0,0,{0xc0,0,0,0,0,0,0,0x46}}; HRESULT h = (*(HRESULT (WINAPI ***)(void *, void *, void **))q)[6](q, NULL, &op), e = S_OK; int stato = 0; void *a;
    if (SUCCEEDED(h)) { SERVE(op && op != (void *)1); BENE(((IUnknown *)op)->QueryInterface(info, &a)); auto t = *(HRESULT (WINAPI ***)(void *, void *))a;
        for (int i = 0; i < 100 && !stato; i++) { BENE(t[7](a, &stato)); if (!stato) Sleep(20); } BENE(t[8](a, &e)); }
    printf("     risposta %08lx, stato %d, errore %08lx\n", (long)h, stato, (long)e); return !(FAILED(h) || (stato == 3 && FAILED(e)));
}
/* 14 */
static int t_accessibilita() {
    static const GUID clsid = {0x6e29fabf,0x9977,0x42d1,{0x8d,0x0e,0xca,0x7e,0x61,0xad,0x87,0xe6}}, iid = {0x8609c4ec,0x4a1a,0x4d88,{0xa3,0x57,0x5a,0x66,0xe0,0x60,0xe1,0xcf}};
    struct { GUID g; LPCWSTR n; int t; } p = {{0x12345678,1,2,{3,4,5,6,7,8,9,10}}, L"Prova", 1}; IUnknown *r; int a = 0, b = 0;
    BENE(CoInitializeEx(NULL, COINIT_MULTITHREADED)); BENE(CoCreateInstance(clsid, NULL, CLSCTX_INPROC_SERVER, iid, (void **)&r));
    auto f = (*(HRESULT (WINAPI ***)(void *, void *, int *))r)[3]; BENE(f(r, &p, &a)); BENE(f(r, &p, &b)); printf("     numero assegnato %d\n", a);
    SERVE(a >= 35000 && a == b); return 0;
}
/* 16 */
static int t_video() {
    IUnknown *s = NULL; void *b = NULL;
    BENE(FN(HRESULT (WINAPI *)(IUnknown *, IUnknown **), "evr", "MFCreateVideoSampleFromSurface")(NULL, &s));
    /* IMFSample::ConvertToContiguousBuffer è la posizione 41 */
    HRESULT h = (*(HRESULT (WINAPI ***)(void *, void **))s)[41](s, &b); printf("     risposta %08lx\n", (long)h); return h == E_NOTIMPL;
}
/* 18 */
static int t_msi() {
    HKEY k; WCHAR p[MAX_PATH]; DWORD n = MAX_PATH; const WCHAR *f = L"C:\\windows\\system32\\kernel32.dll";
    SERVE(!RegCreateKeyExW(HKEY_LOCAL_MACHINE, L"Software\\Microsoft\\Windows\\CurrentVersion\\Installer\\UserData\\S-1-5-18\\Components\\11111111222233334444555555555555", 0, NULL, 0, KEY_ALL_ACCESS | KEY_WOW64_64KEY, NULL, &k, NULL));
    RegSetValueExW(k, L"AAAAAAAABBBBCCCCDDDDEEEEEEEEEEEE", 0, REG_SZ, (const BYTE *)f, (lstrlenW(f) + 1) * 2); RegCloseKey(k);
    SERVE(!RegCreateKeyExW(HKEY_LOCAL_MACHINE, L"Software\\Classes\\Installer\\Products\\AAAAAAAABBBBCCCCDDDDEEEEEEEEEEEE", 0, NULL, 0, KEY_ALL_ACCESS | KEY_WOW64_64KEY, NULL, &k, NULL)); RegCloseKey(k);
    int r = FN(int (WINAPI *)(LPCWSTR, LPCWSTR, LPWSTR, DWORD *), "msi", "MsiGetComponentPathW")(L"", L"{11111111-2222-3333-4444-555555555555}", p, &n);
    printf("     stato %d\n", r); SERVE(r == 3 && !lstrcmpiW(p, f)); return 0;
}
/* 19: un contenitore che, come quello di Office, non lascia leggere ciò che non è mai stato scritto */
struct Memoria : ILockBytes {
    BYTE *d, *s; ULONGLONG n = 0; LONG r = 1; int male = 0, svuotato = 0; enum { M = 1 << 20 };
    Memoria() { d = (BYTE *)calloc(M, 1); s = (BYTE *)calloc(M, 1); }
    HRESULT WINAPI QueryInterface(REFIID i, void **o) { if (i == iid_sconosciuto || i == __uuidof(ILockBytes)) { *o = this; AddRef(); return S_OK; } *o = NULL; return E_NOINTERFACE; }
    ULONG WINAPI AddRef() { return ++r; } ULONG WINAPI Release() { return --r; }
    HRESULT WINAPI ReadAt(ULARGE_INTEGER o, void *b, ULONG c, ULONG *l) {
        if (l) *l = 0; if (o.QuadPart >= n) return S_OK; if (o.QuadPart + c > n) c = n - o.QuadPart;
        for (ULONG i = 0; i < c; i++) if (!s[o.QuadPart + i]) { male++; return STG_E_READFAULT; }
        memcpy(b, d + o.QuadPart, c); if (l) *l = c; return S_OK; }
    HRESULT WINAPI WriteAt(ULARGE_INTEGER o, const void *b, ULONG c, ULONG *l) {
        if (l) *l = 0; if (o.QuadPart + c > M) return STG_E_MEDIUMFULL; memcpy(d + o.QuadPart, b, c); memset(s + o.QuadPart, 1, c);
        if (o.QuadPart + c > n) n = o.QuadPart + c; if (l) *l = c; return S_OK; }
    HRESULT WINAPI Flush() { svuotato++; return S_OK; } HRESULT WINAPI SetSize(ULARGE_INTEGER c) { if (c.QuadPart > M) return STG_E_MEDIUMFULL; n = c.QuadPart; return S_OK; }
    HRESULT WINAPI LockRegion(ULARGE_INTEGER, ULARGE_INTEGER, DWORD) { return S_OK; } HRESULT WINAPI UnlockRegion(ULARGE_INTEGER, ULARGE_INTEGER, DWORD) { return S_OK; }
    HRESULT WINAPI Stat(STATSTG *t, DWORD) { memset(t, 0, sizeof(*t)); t->type = STGTY_LOCKBYTES; t->cbSize.QuadPart = n; t->grfMode = STGM_READWRITE; return S_OK; }
};
static int t_documento() {
    Memoria *m = new Memoria; IStorage *g; IStream *f; static BYTE a[20000], b[20000]; ULONG n; DWORD md = STGM_READWRITE | STGM_SHARE_EXCLUSIVE;
    BENE(CoInitialize(NULL)); for (int i = 0; i < 20000; i++) a[i] = i * 7;
    HRESULT h = StgCreateDocfileOnILockBytes(m, STGM_CREATE | md, 0, &g); if (SUCCEEDED(h)) h = g->CreateStream(L"grafico", STGM_CREATE | md, 0, 0, &f);
    if (SUCCEEDED(h)) h = f->Write(a, sizeof(a), &n); if (SUCCEEDED(h)) { f->Release(); h = g->Commit(0); }
    if (SUCCEEDED(h)) { g->Release(); h = StgOpenStorageOnILockBytes(m, NULL, md, NULL, 0, &g); }
    if (SUCCEEDED(h)) h = g->OpenStream(L"grafico", NULL, md, 0, &f); if (SUCCEEDED(h)) h = f->Read(b, sizeof(b), &n);
    printf("     esito %08lx, letture di blocchi mai scritti %d\n", (long)h, m->male);
    return FAILED(h) || m->male || memcmp(a, b, sizeof(a));
}
/* 27: un file che non è un documento composto non va svuotato */
static int t_svuota() {
    Memoria *m = new Memoria; IStorage *g = NULL; ULARGE_INTEGER z; z.QuadPart = 0; static BYTE a[4096] = "PK"; m->WriteAt(z, a, sizeof(a), NULL);
    HRESULT h = StgOpenStorageOnILockBytes(m, NULL, STGM_READWRITE | STGM_SHARE_EXCLUSIVE, NULL, 0, &g);
    printf("     esito %08lx, svuotato %d volte\n", (long)h, m->svuotato); return SUCCEEDED(h) || m->svuotato;
}
/* 23: dopo la verifica il programma libera i suoi dati, poi chiude con dati nuovi */
static int t_firma() {
    GUID az = {0x00aac56b,0xcd44,0x11d0,{0x8c,0xc2,0x00,0xc0,0x4f,0xc2,0x95,0xee}}; DWORD v;
    auto f = FN(LONG (WINAPI *)(HWND, GUID *, void *), "wintrust", "WinVerifyTrust"); SERVE(f);
    WINTRUST_FILE_INFO fi; memset(&fi, 0, sizeof(fi)); fi.cbStruct = sizeof(fi); fi.pcwszFilePath = L"C:\\windows\\system32\\kernel32.dll";
    // Con un file firmato (HM_FIRMATO) Wine tiene il file aperto fino alla chiusura, ed è lì che toccava i dati vecchi.
    static WCHAR firmato[MAX_PATH]; if (GetEnvironmentVariableW(L"HM_FIRMATO", firmato, MAX_PATH)) fi.pcwszFilePath = firmato;
    BYTE *pag = (BYTE *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); WINTRUST_DATA *d = (WINTRUST_DATA *)pag; WINTRUST_FILE_INFO *df = (WINTRUST_FILE_INFO *)(pag + 2048);
    *df = fi; d->cbStruct = sizeof(*d); d->dwUIChoice = 2; d->dwUnionChoice = 1; d->pFile = df; d->dwStateAction = 1;
    LONG r = f((HWND)INVALID_HANDLE_VALUE, &az, d); WINTRUST_DATA c = *d; WINTRUST_FILE_INFO cf = *df; c.pFile = &cf; c.dwStateAction = 2;
    printf("     verifica %08lx, stato %d\n", (long)r, c.hWVTStateData != NULL); SERVE(c.hWVTStateData); VirtualProtect(pag, 4096, PAGE_NOACCESS, &v);
    f((HWND)INVALID_HANDLE_VALUE, &az, &c); return 0;
}
/* 25 */
static int t_configurazione() {
    BOOL b = FALSE; UINT32 n = 5, l = 5, p = 0;
    auto o = FN(BOOL (WINAPI *)(BOOL *), "kernel32", "OOBEComplete"); auto f = FN(LONG (WINAPI *)(LPCWSTR, UINT32, UINT32 *, WCHAR **, UINT32 *, WCHAR *, UINT32 *), "kernel32", "FindPackagesByPackageFamily");
    SERVE(o && f); SERVE(o(&b) && b); SERVE(!f(L"Microsoft.Prova_8wekyb3d8bbwe", 0x10, &n, NULL, &l, NULL, &p) && n == 0 && l == 0); return 0;
}
/* 26 */
static int t_analisi() {
    static const GUID iid2 = {0x101704ea,0xa7f9,0x46d2,{0xab,0x94,0x01,0x68,0x65,0xaf,0xdb,0x25}}; const WCHAR *n = L"Windows.System.Profile.AnalyticsInfo"; void *s, *f = NULL, *o = NULL, *m = NULL; UINT32 q = 9;
    BENE(FN(HRESULT (WINAPI *)(int), "combase", "RoInitialize")(1)); BENE(FN(HRESULT (WINAPI *)(LPCWSTR, UINT, void **), "combase", "WindowsCreateString")(n, lstrlenW(n), &s));
    BENE(FN(HRESULT (WINAPI *)(void *, const GUID *, void **), "combase", "RoGetActivationFactory")(s, &iid2, &f));
    BENE((*(HRESULT (WINAPI ***)(void *, void *, void **))f)[6](f, NULL, &o)); SERVE(o); BENE((*(HRESULT (WINAPI ***)(void *, void **))o)[8](o, &m)); SERVE(m);
    BENE((*(HRESULT (WINAPI ***)(void *, UINT32 *))m)[7](m, &q)); SERVE(q == 0); return 0;
}
/* 20 */
static int t_xml() {
    WS_XML_READER *r; WS_HEAP *hp; WCHAR *s = NULL; static BYTE x[] = "<t></t>";
    WS_XML_STRING nome = {1, (BYTE *)"t", NULL, 0}, ns = {0, NULL, NULL, 0};
    WS_ELEMENT_DESCRIPTION d; memset(&d, 0, sizeof(d)); d.elementLocalName = &nome; d.elementNs = &ns; d.type = WS_WSZ_TYPE;
    WS_XML_READER_TEXT_ENCODING enc; memset(&enc, 0, sizeof(enc)); enc.encoding.encodingType = WS_XML_READER_ENCODING_TYPE_TEXT; enc.charSet = WS_CHARSET_UTF8;
    WS_XML_READER_BUFFER_INPUT in; memset(&in, 0, sizeof(in)); in.input.inputType = WS_XML_READER_INPUT_TYPE_BUFFER; in.encodedData = x; in.encodedDataSize = sizeof(x) - 1;
#define W(n) FN(decltype(&n), "webservices", #n)
    BENE(W(WsCreateHeap)(1 << 16, 0, NULL, 0, &hp, NULL)); BENE(W(WsCreateReader)(NULL, 0, &r, NULL)); BENE(W(WsSetInput)(r, &enc.encoding, &in.input, NULL, 0, NULL));
    HRESULT h = W(WsReadElement)(r, &d, WS_READ_OPTIONAL_POINTER, hp, &s, sizeof(s), NULL); printf("     esito %08lx, testo %s\n", (long)h, s ? "vuoto" : "mancante");
    return FAILED(h) || !s || *s;
}
/* 22 */
static int t_fotocamera() {
    auto f = FN(HRESULT (WINAPI *)(IUnknown *, IUnknown **), "mfsensorgroup", "MFCreateSensorActivityMonitor"); SERVE(f);
    Memoria *m = new Memoria; IUnknown *o; BENE(f(m, &o)); SERVE(o->Release() == 0); SERVE(f(NULL, &o) == E_INVALIDARG); return 0;
}

/* ---------- grafica ---------- */
static ID3D11Device *dev; static ID3D11DeviceContext *imm; static D3D_FEATURE_LEVEL liv;
static ID2D1Factory1 *fab; static ID2D1DeviceContext *dc; static ID2D1Bitmap1 *tela;
static HRESULT scheda() {
    D3D_FEATURE_LEVEL l[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1, D3D_FEATURE_LEVEL_10_0, D3D_FEATURE_LEVEL_9_3, D3D_FEATURE_LEVEL_9_2, D3D_FEATURE_LEVEL_9_1};
    return D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, l, 7, D3D11_SDK_VERSION, &dev, &liv, &imm);
}
static int t_livello() {     // quanto offre il Mac: Direct2D di Wine chiede almeno 10_0
    BENE(scheda()); IDXGIDevice *g; IDXGIAdapter *a; DXGI_ADAPTER_DESC d; dev->QueryInterface(__uuidof(IDXGIDevice), (void **)&g); g->GetAdapter(&a); a->GetDesc(&d);
    printf("     livello Direct3D %x_%x, scheda «%ls», memoria %lu MB\n", liv >> 12, (liv >> 8) & 15, d.Description, (unsigned long)(d.DedicatedVideoMemory >> 20));
    SERVE(liv >= D3D_FEATURE_LEVEL_10_0); return 0;
}
static HRESULT prepara() {
    HRESULT h; IDXGIDevice *g; ID2D1Device *d; D2D1_FACTORY_OPTIONS o = {D2D1_DEBUG_LEVEL_NONE}; if (FAILED(h = scheda())) return h;
    if (FAILED(h = D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), &o, (void **)&fab))) return h;
    dev->QueryInterface(__uuidof(IDXGIDevice), (void **)&g); if (FAILED(h = fab->CreateDevice(g, &d))) return h;
    if (FAILED(h = d->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &dc))) return h;
    D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96; p.bitmapOptions = D2D1_BITMAP_OPTIONS_TARGET;
    D2D1_SIZE_U s = {64, 64}; if (FAILED(h = dc->CreateBitmap(s, NULL, 0, &p, &tela))) return h; dc->SetTarget(tela); return S_OK;
}
static DWORD punto(int x, int y) {
    D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96;
    p.bitmapOptions = (D2D1_BITMAP_OPTIONS)(D2D1_BITMAP_OPTIONS_CPU_READ | D2D1_BITMAP_OPTIONS_CANNOT_DRAW); D2D1_SIZE_U s = {64, 64}; ID2D1Bitmap1 *c; D2D1_MAPPED_RECT m; HRESULT h;
    if (FAILED(h = dc->CreateBitmap(s, NULL, 0, &p, &c)) || FAILED(h = c->CopyFromBitmap(NULL, tela, NULL)) || FAILED(h = c->Map(D2D1_MAP_OPTIONS_READ, &m))) { printf("     lettura: %08lx\n", (long)h); return 0xdeadbeef; }
    DWORD v = *(DWORD *)(m.bits + y * m.pitch + x * 4); c->Unmap(); c->Release(); return v;
}
static bool vicino(DWORD v, DWORD a) { for (int i = 0; i < 32; i += 8) if (abs((int)(v >> i & 255) - (int)(a >> i & 255)) > 3) return false; return true; }
static int atteso(const char *che, DWORD v, DWORD a) { printf("     %s: %08lx, atteso %08lx\n", che, (long)v, (long)a); return !vicino(v, a); }
static ID2D1SolidColorBrush *pennello(float r, float g, float b, float a) { D2D1_COLOR_F c = {r, g, b, a}; ID2D1SolidColorBrush *p = NULL; dc->CreateSolidColorBrush(&c, NULL, &p); return p; }
static void pulisci(float r, float g, float b, float a) { D2D1_COLOR_F c = {r, g, b, a}; dc->Clear(&c); }
static const D2D1_RECT_F tutto = {0, 0, 64, 64}, meta = {16, 16, 48, 48};
/* 01 */
static int t_contesti() {
    static const GUID c4 = {0x8c427831,0x3d90,0x4476,{0xb6,0x47,0xc4,0xfa,0xe3,0x49,0xe4,0xdb}}, c5 = {0x7836d248,0x68cc,0x4df6,{0xb9,0xe8,0xde,0x99,0x1b,0xf6,0x2e,0xb7}};
    BENE(prepara()); IUnknown *u; SERVE(SUCCEEDED(dc->QueryInterface(c4, (void **)&u))); SERVE(FAILED(dc->QueryInterface(c5, (void **)&u))); return 0;
}
/* 11 */
static int t_condivisa() {
    BENE(prepara()); D2D1_BITMAP_PROPERTIES p; memset(&p, 0, sizeof(p)); p.dpiX = p.dpiY = 96; ID2D1Bitmap *b; ID2D1Bitmap1 *b1;
    BENE(((ID2D1RenderTarget *)dc)->CreateSharedBitmap(__uuidof(ID2D1Bitmap), tela, &p, &b)); BENE(b->QueryInterface(__uuidof(ID2D1Bitmap1), (void **)&b1));
    printf("     opzioni %x, originale %x\n", (int)b1->GetOptions(), (int)tela->GetOptions()); return b1->GetOptions() != tela->GetOptions();
}
/* 15 */
static int t_livelli() {
    BENE(prepara()); auto n = pennello(0, 0, 0, 1); SERVE(n); D2D1_LAYER_PARAMETERS p; memset(&p, 0, sizeof(p)); p.contentBounds = {-1e6f, -1e6f, 1e6f, 1e6f}; p.maskTransform._11 = p.maskTransform._22 = 1; p.opacity = 0.5f; ID2D1Layer *l; dc->CreateLayer(NULL, &l);
    dc->BeginDraw(); pulisci(1, 1, 1, 1); ((ID2D1RenderTarget *)dc)->PushLayer(&p, l); dc->FillRectangle(&meta, n); dc->PopLayer(); BENE(dc->EndDraw(NULL, NULL));
    return atteso("nero al 50% su bianco", punto(32, 32), 0xff808080) | atteso("fuori", punto(4, 4), 0xffffffff);
}
static int t_lista() {
    BENE(prepara()); auto r = pennello(1, 0, 0, 1); ID2D1CommandList *l; BENE(dc->CreateCommandList(&l));
    dc->SetTarget(l); dc->BeginDraw(); dc->FillRectangle(&meta, r); HRESULT h = dc->EndDraw(NULL, NULL); BENE(l->Close()); dc->SetTarget(tela);
    dc->BeginDraw(); pulisci(1, 1, 1, 1); dc->DrawImage(l, NULL, NULL, D2D1_INTERPOLATION_MODE_LINEAR, D2D1_COMPOSITE_MODE_SOURCE_OVER); BENE(dc->EndDraw(NULL, NULL)); BENE(h);
    return atteso("disegno registrato", punto(32, 32), 0xffff0000);
}
static int t_ombra() {
    static const GUID ombra = {0xC67EA361,0x1863,0x4e69,{0x89,0xDB,0x69,0x5D,0x3E,0x9A,0x5B,0x6B}};
    BENE(prepara()); D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96;
    static DWORD px[32 * 32]; for (auto &x : px) x = 0xffffffff; D2D1_SIZE_U s = {32, 32}; ID2D1Bitmap1 *b; BENE(dc->CreateBitmap(s, px, 128, &p, &b));
    ID2D1Effect *e; BENE(dc->CreateEffect(ombra, &e)); e->SetInput(0, b); float dev = 4; e->SetValue(0, D2D1_PROPERTY_TYPE_FLOAT, (BYTE *)&dev, 4); ID2D1Image *o; e->GetOutput(&o); D2D1_POINT_2F q = {16, 16};
    dc->BeginDraw(); pulisci(1, 1, 1, 1); dc->DrawImage(o, &q, NULL, D2D1_INTERPOLATION_MODE_LINEAR, D2D1_COMPOSITE_MODE_SOURCE_OVER); BENE(dc->EndDraw(NULL, NULL));
    DWORD c = punto(32, 32), f = punto(13, 32); printf("     ombra: centro %08lx, bordo sfumato %08lx\n", (long)c, (long)f); return !((c & 255) < 40 && (f & 255) > 100 && (f & 255) < 250);
}
/* 21 */
static int t_sfumatura() {
    BENE(prepara()); D2D1_GRADIENT_STOP g[2] = {{0, {1, 0, 0, 0.5f}}, {1, {1, 0, 0, 0.5f}}}; ID2D1GradientStopCollection *c; ID2D1LinearGradientBrush *l;
    BENE(((ID2D1RenderTarget *)dc)->CreateGradientStopCollection(g, 2, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP, &c)); D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES p = {{0, 0}, {64, 0}}; BENE(dc->CreateLinearGradientBrush(&p, NULL, c, &l));
    dc->BeginDraw(); pulisci(0, 0, 0, 0); dc->FillRectangle(&tutto, l); BENE(dc->EndDraw(NULL, NULL)); if (atteso("rosso al 50%", punto(32, 32), 0x80800000)) return 1;
    D2D1_GRADIENT_STOP t[3] = {{0, {1, 0, 0, 1}}, {0.5f, {0, 1, 0, 1}}, {1, {0, 0, 1, 1}}}; ID2D1RadialGradientBrush *q; BENE(((ID2D1RenderTarget *)dc)->CreateGradientStopCollection(t, 3, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP, &c));
    BENE(dc->CreateLinearGradientBrush(&p, NULL, c, &l)); D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES z = {{32, 32}, {0, 0}, 32, 32}; BENE(dc->CreateRadialGradientBrush(&z, NULL, c, &q));
    dc->BeginDraw(); dc->FillRectangle(&tutto, l); BENE(dc->EndDraw(NULL, NULL)); int no = atteso("tre colori, a meta", punto(32, 32), 0xff00fb04) | atteso("tre colori, a tre quarti", punto(48, 32), 0xff007b84);
    dc->BeginDraw(); dc->FillRectangle(&tutto, q); BENE(dc->EndDraw(NULL, NULL)); return no | atteso("circolare, al centro", punto(32, 32), 0xfff40b00) | atteso("circolare, all'angolo", punto(1, 1), 0xff0000ff);
}
/* 28 */
static int converti(const char *hlsl, DXGI_FORMAT f, const float *v, const DWORD *e) {
    static const char *vs = "float4 main(uint i : SV_VertexID) : SV_Position { return float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1); }";
    auto comp = FN(decltype(&D3DCompile), "d3dcompiler_47", "D3DCompile"); ID3DBlob *a, *b, *m = NULL; ID3D11VertexShader *V; ID3D11PixelShader *P; ID3D11Buffer *B; ID3D11Texture2D *t, *s; ID3D11RenderTargetView *r;
    BENE(comp(vs, strlen(vs), NULL, NULL, NULL, "main", "vs_4_0", 0, 0, &a, &m)); HRESULT h = comp(hlsl, strlen(hlsl), NULL, NULL, NULL, "main", "ps_4_0", 0, 0, &b, &m); if (FAILED(h) && m) printf("     %s\n", (char *)m->GetBufferPointer()); BENE(h);
    BENE(dev->CreateVertexShader(a->GetBufferPointer(), a->GetBufferSize(), NULL, &V)); BENE(dev->CreatePixelShader(b->GetBufferPointer(), b->GetBufferSize(), NULL, &P));
    D3D11_BUFFER_DESC bd = {16, D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER}; D3D11_SUBRESOURCE_DATA sd = {v}; BENE(dev->CreateBuffer(&bd, &sd, &B));
    D3D11_TEXTURE2D_DESC td = {4, 4, 1, 1, f, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET}; BENE(dev->CreateTexture2D(&td, NULL, &t)); BENE(dev->CreateRenderTargetView(t, NULL, &r));
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ; BENE(dev->CreateTexture2D(&td, NULL, &s));
    D3D11_VIEWPORT vp = {0, 0, 4, 4, 0, 1}; imm->RSSetViewports(1, &vp); imm->OMSetRenderTargets(1, &r, NULL); imm->VSSetShader(V, NULL, 0); imm->PSSetShader(P, NULL, 0); imm->PSSetConstantBuffers(0, 1, &B); imm->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST); imm->Draw(3, 0);
    imm->CopyResource(s, t); D3D11_MAPPED_SUBRESOURCE q; BENE(imm->Map(s, 0, D3D11_MAP_READ, 0, &q)); DWORD *d = (DWORD *)((BYTE *)q.pData + q.RowPitch) + 4;
    printf("     %08lx %08lx %08lx %08lx\n", d[0], d[1], d[2], d[3]); return memcmp(d, e, 16) != 0;
}
static int t_interi() {     // conversioni che prima passavano da EXT_shader_integer_mix, a un canale e a più canali
    BENE(scheda()); float v[4] = {-3.7f, 5e9f, NAN, -5e9f}, u[4] = {-3.7f, 5e9f, 7.9f, 1e6f}; DWORD ev[4] = {(DWORD)-3, 0x7fffffff, 0, 0x80000000}, eu[4] = {0, 0xffffffff, 7, 1000000}; int no = 0;
    no |= converti("float4 v; int4 main() : SV_Target { return (int4)v; }", DXGI_FORMAT_R32G32B32A32_SINT, v, ev);
    no |= converti("float4 v; int4 main() : SV_Target { int4 r; r.x = (int)v.x; r.w = (int)v.w; r.y = (int)v.y; r.z = (int)v.z; return r; }", DXGI_FORMAT_R32G32B32A32_SINT, v, ev);
    no |= converti("float4 v; uint4 main() : SV_Target { return (uint4)v; }", DXGI_FORMAT_R32G32B32A32_UINT, u, eu); return no;
}
/* 12 */
static int t_present1() {
    BENE(scheda()); HWND w = CreateWindowExW(0, L"static", L"prova", WS_POPUP | WS_VISIBLE, 50, 50, 64, 64, NULL, NULL, NULL, NULL); IDXGIDevice *g; IDXGIAdapter *a; IDXGIFactory2 *f; IDXGISwapChain1 *s;
    dev->QueryInterface(__uuidof(IDXGIDevice), (void **)&g); g->GetAdapter(&a); BENE(a->GetParent(__uuidof(IDXGIFactory2), (void **)&f));
    DXGI_SWAP_CHAIN_DESC1 d; memset(&d, 0, sizeof(d)); d.Width = d.Height = 64; d.Format = DXGI_FORMAT_B8G8R8A8_UNORM; d.SampleDesc.Count = 1; d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount = 2; d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
    BENE(f->CreateSwapChainForHwnd(dev, w, &d, NULL, NULL, &s)); float col[2][4] = {{1, 0, 0, 1}, {0, 1, 0, 1}}; RECT r = {0, 0, 32, 32};
    for (int i = 0; i < 2; i++) {
        ID3D11Texture2D *t; ID3D11RenderTargetView *v; BENE(s->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&t)); BENE(dev->CreateRenderTargetView(t, NULL, &v)); imm->ClearRenderTargetView(v, col[i]); v->Release(); t->Release();
        DXGI_PRESENT_PARAMETERS p; memset(&p, 0, sizeof(p)); if (i) { p.DirtyRectsCount = 1; p.pDirtyRects = &r; } BENE(s->Present1(0, 0, &p));
    }
    ID3D11Texture2D *t, *c; D3D11_TEXTURE2D_DESC td; BENE(s->GetBuffer(1, __uuidof(ID3D11Texture2D), (void **)&t)); t->GetDesc(&td); td.Usage = D3D11_USAGE_STAGING; td.BindFlags = td.MiscFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    BENE(dev->CreateTexture2D(&td, NULL, &c)); imm->CopyResource(c, t); D3D11_MAPPED_SUBRESOURCE m; BENE(imm->Map(c, 0, D3D11_MAP_READ, 0, &m));
    DWORD in = *(DWORD *)((BYTE *)m.pData + 10 * m.RowPitch + 40), fu = *(DWORD *)((BYTE *)m.pData + 50 * m.RowPitch + 200); return atteso("dentro il rettangolo", in, 0xff00ff00) | atteso("fuori", fu, 0xffff0000);
}

/* 46: un pezzo di una bitmap grande, portato all'origine, come fa Office con icone e scritte */
static int t_atlante() {
    static const GUID atlante = {0x913e2be4,0xfdcf,0x4fe2,{0xa5,0xf0,0x24,0x54,0xf1,0x4f,0xf4,0x08}}, sposta = {0x6aa97485,0x6354,0x4cfc,{0x90,0x8c,0xe4,0xa7,0x4f,0x62,0xc9,0x6c}};
    BENE(prepara()); D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96;
    static DWORD px[64 * 64]; auto da = [](int x, int y) { return (DWORD)(0xff000000 | x << 18 | y << 10); }; for (int i = 0; i < 64 * 64; i++) px[i] = da(i % 64, i / 64);
    D2D1_SIZE_U s = {64, 64}; ID2D1Bitmap1 *b; BENE(dc->CreateBitmap(s, px, 256, &p, &b)); ID2D1Effect *e, *t; BENE(dc->CreateEffect(atlante, &e)); e->SetInput(0, b); ID2D1Image *o, *q; e->GetOutput(&o);
    float d[4] = {0}; BENE(e->GetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)d, 16)); SERVE(d[0] == -FLT_MAX && d[1] == -FLT_MAX && d[2] == FLT_MAX && d[3] == FLT_MAX); int no = 0;
    auto disegna = [&](ID2D1Image *i, D2D1_POINT_2F *w, D2D1_RECT_F *r) { dc->BeginDraw(); pulisci(1, 1, 1, 1); dc->DrawImage(i, w, r, D2D1_INTERPOLATION_MODE_NEAREST_NEIGHBOR, D2D1_COMPOSITE_MODE_SOURCE_OVER); return dc->EndDraw(NULL, NULL); };
    BENE(disegna(o, NULL, NULL)); no |= atteso("senza rettangolo", punto(20, 50), da(20, 50));
    float r[4] = {32, 8, 56, 40}; BENE(e->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)r, 16)); D2D1_POINT_2F w = {4, 4}, z = {20, 20};
    BENE(disegna(o, &w, NULL)); no |= atteso("il pezzo", punto(10, 11), da(38, 15)) | atteso("prima del pezzo", punto(2, 2), 0xffffffff) | atteso("dopo il pezzo", punto(30, 10), 0xffffffff);
    D2D1_RECT_F v = {8, 8, 16, 16}; BENE(disegna(o, &z, &v)); no |= atteso("una parte del pezzo", punto(22, 23), da(42, 19)) | atteso("oltre la parte", punto(30, 30), 0xffffffff);
    BENE(dc->CreateEffect(sposta, &t)); t->SetInput(0, o); D2D1_MATRIX_3X2_F m = {{{1, 0, 0, 1, 10, 0}}}; BENE(t->SetValue(2, D2D1_PROPERTY_TYPE_MATRIX_3X2, (BYTE *)&m, 24)); t->GetOutput(&q);
    BENE(disegna(q, NULL, NULL)); no |= atteso("in fila con un altro effetto", punto(15, 5), da(37, 13)) | atteso("fuori, in fila", punto(36, 5), 0xffffffff); return no;
}
#define BENE_H(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("     %s: %08lx\n", #x, (long)h_); return h_; } } while (0)
/* 51, 52 e 53: si guardano tutti i punti della tela, non qualcuno */
static DWORD tela_px[64 * 64], da_px[64 * 64];
static DWORD da(int x, int y) { return (DWORD)(0xff000000 | x << 18 | y << 10); }
static bool foto() {
    D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96;
    p.bitmapOptions = (D2D1_BITMAP_OPTIONS)(D2D1_BITMAP_OPTIONS_CPU_READ | D2D1_BITMAP_OPTIONS_CANNOT_DRAW); D2D1_SIZE_U s = {64, 64}; ID2D1Bitmap1 *c; D2D1_MAPPED_RECT m;
    if (FAILED(dc->CreateBitmap(s, NULL, 0, &p, &c)) || FAILED(c->CopyFromBitmap(NULL, tela, NULL)) || FAILED(c->Map(D2D1_MAP_OPTIONS_READ, &m))) return false;
    for (int y = 0; y < 64; y++) memcpy(tela_px + y * 64, m.bits + y * m.pitch, 256);
    c->Unmap(); c->Release(); return true;
}
template <class F> static int tutti(const char *che, F f) {     // f(x, y) dice il colore atteso
    if (!foto()) { printf("     %s: la tela non si legge\n", che); return 1; }
    int n = 0; for (int y = 0; y < 64; y++) for (int x = 0; x < 64; x++) { DWORD v = tela_px[y * 64 + x], a = f(x, y); if (!vicino(v, a) && !n++) printf("     %s: primo punto sbagliato %d,%d: %08lx, atteso %08lx\n", che, x, y, (long)v, (long)a); }
    printf("     %s: %d punti sbagliati su 4096\n", che, n); return n != 0;
}
static HRESULT immagine(int w, int h, const DWORD *px, ID2D1Bitmap1 **b) {
    D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96;
    D2D1_SIZE_U s = {(UINT32)w, (UINT32)h}; return dc->CreateBitmap(s, px, w * 4, &p, b);
}
static HRESULT disegna(ID2D1Image *i, D2D1_POINT_2F *w = NULL, D2D1_RECT_F *r = NULL, D2D1_RECT_F *ritaglio = NULL) {
    dc->BeginDraw(); pulisci(1, 1, 1, 1); if (ritaglio) dc->PushAxisAlignedClip(ritaglio, D2D1_ANTIALIAS_MODE_ALIASED);
    dc->DrawImage(i, w, r, D2D1_INTERPOLATION_MODE_NEAREST_NEIGHBOR, D2D1_COMPOSITE_MODE_SOURCE_OVER); if (ritaglio) dc->PopAxisAlignedClip(); return dc->EndDraw(NULL, NULL);
}
static const GUID e_tile = {0xb0784138,0x3b76,0x4bc5,{0xb1,0x3b,0x0f,0xa2,0xad,0x02,0x65,0x9f}}, e_atlas = {0x913e2be4,0xfdcf,0x4fe2,{0xa5,0xf0,0x24,0x54,0xf1,0x4f,0xf4,0x08}},
    e_crop = {0xe23f7110,0x0e9a,0x4324,{0xaf,0x47,0x6a,0x2c,0x0c,0x46,0xf3,0x5b}};
static ID2D1Effect *effetto(const GUID &g, ID2D1Image *in, float a, float b, float c, float d) {
    ID2D1Effect *e; HRESULT h = dc->CreateEffect(g, &e); if (FAILED(h)) { printf("     CreateEffect: %08lx\n", (long)h); return NULL; }
    float r[4] = {a, b, c, d}; e->SetInput(0, in); if (FAILED(h = e->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)r, 16))) { printf("     SetValue: %08lx\n", (long)h); return NULL; } return e;
}
static ID2D1Image *uscita(ID2D1Effect *e) { ID2D1Image *i; e->GetOutput(&i); return i; }
static int resto(int a, int b) { return (a % b + b) % b; }
static const D2D1_MATRIX_3X2_F uguale = {{{1, 0, 0, 1, 0, 0}}};
static int t_mattonelle() {
    BENE(prepara()); for (int i = 0; i < 64 * 64; i++) da_px[i] = da(i % 64, i / 64); ID2D1Bitmap1 *b; BENE(immagine(64, 64, da_px, &b)); int no = 0; const DWORD bianco = 0xffffffff;
    ID2D1Effect *e; BENE(dc->CreateEffect(e_tile, &e)); float d[4] = {9, 9, 9, 9}; BENE(e->GetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)d, 16)); SERVE(d[0] == 0 && d[1] == 0 && d[2] == 100 && d[3] == 100);
    auto quadro = [](int x, int y) { return da(8 + resto(x - 8, 16), 4 + resto(y - 4, 16)); };
    SERVE(e = effetto(e_tile, b, 8, 4, 24, 20)); ID2D1Image *o = uscita(e); BENE(disegna(o)); no |= tutti("rettangolo intero, bordi compresi", quadro);
    D2D1_POINT_2F w = {5, 6}; D2D1_RECT_F v = {3, 2, 40, 30}, rit = {21, 17, 50, 41};
    BENE(disegna(o, &w, &v)); no |= tutti("una parte, spostata", [&](int x, int y) { return x >= 5 && x < 42 && y >= 6 && y < 34 ? quadro(x - 2, y - 4) : bianco; });
    BENE(disegna(o, NULL, NULL, &rit)); no |= tutti("dentro un ritaglio", [&](int x, int y) { return x >= 21 && x < 50 && y >= 17 && y < 41 ? quadro(x, y) : bianco; });
    D2D1_MATRIX_3X2_F m = {{{1, 0, 0, 1, -7, 9}}}; dc->SetTransform(&m); BENE(disegna(o)); no |= tutti("spostato dalla trasformazione", [&](int x, int y) { return quadro(x + 7, y - 9); });
    m = {{{2, 0, 0, 2, 0, 0}}}; dc->SetTransform(&m); BENE(disegna(o));
    no |= atteso("scala 2, dentro", punto(40, 20), 0xff4f2700) | atteso("scala 2, mattonella dopo", punto(49, 20), 0xff212700) | atteso("scala 2, due mattonelle in basso", punto(40, 52), 0xff4f2700);
    m = {{{0, 1, -1, 0, 64, 0}}}; dc->SetTransform(&m); BENE(disegna(o)); no |= tutti("girato di 90 gradi", [&](int x, int y) { return quadro(y, 63 - x); }); dc->SetTransform(&uguale);
    ID2D1Effect *q; SERVE(q = effetto(e_tile, b, 8.5f, 4, 19, 20)); BENE(disegna(uscita(q)));
    no |= atteso("largo 10,5: dentro", punto(14, 10), 0xff382800) | atteso("largo 10,5: seconda", punto(25, 10), 0xff3a2800) | atteso("largo 10,5: quarta", punto(46, 10), 0xff3a2800) | atteso("largo 10,5: in basso", punto(14, 26), 0xff382800);
    ID2D1Effect *a; SERVE(a = effetto(e_atlas, b, 32, 8, 56, 40)); SERVE(q = effetto(e_tile, uscita(a), 0, 0, 24, 32)); auto atl = [](int x, int y) { return da(32 + resto(x, 24), 8 + resto(y, 32)); };
    BENE(disegna(uscita(q))); no |= tutti("pezzo di Atlas ripetuto", atl);
    SERVE(a = effetto(e_crop, uscita(q), 10, 11, 60, 47)); BENE(disegna(uscita(a))); no |= tutti("Atlas, ripetuto e ritagliato", [&](int x, int y) { return x >= 10 && x < 60 && y >= 11 && y < 47 ? atl(x, y) : bianco; });
    SERVE(q = effetto(e_tile, b, 8, 8, 8, 20)); BENE(disegna(uscita(q))); no |= tutti("rettangolo vuoto", [&](int, int) { return bianco; }); return no;
}
/* 52: un effetto scritto da un programma, fatto di altre trasformazioni, come quello di Office */
static int modo;
struct Nostro : ID2D1EffectImpl {
    LONG n = 1; ID2D1EffectContext *c = NULL; ID2D1BlendTransform *seconda = NULL;
    STDMETHOD(QueryInterface)(REFIID, void **o) { *o = this; AddRef(); return S_OK; }
    STDMETHOD_(ULONG, AddRef)() { return InterlockedIncrement(&n); }
    STDMETHOD_(ULONG, Release)() { return InterlockedDecrement(&n); }
    STDMETHOD(PrepareForRender)(D2D1_CHANGE_TYPE) { if (modo == 5) { D2D1_BLEND_DESCRIPTION s = sopra(); s.destinationBlend = D2D1_BLEND_ONE; seconda->SetDescription(&s); } return S_OK; }
    STDMETHOD(SetGraph)(ID2D1TransformGraph *) { return E_NOTIMPL; }
    static D2D1_BLEND_DESCRIPTION sopra() { return {D2D1_BLEND_ONE, D2D1_BLEND_INV_SRC_ALPHA, D2D1_BLEND_OPERATION_ADD, D2D1_BLEND_ONE, D2D1_BLEND_INV_SRC_ALPHA, D2D1_BLEND_OPERATION_ADD, {0, 0, 0, 0}}; }
    STDMETHOD(Initialize)(ID2D1EffectContext *cc, ID2D1TransformGraph *g) {
        c = cc; D2D1_BLEND_DESCRIPTION s = sopra();
        if (modo == 1) return g->SetPassthroughGraph(1);
        if (modo == 2) {
            ID2D1OffsetTransform *o; ID2D1BoundsAdjustmentTransform *l; D2D1_RECT_L r = {8, 8, 30, 30}; D2D1_POINT_2L p = {5, -3};
            BENE_H(c->CreateOffsetTransform(p, &o)); BENE_H(c->CreateBoundsAdjustmentTransform(&r, &l)); BENE_H(g->AddNode(o)); BENE_H(g->AddNode(l));
            BENE_H(g->ConnectToEffectInput(0, o, 0)); BENE_H(g->ConnectNode(o, l, 0)); return g->SetOutputNode(l);
        }
        if (modo == 3) {
            ID2D1BorderTransform *b; BENE_H(c->CreateBorderTransform(D2D1_EXTEND_MODE_MIRROR, D2D1_EXTEND_MODE_CLAMP, &b)); BENE_H(g->AddNode(b)); BENE_H(g->ConnectToEffectInput(1, b, 0)); return g->SetOutputNode(b);
        }
        ID2D1BlendTransform *a;
        if (modo == 6) { BENE_H(c->CreateBlendTransform(2, &s, &a)); return g->SetSingleTransformNode(a); }
        if (modo == 4 || modo == 5) {
            if (modo == 4) { s.sourceBlend = s.sourceBlendAlpha = D2D1_BLEND_BLEND_FACTOR; s.destinationBlend = s.destinationBlendAlpha = D2D1_BLEND_ZERO; s.blendFactor[0] = 1; s.blendFactor[1] = 0.5f; s.blendFactor[2] = 0; s.blendFactor[3] = 1; }
            BENE_H(c->CreateBlendTransform(2, &s, &seconda)); BENE_H(g->AddNode(seconda)); BENE_H(g->ConnectToEffectInput(0, seconda, 0)); BENE_H(g->ConnectToEffectInput(1, seconda, 1)); return g->SetOutputNode(seconda);
        }
        ID2D1Effect *t; ID2D1TransformNode *q; float r[4] = {0, 0, 8, 8}; BENE_H(c->CreateBlendTransform(2, &s, &a));
        s.sourceBlend = D2D1_BLEND_DEST_COLOR; s.destinationBlend = D2D1_BLEND_ZERO; s.sourceBlendAlpha = D2D1_BLEND_ZERO; s.destinationBlendAlpha = D2D1_BLEND_ONE; BENE_H(c->CreateBlendTransform(2, &s, &seconda));
        BENE_H(g->AddNode(a)); BENE_H(g->AddNode(seconda)); BENE_H(c->CreateEffect(e_tile, &t)); BENE_H(t->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)r, 16)); BENE_H(c->CreateTransformNodeFromEffect(t, &q));
        if (q->GetInputCount() != 1) return E_UNEXPECTED;
        BENE_H(g->AddNode(q)); t->Release(); q->Release(); BENE_H(g->ConnectToEffectInput(0, a, 0)); BENE_H(g->ConnectToEffectInput(1, q, 0));
        BENE_H(g->ConnectNode(q, a, 1)); BENE_H(g->ConnectNode(a, seconda, 0)); BENE_H(g->ConnectNode(q, seconda, 1)); return g->SetOutputNode(seconda);
    }
};
static HRESULT CALLBACK nuovo_nostro(IUnknown **u) { *u = new Nostro; return S_OK; }
static const GUID g_nostro = {0x5b1d6b0a,0x2c7e,0x4d3b,{0x9a,0x51,0x68,0x4d,0x4c,0x52,0x00,0x52}};
static HRESULT registra() {
    return fab->RegisterEffectFromString(g_nostro, L"<?xml version='1.0'?><Effect><Property name='DisplayName' type='string' value='Nostro'/><Property name='Author' type='string' value='prova'/>"
        L"<Property name='Category' type='string' value='prova'/><Property name='Description' type='string' value='prova'/><Inputs><Input name='A'/><Input name='B'/></Inputs></Effect>", NULL, 0, nuovo_nostro);
}
static int t_grafo() {
    const GUID &g = g_nostro; BENE(prepara()); const DWORD bianco = 0xffffffff; int no = 0; BENE(registra());
    static DWORD px[64 * 64]; for (int i = 0; i < 64 * 64; i++) da_px[i] = da(i % 64, i / 64); ID2D1Bitmap1 *sfumata, *piena, *meta8, *piccola, *mezza;
    BENE(immagine(64, 64, da_px, &sfumata)); for (int i = 0; i < 64 * 64; i++) px[i] = 0xff406080; BENE(immagine(64, 64, px, &piena)); for (int i = 0; i < 64; i++) px[i] = i % 8 < 4 ? 0x80400020 : 0; BENE(immagine(8, 8, px, &meta8));
    for (int i = 0; i < 64; i++) px[i] = 0xff000000 | (i % 8) * 24 << 16 | (i / 8) * 24 << 8; BENE(immagine(8, 8, px, &piccola)); for (int i = 0; i < 256; i++) px[i] = 0xff8060c0; BENE(immagine(16, 16, px, &mezza));
    auto fai = [&](int m, ID2D1Image *a, ID2D1Image *b) { modo = m; ID2D1Effect *e; HRESULT h = dc->CreateEffect(g, &e); if (FAILED(h)) { printf("     modo %d, CreateEffect: %08lx\n", m, (long)h); return h; } e->SetInput(0, a); e->SetInput(1, b); h = disegna(uscita(e)); e->Release(); return h; };
    BENE(fai(0, piena, meta8)); no |= tutti("due fusioni con le mattonelle", [&](int x, int) { return x % 8 < 4 ? 0xff18000c : 0xff000000; });
    BENE(fai(1, piena, meta8)); no |= tutti("passa un ingresso com'è", [&](int x, int y) { return x < 4 && y < 8 ? 0xffbf7f9f : bianco; });
    BENE(fai(2, sfumata, piena)); no |= tutti("spostata e con limiti", [&](int x, int y) { return x >= 8 && x < 30 && y >= 8 && y < 30 ? da(x - 5, y + 3) : bianco; });
    BENE(fai(3, piena, piccola)); no |= tutti("bordo a specchio e fisso", [&](int x, int y) { int c = x % 16 < 8 ? x % 16 : 15 - x % 16, r = y < 7 ? y : 7; return (DWORD)(0xff000000 | c * 24 << 16 | r * 24 << 8); });
    BENE(fai(4, piena, mezza)); no |= tutti("fusione solo dove c'è l'immagine", [&](int x, int y) { return x < 16 && y < 16 ? 0xff803000 : 0xff406080; });
    BENE(fai(5, piena, mezza)); no |= tutti("fusione cambiata prima del disegno", [&](int x, int y) { return x < 16 && y < 16 ? 0xffc0c0ff : 0xff406080; }); return no;
}
/* 54: gli effetti che Word chiede davvero con DisableHardwareAcceleration=1, messi in fila (giro 52351125336) */
static int t_word() {
    static const GUID e_scale = {0x9daf9369,0x3846,0x4d0e,{0xa4,0x4e,0x0c,0x60,0x79,0x34,0xa5,0xd7}}, e_3d = {0xe8467b04,0xec61,0x4b8a,{0xb5,0xde,0xd4,0xd7,0x3d,0xeb,0xea,0x5a}},
        e_colori = {0x921f03d6,0x641c,0x47df,{0x85,0x2d,0xb4,0xbb,0x61,0x53,0xae,0x11}}, e_flood = {0x61c23c20,0xae69,0x4d8e,{0x94,0xcf,0x50,0x07,0x8d,0xf6,0x38,0xf2}};
    BENE(prepara()); BENE(registra()); modo = 6; int no = 0; const DWORD bianco = 0xffffffff; static DWORD px[64]; for (int i = 0; i < 64 * 64; i++) da_px[i] = da(i % 64, i / 64); for (int i = 0; i < 64; i++) px[i] = 0xff000000 | (i % 8) * 24 << 16 | (i / 8) * 24 << 8;
    ID2D1Bitmap1 *b, *p; BENE(immagine(64, 64, da_px, &b)); BENE(immagine(8, 8, px, &p)); ID2D1Effect *a, *t, *s, *m, *c, *f, *n;
    BENE(dc->CreateEffect(e_scale, &s)); s->SetInput(0, b); D2D1_VECTOR_2F k = {2, 2}, q = {10, 10}; BENE(s->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR2, (BYTE *)&k, 8)); BENE(s->SetValue(1, D2D1_PROPERTY_TYPE_VECTOR2, (BYTE *)&q, 8));
    BENE(disegna(uscita(s))); no |= atteso("scala 2 attorno a 10,10", punto(20, 30), 0xff3b4f00);
    SERVE(a = effetto(e_atlas, b, 32, 8, 56, 40)); SERVE(t = effetto(e_tile, uscita(a), 0, 0, 24, 32)); auto atl = [](int x, int y) { return da(32 + resto(x, 24), 8 + resto(y, 32)); };
    k = {-1, 1}; q = {32, 0}; s->SetInput(0, uscita(t)); BENE(s->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR2, (BYTE *)&k, 8)); BENE(s->SetValue(1, D2D1_PROPERTY_TYPE_VECTOR2, (BYTE *)&q, 8));
    BENE(disegna(uscita(s))); no |= tutti("Atlas, ripetuto e allo specchio", [&](int x, int y) { return atl(63 - x, y); });
    BENE(dc->CreateEffect(e_3d, &m)); m->SetInput(0, p); D2D1_MATRIX_4X4_F d; memset(&d, 0, sizeof(d)); d._11 = d._22 = d._33 = d._44 = 1; d._41 = 20; d._42 = 10; BENE(m->SetValue(2, D2D1_PROPERTY_TYPE_MATRIX_4X4, (BYTE *)&d, 64));
    auto dentro = [](int x, int y) { return x >= 20 && x < 28 && y >= 10 && y < 18; };
    BENE(disegna(uscita(m))); no |= tutti("spostata con la matrice 3D", [&](int x, int y) { return dentro(x, y) ? px[(y - 10) * 8 + x - 20] : bianco; });
    BENE(dc->CreateEffect(g_nostro, &n)); n->SetInput(0, uscita(s)); n->SetInput(1, uscita(m)); auto fusa = [&](int x, int y) { return dentro(x, y) ? px[(y - 10) * 8 + x - 20] : atl(63 - x, y); };
    BENE(disegna(uscita(n))); no |= tutti("tutte fuse", fusa);
    BENE(dc->CreateEffect(e_colori, &c)); c->SetInput(0, uscita(n)); float w[20] = {0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1}; BENE(c->SetValue(0, D2D1_PROPERTY_TYPE_MATRIX_5X4, (BYTE *)w, 80));
    BENE(disegna(uscita(c))); no |= tutti("e con i colori scambiati", [&](int x, int y) { DWORD v = fusa(x, y); return (v & 0xff0000ff) | (v >> 8 & 0xff00) | (v & 0xff00) << 8; });
    BENE(dc->CreateEffect(e_flood, &f)); float v[4] = {0, 0.5f, 0, 1}; BENE(f->SetValue(0, D2D1_PROPERTY_TYPE_VECTOR4, (BYTE *)v, 16)); n->SetInput(0, uscita(f));
    BENE(disegna(uscita(n))); no |= tutti("sopra un colore pieno", [&](int x, int y) { return dentro(x, y) ? px[(y - 10) * 8 + x - 20] : 0xff008000; }); return no;
}
/* 45 e 47: due dispositivi che si passano una superficie, come il disegno e la composizione di Office */
struct Lato { ID3D11Device *d; ID3D11DeviceContext *c; ID3D11Texture2D *t; IDXGIKeyedMutex *k; ID3D11RenderTargetView *v; };
static Lato A, Z; static HANDLE manico;
static HRESULT lato(Lato &l) {
    HRESULT h; if (FAILED(h = scheda())) return h; l.d = dev; l.c = imm; return S_OK;
}
static HRESULT viste(Lato &l) { HRESULT h; if (FAILED(h = l.t->QueryInterface(__uuidof(IDXGIKeyedMutex), (void **)&l.k))) return h; return l.d->CreateRenderTargetView(l.t, NULL, &l.v); }
static HRESULT coppia(UINT w, UINT h, UINT m) {
    HRESULT r; if (FAILED(r = lato(A)) || FAILED(r = lato(Z))) return r; D3D11_TEXTURE2D_DESC d = {w, h, 1, 1, DXGI_FORMAT_B8G8R8A8_UNORM, {1, 0}, D3D11_USAGE_DEFAULT, (UINT)(D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE), 0, m};
    if (FAILED(r = A.d->CreateTexture2D(&d, NULL, &A.t))) return r; IDXGIResource *i; if (FAILED(r = A.t->QueryInterface(__uuidof(IDXGIResource), (void **)&i))) return r; if (FAILED(r = i->GetSharedHandle(&manico))) return r;
    if (FAILED(r = Z.d->OpenSharedResource(manico, __uuidof(ID3D11Texture2D), (void **)&Z.t)) || FAILED(r = viste(A))) return r; return viste(Z);
}
static DWORD leggi(Lato &l, UINT x, UINT y) {
    D3D11_TEXTURE2D_DESC d; l.t->GetDesc(&d); d.Usage = D3D11_USAGE_STAGING; d.BindFlags = d.MiscFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ; ID3D11Texture2D *s; D3D11_MAPPED_SUBRESOURCE m;
    if (FAILED(l.d->CreateTexture2D(&d, NULL, &s))) return 0xdeadbeef; l.c->CopyResource(s, l.t); if (FAILED(l.c->Map(s, 0, D3D11_MAP_READ, 0, &m))) return 0xdeadbeef;
    DWORD v = *(DWORD *)((BYTE *)m.pData + y * m.RowPitch + x * 4); l.c->Unmap(s, 0); s->Release(); return v;
}
static const float rosso[4] = {1, 0, 0, 1}, verde[4] = {0, 1, 0, 1}, blu[4] = {0, 0, 1, 1};
static int t_scambio() {
    BENE(coppia(64, 64, D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX)); SERVE(manico); int no = 0;
    BENE(A.k->AcquireSync(0, 1000)); A.c->ClearRenderTargetView(A.v, rosso); BENE(A.k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 1000)); no |= atteso("da A a B", leggi(Z, 30, 30), 0xffff0000);
    SERVE(A.k->AcquireSync(0, 0) == (HRESULT)WAIT_TIMEOUT); SERVE(FAILED(A.k->ReleaseSync(0)));
    Z.c->ClearRenderTargetView(Z.v, verde); BENE(Z.k->ReleaseSync(0)); BENE(A.k->AcquireSync(0, 1000)); no |= atteso("da B ad A", leggi(A, 5, 60), 0xff00ff00); BENE(A.k->ReleaseSync(0));
    D3D11_TEXTURE2D_DESC d; A.t->GetDesc(&d); d.MiscFlags = 0; ID3D11Texture2D *t; BENE(A.d->CreateTexture2D(&d, NULL, &t)); IDXGIResource *i; HANDLE h = 0; IUnknown *u; t->QueryInterface(__uuidof(IDXGIResource), (void **)&i);
    i->GetSharedHandle(&h); SERVE(!h); SERVE(FAILED(t->QueryInterface(__uuidof(IDXGIKeyedMutex), (void **)&u))); SERVE(FAILED(Z.d->OpenSharedResource((HANDLE)(ULONG_PTR)0x1234, __uuidof(ID3D11Texture2D), (void **)&u))); return no;
}
static int t_scambio_d2d() {    // Direct2D scrive su A, B compone: è la strada di testo e icone
    BENE(coppia(64, 64, D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX)); IDXGIDevice *g; ID2D1Device *d; D2D1_FACTORY_OPTIONS o = {D2D1_DEBUG_LEVEL_NONE}; BENE(D2D1CreateFactory(D2D1_FACTORY_TYPE_MULTI_THREADED, __uuidof(ID2D1Factory1), &o, (void **)&fab));
    BENE(A.d->QueryInterface(__uuidof(IDXGIDevice), (void **)&g)); BENE(fab->CreateDevice(g, &d)); BENE(d->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &dc)); IDXGISurface *s; BENE(A.t->QueryInterface(__uuidof(IDXGISurface), (void **)&s));
    D2D1_BITMAP_PROPERTIES1 p; memset(&p, 0, sizeof(p)); p.pixelFormat.format = DXGI_FORMAT_B8G8R8A8_UNORM; p.pixelFormat.alphaMode = D2D1_ALPHA_MODE_PREMULTIPLIED; p.dpiX = p.dpiY = 96; p.bitmapOptions = (D2D1_BITMAP_OPTIONS)(D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW);
    BENE(dc->CreateBitmapFromDxgiSurface(s, &p, &tela)); dc->SetTarget(tela); int no = 0; DWORD c[2] = {0xffff0000, 0xff0000ff};
    for (int i = 0; i < 2; i++) {
        BENE(A.k->AcquireSync(0, 1000)); dc->BeginDraw(); if (!i) pulisci(1, 1, 1, 1); auto r = pennello(!i, 0, i, 1); dc->FillRectangle(&meta, r); BENE(dc->EndDraw(NULL, NULL)); BENE(A.k->ReleaseSync(1));
        BENE(Z.k->AcquireSync(1, 1000)); no |= atteso(i ? "secondo disegno" : "primo disegno", leggi(Z, 30, 30), c[i]) | atteso("sfondo", leggi(Z, 3, 3), 0xffffffff); BENE(Z.k->ReleaseSync(0));
    }
    return no;
}
static int t_agganciata() {     // la vista resta agganciata da un turno all'altro, o viene agganciata prima del proprio turno
    BENE(coppia(64, 64, D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX)); auto comp = FN(decltype(&D3DCompile), "d3dcompiler_47", "D3DCompile"); ID3DBlob *a, *b, *m = NULL; ID3D11VertexShader *V; ID3D11PixelShader *P; ID3D11Buffer *B;
    const char *vs = "float4 main(uint i : SV_VertexID) : SV_Position { return float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1); }", *ps = "float4 v; float4 main() : SV_Target { return v; }";
    BENE(comp(vs, strlen(vs), NULL, NULL, NULL, "main", "vs_4_0", 0, 0, &a, &m)); BENE(comp(ps, strlen(ps), NULL, NULL, NULL, "main", "ps_4_0", 0, 0, &b, &m));
    BENE(A.d->CreateVertexShader(a->GetBufferPointer(), a->GetBufferSize(), NULL, &V)); BENE(A.d->CreatePixelShader(b->GetBufferPointer(), b->GetBufferSize(), NULL, &P)); D3D11_BUFFER_DESC bd = {16, D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER}; BENE(A.d->CreateBuffer(&bd, NULL, &B));
    D3D11_VIEWPORT vp = {0, 0, 64, 64, 0, 1}; A.c->RSSetViewports(1, &vp); A.c->VSSetShader(V, NULL, 0); A.c->PSSetShader(P, NULL, 0); A.c->PSSetConstantBuffers(0, 1, &B); A.c->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST); int no = 0;
    BENE(A.k->AcquireSync(0, 1000)); A.c->OMSetRenderTargets(1, &A.v, NULL); A.c->UpdateSubresource(B, 0, NULL, rosso, 0, 0); A.c->Draw(3, 0); BENE(A.k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 1000)); no |= atteso("primo turno", leggi(Z, 9, 9), 0xffff0000); BENE(Z.k->ReleaseSync(0));
    BENE(A.k->AcquireSync(0, 1000)); A.c->UpdateSubresource(B, 0, NULL, verde, 0, 0); A.c->Draw(3, 0); BENE(A.k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 1000)); no |= atteso("secondo turno, vista ancora agganciata", leggi(Z, 9, 9), 0xff00ff00);
    Z.c->ClearRenderTargetView(Z.v, blu); BENE(Z.k->ReleaseSync(0)); A.c->OMSetRenderTargets(1, &A.v, NULL); BENE(A.k->AcquireSync(0, 1000)); no |= atteso("agganciata prima del turno", leggi(A, 9, 9), 0xff0000ff); BENE(A.k->ReleaseSync(0)); return no;
}
static int t_scambio10() {      // chi scrive usa Direct3D 10
    auto f = FN(decltype(&D3D10CreateDevice), "d3d10", "D3D10CreateDevice"); SERVE(f); ID3D10Device *d; BENE(f(NULL, D3D10_DRIVER_TYPE_HARDWARE, NULL, D3D10_CREATE_DEVICE_BGRA_SUPPORT, D3D10_SDK_VERSION, &d)); BENE(lato(Z));
    static DWORD px[64 * 64]; for (auto &x : px) x = 0xff0000ff; D3D10_SUBRESOURCE_DATA sd = {px, 256}; D3D10_TEXTURE2D_DESC t = {64, 64, 1, 1, DXGI_FORMAT_B8G8R8A8_UNORM, {1, 0}, D3D10_USAGE_DEFAULT, (UINT)(D3D10_BIND_RENDER_TARGET | D3D10_BIND_SHADER_RESOURCE), 0, D3D10_RESOURCE_MISC_SHARED_KEYEDMUTEX};
    ID3D10Texture2D *x, *y; ID3D10RenderTargetView *v; IDXGIResource *i; IDXGIKeyedMutex *k; BENE(d->CreateTexture2D(&t, NULL, &x)); BENE(x->QueryInterface(__uuidof(IDXGIResource), (void **)&i)); BENE(i->GetSharedHandle(&manico)); BENE(x->QueryInterface(__uuidof(IDXGIKeyedMutex), (void **)&k));
    BENE(Z.d->OpenSharedResource(manico, __uuidof(ID3D11Texture2D), (void **)&Z.t)); BENE(viste(Z)); BENE(d->CreateRenderTargetView(x, NULL, &v)); int no = 0;
    BENE(k->AcquireSync(0, 1000)); d->ClearRenderTargetView(v, rosso); BENE(k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 1000)); no |= atteso("riempita", leggi(Z, 9, 9), 0xffff0000); BENE(Z.k->ReleaseSync(0));
    t.MiscFlags = 0; BENE(d->CreateTexture2D(&t, &sd, &y)); BENE(k->AcquireSync(0, 1000)); d->CopyResource(x, y); BENE(k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 1000)); no |= atteso("copiata", leggi(Z, 9, 9), 0xff0000ff); BENE(Z.k->ReleaseSync(0)); return no;
}
static int t_scambio_tempo() {  // quanto costa un passaggio con la misura che usa Office
    BENE(coppia(2048, 1280, D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX)); LARGE_INTEGER f, a, b; QueryPerformanceFrequency(&f); int no = 0;
    for (int i = 0; i < 21; i++) { if (i == 1) QueryPerformanceCounter(&a); BENE(A.k->AcquireSync(0, 5000)); A.c->ClearRenderTargetView(A.v, i & 1 ? verde : rosso); BENE(A.k->ReleaseSync(1)); BENE(Z.k->AcquireSync(1, 5000)); if (i == 20) no = atteso("ultimo", leggi(Z, 2000, 1200), 0xffff0000); BENE(Z.k->ReleaseSync(0)); }
    QueryPerformanceCounter(&b); printf("     %.1f ms per ogni passaggio di 2048x1280\n", (b.QuadPart - a.QuadPart) * 1000.0 / f.QuadPart / 20); return no;
}

/* 32 */
static int t_avvisi() {     // anche queste devono dire di no, senza chiudere chi le chiama
    auto a = FN(HRESULT (WINAPI *)(void *, const GUID *, UINT, const void *, const void *, UINT, LPCWSTR), "sppc", "SLActivateProduct"); auto o = FN(HRESULT (WINAPI *)(void **), "sppc", "SLOpen");
    auto f = FN(HRESULT (WINAPI *)(void *, LPCWSTR, const GUID *), "sppc", "SLFireEvent"); auto r = FN(HRESULT (WINAPI *)(void *, LPCWSTR, const GUID *, HANDLE), "sppc", "SLRegisterEvent"), u = FN(HRESULT (WINAPI *)(void *, LPCWSTR, const GUID *, HANDLE), "sppc", "SLUnregisterEvent");
    void *h = NULL; SERVE(a && f && r && u && o); BENE(o(&h)); HANDLE e = CreateEventW(NULL, 0, 0, NULL); HRESULT x[4] = {r(h, L"msft:rm/event/licensingstatechanged", NULL, e), f(h, L"prova", &vuoto), u(h, L"prova", NULL, e), a(h, &vuoto, 0, NULL, NULL, 0, NULL)};
    printf("     avvisi %08lx %08lx %08lx, attivazione %08lx\n", (long)x[0], (long)x[1], (long)x[2], (long)x[3]); return !(FAILED(x[0]) && FAILED(x[1]) && FAILED(x[2]) && FAILED(x[3]));
}
/* 33, 34 */
static ITaskFolder *cartella; static ITaskDefinition *definizione;
static BSTR B(const WCHAR *s) { return SysAllocString(s); }
static VARIANT testo(const WCHAR *s) { VARIANT v; VariantInit(&v); if (s) { V_VT(&v) = VT_BSTR; V_BSTR(&v) = B(s); } return v; }
static HRESULT attivita() {
    static const GUID c = {0x0f87369f,0xa4e5,0x4cfc,{0xbd,0x3e,0x73,0xe6,0x15,0x45,0x72,0xdd}}; ITaskService *s; HRESULT h; CoInitializeEx(NULL, COINIT_MULTITHREADED);
    if (FAILED(h = CoCreateInstance(c, NULL, CLSCTX_INPROC_SERVER, __uuidof(ITaskService), (void **)&s)) || FAILED(h = s->Connect(testo(NULL), testo(NULL), testo(NULL), testo(NULL))) || FAILED(h = s->GetFolder(B(L"\\"), &cartella))) return h;
    return s->NewTask(0, &definizione);
}
static HRESULT azione(const WCHAR *p, const WCHAR *a) {
    IActionCollection *c; IAction *z; IExecAction *e; HRESULT h; if (FAILED(h = definizione->get_Actions(&c)) || FAILED(h = c->Create(TASK_ACTION_EXEC, &z)) || FAILED(h = z->QueryInterface(__uuidof(IExecAction), (void **)&e))) return h;
    return FAILED(h = e->put_Path(B(p))) ? h : e->put_Arguments(B(a));
}
static HRESULT registra(const WCHAR *nome, IRegisteredTask **t) { return cartella->RegisterTaskDefinition(B(nome), definizione, TASK_CREATE_OR_UPDATE, testo(NULL), testo(NULL), TASK_LOGON_INTERACTIVE_TOKEN, testo(NULL), t); }
static int t_attivita() {       // orari e comando si ritrovano dopo averla salvata e riletta
    BENE(attivita()); ITriggerCollection *c; ITrigger *g; IWeeklyTrigger *w; IRegisteredTask *t; BENE(definizione->get_Triggers(&c)); BENE(c->Create(TASK_TRIGGER_WEEKLY, &g)); BENE(g->QueryInterface(__uuidof(IWeeklyTrigger), (void **)&w));
    BENE(g->put_StartBoundary(B(L"2027-01-04T03:00:00"))); BENE(w->put_DaysOfWeek(0x22)); BENE(w->put_WeeksInterval(2)); BENE(c->Create(TASK_TRIGGER_LOGON, &g)); BENE(g->put_Id(B(L"all'accesso")));
    BENE(azione(L"C:\\Program Files\\HackMate & C\\prova.exe", L"/aggiorna \"uno due\"")); BENE(registra(L"HackMate prova 33", &t)); t->Release(); t = NULL;
    BENE(cartella->GetTask(B(L"\\HackMate prova 33"), &t)); ITaskDefinition *d; IActionCollection *a; IAction *z; IExecAction *e; BSTR p = NULL, q = NULL, o = NULL, i = NULL; LONG n = 0, m = 0; short gg = 0, ss = 0;
    BENE(t->get_Definition(&d)); BENE(d->get_Triggers(&c)); BENE(c->get_Count(&n)); BENE(d->get_Actions(&a)); BENE(a->get_Count(&m)); printf("     riletti %ld orari e %ld comandi\n", (long)n, (long)m); SERVE(n == 2 && m == 1);
    BENE(c->get_Item(1, &g)); BENE(g->QueryInterface(__uuidof(IWeeklyTrigger), (void **)&w)); w->get_DaysOfWeek(&gg); w->get_WeeksInterval(&ss); g->get_StartBoundary(&o); BENE(c->get_Item(2, &g)); g->get_Id(&i);
    BENE(a->get_Item(1, &z)); BENE(z->QueryInterface(__uuidof(IExecAction), (void **)&e)); e->get_Path(&p); e->get_Arguments(&q); printf("     %ls %ls, da %ls, giorni %x ogni %d settimane, %ls\n", p, q, o, gg, ss, i); BENE(cartella->DeleteTask(B(L"HackMate prova 33"), 0));
    return !(gg == 0x22 && ss == 2 && o && !wcscmp(o, L"2027-01-04T03:00:00") && i && !wcscmp(i, L"all'accesso") && p && !wcscmp(p, L"C:\\Program Files\\HackMate & C\\prova.exe") && q && !wcscmp(q, L"/aggiorna \"uno due\""));
}
static int t_avvio() {      // l'attività parte davvero, con l'argomento e le variabili al loro posto
    BENE(attivita()); IRegisteredTask *t; IRunningTask *r = NULL; BENE(azione(L"%SystemRoot%\\system32\\cmd.exe", L"/c echo $(Arg0)> C:\\hm-prova34.txt")); BENE(registra(L"HackMate prova 34", &t)); DeleteFileW(L"C:\\hm-prova34.txt");
    HRESULT h = t->Run(testo(L"ciao"), &r); TASK_STATE s = TASK_STATE_UNKNOWN; DWORD pid = 0; if (SUCCEEDED(h) && r) { r->get_EnginePID(&pid); for (int k = 0; k < 150 && SUCCEEDED(r->get_State(&s)) && s == TASK_STATE_RUNNING; k++) Sleep(100); }
    char b[16] = ""; DWORD n = 0; HANDLE f = CreateFileW(L"C:\\hm-prova34.txt", GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL); if (f != INVALID_HANDLE_VALUE) { ReadFile(f, b, 15, &n, NULL); CloseHandle(f); } DeleteFileW(L"C:\\hm-prova34.txt"); cartella->DeleteTask(B(L"HackMate prova 34"), 0);
    printf("     avvio %08lx, processo %s, scritto «%.4s»\n", (long)h, pid ? "sì" : "no", b); return !(h == S_OK && pid && s == TASK_STATE_READY && !strncmp(b, "ciao", 4));
}
/* 35 */
static int t_fuoco() {      // un clic non porta davanti una finestra che ha chiesto di non essere attivata
    HWND a = CreateWindowExW(0, L"static", L"a", WS_POPUP | WS_VISIBLE, 40, 40, 100, 100, NULL, NULL, NULL, NULL), b = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOPMOST, L"static", L"b", WS_POPUP | SS_NOTIFY, 200, 40, 100, 100, NULL, NULL, NULL, NULL);
    ShowWindow(b, SW_SHOWNOACTIVATE); SetForegroundWindow(a); MSG m; LPARAM l = MAKELONG(HTCLIENT, WM_LBUTTONDOWN);
    LRESULT x = DefWindowProcW(a, WM_MOUSEACTIVATE, (WPARAM)a, l), y = DefWindowProcW(b, WM_MOUSEACTIVATE, (WPARAM)b, l), z = DefWindowProcA(b, WM_MOUSEACTIVATE, (WPARAM)b, l);
    HWND f = CreateWindowExW(0, L"static", L"f", WS_CHILD | WS_VISIBLE, 0, 0, 10, 10, b, NULL, NULL, NULL); LRESULT k = DefWindowProcW(f, WM_MOUSEACTIVATE, (WPARAM)b, l);
    for (int i = 0; i < 20; i++) { while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&m); Sleep(20); }
    printf("     finestra normale %d, che non si attiva %d %d, sua figlia %d\n", (int)x, (int)y, (int)z, (int)k); return !(x == MA_ACTIVATE && y == MA_NOACTIVATE && z == MA_NOACTIVATE && k == MA_NOACTIVATE);
}
/* 36 */
static int chiave(const WCHAR *alg, ULONG_PTR p) {
    auto cr = FN(LONG (WINAPI *)(ULONG_PTR, ULONG_PTR *, LPCWSTR, LPCWSTR, DWORD, DWORD), "ncrypt", "NCryptCreatePersistedKey"); auto fi = FN(LONG (WINAPI *)(ULONG_PTR, DWORD), "ncrypt", "NCryptFinalizeKey"), ca = FN(LONG (WINAPI *)(ULONG_PTR, DWORD), "ncrypt", "NCryptDeleteKey");
    auto ap = FN(LONG (WINAPI *)(ULONG_PTR, ULONG_PTR *, LPCWSTR, DWORD, DWORD), "ncrypt", "NCryptOpenKey"); auto li = FN(LONG (WINAPI *)(ULONG_PTR), "ncrypt", "NCryptFreeObject");
    auto fr = FN(LONG (WINAPI *)(ULONG_PTR, void *, BYTE *, DWORD, BYTE *, DWORD, DWORD *, DWORD), "ncrypt", "NCryptSignHash"); auto ve = FN(LONG (WINAPI *)(ULONG_PTR, void *, BYTE *, DWORD, BYTE *, DWORD, DWORD), "ncrypt", "NCryptVerifySignature");
    static const WCHAR *nome = L"HackMate\\prova 36"; ULONG_PTR k, j = 0; BYTE im[32], q[512]; DWORD n = 0; for (int i = 0; i < 32; i++) im[i] = i; bool rsa = !wcscmp(alg, L"RSA"); struct { LPCWSTR a; } pad = {L"SHA256"}; void *pp = rsa ? &pad : NULL; DWORD fl = rsa ? 2 : 0;
    BENE(cr(p, &k, alg, nome, 0, 0x80)); BENE(fi(k, 0)); BENE(fr(k, pp, im, 32, q, 512, &n, fl)); BENE(li(k)); LONG h = ap(p, &j, nome, 0, 0); printf("     %ls: firma di %lu byte, riaperta %08lx\n", alg, (unsigned long)n, (long)h); SERVE(!h);
    BENE(ve(j, pp, im, 32, q, n, fl)); im[0] ^= 1; SERVE(ve(j, pp, im, 32, q, n, fl)); im[0] ^= 1; BENE(fr(j, pp, im, 32, q, 512, &n, fl)); BENE(ve(j, pp, im, 32, q, n, fl));
    SERVE(cr(p, &k, alg, nome, 0, 0) == (LONG)0x8009000F); BENE(ca(j, 0)); SERVE(ap(p, &j, nome, 0, 0) == (LONG)0x80090016); return 0;
}
static int t_chiavi() { auto o = FN(LONG (WINAPI *)(ULONG_PTR *, LPCWSTR, DWORD), "ncrypt", "NCryptOpenStorageProvider"); ULONG_PTR p; BENE(o(&p, L"Microsoft Software Key Storage Provider", 0)); return chiave(L"RSA", p) || chiave(L"ECDSA_P256", p); }
static int t_segreto() {
    auto cr = FN(LONG (WINAPI *)(LPCWSTR, DWORD, void **), "ncrypt", "NCryptCreateProtectionDescriptor"); auto ch = FN(LONG (WINAPI *)(void *), "ncrypt", "NCryptCloseProtectionDescriptor");
    auto pr = FN(LONG (WINAPI *)(void *, DWORD, const BYTE *, ULONG, void *, HWND, BYTE **, ULONG *), "ncrypt", "NCryptProtectSecret"); auto sp = FN(LONG (WINAPI *)(void **, DWORD, const BYTE *, ULONG, void *, HWND, BYTE **, ULONG *), "ncrypt", "NCryptUnprotectSecret");
    void *d, *e = NULL; BYTE *a = NULL, *b = NULL; ULONG n = 0, m = 0; SERVE(cr && ch && pr && sp); LONG no = cr(L"SID=S-1-5-21-1-2-3-513", 0, &d); BENE(cr(L"LOCAL=user", 0, &d)); BENE(pr(d, 0x40, (const BYTE *)"segreto", 8, NULL, NULL, &a, &n)); BENE(sp(&e, 0x40, a, n, NULL, NULL, &b, &m));
    bool chiaro = false; for (ULONG i = 0; i + 7 <= n; i++) chiaro |= !memcmp(a + i, "segreto", 7); printf("     protetto in %lu byte, riletto «%s», gruppo di dominio %08lx\n", (unsigned long)n, (char *)b, (long)no);
    SERVE(m == 8 && !memcmp(b, "segreto", 8) && !chiaro && e && no == (LONG)0x80090029); a[n - 5] ^= 1; BENE(ch(d)); BENE(ch(e)); LONG g = sp(NULL, 0, a, n, NULL, NULL, &b, &m); printf("     rovinato: %08lx\n", (long)g); return !FAILED(g);
}

/* 39, 40, 43 */
static int t_annulla() { auto f = FN(HRESULT (WINAPI *)(DWORD, ULONG), "ole32", "CoCancelCall"); SERVE(f); return f(GetCurrentThreadId(), 0) != (HRESULT)0x80010117; }
static int CALLBACK avl_confronta(void *, void *a, void *b) { int x = *(int *)a, y = *(int *)b; return x < y ? 0 : x > y ? 1 : 2; }
static void *CALLBACK avl_prendi(void *, LONG n) { return malloc(n); }
static void CALLBACK avl_lascia(void *, void *p) { free(p); }
static int t_tabelle() {
    struct U { USHORT l, m; const WCHAR *p; }; auto e = FN(BOOLEAN (WINAPI *)(U *, U *, BOOLEAN, void *), "ntdll", "RtlIsNameInExpression"); SERVE(e);
    auto u = [](const WCHAR *s) { U r = {(USHORT)(wcslen(s) * 2), (USHORT)(wcslen(s) * 2 + 2), s}; return r; }; auto si = [&](const WCHAR *x, const WCHAR *n) { U a = u(x), b = u(n); return !!e(&a, &b, TRUE, NULL); };
    SERVE(si(L"*.DOCX", L"lettera.docx") && si(L"L?TT*A.*", L"lettera.docx") && si(L"*", L"a") && !si(L"*.DOC", L"lettera.docx") && !si(L"L?A", L"lettera"));
    auto in = FN(void (WINAPI *)(void *, void *, void *, void *, void *), "ntdll", "RtlInitializeGenericTableAvl"); auto me = FN(void *(WINAPI *)(void *, void *, ULONG, BOOLEAN *), "ntdll", "RtlInsertElementGenericTableAvl"); auto ce = FN(void *(WINAPI *)(void *, void *), "ntdll", "RtlLookupElementGenericTableAvl");
    auto to = FN(BOOLEAN (WINAPI *)(void *, void *), "ntdll", "RtlDeleteElementGenericTableAvl"); auto en = FN(void *(WINAPI *)(void *, void **), "ntdll", "RtlEnumerateGenericTableWithoutSplayingAvl"); auto qu = FN(ULONG (WINAPI *)(void *), "ntdll", "RtlNumberGenericTableElementsAvl");
    static ULONG_PTR t[64]; in(t, (void *)avl_confronta, (void *)avl_prendi, (void *)avl_lascia, NULL); BOOLEAN nuovo; for (int i = 0; i < 1000; i++) { int k = i * 7919 % 1000; me(t, &k, sizeof(k), &nuovo); SERVE(nuovo); }
    for (int k = 0; k < 1000; k += 3) SERVE(to(t, &k)); void *r = NULL; int prec = -1, n = 0; while (int *p = (int *)en(t, &r)) { SERVE(*p > prec && *p % 3); prec = *p; n++; } int k = 500, m = 501; printf("     tabella: %d in ordine su %lu\n", n, (unsigned long)qu(t)); return !(n == 666 && qu(t) == 666 && ce(t, &k) && !ce(t, &m));
}
static int t_lunghi() {     // il nome corto si allunga anche dietro \\?\, e un percorso che non c'è dà errore
    WCHAR c[300] = L"\\\\?\\", b[300] = {}; CreateDirectoryW(L"C:\\Cartella dal nome lungo", NULL);
    SERVE(GetShortPathNameW(L"C:\\Cartella dal nome lungo", c + 4, 290) && wcschr(c, L'~')); DWORD n = GetLongPathNameW(c, b, 300);
    printf("     %ls diventa %ls\n", c, n ? b : L"-"); SERVE(n == 30 && !wcscmp(b, L"\\\\?\\C:\\Cartella dal nome lungo")); return GetLongPathNameW(L"\\\\?\\C:\\non esiste", b, 300) != 0;
}
/* 42 */
static int t_schema() {     // uno schema con i caratteri scritti come \uXXXX, come quello di App-V
    static const GUID cd = {0x88d96a05,0xf192,0x11d4,{0xa6,0x5f,0x00,0x40,0x96,0x32,0x51,0xe5}}, cs = {0x88d96a07,0xf192,0x11d4,{0xa6,0x5f,0x00,0x40,0x96,0x32,0x51,0xe5}}; IDispatch *d, *s; BENE(CoInitialize(NULL));
    BENE(CoCreateInstance(cd, NULL, CLSCTX_INPROC_SERVER, IID_IDispatch, (void **)&d)); BENE(CoCreateInstance(cs, NULL, CLSCTX_INPROC_SERVER, IID_IDispatch, (void **)&s));
    auto chiama = [](IDispatch *o, const WCHAR *n, VARIANT *a, UINT k, VARIANT *r) { DISPID i; LPOLESTR w = (LPOLESTR)n; HRESULT h = o->GetIDsOfNames(IID_NULL, &w, 1, 0, &i); DISPPARAMS p = {a, NULL, k, 0}; return FAILED(h) ? h : o->Invoke(i, IID_NULL, 0, DISPATCH_METHOD, &p, r, NULL, NULL); };
    VARIANT x = testo(L"<xs:schema xmlns:xs='http://www.w3.org/2001/XMLSchema' targetNamespace='urn:prova' xmlns='urn:prova'><xs:element name='n'><xs:simpleType><xs:restriction base='xs:string'><xs:pattern value='[^\\u0000-\\u0020\\uFFF9-\\uFFFF]+'/></xs:restriction></xs:simpleType></xs:element></xs:schema>"), r;
    VariantInit(&r); BENE(chiama(d, L"loadXML", &x, 1, &r)); SERVE(V_BOOL(&r)); VARIANT a[2]; V_VT(&a[0]) = VT_DISPATCH; V_DISPATCH(&a[0]) = d; a[1] = testo(L"urn:prova"); HRESULT h = chiama(s, L"add", a, 2, NULL); printf("     schema aggiunto: %08lx\n", (long)h); return FAILED(h);
}

/* 55 */
typedef LONG (WINAPI *chiedi_nome)(const char *, WORD, DWORD, void *, void **, void **); struct domanda { chiedi_nome q; const char *n; LONG e; };
static DWORD WINAPI domanda_filo(void *p) { domanda *x = (domanda *)p; void *r = NULL; x->e = x->q(x->n, 1, 0, NULL, &r, NULL); if (!x->e && !r) x->e = -2; return 0; }
static int t_nome() {     // caricare dnsapi non aspetta la rete, e il nome di questo computer si trova (o no) sempre allo stesso modo
    ULONGLONG t0 = GetTickCount64(); auto q = FN(chiedi_nome, "dnsapi", "DnsQuery_A"); int carica = (int)(GetTickCount64() - t0); SERVE(q);
    auto avvia = FN(int (WINAPI *)(WORD, void *), "ws2_32", "WSAStartup"); auto nome = FN(int (WINAPI *)(char *, int), "ws2_32", "gethostname"); static char dati[1024], me[256]; SERVE(avvia && nome && !avvia(0x202, dati) && !nome(me, sizeof(me)) && me[0]);
    void *r = NULL; t0 = GetTickCount64(); LONG n = q("127.0.0.1", 1, 0, NULL, &r, NULL); int numero = (int)(GetTickCount64() - t0); SERVE(!n && r);
    domanda a[4]; HANDLE f[4]; t0 = GetTickCount64();
    for (int i = 0; i < 4; i++) { a[i].q = q; a[i].n = me; a[i].e = -1; f[i] = CreateThread(NULL, 0, domanda_filo, &a[i], 0, NULL); }
    SERVE(WaitForMultipleObjects(4, f, TRUE, 40000) == WAIT_OBJECT_0); int prima = (int)(GetTickCount64() - t0); t0 = GetTickCount64(); r = NULL; LONG e = q(me, 1, 0, NULL, &r, NULL); int dopo = (int)(GetTickCount64() - t0);
    printf("     caricata in %d ms, numero %d ms, nome del computer: risposta %ld in %d ms, la seconda volta %d ms\n", carica, numero, (long)e, prima, dopo);
    for (auto &x : a) SERVE(x.e == e); SERVE(e == 0 || e == 9003); SERVE(carica < 2000 && numero < 1000 && dopo < 1000); return 0;
}

static const struct { const char *n; int (*f)(); } prove[] = {
    {"29-sicurezza", t_sicurezza}, {"30-kerberos", t_kerberos},
    {"02-popup", t_popup}, {"03-filtro-com", t_filtro}, {"04-nome-corto", t_nomecorto}, {"05-licenze-oneste", t_licenze}, {"06-lingua", t_lingua}, {"07-certificati", t_certificati},
    {"08-browser", t_browser}, {"09-rete", t_rete}, {"10-disco", t_disco}, {"13-pacchetti", t_pacchetti}, {"14-accessibilita", t_accessibilita}, {"16-video", t_video}, {"18-msi", t_msi},
    {"19-documento", t_documento}, {"20-xml", t_xml}, {"22-fotocamera", t_fotocamera}, {"23-firma", t_firma}, {"25-configurazione", t_configurazione}, {"26-analisi", t_analisi}, {"27-svuota", t_svuota}, {"32-avvisi-licenza", t_avvisi}, {"33-attivita", t_attivita}, {"34-avvio-attivita", t_avvio}, {"35-fuoco", t_fuoco}, {"36-chiavi", t_chiavi}, {"36-segreto", t_segreto}, {"39-annulla", t_annulla}, {"40-tabelle", t_tabelle}, {"42-schema", t_schema}, {"43-percorsi", t_lunghi}, {"55-nome-del-computer", t_nome}, {"00-livello-direct3d", t_livello}, {"01-contesti-d2d", t_contesti}, {"11-bitmap-condivisa", t_condivisa},
    {"12-present1", t_present1}, {"15-livelli", t_livelli}, {"15-lista", t_lista}, {"15-ombra", t_ombra}, {"21-sfumatura", t_sfumatura}, {"28-interi-gl41", t_interi},
    {"45-scambio", t_scambio}, {"45-scambio-d2d", t_scambio_d2d}, {"45-tempo", t_scambio_tempo}, {"46-atlante", t_atlante}, {"51-mattonelle", t_mattonelle}, {"52-grafo", t_grafo}, {"54-word", t_word}, {"47-agganciata", t_agganciata}, {"47-scambio-d3d10", t_scambio10} };

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    if (argc > 1) { for (auto &p : prove) if (!strcmp(p.n, argv[1])) { int r = p.f(); fflush(stdout); TerminateProcess(GetCurrentProcess(), r ? 1 : 0); } return 9; }
    int no = 0, tot = 0;
    for (auto &p : prove) {
        char me[MAX_PATH], c[MAX_PATH + 64]; GetModuleFileNameA(NULL, me, MAX_PATH); snprintf(c, sizeof(c), "\"%s\" %s", me, p.n);
        STARTUPINFOA si = {sizeof(si)}; PROCESS_INFORMATION pi; DWORD u = 99;
        if (!CreateProcessA(NULL, c, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) { printf("NO %s: non parte\n", p.n); no++; continue; }
        ULONGLONG t0 = GetTickCount64(); const char *e = ""; if (WaitForSingleObject(pi.hProcess, 60000) == WAIT_TIMEOUT) { TerminateProcess(pi.hProcess, 98); WaitForSingleObject(pi.hProcess, 5000); e = " (bloccato)"; }
        GetExitCodeProcess(pi.hProcess, &u); tot++; if (u) no++; if (u > 98 && !*e) e = " (si è chiuso)"; int dur = (int)((GetTickCount64() - t0) / 1000); if (dur >= 10) printf("     LENTA: %s, %d s\n", p.n, dur);
        printf("%s %s%s%s", u ? "NO" : "ok", p.n, e, "\n"); if (u > 98) printf("     codice %08lx\n", (long)u);
    }
    printf("%d/%d prove riuscite, %d bit\n", tot - no, tot, (int)sizeof(void *) * 8); return no != 0;
}
