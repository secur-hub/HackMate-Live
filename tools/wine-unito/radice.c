/* Quanto ci mette ad aprire l'archivio dei certificati radice, e quanti certificati ci sono (prova di cache-certificati.patch). */
#include <windows.h>
#include <wincrypt.h>
#include <stdio.h>
int wmain(void)
{
    LARGE_INTEGER f, a, b; HCERTSTORE s; PCCERT_CONTEXT c = NULL; int n = 0;
    QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    if (!(s = CertOpenSystemStoreW(0, L"ROOT"))) { printf("RADICE non si apre\n"); return 1; }
    while ((c = CertEnumCertificatesInStore(s, c))) n++;
    QueryPerformanceCounter(&b); CertCloseStore(s, 0);
    printf("RADICE %d certificati in %d ms\n", n, (int)((b.QuadPart - a.QuadPart) * 1000 / f.QuadPart));
    return n > 0 ? 0 : 1;
}
