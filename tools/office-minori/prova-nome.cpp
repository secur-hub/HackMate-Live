// Il nome del computer: chi lo chiede, quando, e se le risposte restano le stesse.
//   prova-nome.exe carica LIBRERIA    quanto ci mette a caricarsi in un processo nuovo
//   prova-nome.exe lucchetto          mentre un filo carica dnsapi, un altro riesce a caricare una libreria?
//   prova-nome.exe funzioni           risposte (righe r, da confrontare) e tempi (righe t)
//   prova-nome.exe nome               il nome e il dominio scritti all'avvio di Wine
//   prova-nome.exe fili               otto fili chiedono insieme il nome del computer
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <windns.h>
#include <stdio.h>
#include <string.h>
#include <string>
#include <thread>
#include <vector>
using std::string;
#ifndef AI_DNS_ONLY
#define AI_DNS_ONLY 0x10
#endif

static double ora() { LARGE_INTEGER c, f; QueryPerformanceCounter(&c); QueryPerformanceFrequency(&f); return c.QuadPart * 1000.0 / f.QuadPart; }
static HMODULE dns;
template <class F> static F prendi(HMODULE m, const char *n) { return (F)(void *)GetProcAddress(m, n); }
static string largo(const wchar_t *s) { char b[600] = ""; if (s) WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, NULL, NULL); return b; }
static string ip6(const void *p) { char b[64] = ""; inet_ntop(AF_INET6, (void *)p, b, sizeof b); return b; }
static string ip4(DWORD a) { char b[32]; BYTE *p = (BYTE *)&a; snprintf(b, sizeof b, "%u.%u.%u.%u", p[0], p[1], p[2], p[3]); return b; }
static string indirizzo(const SOCKADDR *s) {
    if (!s) return "-";
    if (s->sa_family == AF_INET) return ip4(((sockaddr_in *)s)->sin_addr.s_addr);
    return s->sa_family == AF_INET6 ? ip6(&((sockaddr_in6 *)s)->sin6_addr) : "?";
}
static void dillo(const string &nome, double ms, const string &r) { printf("r %-26s %s\nt %-26s %.0f ms\n", nome.c_str(), r.c_str(), nome.c_str(), ms); fflush(stdout); }

// I nomi di fuori cambiano indirizzo da una volta all'altra: di quelli si dice solo se c'è una risposta.
static string record(DNS_RECORDA *r, bool fuori) {
    string s; int n = 0;
    for (; r; r = r->pNext) {
        if (fuori) { n += r->wType == DNS_TYPE_A || r->wType == DNS_TYPE_AAAA; continue; }
        s += " [" + string(r->pName ? r->pName : "") + " " + std::to_string(r->wType) + " ";
        if (r->wType == DNS_TYPE_A) s += ip4(r->Data.A.IpAddress);
        else if (r->wType == DNS_TYPE_AAAA) s += ip6(&r->Data.AAAA.Ip6Address);
        else if (r->wType == DNS_TYPE_CNAME) s += r->Data.CNAME.pNameHost;
        s += "]";
    }
    return fuori ? (n ? " indirizzi si" : " indirizzi no") : s;
}
static string cerca(const char *nome, WORD tipo, DWORD opzioni = 0, bool fuori = false, char come = 'A') {
    auto libera = prendi<void (WINAPI *)(void *, DNS_FREE_TYPE)>(dns, "DnsRecordListFree"); DNS_RECORDA *r = NULL; LONG e; string s;
    if (come == 'W') {
        auto f = prendi<LONG (WINAPI *)(const wchar_t *, WORD, DWORD, void *, void *, void *)>(dns, "DnsQuery_W"); wchar_t w[400]; DNS_RECORDW *rw = NULL;
        MultiByteToWideChar(CP_UTF8, 0, nome, -1, w, 400); e = f(w, tipo, opzioni, NULL, &rw, NULL);
        if (!e) { for (auto *p = rw; p; p = p->pNext) s += " [" + largo(p->pName) + " " + std::to_string(p->wType) + (p->wType == DNS_TYPE_A ? " " + ip4(p->Data.A.IpAddress) : "") + "]"; libera(rw, DnsFreeRecordList); }
        return std::to_string(e) + s;
    }
    e = prendi<LONG (WINAPI *)(const char *, WORD, DWORD, void *, void *, void *)>(dns, come == 'U' ? "DnsQuery_UTF8" : "DnsQuery_A")(nome, tipo, opzioni, NULL, &r, NULL);
    if (!e) { s = record(r, fuori); libera(r, DnsFreeRecordList); }
    return std::to_string(e) + s;
}
template <class F> static void misura(const string &nome, F f) { double a = ora(); string r = f(); dillo(nome, ora() - a, r); }

