// Quello che si apre con l'app nella prova vera: esegue la riga scritta in lancia.txt, accanto a sé, e aspetta. Così l'installatore di
// Microsoft con i suoi parametri passa dalle stesse funzioni di un doppio clic.
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <stdio.h>
int WINAPI wWinMain(HINSTANCE h, HINSTANCE x, PWSTR riga, int come) {
    (void)h; (void)x; (void)riga; (void)come; WCHAR f[MAX_PATH], *u, c[2048] = L""; char b[2048]; DWORD e = 1;
    GetModuleFileNameW(NULL, f, MAX_PATH); if (!(u = wcsrchr(f, L'\\'))) return 2;
    *u = 0; SetCurrentDirectoryW(f); FILE *q = _wfopen(L"lancia.txt", L"rb"); if (!q) return 3;
    b[fread(b, 1, sizeof b - 1, q)] = 0; fclose(q); b[strcspn(b, "\r\n")] = 0; MultiByteToWideChar(CP_UTF8, 0, b, -1, c, 2048);
    STARTUPINFOW s = { .cb = sizeof s }; PROCESS_INFORMATION p; if (!CreateProcessW(NULL, c, NULL, NULL, FALSE, 0, NULL, NULL, &s, &p)) return 4;
    WaitForSingleObject(p.hProcess, INFINITE); GetExitCodeProcess(p.hProcess, &e); return (int)e;
}
