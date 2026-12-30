// Cronometro semplice per l'avvio dei programmi: avvia un comando e misura quanto ci mette ad apparire la prima finestra nuova.
//   cronometro SECONDI comando [argomenti...]
// Stampa «finestra MS PID» (MS = millisecondi dalla partenza, PID = processo che l'ha aperta) oppure «niente MS».
// Conta solo le finestre che prima non c'erano, sullo schermo, larghe almeno 200x120 (come le prove dell'app, ma senza
// le finestrelle). Il comando resta acceso: lo spegne chi chiama. Non fotografa niente e non legge i titoli.
#import <Cocoa/Cocoa.h>
#include <spawn.h>
#include <fcntl.h>
#include <mach/mach_time.h>
extern char **environ;
static double ora(void) { static mach_timebase_info_data_t b; if (!b.denom) mach_timebase_info(&b); return (double)mach_absolute_time() * b.numer / b.denom / 1e6; }
static NSArray *elenco(void) { return CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID)); }
int main(int n, char **v) { @autoreleasepool {
    if (n < 3) { fprintf(stderr, "cronometro SECONDI comando [argomenti...]\n"); return 2; }
    double limite = atof(v[1]) * 1000;
    NSMutableSet *prima = [NSMutableSet set];
    for (NSDictionary *w in elenco()) [prima addObject:w[(id)kCGWindowNumber]];
    pid_t pid; double t0 = ora();
    // il programma non deve tenere aperta l'uscita del cronometro (chi chiama aspetterebbe la sua fine): stdin e stdout su /dev/null,
    // stderr resta quello del cronometro (di solito un file di registro)
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0); posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    if (posix_spawnp(&pid, v[2], &fa, NULL, v + 2, environ) != 0) { perror("posix_spawnp"); return 3; }
    while (ora() - t0 < limite) {
        for (NSDictionary *w in elenco()) {
            if ([prima containsObject:w[(id)kCGWindowNumber]]) continue;
            CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r);
            if (r.size.width < 200 || r.size.height < 120 || [w[(id)kCGWindowAlpha] doubleValue] <= 0) continue;
            printf("finestra %.0f %d\n", ora() - t0, [w[(id)kCGWindowOwnerPID] intValue]); return 0;
        }
        usleep(20000);
    }
    printf("niente %.0f\n", ora() - t0); return 1;
} }
