/* Il Vulkan che un programma porta con sé trova il suo disegnatore software?   vk.exe CARTELLA [senza-variabile]
   Fa quello che fa il motore grafico di Chromium: dice con una variabile dov'è la scheda del disegnatore, carica vulkan-1.dll della cartella e chiede le estensioni. */
#include <windows.h>
#include <stdio.h>
typedef struct { char nome[256]; UINT32 v; } Ext;
typedef INT32 (WINAPI *Elenca)(const char *, UINT32 *, Ext *);
int wmain(int c, WCHAR **a)
{
    WCHAR p[MAX_PATH], q[MAX_PATH]; HANDLE t; BYTE b[256]; DWORD n = 0; UINT32 k = 0, i, s = 0, w = 0; HMODULE m; Elenca f; Ext *e; INT32 r;
    if (c < 2) return 2;
    if (OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &t) && GetTokenInformation(t, TokenIntegrityLevel, b, sizeof b, &n))
    { PSID d = ((TOKEN_MANDATORY_LABEL *)b)->Label.Sid; printf("livello del programma: 0x%lx\n", *GetSidSubAuthority(d, *GetSidSubAuthorityCount(d) - 1)); }
    if (c < 3) { swprintf(p, MAX_PATH, L"%ls\\vk_swiftshader_icd.json", a[1]); SetEnvironmentVariableW(L"VK_ICD_FILENAMES", p); SetEnvironmentVariableW(L"VK_DRIVER_FILES", p); }
    swprintf(p, MAX_PATH, L"%ls\\vulkan-1.dll", a[1]);
    if (!(m = LoadLibraryExW(p, NULL, LOAD_WITH_ALTERED_SEARCH_PATH))) { printf("vulkan-1 non si carica: %lu\n", GetLastError()); return 1; }
    GetModuleFileNameW(m, q, MAX_PATH); printf("caricata: %ls\n", q);
    if (!(f = (Elenca)(void *)GetProcAddress(m, "vkEnumerateInstanceExtensionProperties"))) return 1;
    r = f(NULL, &k, NULL); e = calloc(k + 1, sizeof *e); if (!r) r = f(NULL, &k, e);
    for (i = 0; i < k; i++) { s |= !strcmp(e[i].nome, "VK_KHR_surface"); w |= !strcmp(e[i].nome, "VK_KHR_win32_surface"); }
    printf("esito %d, estensioni %u, VK_KHR_surface %s, VK_KHR_win32_surface %s, disegnatore software %s\n", r, k, s ? "si" : "no", w ? "si" : "no", GetModuleHandleW(L"vk_swiftshader.dll") ? "caricato" : "non caricato");
    return !(s && w);
}