static void funzioni() {
    double a = ora(); dns = LoadLibraryA("dnsapi.dll"); printf("t %-26s %.0f ms\n", "carica dnsapi", ora() - a);
    char me[300] = "?";
    misura("gethostname", [&] { int e = gethostname(me, sizeof me); return std::to_string(e) + " " + me; });
    misura("GetComputerNameEx", [&] { string s; for (int i = 0; i < ComputerNameMax; i++) { char b[300] = ""; DWORD n = sizeof b; BOOL ok = GetComputerNameExA((COMPUTER_NAME_FORMAT)i, b, &n); s += std::to_string(ok) + ":" + b + " "; } return s; });
    auto dc = prendi<LONG (WINAPI *)(int, DWORD, const wchar_t *, void *, void *, DWORD *)>(dns, "DnsQueryConfig");
    // 1 e 2: dominio; 6: server; 7: dove cercare; 13 e 14: nome del computer; 16 e 17: nome intero
    for (int c : {1, 2, 6, 7, 13, 14, 16, 17}) misura("DnsQueryConfig " + std::to_string(c), [&] {
        BYTE b[4096] = {}; DWORD n = sizeof b; LONG e = dc(c, 0, NULL, NULL, b, &n); string s = std::to_string(e) + " " + std::to_string(n) + " ";
        if (e) return s;
        if (c == 6) { auto *l = (IP4_ARRAY *)b; for (DWORD i = 0; i < l->AddrCount; i++) s += ip4(l->AddrArray[i]) + " "; return s; }
        return s + (c == 2 || c == 14 || c == 17 ? string((char *)b) : largo((wchar_t *)b));
    });
    misura("nome di fuori, il primo", [] { return cerca("example.com", DNS_TYPE_A, 0, true); });
    misura("nome di fuori, AAAA", [] { return cerca("example.com", DNS_TYPE_AAAA, DNS_QUERY_BYPASS_CACHE, true); });
    misura("nome che non esiste", [] { return cerca("non-esiste.invalid", DNS_TYPE_A, 0, true); });
    misura("localhost", [] { return cerca("localhost", DNS_TYPE_A); }); misura("localhost AAAA", [] { return cerca("localhost", DNS_TYPE_AAAA); });
    misura("numero", [] { return cerca("192.0.2.7", DNS_TYPE_A); }); misura("nome sbagliato", [] { return cerca("a..b", DNS_TYPE_A); });
    string io = me, corto = io.substr(0, io.find('.')), grande = io; for (char &c : grande) c = toupper(c);
    misura("me A", [&] { return cerca(me, DNS_TYPE_A); }); misura("me A di nuovo", [&] { return cerca(me, DNS_TYPE_A); });
    misura("me AAAA", [&] { return cerca(me, DNS_TYPE_AAAA); }); misura("me CNAME", [&] { return cerca(me, DNS_TYPE_CNAME); });
    misura("me maiuscolo", [&] { return cerca(grande.c_str(), DNS_TYPE_A); }); misura("me senza memoria", [&] { return cerca(me, DNS_TYPE_A, DNS_QUERY_BYPASS_CACHE); });
    misura("me W", [&] { return cerca(me, DNS_TYPE_A, 0, false, 'W'); }); misura("me UTF8", [&] { return cerca(me, DNS_TYPE_A, 0, false, 'U'); });
    misura("me MX", [&] { return cerca(me, DNS_TYPE_MX, 0, true); }); if (corto != io) misura("me corto", [&] { return cerca(corto.c_str(), DNS_TYPE_A); });
    for (int f : {AI_CANONNAME, AI_CANONNAME | AI_DNS_ONLY}) misura(f & AI_DNS_ONLY ? "getaddrinfo solo DNS" : "getaddrinfo", [&] {
        addrinfo h = {}, *l = NULL; h.ai_flags = f; int e = getaddrinfo(me, NULL, &h, &l); string s = std::to_string(e);
        if (!e) { s += " " + string(l->ai_canonname ? l->ai_canonname : "-"); for (auto *p = l; p; p = p->ai_next) s += " " + indirizzo(p->ai_addr); freeaddrinfo(l); }
        return s;
    });
    HMODULE ip = NULL; a = ora(); ip = LoadLibraryA("iphlpapi.dll"); printf("t %-26s %.0f ms\n", "carica iphlpapi", ora() - a);
    misura("GetNetworkParams", [&] {
        ULONG n = 0; auto f = prendi<DWORD (WINAPI *)(FIXED_INFO *, ULONG *)>(ip, "GetNetworkParams"); f(NULL, &n); std::vector<BYTE> b(n + 64); auto *i = (FIXED_INFO *)b.data(); n = b.size();
        DWORD e = f(i, &n); string s = std::to_string(e); if (e) return s;
        s += " " + string(i->HostName) + " / " + i->DomainName + " / " + std::to_string(i->NodeType) + " " + std::to_string(i->EnableDns); for (auto *p = &i->DnsServerList; p; p = p->Next) s += " " + string(p->IpAddress.String); return s;
    });
    misura("GetAdaptersAddresses", [&] {
        ULONG n = 65536; std::vector<BYTE> b(n); auto *i = (IP_ADAPTER_ADDRESSES *)b.data();
        ULONG e = prendi<ULONG (WINAPI *)(ULONG, ULONG, void *, IP_ADAPTER_ADDRESSES *, ULONG *)>(ip, "GetAdaptersAddresses")(AF_UNSPEC, GAA_FLAG_INCLUDE_GATEWAYS, NULL, i, &n);
        string s = std::to_string(e); if (e) return s;
        for (; i; i = i->Next) {
            s += " {" + largo(i->FriendlyName) + " " + std::to_string(i->IfType) + " " + std::to_string(i->OperStatus) + " '" + largo(i->DnsSuffix) + "'";
            for (auto *u = i->FirstUnicastAddress; u; u = u->Next) s += " " + indirizzo(u->Address.lpSockaddr);
            s += " dns"; for (auto *u = i->FirstDnsServerAddress; u; u = u->Next) s += " " + indirizzo(u->Address.lpSockaddr);
            s += " porta"; string gia = " ";        // su macOS la stessa porta torna decine di volte, e sempre di più: ogni indirizzo una volta sola
            for (auto *u = i->FirstGatewayAddress; u; u = u->Next) { string p = indirizzo(u->Address.lpSockaddr) + " "; if (gia.find(" " + p) == string::npos) gia += p; }
            s += gia + "}";
        }
        return s;
    });
}

