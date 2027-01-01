// Il pezzo di «Programmi Windows» che gira dentro l'ambiente Windows: legge i collegamenti, i programmi installati e i tipi di file
// con le funzioni di Windows (così valgono anche i collegamenti «pubblicizzati» dei pacchetti .msi) e toglie le icone dai programmi.
//   strumento elenco USCITA.txt           una riga per cosa, campi separati da tabulazioni, UTF-8 (vedi sotto)
//   strumento icone RICHIESTE.txt         ogni riga: file<tab>numero<tab>uscita.ico
//   strumento esegui COMANDO.txt          avvia la riga di comando scritta nel file, aspetta e restituisce il suo codice
//   strumento cab ARCHIVIO.cab CARTELLA NOME...   estrae dal .cab solo i file chiesti (con il percorso dentro il .cab) con
//                                         cabinet.dll, che sa anche Quantum e LZX (i componenti di Microsoft, F32); 0 se ci sono tutti
//   strumento pronto                      prepara Wine senza mostrare niente (scrivania, caratteri, librerie comuni): F40b
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define COBJMACROS
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <shellapi.h>
#include <msi.h>
#include <setupapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

#define LUNGO 32768
static FILE *uscita;

static void campo(const WCHAR *s) {
    static char b[LUNGO * 3];
    int n = s ? WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, NULL, NULL) : 0;
    for (int i = 0; i < n - 1; i++) fputc((unsigned char)b[i] < 32 ? ' ' : b[i], uscita);
}
static void riga(int n, const WCHAR **c) { for (int i = 0; i < n; i++) { if (i) fputc('\t', uscita); campo(c[i]); } fputc('\n', uscita); }
#define RIGA(...) do { const WCHAR *c_[] = { __VA_ARGS__ }; riga(sizeof c_ / sizeof *c_, c_); } while (0)

// Il percorso del Mac di un file di Windows: solo Wine ha questa funzione, altrove il campo resta vuoto.
static WCHAR *nel_mac(const WCHAR *dos) {
    static WCHAR w[LUNGO]; static char *(CDECL *f)(const WCHAR *); static int cercata;
    if (!cercata) { cercata = 1; f = (void *)GetProcAddress(GetModuleHandleW(L"kernel32"), "wine_get_unix_file_name"); }
    w[0] = 0; char *u = f && dos && *dos ? f(dos) : NULL;
    if (u) { MultiByteToWideChar(CP_UTF8, 0, u, -1, w, LUNGO); HeapFree(GetProcessHeap(), 0, u); }
    return w;
}

