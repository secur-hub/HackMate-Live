/* Che cosa trova un programma Windows nelle cartelle dell'utente. Non le crea: guarda, e prova a scriverci un file che poi toglie. */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shlobj.h>
#include <stdio.h>

static WCHAR profili[MAX_PATH], io[MAX_PATH];

static int di_un_altro(const WCHAR *p)     /* dentro la cartella di un altro utente? */
{
    size_t n = wcslen(profili), m = wcslen(io);
    if (_wcsnicmp(p, profili, n) || !_wcsnicmp(p + n, L"Public", 6)) return 0;
    return _wcsnicmp(p + n, io, m) || (p[n + m] && p[n + m] != '\\');
}

static void guarda(const char *nome, const WCHAR *p)
{
    WCHAR f[MAX_PATH + 40]; HANDLE h; WIN32_FIND_DATAW d; DWORD a = GetFileAttributesW(p);
    printf("cartella %-10s %ls: ", nome, p);
    if (a == INVALID_FILE_ATTRIBUTES) { printf("manca (errore %lu)\n", GetLastError()); return; }
    if (!(a & FILE_ATTRIBUTE_DIRECTORY)) { printf("non e' una cartella\n"); return; }
    _snwprintf(f, MAX_PATH + 40, L"%ls\\*", p); h = FindFirstFileW(f, &d);
    if (h == INVALID_HANDLE_VALUE) printf("non si legge (errore %lu), ", GetLastError()); else { FindClose(h); printf("si legge, "); }
    _snwprintf(f, MAX_PATH + 40, L"%ls\\hml-%lu.txt", p, GetCurrentProcessId());
    h = CreateFileW(f, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_FLAG_DELETE_ON_CLOSE, NULL);
    if (h == INVALID_HANDLE_VALUE) printf("non si scrive (errore %lu)", GetLastError()); else { CloseHandle(h); printf("si scrive"); }
    printf("%s\n", di_un_altro(p) ? ", DI UN ALTRO" : "");
}

int main(void)
{
    static const struct { const char *nome; int id; } c[] = {
        {"Desktop", CSIDL_DESKTOPDIRECTORY}, {"Documents", CSIDL_PERSONAL}, {"Pictures", CSIDL_MYPICTURES}, {"Music", CSIDL_MYMUSIC}, {"Videos", CSIDL_MYVIDEO},
        {"Roaming", CSIDL_APPDATA}, {"Local", CSIDL_LOCAL_APPDATA}, {"StartMenu", CSIDL_STARTMENU}, {"Recent", CSIDL_RECENT} };
    static const WCHAR *var[] = { L"USERPROFILE", L"APPDATA", L"LOCALAPPDATA", L"TEMP", L"TMP" };
    WCHAR p[MAX_PATH], n[MAX_PATH], *q; DWORD i, a, b, t, altri = 0; HKEY k;

    GetEnvironmentVariableW(L"USERPROFILE", profili, MAX_PATH);
    if ((q = wcsrchr(profili, '\\'))) { lstrcpyW(io, q + 1); q[1] = 0; }
    for (i = 0; i < ARRAYSIZE(c); i++)
        if (SUCCEEDED(SHGetFolderPathW(NULL, c[i].id | CSIDL_FLAG_DONT_VERIFY, NULL, SHGFP_TYPE_CURRENT, p))) guarda(c[i].nome, p);
    if (SUCCEEDED(SHGetKnownFolderPath(&FOLDERID_Downloads, KF_FLAG_DONT_VERIFY, NULL, &q))) guarda("Downloads", q);
    for (i = 0; i < ARRAYSIZE(var); i++)
    {
        if (!GetEnvironmentVariableW(var[i], p, MAX_PATH)) { printf("variabile %ls manca\n", var[i]); continue; }
        a = GetFileAttributesW(p); printf("variabile %ls %ls%s%s\n", var[i], p, a == INVALID_FILE_ATTRIBUTES ? ": manca" : "", di_un_altro(p) ? ", DI UN ALTRO" : "");
    }
    GetTempPathW(MAX_PATH, p); a = GetTempFileNameW(p, L"hml", 0, n); if (a) DeleteFileW(n);
    printf("file temporaneo %s\n", a ? "si" : "NO");
    if (!RegOpenKeyExW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Shell Folders", 0, KEY_READ, &k))
    {
        for (i = 0; a = MAX_PATH, b = sizeof(p) - 2, memset(p, 0, sizeof(p)), !RegEnumValueW(k, i, n, &a, NULL, &t, (BYTE *)p, &b); i++)
            if (di_un_altro(p)) altri++;
        printf("Shell Folders %lu voci, %lu DI UN ALTRO\n", i, altri); RegCloseKey(k);
    }
    return 0;
}
