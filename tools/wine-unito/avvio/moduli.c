/* Le librerie caricate da un programma Windows acceso, con indirizzo e misura: servono a dire in quale libreria cadono
 * i campioni di «sample», che per le librerie di Windows vede solo indirizzi.
 *   moduli.exe NOME.exe     ->  una riga «base misura nome» per libreria (indirizzi in esadecimale)
 * Scritto per le prove di HackMate-Live (GPL-3.0). */
#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>

int wmain(int argc, WCHAR **argv) {
    PROCESSENTRY32W pe = { sizeof pe }; MODULEENTRY32W me = { sizeof me }; DWORD pid = 0; HANDLE s;
    if (argc < 2) return 2;
    s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (Process32FirstW(s, &pe)) do { if (!_wcsicmp(pe.szExeFile, argv[1])) pid = pe.th32ProcessID; } while (Process32NextW(s, &pe));
    CloseHandle(s);
    if (!pid) { fprintf(stderr, "processo non trovato\n"); return 1; }
    s = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (s == INVALID_HANDLE_VALUE) { fprintf(stderr, "librerie non lette\n"); return 1; }
    if (Module32FirstW(s, &me)) do {
        char n[MAX_PATH * 3]; WideCharToMultiByte(CP_UTF8, 0, me.szModule, -1, n, sizeof n, NULL, NULL);
        printf("%llx %lx %s\n", (unsigned long long)(ULONG_PTR)me.modBaseAddr, (unsigned long)me.modBaseSize, n);
    } while (Module32NextW(s, &me));
    CloseHandle(s); return 0;
}
