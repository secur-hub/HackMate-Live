// Il finto OfficeClickToRun.exe delle prove: un servizio che resta acceso, come quello vero, e la rimozione di tutto il finto Office.
//   /installa crea e avvia il servizio;  /service è il servizio;  /resta aspetta e basta, senza finestre: tiene acceso Wine;
//   qualunque altra riga con «productstoremove» toglie i programmi.
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdio.h>
#define NOME L"ClickToRunSvc"
static SERVICE_STATUS_HANDLE mano; static HANDLE basta;
static void stato(DWORD s) { SERVICE_STATUS t = { SERVICE_WIN32_OWN_PROCESS, s, s == SERVICE_RUNNING ? SERVICE_ACCEPT_STOP | SERVICE_ACCEPT_SHUTDOWN : 0, 0, 0, 0, 0 }; SetServiceStatus(mano, &t); }
static DWORD WINAPI ordine(DWORD c, DWORD a, void *b, void *d) { (void)a; (void)b; (void)d; if (c == SERVICE_CONTROL_STOP || c == SERVICE_CONTROL_SHUTDOWN) SetEvent(basta); else if (c != SERVICE_CONTROL_INTERROGATE) return ERROR_CALL_NOT_IMPLEMENTED; return 0; }
static void WINAPI lavora(DWORD n, WCHAR **v) {
    (void)n; (void)v; basta = CreateEventW(NULL, TRUE, FALSE, NULL); mano = RegisterServiceCtrlHandlerExW(NOME, ordine, NULL);
    stato(SERVICE_RUNNING); WaitForSingleObject(basta, INFINITE); stato(SERVICE_STOPPED);
}
int WINAPI wWinMain(HINSTANCE h, HINSTANCE x, PWSTR riga, int come) {
    (void)h; (void)x; (void)come; SC_HANDLE m, s; SERVICE_STATUS t;
    if (wcsstr(riga, L"/service")) { SERVICE_TABLE_ENTRYW e[] = { { NOME, lavora }, { NULL, NULL } }; return !StartServiceCtrlDispatcherW(e); }
    if (wcsstr(riga, L"/resta")) for (;;) Sleep(1000);
    if (!(m = OpenSCManagerW(NULL, NULL, SC_MANAGER_ALL_ACCESS))) return 2;
    if (wcsstr(riga, L"/installa")) {
        WCHAR f[MAX_PATH], c[MAX_PATH + 20]; GetModuleFileNameW(NULL, f, MAX_PATH); _snwprintf(c, MAX_PATH + 20, L"\"%ls\" /service", f);
        s = CreateServiceW(m, NOME, L"Servizio A portata di clic, finto", SERVICE_ALL_ACCESS, SERVICE_WIN32_OWN_PROCESS, SERVICE_AUTO_START, SERVICE_ERROR_NORMAL, c, NULL, NULL, NULL, NULL, NULL);
        if (!s) s = OpenServiceW(m, NOME, SERVICE_ALL_ACCESS);
        return s && (StartServiceW(s, 0, NULL) || GetLastError() == ERROR_SERVICE_ALREADY_RUNNING) ? 0 : 3;
    }
    if (wcsstr(riga, L"productstoremove=")) {
        static WCHAR p[MAX_PATH + 40]; static const WCHAR *l[] = { L"Word", L"Excel", L"PowerPoint" };
        if ((s = OpenServiceW(m, NOME, SERVICE_ALL_ACCESS))) { ControlService(s, SERVICE_CONTROL_STOP, &t); DeleteService(s); }
        SHGetFolderPathW(NULL, CSIDL_PROGRAM_FILES, NULL, 0, p); wcscat(p, L"\\Microsoft Office"); p[wcslen(p) + 1] = 0;
        SHFILEOPSTRUCTW o = { .wFunc = FO_DELETE, .pFrom = p, .fFlags = FOF_NO_UI }; int e = SHFileOperationW(&o);
        for (int i = 0; i < 3; i++) { SHGetFolderPathW(NULL, CSIDL_COMMON_PROGRAMS, NULL, 0, p); wcscat(p, L"\\"); wcscat(p, l[i]); wcscat(p, L".lnk"); DeleteFileW(p); }
        RegDeleteKeyExW(HKEY_LOCAL_MACHINE, L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\O365ProPlusRetail - it-it", KEY_WOW64_64KEY, 0); return e ? 4 : 0;
    }
    return 1;
}
