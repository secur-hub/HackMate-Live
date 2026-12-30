/* Pezzi comuni ai programmi di prova dei componenti. Tutto nostro, niente di Microsoft dentro.
 *
 * Wine ha già una sua versione di quasi tutte queste librerie (msvcp140, d3dx9_43, xaudio2_7, msxml6...).
 * Per sapere se un componente è installato davvero non basta che la DLL si carichi: bisogna guardare
 * quale si è caricata. Le DLL di Wine portano nell'intestazione, subito dopo quella DOS, la scritta
 * «Wine builtin DLL» (o «Wine placeholder DLL» per i segnaposto). Si guarda la copia in memoria,
 * non il file sul disco: se il file vero c'è ma Wine carica la sua, il controllo deve fallire.
 *
 * Ogni programma scrive righe «ok ...» o «NO ...» ed esce 0 solo se tutto è andato bene.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

static int errori;

static void esito(int bene, const char *cosa)
{
    printf("%s %s\n", bene ? "ok" : "NO", cosa);
    if (!bene) errori++;
    fflush(stdout);
}

/* 1 se il modulo caricato non è una DLL di Wine. */
static int vera(HMODULE m)
{
    const char *b = (const char *)m;
    if (!m) return 0;
    if (memcmp(b + 0x40, "Wine builtin DLL", 16) == 0) return 0;
    if (memcmp(b + 0x40, "Wine placeholder DLL", 20) == 0) return 0;
    return 1;
}

/* Carica la DLL, dice da dove e se è quella vera. Restituisce il modulo solo se è vero. */
static HMODULE carica(const char *nome)
{
    char riga[600], dove[MAX_PATH] = "";
    HMODULE m = LoadLibraryA(nome);
    if (!m) {
        snprintf(riga, sizeof riga, "%s: non si carica (errore %lu)", nome, GetLastError());
        esito(0, riga);
        return NULL;
    }
    GetModuleFileNameA(m, dove, sizeof dove);
    if (!vera(m)) {
        snprintf(riga, sizeof riga, "%s: si carica ma e' quella di Wine (%s)", nome, dove);
        esito(0, riga);
        return NULL;
    }
    snprintf(riga, sizeof riga, "%s: e' quella vera (%s)", nome, dove);
    esito(1, riga);
    return m;
}

/* Lo stesso per un modulo già caricato da qualcun altro (per esempio da CoCreateInstance). */
static int gia_vera(const char *nome)
{
    char riga[600], dove[MAX_PATH] = "";
    HMODULE m = GetModuleHandleA(nome);
    if (!m) {
        snprintf(riga, sizeof riga, "%s: non risulta caricata", nome);
        esito(0, riga);
        return 0;
    }
    GetModuleFileNameA(m, dove, sizeof dove);
    snprintf(riga, sizeof riga, "%s: %s (%s)", nome, vera(m) ? "e' quella vera" : "e' quella di Wine", dove);
    esito(vera(m), riga);
    return vera(m);
}

static int fine(const char *chi)
{
    printf("== %s: %s (%d errori, %d bit)\n", chi, errori ? "NO" : "ok", errori, (int)(sizeof(void *) * 8));
    return errori ? 1 : 0;
}
