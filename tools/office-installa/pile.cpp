// Chi tiene fermo Excel? pile.exe CLASSE: guarda se la finestra risponde e, quando non risponde, dove si trova il filo che la gestisce.
// Escono solo nomi di librerie, distanze dal loro inizio e, per le librerie fuori da Office, il nome esportato piu' vicino. Il codice non si legge.
//   Righe: MODULO base grandezza nome | GIRO blocco N: da A a B | PILA blocco|normale N ora: punto < chi lo chiama < … | PUNTI blocco|normale N: libreria quante; …
// Finisce quando compare C:\pile-fine.txt.
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <algorithm>
#include <map>
#include <string>
#include <vector>
struct Modulo { ULONG64 base; DWORD dim; std::string nome; bool office, letto; std::vector<RUNTIME_FUNCTION> tab; std::map<DWORD, std::string> esporta; };
static HANDLE proc; static std::vector<Modulo> mod; static ULONG64 mancante;
static double ora() { FILETIME f; GetSystemTimeAsFileTime(&f); return (((unsigned long long)f.dwHighDateTime << 32 | f.dwLowDateTime) - 116444736000000000ull) / 1e7; }
static bool leggi(ULONG64 da, void *a, SIZE_T n) { SIZE_T k = 0; return ReadProcessMemory(proc, (void *)da, a, n, &k) && k == n; }
static void elenca()
{
    static HMODULE h[2000]; DWORD n = 0; if (!EnumProcessModules(proc, h, sizeof(h), &n)) return; n = std::min<DWORD>(n / sizeof(HMODULE), 2000);
    for (DWORD i = 0; i < n; i++)
    {
        bool c = false; for (size_t j = 0; j < mod.size(); j++) c |= mod[j].base == (ULONG64)h[i]; if (c) continue;
        MODULEINFO k = {}; WCHAR w[MAX_PATH] = L""; char b[MAX_PATH * 3]; GetModuleInformation(proc, h[i], &k, sizeof(k)); GetModuleFileNameExW(proc, h[i], w, MAX_PATH); CharLowerW(w); const WCHAR *s = wcsrchr(w, '\\');
        WideCharToMultiByte(CP_UTF8, 0, s ? s + 1 : w, -1, b, sizeof(b), 0, 0); Modulo m; m.base = (ULONG64)h[i]; m.dim = k.SizeOfImage; m.nome = b; m.office = wcsstr(w, L"\\microsoft office\\") || wcsstr(w, L"\\microsoft shared\\"); m.letto = false; mod.push_back(m);
        printf("MODULO %llx %lx %s%s\n", m.base, m.dim, b, m.office ? " office" : "");
    }
    fflush(stdout);
}
static Modulo *trova(ULONG64 p)
{
    for (int g = 0; g < 2; g++) { for (size_t i = 0; i < mod.size(); i++) if (p >= mod[i].base && p < mod[i].base + mod[i].dim) return &mod[i]; if (p >> 16 == mancante) break; elenca(); }
    mancante = p >> 16; return NULL;
}
static void prepara(Modulo *m)      // la tabella che dice come risalire la pila e, fuori da Office, i nomi esportati
{
    m->letto = true; IMAGE_DOS_HEADER d; IMAGE_NT_HEADERS64 n; if (!leggi(m->base, &d, sizeof(d)) || !leggi(m->base + d.e_lfanew, &n, sizeof(n))) return;
    IMAGE_DATA_DIRECTORY e = n.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION], x = n.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (e.Size) { m->tab.resize(e.Size / sizeof(RUNTIME_FUNCTION)); if (!leggi(m->base + e.VirtualAddress, &m->tab[0], m->tab.size() * sizeof(RUNTIME_FUNCTION))) m->tab.clear(); }
    IMAGE_EXPORT_DIRECTORY t; if (m->office || !x.Size || !leggi(m->base + x.VirtualAddress, &t, sizeof(t)) || !t.NumberOfNames || !t.NumberOfFunctions) return;
    std::vector<DWORD> f(t.NumberOfFunctions), k(t.NumberOfNames); std::vector<WORD> o(t.NumberOfNames); std::vector<char> z(x.Size + 1);
    if (!leggi(m->base + t.AddressOfFunctions, &f[0], f.size() * 4) || !leggi(m->base + t.AddressOfNames, &k[0], k.size() * 4) || !leggi(m->base + t.AddressOfNameOrdinals, &o[0], o.size() * 2) || !leggi(m->base + x.VirtualAddress, &z[0], x.Size)) return;
    for (size_t i = 0; i < k.size(); i++) if (o[i] < f.size() && k[i] >= x.VirtualAddress && k[i] < x.VirtualAddress + x.Size) m->esporta[f[o[i]]] = &z[k[i] - x.VirtualAddress];
}
static std::string punto(ULONG64 p, bool nome = true)
{
    Modulo *m = trova(p); char b[300]; if (!m) { snprintf(b, 300, "fuori %llx", p); return b; } if (!m->letto) prepara(m); DWORD r = (DWORD)(p - m->base);
    std::map<DWORD, std::string>::iterator i = m->esporta.upper_bound(r); if (nome && i != m->esporta.begin()) { --i; snprintf(b, 300, "%s+%lx(%s+%lx)", m->nome.c_str(), r, i->second.substr(0, 60).c_str(), r - i->first); } else snprintf(b, 300, "%s+%lx", m->nome.c_str(), r);
    return b;
}
static bool risali(CONTEXT &c)      // un passo verso chi ha chiamato, con le regole pubbliche di Windows a 64 bit
{
    ULONG64 *reg = &c.Rax, b8; Modulo *m = trova(c.Rip); if (m && !m->letto) prepara(m); DWORD r = m ? (DWORD)(c.Rip - m->base) : 0; RUNTIME_FUNCTION f = {}; bool c_e = false;
    if (m) { size_t a = 0, z = m->tab.size(); while (a < z) { size_t q = (a + z) / 2; if (r < m->tab[q].BeginAddress) z = q; else if (r >= m->tab[q].EndAddress) a = q + 1; else { f = m->tab[q]; c_e = true; break; } } }
    for (int giri = 0; c_e && giri < 8; giri++)
    {
        BYTE u[4 + 512 + 16] = {}; if (!leggi(m->base + (f.UnwindData & ~1u), u, 4)) return false; int n = u[2]; if (!leggi(m->base + (f.UnwindData & ~1u), u, 4 + ((n + 1) & ~1) * 2 + ((u[0] >> 3) & 4 ? 12 : 0))) return false;
        DWORD dentro = giri ? 0xffffffff : r - f.BeginAddress; int fr = u[3] & 15; ULONG64 fo = (u[3] >> 4) * 16; bool prologo = dentro < u[1]; ULONG64 quadro = fr && !prologo ? reg[fr] - fo : c.Rsp; BYTE *k = u + 4;
        for (int i = 0; i < n;)
        {
            int op = k[i * 2 + 1] & 15, inf = k[i * 2 + 1] >> 4, passi = 1; bool fatto = !prologo || k[i * 2] <= dentro; DWORD v16 = *(WORD *)(k + i * 2 + 2), v32 = v16 | (DWORD)*(WORD *)(k + i * 2 + 4) << 16;
            switch (op)
            {
            case 0: if (fatto) { if (!leggi(c.Rsp, &b8, 8)) return false; reg[inf] = b8; c.Rsp += 8; } break;
            case 1: passi = inf ? 3 : 2; if (fatto) c.Rsp += inf ? v32 : v16 * 8; break;
            case 2: if (fatto) c.Rsp += inf * 8 + 8; break;
            case 3: if (fatto) c.Rsp = reg[fr] - fo; break;
            case 4: passi = 2; if (fatto && leggi(quadro + v16 * 8, &b8, 8)) reg[inf] = b8; break;
            case 5: passi = 3; if (fatto && leggi(quadro + v32, &b8, 8)) reg[inf] = b8; break;
            case 6: case 8: passi = 2; break;
            case 7: case 9: passi = 3; break;
            case 10: { ULONG64 s = c.Rsp + (inf ? 8 : 0); return leggi(s, &c.Rip, 8) && leggi(s + 24, &c.Rsp, 8); }
            default: return false;
            }
            i += passi;
        }
        if (!((u[0] >> 3) & 4)) break;
        memcpy(&f, k + ((n + 1) & ~1) * 2, 12);
    }
    if (!leggi(c.Rsp, &b8, 8)) return false; c.Rip = b8; c.Rsp += 8; return b8 != 0;
}
static bool dove(HANDLE t, CONTEXT &c, std::string *pila)
{
    if (SuspendThread(t) == (DWORD)-1) return false;
    memset(&c, 0, sizeof(c)); c.ContextFlags = CONTEXT_FULL; bool ok = GetThreadContext(t, &c);
    if (ok && pila) { CONTEXT k = c; *pila = punto(k.Rip); for (int i = 0; i < 60; i++) { ULONG64 s = k.Rsp; if (!risali(k) || k.Rsp <= s) break; *pila += " < " + punto(k.Rip); } }
    ResumeThread(t); return ok;
}
static void serie(HANDLE t, const char *che, int n, int quante, int pausa)
{
    std::map<std::string, int> lib, pre; int tot = 0; CONTEXT c;
    for (int i = 0; i < quante; i++)
    {
        std::string p; double o = ora(); if (dove(t, c, &p)) printf("PILA %s %d %.1f: %s\n", che, n, o, p.c_str());
        for (int j = 0; j < 12; j++) { Sleep(pausa); if (!dove(t, c, NULL)) continue; std::string s = punto(c.Rip); tot++; pre[s.find('(') != std::string::npos ? s.substr(0, s.find('+')) + "!" + s.substr(s.find('(') + 1, s.rfind('+') - s.find('(') - 1) : s]++; Modulo *m = trova(c.Rip); lib[m ? m->nome : "fuori"]++; }
    }
    for (int g = 0; g < 2; g++) { std::vector<std::pair<int, std::string>> v; std::map<std::string, int> &q = g ? pre : lib; for (std::map<std::string, int>::iterator i = q.begin(); i != q.end(); ++i) v.push_back(std::make_pair(i->second, i->first)); std::sort(v.rbegin(), v.rend());
        printf("PUNTI %s %d, %s, %d:", che, n, g ? "funzioni" : "librerie", tot); for (size_t i = 0; i < v.size() && i < 22; i++) printf(" %s %d;", v[i].second.c_str(), v[i].first); puts(""); }
    fflush(stdout);
}
struct Cerca { const WCHAR *k; HWND h; };
static BOOL CALLBACK una(HWND h, LPARAM l) { WCHAR k[80] = L""; GetClassNameW(h, k, 80); if (!IsWindowVisible(h) || lstrcmpiW(k, ((Cerca *)l)->k)) return TRUE; ((Cerca *)l)->h = h; return FALSE; }
int main()
{
    int n = 0; WCHAR **v = CommandLineToArgvW(GetCommandLineW(), &n); if (n < 2) return 2;
    HWND h = NULL; DWORD pid = 0, tid = 0; HANDLE filo = NULL; int blocchi = 0, serie_b = 0, serie_n = 0, qui = 0; double inizio = 0, ultima = 0, ultima_n = 0;
    while (GetFileAttributesW(L"C:\\pile-fine.txt") == INVALID_FILE_ATTRIBUTES)
    {
        if (!h || !IsWindow(h)) { Cerca c = { v[1], NULL }; EnumWindows(una, (LPARAM)&c); h = c.h; if (!h) { Sleep(500); continue; } }
        DWORD p = 0, t = GetWindowThreadProcessId(h, &p);
        if (p != pid || t != tid) { pid = p; tid = t; mod.clear(); proc = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, FALSE, pid); filo = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, tid); printf("FILO %04lx del programma %04lx, ora %.1f\n", tid, pid, ora()); elenca(); }
        double o = ora(); DWORD_PTR r; bool viva = SendMessageTimeoutW(h, WM_NULL, 0, 0, SMTO_NORMAL, 1500, &r) != 0;
        if (!viva && !IsWindow(h)) continue;
        if (!viva && !inizio) { inizio = o; blocchi++; qui = 0; printf("BLOCCO %d comincia a %.1f\n", blocchi, o); fflush(stdout); }
        if (viva && inizio) { printf("GIRO blocco %d: da %.1f a %.1f\n", blocchi, inizio, ora()); fflush(stdout); inizio = 0; }
        if (inizio && qui < 3 && serie_b < 10 && ora() - ultima > 12) { serie(filo, "blocco", blocchi, 12, 25); qui++; serie_b++; ultima = ora(); }
        else if (!inizio && serie_n < 6 && ora() - ultima_n > 15) { serie(filo, "normale", ++serie_n, 5, 25); ultima_n = ora(); }
        Sleep(300);
    }
    if (inizio) printf("GIRO blocco %d: da %.1f a %.1f\n", blocchi, inizio, ora());
    printf("BLOCCHI in tutto: %d\n", blocchi); return 0;
}
