// Prova delle eccezioni C++ come le usa LibreOffice (bridge UNO msvc): catch annidati, rilancio,
// __try/__except che prende un'eccezione C++ dentro un catch, __finally intorno a __except.
// Si compila con clang per x86_64-pc-windows-msvc, senza intestazioni di Microsoft (vedi eccezioni.sh).
extern "C" {
__declspec(dllimport) void __stdcall ExitProcess(unsigned);
__declspec(dllimport) void* __stdcall GetStdHandle(unsigned long);
__declspec(dllimport) int __stdcall WriteFile(void*, const void*, unsigned long, unsigned long*, void*);
__declspec(dllimport) void** __cdecl __current_exception(void);
__declspec(dllimport) void __stdcall RaiseException(unsigned long, unsigned long, unsigned long, const unsigned long long*);
}
struct EXC { unsigned long code, flags; EXC* rec; void* addr; unsigned long n; unsigned long long info[15]; };
struct PTRS { EXC* rec; void* ctx; };

static void scrivi(const char* s) { unsigned long n = 0, l = 0; while (s[l]) l++; WriteFile(GetStdHandle((unsigned long)-11), s, l, &n, 0); }
static void numero(long v) { char b[24]; int i = 23; b[i] = 0; bool neg = v < 0; if (neg) v = -v; do { b[--i] = '0' + v % 10; v /= 10; } while (v); if (neg) b[--i] = '-'; scrivi(b + i); }
static int vivi = 0, errori = 0;
static void controlla(bool ok, const char* nome) { scrivi(ok ? "ok   " : "NO   "); scrivi(nome); scrivi("\n"); if (!ok) errori++; }

struct Oggetto { int v; Oggetto(int x) : v(x) { vivi++; } Oggetto(const Oggetto& o) : v(o.v) { vivi++; } ~Oggetto() { vivi--; } };
struct Altro { int v; Altro(int x) : v(x) { vivi++; } Altro(const Altro& o) : v(o.v) { vivi++; } ~Altro() { vivi--; } };

__declspec(noinline) void lancia(int v) { throw Oggetto(v); }
__declspec(noinline) void lancia_altro(int v) { throw Altro(v); }

// Filtro come msvc_filterCppException: guarda l'eccezione corrente con __current_exception quando è un rilancio.
static int filtro(PTRS* p, int* visto) {
    EXC* r = p->rec;
    if (r->code != 0xe06d7363) return 0;
    if (r->info[1] == 0 && r->info[2] == 0) { EXC* c = *(EXC**)__current_exception(); if (!c) return 0; r = c; }
    *visto = ((Oggetto*)r->info[1])->v;
    return 1;
}
// Come uno2cpp: chiama codice C++ dentro __try/__except con il filtro.
__declspec(noinline) int chiama_uno(void (*f)(int), int v) {
    int visto = -1;
    __try { f(v); }
    __except (filtro((PTRS*)_exception_info(), &visto)) { return visto; }
    return -2;
}
__declspec(noinline) void rilancia(int) { throw; }
static int finally_volte = 0;
// __finally intorno a un __except (correzione di Wine 91c8ca4b61).
__declspec(noinline) int finally_e_except(int v) {
    int visto = -1;
    __try {
        __try { lancia(v); }
        __except (filtro((PTRS*)_exception_info(), &visto)) { visto += 1000; }
    }
    __finally { finally_volte++; }
    return visto;
}

// Stessa forma di call_catch_block4 di Wine: __finally intorno a __try/__except, e il corpo di __except
// rilancia un'altra eccezione che viene presa più in alto. Il __finally deve girare una volta sola.
struct Ctx { int finally_volte; int rilancio; };
static int filtro_ctx(PTRS* p, Ctx* c) { return p->rec->code == 0xe0000001 ? 1 : 0; }
static void pulizia(Ctx* c) { c->finally_volte++; }
__declspec(noinline) void alza(unsigned long code) { RaiseException(code, 0, 0, 0); }
__declspec(noinline) void come_call_catch_block(Ctx* ctx) {
    __try {
        __try { alza(0xe0000001); }
        __except (filtro_ctx((PTRS*)_exception_info(), ctx)) {
            ctx->rilancio = 1;
            alza(0xe0000002);
        }
    }
    __finally { pulizia(ctx); }
}
__declspec(noinline) int prendi_fuori(Ctx* ctx) {
    __try { come_call_catch_block(ctx); }
    __except (((PTRS*)_exception_info())->rec->code == 0xe0000002) { return 1; }
    return 0;
}

