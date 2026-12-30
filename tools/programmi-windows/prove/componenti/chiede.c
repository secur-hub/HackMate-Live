/* Un programma a 32 bit che non parte senza msvbvm60.dll (Visual Basic 6), che Wine non ha: serve a provare che
 * l'app riconosce da sola il componente che manca (vb6run), lo installa con il consenso e lo fa ripartire.
 * La DLL si importa all'avvio, come fanno i programmi veri: la libreria d'importazione si fa con dlltool da chiede.def,
 * senza nessun file di Microsoft. Quando parte scrive l'esito in chiede.txt, accanto a sé.
 * Prima: non parte (Wine scrive «Library msvbvm60.dll ... not found»). Dopo: «== chiede: ok».
 */
#include "comune.h"

__declspec(dllimport) int ThunRTMain();   /* non si chiama: basta che l'import ci sia */

int main(void)
{
    char dove[MAX_PATH];
    FILE *f;
    size_t n;
    printf("   ThunRTMain in %p\n", (void *)ThunRTMain);
    esito(1, "il programma e' partito: msvbvm60.dll si e' caricata");
    gia_vera("msvbvm60.dll");
    GetModuleFileNameA(NULL, dove, sizeof dove);
    n = strlen(dove);
    if (n > 4) strcpy(dove + n - 4, ".txt");
    f = fopen(dove, "w");
    if (f) { fprintf(f, "== chiede: %s (%d errori)\n", errori ? "NO" : "ok", errori); fclose(f); }
    return fine("chiede");
}
