// Una DLL che si mette davanti a NtCreateFile e NtOpenKey(Ex) dentro ntdll, come fa Office con i suoi file virtuali, e durante
// l'intercettazione chiede la lingua dell'utente. Nessun codice altrui: il salto è scritto qui.
#include <windows.h>
#include <winternl.h>
#include <string.h>
struct Conti { LONG file, chiavi, lingua, profondita; char passo[60]; BYTE inizio[3][16]; };
extern "C" __declspec(dllexport) Conti conti; Conti conti;
static __thread int dentro;
static void lingua() { if (conti.lingua >= 200) return; LONG p = dentro; if (p > conti.profondita) conti.profondita = p; if (dentro > 1) return; ULONG n = 0, z = 0; GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, &n, 0, &z); if (GetUserDefaultUILanguage() && GetThreadUILanguage()) InterlockedIncrement(&conti.lingua); }
typedef NTSTATUS(NTAPI *FILE_)(HANDLE *, ACCESS_MASK, OBJECT_ATTRIBUTES *, IO_STATUS_BLOCK *, LARGE_INTEGER *, ULONG, ULONG, ULONG, ULONG, void *, ULONG);
typedef NTSTATUS(NTAPI *CHIAVE)(HANDLE *, ACCESS_MASK, OBJECT_ATTRIBUTES *); typedef NTSTATUS(NTAPI *CHIAVEX)(HANDLE *, ACCESS_MASK, OBJECT_ATTRIBUTES *, ULONG);
static FILE_ vfile; static CHIAVE vchiave; static CHIAVEX vchiavex;
static NTSTATUS NTAPI nfile(HANDLE *h, ACCESS_MASK a, OBJECT_ATTRIBUTES *o, IO_STATUS_BLOCK *i, LARGE_INTEGER *l, ULONG b, ULONG c, ULONG d, ULONG e, void *f, ULONG g) { InterlockedIncrement(&conti.file); dentro++; lingua(); dentro--; return vfile(h, a, o, i, l, b, c, d, e, f, g); }
static NTSTATUS NTAPI nchiave(HANDLE *h, ACCESS_MASK a, OBJECT_ATTRIBUTES *o) { InterlockedIncrement(&conti.chiavi); dentro++; lingua(); dentro--; return vchiave(h, a, o); }
static NTSTATUS NTAPI nchiavex(HANDLE *h, ACCESS_MASK a, OBJECT_ATTRIBUTES *o, ULONG x) { InterlockedIncrement(&conti.chiavi); dentro++; lingua(); dentro--; return vchiavex(h, a, o, x); }
static void *aggancia(const char *nome, void *nuovo, int k) {
    BYTE *f = (BYTE *)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), nome); strcpy(conti.passo, nome); if (!f) return 0; memcpy(conti.inizio[k], f, 16);
    BYTE *t = (BYTE *)VirtualAlloc(0, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE); if (!t) return 0; DWORD v;
#ifdef _WIN64
    if (f[0] != 0x4c || f[1] != 0x8b || f[2] != 0xd1 || f[3] != 0xb8) { strcat(conti.passo, ": inizio insolito"); return 0; }   // mov r10,rcx; mov eax,numero
    memcpy(t, f, 32); if (!VirtualProtect(f, 16, PAGE_EXECUTE_READWRITE, &v)) { strcat(conti.passo, ": VirtualProtect"); return 0; } BYTE s[12] = {0x48, 0xb8}; memcpy(s + 2, &nuovo, 8); s[10] = 0xff; s[11] = 0xe0; memcpy(f, s, 12);
#else
    if (f[0] != 0xb8) { strcat(conti.passo, ": inizio insolito"); return 0; }   // mov eax,numero; mov edx,indirizzo; call edx; ret n
    memcpy(t, f, 16); if (!VirtualProtect(f, 16, PAGE_EXECUTE_READWRITE, &v)) { strcat(conti.passo, ": VirtualProtect"); return 0; } f[0] = 0xe9; *(DWORD *)(f + 1) = (BYTE *)nuovo - (f + 5);
#endif
    VirtualProtect(f, 16, v, &v); FlushInstructionCache(GetCurrentProcess(), f, 16); return t; }
extern "C" __declspec(dllexport) int metti() { if (!(vfile = (FILE_)aggancia("NtCreateFile", (void *)nfile, 0))) return 1; if (!(vchiave = (CHIAVE)aggancia("NtOpenKey", (void *)nchiave, 1))) return 2; if (!(vchiavex = (CHIAVEX)aggancia("NtOpenKeyEx", (void *)nchiavex, 2))) return 3; strcpy(conti.passo, "messi"); return 0; }