int prova() {
    // 1: catch semplice
    try { lancia(1); } catch (Oggetto& o) { controlla(o.v == 1, "catch semplice"); }
    controlla(vivi == 0, "oggetto distrutto dopo catch semplice");
    // 2: nuova eccezione dentro un catch, presa fuori
    try { try { lancia(2); } catch (Oggetto&) { lancia_altro(3); } } catch (Altro& a) { controlla(a.v == 3, "eccezione nuova dentro catch"); }
    controlla(vivi == 0, "oggetti distrutti dopo eccezione nuova");
    // 3: rilancio annidato
    try { try { try { lancia(4); } catch (Oggetto&) { throw; } } catch (Oggetto& o) { o.v++; throw; } } catch (Oggetto& o) { controlla(o.v == 5, "rilancio su tre livelli"); }
    controlla(vivi == 0, "oggetto distrutto dopo rilancio");
    // 4: dentro un catch, __try/__except che prende un'eccezione C++ (bridge UNO)
    try { lancia(6); } catch (Oggetto& o) { int r = chiama_uno(lancia, 7); controlla(r == 7 && o.v == 6, "__except dentro catch"); }
    controlla(vivi == 0, "oggetti distrutti dopo __except dentro catch");
    // 5: dentro un catch, rilancio preso da __except (il filtro legge __current_exception)
    try { lancia(8); } catch (Oggetto&) { int r = chiama_uno(rilancia, 0); controlla(r == 8, "rilancio preso da __except"); }
    controlla(vivi == 0, "oggetto distrutto dopo rilancio preso da __except");
    // 6: __finally intorno a __except
    finally_volte = 0; int r = finally_e_except(9);
    controlla(r == 1009 && finally_volte == 1, "__finally intorno a __except una volta sola");
    controlla(vivi == 0, "oggetto distrutto dopo __finally");
    // 7: dentro un catch, __finally intorno a __except
    finally_volte = 0;
    try { lancia(10); } catch (Oggetto&) { r = finally_e_except(11); }
    controlla(r == 1011 && finally_volte == 1, "__finally intorno a __except dentro catch");
    controlla(vivi == 0, "oggetti distrutti dopo il 7");
    // 8: catch(...) con eccezione nuova e rilancio dentro un catch esterno
    try { lancia(12); } catch (...) { try { lancia_altro(13); } catch (...) { try { throw; } catch (Altro& a) { controlla(a.v == 13, "rilancio dentro catch dentro catch"); } } }
    controlla(vivi == 0, "oggetti distrutti dopo l'8");
    // 10: la forma di call_catch_block4
    Ctx c = { 0, 0 }; int preso = prendi_fuori(&c);
    controlla(preso && c.rilancio && c.finally_volte == 1, "__finally di call_catch_block4 una volta sola");
    if (c.finally_volte != 1) { scrivi("     volte: "); numero(c.finally_volte); scrivi("\n"); }
    // 9: tante volte, per vedere che la lista non si rovina
    for (int i = 0; i < 1000; i++) { try { try { lancia(i); } catch (Oggetto&) { chiama_uno(lancia, i); throw; } } catch (Oggetto&) {} }
    controlla(vivi == 0, "mille giri senza perdite");
    controlla(*(void**)__current_exception() == 0, "nessuna eccezione corrente alla fine");
    return errori;
}

extern "C" void mainCRTStartup() { int e = prova(); scrivi("errori: "); numero(e); scrivi("\n"); ExitProcess(e); }
