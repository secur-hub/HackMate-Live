/* Visual C++: le librerie di esecuzione caricate e usate davvero.
 *   vcrun.exe 2015   msvcp140, vcruntime140 (e vcruntime140_1 a 64 bit): vale per 2015-2022
 *   vcrun.exe 2013   msvcr120, msvcp120
 *   vcrun.exe 2010   msvcr100, msvcp100
 * Prima dell'installazione: NO (manca, o si carica quella di Wine). Dopo: ok.
 */
#include "comune.h"
#include <stdlib.h>

typedef int (__cdecl *atoi_t)(const char *);
typedef char *(__cdecl *strstr_t)(const char *, const char *);
typedef long long (__cdecl *frequenza_t)(void);

static void crt(const char *nome)
{
    HMODULE m = carica(nome);
    atoi_t a;
    if (!m) return;
    a = (atoi_t)(void *)GetProcAddress(m, "atoi");
    esito(a && a("1234") == 1234, "atoi della libreria vera risponde giusto");
}

static void cpp(const char *nome)
{
    HMODULE m = carica(nome);
    if (!m) return;
    /* una funzione esportata con questo nome c'è in tutte le msvcp: il costruttore di std::_Lockit */
    esito(GetProcAddress(m, sizeof(void *) == 8 ? "??0_Lockit@std@@QEAA@H@Z" : "??0_Lockit@std@@QAE@H@Z") != NULL,
          "std::_Lockit esportato");
}

int main(int argc, char **argv)
{
    const char *v = argc > 1 ? argv[1] : "2015";
    if (!strcmp(v, "2015")) {
        HMODULE r = carica("vcruntime140.dll"), p = carica("msvcp140.dll");
        if (r) {
            strstr_t s = (strstr_t)(void *)GetProcAddress(r, "strstr");
            const char *t = "programmi windows";
            esito(s && s(t, "windows") == t + 10, "strstr di vcruntime140 risponde giusto");
        }
        if (p) {
            frequenza_t f = (frequenza_t)(void *)GetProcAddress(p, "_Query_perf_frequency");
            esito(f && f() > 0, "_Query_perf_frequency di msvcp140 risponde");
        }
        if (sizeof(void *) == 8) carica("vcruntime140_1.dll");
    } else if (!strcmp(v, "2013")) {
        crt("msvcr120.dll"); cpp("msvcp120.dll");
    } else if (!strcmp(v, "2010")) {
        crt("msvcr100.dll"); cpp("msvcp100.dll");
    } else {
        esito(0, "versione sconosciuta: 2015, 2013 o 2010");
    }
    return fine(v);
}
