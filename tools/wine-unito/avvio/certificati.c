/* Il certificato che un controllo di firma scarica dal sito dell'autorità: quanto ci mette, e se poi c'è nella cache.
 *   certificati.exe URL [solo-cache]  ->  «scaricato N ms» oppure «in cache: si|no N ms»
 * Scritto per le prove di HackMate-Live (GPL-3.0). */
#include <windows.h>
#include <wincrypt.h>
#include <stdio.h>

int wmain(int argc, WCHAR **argv) {
    LARGE_INTEGER f, a, b; void *obj = NULL; BOOL ok; DWORD flags;
    if (argc < 2) return 2;
    flags = argc > 2 ? CRYPT_CACHE_ONLY_RETRIEVAL : 0;
    QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    ok = CryptRetrieveObjectByUrlW(argv[1], CONTEXT_OID_CERTIFICATE, flags, 15000, &obj, NULL, NULL, NULL, NULL);
    QueryPerformanceCounter(&b);
    if (flags) printf("in cache: %s %.0f ms\n", ok ? "si" : "no", (b.QuadPart - a.QuadPart) * 1000.0 / f.QuadPart);
    else printf("%s %.0f ms (errore %lu)\n", ok ? "scaricato" : "non scaricato", (b.QuadPart - a.QuadPart) * 1000.0 / f.QuadPart, ok ? 0 : GetLastError());
    if (obj) CertFreeCertificateContext(obj);
    return !ok;
}