int main(int c, char **v) {
    HMODULE nt = GetModuleHandleA("ntdll.dll"); if (!GetProcAddress(nt, "wine_get_version")) { puts("solo dentro Wine"); return 2; }
    string che = c > 1 ? v[1] : "";
    if (che == "carica" && c > 2) { double a = ora(); HMODULE m = LoadLibraryA(v[2]); printf("%.0f\n", ora() - a); return !m; }
    if (che == "nome") {
        char h[300] = "", o[300] = ""; DWORD n = sizeof h; GetComputerNameExA(ComputerNamePhysicalDnsHostname, h, &n); n = sizeof o; GetComputerNameExA(ComputerNamePhysicalDnsDomain, o, &n);
        printf("%s dominio %s\n", h, *o ? o : "-"); return 0;
    }
    WSADATA d; WSAStartup(MAKEWORD(2, 2), &d);
    if (che == "funzioni") { funzioni(); return 0; }
    if (che == "lucchetto") {
        HANDLE parte = CreateEventA(NULL, TRUE, FALSE, NULL);
        std::thread t([&] { SetEvent(parte); LoadLibraryA("dnsapi.dll"); }); WaitForSingleObject(parte, INFINITE); Sleep(150);
        double a = ora(); HMODULE m = LoadLibraryA("mpr.dll"); printf("%.0f\n", ora() - a); fflush(stdout); t.join(); return !m;
    }
    if (che == "fili") {
        char me[300] = ""; gethostname(me, sizeof me); dns = LoadLibraryA("dnsapi.dll"); std::vector<std::thread> t; std::vector<string> r(8);
        for (int i = 0; i < 8; i++) t.emplace_back([&, i] { r[i] = cerca(me, i % 2 ? DNS_TYPE_A : DNS_TYPE_CNAME); });
        double altro = ora(); HMODULE m = LoadLibraryA("mpr.dll"); altro = ora() - altro;      // chi aspetta il nome non ferma chi carica una libreria
        for (auto &x : t) x.join();
        bool uguali = m != NULL; for (int i = 2; i < 8; i++) uguali = uguali && r[i] == r[i % 2];
        printf("%s %.0f %s\n", uguali ? "uguali" : "diversi", altro, r[1].c_str()); return !uguali;
    }
    puts("carica LIBRERIA | lucchetto | nome | funzioni | fili"); return 2;
}