// C: che cosa apre un collegamento
//   C  file.lnk  nome  programma  programma-nel-mac  argomenti  cartella  icona  numero  prodotto-msi  lnk-nel-mac  dove(menu|scrivania)
static void collegamento(const WCHAR *lnk, const WCHAR *dove) {
    static WCHAR dest[LUNGO], arg[LUNGO], cart[LUNGO], ico[LUNGO], icoe[LUNGO], carte[LUNGO]; WCHAR num[16], prod[39] = L"", feat[MAX_FEATURE_CHARS + 1] = L"", comp[39] = L"", nome[MAX_PATH];
    IShellLinkW *l; IPersistFile *p; int n = 0;
    dest[0] = arg[0] = cart[0] = ico[0] = 0;
    if (FAILED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&l))) return;
    if (SUCCEEDED(IShellLinkW_QueryInterface(l, &IID_IPersistFile, (void **)&p))) {
        if (SUCCEEDED(IPersistFile_Load(p, lnk, STGM_READ))) {
            IShellLinkW_GetArguments(l, arg, LUNGO); IShellLinkW_GetWorkingDirectory(l, cart, LUNGO); IShellLinkW_GetIconLocation(l, ico, LUNGO, &n);
            if (MsiGetShortcutTargetW(lnk, prod, feat, comp) == ERROR_SUCCESS) {   // installato da un .msi: il percorso lo sa l'installatore
                DWORD k = LUNGO; INSTALLSTATE s = MsiGetComponentPathW(prod, comp, dest, &k);
                if (s != INSTALLSTATE_LOCAL && s != INSTALLSTATE_SOURCE) dest[0] = 0;
            } else prod[0] = 0;
            if (!dest[0] && IShellLinkW_GetPath(l, dest, LUNGO, NULL, 0) != S_OK) IShellLinkW_GetPath(l, dest, LUNGO, NULL, SLGP_RAWPATH);
        }
        IPersistFile_Release(p);
    }
    IShellLinkW_Release(l);
    if (!dest[0]) return;
    ExpandEnvironmentStringsW(ico, icoe, LUNGO); ExpandEnvironmentStringsW(cart, carte, LUNGO);
    lstrcpynW(nome, PathFindFileNameW(lnk), MAX_PATH); PathRemoveExtensionW(nome); wsprintfW(num, L"%d", n);
    WCHAR *mac = wcsdup(nel_mac(dest)), *lm = wcsdup(nel_mac(lnk));
    RIGA(L"C", lnk, nome, dest, mac, arg, carte, icoe, num, prod, lm, dove); free(mac); free(lm);
}
static void cerca(const WCHAR *dir, const WCHAR *dove, int fondo) {
    WIN32_FIND_DATAW d; WCHAR *q = malloc(LUNGO * sizeof *q); if (!q || fondo > 8) { free(q); return; }
    _snwprintf(q, LUNGO, L"%ls\\*", dir); HANDLE h = FindFirstFileW(q, &d);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (!wcscmp(d.cFileName, L".") || !wcscmp(d.cFileName, L"..")) continue;
            _snwprintf(q, LUNGO, L"%ls\\%ls", dir, d.cFileName);
            // sulla Scrivania, che è quella del Mac, si guardano solo i file: le cartelle sono dell'utente
            if (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) { if (*dove == L'm') cerca(q, dove, fondo + 1); }
            else if (!lstrcmpiW(PathFindExtensionW(d.cFileName), L".lnk")) collegamento(q, dove);
        } while (FindNextFileW(h, &d));
        FindClose(h);
    }
    free(q);
}

