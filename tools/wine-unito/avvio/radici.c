/* Quanto costa a un processo appena nato aprire i certificati radice (lo fa chiunque controlli una firma o apra una
 * connessione sicura): la prima volta Wine li confronta con quelli del Mac. Stampa i millisecondi di ogni passo.
 *   radici.exe      ->  «carica_crypt32 N apri_root N certificati N catena N»
 * Scritto per le prove di HackMate-Live (GPL-3.0). */
#include <windows.h>
#include <wincrypt.h>
#include <stdio.h>

static double ms(LARGE_INTEGER a, LARGE_INTEGER b, LARGE_INTEGER f) { return (b.QuadPart - a.QuadPart) * 1000.0 / f.QuadPart; }

int main(void) {
    LARGE_INTEGER f, t0, t1, t2, t3; HCERTSTORE s; PCCERT_CONTEXT c = NULL, primo = NULL; int n = 0;
    HMODULE m; CERT_CHAIN_PARA cp = { sizeof cp }; PCCERT_CHAIN_CONTEXT ch = NULL;
    HCERTSTORE (WINAPI *apri)(HCRYPTPROV_LEGACY, LPCWSTR);
    QueryPerformanceFrequency(&f); QueryPerformanceCounter(&t0);
    m = LoadLibraryW(L"crypt32.dll"); QueryPerformanceCounter(&t1);
    apri = (void *)GetProcAddress(m, "CertOpenSystemStoreW");
    s = apri(0, L"ROOT"); QueryPerformanceCounter(&t2);
    while ((c = CertEnumCertificatesInStore(s, c))) { if (!primo) primo = CertDuplicateCertificateContext(c); n++; }
    if (primo) CertGetCertificateChain(NULL, primo, NULL, NULL, &cp, 0, NULL, &ch);
    QueryPerformanceCounter(&t3);
    printf("carica_crypt32 %.0f apri_root %.0f certificati %d catena %.0f\n", ms(t0, t1, f), ms(t1, t2, f), n, ms(t2, t3, f));
    return 0;
}