static WCHAR *valore(HKEY k, const WCHAR *nome) {
    static WCHAR b[6][LUNGO]; static int giro; WCHAR *v = b[giro = (giro + 1) % 6]; DWORD n = (LUNGO - 1) * sizeof(WCHAR), t; v[0] = 0;
    LSTATUS e = RegQueryValueExW(k, nome, NULL, &t, (BYTE *)v, &n);
    if (e == ERROR_SUCCESS && t == REG_DWORD) wsprintfW(v, L"%lu", *(DWORD *)v);
    else if (e != ERROR_SUCCESS || (t != REG_SZ && t != REG_EXPAND_SZ)) v[0] = 0;
    else v[n / sizeof(WCHAR)] = 0;
    if (t == REG_EXPAND_SZ && v[0]) { WCHAR *x = b[giro = (giro + 1) % 6]; ExpandEnvironmentStringsW(v, x, LUNGO); return x; }
    return v;
}
// U: un programma che si può togliere
//   U  chiave  nome  comando  cartella  icona  msi(1)  nascosto(1)
static void installati(HKEY radice, const WCHAR *r, REGSAM vista) {
    HKEY k, s; WCHAR n[256], chiave[400];
    if (RegOpenKeyExW(radice, L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall", 0, KEY_READ | vista, &k)) return;
    for (DWORD i = 0, z = 256; !RegEnumKeyExW(k, i, n, &z, NULL, NULL, NULL, NULL); i++, z = 256) {
        if (RegOpenKeyExW(k, n, 0, KEY_READ | vista, &s)) continue;
        _snwprintf(chiave, 400, L"%ls\\%ls", r, n);
        const WCHAR *a = wcsdup(valore(s, L"DisplayName")), *b = wcsdup(valore(s, L"UninstallString")), *c = wcsdup(valore(s, L"InstallLocation")), *d = wcsdup(valore(s, L"DisplayIcon")), *e = wcsdup(valore(s, L"WindowsInstaller")), *f = wcsdup(valore(s, L"SystemComponent"));
        if (*a || *b) RIGA(L"U", chiave, a, b, c, d, e, f);
        free((void *)a); free((void *)b); free((void *)c); free((void *)d); free((void *)e); free((void *)f); RegCloseKey(s);
    }
    RegCloseKey(k);
}
// T: un tipo di file e il programma che lo apre
//   T  estensione  programma  tipo
static void tipi(void) {
    WCHAR n[256], *c = malloc(LUNGO * sizeof *c), tipo[256]; if (!c) return;
    for (DWORD i = 0, z = 256; ; i++, z = 256) {
        LSTATUS e = RegEnumKeyExW(HKEY_CLASSES_ROOT, i, n, &z, NULL, NULL, NULL, NULL);
        if (e == ERROR_NO_MORE_ITEMS) break;
        if (e || n[0] != L'.') continue;
        LONG q = sizeof tipo; if (RegQueryValueW(HKEY_CLASSES_ROOT, n, tipo, &q) || !tipo[0]) continue;
        DWORD l = LUNGO; if (AssocQueryStringW(ASSOCF_INIT_IGNOREUNKNOWN | ASSOCF_NOTRUNCATE, ASSOCSTR_EXECUTABLE, n, NULL, c, &l) != S_OK) continue;
        RIGA(L"T", n, c, tipo);
    }
    free(c);
}
// P: un programma registrato in «App Paths», per chi non crea collegamenti
//   P  programma  programma-nel-mac
static void percorsi(HKEY radice, REGSAM vista) {
    HKEY k, s; WCHAR n[256];
    if (RegOpenKeyExW(radice, L"Software\\Microsoft\\Windows\\CurrentVersion\\App Paths", 0, KEY_READ | vista, &k)) return;
    for (DWORD i = 0, z = 256; !RegEnumKeyExW(k, i, n, &z, NULL, NULL, NULL, NULL); i++, z = 256) {
        if (RegOpenKeyExW(k, n, 0, KEY_READ | vista, &s)) continue;
        WCHAR *v = valore(s, NULL); PathUnquoteSpacesW(v); if (*v) RIGA(L"P", v, nel_mac(v)); RegCloseKey(s);
    }
    RegCloseKey(k);
}
// Office installato ma non registrato in «App Paths»: i suoi programmi stanno sempre lì
static void office(int dove) {
    static const WCHAR *n[] = { L"WINWORD", L"EXCEL", L"POWERPNT", L"OUTLOOK", L"ONENOTE", L"MSACCESS", L"MSPUB" }; WCHAR p[MAX_PATH], f[MAX_PATH + 64];
    if (SHGetFolderPathW(NULL, dove, NULL, 0, p) != S_OK) return;
    for (int i = 0; i < 7; i++) { _snwprintf(f, MAX_PATH + 64, L"%ls\\Microsoft Office\\root\\Office16\\%ls.EXE", p, n[i]); if (GetFileAttributesW(f) != INVALID_FILE_ATTRIBUTES) RIGA(L"P", f, nel_mac(f)); }
}
static int elenco(const WCHAR *file) {
    static const struct { int id; const WCHAR *dove; } posti[] = { { CSIDL_COMMON_STARTMENU, L"menu" }, { CSIDL_STARTMENU, L"menu" }, { CSIDL_COMMON_DESKTOPDIRECTORY, L"scrivania" }, { CSIDL_DESKTOPDIRECTORY, L"scrivania" } };
    WCHAR p[MAX_PATH]; if (!(uscita = _wfopen(file, L"wb"))) return 2;
    for (int i = 0; i < 4; i++) if (SHGetFolderPathW(NULL, posti[i].id, NULL, 0, p) == S_OK) { RIGA(L"D", posti[i].dove, p, nel_mac(p)); cerca(p, posti[i].dove, 0); }
    installati(HKEY_LOCAL_MACHINE, L"HKLM64", KEY_WOW64_64KEY); installati(HKEY_LOCAL_MACHINE, L"HKLM32", KEY_WOW64_32KEY); installati(HKEY_CURRENT_USER, L"HKCU", 0);
    percorsi(HKEY_LOCAL_MACHINE, KEY_WOW64_64KEY); percorsi(HKEY_LOCAL_MACHINE, KEY_WOW64_32KEY); percorsi(HKEY_CURRENT_USER, 0); office(CSIDL_PROGRAM_FILES); office(CSIDL_PROGRAM_FILESX86);
    tipi(); RIGA(L"FINE"); int e = ferror(uscita); return fclose(uscita) || e ? 3 : 0;   // senza la riga FINE l'elenco è interrotto
}

#pragma pack(push, 1)
typedef struct { BYTE w, h, colori, r; WORD piani, bit; DWORD byte; WORD id; } VOCE;      // dentro il programma
typedef struct { WORD zero, tipo, n; VOCE v[1]; } GRUPPO;
typedef struct { BYTE w, h, colori, r; WORD piani, bit; DWORD byte, dove; } VOCEFILE;     // dentro un file .ico
#pragma pack(pop)
struct scelta { int voglio, i; WCHAR *nome; };
static WCHAR *copia_nome(const WCHAR *n) { return IS_INTRESOURCE(n) ? (WCHAR *)n : wcsdup(n); }
static BOOL CALLBACK gruppo(HMODULE m, LPCWSTR t, LPWSTR n, LONG_PTR p) {
    struct scelta *s = (void *)p; (void)m; (void)t;
    if (s->voglio < 0 ? IS_INTRESOURCE(n) && (WORD)(ULONG_PTR)n == (WORD)-s->voglio : s->i == s->voglio) { s->nome = copia_nome(n); return FALSE; }
    s->i++; return TRUE;
}
static int icona(const WCHAR *da, int numero, const WCHAR *a) {
    if (!lstrcmpiW(PathFindExtensionW(da), L".ico")) return CopyFileW(da, a, FALSE) ? 0 : 1;
    HMODULE m = LoadLibraryExW(da, NULL, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE); if (!m) return 1;
    struct scelta s = { numero, 0, NULL }; EnumResourceNamesW(m, RT_GROUP_ICON, gruppo, (LONG_PTR)&s);
    if (!s.nome && numero) { s = (struct scelta){ 0, 0, NULL }; EnumResourceNamesW(m, RT_GROUP_ICON, gruppo, (LONG_PTR)&s); }
    HRSRC r = s.nome ? FindResourceW(m, s.nome, RT_GROUP_ICON) : NULL; GRUPPO *g = r ? LockResource(LoadResource(m, r)) : NULL; int e = 1;
    if (g && g->n && SizeofResource(m, r) >= 6 + g->n * sizeof(VOCE)) {
        FILE *f = _wfopen(a, L"wb");
        if (f) {
            DWORD dove = 6 + g->n * sizeof(VOCEFILE); WORD buone = 0; fseek(f, dove, SEEK_SET); VOCEFILE *v = calloc(g->n, sizeof *v);
            for (int i = 0; v && i < g->n; i++) {
                HRSRC q = FindResourceW(m, MAKEINTRESOURCEW(g->v[i].id), RT_ICON); void *d = q ? LockResource(LoadResource(m, q)) : NULL; DWORD l = q ? SizeofResource(m, q) : 0;
                if (!d || !l) continue;
                v[buone] = (VOCEFILE){ g->v[i].w, g->v[i].h, g->v[i].colori, 0, g->v[i].piani, g->v[i].bit, l, dove }; fwrite(d, 1, l, f); dove += l; buone++;
            }
            WORD testa[3] = { 0, 1, buone }; fseek(f, 0, SEEK_SET); fwrite(testa, 2, 3, f); if (v) fwrite(v, sizeof *v, g->n, f); free(v); e = fclose(f) || !buone;
        }
    }
    FreeLibrary(m); return e;
}
static WCHAR *leggi(const WCHAR *file) {
    FILE *f = _wfopen(file, L"rb"); if (!f) return NULL;
    fseek(f, 0, SEEK_END); long n = ftell(f); rewind(f); char *b = malloc(n + 1); WCHAR *w = malloc((n + 1) * sizeof *w);
    if (!b || !w) { fclose(f); return NULL; }
    n = (long)fread(b, 1, n, f); b[n] = 0; fclose(f); MultiByteToWideChar(CP_UTF8, 0, b, -1, w, n + 1); free(b); return w;
}
static int icone(const WCHAR *file) {
    WCHAR *t = leggi(file), *r, *resto; int male = 0; if (!t) return 2;
    for (r = t; r && *r; r = resto) {
        if ((resto = wcschr(r, L'\n'))) *resto++ = 0;
        WCHAR *n = wcschr(r, L'\t'), *u = n ? wcschr(n + 1, L'\t') : NULL; if (!u) continue;
        *n++ = 0; *u++ = 0; if (icona(r, _wtoi(n), u)) male++;
    }
    return male ? 1 : 0;
}
static int avvia(WCHAR *comando) {
    STARTUPINFOW si = { .cb = sizeof si }; PROCESS_INFORMATION pi; DWORD c = 1;
    if (!CreateProcessW(NULL, comando, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) return (int)GetLastError();
    WaitForSingleObject(pi.hProcess, INFINITE); GetExitCodeProcess(pi.hProcess, &c); return (int)c;
}
// cab: i nomi chiesti si confrontano senza badare a maiuscole e con «/» uguale a «\\»
struct cab { WCHAR **nomi; int n, *presi; const WCHAR *dove; };
static int stesso_nome(const WCHAR *a, const WCHAR *b) {
    for (; *a && *b; a++, b++) {
        WCHAR x = *a == L'/' ? L'\\' : towlower(*a), y = *b == L'/' ? L'\\' : towlower(*b);
        if (x != y) return 0;
    }
    return !*a && !*b;
}
static UINT CALLBACK nel_cab(PVOID c, UINT avviso, UINT_PTR p1, UINT_PTR p2) {
    struct cab *k = c; (void)p2;
    if (avviso != SPFILENOTIFY_FILEINCABINET) return NO_ERROR;
    FILE_IN_CABINET_INFO_W *f = (FILE_IN_CABINET_INFO_W *)p1;
    for (int i = 0; i < k->n; i++) {
        if (!stesso_nome(f->NameInCabinet, k->nomi[i])) continue;
        swprintf(f->FullTargetName, MAX_PATH, L"%ls\\%ls", k->dove, k->nomi[i]);
        for (WCHAR *x = f->FullTargetName; *x; x++) if (*x == L'/') *x = L'\\';
        WCHAR su[MAX_PATH]; lstrcpynW(su, f->FullTargetName, MAX_PATH); PathRemoveFileSpecW(su); SHCreateDirectoryExW(NULL, su, NULL);
        k->presi[i] = 1; return FILEOP_DOIT;
    }
    return FILEOP_SKIP;
}
static int estrai_cab(const WCHAR *cab, const WCHAR *dove, int n, WCHAR **nomi) {
    struct cab k = { nomi, n, calloc(n, sizeof(int)), dove }; int mancano = 0;
    if (!k.presi) return 2;
    SHCreateDirectoryExW(NULL, dove, NULL);
    if (!SetupIterateCabinetW(cab, 0, nel_cab, &k)) fprintf(stderr, "cab: SetupIterateCabinet non riesce (%lu)\n", GetLastError());
    for (int i = 0; i < n; i++) if (!k.presi[i]) { fprintf(stderr, "cab: manca %ls\n", nomi[i]); mancano++; }
    free(k.presi); return mancano ? 1 : 0;
}
// Prepara Wine senza mostrare niente: la scrivania (che accende explorer e il driver delle finestre del Mac), i caratteri
// e le librerie che usano quasi tutti i programmi. Così il primo programma vero trova tutto già acceso e già letto dal disco.
static int pronto(void) {
    static const WCHAR *librerie[] = { L"comctl32.dll", L"comdlg32.dll", L"shell32.dll", L"oleaut32.dll", L"uxtheme.dll", L"gdiplus.dll", L"riched20.dll", L"msftedit.dll", L"windowscodecs.dll", L"dwrite.dll" };   // niente Direct3D: nei Giochi accenderebbe Metal
    GetDesktopWindow();
    HDC dc = GetDC(NULL); RECT r = { 0, 0, 100, 100 }; DrawTextW(dc, L"Pronto", -1, &r, DT_CALCRECT); ReleaseDC(NULL, dc);
    for (size_t i = 0; i < sizeof(librerie) / sizeof(*librerie); i++) LoadLibraryW(librerie[i]);
    return 0;
}

int wmain(int n, WCHAR **v) {
    SetErrorMode(SEM_FAILCRITICALERRORS); CoInitialize(NULL);
    if (n == 3 && !wcscmp(v[1], L"elenco")) return elenco(v[2]);
    if (n == 3 && !wcscmp(v[1], L"icone")) return icone(v[2]);
    if (n == 3 && !wcscmp(v[1], L"esegui")) { WCHAR *c = leggi(v[2]); return c ? avvia(c) : 2; }
    if (n >= 5 && !wcscmp(v[1], L"cab")) return estrai_cab(v[2], v[3], n - 4, v + 4);
    if (n == 2 && !wcscmp(v[1], L"pronto")) return pronto();
    fputs("strumento elenco|icone|esegui|cab|pronto\n", stderr); return 2;
}
